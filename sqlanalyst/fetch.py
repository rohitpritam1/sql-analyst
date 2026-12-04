"""Download the Chinook sample database (MIT licence, github.com/lerocha/chinook-database)."""
import hashlib
import urllib.request
from pathlib import Path

URL = "https://github.com/lerocha/chinook-database/releases/download/v1.4.5/Chinook_Sqlite.sqlite"
DB_PATH = Path(__file__).resolve().parent.parent / "data" / "chinook.sqlite"


def fetch(force: bool = False) -> Path:
    if DB_PATH.exists() and not force:
        return DB_PATH
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = DB_PATH.with_suffix(".part")
    with urllib.request.urlopen(URL, timeout=60) as r, open(tmp, "wb") as f:
        f.write(r.read())
    tmp.replace(DB_PATH)
    return DB_PATH


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    p = fetch()
    print(p, p.stat().st_size, sha256(p))
