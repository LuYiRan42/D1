# 文档问答（minisearch + ask.py + 网页）

一个跑在本地的小工具：把一摞 `.md` / `.txt` 建成本地索引，支持两种用法——

- **查**：`minisearch.py search docs 关键词`，告诉你哪个文件出现几次、第一处原文长什么样；
- **问**：`ask.py ask "结课报告每人几页？"`，先检索、再让大模型只看检索到的几行来回答，并标出处 `docs/xxx.md:12`，资料里没有就回「文档里没有」。

结课阶段加了网页界面（`server.py` + `web/`）、离线兜底（`--no-llm`，没有 key 也能演示）和一套能重复跑的评测（20 条，`tools/eval_run.py`）。
整个项目**只用 Python 标准库**，唯一可选的依赖是 `requests`（没装就走 `urllib`）。

## 目录

```
groups/26级-D1/
  minisearch.py      命令行入口：index / search
  indexer.py         遍历目录、统计每个文件的路径/行数/词数/字数/高频词
  searcher.py        读索引、按关键词计数排序
  ask.py             检索 + 拼 Prompt + 调模型；就是网页背后的那个函数
  server.py          网页服务（标准库 http.server）
  web/               前端：index.html、style.css、app.js
  tools/
    eval_run.py      跑 eval.md 里的 20 条，判分，把结果写回去
    check_eval.py    只检查评测表格式对不对（旧脚本）
    wizard.py        建索引 / 自测的老交互脚本（旧）
  tests/
    test_minisearch.py   12 条单测，一条命令跑完
    fixtures/            空文件、GBK 文件
  docs/              语料：三份任务书 + 常见问题 + notes/scope/intro
  index.json         索引产物（已提交，换机器要重建）
  api.md             接口说明：CLI 的 JSON 输出、网页的两个 HTTP 接口
  eval.md            20 条评测 + 判分口径 + 结果
  runbook.md         交接用：另一组照着做，从零跑到网页能问
  scope.md tests.md review.md 错误处理记录.md 跑通记录.md   前几周的过程文档
```

## 5 分钟跑起来（Windows PowerShell）

```powershell
cd groups\26级-D1

# 1) 建索引（已经提交了 index.json，改过 docs/ 才需要重建）
python minisearch.py index docs

# 2) 查（不用联网）
python minisearch.py search docs 索引

# 3) 问，两种模式
python ask.py ask "现场会抽几行代码来讲？" --no-llm    # 离线抽取式，不联网
$env:LLM_API_KEY="你的key"                             # 在线，走大模型
$env:LLM_BASE_URL="https://api.deepseek.com"
$env:LLM_MODEL="deepseek-chat"
python ask.py ask "现场会抽几行代码来讲？"

# 4) 网页
python server.py            # 浏览器打开 http://127.0.0.1:8000/
python server.py --port 8080

# 5) 测试与评测
python -m unittest discover -s tests -v    # 12 条单测，不联网
python tools/eval_run.py --no-llm          # 20 条评测，离线
python tools/eval_run.py --write           # 20 条评测，真调模型，结果写回 eval.md
```

没有 `python` 命令的机器，用 `py` 或 `开始.bat` 里的菜单。

## 真实输出

```
> python minisearch.py index docs
索引 8 个文件 → index.json
警告：跳过 docs\gbk.txt(UnicodeDecodeError)

> python minisearch.py search docs 索引
docs/常见问题.md: 8
  组里三个人踩过的坑，按「准备环境 → 建索引 → 检索 → 问模型 → 网页 → 评测 → 提交」排。
docs/任务书-W2-组队与索引.md: 4
  git commit -m "W2-D1: 索引与检索"
docs/scope.md: 3
  - 空文件正常索引，记 0 行 0 词 0 字
...

> python minisearch.py search docs 量子
没有找到 "量子"          （退出码 1）

> python ask.py ask "现场会抽几行代码来讲？"
现场会抽 3 行代码来讲。出处：docs/任务书-结课-交付.md:47

来源：docs/任务书-结课-交付.md:47、docs/任务书-结课-交付.md:62

> python ask.py ask "现场会抽几行代码来讲？" --no-llm
现场随机抽 3 行代码，讲不清就重做。（摘自 docs/任务书-结课-交付.md:47）

来源：docs/任务书-结课-交付.md:47、docs/任务书-结课-交付.md:62、docs/任务书-W2-组队与索引.md:145
```

`--json` 给程序读：

```json
{
  "question": "网页默认开在哪个地址？",
  "answer": "- 起网页：`python server.py`，默认地址 `http://127.0.0.1:8000/`。（摘自 docs/常见问题.md:51）",
  "sources": ["docs/常见问题.md:51", "docs/任务书-W2-组队与索引.md:46", "docs/常见问题.md:14"],
  "latency": 0.0,
  "tokens": null,
  "mode": "extractive"
}
```

在线时 `tokens` 是 `{"prompt": 812, "completion": 46}` 这种；离线时是 `null`，`mode` 是 `"extractive"`。

## 它是怎么回答的

1. 读 `index.json`，拿不到就提示先跑 `minisearch.py index docs/`。
2. 把问题切成「英文词 + 中文两字组合」，丢掉「什么/怎么/多少」这类不承载信息的组合。
3. 问题里点名了 `docs/常见问题.md` 这种文件，就只在这个文件里找；点名的文件不在索引里，直接判定「文档里没有」。
4. 每个候选行按**命中词的稀有程度**加权打分（越少见的词越值钱），取前 3 行，同一文件最多 2 行；再强行补一条「最罕见那个词命中的最好的一行」，防止答案被常见的「报告」「结课」挤出去。
5. 一行都没命中 → 直接回「文档里没有」，**不发请求**（省一次调用，也不给模型编的机会）。
6. 命中 → 把 3 行原文连同 `文件:行号` 拼进 Prompt，要求模型只根据资料回答、每个结论标出处、资料没有就说「文档里没有」。
7. 模型超时或 5xx 重试一次；401/429 直接报错不重试；返回空内容给出提示。

## 网页

`python server.py` 起一个本地服务，默认只监听 `127.0.0.1`（别人连不上，也不对外暴露 key 的使用）。

| 接口 | 方法 | 说明 |
|---|---|---|
| `/` | GET | 页面 |
| `/api/status` | GET | 索引文件数、语料目录、当前模式（`llm` / `extractive`） |
| `/api/ask` | POST | `{"question": "...", "top_k": 3}` → `{answer, sources, latency, tokens, mode}` |

- 没有 `LLM_API_KEY` 时页面自动显示「离线抽取」，照样能问、能演示，只是答案是从原文里摘的句子。
- key 只从环境变量读（`LLM_API_KEY`，可选 `LLM_BASE_URL` / `LLM_MODEL`），**要在启动 `server.py` 之前设好**，页面里没有输入框；改了 key 必须重启服务。
- `index.json` 改过不用重启，服务按修改时间自动重读。
- 想给同组的人看，`python server.py --host 0.0.0.0 --port 8080`，然后把 `http://你的IP:8080/` 发过去（本机防火墙要放行）。

## 怎么用自己的文件

1. 把 `.md` / `.txt` 放进 `docs/`（也可以放别的目录）；
2. 重建索引：`python minisearch.py index docs`（换目录就 `python minisearch.py index 你的目录`）；
3. 网页刷新即生效（不用重启），命令行立刻生效。

只认 UTF-8 的 `.md` / `.txt`：PDF / Word 要先转文本，非 UTF-8 的文件会被跳过并打印警告（`docs/gbk.txt` 就是例子）；网页没有上传入口，`server.py` 也没有 `--root` 参数，语料目录来自 `index.json` 里的 `root` 字段。

## 评测结果

20 条 = 12 条能答 + 5 条该拒答 + 3 条边界，题目、期望、逐条判定都在 [eval.md](eval.md)。

| 跑法 | 能答 | 拒答 | 边界 | 平均延迟 |
|---|---|---|---|---|
| 在线（glm-4-flash） | 9/12 = 75% | 5/5 = 100% | 2/3 | 1.74 秒 |
| 离线（`--no-llm`） | 9/12 = 75% | 3/5 = 60% | 2/3 | 0.32 秒 |

两种跑法能答的数一样，说明**掉分不在模型，在检索**：没过的 #1「每人几页」#5「汇报多长时间」#9「index.json 用什么参数」#20，都是那一行没被搜进前 3，模型按规则回了「文档里没有」——它没编，是检索没找到。离线模式拒答只有 3/5，因为「检索到了但资料不够」这种情况只有模型读得出来，抽取式判断不了。

## 退出码

| 码 | 含义 |
|---|---|
| 0 | 正常 |
| 1 | 目录不存在 / 没建索引 / 没匹配到 / 缺 key / 调用失败 / 端口被占 |
| 2 | 参数不对（关键词为空、页面端口参数非法、问题超过 500 字） |

## 已知限制

- 中文不分词（W2 定的：不引第三方分词库），所以「几页」对不上「4 页」这种换说法，检索会漏；这是 #1 #5 #9 没过的根因。
- 只索引 `.md` / `.txt`；PDF、Word 要先转。
- 检索是关键词加权，不是向量检索，同义改写能力有限。
- 一条回答只看 3 行原文，跨多个文件才能拼出的结论答不了。
- 大目录是一次性全读进内存的；几万个文件会慢，本项目用不到那么大。

## 文档分工

- [api.md](api.md)：CLI 参数、JSON 输出字段、两个 HTTP 接口的请求/响应。
- [eval.md](eval.md)：20 条评测、判分口径、真实结果、已知限制。
- [runbook.md](runbook.md)：另一组从零跑到能问的全过程，含常见报错。
- [tests.md](tests.md) / [review.md](review.md) / [错误处理记录.md](错误处理记录.md) / [跑通记录.md](跑通记录.md)：前几周的过程记录。
- [scope.md](scope.md)：第一周定的范围与不做什么。

## 提交约定

- 分支：`final-d1`；提交信息前缀 `Final-D1:`；一个功能一个提交。
- **不提交**：`LLM_API_KEY`、`.env`、任何本机绝对路径（`C:\Users\...`）。
- `index.json` 要提交（别人拿到就能直接搜，不用先建索引）。
