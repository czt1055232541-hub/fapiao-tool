"""跨层传递的数据结构。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class MailInfo:
    uid: str
    mailbox: str
    subject: str
    sender: str
    date: str
    message_id: str = ""
    text: str = ""


@dataclass
class Attachment:
    mail_uid: str
    mailbox: str
    index: int
    filename: str
    content_type: str
    size: int
    path: str = ""
    kind: str = ""  # invoice / itinerary / companion / other / ignored
    role: str = ""  # pdf / xml / ofd / image / other
    preview: str = ""  # 分类用的内容片段；--replay 靠它复算 kind，避免用过期判定

    @property
    def base_key(self) -> str:
        from .textutil import strip_suffix

        stem = self.filename
        for ext in (".pdf", ".xml", ".ofd", ".jpg", ".jpeg", ".png"):
            if stem.lower().endswith(ext):
                stem = stem[: -len(ext)]
                break
        return strip_suffix(
            stem,
            (
                "电子发票",
                "发票",
                "电子行程单",
                "行程单",
                "电子客票",
                "（发票）",
                "(发票)",
            ),
        ).strip(" _-（）()")


@dataclass
class Group:
    """一封邮件里的"一张发票"及其同伴（XML/OFD/图片）与行程单。"""

    key: str
    mail: MailInfo
    invoice: Attachment | None = None
    companions: list[Attachment] = field(default_factory=list)
    itineraries: list[Attachment] = field(default_factory=list)


@dataclass
class Meta:
    invoice_number: str = ""
    issue_date: str = ""
    travel_date: str = ""
    total: float | None = None
    buyer_name: str = ""
    buyer_tax_id: str = ""
    seller_name: str = ""
    seller_tax_id: str = ""
    item_names: list[str] = field(default_factory=list)
    is_rail: bool = False
    is_refund: bool = False
    source_format: str = ""  # xml / pdf / none
    error: str = ""


@dataclass
class ItineraryMeta:
    date: str = ""
    cities: list[str] = field(default_factory=list)
    amount: float | None = None


@dataclass
class Record:
    seq: int = 0
    buyer: str = ""
    purpose: str = ""
    travel_date: str = ""
    location: str = ""
    kind: str = ""
    amount: float = 0.0
    invoice_number: str = ""
    issue_date: str = ""
    seller: str = ""
    status: str = ""
    reasons: list[str] = field(default_factory=list)
    inferred_from: str = ""   # 行程是按什么证据推断来的（人工复核要看这个）
    trip_city: str = ""       # 往返机票配对后统一的城市（覆盖 location 推导）
    expense_item: str = ""    # 开支项目：按「开具公司」查表推断（顺丰->运费、深度求索->Token 充值）
    remark: str = ""          # 发票备注里能读出来的行程/事由摘要
    date_source: str = ""     # 行程日期从哪来：备注 / 行程单 / 票面 / 开票日（推定）
    is_airport_transfer: bool = False  # 接送机：算差旅，不算杭州市内通勤
    needs_itinerary: bool = False      # 单张打车费超过门槛，汇总材料里必须附行程单
    needs_material_list: bool = False  # 材料费：报销时要另附自购材料清单
    needs_receipt: bool = False        # 快递/运费：报销时要另附订单收据
    rides: list[list[str]] = field(default_factory=list)  # 行程单逐单明细 [[日期,时刻,金额]]
    supporting: list[dict] = field(default_factory=list)  # 支持材料（订单收据等），归档后带 archived 字段
    category: str = ""
    included: bool = False
    archived_invoice: str = ""
    archived_itinerary: str = ""
    archived_xml: str = ""
    source_invoice: str = ""
    source_itinerary: str = ""
    source_xml: str = ""
    trip_folder: str = ""
    mail_uid: str = ""
    mail_subject: str = ""
    mail_date: str = ""
    amount_scope: str = ""
    archive_status: str = "已归档"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Skipped:
    kind: str
    reason: str
    mail_uid: str = ""
    subject: str = ""
    filename: str = ""
