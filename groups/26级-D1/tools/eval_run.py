#!/usr/bin/env python3
"""跑 eval.md 里的 20 条评测，填回「实际 / 判定 / 延迟」三列，并算出三个指标。

用法：
    python tools/eval_run.py                 # 调模型跑（需要 LLM_API_KEY）
    python tools/eval_run.py --no-llm        # 离线抽取跑，不花钱
    python tools/eval_run.py --only 3,7,12   # 只跑某几条
    python tools/eval_run.py --dry-run       # 只解析不跑，检查表格格式

判定规则写在 eval.md 的「期望」列：
    要点文字｜要点文字 @docs/任务书-结课-交付.md:53
    · 「｜」分开的每个要点都必须出现在答案里（去空白后子串匹配）
    · 「@」后面是出处，答案的 sources 里有一个对上就算过；不写就不查出处
    · 拒答题的期望写「拒答」，答案含「文档里没有」且没有调模型才算过

结果落两份：
    eval.md           三列填好，结果段落重写
    eval-results.json 原始数据，报告里的数字从这里取
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
GROUP = HERE.parent
EVAL_MD = GROUP / "eval.md"
RESULT_JSON = GROUP / "eval-results.json"
ASK = GROUP / "ask.py"
REFUSAL = "拒答"
NO_ANSWER = "文档里没有"
START = "<!-- 结果开始：下面由 tools/eval_run.py 生成，别手改 -->"
END = "<!-- 结果结束 -->"


def parse_table(text):
    """读出 eval.md 里那张表：返回 (表头前的行, 表头行, 行列表, 表后的行)。"""
    lines = text.splitlines()
    head_idx = next((i for i, line in enumerate(lines)
                     if line.strip().startswith("|") and "问题" in line), None)
    if head_idx is None:
        raise SystemExit("eval.md 里没找到评测表（表头要含「问题」列）")
    rows = []
    i = head_idx + 2                       # 跳过表头和 |---|---| 分隔行
    while i < len(lines) and lines[i].strip().startswith("|"):
        cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
        if len(cells) >= 4:
            rows.append(cells)
        i += 1
    return lines[:head_idx], lines[head_idx], rows, lines[i:]


def split_expected(cell):
    """「要点｜要点 @出处1 @出处2」→ (要点列表, 出处列表)。"""
    refs = re.findall(r"@([\w./\-]+:\d+)", cell)
    body = re.sub(r"@[\w./\-]+:\d+", "", cell)
    points = [p.strip() for p in body.split("｜") if p.strip()]
    return points, refs


def normalize(text):
    return re.sub(r"\s+", "", text or "").lower()


def kind_of(row_type, expected):
    """把表里的「类型」列归成三类：拒答 / 边界 / 能答。"""
    if "拒答" in row_type or expected.strip() == REFUSAL:
        return "refusal"
    if "边界" in row_type:
        return "boundary"
    return "answerable"


def judge(row_type, expected, answer, sources):
    """返回 (是否通过, 原因)。"""
    points, refs = split_expected(expected)
    if kind_of(row_type, expected) == "refusal":
        if NO_ANSWER in answer:
            return True, "按规则拒答"
        return False, "该拒答但给了答案"

    missing = [p for p in points if normalize(p) not in normalize(answer)]
    if missing:
        return False, "缺要点：" + "、".join(missing[:3])
    if refs:
        # 出处要精确到行：s == r，或 s 是「r + 冒号 + 行号」。
        # 直接用 startswith(r) 会让 docs/a.md:1 误配 docs/a.md:16，假通过。
        hit = [r for r in refs if any(s == r or s.startswith(r + ":") for s in sources)]
        if not hit:
            return False, f"出处没对上（要 {'/'.join(refs[:2])}）"
    return True, "要点齐、出处对"


def run_one(question, no_llm, timeout):
    cmd = [sys.executable, str(ASK), "ask", question, "--json"]
    if no_llm:
        cmd.append("--no-llm")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    started = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=timeout, env=env)
    latency = time.perf_counter() - started
    if proc.returncode != 0:
        return None, latency, (proc.stderr or "").strip().splitlines()[-1:] or ["退出码 %d" % proc.returncode]
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        return None, latency, ["--json 输出不是合法 JSON：" + proc.stdout[:120]]
    return data, latency, []


def cell(text, width=48):
    """把答案塞进表格单元格：去换行、去竖线、截断。"""
    flat = re.sub(r"\s+", " ", text or "").strip().replace("|", "／")
    return flat if len(flat) <= width else flat[:width] + "…"


def summary(results):
    answerable = [r for r in results if r["kind"] == "answerable"]
    refusals = [r for r in results if r["kind"] == "refusal"]
    boundary = [r for r in results if r["kind"] == "boundary"]
    ok_a = sum(1 for r in answerable if r["pass"])
    ok_r = sum(1 for r in refusals if r["pass"])
    lat = [r["latency"] for r in results if r["latency"] is not None]
    return {
        "total": len(results),
        "answerable": len(answerable),
        "answerable_pass": ok_a,
        "answer_accuracy": round(ok_a / len(answerable), 3) if answerable else 0.0,
        "refusal": len(refusals),
        "refusal_pass": ok_r,
        "refusal_rate": round(ok_r / len(refusals), 3) if refusals else 0.0,
        "boundary": len(boundary),
        "boundary_pass": sum(1 for r in boundary if r["pass"]),
        "avg_latency": round(sum(lat) / len(lat), 2) if lat else 0.0,
        "failed": [r["no"] for r in results if not r["pass"]],
    }


def render_table(header, rows, results):
    by_no = {r["no"]: r for r in results}
    out = [header, "|---|---|---|---|---|---|---|"]
    for cells in rows:
        no = cells[0]
        r = by_no.get(no)
        # 没跑的行走 --only 时，保留表里原有的「实际 / 判定 / 延迟」，不要冲成 —
        prev = (cells + ["", "", ""])[4:7]
        actual = cell(r["answer"], 44) if r else (prev[0] or "—")
        verdict = ("过" if r["pass"] else "没过") if r else (prev[1] or "—")
        if r:
            latency = f"{r['latency']:.1f}s" if r["latency"] is not None else "—"
        else:
            latency = prev[2] or "—"
        base = (cells + ["", "", ""])[:4]
        out.append("| " + " | ".join(base + [actual, verdict, latency]) + " |")
    return out


def render_summary(meta, stats, results):
    mode = "调模型" if meta["mode"] == "llm" else "离线抽取（--no-llm）"
    lines = [
        START,
        "",
        f"跑法：`python tools/eval_run.py{' --no-llm' if meta['mode'] != 'llm' else ''}`"
        f"（{mode}，{meta['when']}）",
        "",
        "| 指标 | 数值 | 说明 |",
        "|---|---|---|",
        f"| 能答准确率 | {stats['answerable_pass']}/{stats['answerable']} = {stats['answer_accuracy']:.0%} "
        "| 期望要点全部出现且出处对得上 |",
        f"| 拒答率 | {stats['refusal_pass']}/{stats['refusal']} = {stats['refusal_rate']:.0%} "
        "| 资料里没有的，回答「文档里没有」 |",
        f"| 边界通过 | {stats['boundary_pass']}/{stats['boundary']} "
        "| 空文件、非 UTF-8 文件、长问题不崩 |",
        f"| 平均延迟 | {stats['avg_latency']} 秒 | 一次 ask 的端到端时间，含检索和模型 |",
        "",
    ]
    if stats["failed"]:
        lines.append("没过的：" + "、".join(f"#{n}" for n in stats["failed"]))
        for r in results:
            if not r["pass"]:
                lines.append(f"- #{r['no']} {r['question']} → {r['reason']}")
    else:
        lines.append("20 条全过。")
    lines += ["", END]
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(prog="eval_run")
    parser.add_argument("--no-llm", action="store_true", help="离线抽取模式，不调模型")
    parser.add_argument("--only", default="", help="只跑指定编号，逗号分隔，例如 3,7,12")
    parser.add_argument("--dry-run", action="store_true", help="只解析表格，不提问")
    parser.add_argument("--timeout", type=int, default=90, help="单条超时秒数，默认 90")
    parser.add_argument("--write", action="store_true", help="把结果写回 eval.md 和 eval-results.json")
    args = parser.parse_args(argv)

    text = EVAL_MD.read_text(encoding="utf-8")
    before, header, rows, after = parse_table(text)

    all_rows = rows                  # --only 只影响「跑哪些」，写回仍按整表来
    wanted = {s.strip() for s in args.only.split(",") if s.strip()}
    if wanted:
        rows = [r for r in rows if r[0] in wanted]
        if not rows:
            print(f"--only 没对上任何编号：{args.only}", file=sys.stderr)
            return 2

    print(f"解析到 {len(rows)} 条评测，模式：{'离线抽取' if args.no_llm else '调模型'}")
    if args.dry_run:
        for r in rows:
            points, refs = split_expected(r[3])
            print(f"  #{r[0]:>2} [{r[1]}] {r[2]}  →  {points} {refs}")
        return 0

    results = []
    for cells in rows:
        no, kind, question, expected = cells[0], cells[1], cells[2], cells[3]
        data, latency, err = run_one(question, args.no_llm, args.timeout)
        if data is None:
            results.append({"no": no, "type": kind, "kind": kind_of(kind, expected), "question": question,
                            "expected": expected, "answer": "", "sources": [], "latency": latency,
                            "pass": False, "reason": "跑挂了：" + " ".join(err)})
            print(f"  #{no:>2} 跑挂  {question}")
            continue
        passed, reason = judge(kind, expected, data["answer"], data["sources"])
        results.append({"no": no, "type": kind, "kind": kind_of(kind, expected), "question": question,
                        "expected": expected, "answer": data["answer"], "sources": data["sources"],
                        "latency": data["latency"] if data["latency"] else latency,
                        "mode": data.get("mode"), "tokens": data.get("tokens"),
                        "pass": passed, "reason": reason})
        print(f"  #{no:>2} {'过 ' if passed else '没过'} {question}  {reason}")

    stats = summary(results)
    stats["mode"] = "extractive" if args.no_llm else "llm"
    meta = {"mode": stats["mode"], "when": time.strftime("%Y-%m-%d %H:%M")}

    print("\n能答 {answerable_pass}/{answerable} = {accuracy:.0%}；拒答 {refusal_pass}/{refusal} = "
          "{rate:.0%}；边界 {boundary_pass}/{boundary}；平均延迟 {latency}s".format(
              accuracy=stats["answer_accuracy"], rate=stats["refusal_rate"],
              latency=stats["avg_latency"], **stats))

    if args.write:
        if wanted:
            print(f"注意：--only 只跑了 {len(rows)} 条，写回时其余行保留原结果；结果段只统计跑过的行",
                  file=sys.stderr)
        table = render_table(header, all_rows, results)
        keep = []
        for line in after:
            if line.startswith("## 结果"):
                break                  # 旧的结果段整段丢掉，重新生成
            keep.append(line)
        while keep and not keep[-1].strip():
            keep.pop()
        new_text = "\n".join(before + table + keep) + "\n\n## 结果\n\n" + "\n".join(
            render_summary(meta, stats, results)) + "\n"
        EVAL_MD.write_text(new_text, encoding="utf-8", newline="\n")
        RESULT_JSON.write_text(json.dumps({"meta": meta, "stats": stats, "results": results},
                                          ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8", newline="\n")
        print(f"已写回：{EVAL_MD.name}、{RESULT_JSON.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
