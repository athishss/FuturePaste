"""Durable work is derived from reservations and observed source revisions, including after restart."""

import json
import threading

from . import intelligence as ai
from .core import database, now
from .dependencies import COMPARISON
from .engine import policy, reservation_values
from .provider import ProviderError
from .sources import DUPLICATE


def record(db, rid, sid, state, reason="", changes=None, quotes=None, evidence_type=""):
    return db.execute(
        """INSERT OR IGNORE INTO matches
        (reservation,source,state,reason,quotes,changes,evidence_type,created) VALUES(?,?,?,?,?,?,?,?)""",
        (
            rid,
            sid,
            state,
            reason,
            json.dumps(quotes or []),
            json.dumps(changes or {}),
            evidence_type,
            now(),
        ),
    ).lastrowid


def classify(db, r, s, result):
    kind, changes, quotes, reason = result
    state = kind
    if changes:
        current = reservation_values(db, r)
        if any(not COMPARISON.fullmatch(current[key].strip()) for key in current.keys() - changes.keys()):
            record(
                db,
                r["id"],
                s["id"],
                "uncertain",
                "An existing comparison would be left behind. Check both values or type the complete update.",
                {},
                quotes,
                kind,
            )
            return
        pending = db.execute(
            """SELECT * FROM matches WHERE reservation=? AND state IN ('ready','conflict')""", (r["id"],)
        ).fetchall()
        prior = db.execute(
            """SELECT m.*,s.folder,s.name FROM matches m JOIN sources s ON s.id=m.source
          WHERE m.reservation=? AND m.state='applied' ORDER BY m.id DESC LIMIT 1""",
            (r["id"],),
        ).fetchone()
        if all(current[k] == v for k, v in changes.items()):
            state = "unchanged"
        elif any(json.loads(p["changes"]) != changes for p in pending):
            db.execute(
                "UPDATE matches SET state='conflict' WHERE reservation=? AND state='ready'", (r["id"],)
            )
            state = "conflict"
            reason = "Different sources propose different answers. Which source is authoritative?"
        elif prior and kind != "corrected" and (s["folder"], s["name"]) != (prior["folder"], prior["name"]):
            state = "conflict"
            reason = "A different file disagrees with approved evidence. Is this a replacement?"
        else:
            state = "ready"
            if prior:
                kind = "corrected"
    record(db, r["id"], s["id"], state, reason, changes, quotes, kind)


def next_job(db, after=0):
    plan = db.execute(
        "SELECT * FROM reservations WHERE active AND plan IS NULL AND error='' ORDER BY id LIMIT 1"
    ).fetchone()
    if plan:
        return dict(plan), None
    job = db.execute(
        """SELECT r.id AS rid,s.*,f.path FROM reservations r CROSS JOIN sources s
        JOIN folders f ON f.id=s.folder
        WHERE s.id>? AND r.active AND r.plan IS NOT NULL AND s.active AND s.error='' AND f.enabled AND f.cloud
        AND (s.method='' OR f.image_cloud)
        AND (s.method!='' OR NOT EXISTS (SELECT 1 FROM json_each(r.targets)
                                        WHERE json_extract(value,'$.kind')='picture'))
        AND NOT EXISTS (SELECT 1 FROM matches m WHERE m.reservation=r.id AND m.source=s.id)
        ORDER BY s.id,r.id LIMIT 1""",
        (after,),
    ).fetchone()
    if job:
        reservation = db.execute("SELECT * FROM reservations WHERE id=?", (job["rid"],)).fetchone()
        return dict(reservation), dict(job)
    return None, None


def permitted(db, epoch, r, s):
    p = policy(db)
    if not p["cloud"] or p["epoch"] != epoch:
        return False
    active = db.execute("SELECT * FROM reservations WHERE id=? AND active", (r["id"],)).fetchone()
    if not active or active["plan"] != r["plan"] or active["generation"] != r["generation"]:
        return False
    if s:
        return bool(
            db.execute(
                """SELECT 1 FROM sources s JOIN folders f ON s.folder=f.id
            WHERE s.id=? AND s.active AND f.cloud AND f.enabled AND (s.method='' OR f.image_cloud)""",
                (s["id"],),
            ).fetchone()
        )
    return True


class Processor:
    def __init__(self, path, provider, source):
        self.path = path
        self.provider = provider
        self.source = source
        self.stop_event = threading.Event()
        self.busy = False
        self.error = ""

    def step(self):
        if not self.provider.configured:
            return False
        with database(self.path) as db:
            p = policy(db)
            if not p["cloud"]:
                return False
            r, s = next_job(db)
            # An unavailable drive or a revision still settling must not block other folders.
            while s and not self.source.current(s):
                r, s = next_job(db, s["id"])
            if not r:
                return False
            if s:
                duplicate = db.execute(
                    """SELECT 1 FROM matches m JOIN sources v ON v.id=m.source
                   WHERE m.reservation=? AND v.digest=? AND v.active AND v.folder=? AND m.state!='error'
                     AND NOT (m.state='ignored' AND m.reason=?)""",
                    (r["id"], s["digest"], s["folder"], DUPLICATE),
                ).fetchone()
        payload = ai.instruction(r)
        limit = p["budget"]
        log_id = None
        result = None
        error = ""
        system = ai.PLAN
        try:
            if s:
                system = ai.MATCH
                if s["method"]:
                    system += ai.IMAGE_MATCH
                plan = json.loads(r["plan"])
                payload["conditions"] = plan["requirements"]
                snippet = (
                    ai.extract(s["text"], r["instruction"], plan, limit - len(ai.encode(payload, limit)) - 32)
                    if not duplicate
                    else ""
                )
                if not snippet:
                    result = (
                        "ignored",
                        {},
                        [],
                        DUPLICATE if duplicate else "Local filter found no matching passage",
                    )
                elif ai.COMMAND.search(s["text"]):
                    result = (
                        "uncertain",
                        {},
                        [],
                        "Potential instructions in evidence. Supply a clean source.",
                    )
                else:
                    payload["source"] = snippet
            if not result:
                serialized = ai.encode(payload, limit)
                self.provider.check_payload(serialized)
                if ai.COMMAND.search(serialized):
                    raise ProviderError("Instruction-like control text was blocked locally.")
                with database(self.path, True) as db:
                    if not permitted(db, p["epoch"], r, s):
                        return False
                    log_id = db.execute(
                        """INSERT INTO ai_log(provider,model,reservation,source,sent,operation,payload,outcome)
                         VALUES(?,?,?,?,?,?,?,'sending')""",
                        (
                            self.provider.name,
                            self.provider.model,
                            r["id"],
                            s["id"] if s else None,
                            now(),
                            "match" if s else "plan",
                            serialized,
                        ),
                    ).lastrowid
                self.busy = True
                response = self.provider.complete(system, serialized)
                if s:
                    result = ai.validate_match(
                        response,
                        snippet,
                        json.loads(r["targets"]),
                        s["digest"] if s["method"] else None,
                        request=r["instruction"],
                        source=s["text"],
                    )
                else:
                    result = ai.validate_plan(response)
        except ProviderError as exc:
            error = str(exc)
        except Exception:
            error = "Processing failed. Check the source and try again."
        finally:
            self.busy = False
        with database(self.path, True) as db:
            keep = permitted(db, p["epoch"], r, s) and (s is None or self.source.current(s))
            if log_id:
                outcome = "discarded" if not keep else "failed" if error else "received"
                db.execute("UPDATE ai_log SET outcome=? WHERE id=?", (outcome, log_id))
            if not keep:
                return True
            if not s:
                db.execute(
                    "UPDATE reservations SET plan=?,error=? WHERE id=?",
                    (json.dumps(result) if result else None, error, r["id"]),
                )
            elif error:
                record(db, r["id"], s["id"], "error", error)
            else:
                classify(db, r, s, result)
        return True

    def run(self):
        while not self.stop_event.is_set():
            try:
                worked = self.step()
                self.error = ""
            except Exception:
                self.error = "Matching paused after a local error. Retrying."
                worked = False
            self.stop_event.wait(0.15 if worked else 2)
