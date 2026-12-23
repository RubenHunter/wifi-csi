"""HTTP and websocket host shared by the demos."""
import json
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from websockets.sync.server import broadcast, serve

BIND = "127.0.0.1"
STALE_S = 1.0
TICK_S = 0.1
WS_PATH = "/ws"
SHARED_TYPES = {"/shared.css": "text/css", "/shared.js": "text/javascript"}


class Handler(SimpleHTTPRequestHandler):
    """Serves one page directory, the shared files, and /config.json."""

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/config.json":
            body = json.dumps(self.server.host.page_config()).encode()
            self._send("application/json", body)
        elif path in SHARED_TYPES:
            self._send_shared(path)
        else:
            super().do_GET()

    def _send_shared(self, path):
        file = self.server.host.shared_dir / path.lstrip("/")
        if file.is_file():
            self._send(SHARED_TYPES[path], file.read_bytes())
        else:
            self.send_error(404)

    def _send(self, content_type, body):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        return


class Host:
    """Serves a page and pushes the last published object to every client.

    Port 0 picks a free port. The real one is in http_port and ws_port once
    wait_ready() returns.
    """

    def __init__(self, static_dir, http_port, ws_port, band_name, experimental,
                 shared_dir, on_message=None, zone=False):
        self.static_dir = static_dir
        self.http_port = http_port
        self.ws_port = ws_port
        self.band_name = band_name
        self.experimental = experimental
        self.shared_dir = Path(shared_dir)
        self.on_message = on_message
        self.zone = zone
        self._clients = set()
        self._clients_lock = threading.Lock()
        self._latest = None
        self._last_frame = 0.0
        self._ready = threading.Event()

    def page_config(self):
        return {
            "ws_port": self.ws_port,
            "ws_path": WS_PATH,
            "band": self.band_name,
            "experimental": self.experimental,
            "zone": self.zone,
        }

    def publish(self, obj):
        self._latest = obj

    def note_frame(self):
        """Mark the feed alive. Clients see stale after STALE_S without one."""
        self._last_frame = time.monotonic()

    def wait_ready(self, timeout):
        if not self._ready.wait(timeout):
            raise TimeoutError("web host not ready")

    def start(self):
        """Serve until the process ends. Run it on its own thread."""
        handler = partial(Handler, directory=str(self.static_dir))
        httpd = ThreadingHTTPServer((BIND, self.http_port), handler)
        httpd.host = self
        httpd.daemon_threads = True
        self.http_port = httpd.server_address[1]
        ws = serve(self._on_ws, BIND, self.ws_port, process_request=self._only_ws)
        self.ws_port = ws.socket.getsockname()[1]
        threading.Thread(target=ws.serve_forever, daemon=True).start()
        threading.Thread(target=self._broadcast, daemon=True).start()
        self._ready.set()
        httpd.serve_forever()

    @staticmethod
    def _only_ws(connection, request):
        if urlparse(request.path).path != WS_PATH:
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
            except Exception as exc:  # one bad tick must not end the feed
                print(f"[-] broadcast: {exc!r}", flush=True)

    def _send_tick(self):
        if time.monotonic() - self._last_frame > STALE_S:
            payload = {"alive": 1, "stale": True}
        elif self._latest is None:
            return
        else:
            payload = self._latest
        text = json.dumps(payload)
        with self._clients_lock:
            clients = list(self._clients)
        if clients:
            broadcast(clients, text)
