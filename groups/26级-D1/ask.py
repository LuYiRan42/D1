"""文档问答：检索 index.json -> 取前几条原文 -> 交给大模型 -> 回答 + 出处。

只依赖 index.json（W2 的产物）和三个环境变量：
    LLM_API_KEY   必填（--no-llm 时可省略）
    LLM_BASE_URL  选填，默认 https://api.deepseek.com
    LLM_MODEL     选填，默认 deepseek-chat

用法：
    python ask.py ask "结课报告每人几页？"
    python ask.py ask "结课报告每人几页？" --json
    python ask.py ask "结课报告每人几页？" --no-llm    # 不联网，用原文抽取回答
    python ask.py ask "结课报告每人几页？" --offline   # 只打印将要发送的 Prompt
"""

import argparse
import json
import math
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

# 脚本所在目录：index.json 和 docs/ 都相对它来找，从哪个目录调用都能跑
HERE = Path(__file__).resolve().parent

SYSTEM_PROMPT = """你是一个只根据资料回答问题的助手。三条硬规则：
1. 只根据下面给出的资料回答，不许用你自己的知识补充；
2. 每个结论后面标出处，格式为 file:line，例如 docs/招新.md:12；
3. 资料里没有答案时，只回答「文档里没有」，不许编造。"""

# 中文两字组合里出现这些词就不算关键词，避免「什么」「怎么」把无关行捞出来
STOP_GRAMS = {
    "什么", "怎么", "如何", "为什", "哪些", "哪个", "是否", "可以", "请问", "一下",
    "我们", "他们", "这个", "那个", "多少", "几个", "需要", "应该", "是不", "不是",
    "有没", "没有", "里写", "写了", "么写", "怎样", "为什", "时候", "哪一", "一个",
}

# 优先级：英文词比中文两字组合更具体，权重高一点
WEIGHT_WORD = 2.0
WEIGHT_GRAM = 1.0
# 同一份文件最多取几行，避免 3 条资料全来自同一段
MAX_LINES_PER_FILE = 2

# 「没装 requests」这条提示只打一次，重试时不重复刷屏
_WARNED_URLLIB = False


class ApiError(Exception):
    """调用模型时的可读错误，打印信息而不是抛 traceback。"""


def load_index(path=None):
    index_path = Path(path) if path else HERE / "index.json"
    if not index_path.exists():
        print("缺少 index.json，请先运行：python minisearch.py index docs/", file=sys.stderr)
        return None
    try:
        return json.loads(index_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        print(f"index.json 读取失败：{exc}", file=sys.stderr)
        return None


def keywords(question):
    """把问题拆成英文词 + 中文两字组合，给检索用。"""
    low = question.lower()
    words = re.findall(r"[a-z0-9_]{2,}", low)
    cjk = re.sub(r"[^\u4e00-\u9fff]", "", low)
    grams = [cjk[i:i + 2] for i in range(len(cjk) - 1)]
    grams = [g for g in grams if g not in STOP_GRAMS]

    out, seen = [], set()
    for token in words + grams:
        if token not in seen:
            seen.add(token)
            out.append(token)
    return out


def _token_weights(all_lines, tokens):
    """按「出现这个关键词的行数」反推权重：越少见的词越能定位答案。

    「结课」「报告」这种词几乎每行都有，问「几页」时它们帮不上忙；
    反过来「几页」「截止」只在一两行出现，命中就该加分。这就是 IDF 的简化版。
    语料里一次都没出现的词直接丢掉：它匹配不到任何行，留着只会稀释别的词。
    """
    total = max(len(all_lines), 1)
    weights = {}
    for token in tokens:
        df = sum(1 for line in all_lines if token in line)
        if df:
            weights[token] = math.log(1 + total / (1 + df))
    return weights


def _score_line(line, tokens, weights, title):
    """给一行打分：关键词种类覆盖率为主，命中个数为辅，再按 rarity 加权。

    第一版只数「命中几个关键词」，一句又长又泛的话就能压过短而准的那一行；
    第二版改成覆盖率，长的行又占便宜。现在：覆盖率 × IDF 权重，长行扣分。
    """
    low = line.lower()
    matched = [token for token in tokens if token in low]
    if not matched:
        return 0.0
    total_weight = sum(weights.values()) or 1.0
    coverage = sum(weights.get(t, 0.0) for t in matched) / total_weight
    score = 4.0 * coverage + 0.25 * len(matched)
    if any(token in title for token in matched):
        score += 0.2                  # 文件名里出现的词，多半就是这份文档的主题
    score -= min(len(line), 200) / 2000   # 同样覆盖率下，短行更像答案
    return score


def _target_files(index, question):
    """问题里点名了某个文件（docs/xxx.md）时，只在这一份里找。

    返回要查的文件路径集合；问题没点名文件返回 None。
    点名的文件不在索引里就返回空集合——等于「这份文档我没读过」，检索结果为空，
    上层会直接回「文档里没有」，而不是拿别的文件凑数。
    """
    named = re.findall(r"[\w./\\\-]+\.(?:txt|md)", question)
    if not named:
        return None
    known = [item["path"].replace("\\", "/") for item in index.get("files", [])]
    shown_root = str(index.get("root", "")).replace("\\", "/").strip("/")
    keep = set()
    for name in named:
        want = name.replace("\\", "/")
        if want.startswith("./"):
            want = want[2:]
        # 用户常照文档写完整路径（docs/常见问题.md），而索引里存的是相对根目录的路径；
        # 不剥掉这层前缀，点名的文件会被当成「不在索引里」直接拒答
        if shown_root and want.startswith(shown_root + "/"):
            want = want[len(shown_root) + 1:]
        hit = [p for p in known
               if p == want or p.endswith("/" + want) or Path(p).name == want]
        if not hit:
            return set()
        keep.update(hit)
    return keep


def retrieve(index, question, top_k=3):
    """回到源文件取命中行，返回 [(路径, 行号, 原文, 分数)]，按分数降序。

    两路召回：主路按分数取前几条；再补一条「最罕见关键词命中的最好那行」。
    因为问题里常见的主题词（结课/报告）几乎每行都有，光按总分排，答案那一行
    常常挤不进前 3；而答案往往就在最罕见的那个词（几页/截止/补交）旁边。
    """
    tokens = keywords(question)
    if not tokens:
        return []
    shown_root = str(index.get("root", "docs")).rstrip("/\\")
    root = Path(shown_root)
    if not root.is_absolute():
        root = HERE / root            # index 里存的是相对路径，按脚本所在目录解析

    targets = _target_files(index, question)
    if targets is not None and not targets:
        return []                     # 点名的文件不在索引里

    lines = []                        # [(路径, 行号, 原文, 小写路径)]
    for item in index.get("files", []):
        shown_key = item["path"].replace("\\", "/")
        if targets is not None and shown_key not in targets:
            continue
        path = root / item["path"]
        try:
            raw = path.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue                  # 读不了的文件跳过，不影响整次检索
        shown = f"{shown_root}/{item['path']}"
        for no, line in enumerate(raw, start=1):
            if line.strip():
                lines.append((shown, no, line.strip(), shown.lower()))
    if not lines:
        return []

    sources = [row for row in lines if any(token in row[2].lower() for token in tokens)]
    if not sources:
        return []

    weights = _token_weights([s[2].lower() for s in sources], tokens)
    if not weights:
        return []                     # 问到的词一个都不在文档里，直接拒答

    scored = []
    for shown, no, text, title in sources:
        score = _score_line(text, tokens, weights, title)
        if score > 0:
            scored.append((score, shown, no, text))
    scored.sort(key=lambda r: (-r[0], r[1], r[2]))

    # 同一份文件最多留两行，避免 3 条资料全来自同一段
    picked, per_file = [], {}
    for row in scored:
        if per_file.get(row[1], 0) >= MAX_LINES_PER_FILE:
            continue
        per_file[row[1]] = per_file.get(row[1], 0) + 1
        picked.append(row)

    # 最罕见的那个词，命中的最好那行强制占一个名额：
    # 「结课报告」这种词每行都有，光按总分排，答案行常被挤到第 4 名之后。
    final = picked[:max(top_k - 1, 0)]
    if top_k > 1:
        rarest = max(weights, key=weights.get)   # 权重最大的词 = 最罕见
        if not any(rarest in row[3].lower() for row in final):
            for row in scored:
                if rarest in row[3].lower() and (row[1], row[2]) not in {(r[1], r[2]) for r in final}:
                    final.append(row)
                    break
    for row in picked:
        if len(final) >= top_k:
            break
        if (row[1], row[2]) not in {(r[1], r[2]) for r in final}:
            final.append(row)

    return [(path, no, text, round(score, 3)) for score, path, no, text in final[:top_k]]



def find_passages(index, question, top_k=3):
    """兼容旧调用：只返回 (路径, 行号, 原文)。"""
    return [(path, no, text) for path, no, text, _ in retrieve(index, question, top_k)]


def build_messages(question, passages):
    material = "\n\n".join(f"[{i}] {path}:{no}\n{text}" for i, (path, no, text) in enumerate(passages, start=1))
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"资料：\n{material}\n\n问题：{question}"},
    ]


def extractive_answer(passages):
    """没有模型时，直接把最相关的那行原文当答案，出处照列。

    能回答「在哪写着」这类问题，但不会概括、不会跨行合并，所以只是兜底。
    """
    path, no, text = passages[0][:3]
    return f"{text}（摘自 {path}:{no}）"


def _post_json(url, headers, body, timeout):
    """发一次 HTTP POST。有 requests 就用 requests，没有就退回标准库 urllib。"""
    try:
        import requests
    except ImportError:
        requests = None

    if requests is not None:
        try:
            resp = requests.post(url, headers=headers, json=body, timeout=timeout)
        except requests.exceptions.Timeout:
            raise TimeoutError("请求超时")
        except requests.exceptions.ConnectionError:
            raise ConnectionError("连不上服务器")
        try:
            return resp.status_code, resp.json()
        except ValueError:
            return resp.status_code, {}

    global _WARNED_URLLIB
    if not _WARNED_URLLIB:
        print("提示：没装 requests，本次用标准库 urllib；建议 pip install -r requirements.txt", file=sys.stderr)
        _WARNED_URLLIB = True
    raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=raw, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            payload = {}
        return exc.code, payload
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, socket.timeout):
            raise TimeoutError("请求超时")
        raise ConnectionError("连不上服务器")
    except socket.timeout:
        raise TimeoutError("请求超时")


def call_llm(messages, timeout=30):
    """发一次请求；超时、连接失败、5xx 各重试一次。"""
    key = os.environ.get("LLM_API_KEY", "").strip()
    if not key:
        print("缺少 LLM_API_KEY。设置方法：", file=sys.stderr)
        print('  PowerShell:  $env:LLM_API_KEY="你的key"', file=sys.stderr)
        print("  CMD:         set LLM_API_KEY=你的key", file=sys.stderr)
        print("  （key 不要写进代码，也不要提交进仓库）", file=sys.stderr)
        raise ApiError("缺少 LLM_API_KEY")

    base = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com").strip().rstrip("/")
    model = os.environ.get("LLM_MODEL", "deepseek-chat").strip()

    # 环境变量里混进中文时（最常见：把文档里的「你的key」占位符原样粘进来），
    # HTTP 头按 latin-1 编码会直接抛 UnicodeEncodeError，报错完全看不懂。这里先挡掉。
    for label, value in (("LLM_API_KEY", key), ("LLM_BASE_URL", base), ("LLM_MODEL", model)):
        if not value.isascii():
            shown = value if len(value) <= 12 else value[:12] + "…"
            print(f"环境变量 {label} 里有非 ASCII 字符，请求发不出去。", file=sys.stderr)
            print("  最常见的原因是照抄了文档里的占位符（比如「你的key」），或者多粘了中文说明。", file=sys.stderr)
            print(f"  当前值：{shown}", file=sys.stderr)
            print("  请换成服务商给的真实值，例如：", file=sys.stderr)
            print('    $env:LLM_API_KEY="sk-xxxxxxxxxxxxxxxx"', file=sys.stderr)
            raise ApiError(f"环境变量 {label} 不是 ASCII")

    url = f"{base}/chat/completions"
    body = {"model": model, "messages": messages, "temperature": 0}
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

    last_error = None
    for attempt in range(2):
        try:
            status, data = _post_json(url, headers, body, timeout)
        except TimeoutError:
            last_error = "请求超时（30 秒）"
        except ConnectionError:
            last_error = "连不上服务器，检查网络或 LLM_BASE_URL"
        else:
            if status == 401:
                raise ApiError("401：key 无效或已过期，检查 LLM_API_KEY")
            if status == 429:
                raise ApiError("429：请求太频繁，等一会儿再试")
            if 500 <= status < 600:
                last_error = f"{status}：服务端错误"
            elif status != 200:
                raise ApiError(f"{status}：{json.dumps(data, ensure_ascii=False)[:200]}")
            else:
                return data
        if attempt == 0:
            time.sleep(1)
    raise ApiError(f"重试后仍失败：{last_error}")


def answer(question, index=None, top_k=3, use_llm=True, timeout=30):
    """命令行和网页共用的一次问答，返回字典而不是打印。

    返回：question / answer / sources / latency / tokens / mode / error
    检索零命中时直接拒答，不调 API（省一次调用，也避免模型硬编）。
    """
    result = {
        "question": question,
        "answer": "",
        "sources": [],
        "latency": 0.0,
        "tokens": None,
        "mode": "llm" if use_llm else "extractive",
        "error": None,
    }
    started = time.perf_counter()
    passages = find_passages(index, question, top_k) if index else []
    result["sources"] = [f"{path}:{no}" for path, no, _ in passages]

    if not passages:
        result["answer"] = "文档里没有"
        result["latency"] = round(time.perf_counter() - started, 2)
        return result

    if not use_llm:
        result["answer"] = extractive_answer(passages)
        result["latency"] = round(time.perf_counter() - started, 2)
        return result

    try:
        data = call_llm(build_messages(question, passages), timeout=timeout)
    except ApiError as exc:
        result["error"] = str(exc)
        result["latency"] = round(time.perf_counter() - started, 2)
        return result

    result["latency"] = round(time.perf_counter() - started, 2)
    try:
        text = (data["choices"][0]["message"]["content"] or "").strip()
    except (KeyError, IndexError, TypeError):
        result["error"] = f"返回格式看不懂：{json.dumps(data, ensure_ascii=False)[:200]}"
        return result
    if not text:
        result["error"] = "模型返回了空内容，请重试或换一个模型"
        return result

    usage = data.get("usage") or {}
    result["tokens"] = {"prompt": usage.get("prompt_tokens"), "completion": usage.get("completion_tokens")}
    result["answer"] = text
    return result


def output(result, as_json):
    payload = {
        "question": result["question"],
        "answer": result["answer"],
        "sources": result["sources"],
        "latency": round(result["latency"], 2),
        "tokens": result["tokens"],
        "mode": result["mode"],
    }
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    print(result["answer"])
    if result["sources"]:
        print()
        print("来源：" + "、".join(result["sources"]))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ask")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ask = sub.add_parser("ask", help="问一个问题")
    p_ask.add_argument("question")
    p_ask.add_argument("--json", action="store_true", help="输出 JSON")
    p_ask.add_argument("--top-k", type=int, default=3, help="取前几条资料，默认 3")
    p_ask.add_argument("--index", default=None, help="索引文件路径，默认用脚本目录下的 index.json")
    p_ask.add_argument("--no-llm", action="store_true", help="不联网，用原文抽取回答（没有 key 也能跑）")
    p_ask.add_argument("--offline", action="store_true", help="不联网，只打印 Prompt（调试用）")

    args = parser.parse_args(argv)

    index = load_index(args.index)
    if index is None:
        return 1

    if args.offline:
        passages = find_passages(index, args.question, args.top_k)
        if not passages:
            output({"question": args.question, "answer": "文档里没有", "sources": [],
                    "latency": 0.0, "tokens": None, "mode": "llm"}, args.json)
            return 0
        messages = build_messages(args.question, passages)
        print("=== 将要发送的 Prompt（--offline，不联网）===")
        print(messages[1]["content"])
        print("\n=== 来源 ===")
        print("、".join(f"{path}:{no}" for path, no, _ in passages))
        return 0

    result = answer(args.question, index, top_k=args.top_k, use_llm=not args.no_llm)
    if result["error"]:
        print(result["error"], file=sys.stderr)
        return 1
    output(result, args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
