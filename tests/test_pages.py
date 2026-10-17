from pathlib import Path


def test_pages_do_not_hardcode_ws_ports():
    files = list(Path("web").rglob("*.js"))
    assert files
    text = "\n".join(p.read_text() for p in files)
    for port in (":8081", ":8083", ":8085"):
        assert port not in text
