import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from ikb_common import parse_frontmatter, _mini_yaml  # noqa: E402


def run(*args, cwd=SCRIPTS):
    return subprocess.run([sys.executable, *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")


GOOD = """---
title: 铝包木门窗 / Aluminum-clad Wood Windows
aliases: [铝包木窗, aluminum clad wood window]
industry_kb: I-001
topic: 20_专题-建筑外窗与外门
page_type: brief
markets: [global]
status: 待抽检
sources:
  - url: https://www.example-association.org/a
    publisher: Assoc
    type: association
    excerpt: 02_调研底稿/来源摘录/S001.md
  - url: https://www.iso.org/b
    type: standard
    excerpt: 02_调研底稿/来源摘录/S002.md
---

铝包木门窗是室内侧为实木、室外侧覆铝合金型材的复合门窗，兼顾木材的室内质感和铝材的耐候性。""" + "常用于住宅和高端公寓。" * 30 + """

## 结构 / Structure
内侧木框，外侧铝型材，中间用连接件固定并留有通风间隙。
"""


class FrontmatterTest(unittest.TestCase):
    def test_mini_yaml_lists_and_dicts(self):
        d = _mini_yaml("title: A\naliases: [x, y]\nsources:\n  - url: https://a.com/x\n    type: standard\n  - url: https://b.com\n")
        self.assertEqual(d["aliases"], ["x", "y"])
        self.assertEqual(d["sources"][0]["type"], "standard")
        self.assertEqual(d["sources"][1]["url"], "https://b.com")

    def test_parse(self):
        meta, body = parse_frontmatter(GOOD)
        self.assertEqual(meta["industry_kb"], "I-001")
        self.assertIn("## 结构", body)


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "_行业库"
        self.reg = Path(self.tmp.name) / "registry" / "industry-kbs.jsonl"
        self.base = ["init_kb.py", "--root", str(self.root), "--registry", str(self.reg)]

    def tearDown(self):
        self.tmp.cleanup()

    def test_ids_and_gate(self):
        r1 = run(*self.base, "new", "--name", "门窗与门系统", "--entry", "A")
        r2 = run(*self.base, "new", "--name", "高空作业平台", "--entry", "C")
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertIn("I-001", r1.stdout)
        self.assertIn("I-002", r2.stdout)
        self.assertEqual(run(*self.base, "new", "--name", "门窗与门系统", "--entry", "A").returncode, 1)
        kb = next(self.root.glob("I-001_*"))
        self.assertTrue((kb / "03_正式知识" / "10_通用").is_dir())
        self.assertTrue((next(self.root.glob("I-002_*")) / "01_范围与大纲" / "立项卡.json").exists())
        self.assertIn("I-002", (self.root / "_索引.md").read_text(encoding="utf-8"))

        topic = kb / "03_正式知识" / "20_专题-建筑外窗与外门"
        topic.mkdir(parents=True)
        (topic / "铝包木门窗.md").write_text(GOOD, encoding="utf-8")
        ok = run("gate_check.py", "--kb", str(kb), "--registry", str(self.reg))
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)

        exc = kb / "01_范围与大纲" / "competitor-exclusions.json"
        exc.write_text(json.dumps({"domains": ["example-windows.com"], "names": ["示例门窗"]}, ensure_ascii=False), encoding="utf-8")
        bad = GOOD.replace("https://www.iso.org/b", "https://www.example-windows.com/p").replace("title: 铝包木门窗 / Aluminum-clad Wood Windows", "title: 铝包木门窗") \
                  .replace("aliases: [铝包木窗, aluminum clad wood window]", "aliases: [铝包木窗]") + "\n示例门窗 our factory 型号 HS-8500\n"
        (topic / "坏页.md").write_text(bad, encoding="utf-8")
        res = run("gate_check.py", "--kb", str(kb), "--registry", str(self.reg))
        self.assertEqual(res.returncode, 1)
        report = (kb / "门禁报告.md").read_text(encoding="utf-8")
        self.assertIn("同行官网", report)
        self.assertIn("中英都有", report)
        self.assertIn("HS-8500", report)
        self.assertIn("our factory", report)
        self.assertIn("示例门窗", report)


if __name__ == "__main__":
    unittest.main()
