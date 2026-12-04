"""施药批签专用接口：批量更正提交、重投、补报复核、批签回执与采收开工核对。

路由必须在通用资源路由 resource 之前注册，否则 /api/pesticide/batch 这类
固定路径会被 /api/{module} 动态匹配抢先处理。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app.schemas import (
    BatchResubmitPayload,
    HarvestStartPayload,
    PesticideBatchPayload,
)
from app.services.pesticide_batch import pesticide_batch_service

router = APIRouter(prefix="/api/pesticide", tags=["施药批签"])


@router.get("/batch")
def list_batches() -> dict[str, Any]:
    """批签入口列表：多选施药记录后发起的批量更正单。"""
    batches = pesticide_batch_service.list_batches()
    return {
        "items": [pesticide_batch_service.build_receipt(batch) for batch in batches],
        "total": len(batches),
    }


@router.get("/batch/{batch_id}")
def get_batch(batch_id: int) -> dict[str, Any]:
    """单张施药批签回执。"""
    batch = pesticide_batch_service.get_batch(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail=f"批签单 {batch_id} 不存在")
    return pesticide_batch_service.build_receipt(batch)


@router.post("/batch")
def submit_batch(payload: PesticideBatchPayload) -> dict[str, Any]:
    """多选后一次提交：同一施药事实的多条地块更正批量签核。"""
    receipt, errors = pesticide_batch_service.submit_batch(payload)
    if errors:
        raise HTTPException(status_code=400, detail="；".join(errors))
    return {"ok": True, "message": "施药批签已提交，日期校验失败的行已退回经办修正",
            "receipt": receipt}


@router.post("/batch/{batch_id}/resubmit")
def resubmit_batch(batch_id: int, payload: BatchResubmitPayload) -> dict[str, Any]:
    """修正退回行后再次提交；已签行沿用原签字、覆盖地块不变。"""
    receipt, errors = pesticide_batch_service.resubmit_batch(batch_id, payload)
    if errors:
        raise HTTPException(status_code=400, detail="；".join(errors))
    return {"ok": True, "message": "批签已重投，仅退回行参与重新校验，已签行维持原签",
            "receipt": receipt}


@router.post("/batch/{batch_id}/lines/{line_id}/proofs/{proof_id}/review")
def review_supplement(batch_id: int, line_id: int, proof_id: int,
                      approve: bool = True) -> dict[str, Any]:
    """复核一条补报精确时间（已送未核 → 已核验/复核不通过）。"""
    receipt, message = pesticide_batch_service.review_supplement(
        batch_id, line_id, proof_id, approve)
    if receipt is None:
        raise HTTPException(status_code=400, detail=message)
    return {"ok": True, "message": message, "receipt": receipt}


@router.get("/coverage/{plot_id}")
def plot_coverage(plot_id: str) -> dict[str, Any]:
    """采收只读：实际覆盖到本地块的已签施药日期（无批签时回落原施药事实）。"""
    return {"地块": plot_id, "coverage": pesticide_batch_service.plot_coverage(plot_id)}


@router.post("/harvest-start-check")
def harvest_start_check(payload: HarvestStartPayload) -> dict[str, Any]:
    """采收工作台开工请求：按批签回执同时核对实际地块与施药间隔。"""
    from app.services.pesticide_batch import parse_iso_date
    planned = parse_iso_date(payload.计划采收日期)
    if planned is None:
        raise HTTPException(status_code=400, detail="计划采收日期格式应为 YYYY-MM-DD")
    if payload.模式 not in ("strict", "range"):
        raise HTTPException(status_code=400, detail="核验模式仅支持 strict 或 range")
    return pesticide_batch_service.harvest_start_check(
        payload.地块, planned, payload.模式)
