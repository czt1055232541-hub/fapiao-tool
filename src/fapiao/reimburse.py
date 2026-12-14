"""费用报销单：把某一家公司的费用汇总成一张表（一行一个费用类别）。

依据模板 templates/费用报销单模板-芯智.xlsx：
  第 2 行  报销人 / 部门 / 项目编号及名称
  第 3 行  表头
  第 4-13 行  明细（序号已预置 1-10）
  第 14 行  报销合计（A14:E14 合并，金额写在 F14）
  第 25-50 行 是「费用类别 / 归属类型」的下拉数据源，**不要动**

费用类别与归属类型都在模板里挂了数据验证，只能填模板列表里的值，
所以用途到类别的映射放在 config.json 里可改。
"""

from __future__ import annotations

import os
import shutil
import stat
from collections import defaultdict
from copy import copy
from pathlib import Path

from .models import Record

DETAIL_FIRST_ROW = 4
DETAIL_LAST_ROW = 13
TOTAL_ROW = 14


def _short(name: str, limit: int = 14) -> str:
    name = (name or "").strip()
    return name if len(name) <= limit else name[:limit] + "…"


def _date_span(records: list[Record]) -> str:
    dates = sorted({r.travel_date for r in records if r.travel_date and r.travel_date != "日期待核"})
    if not dates:
        return ""
    return dates[0] if len(dates) == 1 else f"{dates[0]}~{dates[-1]}"


def _purpose_text(records: list[Record]) -> str:
    parts = [f"{_short(r.seller, 12)} {r.amount:.2f}" for r in records]
    text = "；".join(parts)
    return text if len(text) <= 90 else text[:88] + "…"


def _remark(records: list[Record]) -> str:
    tails = [r.invoice_number[-6:] for r in records if r.invoice_number and r.invoice_number != "未识别"]
    if not tails:
        return "见附件清单"
    text = "发票尾号 " + "、".join(tails)
    return text if len(text) <= 60 else f"共 {len(tails)} 张，见附件清单"


def build(run_dir: Path, records: list[Record], cfg: dict, log=print) -> Path | None:
    """生成费用报销单。返回生成的文件路径；没有该公司的费用就不生成。"""
    from openpyxl import load_workbook

    form_cfg = cfg.get("reimburseForm") or {}
    if not form_cfg.get("enabled", True):
        return None
    company = str(form_cfg.get("company") or "").strip()
    if not company:
        return None

    picked = [r for r in records if r.included and r.buyer == company]
    if not picked:
        log(f"[报销单] {company} 本期没有可计入的费用，不生成报销单")
        return None

    template = Path(str(form_cfg.get("template") or ""))
    if not template.is_absolute():
        from . import config as config_module

        template = Path(config_module.PROJECT_ROOT) / template
    if not template.is_file():
        log(f"[报销单] 模板不存在，跳过：{template}")
        return None

    mapping = form_cfg.get("purposeToCategory") or {}
    ownership_map = form_cfg.get("purposeToOwnership") or {}
    default_ownership = str(form_cfg.get("defaultOwnership") or "经营类费用")

    grouped: dict[str, list[Record]] = defaultdict(list)
    for record in picked:
        grouped[record.purpose].append(record)

    rows = []
    for purpose, items in grouped.items():
        rows.append({
            "category": str(mapping.get(purpose) or purpose),
            "date": _date_span(items),
            "purpose_text": _purpose_text(items),
            "count": len(items),
            "amount": round(sum(r.amount for r in items), 2),
            "ownership": str(ownership_map.get(purpose) or default_ownership),
            "remark": _remark(items),
        })
    rows.sort(key=lambda row: -row["amount"])

    # 模板只有 10 行；类别超了就把多出来的并到最后一行，保证合计仍然等于全部
    capacity = DETAIL_LAST_ROW - DETAIL_FIRST_ROW + 1
    if len(rows) > capacity:
        head, tail = rows[:capacity - 1], rows[capacity - 1:]
        merged = {
            "category": "其他",
            "date": _date_span([r for items in grouped.values() for r in items]),
            "purpose_text": "；".join(f"{r['category']} {r['amount']:.2f}" for r in tail),
            "count": sum(r["count"] for r in tail),
            "amount": round(sum(r["amount"] for r in tail), 2),
            "ownership": default_ownership,
            "remark": "见附件清单",
        }
        rows = head + [merged]
        log(f"[报销单] 费用类别超过模板 {capacity} 行，已把多的 {len(tail)} 类并成一行")

    out_path = run_dir / str(form_cfg.get("fileName") or "00_{company}费用报销单.xlsx").format(company=company)
    # 模板可能带只读属性（从邮件附件复制来的都带），copy2 会把属性一起带过来，
    # 于是后面 save 直接 PermissionError。这里只复制内容，并显式设为可写。
    shutil.copyfile(template, out_path)
    os.chmod(out_path, stat.S_IREAD | stat.S_IWRITE)
    workbook = load_workbook(str(out_path))
    sheet = workbook.worksheets[0]

    sheet["B2"] = form_cfg.get("payer") or None
    sheet["D2"] = form_cfg.get("department") or None
    sheet["F2"] = form_cfg.get("project") or None

    for offset, row in enumerate(rows):
        line = DETAIL_FIRST_ROW + offset
        sheet.cell(row=line, column=2, value=row["category"])
        sheet.cell(row=line, column=3, value=row["date"])
        sheet.cell(row=line, column=4, value=row["purpose_text"])
        sheet.cell(row=line, column=5, value=row["count"])
        sheet.cell(row=line, column=6, value=row["amount"]).number_format = "#,##0.00"
        sheet.cell(row=line, column=7, value=row["ownership"])
        sheet.cell(row=line, column=8, value=row["remark"])

    total = round(sum(r.amount for r in picked), 2)
    total_cell = sheet.cell(row=TOTAL_ROW, column=6, value=total)
    total_cell.number_format = "#,##0.00"
    # openpyxl 返回的是 StyleProxy，不能直接赋值，得 copy 一份
    total_cell.font = copy(sheet.cell(row=TOTAL_ROW, column=1).font)
    total_cell.alignment = copy(sheet.cell(row=TOTAL_ROW, column=1).alignment)

    workbook.save(str(out_path))
    log(f"[报销单] 已生成 {company} 费用报销单：{len(rows)} 个类别 / {len(picked)} 张 / {total:.2f} 元")
    return out_path
