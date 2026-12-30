"""定理与思想方法词表：读取 data/keywords.json，提供别名匹配与提示词参考。"""
from __future__ import annotations

import json
import re

import config

KEYWORDS_FILE = config.DATA_DIR / "keywords.json"

_cache: dict = {"mtime": None, "data": None}


class KeywordError(RuntimeError):
    pass


def _norm(value: object) -> str:
    text = str(value or "").strip().lower()
    text = text.replace("–", "-").replace("—", "-").replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", "", text)


def load() -> dict:
    """返回 {"methods": [...], "theorems": [...]}，条目带 type/category 字段。"""
    try:
        mtime = KEYWORDS_FILE.stat().st_mtime
    except OSError:
        return {"methods": [], "theorems": []}

    if _cache["data"] is not None and _cache["mtime"] == mtime:
        return _cache["data"]

    try:
        raw = json.loads(KEYWORDS_FILE.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise KeywordError(f"关键词表 data/keywords.json 无法解析：{exc}") from exc
    if not isinstance(raw, dict):
        raise KeywordError("关键词表格式错误：顶层应为包含 methods 和 theorems 的对象。")

    methods: list[dict] = []
    for item in raw.get("methods", []) if isinstance(raw.get("methods"), list) else []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        methods.append(
            {
                "name": name,
                "en": str(item.get("en") or "").strip(),
                "category": "思想方法",
                "year": "",
                "type": "method",
            }
        )

    theorems: list[dict] = []
    for item in raw.get("theorems", []) if isinstance(raw.get("theorems"), list) else []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        theorems.append(
            {
                "name": name,
                "en": str(item.get("en") or "").strip(),
                "category": str(item.get("category") or "未分类").strip(),
                "year": str(item.get("year") or "").strip(),
                "type": "theorem",
            }
        )

    data = {"methods": methods, "theorems": theorems}
    _cache["mtime"] = mtime
    _cache["data"] = data
    return data


def all_entries() -> list[dict]:
    data = load()
    return data["methods"] + data["theorems"]


def counts() -> dict:
    data = load()
    return {
        "methods": len(data["methods"]),
        "theorems": len(data["theorems"]),
        "total": len(data["methods"]) + len(data["theorems"]),
    }


def find_entries(name: str, entries: list[dict] | None = None) -> list[dict]:
    key = _norm(name)
    if not key:
        return []
    pools = entries if entries is not None else all_entries()
    return [
        entry
        for entry in pools
        if _norm(entry.get("name")) == key or _norm(entry.get("en")) == key
    ]


def aliases(name: str) -> list[str]:
    """返回该名称在词表中的中文名 / 英文名（用于题库匹配扩展）。"""
    result: list[str] = []
    for entry in find_entries(name):
        for value in (entry.get("name"), entry.get("en")):
            value = str(value or "").strip()
            if value and value not in result:
                result.append(value)
    return result


def describe(name: str) -> str:
    """把关键词描述成「中文名（英文名；分类）」；找不到时返回空字符串。"""
    for entry in find_entries(name):
        extra = entry.get("en") or ""
        category = entry.get("category") or ""
        inner = "；".join(part for part in (extra, category) if part)
        if inner:
            return f"{entry['name']}（{inner}）"
        return str(entry["name"])
    return ""


def describe_many(names: list[str]) -> str:
    lines: list[str] = []
    for name in names:
        description = describe(name)
        if description:
            lines.append(f"- {description}")
    return "\n".join(lines)


def prompt_reference() -> str:
    """生成给模型看的标准名称词表。"""
    data = load()
    if not data["methods"] and not data["theorems"]:
        return ""

    lines = ["【用户整理的标准名称词表（优先使用这些名称）】"]
    if data["methods"]:
        lines.append("思想方法：" + "、".join(entry["name"] for entry in data["methods"]))

    groups: dict[str, list[str]] = {}
    for entry in data["theorems"]:
        groups.setdefault(entry["category"], []).append(entry["name"])
    for category, names in groups.items():
        lines.append(f"{category}：" + "、".join(names))
    return "\n".join(lines)
