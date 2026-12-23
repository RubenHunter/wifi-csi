from pathlib import Path

REQUIRED = [
    "Only 2.4 GHz has worked",
    "false-trigger",
    "laptop fan",
    "more research",
]


def test_readme_is_honest_about_5g():
    text = Path("README.md").read_text() + Path("docs/tuning.md").read_text()
    for phrase in REQUIRED:
        assert phrase in text
    assert "cutting-edge" not in text
    assert "seamless" not in text
