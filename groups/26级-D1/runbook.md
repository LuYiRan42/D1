# runbook：三十分钟把这个工具跑起来

> 给**第一次接触这个仓库的人**：照着敲，不用读代码。
> 目标：建索引 → 问一个问题 → 看到答案和 `file:line` 出处 → 跑 20 条评测。
> 适用目录：`groups/26级-D1/`

---

## 0. 你需要准备

| 项 | 要求 | 说明 |
|---|---|---|
| Python | 3.9 以上 | `python --version` 能打出版本号 |
| 一个模型 key | `sk-` 开头 | DeepSeek 或任何 OpenAI 兼容服务都行 |
| 网络 | 能访问模型服务 | 第一次跑要联网 |

---

## 1. 三步跑通（约 5 分钟）

```powershell
# ① 进目录
cd groups\26级-D1

# ② 装依赖（可选：装不上也能跑，会退回标准库）
pip install -r requirements.txt

# ③ 把语料放进 docs/，建索引
Copy-Item scope.md docs\scope.md
python minisearch.py index docs          # 没有 minisearch.py 就用：python tools\make_index.py docs index.json
```

**应该看到**：`索引 4 个文件 → index.json`（跳过 `docs\gbk.txt` 的警告是正常的，它是故意的坏编码样本）。

```powershell
# ④ 设 key（只对当前窗口有效）
$env:LLM_API_KEY="sk-你的key"

# ⑤ 问一句
python ask.py ask "支持哪些文件后缀？"
```

**应该看到**：

```
支持 `.md` 和 `.txt` 后缀的文件，大小写不敏感（`.MD` 也算）。

来源：docs/scope.md:13、docs/scope.md:19、docs/notes.txt:1
```

看到「答案 + 来源」就算跑通了。

---

## 2. 跑 20 条评测（约 3 分钟，几分钱）

```powershell
python tools\check_eval.py eval.md index.json   # 先验题，不花钱
python tools\wizard.py                          # 菜单输入 2
```

- 第一步要看到 **`未命中 0 条`**，否则先改题面措辞，不要往下跑。
- 第二步会调用模型 20 次，生成 `eval-filled.md`（填好的表）和 `评测输出.txt`（原始输出，**不要手改**）。
- 自动判定只看「出处命中」，**答案对不对要人工再读一遍**。

结果记在 `eval.md` 第五节：通过数、准确率、拒答率、平均延迟。

---

## 3. 四条错误处理（不需要 key）

```powershell
python tools\wizard.py     # 菜单输入 3
```

依次造：不设 key、没有 index.json、连不上服务器、模型返回空内容。
每条都应该是**可读的中文提示 + 退出码 1**，不是 traceback。记录写到 `错误处理记录.md`。

---

## 4. 常见问题

| 现象 | 原因 | 怎么办 |
|---|---|---|
| `python` 不是命令 | PATH 没配 | 用 `python3`，或换成完整路径 |
| 中文乱码 | 终端编码 | `chcp 65001` |
| `401` | key 错/过期 | 重建 key |
| `429` | 请求太快 | 等 60 秒 |
| `连不上服务器` | 网络或 BASE_URL 写错 | 换网络；`LLM_BASE_URL` 要带 `https://` |
| `缺少 index.json` | 没建索引 | 回到第 1 节第 ③ 步 |
| 某题「未命中」 | 题面关键词不在文档里 | 换成文档里真实出现的词，重跑 `check_eval` |
| 一条都搜不到 | 索引和 docs 不匹配 | 重新 `index` 一次 |

---

## 5. 已知问题（别当成你操作错了）

1. **没装 `requests` 时提示会打印两次**：重试 1 次，每次请求都会打一遍「建议 pip install」。功能不受影响。
2. **中文只到单字**：`top_words` 里「的」「是」这类高频字会占名额，看不出词组（写在 `scope.md` 已知限制）。
3. **每类资料只取前 3 行**：答案跨段落时可能拼不出来。
4. **`search` 必须在 `index.json` 所在目录执行**。

---

## 6. 文件清单

| 文件 | 作用 |
|---|---|
| `ask.py` | 主程序：检索 → 拼 Prompt → 调模型 → 输出答案和出处 |
| `minisearch.py` | 建索引 / 搜索（组里提供；没有就用 `tools/make_index.py`） |
| `tools\check_eval.py` | 只验检索、不花钱的验题脚本 |
| `tools\wizard.py` | 一键：准备 / 跑评测 / 跑错误处理 |
| `tools\mock_llm.py` | 本地假模型，没 key 也能测整条链路 |
| `eval.md` | 20 条评测 + 判分口径 + 结果 |
| `评测输出.txt` | 20 条的原始终端输出（真跑凭证） |
| `api.md` | 输入输出、退出码、错误约定（已冻结） |
| `scope.md` → `docs\scope.md` | 语料，也是「做什么 / 不做什么」的边界 |

---

**验收标准**：另一组照这份文档，能建索引、能问出带出处的答案、能跑完 20 条评测。
