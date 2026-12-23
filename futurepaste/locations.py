"""Shared Office location comparison. Adapters supply editable locations and persistent identities."""

from collections import defaultdict
from hashlib import sha256


def fingerprint(data):
    return sha256(data).hexdigest()


class Locations:
    @staticmethod
    def signature(item, text=None):
        """Compare a value independently of its address, including picture bytes and crop."""
        if item["kind"] == "Picture":
            return "image:" + item.get(
                "imageIdentity",
                "empty" if not item.get("picture") else fingerprint(item["picture"].encode()),
            )
        return "text:" + fingerprint((item["text"] if text is None else text).encode())

    def preview(self, item, value):
        label = self.label(item)
        summary = value if isinstance(value, str) else "Picture"
        return dict(
            label=f"{label} \u00b7 {summary or item['kind']}",
            picture=item["kind"] == "Picture",
            preview=item.get("picture") if not isinstance(value, dict) else None,
        )

    def remap(self, current, incoming, active_sig, original_sig, incoming_sig, unchanged):
        by_value = defaultdict(set)
        old_keys = defaultdict(set)
        by_id = defaultdict(list)
        old_ids = defaultdict(int)
        for k, item in incoming.items():
            by_value[(item["kind"], incoming_sig[k])].add(k)
            by_id[self.identity(item)].append(k)
        for k, item in current.items():
            for sig in (active_sig[k], original_sig[k]):
                old_keys[(item["kind"], sig)].add(k)
            old_ids[self.identity(item)] += 1
        result = {}
        for key, item in current.items():
            stable = self.identity(item)
            known = {active_sig[key], original_sig[key]}
            candidates = set()
            for sig in known:
                pair = (item["kind"], sig)
                if len(old_keys[pair]) == 1 and sig not in ("image:empty", "text:" + fingerprint(b"")):
                    candidates.update(by_value[pair])
            match = next(iter(candidates)) if len(candidates) == 1 else None
            if stable and by_id.get(stable):
                same = by_id[stable]
                match = (
                    same[0]
                    if len(same) == old_ids[stable] == 1 and incoming_sig[same[0]] in known
                    else None
                )
            if unchanged and key in incoming:
                match = key
            result[key] = match
        return result
