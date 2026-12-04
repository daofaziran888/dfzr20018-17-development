/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

export type CrossModuleResult = {
  source: { module: string; id: number; entry: EntryRow | null }
  target_module: string
  link_field: string
  items: EntryRow[]
  count: number
}

/** 施药批签回执中的单条证明（纸单/补报）。 */
export type BatchProof = {
  proof_id: number
  类型: string
  证明状态: string
  精确施药时间: string
  最早施药日期: string
  最晚施药日期: string
  证明说明: string
  复核日期?: string
  提交日期?: string
}

/** 批签回执中的地块更正行。 */
export type BatchReceiptLine = {
  line_id: number
  更正地块: string
  更正面积: string
  状态: string
  签字: string
  签字日期: string
  退回原因: string
  证明清单: BatchProof[]
  可验证作业时间范围: {
    最早: string | null
    最晚: string | null
    已核验: boolean
    含待复核证明: boolean
    核对说明: string
  }
}

/** 施药批签回执。 */
export type BatchReceipt = {
  id: number
  批次编号: string
  status: string
  原登记编号: string
  原地块: string
  原施用面积: string
  安全间隔期: string
  面积守恒: boolean
  已签面积: string
  退回面积: string
  提交次数: number
  最近提交日期: string
  负责人: string
  lines: BatchReceiptLine[]
}

/** 采收只读覆盖项。 */
export type CoverageItem = {
  来源: string
  批次编号: string | null
  原登记编号: string
  地块: string
  覆盖面积: string
  安全间隔期: string
  签字: string
  签字日期: string | null
  最早施药日期: string | null
  最晚施药日期: string | null
  含待复核证明: boolean
}

/** 采收开工核对结果。 */
export type HarvestStartResult = {
  地块: string
  地块存在: boolean
  计划采收日期: string
  核验模式: string
  总体结论: string
  处置建议: string
  覆盖核对: {
    原登记编号: string
    批次编号: string | null
    来源: string
    覆盖面积: string
    安全间隔期: string
    最早施药日期: string | null
    最晚施药日期: string | null
    距最晚施药天数?: number
    结论: string
    说明: string
  }[]
  已签覆盖地块: string[]
  仍缺证范围: { 批次编号: string; 地块: string; 覆盖面积: string; 退回原因: string }[]
}
