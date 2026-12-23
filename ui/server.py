"""Small server for the interface and the model. Needs only Python, no packages.

    python ui/server.py                                                     no model: the interface shows sample values
    python ui/server.py predictions.csv --id adm3_pcode --value cnn         wealth from a table with one row per municipality

Then open http://localhost:8000. The table is read again at every page load.
For a live model, replace the body of wealth(). This server is for this computer only, not for the internet.
"""
import argparse
import csv
import json
import math
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def wealth(args) -> dict | None:
    """{municipality code: wealth, or None where the model has no value}. Return None when no model is connected."""
    if not args.table:
        return None
    with open(args.table, encoding="utf-8-sig", newline="") as f:
        return {row[args.id]: float(row[args.value]) if row[args.value] else None for row in csv.DictReader(f)}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, args, **k):
        self.args = args
        super().__init__(*a, **k)

    def do_GET(self):
        if self.path.split("?")[0] != "/api/wealth":
            return super().do_GET()
        try:
            values = wealth(self.args)
            status, answer = 404, {"error": "no model connected"}
            if values is not None:
                clean = {k: None if v is None or math.isnan(v) else round(float(v), 4) for k, v in values.items()}
                status, answer = 200, {"model": self.args.name, "values": clean}
        except Exception as e:      # the interface shows that the estimates failed, the reason is printed here
            self.log_error("wealth() failed: %r", e)
            status, answer = 500, {"error": "the model failed, see the server window"}
        body = json.dumps(answer).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("table", nargs="?", help="CSV file with one row per municipality")
    p.add_argument("--id", default="id", help="column with the municipality code, such as NPL.001.001.001")
    p.add_argument("--value", default="wealth", help="column with the wealth value")
    p.add_argument("--name", default="", help="model name to show on the map")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args()
    if args.table and not Path(args.table).is_file():
        p.error(f"no such file: {args.table}")
    print(f"Open http://localhost:{args.port} (Ctrl+C stops the server)", flush=True)
    ThreadingHTTPServer(("127.0.0.1", args.port), partial(Handler, args=args, directory=str(Path(__file__).parent))).serve_forever()
