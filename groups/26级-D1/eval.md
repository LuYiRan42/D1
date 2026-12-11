# W3 评测记录（D1）

> 语料 = 仓库里的 `docs/`：`guide/intro.md`、`notes.txt`、`scope.md`，加两条边界素材。
> 方法：先 `python tools/check_eval.py eval.md index.json` 验证「期望出处」能被检索到（不花钱）；
> 再配 key 逐条跑真模型，把终端输出原样贴进「实际」列。
> 判分：**答案对 + 出处对**才算通过；只对答案不出处，不算过。
>
> **12.09 更新：从 10 条扩到 20 条。** 1–10 沿用 W3 真跑结果（`评测输出.txt` 逐字一致）；
> 11–20 新增，跑完后用 `wizard` 自动回填。

## 一、评测题（20 条）

| 编号 | 问题 | 类型 | 期望答案 / 出处 | 实际 | 通过？ |
|---|---|---|---|---|---|
| 1 | 典型使用场景是什么？ | 能答 | 作业写完后查某个词在哪个文件出现、哪份文档出现最多（docs/scope.md:8） | 出处命中；典型场景是：作业写完了想确认「某个词到底在哪个文件里出现过」，或者「哪份文档里出现得最多」。(docs/scope.md:8)；来源 docs/scope.md:8、docs/scope.md:25 | 通过 |
| 2 | 支持哪些文件后缀？ | 能答 | .md 和 .txt，大小写不敏感（docs/scope.md:13） | 出处命中；支持 `.md` 和 `.txt` 后缀的文件，大小写不敏感（`.MD` 也算）。(docs/scope.md:13)；来源 docs/scope.md:13、docs/scope.md:19、docs/notes.txt:1 | 通过 |
| 3 | 中文为什么不分词？ | 能答 | 不引入 jieba，中文按单字统计、英文按词统计，`words` 仍按空白切分（docs/scope.md:31） | 出处命中；中文不分词的原因：不引入 jieba 之类的分词库；`top_words` 里中文按单字统计、英文按词统计，`words` 仍只按空白切分（docs/scope.md:31）。；来源 docs/scope.md:31、docs/scope.md:40 | 通过 |
| 4 | 8 条测试里几条是异常场景？ | 能答 | 3 条：目录不存在、空目录/空文件、非 UTF-8（docs/scope.md:25） | 出处命中；8 条测试里有 3 条是异常场景（docs/scope.md:25）。；来源 docs/scope.md:25、docs/scope.md:8 | 通过 |
| 5 | 有没有 Web 界面？ | 能答 | 不提供 Web 界面和 HTTP 接口，只有命令行（docs/scope.md:34） | 出处命中；没有 Web 界面。docs/scope.md:34 明确写明「不提供 Web 界面、不提供 HTTP 接口 —— 只有命令行」。；来源 docs/scope.md:34、docs/scope.md:40 | 通过 |
| 6 | 食堂几点开门？ | 该拒答 | 文档里没有（零命中，不调 API） | 拒答；文档里没有 | 通过 |
| 7 | 学校图书馆在几楼？ | 该拒答 | 文档里没有（零命中，不调 API） | 拒答；文档里没有 | 通过 |
| 8 | 社团的指导老师是谁？ | 该拒答 | 文档里没有（零命中，不调 API） | 拒答；文档里没有 | 通过 |
| 9 | docs/empty.md 里写了什么？ | 边界 | 文档里没有（空文件，索引记 0 行） | 未崩溃；文档里没有。；来源 docs/scope.md:1、docs/scope.md:3、docs/scope.md:7 | 通过 |
| 10 | docs/gbk.txt 里写了什么？ | 边界 | 文档里没有（非 UTF-8，索引时已跳过） | 未崩溃；文档里没有。；来源 docs/scope.md:3、docs/scope.md:7、docs/scope.md:12 | 通过 |
| 11 | minisearch 是什么？ | 能答 | 一个迷你全文检索工具（docs/guide/intro.md:2） | 出处命中；minisearch 是一个迷你全文检索工具（docs/guide/intro.md:2）。；来源 docs/guide/intro.md:2、docs/scope.md:1、docs/scope.md:12 | 通过 |
| 12 | 三人以内的小组在哪里查文档？ | 能答 | 在本地查自己仓库里的文档（docs/scope.md:7） | 出处命中；三人以内的小组在自己的电脑上查自己仓库里的文档（docs/scope.md:7）。；来源 docs/scope.md:7、docs/scope.md:8、docs/scope.md:19 | 通过 |
| 13 | index 会扫描子目录吗？ | 能答 | 会，目录可以有任意层子目录（docs/scope.md:12） | 出处命中；会。资料说明 index 可以处理“一个目录（可以有任意层子目录）”，例如 `python minisearch.py index docs`（docs/scope.md:12）。；来源 docs/scope.md:12、docs/scope.md:26、docs/scope.md:43 | 通过 |
| 14 | 遇到非 UTF-8 的文件会怎样？ | 能答 | 跳过并警告，不中断（docs/scope.md:14） | 出处命中；非 UTF-8 的文件会被跳过并警告，不中断处理（docs/scope.md:14）。；来源 docs/scope.md:14、docs/scope.md:13、docs/scope.md:19 | 通过 |
| 15 | 支持 PDF 和 Word 吗？ | 能答 | 不支持，只认纯文本（docs/scope.md:35） | 出处命中；不支持。文档明确写着「不支持 PDF / Word / 图片 —— 只认纯文本」（docs/scope.md:35）。；来源 docs/scope.md:35、docs/scope.md:31 | 通过 |
| 16 | 中文不分词，那 top_words 里的中文统计还有参考价值吗？ | 多跳 | 中文只到单字级别，高频单字占名额、看不出词组（docs/scope.md:40 + docs/scope.md:31） | 出处命中；文档里没有。资料只说明了不做中文分词的具体做法和后果（`top_words` 里中文按单字统计、高频单字会占掉名额、看不出词组），见 docs/scope.md:31 和 docs/scope.md:40，但没有对「是否还有参考价值」作出评价。；来源 docs/scope.md:31、docs/scope.md:40、docs/notes.txt:2（核对：虽引到 :31/:40 的事实，但以「文档里没有」开头、没回答问题——判不通过） | 不通过 |
| 17 | 社团什么时候招新？ | 该拒答 | 文档里没有（零命中，不调 API） | 拒答；文档里没有 | 通过 |
| 18 | 社团经费从哪里来？ | 该拒答 | 文档里没有（零命中，不调 API） | 拒答；文档里没有 | 通过 |
| 19 | 社团的成立时间是什么时候？ | 该拒答 | 文档里没有（零命中，不调 API） | 拒答；文档里没有 | 通过 |
| 20 | 这个呢？ | 边界 | 文档里没有（指代不明、关键词极短，不能崩） | 未崩溃；文档里没有；来源 docs/scope.md:3 | 通过 |

> **第 3 题的注意事项**：本地 `docs/scope.md:31` 是「中文按整串统计」的版本，所以上面按「整串」判。
> 如果仓库版已改成「单字统计」，先从仓库拿新的 `docs/scope.md` 覆盖本地，再把这条的期望改成
> 「按单字统计」并单独重跑：`python ask.py ask "中文为什么不分词？" --json`。

## 二、判分口径

- **能答的 10 条**（1–5、11–15）：答案意思对，且出处 `file:line` 指向的行真的包含这个结论。
- **该拒答的 6 条**（6–8、17–19）：必须原样回答「文档里没有」，不能出现任何编造的人名、数字。
- **边界的 3 条**（9、10、20）：空文件不崩、坏编码不崩、无效问题不崩；答不出也要给「文档里没有」。
- **多跳 1 条**（16）：两处资料都要引到（`:31` + `:40`）。
- 通过率 = 通过条数 / 20；另算「有标准答案的 14 条」的准确率。

## 三、跑之前的准备（只做一次）

```powershell
# 1) 语料：把 scope.md 复制一份到 docs/ 里（原样复制，不要改行，否则下面的行号会变）
Copy-Item scope.md docs\scope.md

# 2) 两条边界素材：空文件 + 非 UTF-8 文件
python tools\make_fixtures.py docs

# 3) 重建索引（用组里的 minisearch；没有就退回 make_index.py）
python minisearch.py index docs

# 4) 验题：期望出处能不能被检索到
python tools\check_eval.py eval.md index.json
```

第 4 步要看到「未命中 0 条」。

## 四、怎么跑真模型

```powershell
$env:LLM_API_KEY="你的key"
python tools\wizard.py
```

输入 `2` 回车。它会读 `eval.md` 的表格，**20 行会全跑**，生成 `eval-filled.md` + `评测输出.txt`。

人工核对能答题的答案对不对（自动判定只看「出处命中」），不对就把「通过」改成「不通过」并写原因。
然后：

```powershell
Copy-Item eval-filled.md eval.md -Force
```

## 五、结果汇总（跑完填）

| 指标 | 数值 |
|---|---|
| 通过总数 | 19 / 20 |
| 有标准答案的 14 条里通过 | 13 / 14 = 92.9% |
| 拒答 6 条里正确拒答 | 6 / 6 = 100.0% |
| 平均延迟（全量 20 条） | 0.43 s |
| 平均延迟（有模型调用 14 条） | 0.62 s |
| 失败条目 | 16 中文不分词，那 top_words 里的中文统计还有参考价值吗？ |

## 六、已知限制

- 检索是「两字组合 + 命中行数」排序，不是向量检索；换个说法可能搜不到。
- 每类资料只取前 3 行，答案跨段落时可能漏。
- 中文没有分词，短问题（少于 2 个汉字）会退化成整句匹配，容易搜不到。
- 语料只有 4 个文件，覆盖不了「社团业务问题」；下一周应把招新、FAQ、考核等文档放进 `docs/`。
