"""题库读取、关键词打分与候选筛选。"""
from __future__ import annotations

import json
import re

import config


class BankError(RuntimeError):
    pass


def load(path=None) -> list[dict]:
    """读取 data/problems.json，返回规范化后的题目列表。"""
    target = path or config.BANK_FILE
    if not target.exists():
        return []
    try:
        raw = json.loads(target.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BankError(f"题库文件 data/problems.json 无法解析：{exc}") from exc

    if isinstance(raw, dict):
        raw = raw.get("problems", [])
    if not isinstance(raw, list):
        raise BankError("题库格式错误：顶层应为题目数组，或包含 problems 数组的对象。")

    items: list[dict] = []
    seen: set[str] = set()
    for index, entry in enumerate(raw):
        if not isinstance(entry, dict):
            continue
        statement = entry.get("statement")
        if not isinstance(statement, str) or not statement.strip():
            continue
        item = dict(entry)
        base_id = str(item.get("id") or f"p{index + 1}")
        item_id = base_id
        suffix = 1
        while item_id in seen:
            suffix += 1
            item_id = f"{base_id}#{suffix}"
        seen.add(item_id)
        item["id"] = item_id
        item["title"] = str(item.get("title") or "")
        item["statement"] = statement.strip()
        item["source"] = str(item.get("source") or "未标注来源")
        item["year"] = str(item.get("year") or "")
        item["difficulty"] = str(item.get("difficulty") or "未标注难度")
        item["answer"] = str(item.get("answer") or "")
        item["solution"] = str(item.get("solution") or "")
        for key in ("theorems", "ideas"):
            value = item.get(key) or []
            if isinstance(value, str):
                value = [value]
            if not isinstance(value, list):
                value = []
            item[key] = [str(x).strip() for x in value if str(x).strip()]
        items.append(item)
    return items


def _norm(value: object) -> str:
    return re.sub(r"\s+", "", str(value)).lower()


def score(problem: dict, theorems: list[str], ideas: list[str]) -> float:
    total = 0.0
    for keyword in theorems:
        key = _norm(keyword)
        if not key:
            continue
        tags = [_norm(tag) for tag in problem.get("theorems", [])]
        if any(tag == key for tag in tags):
            total += 5.0
        elif any(key in tag or tag in key for tag in tags):
            total += 3.0
        if key in _norm(problem.get("statement", "")) or key in _norm(problem.get("title", "")):
            total += 1.5
    for keyword in ideas:
        key = _norm(keyword)
        if not key:
            continue
        tags = [_norm(tag) for tag in problem.get("ideas", [])]
        if any(tag == key for tag in tags):
            total += 5.0
        elif any(key in tag or tag in key for tag in tags):
            total += 3.0
        if key in _norm(problem.get("statement", "")) or key in _norm(problem.get("title", "")):
            total += 1.5
    return total


def candidates(
    problems: list[dict],
    theorems: list[str],
    ideas: list[str],
    limit: int = 40,
) -> list[dict]:
    """按关键词粗排，取前 limit 道交给模型精排。"""
    scored = [(score(p, theorems, ideas), i, p) for i, p in enumerate(problems)]
    scored.sort(key=lambda row: (-row[0], row[1]))
    return [row[2] for row in scored[:limit]]


def merge_selection(
    problems: list[dict],
    selected: object,
    fallback: list[dict],
    top_k: int,
) -> list[dict]:
    """把模型选出的 id 合并回题库记录；没有可用选择时退回关键词排序。"""
    by_id = {str(item.get("id")): item for item in problems}
    output: list[dict] = []
    used: set[str] = set()
    if isinstance(selected, list):
        for entry in selected:
            if not isinstance(entry, dict):
                continue
            pid = str(entry.get("id") or "")
            problem = by_id.get(pid)
            if problem is None or pid in used:
                continue
            merged = dict(problem)
            merged["reason"] = str(entry.get("reason") or "").strip()[:200]
            output.append(merged)
            used.add(pid)
            if len(output) >= top_k:
                break
        if output or not selected:
            # 模型明确选了空数组时尊重它的判断（宁缺毋滥）。
            return output
    for problem in fallback[:top_k]:
        merged = dict(problem)
        merged["reason"] = "关键词匹配"
        output.append(merged)
    return output
