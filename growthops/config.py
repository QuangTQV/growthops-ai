import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env() -> None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


def get(name: str, default: str = "") -> str:
    return os.environ.get(name) or default


def demo_mode() -> bool:
    """Chỉ khi DEMO_MODE=1 mới tự sinh dữ liệu giả và dùng câu trả lời mẫu."""
    return get("DEMO_MODE") == "1"


def db_path() -> Path:
    return Path(get("DB_PATH", str(ROOT / "data" / "growthops.db")))
