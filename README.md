# D1

本组代码在 [`groups/26级-D1/`](groups/26级-D1/)，完整说明（目录结构、评测、排错）见 [该目录的 README](groups/26级-D1/README.md)。

一个本地文档问答工具：把一摞 `.md` / `.txt` 建成本地索引，能「查」（哪些文件命中、第几行），也能「问」（检索 + 大模型只看出处段落，回答标 `docs/xxx.md:12`）。

## 怎么装

只用 Python 标准库（3.10+），**不需要安装任何东西**。想要联网问答，再装可选的 `requests`：

```powershell
pip install requests
```

## 怎么跑

```powershell
cd groups/26级-D1
python minisearch.py index docs
python ask.py ask "结课报告每人几页？" --no-llm
python server.py --port 8000
```

- `index`：扫 `docs/`，生成 `index.json`（已随仓库提交，跳过它也能直接查）
- `ask --no-llm`：**不需要 API key**，纯离线抽取，演示和评测都用这个
- `server`：起本地网页，浏览器打开 <http://127.0.0.1:8000>

### 网页怎么用

```powershell
python server.py              # 默认 http://127.0.0.1:8000/
python server.py --port 8080  # 换端口
```

页面很素：一个输入框 + 几个示例问题（点一下直接问），答案下面列出「来源」`docs/xxx.md:行号`。

- **不设 key 也能问**：自动进入「离线抽取」，答案是从原文里摘的句子，不联网。
- `index.json` 重建后刷新页面即可，**不用重启**（服务按修改时间自动重读）。
- 想给同组的人看：`python server.py --host 0.0.0.0 --port 8080`，再把 `http://你的IP:8080/` 发给他（本机防火墙放行）。

### 怎么接大模型（API key）

key 只从**环境变量**读，网页里没有输入框，所以要在**启动之前**设好：

```powershell
$env:LLM_API_KEY  = "sk-你的key"                  # 必填
$env:LLM_BASE_URL = "https://api.deepseek.com"    # 可选，默认就是它
$env:LLM_MODEL    = "deepseek-chat"               # 可选，默认就是它
python server.py
```

- 设了 key，页面底部会显示「模式：调用模型（deepseek-chat）」；没设就显示「模式：离线抽取」。
- **改了 key 必须重启服务**（进程只在启动时读一次环境变量）。
- 命令行同理：设完环境变量直接 `python ask.py ask "..."`；没设 key 又没加 `--no-llm`，会提示「缺少 LLM_API_KEY」。

### 怎么用自己的文件

1. 把 `.md` / `.txt` 放进 `groups/26级-D1/docs/`（也可以放别的目录）；
2. 重建索引：`python minisearch.py index docs`（换目录就 `python minisearch.py index 你的目录`）；
3. 网页刷新一下就生效；命令行本来就读最新索引，立刻生效。

注意：只认 UTF-8 的 `.md` / `.txt`，PDF / Word 要先转成文本；非 UTF-8 的文件会被跳过并打印警告（`docs/gbk.txt` 就是留给你看的例子）；网页**没有上传入口**，只能先放文件再重建索引。

## 怎么测

```powershell
cd groups/26级-D1
python -m unittest discover -s tests -v
```

12 条单测，覆盖建索引、检索排序、中文不分词、退出码、空文件和非 UTF-8 文件。

完整 runbook（含从零开始的 9 个步骤）见 [`groups/26级-D1/runbook.md`](groups/26级-D1/runbook.md)。
