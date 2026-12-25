"""Tài khoản dashboard và giới hạn số lần thử sai.

Tạo/đổi mật khẩu: python -m growthops.security add <tên>
Xóa: python -m growthops.security remove <tên>
"""

import hashlib
import secrets
import sys
import time

from .db import connect, rows


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)


def set_user(name: str, password: str) -> None:
    if len(password) < 8:
        raise ValueError("Mật khẩu phải từ 8 ký tự")
    salt = secrets.token_bytes(16)
    with connect() as con:
        con.execute("INSERT OR REPLACE INTO users VALUES(?,?,?)", (name, salt, _hash(password, salt)))


def has_users() -> bool:
    return bool(rows("SELECT 1 FROM users LIMIT 1"))


def check_user(name: str, password: str) -> bool:
    found = rows("SELECT salt, hash FROM users WHERE name = ?", name)
    return bool(found) and secrets.compare_digest(found[0]["hash"], _hash(password, found[0]["salt"]))


def blocked(key: str, limit: int = 5, window: int = 900) -> bool:
    return rows("SELECT COUNT(*) n FROM failures WHERE key = ? AND at > ?", key, time.time() - window)[0]["n"] >= limit


def fail(key: str) -> None:
    with connect() as con:
        con.execute("DELETE FROM failures WHERE at < ?", (time.time() - 86_400,))
        con.execute("INSERT INTO failures VALUES(?,?)", (key, time.time()))


if __name__ == "__main__":
    command, name = sys.argv[1:3]
    if command == "add":
        from getpass import getpass

        set_user(name, getpass("Mật khẩu: "))
        print("Đã lưu.")
    elif command == "remove":
        with connect() as con:
            con.execute("DELETE FROM users WHERE name = ?", (name,))
        print("Đã xóa.")
    else:
        sys.exit("Lệnh: add | remove")
