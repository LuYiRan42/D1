# 跑通手册（另一组照着做）

目标：一台干净的 Windows 电脑、装好 Python、拿到仓库，**30 分钟内**做到「浏览器里问一句，有答案、有出处」。
不需要装 Docker、不需要数据库、不需要 node。全程只有 Python 标准库，唯一的可选依赖是 `requests`。

每一步后面都有「看到什么算过」，卡住就看文末的报错对照表。

## 0. 先确认三件事

| 检查 | 命令 | 应该看到 |
|---|---|---|
| Python 版本 | `python --version`（没有就试 `py --version`） | 3.8 以上，3.11/3.12 最好 |
| 能进仓库目录 | `cd groups\26级-D1` + `dir` | 看到 `minisearch.py`、`ask.py`、`server.py`、`docs` |
| 有索引文件 | `dir index.json` | 有一个 `index.json`（已随仓库提交） |

没有 `python` 命令但装了 Python：把后面所有 `python` 换成 `py`。

## 1. 建索引（1 分钟）

```powershell
python minisearch.py index docs
```

看到：

```
索引 8 个文件 → index.json
警告：跳过 docs\gbk.txt(UnicodeDecodeError)
```

- `8 个文件` 是正常的，`docs/` 里就是三份任务书 + 常见问题 + notes/scope/intro + 一个空文件；`gbk.txt` 是故意放的坏样本，跳过它才说明「非 UTF-8 不崩」这条生效了。
- 第二次跑，`index.json` 应该和第一次**字节一致**（`certutil -hashfile index.json SHA256` 前后比一下），这是我们说的「可复跑」。
- 如果打印 `目录不存在：docs`，说明当前不在 `groups\26级-D1` 目录里，`cd` 回来。

自检（不联网、不花钱）：

```powershell
python minisearch.py search docs 索引
python minisearch.py search docs 量子
```

第一条要能列出 `docs/常见问题.md: 8` 这种「文件: 次数 + 缩进的一行原文」；第二条要打印 `没有找到 "量子"`，退出码 1（`echo %errorlevel%` 看）。

## 2. 离线问一句（1 分钟，不需要 key）

```powershell
python ask.py ask "现场会抽几行代码来讲？" --no-llm
```

看到：

```
现场随机抽 3 行代码，讲不清就重做。（摘自 docs/任务书-结课-交付.md:47）

来源：docs/任务书-结课-交付.md:47、docs/任务书-结课-交付.md:62、docs/任务书-W2-组队与索引.md:145
```

这一步验证的是**检索链路**：能定位到行、能标出处。答案不好看是正常的，它只是把原文摘出来。

再试一条资料里没有的：

```powershell
python ask.py ask "食堂几点开门？" --no-llm
```

应该只打印 `文档里没有`，**不会发网络请求**（断网也一样）。

## 3. 接上模型（5 分钟）

去模型服务商后台申请一个 key（DeepSeek、智谱、任何 OpenAI 兼容服务都行），然后在**当前这个 PowerShell 窗口**里设环境变量：

```powershell
$env:LLM_API_KEY="sk-你的真实key"
$env:LLM_BASE_URL="https://api.deepseek.com"      # 换服务商就改这里，到 /v1 为止
$env:LLM_MODEL="deepseek-chat"                     # 服务商给的模型名
```

注意：

- `$env:` 只对当前窗口有效，关掉窗口就没了——这是故意的，key 不该留在系统里。
- 别把文档里的「你的key」原样粘进去。程序会检测到非 ASCII 字符并直接告诉你（见报错表最后一行）。
- 用 CMD 的话写法是 `set LLM_API_KEY=sk-...`。

再问一次（去掉 `--no-llm`）：

```powershell
python ask.py ask "现场会抽几行代码来讲？"
```

看到类似：

```
现场会抽 3 行代码来讲。出处：docs/任务书-结课-交付.md:47

来源：docs/任务书-结课-交付.md:47、docs/任务书-结课-交付.md:62
```

有答案、有 `文件:行号`，就算通了。第一次会多一行 `提示：没装 requests，本次用标准库 urllib`——不影响结果，想消掉就 `pip install -r requirements.txt`。

## 4. 起网页（2 分钟）

```powershell
python server.py
```

看到：

```
索引：8 个文件；模式：离线抽取（没设 LLM_API_KEY，用原文回答）
打开 http://127.0.0.1:8000/    Ctrl+C 退出
```

浏览器打开 `http://127.0.0.1:8000/`，输入「结课报告每人几页？」点提问：

- 右上角显示「离线抽取」或「调用模型」，跟有没有配 key 一致；
- 答案下面列出 3 条出处，点开能看到文件名和行号；
- 底部有耗时。

验证接口（可选）：

```powershell
curl http://127.0.0.1:8000/api/status
```

- `8000` 被占用：`python server.py --port 8080`。
- 想让同组的人用浏览器访问你的机器：`python server.py --host 0.0.0.0 --port 8080`，把 `http://你的IP:8080/` 发过去，防火墙放行。

## 5. 跑测试与评测（5 分钟）

```powershell
python -m unittest discover -s tests -v
```

要看到 `Ran 12 tests` + `OK`。12 条覆盖：正常含子目录、空目录、空文件、目录不存在、非 UTF-8、中文搜索、大小写、计数排序、搜不到的提示、索引可复跑。

```powershell
python tools/eval_run.py --no-llm
```

要看到末尾一行：

```
能答 9/12 = 75%；拒答 3/5 = 60%；边界 2/3；平均延迟 0.32s
```

配了 key 之后跑 `python tools/eval_run.py --write`，会把真实数字写回 `eval.md`（我们跑出来是能答 9/12、拒答 5/5、平均 1.74 秒），同时生成 `eval-results.json`。

**注意**：`--write` 会改 `eval.md`，这是设计好的——评测结果不该手抄。想先看不动文件就加 `--dry-run`。

## 6. 交给你的时候，这四件事应该都对得上

1. `python minisearch.py index docs` 输出 `索引 8 个文件`，两次哈希一样；
2. `python -m unittest discover -s tests -v` → `Ran 12 tests` / `OK`；
3. `python ask.py ask "..." --no-llm` 有答案、有出处，资料里没有的回「文档里没有」；
4. `python server.py` 起得来，浏览器能问。

## 报错对照表

| 现象 | 原因 | 怎么办 |
|---|---|---|
| `'python' 不是内部或外部命令` | 没装或没加 PATH | 用 `py`；重装时勾 Add Python to PATH |
| `目录不存在：docs` | 不在 `groups\26级-D1` 里 | `cd` 回该目录再跑 |
| `缺少 index.json` | 索引没建或被删 | `python minisearch.py index docs` |
| `index.json 读取失败` | 文件坏了/半截 | 删掉重新建索引 |
| `缺少 LLM_API_KEY` | 没设环境变量，或换了窗口 | 在当前窗口重新 `set`/`$env:` |
| `环境变量 LLM_API_KEY 里有非 ASCII 字符` | 粘了中文占位符或多个空格 | 重新粘真实 key，别带引号和说明 |
| `401：key 无效或已过期` | key 错了/被停 | 后台重新生成 |
| `429：请求太频繁` | 调太快或额度用完 | 等一会儿 / 换 key |
| `重试后仍失败：...` | 网络或服务端问题 | 检查 `LLM_BASE_URL` 能否 `curl` 通 |
| `文档里没有` 但明明有 | 问法和文档写法差太远 | 换文档里的原词重问（见 eval.md 已知限制） |
| 网页打不开 | 端口没起/被占 | 看命令行是否还在跑；换 `--port 8080` |
| 用 PowerShell 测 `/api/ask` 回「文档里没有」 | `Invoke-RestMethod` 把中文按 GBK 发出去，服务端按 UTF-8 解成乱码 | 用浏览器测，或 `curl.exe --data-binary @q.json`（文件存 UTF-8） |
| 网页一直「离线抽取」 | 设 key 的那个窗口和起服务的窗口不是同一个 | 同一个窗口里设完 key 再 `python server.py` |
| 中文乱码 / `UnicodeEncodeError` | 终端是 GBK | `chcp 65001`，或设 `$env:PYTHONIOENCODING="utf-8"` |

## 验收清单（交接时逐条打勾）

- [ ] 干净机器上 `index` 能跑出 8 个文件；
- [ ] 两次建索引字节一致；
- [ ] 12 条单测全过；
- [ ] `--no-llm` 能演示（没 key 也能给人看）；
- [ ] 配 key 后答案带 `文件:行号`；
- [ ] 网页能起、能问、能看出处；
- [ ] `eval_run.py` 能跑出数字，`--write` 能回填 `eval.md`；
- [ ] 仓库里搜不到 key、搜不到 `C:\Users\` 这种本机路径。
