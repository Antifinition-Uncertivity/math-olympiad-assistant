"""项目配置：读取 .env / 环境变量。"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
DATA_DIR = ROOT / "data"
BANK_FILE = DATA_DIR / "problems.json"

MODELS = {
    "deepseek-flash": {
        "label": "DeepSeek Flash（快、便宜，支持图片）",
        "vision": True,
    },
    "deepseek-v4-pro": {
        "label": "DeepSeek V4 Pro（更强，仅文本）",
        "vision": False,
    },
}
VISION_MODEL = "deepseek-flash"


def _load_dotenv(path: Path) -> None:
    """极简 .env 解析：KEY=VALUE，已存在的环境变量优先。"""
    if not path.exists():
        return
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(ROOT / ".env")


def base_url() -> str:
    return os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")


def api_key() -> str:
    return os.environ.get("DEEPSEEK_API_KEY", "").strip()


def default_model() -> str:
    name = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash").strip()
    return name if name in MODELS else "deepseek-flash"


def thinking_default() -> bool:
    return os.environ.get("DEEPSEEK_THINKING", "1").strip().lower() not in (
        "0",
        "false",
        "off",
        "no",
    )


def host() -> str:
    return os.environ.get("HOST", "127.0.0.1").strip() or "127.0.0.1"


def port() -> int:
    try:
        value = int(os.environ.get("PORT", "8000"))
    except ValueError:
        return 8000
    return value if 1 <= value <= 65535 else 8000
