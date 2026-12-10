"""W2 那 8 条手工测试的自动化版本 + 3 条补充，一条命令跑完：

    python -m unittest discover -s tests -v

只碰临时目录，不读也不写仓库里的 index.json，跑完不留垃圾。
"""

import json
import os
import shutil
import subprocess
import sys
import uuid
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import indexer  # noqa: E402
import searcher  # noqa: E402


class TempCorpus(unittest.TestCase):
    """每个用例一个临时语料目录，用完删掉。"""

    def setUp(self):
        # 临时目录放在 tests/_tmp 下：系统 temp 在受限环境里可能不可写
        self.dir = Path(__file__).resolve().parent / "_tmp" / uuid.uuid4().hex
        self.dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, rel, text, encoding="utf-8"):
        path = self.dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding=encoding)
        return path


class TestIndexing(TempCorpus):
    def test_subdirs_are_included_and_sorted(self):
        """用例 1：子目录也要进索引，按路径排序。"""
        self.write("b.md", "beta\n")
        self.write("a.txt", "alpha\n")
        self.write("sub/c.md", "gamma\n")
        data = indexer.build_index(str(self.dir))
        self.assertEqual([f["path"] for f in data["files"]], ["a.txt", "b.md", "sub/c.md"])

    def test_empty_dir_gives_zero_files(self):
        """用例 2：空目录 → 0 个文件，不报错。"""
        data = indexer.build_index(str(self.dir))
        self.assertEqual(data["files"], [])

    def test_empty_file_counts_zero(self):
        """用例 3：空文件也要记一条，三项计数都是 0。"""
        self.write("empty.md", "")
        data = indexer.build_index(str(self.dir))
        self.assertEqual(len(data["files"]), 1)
        rec = data["files"][0]
        self.assertEqual((rec["lines"], rec["words"], rec["chars"]), (0, 0, 0))

    def test_missing_dir_exits_1(self):
        """用例 4：目录不存在 → 退出码 1。"""
        with self.assertRaises(SystemExit) as ctx:
            indexer.build_index(str(self.dir / "nope"))
        self.assertEqual(ctx.exception.code, 1)

    def test_non_utf8_file_is_skipped(self):
        """用例 5：非 UTF-8 文件跳过，不影响别的文件。"""
        (self.dir / "gbk.txt").write_bytes("中文".encode("gbk"))
        self.write("ok.md", "正常内容\n")
        data = indexer.build_index(str(self.dir))
        self.assertEqual([f["path"] for f in data["files"]], ["ok.md"])

    def test_top_words_split_chinese_by_char(self):
        """补充：中文不整串算一个词，按单字统计。"""
        self.write("a.md", "索引索引\n")
        data = indexer.build_index(str(self.dir))
        words = dict((k, v) for k, v in data["files"][0]["top_words"])
        self.assertEqual(words.get("索"), 2)
        self.assertEqual(words.get("引"), 2)

    def test_index_is_repeatable(self):
        """补充：同一份语料跑两次，写出来的 JSON 字节一致。"""
        self.write("a.md", "python 处理文件\n")
        self.write("sub/b.txt", "第二行 python\n")
        first = json.dumps(indexer.build_index(str(self.dir)),
                           ensure_ascii=False, indent=2, sort_keys=True)
        second = json.dumps(indexer.build_index(str(self.dir)),
                            ensure_ascii=False, indent=2, sort_keys=True)
        self.assertEqual(first, second)


class TestSearch(TempCorpus):
    def setUp(self):
        super().setUp()
        self.write("a.md", "python 处理文件\n第二行 python\n")
        self.write("b.md", "全是中文的一行\n")
        self.write("c.md", "python\n")
        self.data = indexer.build_index(str(self.dir))

    def hits(self, keyword):
        return searcher.search(self.data, keyword, base=self.dir)

    def test_count_desc_then_path(self):
        """用例 6：同词多次计数，按次数降序、同次数按路径升序。"""
        hits = self.hits("python")
        self.assertEqual([(p.split("/")[-1], n) for p, n, _ in hits],
                         [("a.md", 2), ("c.md", 1)])

    def test_chinese_search(self):
        """用例 7：中文按子串查，能命中。"""
        hits = self.hits("中文")
        self.assertEqual(len(hits), 1)
        self.assertIn("全是中文", hits[0][2])

    def test_english_is_case_insensitive(self):
        """补充：英文不区分大小写。"""
        self.assertEqual(self.hits("PYTHON"), self.hits("python"))

    def test_no_hit_message_keeps_keyword(self):
        """用例 8：搜不到要带关键词，方便对方确认自己查的是啥。"""
        self.assertEqual(self.hits("量子"), [])
        self.assertEqual(searcher.format_hits([], "量子"), '没有找到 "量子"')

    def test_cli_exit_code_when_nothing_found(self):
        """用例 8（命令行侧）：搜不到退出码 1。"""
        # 子进程默认按系统 locale 编码输出（中文 Windows 是 GBK），这里强制它说 UTF-8；
        # 否则 text=True + encoding="utf-8" 解码时会抛 UnicodeDecodeError，拿到的 stdout 是 None。
        proc = subprocess.run(
            [sys.executable, str(ROOT / "minisearch.py"), "search", "docs", "量子"],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(proc.returncode, 1)
        self.assertIn("没有找到", proc.stdout)


if __name__ == "__main__":
    unittest.main()
