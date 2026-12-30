from __future__ import annotations

import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TINY_PNG = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAFgwJ/lQ5c"
    "XwAAAABJRU5ErkJggg=="
)


class MockDeepSeekHandler(BaseHTTPRequestHandler):
    requests: list[dict] = []
    auth_headers: list[str] = []

    def log_message(self, fmt, *args):  # noqa: A003
        pass

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        MockDeepSeekHandler.requests.append(payload)
        MockDeepSeekHandler.auth_headers.append(self.headers.get("Authorization", ""))
        system = payload["messages"][0]["content"]

        if "分级提示" in system:
            content = (
                "### 提示\n先考虑 **数学归纳法**。\n\n"
                "$$\n\\frac{1}{k(k+1)}=\\frac1k-\\frac1{k+1}\n$$"
            )
        elif "OCR" in system:
            content = "证明：对任意正整数 $n$，有 $\\sum_{k=1}^{n}\\frac{1}{k(k+1)}=\\frac{n}{n+1}$。"
        elif "检索助手" in system:
            content = json.dumps(
                {"selected": [{"id": "sample-001", "reason": "题目核心是数学归纳法"}]},
                ensure_ascii=False,
            )
        elif "命题专家" in system:
            content = json.dumps(
                {
                    "title": "7 的幂与 6",
                    "statement": "证明：对任意正整数 $n$，$7^n-1$ 能被 $6$ 整除。",
                    "answer": "能。",
                    "solution": (
                        "当 $n=1$ 时，$7^1-1=6$，结论成立。"
                        "假设 $n=k$ 时 $7^k-1$ 能被 $6$ 整除，"
                        "则 $7^{k+1}-1=7(7^k-1)+6$ 也能被 $6$ 整除。"
                        "由数学归纳法，结论对一切正整数 $n$ 成立。"
                    ),
                    "difficulty": "联赛简单",
                    "theorems": ["数学归纳法"],
                    "ideas": ["递推"],
                    "verification": "已分别验证 $n=1,2,3$ 的情形。",
                },
                ensure_ascii=False,
            )
        else:
            content = "ok"

        body = json.dumps(
            {"choices": [{"message": {"role": "assistant", "content": content}}]},
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class AppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mock = ThreadingHTTPServer(("127.0.0.1", 0), MockDeepSeekHandler)
        cls.mock.daemon_threads = True
        cls.mock_port = cls.mock.server_address[1]
        threading.Thread(target=cls.mock.serve_forever, daemon=True).start()

        os.environ["DEEPSEEK_API_KEY"] = "test-key"
        os.environ["DEEPSEEK_BASE_URL"] = f"http://127.0.0.1:{cls.mock_port}"
        os.environ["DEEPSEEK_MODEL"] = "deepseek-flash"
        os.environ["DEEPSEEK_THINKING"] = "1"

        import server

        cls.server_module = server
        cls.app = server.build_server("127.0.0.1", 0)
        cls.app_port = cls.app.server_address[1]
        threading.Thread(target=cls.app.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.app.shutdown()
        cls.app.server_close()
        cls.mock.shutdown()
        cls.mock.server_close()

    def setUp(self):
        MockDeepSeekHandler.requests.clear()
        MockDeepSeekHandler.auth_headers.clear()

    def post(
        self,
        path: str,
        payload: dict,
        headers: dict | None = None,
    ) -> tuple[int, dict]:
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.app_port}{path}",
            data=data,
            headers={"Content-Type": "application/json", **(headers or {})},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def get(self, path: str) -> tuple[int, str]:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{self.app_port}{path}", timeout=30
        ) as response:
            return response.status, response.read().decode("utf-8")

    # ------------------------------------------------------------ 基础

    def test_status(self):
        status, data = self.get("/api/status")
        self.assertEqual(status, 200)
        payload = json.loads(data)
        self.assertTrue(payload["key_configured"])
        self.assertEqual(payload["bank_size"], 6)
        self.assertEqual(payload["keyword_counts"]["total"], 225)
        model_ids = [item["id"] for item in payload["models"]]
        self.assertIn("deepseek-flash", model_ids)
        self.assertTrue(any(item["vision"] for item in payload["models"]))

    def test_keywords_endpoint(self):
        status, text = self.get("/api/keywords")
        self.assertEqual(status, 200)
        payload = json.loads(text)
        self.assertEqual(payload["counts"]["methods"], 38)
        self.assertEqual(payload["counts"]["theorems"], 187)
        names = [entry["name"] for entry in payload["entries"]]
        self.assertIn("数学归纳法", names)
        self.assertIn("柯西不等式", names)
        cauchy = next(entry for entry in payload["entries"] if entry["name"] == "柯西不等式")
        self.assertEqual(cauchy["category"], "不等式")
        self.assertEqual(cauchy["type"], "theorem")
        self.assertEqual(cauchy["en"], "Cauchy–Bunyakovsky–Schwarz Inequality")

    def test_static_index(self):
        status, text = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("数鲸助手", text)
        self.assertIn("hint-text", text)
        self.assertIn("api-key-input", text)
        self.assertIn("assets/logo.png", text)
        self.assertIn("联赛中等", text)
        self.assertIn("CTST压轴", text)

    def test_unknown_api_route(self):
        status, data = self.post("/api/nope", {})
        self.assertEqual(status, 404)
        self.assertIn("error", data)

    # ------------------------------------------------------------ 分级提示

    def test_hint_text_and_history(self):
        status, data = self.post(
            "/api/hint",
            {
                "text": "证明：1/(1*2)+...+1/(n(n+1))=n/(n+1)",
                "kind": "theorem",
                "history": [],
                "model": "deepseek-flash",
                "thinking": False,
            },
        )
        self.assertEqual(status, 200)
        self.assertIn("数学归纳法", data["reply"])
        self.assertEqual(data["model_used"], "deepseek-flash")

        request_body = MockDeepSeekHandler.requests[-1]
        self.assertEqual(request_body["thinking"]["type"], "disabled")
        self.assertEqual(request_body["model"], "deepseek-flash")
        system_content = request_body["messages"][0]["content"]
        self.assertIn("标准名称词表", system_content)
        self.assertIn("思想方法：", system_content)
        self.assertIn("柯西不等式", system_content)
        user_content = request_body["messages"][1]["content"]
        self.assertIsInstance(user_content, str)
        self.assertIn("第 1 次", user_content)
        self.assertIn("证明：1/(1*2)", user_content)

        status, _ = self.post(
            "/api/hint",
            {
                "text": "证明：1/(1*2)+...+1/(n(n+1))=n/(n+1)",
                "kind": "theorem",
                "history": [{"kind": "theorem", "text": "之前提示过数学归纳法"}],
                "model": "deepseek-flash",
                "thinking": True,
            },
        )
        self.assertEqual(status, 200)
        request_body = MockDeepSeekHandler.requests[-1]
        self.assertEqual(request_body["thinking"]["type"], "enabled")
        user_content = request_body["messages"][1]["content"]
        self.assertIn("第 2 次", user_content)
        self.assertIn("此前已给出的提示", user_content)
        self.assertIn("之前提示过数学归纳法", user_content)

    def test_hint_image_falls_back_to_vision_model(self):
        status, data = self.post(
            "/api/hint",
            {
                "text": "",
                "image": TINY_PNG,
                "kind": "idea",
                "history": [],
                "model": "deepseek-v4-pro",
                "thinking": False,
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["model_used"], "deepseek-flash")
        self.assertTrue(data["model_fallback"])
        request_body = MockDeepSeekHandler.requests[-1]
        self.assertEqual(request_body["model"], "deepseek-flash")
        user_content = request_body["messages"][1]["content"]
        self.assertIsInstance(user_content, list)
        self.assertEqual(user_content[1]["type"], "image_url")
        self.assertTrue(user_content[1]["image_url"]["url"].startswith("data:image/png;base64,"))

    def test_hint_requires_problem(self):
        status, data = self.post("/api/hint", {"kind": "idea"})
        self.assertEqual(status, 400)
        self.assertIn("请先输入题目", data["error"])

    def test_hint_rejects_bad_image(self):
        status, data = self.post(
            "/api/hint", {"image": "data:image/svg+xml;base64,AAAA", "kind": "idea"}
        )
        self.assertEqual(status, 400)
        self.assertIn("图片格式", data["error"])

    def test_hint_rejects_bad_kind(self):
        status, data = self.post("/api/hint", {"text": "题目", "kind": "full"})
        self.assertEqual(status, 400)
        self.assertIn("提示类型", data["error"])

    # ------------------------------------------------------------ 图片识别

    def test_transcribe_uses_flash(self):
        status, data = self.post("/api/transcribe", {"image": TINY_PNG})
        self.assertEqual(status, 200)
        self.assertIn("正整数", data["text"])
        request_body = MockDeepSeekHandler.requests[-1]
        self.assertEqual(request_body["model"], "deepseek-flash")
        self.assertEqual(request_body["thinking"]["type"], "disabled")

    # ------------------------------------------------------------ 检索

    def test_search_validates_limits(self):
        status, data = self.post(
            "/api/search",
            {"theorems": ["a", "b", "c", "d"], "ideas": [], "top_k": 5},
        )
        self.assertEqual(status, 400)
        self.assertIn("最多输入 3 个", data["error"])

        status, data = self.post(
            "/api/search", {"theorems": [], "ideas": [], "top_k": 5}
        )
        self.assertEqual(status, 400)
        self.assertIn("至少输入", data["error"])

        status, data = self.post(
            "/api/search", {"theorems": ["a"], "ideas": [], "top_k": 99}
        )
        self.assertEqual(status, 400)
        self.assertIn("1~10", data["error"])

    def test_search_merges_model_selection(self):
        status, data = self.post(
            "/api/search",
            {"theorems": ["数学归纳法"], "ideas": ["反证法"], "top_k": 3},
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(data["results"]), 1)
        result = data["results"][0]
        self.assertEqual(result["id"], "sample-001")
        self.assertEqual(result["reason"], "题目核心是数学归纳法")
        request_body = MockDeepSeekHandler.requests[-1]
        self.assertEqual(request_body["response_format"], {"type": "json_object"})
        self.assertEqual(request_body["thinking"]["type"], "disabled")
        self.assertIn("json", request_body["messages"][0]["content"].lower())
        self.assertIn("候选题目", request_body["messages"][1]["content"])

    def test_search_empty_selection_is_respected(self):
        import bank

        problems = bank.load()
        output = bank.merge_selection(problems, [], problems[:5], 3)
        self.assertEqual(output, [])

    # ------------------------------------------------------------ 原创题

    def test_original_returns_problem(self):
        status, data = self.post(
            "/api/original",
            {
                "theorems": ["数学归纳法"],
                "ideas": ["构造法"],
                "difficulty": "联赛压轴",
                "model": "deepseek-v4-pro",
                "thinking": True,
            },
        )
        self.assertEqual(status, 200)
        problem = data["problem"]
        self.assertEqual(problem["title"], "7 的幂与 6")
        self.assertIn("正整数", problem["statement"])
        self.assertEqual(problem["theorems"], ["数学归纳法"])
        self.assertEqual(data["model_used"], "deepseek-v4-pro")
        request_body = MockDeepSeekHandler.requests[-1]
        self.assertEqual(request_body["model"], "deepseek-v4-pro")
        self.assertEqual(request_body["thinking"]["type"], "enabled")
        self.assertEqual(request_body["response_format"], {"type": "json_object"})
        user_content = request_body["messages"][1]["content"]
        self.assertIn("联赛压轴", user_content)
        self.assertIn("关键词说明", user_content)
        self.assertIn("数学归纳法（Mathematical Induction", user_content)

    def test_original_validates_keywords(self):
        status, data = self.post("/api/original", {"theorems": [], "ideas": []})
        self.assertEqual(status, 400)
        self.assertIn("至少输入", data["error"])

        status, data = self.post(
            "/api/original",
            {"theorems": ["a"], "ideas": ["b", "c", "d"]},
        )
        self.assertEqual(status, 400)
        self.assertIn("最多输入 2 个", data["error"])

    def test_original_custom_difficulty_too_long(self):
        status, data = self.post(
            "/api/original",
            {"theorems": ["数学归纳法"], "difficulty": "难" * 81},
        )
        self.assertEqual(status, 400)
        self.assertIn("难度描述过长", data["error"])

    # ------------------------------------------------------------ 错误与配置

    def test_missing_api_key_error(self):
        original = os.environ.get("DEEPSEEK_API_KEY")
        os.environ["DEEPSEEK_API_KEY"] = ""
        try:
            status, data = self.post("/api/hint", {"text": "题目", "kind": "idea"})
        finally:
            if original is None:
                os.environ.pop("DEEPSEEK_API_KEY", None)
            else:
                os.environ["DEEPSEEK_API_KEY"] = original
        self.assertEqual(status, 500)
        self.assertIn("DEEPSEEK_API_KEY", data["error"])

    def test_user_key_header_is_forwarded(self):
        original = os.environ.get("DEEPSEEK_API_KEY")
        os.environ["DEEPSEEK_API_KEY"] = ""
        try:
            status, data = self.post(
                "/api/hint",
                {"text": "题目", "kind": "idea"},
                headers={"X-DeepSeek-Key": "sk-user-key"},
            )
        finally:
            if original is None:
                os.environ.pop("DEEPSEEK_API_KEY", None)
            else:
                os.environ["DEEPSEEK_API_KEY"] = original
        self.assertEqual(status, 200)
        self.assertIn("reply", data)
        self.assertEqual(MockDeepSeekHandler.auth_headers[-1], "Bearer sk-user-key")

    def test_invalid_user_key_header_is_rejected(self):
        status, data = self.post(
            "/api/hint",
            {"text": "题目", "kind": "idea"},
            headers={"X-DeepSeek-Key": "sk bad key"},
        )
        self.assertEqual(status, 400)
        self.assertIn("格式不正确", data["error"])


class BankTests(unittest.TestCase):
    def test_bank_keyword_ranking(self):
        import bank

        problems = bank.load()
        self.assertEqual(len(problems), 6)
        self.assertEqual(bank.candidates(problems, ["数学归纳法"], [])[0]["id"], "sample-001")
        self.assertEqual(bank.candidates(problems, [], ["反证法"])[0]["id"], "sample-004")
        self.assertEqual(bank.candidates(problems, ["染色法"], [])[0]["id"], "sample-006")

    def test_bank_handles_missing_and_bad_files(self):
        import bank

        self.assertEqual(bank.load(Path(ROOT) / "data" / "does-not-exist.json"), [])
        with self.assertRaises(bank.BankError):
            bank.load(Path(__file__))


class KeywordTests(unittest.TestCase):
    def test_keyword_lookup_and_aliases(self):
        import keywords

        entries = keywords.find_entries("数学归纳法")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["type"], "method")
        self.assertEqual(entries[0]["en"], "Mathematical Induction")
        self.assertIn("Mathematical Induction", keywords.aliases("Mathematical Induction"))
        self.assertEqual(
            keywords.describe("柯西不等式"),
            "柯西不等式（Cauchy–Bunyakovsky–Schwarz Inequality；不等式）",
        )
        self.assertGreater(len(keywords.prompt_reference()), 1000)


if __name__ == "__main__":
    unittest.main()
