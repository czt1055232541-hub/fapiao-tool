"""费用报销单：一家公司一张表，一行一个费用类别。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from fapiao import reimburse  # noqa: E402
from fapiao.models import Record  # noqa: E402
from tests import support  # noqa: E402

CFG = {
    "reimburseForm": {
        "enabled": True,
        "company": "芯智辰光",
        "template": "templates/费用报销单模板-芯智.xlsx",
        "fileName": "00_{company}费用报销单.xlsx",
        "payer": "张三",
        "department": "研发部",
        "project": "PRJ-1 项目",
        "defaultOwnership": "经营类费用",
        "purposeToCategory": {"招待费": "招待费", "材料费": "研发材料"},
        "purposeToOwnership": {"材料费": "研发类费用"},
    }
}


def rec(amount, purpose="招待费", buyer="芯智辰光", number="2632200000000000123456", date="2026-11-20"):
    r = Record(buyer=buyer, purpose=purpose, amount=amount, invoice_number=number,
               travel_date=date, seller="某商家")
    r.included = True
    return r


class TestReimburseForm(unittest.TestCase):
    def setUp(self):
        self.tmp = support.make_temp_dir("reimburse")

    def tearDown(self):
        support.clean_temp_dir(self.tmp)

    def _read(self, path):
        from openpyxl import load_workbook

        return load_workbook(str(path)).worksheets[0]

    def test_one_row_per_category(self):
        records = [rec(1000.0), rec(550.0), rec(287.70, purpose="材料费")]
        path = reimburse.build(self.tmp, records, CFG, log=lambda *_a, **_k: None)
        sheet = self._read(path)
        self.assertEqual(sheet["B4"].value, "招待费")
        self.assertEqual(sheet["E4"].value, 2, "同类别应合并成一行并记张数")
        self.assertEqual(sheet["F4"].value, 1550.0)
        self.assertEqual(sheet["B5"].value, "研发材料")
        self.assertEqual(sheet["G5"].value, "研发类费用")
        self.assertEqual(sheet["F14"].value, 1837.7, "合计必须等于全部费用")
        self.assertEqual(sheet["B2"].value, "张三")

    def test_other_company_is_ignored(self):
        path = reimburse.build(self.tmp, [rec(100.0, buyer="浙江大学")], CFG,
                               log=lambda *_a, **_k: None)
        self.assertIsNone(path, "没有该公司的费用就不该生成文件")

    def test_excluded_records_are_ignored(self):
        pending = rec(100.0)
        pending.included = False
        path = reimburse.build(self.tmp, [pending], CFG, log=lambda *_a, **_k: None)
        self.assertIsNone(path)

    def test_disabled_generates_nothing(self):
        cfg = {"reimburseForm": dict(CFG["reimburseForm"], enabled=False)}
        self.assertIsNone(reimburse.build(self.tmp, [rec(1.0)], cfg, log=lambda *_a, **_k: None))

    def test_too_many_categories_merge_into_one_row(self):
        records = [rec(100.0 + i, purpose=f"类{i}") for i in range(12)]
        path = reimburse.build(self.tmp, records, CFG, log=lambda *_a, **_k: None)
        sheet = self._read(path)
        self.assertEqual(sheet["B13"].value, "其他", "超过 10 行要并成一行")
        total = sum(r.amount for r in records)
        self.assertAlmostEqual(sheet["F14"].value, round(total, 2), places=2,
                               msg="合并之后合计仍然要对得上")

    def test_template_stays_untouched(self):
        before = (ROOT / "templates" / "费用报销单模板-芯智.xlsx").stat().st_size
        reimburse.build(self.tmp, [rec(1.0)], CFG, log=lambda *_a, **_k: None)
        after = (ROOT / "templates" / "费用报销单模板-芯智.xlsx").stat().st_size
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
