import { fetchJson, postJson } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  BatchReceipt,
  CoverageItem,
  EntryRow,
  HarvestStartResult,
  OverviewResult,
  PageResult,
  CrossModuleResult,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const result: PageResult = await fetchJson(`/api/${key}?${query}`)
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  return await postJson(`/api/${key}`, { values })
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  return await postJson(`/api/${key}/${id}/actions`, { action })
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await fetch(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  return await fetchJson('/api/overview')
}

/** 跨模块关联查询：查询 target 模块中引用 source 模块中 sourceId 的记录 */
export async function crossModuleQuery(
  sourceModule: string,
  sourceId: number,
  targetModule: string,
  linkField?: string,
): Promise<CrossModuleResult> {
  const params = new URLSearchParams()
  if (linkField) params.set('link_field', linkField)
  const query = params.toString()
  return await fetchJson(`/api/cross/${sourceModule}/${sourceId}/${targetModule}${query ? '?' + query : ''}`)
}

/** 查看模块的跨模块引用关系 */
export async function moduleReferences(module: string): Promise<{
  module: string
  entity: string
  references_out: Record<string, string>
  referenced_by: { module: string; via_field: string }[]
}> {
  return await fetchJson(`/api/refs/${module}`)
}

/** 全程链路追踪：从任意模块的记录出发，获取完整上下游链路 */
export async function traceEntryChain(
  module: string,
  entryId: number,
): Promise<{
  entry: { module: string; id: number; data: Record<string, unknown> }
  upstream: { module: string; field: string; value: string; data: Record<string, unknown> }[]
  downstream: { module: string; field: string; value: string; data: Record<string, unknown> }[]
  upstream_count: number
  downstream_count: number
}> {
  return await fetchJson(`/api/trace/${module}/${entryId}`)
}

/** 全链路完整性校验：检查所有三条业务链路的跨模块引用是否都有效 */
export type ChainCheckReport = Record<string, { entries: number; errors: string[]; status: string }> & {
  _summary: { total_chains: number; total_errors: number; all_valid: boolean }
}

export async function checkChains(): Promise<ChainCheckReport> {
  return await fetchJson('/api/chains/check')
}

// ===== 施药批签 =====

export type BatchProofInput = {
  类型: '纸单' | '补报'
  精确施药时间?: string
  最早施药日期?: string
  最晚施药日期?: string
  证明说明?: string
}

export type BatchLineInput = {
  line_id?: number
  更正地块: string
  更正面积: string
  proofs: BatchProofInput[]
}

/** 多选施药记录后一次提交批签（同一施用事实的多条地块更正）。 */
export async function submitPesticideBatch(input: {
  施药记录ID: number
  负责人?: string
  备注说明?: string
  lines: BatchLineInput[]
}): Promise<{ ok: boolean; message: string; receipt: BatchReceipt }> {
  return await postJson('/api/pesticide/batch', input)
}

/** 修正退回行后重投；已签行须原样随传，后端不会改其覆盖与签字。 */
export async function resubmitPesticideBatch(
  batchId: number,
  input: { 负责人?: string; 备注说明?: string; lines: BatchLineInput[] },
): Promise<{ ok: boolean; message: string; receipt: BatchReceipt }> {
  return await postJson(`/api/pesticide/batch/${batchId}/resubmit`, input)
}

/** 复核一条补报精确时间。 */
export async function reviewSupplement(
  batchId: number,
  lineId: number,
  proofId: number,
  approve: boolean,
): Promise<{ ok: boolean; message: string; receipt: BatchReceipt }> {
  return await postJson(
    `/api/pesticide/batch/${batchId}/lines/${lineId}/proofs/${proofId}/review?approve=${approve ? 'true' : 'false'}`,
    {},
  )
}

/** 施药批签回执列表。 */
export async function listPesticideBatches(): Promise<{ items: BatchReceipt[]; total: number }> {
  return await fetchJson('/api/pesticide/batch')
}

/** 采收只读：实际覆盖到本地块的已签施药日期。 */
export async function plotPesticideCoverage(plotId: string): Promise<{ 地块: string; coverage: CoverageItem[] }> {
  return await fetchJson(`/api/pesticide/coverage/${encodeURIComponent(plotId)}`)
}

/** 采收工作台开工核对：按批签回执同时核对实际地块与施药间隔。 */
export async function harvestStartCheck(input: {
  地块: string
  计划采收日期: string
  模式: 'strict' | 'range'
  备注说明?: string
}): Promise<HarvestStartResult> {
  return await postJson('/api/pesticide/harvest-start-check', input)
}