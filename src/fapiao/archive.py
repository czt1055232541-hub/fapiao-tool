"""归档层：按参考案例的目录结构与命名规则落盘。

命名规则逐字符对齐 <参考案例目录>，见 docs/整理要求.md 第 3 节。
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import date
from pathlib import Path

from . import classify
from .models import Record
from .textutil import safe_name

PURPOSE_DIRS = {
    classify.PURPOSE_TRIP: "01_差旅费",
    classify.PURPOSE_ENTERTAIN: "02_招待费",
    classify.PURPOSE_TAXI_CITY: "03_杭州市内打车票",
    classify.PURPOSE_OTHER: "04_其他费用",
    classify.PURPOSE_MATERIAL: "05_材料费",
}

QUARANTINE = "99_存疑待人工审计"
RAW_DIR = "_原始数据"
MERGED_JSON = "合并清单.json"


def tail6(invoice_number: str) -> str:
    number = (invoice_number or "").strip()
    if not number or number == "未识别":
        return "未识别"
    return number[-6:]


def file_stem(record: Record) -> str:
    return safe_name(
        f"{record.seq:03d}_{record.travel_date}_{record.location}_{record.kind}_"
        f"{record.amount:.2f}元_发票{tail6(record.invoice_number)}"
    )


def run_folder_name(template: str, run_date: date, total: float) -> str:
    return safe_name(template.format(runDate=run_date.strftime("%Y%m%d"), total=total))


def merged_folder_name(cfg: dict, include_since_year: int | None) -> str:
    base = (cfg.get("report") or {}).get("mergedFolder") or "00_汇总发票"
    if include_since_year:
        return f"{base}（剔除{include_since_year - 1}年及以前）"
    return base


def owner_dir(buyer: str, cfg: dict) -> str | None:
    """抬头 → 明细目录：按 config 里 buyers 的顺序编号（浙江大学=01、芯智辰光=02）。"""
    names = [b.get("name") for b in (cfg.get("classify") or {}).get("buyers") or []]
    if buyer not in names:
        return None
    return f"{names.index(buyer) + 1:02d}_{buyer}明细"


def relative_dir(record: Record, cfg: dict) -> Path:
    if record.reasons:
        return Path(QUARANTINE) / safe_name(record.reasons[0], 80)
    owner = owner_dir(record.buyer, cfg)
    if owner is None:
        return Path(QUARANTINE) / safe_name(classify.R_BUYER, 80)
    purpose_dir = PURPOSE_DIRS.get(record.purpose, "09_其他")
    out = Path(owner) / purpose_dir
    if record.trip_folder:
        out = out / safe_name(record.trip_folder, 120)
    return out


def place(record: Record, run_dir: Path, cfg: dict) -> None:
    """把一条记录的 PDF/行程单/XML 复制到归档目录，并回填归档相对路径。"""
    target = run_dir / relative_dir(record, cfg)
    target.mkdir(parents=True, exist_ok=True)
    stem = file_stem(record)

    invoice_out = target / f"{stem}_发票.pdf"
    if record.source_invoice and Path(record.source_invoice).is_file():
        shutil.copy2(record.source_invoice, invoice_out)
        record.archived_invoice = str(invoice_out.relative_to(run_dir))
    elif record.source_invoice:
        record.reasons.append(f"源发票文件缺失：{Path(record.source_invoice).name}")
        record.archived_invoice = ""

    if record.source_itinerary and Path(record.source_itinerary).is_file():
        itinerary_out = target / f"{stem}_行程单.pdf"
        shutil.copy2(record.source_itinerary, itinerary_out)
        record.archived_itinerary = str(itinerary_out.relative_to(run_dir))

    # 支持材料（订单收据等）：紧跟发票，命名带类型，汇总 PDF 会把它排在发票后面
    for index, item in enumerate(record.supporting, start=1):
        source = Path(item.get("path") or "")
        if not source.is_file():
            continue
        label = safe_name(str(item.get("kind") or "证明"), 20)
        out = target / f"{stem}_{label}{'' if index == 1 else index}.pdf"
        try:
            shutil.copy2(source, out)
        except OSError:
            continue
        item["archived"] = str(out.relative_to(run_dir))

    if record.source_xml and Path(record.source_xml).is_file():
        raw_out = run_dir / RAW_DIR / f"{stem}.xml"
        raw_out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(record.source_xml, raw_out)
        record.archived_xml = str(raw_out.relative_to(run_dir))


def place_orphan_itinerary(run_dir: Path, path: str, filename: str) -> str:
    target = run_dir / QUARANTINE / safe_name(classify.R_ORPHAN_ITINERARY, 80)
    target.mkdir(parents=True, exist_ok=True)
    out = target / safe_name(filename, 150)
    if out.suffix.lower() != ".pdf":
        out = out.with_suffix(".pdf")
    shutil.copy2(path, out)
    return str(out.relative_to(run_dir))


# 工具自己会生成的顶层条目形态；出现别的，说明有人手工加工过
_GENERATED_TOP = re.compile(r"^(00_.+|[0-9]{2}_.+明细|99_.+|_原始数据)$")


def _has_handmade_content(path: Path) -> str:
    """返回第一个"不像工具生成"的顶层条目名；没有就返回空串。"""
    try:
        entries = list(path.iterdir())
    except OSError:
        return "目录读不了"
    for entry in entries:
        if not _GENERATED_TOP.match(entry.name):
            return entry.name
    return ""


def consolidate_redundant(
    root: Path, run_dir: Path, records: list[Record],
    window: tuple[date, date] | None = None, log=print
) -> list[str]:
    """把"票已经全在新目录里"的旧目录并掉。

    判据是**票的集合**，不是采集窗口：
    偶发补档天然用窄窗口（2026-10-06 那次是 --since 10-06 --before 10-07），
    跟月度窗口永远不相等，用"窗口相等"当判据这种场景 100% 失效（实测漏了一个目录）。

    三道保险，任何一条命中就不删：
    1. 旧目录里有工具不会生成的东西 —— 说明手工加工过（例如 03_已至报销单）
    2. 旧目录已复核 —— 人签过字，不自动清
    3. 旧目录有票在新目录里找不到 —— 删了就丢票
    """
    have = {r.invoice_number for r in records if r.invoice_number and r.invoice_number != "未识别"}
    removed: list[str] = []
    if not root.is_dir():
        return removed

    for path in sorted(root.iterdir()):
        if not path.is_dir() or path.resolve() == run_dir.resolve():
            continue
        summary_file = path / "00_审计摘要.json"
        if not summary_file.is_file():
            continue
        try:
            payload = json.loads(summary_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue

        handmade = _has_handmade_content(path)
        if handmade:
            log(f"[合并] 保留 {path.name}：里面有非工具生成的条目（{handmade}），可能被手工加工过")
            continue
        # 同一采集窗口的旧目录就是"同一批票的另一次运行"，重跑理应替换它 ——
        # 否则月中每补一次票就多堆一个目录（实测堆到 3 个）。窗口不同才用"已复核"兜底。
        other_window = payload.get("window") or {}
        same_window = (window is not None and (other_window.get("since"), other_window.get("before"))
                       == (window[0].isoformat(), window[1].isoformat()))
        reviewed = (payload.get("review") or {}).get("status") == "已复核"
        if reviewed and not same_window:
            log(f"[合并] 保留 {path.name}：已复核签字且采集窗口不同，不自动清理")
            continue
        if reviewed and same_window:
            log(f"[合并] {path.name} 与本次同一采集窗口，属重跑，将用新结果替换")

        numbers: set[str] = set()
        detail = path / "00_审计明细.json"
        if detail.is_file():
            try:
                numbers = {
                    str(item.get("invoice_number"))
                    for item in json.loads(detail.read_text(encoding="utf-8"))
                    if item.get("invoice_number") and item.get("invoice_number") != "未识别"
                }
            except (OSError, ValueError, TypeError):
                numbers = set()

        missing = numbers - have
        if missing:
            log(f"[合并] 保留 {path.name}：它有新目录里没有的发票号 {sorted(missing)}")
            continue
        shutil.rmtree(path)
        removed.append(path.name)
        log(f"[合并] 已并入并删除冗余目录：{path.name}（{len(numbers)} 张发票全部已在新目录中）")
    return removed


def prepare_run_dir(root: Path, name: str, force: bool) -> Path:
    """幂等闸门：目标目录已存在且非空时拒绝覆盖（除非 force）。"""
    run_dir = root / name
    if run_dir.exists():
        has_content = any(run_dir.iterdir())
        if has_content and not force:
            raise FileExistsError(
                f"运行目录已存在且非空，为避免覆盖已停止：{run_dir}\n"
                f"确认要重建请加 --force（会先清空该目录）。"
            )
        if force:
            # 重建会整个删掉目录。里面要是有人工放进去的东西（截图、补充凭证…），
            # 删了就找不回来 —— 实测丢过一张「货拉拉结算订单.jpg」。
            # 所以和冗余清理一样，先看有没有非工具生成的顶层条目，有就拒绝。
            handmade = _has_handmade_content(run_dir)
            if handmade:
                raise PermissionError(
                    f"运行目录里有手工放进去的东西，拒绝用 --force 清空：{run_dir}\n"
                    f"  发现：{handmade}\n"
                    f"先把它们移出去，或换一个归档根目录重跑（--out-root）。"
                )
            try:
                shutil.rmtree(run_dir)
            except PermissionError as exc:
                # 最常见的原因：Excel 正开着 00_发票审计明细及汇总.xlsx。
                # 直接抛 WinError 32 没人看得懂，这里翻译成人话。
                busy = str(exc.filename or "").rsplit("\\", 1)[-1] or "某个文件"
                raise PermissionError(
                    f"无法清空运行目录，文件被占用：{busy}\n"
                    f"多半是 Excel 正开着这个目录里的表格。关掉它再重跑。"
                ) from exc
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir
