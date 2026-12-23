"""Load lab.toml and one band file."""
import tomllib
from pathlib import Path

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
BAND_NAMES = ("24g", "5g")
DEFAULT_BAND = "24g"


def _read_toml(path: Path) -> dict:
    with path.open("rb") as fh:
        return tomllib.load(fh)


def load(name: str, root: Path | None = None) -> dict:
    """Return the band table, with its name and the lab table added."""
    root = CONFIG_DIR if root is None else Path(root)
    path = root / "bands" / f"{name}.toml"
    if not path.is_file():
        raise SystemExit(f"unknown band {name}: {path}")
    band = _read_toml(path)
    band["name"] = name
    band["lab"] = _read_toml(root / "lab.toml")
    return band
