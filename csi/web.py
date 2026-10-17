"""HTTP and websocket host shared by the demos."""
import json
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from websockets.sync.server import broadcast, serve

STALE_S = 1.0
TICK_S = 0.1
WS_PATH = "/ws"


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        host = self.server.host
        if path == "/config.json":
            body = json.dumps({
                "ws_port": host.ws_port,
                "ws_path": WS_PATH,
                "band": host.band_name,
                "experimental": host.experimental,
                "zone": host.zone,
            }).encode()
            self._send(200, "application/json", body)
            return
        if path == "/shared.css":
            css = Path(host.shared_css)
            if not css.is_file():
                self.send_error(404)
                return
            self._send(200, "text/css", css.read_bytes())
            return
        super().do_GET()

    def _send(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        return


class Host:
    def __init__(self, static_dir, http_port, ws_port, band_name, experimental, shared_css, on_message=None, zone=False):
        self.static_dir = static_dir
        self.http_port = http_port
        self.ws_port = ws_port
        self.band_name = band_name
        self.experimental = experimental
        self.shared_css = shared_css
        self.on_message = on_message
        self.zone = bool(zone)
        self._clients = set()
        self._clients_lock = threading.Lock()
        self._latest = None
        self._last_frame = 0.0
        self._ready = threading.Event()

    def publish(self, obj):
        self._latest = obj

    def note_frame(self):
        self._last_frame = time.monotonic()

    def wait_ready(self, timeout):
        if not self._ready.wait(timeout):
            raise TimeoutError("web host not ready")

    def start(self):
        handler = partial(Handler, directory=str(self.static_dir))
        self._httpd = ThreadingHTTPServer(("127.0.0.1", self.http_port), handler)
        self._httpd.host = self
        self._httpd.daemon_threads = True
        self.http_port = self._httpd.server_address[1]
        self._ws = serve(
            self._on_ws,
            "127.0.0.1",
            self.ws_port,
            process_request=self._only_ws,
        )
        self.ws_port = self._ws.socket.getsockname()[1]
        threading.Thread(target=self._ws.serve_forever, daemon=True).start()
        threading.Thread(target=self._broadcast, daemon=True).start()
        self._ready.set()
        self._httpd.serve_forever()

    def _only_ws(self, connection, request):
        path = request.path.split("?", 1)[0]
        if path != WS_PATH:
            return connection.respond(404, "not found")
        return None

    def _on_ws(self, connection):
        with self._clients_lock:
            self._clients.add(connection)
        try:
            for message in connection:
                if self.on_message is not None:
                    self.on_message(message)
        finally:
            with self._clients_lock:
                self._clients.discard(connection)

    def _broadcast(self):
        while True:
            time.sleep(TICK_S)
            try:
                self._send_tick()
            except Exception:
                continue

    def _send_tick(self):
        if time.monotonic() - self._last_frame > STALE_S:
            payload = {"alive": 1, "stale": True}
        else:
            payload = self._latest
            if payload is None:
                return
        text = json.dumps(payload)
        with self._clients_lock:
            clients = list(self._clients)
        if clients:
            broadcast(clients, text)
