"""Sao lưu SQLite hằng ngày, giữ 14 bản gần nhất: python -m growthops.backup [--loop]"""

import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

from . import config


def backup(keep: int = 14) -> Path:
    folder = Path(config.get("BACKUP_DIR", str(config.ROOT / "backups")))
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"growthops-{datetime.now():%Y%m%d-%H%M%S}.db"
    source = sqlite3.connect(f"{config.db_path().resolve().as_uri()}?mode=ro", uri=True)
    copy = sqlite3.connect(target)
    try:
        source.backup(copy)
    finally:
        copy.close()
        source.close()
    for old in sorted(folder.glob("growthops-*.db"))[:-keep]:
        old.unlink()
    return target


if __name__ == "__main__":
    while True:
        try:
            print("Đã sao lưu", backup().name, flush=True)
            wait = 86_400
        except (OSError, sqlite3.Error) as error:
            if "--loop" not in sys.argv:
                raise
            print("Sao lưu lỗi:", error, flush=True)
            wait = 60
        if "--loop" not in sys.argv:
            break
        time.sleep(wait)
