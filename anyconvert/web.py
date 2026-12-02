"""Browser interface. Listens on 127.0.0.1 only; files never leave the machine."""
import json
import shutil
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from .core import ConversionError, convert, detect, fmt, targets

MAX_UPLOAD = 1024**3
PAGE = Path(__file__).with_name("index.html")


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, kind="application/json", headers=()):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def error(self, code, message):
        self.send(code, json.dumps({"error": message}).encode())

    def local(self):  # blocks DNS-rebinding attacks from other websites
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self):
        if not self.local():
            return self.error(403, "Forbidden")
        url = urlsplit(self.path)
        if url.path == "/":
            return self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if url.path == "/targets":
            name = parse_qs(url.query).get("name", [""])[0]
            return self.send(200, json.dumps(targets(detect(name))).encode())
        self.error(404, "Not found")

    def do_POST(self):
        # The custom header cannot be sent cross-origin without CORS approval
        if not self.local() or self.headers.get("X-Anyconvert") != "1":
            return self.error(403, "Forbidden")
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        name = query.get("name", [""])[0].replace("\\", "/").split("/")[-1]
        to = fmt(query.get("to", [""])[0])
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self.error(411, "Length required")
        if url.path != "/convert" or not 0 <= length <= MAX_UPLOAD:
            return self.error(413, "File too large or bad request")
        src_fmt = detect(name)
        if to not in targets(src_fmt):
            return self.error(400, f"Cannot convert '{src_fmt}' to '{to}'")
        stem = name[: -(len(src_fmt) + 1)] if "." in name else name
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp, f"input.{src_fmt}")
            with open(src, "wb") as f:
                while length:
                    chunk = self.rfile.read(min(length, 1 << 20))
                    if not chunk:
                        return
                    f.write(chunk)
                    length -= len(chunk)
            try:
                made = convert(src, Path(tmp, "result", f"output.{to}"))
            except (ConversionError, OSError) as e:
                return self.error(422, str(e).replace(tmp, ""))
            filename = f"{stem or 'converted'}.{to}" + (".zip" if made.name.endswith(f".{to}.zip") else "")
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(made.stat().st_size))
            self.send_header("X-Filename", quote(filename))
            self.end_headers()
            with open(made, "rb") as f:
                shutil.copyfileobj(f, self.wfile)


def serve(port=8765):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Open http://127.0.0.1:{port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
