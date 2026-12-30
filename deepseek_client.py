"""DeepSeek API 客户端（只用 Python 标准库）。"""
from __future__ import annotations

import json
import re
import socket
import urllib.error
import urllib.request

import config

APP_USER_AGENT = "math-olympiad-assistant/0.1"


class DeepSeekError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def _extract_error_message(raw: bytes) -> str:
    try:
        obj = json.loads(raw.decode("utf-8", errors="replace"))
        error = obj.get("error") if isinstance(obj, dict) else None
        if isinstance(error, dict):
            message = error.get("message")
            if isinstance(message, str) and message.strip():
                return message.strip()
    except (ValueError, UnicodeDecodeError):
        pass
    return raw.decode("utf-8", errors="replace").strip()[:500]


def _friendly_error(status: int, detail: str) -> str:
    if status == 401:
        return (
            "DeepSeek API Key 无效，请检查你在页面「设置」里填写的 Key，"
            "或 .env 中的 DEEPSEEK_API_KEY 是否填写正确。"
        )
    if status == 402:
        return "DeepSeek 账户余额不足，请登录 platform.deepseek.com 充值后重试。"
    if status == 429:
        return "DeepSeek 请求过于频繁或达到并发限制，请稍后重试。"
    if status == 413:
        return "请求内容过大，请压缩图片或缩短题目后重试。"
    if status == 400:
        detail = detail[:300]
        return (
            f"DeepSeek 拒绝了请求：{detail}"
            if detail
            else "DeepSeek 拒绝了请求（400），请检查输入内容后重试。"
        )
    if status >= 500:
        return "DeepSeek 服务暂时不可用，请稍后重试。"
    detail = detail[:300]
    return (
        f"DeepSeek API 请求失败（{status}）：{detail}"
        if detail
        else f"DeepSeek API 请求失败（{status}）。"
    )


def chat(
    messages: list[dict],
    *,
    model: str | None = None,
    thinking: bool = True,
    json_mode: bool = False,
    timeout: int = 300,
    allow_empty: bool = False,
    api_key: str | None = None,
) -> str:
    """调用 Chat Completions，返回模型最终回答（不含思考过程）。"""
    key = (api_key or config.api_key() or "").strip()
    if not key:
        raise DeepSeekError(
            "未配置 DeepSeek API Key：请在页面右上角「设置」里填写你的 Key，"
            "或把 .env.example 复制为 .env、填写 DEEPSEEK_API_KEY 后重启程序。"
        )

    payload: dict = {
        "model": model or config.default_model(),
        "messages": messages,
        "stream": False,
        "thinking": {"type": "enabled" if thinking else "disabled"},
    }
    if thinking:
        payload["reasoning_effort"] = "high"
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    request = urllib.request.Request(
        config.base_url() + "/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": APP_USER_AGENT,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        detail = _extract_error_message(exc.read())
        raise DeepSeekError(_friendly_error(exc.code, detail), status=exc.code) from exc
    except urllib.error.URLError as exc:
        raise DeepSeekError(f"无法连接 DeepSeek API：{exc.reason}") from exc
    except (TimeoutError, socket.timeout) as exc:
        raise DeepSeekError("请求 DeepSeek 超时，请稍后重试。") from exc
    except OSError as exc:
        raise DeepSeekError(f"请求 DeepSeek 失败：{exc}") from exc

    try:
        data = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise DeepSeekError("DeepSeek 返回了无法解析的响应，请重试。") from exc

    choices = data.get("choices") if isinstance(data, dict) else None
    if not isinstance(choices, list) or not choices:
        raise DeepSeekError("DeepSeek 返回了空响应，请重试。")

    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    content = content.strip() if isinstance(content, str) else ""
    if not content and not allow_empty:
        raise DeepSeekError("DeepSeek 没有返回内容，请重试。")
    return content


def _parse_json_object(text: str) -> dict:
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", candidate)
        candidate = re.sub(r"\s*```\s*$", "", candidate)
    try:
        value = json.loads(candidate)
    except json.JSONDecodeError:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("no JSON object found") from None
        value = json.loads(candidate[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("JSON root is not an object")
    return value


def chat_json(
    messages: list[dict],
    *,
    model: str | None = None,
    thinking: bool = True,
    attempts: int = 2,
    api_key: str | None = None,
) -> dict:
    """调用 JSON 模式；空内容或无法解析时自动重试。"""
    for _ in range(max(1, attempts)):
        content = chat(
            messages,
            model=model,
            thinking=thinking,
            json_mode=True,
            allow_empty=True,
            api_key=api_key,
        )
        if not content.strip():
            continue
        try:
            return _parse_json_object(content)
        except (ValueError, json.JSONDecodeError):
            continue
    raise DeepSeekError("模型返回的结果不是有效的 JSON，请重试。")
