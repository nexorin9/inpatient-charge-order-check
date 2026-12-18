"""本地 OpenAI-compatible 协议替身（仅在 tests/ 数据层）。

实现 /v1/chat/completions 的六种情形：正常结构化响应、超时、4xx、5xx、断连、部分响应。
产品代码不引用本模块；本替身只用于协议兼容性测试，不是最终对接方式。
"""

from __future__ import annotations

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

VALID_VERDICT = {
    "verdict_label": "no_action",
    "severity": "warning",
    "evidence_refs": ["R5@domain/rules/医保违规负面清单.md#L1"],
    "reason": "协议替身返回",
    "confidence": 0.9,
}


def make_handler(mode: str = "ok"):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length) or b"{}") if length else {}
            assert "model" in body and "messages" in body and "response_format" in body

            if mode == "bad_json":
                content = "{not json"
            elif mode == "schema_mismatch":
                content = json.dumps({"verdict_label": "越界标签", "severity": "error", "evidence_refs": []})
            else:
                content = json.dumps(VALID_VERDICT, ensure_ascii=False)

            if mode == "http_400":
                self.send_response(400); self.end_headers(); self.wfile.write(b'{"error":"bad"}'); return
            if mode == "http_500":
                self.send_response(500); self.end_headers(); self.wfile.write(b'{"error":"down"}'); return
            if mode == "timeout":
                time.sleep(2); return
            if mode == "disconnect":
                self.connection.close(); return

            payload = {"choices": [{"message": {"content": content}}]}
            if mode == "partial":
                raw = json.dumps(payload, ensure_ascii=False)[:40]  # 截断响应
            else:
                raw = json.dumps(payload, ensure_ascii=False)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(raw.encode("utf-8"))

        def log_message(self, *args):
            pass

    return Handler


class StubServer:
    """上下文管理的协议替身服务器。"""

    def __init__(self, mode: str = "ok") -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(mode))
        self.thread = Thread(target=self.server.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}/v1"

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
