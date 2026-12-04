"""REFERENCE ONLY (provided by the team, 2026-12-04). The live implementation is
src/backend/bitmoji.py + the FastAPI GET /avatar route. Not used at runtime.

Tiny local helper for the Bitmoji demo (demo only, unofficial API).

Run:   python3 bitmoji_proxy.py
Open:  http://localhost:8765

It serves bitmoji_live_demo.html and fetches avatar images from Bitmoji's
preview server on the page's behalf, so the browser sees them as local images.
Standard library only, no installs needed.
"""
import http.server
import socketserver
import urllib.request
import urllib.error
from pathlib import Path

PORT = 8765
HERE = Path(__file__).resolve().parent
PAGE = HERE / "bitmoji_live_demo.html"
UPSTREAM = "https://preview.bitmoji.com/avatar-builder-v3/preview/head"
CACHE = {}  # same query -> same image, so repeat views are instant


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = PAGE.read_bytes()
            return self._send(200, "text/html; charset=utf-8", body)

        if self.path.startswith("/avatar"):
            query = self.path.split("?", 1)[1] if "?" in self.path else ""
            if query in CACHE:
                return self._send(200, "image/png", CACHE[query])
            req = urllib.request.Request(
                f"{UPSTREAM}?{query}",
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                       "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"},
            )
            try:
                with urllib.request.urlopen(req, timeout=15) as r:
                    data = r.read()
                    ctype = r.headers.get("Content-Type", "image/png")
            except urllib.error.HTTPError as e:
                return self._send(e.code, "text/plain", f"Bitmoji returned {e.code}".encode())
            except Exception as e:  # network down, timeout, etc.
                return self._send(502, "text/plain", f"Could not reach Bitmoji: {e}".encode())
            CACHE[query] = data
            return self._send(200, ctype, data)

        self._send(404, "text/plain", b"Not found")

    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        print("  " + fmt % args)


if __name__ == "__main__":
    with socketserver.ThreadingTCPServer(("127.0.0.1", PORT), Handler) as httpd:
        print(f"Open http://localhost:{PORT} in Chrome (Ctrl+C to stop)")
        httpd.serve_forever()
