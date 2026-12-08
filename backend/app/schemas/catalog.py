"""HTTP schemas for catalog."""

from __future__ import annotations

from typing import Any

from juling_catalog_core import MediaType
from pydantic import BaseModel


class CatalogEntryHit(BaseModel):
    """一个命中的模型条目。``maker``、``name`` 与 ``media_type`` 合起来标识条目，界面只展示显示名。

    ``discontinued`` 是条目在今天（UTC 日期）是否已下线，含关停日期已到的条目。
    """

    maker: str
    name: str
    media_type: MediaType
    display_name: str
    discontinued: bool


class CatalogSearchResponse(BaseModel):
    entries: list[CatalogEntryHit]


class NewEntryHints(BaseModel):
    """手动填写模型信息时随名字给出的提示：目录里已有的同名模型（有就应直接选择），以及视频模型按名字预设预填的
    可选时长（其他媒体类型为 ``null``）。"""

    existing: CatalogEntryHit | None
    durations: list[int] | None


class CatalogEntryKey(BaseModel):
    """条目身份：「模型厂商/官方模型名」，两栖模型再以媒体类型区分。"""

    maker: str
    name: str
    media_type: MediaType


class NewEntryBody(CatalogEntryKey):
    """用户手动填写的新条目。``display_name`` 不填用模型名称；``facts`` 缺省的字段取该媒体类型的默认值；
    ``price`` 是目录数据格式的价目表，不填即调用费用记为未定价。"""

    display_name: str | None = None
    facts: dict[str, Any] | None = None
    price: dict[str, Any] | None = None
