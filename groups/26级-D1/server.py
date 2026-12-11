#!/usr/bin/env python3
"""文档问答的网页版：只用标准库 http.server，不装任何第三方包。

启动：
    python server.py                     # http://127.0.0.1:8000
    python server.py --port 8080         # 端口被占用时换一个
    python server.py --host 0.0.0.0      # 同局域网的其他电脑也能打开（会提示风险）

接口（前端 web/app.js 就调这两个）：
    GET  /api/status     当前索引和模型状态
    POST /api/ask        {"question": "...", "top_k": 3}
"""

import argparse
import json
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import ask

HERE = Path(__file__).resolve().parent
WEB_DIR = HERE / "web"
MAX_QUESTION = 500
STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
}

# 索引只在启动时读一次；index.json 被重建后按修改时间自动重读
_cache = {"mtime": None, "index": None}


def current_index():
    path = HERE / "index.json"
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    if _cache["mtime"] != mtime:
        loaded = ask.load_index()
        _cache["index"] = loaded
        _cache["mtime"] = mtime
    return _cache["index"]


def status():
    index = current_index()
    has_key = bool(os.environ.get("LLM_API_KEY", "").strip())
    return {
        "ready": index is not None,
        "files": len(index.get("files", [])) if index else 0,
        "root": index.get("root") if index else None,
        "mode": "llm" if has_key else "extractive",
        "model": None if not has_key else os.environ.get("LLM_MODEL", "deepseek-chat"),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "DocQA/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s  %s\n" % (self.log_date_time_string(), fmt % args))

    # ---------- 发送 ----------
    def send_json(self, payload, status=HTTPStatus.OK):
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def send_file(self, path: Path):
        try:
            raw = path.read_bytes()
        except OSError:
            self.send_json({"error": "文件不存在"}, HTTPStatus.NOT_FOUND)
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", STATIC_TYPES.get(path.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    # ---------- 路由 ----------
    def do_GET(self):
        route = urlparse(self.path).path
        if route in ("/", "/index.html"):
            self.send_file(WEB_DIR / "index.html")
        elif route in ("/style.css", "/app.js"):
            self.send_file(WEB_DIR / route.lstrip("/"))
        elif route == "/api/status":
            self.send_json(status())
        elif route.startswith("/api/"):
            self.send_json({"error": "没有这个接口"}, HTTPStatus.NOT_FOUND)
        else:
            self.send_json({"error": "没有这个页面"}, HTTPStatus.NOT_FOUND)

    def do_POST(self):
        route = urlparse(self.path).path
        if route != "/api/ask":
            self.send_json({"error": "没有这个接口"}, HTTPStatus.NOT_FOUND)
            return

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > 64 * 1024:
            self.send_json({"error": "请求体为空或太大"}, HTTPStatus.BAD_REQUEST)
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self.send_json({"error": "请求体不是合法 JSON"}, HTTPStatus.BAD_REQUEST)
            return
        if not isinstance(payload, dict):
            # 数组、字符串也是合法 JSON，但没有 .get；不拦会抛 AttributeError，连接被直接关掉
            self.send_json({"error": "请求体必须是 JSON 对象，例如 {\"question\": \"结课报告几页\"}"},
                           HTTPStatus.BAD_REQUEST)
            return

        question = str(payload.get("question", "")).strip()
        if not question:
            self.send_json({"error": "问题不能为空"}, HTTPStatus.BAD_REQUEST)
            return
        if len(question) > MAX_QUESTION:
            self.send_json({"error": f"问题太长，控制在 {MAX_QUESTION} 字以内"}, HTTPStatus.BAD_REQUEST)
            return
        try:
            top_k = int(payload.get("top_k", 3))
        except (TypeError, ValueError):
            top_k = 3
        top_k = max(1, min(top_k, 5))

        index = current_index()
        if index is None:
            self.send_json({"error": "缺少 index.json，先运行：python minisearch.py index docs/"}, HTTPStatus.SERVICE_UNAVAILABLE)
            return

        use_llm = status()["mode"] == "llm"
        result = ask.answer(question, index, top_k=top_k, use_llm=use_llm)
        if result["error"]:
            self.send_json({"error": result["error"], "sources": result["sources"]}, HTTPStatus.BAD_GATEWAY)
            return
        self.send_json(result)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="server")
    parser.add_argument("--host", default="127.0.0.1", help="绑定地址，默认只允许本机")
    parser.add_argument("--port", type=int, default=8000, help="端口，默认 8000")
    args = parser.parse_args(argv)

    if current_index() is None:
        print("警告：没找到 index.json，网页能打开但提问会报错。", file=sys.stderr)
        print("      先运行：python minisearch.py index docs/", file=sys.stderr)

    state = status()
    print(f"索引：{state['files']} 个文件；"
          f"模式：{'调用模型（' + str(state['model']) + '）' if state['mode'] == 'llm' else '离线抽取（没设 LLM_API_KEY，用原文回答）'}",
          flush=True)
    if args.host not in ("127.0.0.1", "localhost"):
        print(f"注意：绑定到 {args.host}，同一网络的人都能访问；演示完记得关掉。", file=sys.stderr)

    try:
        server = ThreadingHTTPServer((args.host, args.port), Handler)
    except OSError as exc:
        print(f"端口 {args.port} 起不来（{exc}）。换一个：python server.py --port 8080", file=sys.stderr)
        return 1

    print(f"打开 http://{args.host}:{args.port}/    Ctrl+C 退出", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
