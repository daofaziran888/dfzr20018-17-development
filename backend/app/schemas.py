"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class BatchProofPayload(BaseModel):
    """批签单行的施药日期/时间证明：纸单（日期或区间）或补报（精确时间）。"""
    类型: str = Field(description="纸单 或 补报")
    精确施药时间: str | None = None
    最早施药日期: str | None = None
    最晚施药日期: str | None = None
    证明说明: str | None = None


class BatchLinePayload(BaseModel):
    """一次批签提交里的单条地块更正行。"""
    line_id: int | None = None
    更正地块: str
    更正面积: str
    proofs: list[BatchProofPayload] = Field(default_factory=list)


class PesticideBatchPayload(BaseModel):
    """多选施药记录后一次提交的批签入口载荷（当前限定同一次作业/同一施药记录）。"""
    施药记录ID: int
    负责人: str | None = None
    备注说明: str | None = None
    lines: list[BatchLinePayload]


class BatchResubmitPayload(BaseModel):
    """重投：只允许修正退回行，已签行沿用原签字、覆盖地块不得变更。"""
    负责人: str | None = None
    备注说明: str | None = None
    lines: list[BatchLinePayload]


class HarvestStartPayload(BaseModel):
    """采收工作台开工请求：按施药批签回执同时核对实际地块与施药间隔。"""
    地块: str
    计划采收日期: str
    模式: str = Field(default="strict", description="strict=只认已核验精确/区间证明；range=允许可验证作业时间区间")
    备注说明: str | None = None
