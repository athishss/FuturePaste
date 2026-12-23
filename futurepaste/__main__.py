import argparse
import os
import secrets
import webbrowser
from pathlib import Path

from werkzeug.serving import make_server

from .credentials import configure, read_key
from .provider import ChatCompletions
from .server import build_app


def main():
    parser = argparse.ArgumentParser(description="FuturePaste document workspace")
    parser.add_argument(
        "--set-key", action="store_true", help="Save a new TokenRouter key using Windows DPAPI"
    )
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=5118)
    parser.add_argument(
        "--data", type=Path, default=Path(os.getenv("LOCALAPPDATA", Path.home())) / "FuturePaste"
    )
    options = parser.parse_args()
    options.data.mkdir(exist_ok=True, parents=True)
    if options.set_key:
        configure(options.data)
        print("New key saved. Restart FuturePaste to load it.")
        return
    key = secrets.token_urlsafe(32)
    app = build_app(options.data / "workspace.sqlite3", key, ChatCompletions(read_key(options.data)))
    server = make_server("127.0.0.1", options.port, app, threaded=True)
    workspace = app.extensions["workspace"]
    workspace.start()
    url = f"http://127.0.0.1:{server.server_port}/#{key}"
    print(f"FuturePaste | Private workspace link (keep this window open)\n{url}", flush=True)
    if not options.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        workspace.stop()
        server.server_close()


if __name__ == "__main__":
    main()
