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

想接真模型：

```powershell
$env:LLM_API_KEY = "你的key"
python ask.py ask "结课报告每人几页？"
```

## 怎么测

```powershell
cd groups/26级-D1
python -m unittest discover -s tests -v
```

12 条单测，覆盖建索引、检索排序、中文不分词、退出码、空文件和非 UTF-8 文件。

完整 runbook（含从零开始的 9 个步骤）见 [`groups/26级-D1/runbook.md`](groups/26级-D1/runbook.md)。
