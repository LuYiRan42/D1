# 接口说明（v2：CLI + 网页）

> 这个文件是「插座规格」：网页、评测脚本都按这里的输入输出接。
> 本文所有「实际输出」都来自真跑，不是凭记忆写的。

## 一、环境变量

| 变量 | 必填 | 默认值 | 说明 |
|---|---|---|---|
| `LLM_API_KEY` | 是 | 无 | 模型服务的 key，只放环境变量，禁止进代码和仓库 |
| `LLM_BASE_URL` | 否 | `https://api.deepseek.com` | 任何 OpenAI 兼容服务都能填 |
| `LLM_MODEL` | 否 | `deepseek-chat` | 模型名，按服务商文档填 |

不设 `LLM_API_KEY` 也能用：加 `--no-llm`（网页里自动切换），答案改成从检索到的原文里摘一句。

## 二、命令行输入

```powershell
python ask.py ask "<问题>" [--json] [--top-k 3] [--index <索引路径>] [--no-llm] [--offline]
```

| 参数 | 类型 | 默认 | 含义 |
|---|---|---|---|
| `question` | 字符串 | 必填 | 用户的问题 |
| `--json` | 开关 | 关 | 输出 JSON，给程序读 |
| `--top-k` | 整数 | 3 | 取前几段资料拼进 Prompt |
| `--index` | 路径 | 脚本目录下的 `index.json` | 索引文件位置；给了相对路径就按当前目录解析 |
| `--no-llm` | 开关 | 关 | 不调模型，检索到什么就用原句回答（不需要 key） |
| `--offline` | 开关 | 关 | 不联网，只打印将要发送的 Prompt（调试用） |

## 三、命令行输出

### 3.1 正常回答（文本）

```
现场会抽 3 行代码来讲。出处：docs/任务书-结课-交付.md:47

来源：docs/任务书-结课-交付.md:47、docs/任务书-结课-交付.md:62、docs/任务书-W2-组队与索引.md:145
```

### 3.2 正常回答（`--json`）

```json
{
  "question": "网页默认开在哪个地址？",
  "answer": "- 起网页：`python server.py`，默认地址 `http://127.0.0.1:8000/`。（摘自 docs/常见问题.md:51）",
  "sources": ["docs/常见问题.md:51", "docs/任务书-W2-组队与索引.md:46", "docs/常见问题.md:14"],
  "latency": 0.31,
  "tokens": null,
  "mode": "extractive"
}
```

- `latency`：秒，保留两位小数。
- `tokens`：模型没返回 usage（或离线模式）时为 `null`，不省略字段。
- `mode`：`"llm"` 走模型；`"extractive"` 是 `--no-llm` 的抽取式回答。
- 调用失败时 `answer` 为空串，`error` 字段给出原因（文本模式打在 stderr）。

### 3.3 拒答（检索零命中）

```
文档里没有
```
不调用 API，退出码 0；`--json` 时为：

```json
{
  "question": "食堂几点开门",
  "answer": "文档里没有",
  "sources": [],
  "latency": 0.0,
  "tokens": null,
  "mode": "llm"
}
```

`question` 是问题原样回显（正常回答和拒答都有这一项），方便脚本把输出和问题对上；
`sources` 为空数组、`tokens` 为 `null`，字段不省略。

## 四、网页接口

`python server.py [--host 127.0.0.1] [--port 8000]` 起服务，默认只监听本机。

### 4.1 `GET /api/status`

```json
{"ready": true, "files": 8, "root": "docs/", "mode": "extractive", "model": "deepseek-chat"}
```

- `ready`：索引文件存在且能读；`false` 时页面提示先建索引。
- `mode`：没配 key 时为 `"extractive"`，配了为 `"llm"`。
- 索引改过不用重启，服务按 `index.json` 的修改时间自动重读。

### 4.2 `POST /api/ask`

请求：

```json
{"question": "结课报告每人几页？", "top_k": 3}
```

响应（200）：字段与 3.2 的 JSON 完全一致，多一个 `error`（正常时为 `null`）。

| 状态码 | 情况 | body |
|---|---|---|
| 400 | 问题为空 / 超过 500 字 | `{"error": "问题不能为空"}` |
| 502 | 模型调用失败（缺 key、401、超时、空返回） | `{"error": "<原因>"}` |
| 200 | 正常回答或拒答 | 见上 |

`top_k` 会被夹在 1–5 之间，乱传不会把整份语料塞进 Prompt。

## 五、退出码

| 码 | 含义 |
|---|---|
| 0 | 正常回答，或正确拒答（文档里没有） |
| 1 | 环境/业务错误：缺 key、缺索引、网络失败、模型报错、空返回、端口被占 |
| 2 | 命令行用法错误（argparse 自动） |

## 六、错误与实测输出

| 情况 | 实际输出（stderr） | 退出码 |
|---|---|---|
| 没设 key | `缺少 LLM_API_KEY。设置方法：` + PowerShell / CMD 两行 + 「key 不要写进代码」 | 1 |
| 没跑 index | `缺少 index.json，请先运行：python minisearch.py index docs/` | 1 |
| index 损坏 | `index.json 读取失败：<原因>` | 1 |
| key 无效（401） | `401：key 无效或已过期，检查 LLM_API_KEY` | 1 |
| 请求过频（429） | `429：请求太频繁，等一会儿再试` | 1 |
| 5xx / 超时 | 自动重试 1 次；仍失败 → `重试后仍失败：500：服务端错误` | 1 |
| 返回空内容 | `模型返回了空内容，请重试或换一个模型` | 1 |
| 返回格式异常 | `返回格式看不懂：<前 300 字>` | 1 |
| 环境变量含中文（照抄了「你的key」占位符） | `环境变量 LLM_API_KEY 里有非 ASCII 字符，请求发不出去。` + 常见原因 + 正确写法示例 | 1 |

## 七、两条硬约束（实现已遵守）

1. **数据库里没有就不调 API**：`find_passages()` 返回空列表时直接拒答，节省一次调用，也避免模型硬编。
2. **出处是拼进去的，不是模型猜的**：Prompt 里每段资料都带 `file:line`，模型只负责引用，不负责定位。

## 八、评测脚本

`python tools/eval_run.py` 解析 `eval.md` 的表格，逐条 `subprocess` 调 `ask.py --json`，按「要点是否出现 + 出处是否对上」判分，`--write` 时把「实际 / 判定 / 延迟」三列和文件末尾的结果段写回 `eval.md`，同时落一份 `eval-results.json`：

```json
{"meta": {"mode": "llm", "time": "2026-12-07 12:35"},
 "stats": {"answerable": [9, 12], "refusal": [5, 5], "boundary": [2, 3], "avg_latency": 1.74},
 "results": [{"no": "1", "kind": "answerable", "pass": false, "reason": "缺要点：4 页", "sources": [...]}]}
```

## 九、已知限制

- 检索是关键词两字组合 + IDF 加权，同义改写可能搜不到（见 eval.md 的失败案例）。
- 一段资料只取命中行本身，不含上下文，跨段落的答案可能拼不出来。
- 中文不分词，短于 2 个字的问题会退化成整句匹配。
