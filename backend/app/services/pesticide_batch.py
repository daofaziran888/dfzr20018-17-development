"""施药批签领域服务：同次作业批量更正施用面积、批量签核与采收核对。

业务规则（与需求逐条对应）：
- 多选后一次提交：一个批签批次承载同一施药事实的多条地块更正行；
- 更正必须合并回原施用事实：拆分前一条 4 亩不得给两块地各算 4 亩，
  以「面积守恒」（已签 + 退回覆盖合计 == 原面积）作为合并完成标志；
- 日期校验：纸单的日期/可验证区间可据最晚施药日核对安全间隔期；
  待复核的补报精确时间不参与通过判断；无任何可用日期证明的行退回经办修正；
- 重投只允许修正退回行，已签行沿用原签字，其实际覆盖地块不得变更；
- 采收只读实际覆盖到本地块的「已签」施药日期；历史已确认采收在尚无批签
  拆分时回落到原施药事实的覆盖，仍然查得到原覆盖；
- 采收开工请求按批签回执同时核对实际地块与施药间隔，结果区分未签/缺证范围。
"""
from __future__ import annotations

from datetime import date
from typing import Any

from app.store import store

MODULE = "pesticide_batch"
SIGNED = "已签"
RETURNED = "退回"
BATCH_DONE = "已完结"
BATCH_PROCESSING = "处理中"

# 采收核对的逐片结论
PASS = "通过"
PASS_RANGE = "通过（区间核验）"
HOLD_PENDING_PROOF = "待核（证明待复核）"
BLOCK_NO_PROOF = "不通过（缺施药日期证明）"
BLOCK_INTERVAL = "不通过（安全间隔期不足）"


def _today() -> date:
    return date.today()


def parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def parse_area_mu(value: Any) -> float:
    """把 '2.0亩' / '2.0' / 2.0 统一解析为亩数（float），非法值返回 0。"""
    if value is None:
        return 0.0
    text = str(value).replace("亩", "").strip()
    try:
        return float(text)
    except ValueError:
        return 0.0


def parse_interval_days(value: Any) -> int:
    """把 '2天' / '7 天' / '14' 解析为间隔天数，无法解析时返回 0。"""
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    return int(digits) if digits else 0


class PesticideBatchService:
    MODULE = MODULE
    ENTITY = "施药批签单"

    # ------------------------------------------------------------------ 读取
    def list_batches(self) -> list[dict[str, Any]]:
        return list(store.rows(MODULE))

    def get_batch(self, batch_id: int) -> dict[str, Any] | None:
        return store.find(MODULE, batch_id)

    def get_by_no(self, batch_no: str) -> dict[str, Any] | None:
        return store.find_by_field(MODULE, "批次编号", batch_no)

    # ------------------------------------------------------------ 批次/编号
    def _next_batch_no(self) -> str:
        existing = [row.get("批次编号", "") for row in store.rows(MODULE)]
        seq = len(existing) + 1
        candidate = f"PB-{_today().year}-{seq:03d}"
        # 同年序号撞号时向后顺延，保证编号唯一
        while candidate in existing:
            seq += 1
            candidate = f"PB-{_today().year}-{seq:03d}"
        return candidate

    def _next_line_id(self, batch: dict[str, Any]) -> int:
        return max((int(line.get("line_id", 0)) for line in batch.get("lines", [])), default=0) + 1

    def _next_proof_id(self, line: dict[str, Any]) -> int:
        return max((int(p.get("proof_id", 0)) for p in line.get("proofs", [])), default=0) + 1

    # ------------------------------------------------------------ 证明校验
    def _evaluate_proof(self, proof: dict[str, Any]) -> dict[str, Any]:
        """归一化一条证明并判断它能否支撑间隔核对。

        只有「已核验」的纸单（日期或区间）或已核验补报（精确时间）可参与通过；
        待复核补报一律不支撑通过，只作为待核信息保留。
        """
        ptype = str(proof.get("类型", "")).strip()
        status = str(proof.get("证明状态", "")).strip() or "待复核"
        exact = (proof.get("精确施药时间") or "").strip()
        earliest = parse_iso_date(proof.get("最早施药日期"))
        latest = parse_iso_date(proof.get("最晚施药日期"))
        exact_day = parse_iso_date(exact)

        if ptype == "纸单":
            if latest is None and exact_day is not None:
                latest = exact_day
            if earliest is None and latest is not None:
                earliest = latest
            usable = status == "已核验" and latest is not None
            kind = "区间" if earliest != latest else "精确日期"
            return {"usable": usable, "kind": kind, "earliest": earliest,
                    "latest": latest, "status": status, "type": ptype}

        if ptype == "补报":
            usable = status == "已核验" and exact_day is not None
            return {"usable": usable, "kind": "精确时间", "earliest": exact_day,
                    "latest": exact_day, "status": status, "type": ptype}

        return {"usable": False, "kind": "未知", "earliest": None,
                "latest": None, "status": status, "type": ptype or "未知"}

    def _line_verdict(self, line: dict[str, Any], interval_days: int,
                      harvest_day: date | None = None) -> dict[str, Any]:
        """汇总一行的证明，给出可用于间隔核对的最晚施药日与核验结论。"""
        harvest_day = harvest_day or _today()
        evaluated = [self._evaluate_proof(p) for p in line.get("proofs", [])]
        usable = [item for item in evaluated if item["usable"]]
        if not usable:
            pending = any(item["status"] == "待复核" for item in evaluated)
            return {
                "verified": False,
                "pending_review": pending,
                "earliest": None,
                "latest": None,
                "interval_ok": False,
                "reason": "存在待复核补报，尚不能据此核对间隔" if pending
                else "无可用施药日期证明",
            }
        # 可验证作业时间范围：取所有已核验证明的并集边界
        earliest = min(item["earliest"] for item in usable if item["earliest"])
        latest = max(item["latest"] for item in usable if item["latest"])
        gap = (harvest_day - latest).days
        return {
            "verified": True,
            "pending_review": any(item["status"] == "待复核" for item in evaluated),
            "earliest": earliest,
            "latest": latest,
            "interval_days_required": interval_days,
            "gap_days": gap,
            "interval_ok": gap >= interval_days,
            "reason": f"最晚施药日 {latest.isoformat()} 距采收 {gap} 天，要求间隔 {interval_days} 天",
        }

    # ------------------------------------------------------------ 提交批签
    def submit_batch(self, payload: Any) -> tuple[dict[str, Any] | None, list[str]]:
        with store.edit(MODULE):
            return self._submit_batch(payload)

    def _submit_batch(self, payload: Any) -> tuple[dict[str, Any] | None, list[str]]:
        errors: list[str] = []
        source = store.find("pesticide", int(payload.施药记录ID))
        if source is None:
            return None, [f"施药记录 {payload.施药记录ID} 不存在，无法发起批签"]
        if source.get("status") != "已确认":
            errors.append(f"施药记录 {source.get('登记编号')} 状态为 {source.get('status')}，仅已确认作业可批签更正")
        # 同一施用事实只允许一张批签单，后续更正在原单上重投，避免覆盖被重复计算
        if any(int(r.get("施药记录ID", -1)) == int(payload.施药记录ID)
               for r in store.rows(MODULE)):
            existing = next(r for r in store.rows(MODULE)
                            if int(r.get("施药记录ID", -1)) == int(payload.施药记录ID))
            return None, [
                f"施药记录 {source.get('登记编号')} 已存在批签单 {existing.get('批次编号')}，"
                "更正必须合并回原施用事实，请在原单上重投修正"]

        interval_days = parse_interval_days(source.get("安全间隔期"))
        original_area = parse_area_mu(source.get("施用面积"))
        raw_lines = payload.lines or []
        if not raw_lines:
            errors.append("批签至少需要一条地块更正行")

        # 第一遍：结构性校验（地块、面积、证明类型/纸单日期），任一不合法整单拒收
        seen_plots: set[str] = set()
        total_area = 0.0
        for idx, line in enumerate(raw_lines, start=1):
            plot_id = str(line.更正地块 or "").strip()
            if not plot_id:
                errors.append(f"第{idx}行缺少更正地块")
            elif store.find_by_field("plot", "登记编号", plot_id) is None:
                errors.append(f"第{idx}行地块编号 {plot_id} 不存在")
            if plot_id:
                if plot_id in seen_plots:
                    errors.append(f"第{idx}行地块 {plot_id} 在本批次重复出现")
                seen_plots.add(plot_id)
            area = parse_area_mu(line.更正面积)
            if area <= 0:
                errors.append(f"第{idx}行更正面积 {line.更正面积} 非法，必须为正数")
            total_area += area
            for p in line.proofs:
                ptype = str(p.类型 or "").strip()
                if ptype not in ("纸单", "补报"):
                    errors.append(f"第{idx}行证明类型 {ptype or '空'} 不支持，仅支持纸单/补报")
                if ptype == "纸单":
                    eval_proof = self._evaluate_proof({
                        "类型": "纸单", "证明状态": "已核验",
                        "精确施药时间": p.精确施药时间 or "",
                        "最早施药日期": p.最早施药日期 or "",
                        "最晚施药日期": p.最晚施药日期 or ""})
                    if eval_proof["latest"] is None:
                        errors.append(f"第{idx}行纸单缺少可解析的施药日期或日期区间")

        # 面积守恒：同一次作业的更正覆盖合计不得超过原施用面积（4 亩不能各算 4 亩）
        if total_area > original_area + 1e-9:
            errors.append(
                f"面积守恒失败：更正合计 {total_area:g} 亩超过原施用面积 {original_area:g} 亩，"
                "拆分前的一条施药不得给拆分后地块重复计面积")
        if errors:
            return None, errors

        # 第二遍：结构合法，逐行做日期/间隔业务校验，失败行退回经办修正
        prepared: list[dict[str, Any]] = []
        for line in raw_lines:
            plot_id = str(line.更正地块).strip()
            area = parse_area_mu(line.更正面积)
            proofs = []
            for p in line.proofs:
                proof = {
                    "proof_id": 0,
                    "类型": p.类型,
                    "证明状态": "待复核",
                    "精确施药时间": (p.精确施药时间 or "").strip(),
                    "最早施药日期": (p.最早施药日期 or "").strip(),
                    "最晚施药日期": (p.最晚施药日期 or "").strip(),
                    "证明说明": (p.证明说明 or "").strip(),
                    "提交日期": _today().isoformat(),
                    "复核日期": "",
                }
                # 纸单日期属于纸面事实，登记即按已核验处理；补报精确时间须人工复核
                if proof["类型"] == "纸单":
                    proof["证明状态"] = "已核验"
                    proof["复核日期"] = _today().isoformat()
                proofs.append(proof)

            verdict = self._line_verdict(
                {"proofs": proofs}, interval_days, harvest_day=_today())
            if verdict["verified"] and verdict["interval_ok"]:
                prepared.append({"plot": plot_id, "area": area, "status": SIGNED,
                                 "proofs": proofs, "reason": ""})
            else:
                prepared.append({"plot": plot_id, "area": area, "status": RETURNED,
                                 "proofs": proofs,
                                 "reason": "日期校验失败：" + verdict["reason"]})

        rows = store.rows(MODULE)
        batch = {
            "id": max((int(r.get("id", 0)) for r in rows), default=0) + 1,
            "status": BATCH_PROCESSING,
            "pending": True,
            "abnormal": any(item["status"] == RETURNED for item in prepared),
            "批次编号": self._next_batch_no(),
            "施药记录ID": int(payload.施药记录ID),
            "原登记编号": source.get("登记编号"),
            "原地块": source.get("关联地块"),
            "原施用面积": source.get("施用面积"),
            "安全间隔期": source.get("安全间隔期"),
            "提交次数": 1,
            "面积守恒": abs(total_area - original_area) < 1e-9,
            "负责人": (payload.负责人 or source.get("负责人") or "").strip(),
            "最近提交日期": _today().isoformat(),
            "备注说明": (payload.备注说明 or "").strip(),
            "lines": [],
        }
        signer = batch["负责人"] or source.get("负责人", "")
        for item in prepared:
            line_id = self._next_line_id(batch)
            line = {
                "line_id": line_id,
                "更正地块": item["plot"],
                "更正面积": f"{item['area']:g}亩",
                "状态": item["status"],
                "签字": signer if item["status"] == SIGNED else "",
                "签字日期": _today().isoformat() if item["status"] == SIGNED else "",
                "退回原因": item["reason"],
                "proofs": [{**p, "proof_id": idx} for idx, p in enumerate(item["proofs"], start=1)],
            }
            batch["lines"].append(line)
        self._refresh_batch_totals(batch)
        rows.append(batch)
        return self.build_receipt(batch), []

    # ------------------------------------------------------------ 重投
    def resubmit_batch(self, batch_id: int, payload: Any) -> tuple[dict[str, Any] | None, list[str]]:
        with store.edit(MODULE):
            return self._resubmit_batch(batch_id, payload)

    def _resubmit_batch(self, batch_id: int, payload: Any) -> tuple[dict[str, Any] | None, list[str]]:
        batch = store.find(MODULE, batch_id)
        if batch is None:
            return None, [f"批签单 {batch_id} 不存在"]
        if batch["status"] != BATCH_PROCESSING:
            return None, [f"批签单 {batch.get('批次编号')} 已完结，不能再重投"]

        source = store.find("pesticide", int(batch["施药记录ID"]))
        interval_days = parse_interval_days(batch.get("安全间隔期"))
        original_area = parse_area_mu(batch.get("原施用面积"))
        signed_lines = [ln for ln in batch["lines"] if ln["状态"] == SIGNED]
        signed_plots = {ln["更正地块"] for ln in signed_lines}

        incoming = {str(line.更正地块 or "").strip(): line for line in (payload.lines or [])}
        # 重投不得改动已签行的实际覆盖地块
        tampered = sorted(signed_plots - set(incoming))
        if tampered:
            return None, [
                "已签行沿用原签字，重投不能改变其实际覆盖地块；缺失已签地块："
                + "、".join(tampered)]

        errors: list[str] = []
        for line in payload.lines or []:
            plot_id = str(line.更正地块 or "").strip()
            if plot_id in signed_plots:
                existing = next(ln for ln in signed_lines if ln["更正地块"] == plot_id)
                if parse_area_mu(line.更正面积) != parse_area_mu(existing["更正面积"]):
                    errors.append(f"已签地块 {plot_id} 的覆盖面积不得在重投中变更")
            elif store.find_by_field("plot", "登记编号", plot_id) is None and plot_id:
                errors.append(f"地块编号 {plot_id} 不存在")

        # 只重新评估退回行；已签行原样保留（原签字、原覆盖、原证明）
        for line in batch["lines"]:
            if line["状态"] != RETURNED:
                continue
            plot_id = line["更正地块"]
            updated = incoming.get(plot_id)
            if updated is None:
                continue  # 本次未修正的退回行保持退回
            new_area = parse_area_mu(updated.更正面积)
            if new_area > 0:
                line["更正面积"] = f"{new_area:g}亩"
            proofs = []
            for p in updated.proofs:
                proof = {
                    "proof_id": self._next_proof_id(line),
                    "类型": p.类型,
                    "证明状态": "待复核",
                    "精确施药时间": (p.精确施药时间 or "").strip(),
                    "最早施药日期": (p.最早施药日期 or "").strip(),
                    "最晚施药日期": (p.最晚施药日期 or "").strip(),
                    "证明说明": (p.证明说明 or "").strip(),
                    "提交日期": _today().isoformat(),
                    "复核日期": "",
                }
                if proof["类型"] == "纸单":
                    eval_proof = self._evaluate_proof({**proof, "证明状态": "已核验"})
                    if eval_proof["latest"] is not None:
                        proof["证明状态"] = "已核验"
                        proof["复核日期"] = _today().isoformat()
                proofs.append(proof)
            line["proofs"] = proofs
            verdict = self._line_verdict(line, interval_days, harvest_day=_today())
            if verdict["verified"] and verdict["interval_ok"]:
                line["状态"] = SIGNED
                line["签字"] = (payload.负责人 or batch.get("负责人") or source.get("负责人", ""))
                line["签字日期"] = _today().isoformat()
                line["退回原因"] = ""
            else:
                line["退回原因"] = "日期校验失败：" + verdict["reason"]

        total_area = sum(parse_area_mu(ln["更正面积"]) for ln in batch["lines"])
        if total_area > original_area + 1e-9:
            errors.append(
                f"面积守恒失败：更正合计 {total_area:g} 亩超过原施用面积 {original_area:g} 亩")
        if errors:
            return None, errors

        batch["提交次数"] = int(batch.get("提交次数", 1)) + 1
        batch["最近提交日期"] = _today().isoformat()
        if payload.负责人:
            batch["负责人"] = payload.负责人.strip()
        if payload.备注说明:
            batch["备注说明"] = payload.备注说明.strip()
        self._refresh_batch_totals(batch)
        return self.build_receipt(batch), []

    def _refresh_batch_totals(self, batch: dict[str, Any]) -> None:
        lines = batch.get("lines", [])
        signed = [ln for ln in lines if ln["状态"] == SIGNED]
        returned = [ln for ln in lines if ln["状态"] == RETURNED]
        signed_area = sum(parse_area_mu(ln["更正面积"]) for ln in signed)
        returned_area = sum(parse_area_mu(ln["更正面积"]) for ln in returned)
        original_area = parse_area_mu(batch.get("原施用面积"))
        total_area = signed_area + returned_area
        batch["已签面积"] = f"{signed_area:g}亩"
        batch["退回面积"] = f"{returned_area:g}亩"
        batch["面积守恒"] = abs(total_area - original_area) < 1e-9
        batch["abnormal"] = bool(returned)
        if not returned and batch["面积守恒"]:
            batch["status"] = BATCH_DONE
            batch["pending"] = False
        else:
            batch["status"] = BATCH_PROCESSING
            batch["pending"] = True

    # ------------------------------------------------------------ 补报复核
    def review_supplement(self, batch_id: int, line_id: int, proof_id: int,
                          approve: bool) -> tuple[dict[str, Any] | None, str]:
        with store.edit(MODULE):
            batch = store.find(MODULE, batch_id)
            if batch is None:
                return None, "批签单不存在"
            line = next((ln for ln in batch["lines"] if int(ln.get("line_id")) == line_id), None)
            if line is None:
                return None, "更正行不存在"
            proof = next((p for p in line.get("proofs", []) if int(p.get("proof_id")) == proof_id), None)
            if proof is None:
                return None, "补报证明不存在"
            if proof.get("类型") != "补报":
                return None, "仅补报类型的精确时间需要复核"
            if proof.get("证明状态") != "待复核":
                return None, f"该补报已为{proof.get('证明状态')}，无需重复复核"

            if not approve:
                proof["证明状态"] = "复核不通过"
                proof["复核日期"] = _today().isoformat()
                return self.build_receipt(batch), "补报复核不通过，仍不能作为施药时间依据"

            if parse_iso_date(proof.get("精确施药时间")) is None:
                return None, "补报的精确施药时间无法解析，不能核准"
            proof["证明状态"] = "已核验"
            proof["复核日期"] = _today().isoformat()

            # 复核通过后重新评估该行；已签行不允许借复核改变覆盖，只刷新依据
            if line["状态"] == RETURNED:
                interval_days = parse_interval_days(batch.get("安全间隔期"))
                verdict = self._line_verdict(line, interval_days, harvest_day=_today())
                if verdict["verified"] and verdict["interval_ok"]:
                    line["状态"] = SIGNED
                    line["签字"] = batch.get("负责人", "")
                    line["签字日期"] = _today().isoformat()
                    line["退回原因"] = ""
            self._refresh_batch_totals(batch)
            return self.build_receipt(batch), "补报时间已核验，已纳入施药批签回执"

    # ------------------------------------------------------------ 批签回执
    def build_receipt(self, batch: dict[str, Any]) -> dict[str, Any]:
        """施药批签回执：让采收人员核对本地块对应本次作业的哪片范围与间隔日期。"""
        interval_days = parse_interval_days(batch.get("安全间隔期"))
        line_receipts = []
        for ln in batch.get("lines", []):
            verdict = self._line_verdict(ln, interval_days, harvest_day=_today())
            line_receipts.append({
                "line_id": ln.get("line_id"),
                "更正地块": ln.get("更正地块"),
                "更正面积": ln.get("更正面积"),
                "状态": ln.get("状态"),
                "签字": ln.get("签字"),
                "签字日期": ln.get("签字日期"),
                "退回原因": ln.get("退回原因", ""),
                "证明清单": [
                    {
                        "proof_id": p.get("proof_id"),
                        "类型": p.get("类型"),
                        "证明状态": p.get("证明状态"),
                        "精确施药时间": p.get("精确施药时间", ""),
                        "最早施药日期": p.get("最早施药日期", ""),
                        "最晚施药日期": p.get("最晚施药日期", ""),
                        "证明说明": p.get("证明说明", ""),
                    }
                    for p in ln.get("proofs", [])
                ],
                "可验证作业时间范围": {
                    "最早": verdict["earliest"].isoformat() if verdict["earliest"] else None,
                    "最晚": verdict["latest"].isoformat() if verdict["latest"] else None,
                    "已核验": verdict["verified"],
                    "含待复核证明": verdict["pending_review"],
                    "核对说明": verdict["reason"],
                },
            })
        return {
            "id": batch.get("id"),
            "批次编号": batch.get("批次编号"),
            "status": batch.get("status"),
            "原登记编号": batch.get("原登记编号"),
            "原地块": batch.get("原地块"),
            "原施用面积": batch.get("原施用面积"),
            "安全间隔期": batch.get("安全间隔期"),
            "面积守恒": batch.get("面积守恒"),
            "已签面积": batch.get("已签面积"),
            "退回面积": batch.get("退回面积"),
            "提交次数": batch.get("提交次数"),
            "最近提交日期": batch.get("最近提交日期"),
            "负责人": batch.get("负责人"),
            "lines": line_receipts,
        }

    # ------------------------------------------------------------ 只读覆盖
    def plot_coverage(self, plot_id: str) -> list[dict[str, Any]]:
        """采收只读：实际覆盖到该地块的已签施药日期；无批签拆分时回落原施药事实。"""
        coverage: list[dict[str, Any]] = []
        for batch in store.rows(MODULE):
            for ln in batch.get("lines", []):
                if ln.get("更正地块") != plot_id or ln.get("状态") != SIGNED:
                    continue
                interval_days = parse_interval_days(batch.get("安全间隔期"))
                verdict = self._line_verdict(ln, interval_days)
                coverage.append({
                    "来源": "施药批签",
                    "批次编号": batch.get("批次编号"),
                    "原登记编号": batch.get("原登记编号"),
                    "地块": plot_id,
                    "覆盖面积": ln.get("更正面积"),
                    "安全间隔期": batch.get("安全间隔期"),
                    "签字": ln.get("签字"),
                    "签字日期": ln.get("签字日期"),
                    "最早施药日期": verdict["earliest"].isoformat() if verdict["earliest"] else None,
                    "最晚施药日期": verdict["latest"].isoformat() if verdict["latest"] else None,
                    "含待复核证明": verdict["pending_review"],
                })
        if coverage:
            return coverage

        # 历史已经确认的采收查得到原覆盖：尚无批签拆分时回落到原施药记录
        for pest in store.rows("pesticide"):
            if pest.get("关联地块") == plot_id and pest.get("status") == "已确认":
                coverage.append({
                    "来源": "原始施药记录",
                    "批次编号": None,
                    "原登记编号": pest.get("登记编号"),
                    "地块": plot_id,
                    "覆盖面积": pest.get("施用面积"),
                    "安全间隔期": pest.get("安全间隔期"),
                    "签字": pest.get("负责人"),
                    "签字日期": pest.get("施药日期"),
                    "最早施药日期": pest.get("施药日期"),
                    "最晚施药日期": pest.get("施药日期"),
                    "含待复核证明": False,
                })
        return coverage

    # ------------------------------------------------------------ 采收开工核对
    def harvest_start_check(self, plot_id: str, planned_day: date,
                            mode: str = "strict") -> dict[str, Any]:
        """按施药批签回执同时核对实际地块和施药间隔，逐片给结论。"""
        plot = store.find_by_field("plot", "登记编号", plot_id)
        coverage = self.plot_coverage(plot_id)
        checks = []
        any_block = False
        any_hold = False
        any_range_pass = False

        for cov in coverage:
            interval_days = parse_interval_days(cov.get("安全间隔期"))
            latest = parse_iso_date(cov.get("最晚施药日期"))
            earliest = parse_iso_date(cov.get("最早施药日期"))
            pending = bool(cov.get("含待复核证明"))
            base = {
                "原登记编号": cov.get("原登记编号"),
                "批次编号": cov.get("批次编号"),
                "来源": cov.get("来源"),
                "覆盖面积": cov.get("覆盖面积"),
                "安全间隔期": cov.get("安全间隔期"),
                "最早施药日期": cov.get("最早施药日期"),
                "最晚施药日期": cov.get("最晚施药日期"),
            }
            if latest is None:
                decision = BLOCK_NO_PROOF
                reason = "该范围无已核验施药日期，禁止据此开工"
                any_block = True
            else:
                gap = (planned_day - latest).days
                base["距最晚施药天数"] = gap
                if gap < interval_days:
                    decision = BLOCK_INTERVAL
                    reason = f"间隔 {gap} 天 < 要求 {interval_days} 天"
                    any_block = True
                elif mode == "range" and earliest is not None and earliest != latest:
                    decision = PASS_RANGE
                    reason = (f"按可验证作业时间区间 {earliest.isoformat()}~"
                              f"{latest.isoformat()} 核验，最晚日间隔 {gap} 天 ≥ {interval_days} 天")
                    any_range_pass = True
                else:
                    decision = PASS
                    reason = f"最晚施药日间隔 {gap} 天 ≥ 要求 {interval_days} 天"
                if pending and decision in (PASS, PASS_RANGE):
                    # 存在待复核补报时，strict 保持待核；range 允许据区间完成但需标注
                    if mode == "strict":
                        decision = HOLD_PENDING_PROOF
                        reason = "补报精确时间已送尚未复核，采收保持待核；可改用区间核验"
                        any_hold = True
            checks.append({**base, "结论": decision, "说明": reason})

        if not coverage:
            overall = BLOCK_NO_PROOF
            suggestion = "该地块没有任何已签施药覆盖，先完成施药批签再申请开工"
            any_block = True
        elif any_block:
            overall = BLOCK_NO_PROOF
            suggestion = "存在缺证或间隔不足范围，禁止整体开工；先让经办修正退回行"
        elif any_hold:
            overall = HOLD_PENDING_PROOF
            suggestion = "可保持原采收待核，或改用 range 模式据可验证作业时间区间完成检查"
        elif any_range_pass:
            overall = PASS_RANGE
            suggestion = "区间核验通过，可开工；待复核补报不改变已签覆盖"
        else:
            overall = PASS
            suggestion = "实际地块与施药间隔均核对通过，可开工"

        signed_plots = {
            ln.get("更正地块")
            for batch in store.rows(MODULE)
            for ln in batch.get("lines", [])
            if ln.get("状态") == SIGNED
        }
        missing_ranges = []
        for batch in store.rows(MODULE):
            for ln in batch.get("lines", []):
                if ln.get("状态") == RETURNED:
                    missing_ranges.append({
                        "批次编号": batch.get("批次编号"),
                        "地块": ln.get("更正地块"),
                        "覆盖面积": ln.get("更正面积"),
                        "退回原因": ln.get("退回原因"),
                    })
        return {
            "地块": plot_id,
            "地块存在": plot is not None,
            "计划采收日期": planned_day.isoformat(),
            "核验模式": mode,
            "总体结论": overall,
            "处置建议": suggestion,
            "覆盖核对": checks,
            "已签覆盖地块": sorted(signed_plots),
            "仍缺证范围": missing_ranges,
        }


pesticide_batch_service = PesticideBatchService()
