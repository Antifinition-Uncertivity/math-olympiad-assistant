#!/usr/bin/env python3
"""数鲸助手 - 本地 Web 服务（只依赖 Python 标准库）。"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

import bank
import config
import deepseek_client
import keywords
import prompts

APP_VERSION = "0.1.0"
MAX_BODY_BYTES = 48 * 1024 * 1024
MAX_IMAGE_BYTES = 32 * 1024 * 1024
IMAGE_PREFIX_RE = re.compile(r"^data:image/(png|jpeg|jpg|webp|gif);base64,", re.I)
IMAGE_B64_RE = re.compile(r"^[A-Za-z0-9+/=\s]+$")

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


# ---------------------------------------------------------------- validation


def _clean_text(value: object, name: str, max_len: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ApiError(400, f"{name}必须是字符串。")
    value = value.strip()
    if len(value) > max_len:
        raise ApiError(400, f"{name}过长（最多 {max_len} 字）。")
    return value


def _parse_keywords(value: object, limit: int, name: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ApiError(400, f"{name}必须是数组。")
    items: list[str] = []
    for raw in value:
        if not isinstance(raw, str):
            raise ApiError(400, f"{name}中有非法项。")
        item = raw.strip()
        if item:
            items.append(item)
    if len(items) > limit:
        raise ApiError(400, f"{name}最多输入 {limit} 个。")
    if any(len(item) > 60 for item in items):
        raise ApiError(400, f"{name}单项最多 60 字。")
    seen: set[str] = set()
    unique: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def _validate_image(image: str) -> None:
    match = IMAGE_PREFIX_RE.match(image)
    if not match:
        raise ApiError(400, "图片格式不支持，请上传 JPG / PNG / WebP / GIF 图片。")
    data = image[match.end() :]
    if not data:
        raise ApiError(400, "图片内容为空。")
    if len(data) * 3 // 4 > MAX_IMAGE_BYTES:
        raise ApiError(413, "图片过大（最大 32MB），请压缩后重试。")
    if not IMAGE_B64_RE.match(data):
        raise ApiError(400, "图片数据不是有效的 base64。")


def _resolve_model(raw: object, has_image: bool) -> tuple[str, bool]:
    model = raw if isinstance(raw, str) and raw in config.MODELS else config.default_model()
    if model not in config.MODELS:
        model = config.VISION_MODEL
    fallback = False
    if has_image and model != config.VISION_MODEL:
        model = config.VISION_MODEL
        fallback = True
    return model, fallback


def _bool(value: object, default: bool) -> bool:
    return value if isinstance(value, bool) else default


def _keyword_reference() -> str:
    try:
        return keywords.prompt_reference()
    except keywords.KeywordError:
        return ""


def _keyword_notes(names: list[str]) -> str:
    try:
        return keywords.describe_many(names)
    except keywords.KeywordError:
        return ""


def _expand_keywords(items: list[str]) -> list[str]:
    """用词表里的中英文名称扩展关键词，便于题库标签匹配。"""
    expanded: list[str] = []
    try:
        for item in items:
            for alias in keywords.aliases(item) or [item]:
                if alias not in expanded:
                    expanded.append(alias)
    except keywords.KeywordError:
        return list(items)
    return expanded or list(items)


# ---------------------------------------------------------------- API handlers


def handle_hint(payload: dict, api_key: str | None = None) -> dict:
    text = _clean_text(payload.get("text"), "题目文字", 30000)
    image = payload.get("image") or ""
    if not isinstance(image, str):
        raise ApiError(400, "图片数据格式不正确。")
    if image:
        _validate_image(image)
    if not text and not image:
        raise ApiError(400, "请先输入题目文字或上传题目图片。")

    kind = payload.get("kind")
    if kind not in ("theorem", "idea", "answer"):
        raise ApiError(400, "提示类型不正确。")

    history_raw = payload.get("history") or []
    if not isinstance(history_raw, list):
        raise ApiError(400, "历史提示格式不正确。")
    if len(history_raw) > 80:
        raise ApiError(400, "提示次数过多，请清空本题后重试。")
    history: list[dict] = []
    for entry in history_raw:
        if not isinstance(entry, dict):
            continue
        h_kind = entry.get("kind")
        h_text = entry.get("text")
        if h_kind in ("theorem", "idea", "answer") and isinstance(h_text, str) and h_text.strip():
            history.append({"kind": h_kind, "text": h_text})

    model, fallback = _resolve_model(payload.get("model"), has_image=bool(image))
    thinking = _bool(payload.get("thinking"), config.thinking_default())
    messages = prompts.build_hint_messages(
        text,
        image or None,
        kind,
        history,
        keyword_reference=_keyword_reference(),
    )
    reply = deepseek_client.chat(
        messages,
        model=model,
        thinking=thinking,
        api_key=api_key,
    )
    return {
        "reply": reply,
        "kind": kind,
        "model_used": model,
        "model_fallback": fallback,
    }


def handle_transcribe(payload: dict, api_key: str | None = None) -> dict:
    image = payload.get("image") or ""
    if not isinstance(image, str) or not image:
        raise ApiError(400, "请先上传题目图片。")
    _validate_image(image)
    messages = prompts.build_transcribe_messages(image)
    text = deepseek_client.chat(
        messages,
        model=config.VISION_MODEL,
        thinking=False,
        api_key=api_key,
    )
    return {"text": text.strip(), "model_used": config.VISION_MODEL}


def handle_search(payload: dict, api_key: str | None = None) -> dict:
    theorems = _parse_keywords(payload.get("theorems"), 3, "定理")
    ideas = _parse_keywords(payload.get("ideas"), 2, "数学思想")
    if not theorems and not ideas:
        raise ApiError(400, "请至少输入一个定理或数学思想。")

    top_k = payload.get("top_k", 5)
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 10:
        raise ApiError(400, "检索数量需为 1~10 的整数。")

    problems = bank.load()
    if not problems:
        return {
            "results": [],
            "bank_size": 0,
            "message": "题库是空的：请把你的题目写入 data/problems.json（格式见 README）。",
        }

    candidates = bank.candidates(
        problems,
        _expand_keywords(theorems),
        _expand_keywords(ideas),
        limit=40,
    )
    model, _ = _resolve_model(payload.get("model"), has_image=False)
    messages = prompts.build_search_messages(theorems, ideas, candidates, top_k)
    data = deepseek_client.chat_json(
        messages,
        model=model,
        thinking=False,
        api_key=api_key,
    )
    results = bank.merge_selection(problems, data.get("selected"), candidates, top_k)
    response: dict = {
        "results": results,
        "bank_size": len(problems),
        "model_used": model,
    }
    if not results:
        response["message"] = "没有找到与这些关键词高度相关的题目，可以放宽或更换关键词后再试。"
    return response


def _normalize_original(obj: dict) -> dict:
    statement = obj.get("statement")
    if not isinstance(statement, str) or not statement.strip():
        raise ApiError(502, "模型没有返回有效的题目内容，请重试。")
    result = {"statement": statement.strip()}
    for key in ("title", "answer", "solution", "difficulty", "verification"):
        result[key] = str(obj.get(key) or "").strip()
    for key in ("theorems", "ideas"):
        value = obj.get(key) or []
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list):
            value = []
        result[key] = [str(item).strip() for item in value if str(item).strip()]
    return result


def handle_original(payload: dict, api_key: str | None = None) -> dict:
    theorems = _parse_keywords(payload.get("theorems"), 3, "定理")
    ideas = _parse_keywords(payload.get("ideas"), 2, "数学思想")
    if not theorems and not ideas:
        raise ApiError(400, "请至少输入一个定理或数学思想。")

    difficulty = payload.get("difficulty")
    if not isinstance(difficulty, str) or not difficulty.strip():
        difficulty = "联赛中等"
    difficulty = difficulty.strip()
    if len(difficulty) > 80:
        raise ApiError(400, "难度描述过长（最多 80 字）。")

    model, _ = _resolve_model(payload.get("model"), has_image=False)
    thinking = _bool(payload.get("thinking"), config.thinking_default())
    messages = prompts.build_original_messages(
        theorems,
        ideas,
        difficulty,
        keyword_notes=_keyword_notes(theorems + ideas),
    )
    data = deepseek_client.chat_json(
        messages,
        model=model,
        thinking=thinking,
        api_key=api_key,
    )
    return {
        "problem": _normalize_original(data),
        "model_used": model,
    }


def status_payload() -> dict:
    bank_size = 0
    bank_error = None
    try:
        bank_size = len(bank.load())
    except bank.BankError as exc:
        bank_error = str(exc)
    keyword_counts = {"methods": 0, "theorems": 0, "total": 0}
    keyword_error = None
    try:
        keyword_counts = keywords.counts()
    except keywords.KeywordError as exc:
        keyword_error = str(exc)
    return {
        "app": "math-olympiad-assistant",
        "version": APP_VERSION,
        "key_configured": bool(config.api_key()),
        "model": config.default_model(),
        "thinking_default": config.thinking_default(),
        "models": [
            {"id": key, "label": value["label"], "vision": value["vision"]}
            for key, value in config.MODELS.items()
        ],
        "vision_model": config.VISION_MODEL,
        "bank_size": bank_size,
        "bank_error": bank_error,
        "keyword_counts": keyword_counts,
        "keyword_error": keyword_error,
    }


POST_ROUTES = {
    "/api/hint": handle_hint,
    "/api/transcribe": handle_transcribe,
    "/api/search": handle_search,
    "/api/original": handle_original,
}


# ---------------------------------------------------------------- HTTP server


class Handler(BaseHTTPRequestHandler):
    server_version = "MathOlympiadAssistant/" + APP_VERSION

    def log_message(self, fmt: str, *args) -> None:
        if self.path.startswith("/api/"):
            sys.stderr.write(f"[{self.log_date_time_string()}] {fmt % args}\n")

    # -- helpers ---------------------------------------------------------

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, target: Path) -> None:
        try:
            body = target.read_bytes()
        except OSError:
            self._send_json(404, {"error": "文件不存在。"})
            return
        content_type = CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        content_type = (self.headers.get("Content-Type") or "").lower()
        if not content_type.startswith("application/json"):
            raise ApiError(415, "请求的 Content-Type 必须是 application/json。")
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            raise ApiError(411, "缺少 Content-Length。")
        try:
            length = int(raw_length)
        except ValueError:
            raise ApiError(400, "Content-Length 不正确。") from None
        if length <= 0:
            raise ApiError(400, "请求体为空。")
        if length > MAX_BODY_BYTES:
            raise ApiError(413, "请求内容过大，请压缩图片后重试。")
        raw = self.rfile.read(length)
        try:
            value = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise ApiError(400, "请求体不是有效的 JSON。") from None
        if not isinstance(value, dict):
            raise ApiError(400, "请求体必须是 JSON 对象。")
        return value

    def _host_allowed(self) -> bool:
        """只监听本机时，拒绝 Host 不是本机的请求（防 DNS rebinding）。"""
        bind_host = str(self.server.server_address[0])
        if bind_host not in ("127.0.0.1", "localhost", "::1"):
            return True
        host_header = (self.headers.get("Host") or "").strip().lower()
        if not host_header:
            return False
        if host_header.startswith("["):
            hostname = host_header.split("]", 1)[0].strip("[")
        else:
            hostname = host_header.split(":", 1)[0]
        return hostname in ("127.0.0.1", "localhost", "::1")

    # -- routes ----------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802
        if not self._host_allowed():
            self._send_json(403, {"error": "禁止访问。"})
            return
        path = unquote(urlparse(self.path).path)
        if path == "/api/status":
            self._send_json(200, status_payload())
            return
        if path == "/api/keywords":
            try:
                payload = {
                    "entries": keywords.all_entries(),
                    "counts": keywords.counts(),
                }
            except keywords.KeywordError as exc:
                self._send_json(500, {"error": str(exc)})
                return
            self._send_json(200, payload)
            return

        if path == "/":
            path = "/index.html"
        web_root = config.WEB_DIR.resolve()
        target = (web_root / path.lstrip("/")).resolve()
        try:
            target.relative_to(web_root)
        except ValueError:
            self._send_json(403, {"error": "禁止访问。"})
            return
        if not target.is_file():
            self._send_json(404, {"error": "页面不存在。"})
            return
        self._send_file(target)

    def do_POST(self) -> None:  # noqa: N802
        if not self._host_allowed():
            self._send_json(403, {"error": "禁止访问。"})
            return
        path = urlparse(self.path).path
        handler = POST_ROUTES.get(path)
        if handler is None:
            self._send_json(404, {"error": "接口不存在。"})
            return
        try:
            user_key = (self.headers.get("X-DeepSeek-Key") or "").strip()
            if user_key and (len(user_key) > 300 or any(ch.isspace() for ch in user_key)):
                raise ApiError(400, "API Key 格式不正确。")
            payload = self._read_json()
            result = handler(payload, user_key or None)
        except ApiError as exc:
            self._send_json(exc.status, {"error": exc.message})
            return
        except deepseek_client.DeepSeekError as exc:
            status = 502 if exc.status else 500
            self._send_json(status, {"error": str(exc)})
            return
        except bank.BankError as exc:
            self._send_json(500, {"error": str(exc)})
            return
        except Exception as exc:  # noqa: BLE001
            sys.stderr.write(f"Unhandled error on {path}: {exc!r}\n")
            self._send_json(500, {"error": "服务器内部错误，请查看终端日志。"})
            return
        self._send_json(200, result)


def build_server(host: str, port: int) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    return httpd


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="数鲸助手 - 本地 Web 服务")
    parser.add_argument("--host", default=config.host(), help="监听地址，默认 127.0.0.1")
    parser.add_argument("--port", type=int, default=config.port(), help="端口，默认 8000")
    parser.add_argument("--open", action="store_true", help="启动后自动打开浏览器")
    args = parser.parse_args(argv)

    try:
        httpd = build_server(args.host, args.port)
    except OSError as exc:
        print(
            f"无法启动服务：{exc}\n端口可能被占用，可以设置环境变量 PORT 换一个端口。",
            file=sys.stderr,
        )
        return 1

    shown_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    url = f"http://{shown_host}:{args.port}"
    print(f"数鲸助手已启动：{url}")
    print(f"API Key：{'已配置' if config.api_key() else '未配置（请编辑 .env）'}")
    print("按 Ctrl+C 停止。")
    if args.open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
