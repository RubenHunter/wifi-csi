import json
import threading
import urllib.request

from csi.web import Host


def test_config_json(tmp_path):
    static = tmp_path / "web"
    static.mkdir()
    (static / "index.html").write_text("<p>ok</p>")
    css = tmp_path / "shared.css"
    css.write_text("body{color:#1c1917}")
    host = Host(static, http_port=0, ws_port=0, band_name="24g",
                experimental=False, shared_dir=tmp_path)
    threading.Thread(target=host.start, daemon=True).start()
    host.wait_ready(2)
    with urllib.request.urlopen(f"http://127.0.0.1:{host.http_port}/config.json") as r:
        body = json.load(r)
    assert body["band"] == "24g"
    assert body["experimental"] is False
    assert body["zone"] is False
    assert body["ws_path"] == "/ws"
    assert body["ws_port"] == host.ws_port
    with urllib.request.urlopen(f"http://127.0.0.1:{host.http_port}/shared.css") as r:
        assert r.read() == css.read_bytes()
