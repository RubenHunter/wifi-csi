"""Load lab.toml and one band file."""
import tomllib
from pathlib import Path


def load(name: str, root: Path | None = None) -> dict:
    if root is None:
        root = Path(__file__).resolve().parents[1] / "config"
    root = Path(root)
    path = root / "bands" / f"{name}.toml"
    if not path.is_file():
        raise SystemExit(f"unknown band {name}: {path}")
    with path.open("rb") as fh:
        band = tomllib.load(fh)
    with (root / "lab.toml").open("rb") as fh:
        lab = tomllib.load(fh)
    band["name"] = name
    band["lab"] = lab
    return band
