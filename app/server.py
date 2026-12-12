import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

NODE = os.environ["NODE_NAME"]
if NODE not in {"app1", "app2"}:
    raise ValueError("NODE_NAME must be app1 or app2")
PAGE = Path(__file__).with_name("index.html").read_text().replace("{{node}}", NODE).encode()


class Handler(BaseHTTPRequestHandler):
    def headers_for(self, kind, length, status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(length))
        self.send_header("X-Backend", NODE)
        self.end_headers()

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/work":
            # Send the node name immediately; keep this upstream busy for the demo.
            first = (NODE + "\n").encode()
            self.headers_for("text/plain; charset=utf-8", len(first) + len(b"done\n"))
            self.wfile.write(first)
            self.wfile.flush()
            time.sleep(4)
            self.wfile.write(b"done\n")
            return
        if path == "/":
            self.headers_for("text/html; charset=utf-8", len(PAGE))
            self.wfile.write(PAGE)
            return
        data = {"/healthz": {"status": "ok", "node": NODE}, "/api/node": {"node": NODE}}
        status = 200 if path in data else 404
        body = json.dumps(data.get(path, {"error": "Resource not found"})).encode()
        self.headers_for("application/json", len(body), status)
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9000), Handler).serve_forever()
