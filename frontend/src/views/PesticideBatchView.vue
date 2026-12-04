<template>
  <section class="page" data-module="pesticide-batch">
    <header class="page-head">
      <div>
        <h2>施药批签</h2>
        <p class="page-desc">
          多选同一作业的地块更正一次提交；拆分更正必须合并回原施用事实，4 亩不得给两块地各算 4 亩。
          日期校验失败的行退回修正后重投，已签行沿用原签字、覆盖地块不变。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-batch-create" type="button" @click="openCreate">
          发起批签
        </button>
        <button class="btn" type="button" @click="reload">刷新回执</button>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" role="alert">{{ errorMessage }}</p>
    <p v-if="infoMessage" class="info-text" role="status">{{ infoMessage }}</p>

    <h3 class="section-title">批签回执</h3>
    <div class="table-scroll">
      <table class="data-table">
        <thead>
          <tr>
            <th>批次编号</th><th>原施药</th><th>原面积</th><th>间隔期</th>
            <th>面积守恒</th><th>已签/退回</th><th>状态</th><th>提交次数</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="batch in batches" :key="batch.id" :data-status="batch.status">
            <td>{{ batch.批次编号 }}</td>
            <td>{{ batch.原登记编号 }}（{{ batch.原地块 }}）</td>
            <td>{{ batch.原施用面积 }}</td>
            <td>{{ batch.安全间隔期 }}</td>
            <td>
              <span :class="batch.面积守恒 ? 'tag ok' : 'tag bad'">
                {{ batch.面积守恒 ? '守恒' : '不守恒' }}
              </span>
            </td>
            <td>{{ batch.已签面积 }} / {{ batch.退回面积 }}</td>
            <td>
              <span :class="batch.status === '已完结' ? 'tag ok' : 'tag warn'">{{ batch.status }}</span>
            </td>
            <td>{{ batch.提交次数 }}</td>
            <td class="row-actions">
              <button class="link" type="button" @click="toggleDetail(batch.id)">
                {{ expanded === batch.id ? '收起回执' : '查看回执' }}
              </button>
              <button
                v-if="hasPendingSupplement(batch)"
                class="link"
                type="button"
                @click="openReview(batch)"
              >
                复核补报
              </button>
              <button
                v-if="batch.status === '处理中'"
                class="link"
                type="button"
                @click="openResubmit(batch)"
              >
                修正重投
              </button>
            </td>
          </tr>
          <tr v-if="!batches.length">
            <td colspan="9" class="empty-state">暂无批签单，可从下方已确认施药记录发起批签</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="expandedReceipt" class="receipt-detail">
      <h4 class="section-title">回执明细 · {{ expandedReceipt.批次编号 }}</h4>
      <div v-for="line in expandedReceipt.lines" :key="line.line_id" class="receipt-line">
        <div class="receipt-line-head">
          <strong>{{ line.更正地块 }}（{{ line.更正面积 }}）</strong>
          <span :class="line.状态 === '已签' ? 'tag ok' : 'tag bad'">{{ line.状态 }}</span>
          <span v-if="line.签字" class="muted">签字：{{ line.签字 }}（{{ line.签字日期 }}）</span>
        </div>
        <p v-if="line.退回原因" class="error-text">{{ line.退回原因 }}</p>
        <ul class="proof-list">
          <li v-for="proof in line.证明清单" :key="proof.proof_id">
            <span :class="proofClass(proof.证明状态)">{{ proof.类型 }} · {{ proof.证明状态 }}</span>
            <template v-if="proof.精确施药时间"> 精确时间：{{ proof.精确施药时间 }}</template>
            <template v-if="proof.最晚施药日期">
              日期：{{ proof.最早施药日期 || proof.最晚施药日期 }}<template v-if="proof.最早施药日期 && proof.最早施药日期 !== proof.最晚施药日期"> ~ {{ proof.最晚施药日期 }}</template>
            </template>
            <span v-if="proof.证明说明" class="muted">（{{ proof.证明说明 }}）</span>
          </li>
        </ul>
        <p class="muted">
          可验证作业时间范围：
          <template v-if="line.可验证作业时间范围.最晚">
            {{ line.可验证作业时间范围.最早 }} ~ {{ line.可验证作业时间范围.最晚 }}
            <span v-if="line.可验证作业时间范围.含待复核证明" class="tag warn">含待复核补报</span>
          </template>
          <template v-else>无已核验日期</template>
          ｜{{ line.可验证作业时间范围.核对说明 }}
        </p>
      </div>
    </div>

    <!-- 发起批签 -->
    <div v-if="showCreate" class="modal-backdrop" data-testid="batch-create-modal">
      <form class="modal wide" @submit.prevent="submitCreate">
        <h3>发起施药批签</h3>
        <label class="create-field">
          <span>选择同次作业的已确认施药记录</span>
          <select v-model.number="createForm.施药记录ID" required data-testid="batch-source">
            <option :value="undefined" disabled>请选择施药记录</option>
            <option v-for="p in availablePesticides" :key="p.id" :value="Number(p.id)">
              {{ p.登记编号 }}｜{{ p.农药名称 }}｜{{ p.施用面积 }}｜间隔 {{ p.安全间隔期 }}
            </option>
          </select>
        </label>
        <label class="create-field">
          <span>负责人</span>
          <input v-model="createForm.负责人" data-testid="batch-owner" placeholder="默认沿用施药记录负责人" />
        </label>

        <div class="line-editor" v-for="(line, idx) in createForm.lines" :key="idx">
          <div class="line-editor-head">
            <strong>更正行 {{ idx + 1 }}</strong>
            <button class="link danger" type="button" @click="removeCreateLine(idx)" :disabled="createForm.lines.length <= 1">
              删除该行
            </button>
          </div>
          <div class="form-grid">
            <label class="create-field">
              <span>更正地块</span>
              <input v-model="line.更正地块" list="plot-options" required placeholder="如 PLOT-EAST-1" />
            </label>
            <label class="create-field">
              <span>更正面积（亩）</span>
              <input v-model="line.更正面积" required inputmode="decimal" placeholder="如 2.0亩" />
            </label>
          </div>
          <div v-for="(proof, pIdx) in line.proofs" :key="pIdx" class="proof-editor">
            <div class="form-grid">
              <label class="create-field">
                <span>证明类型</span>
                <select v-model="proof.类型">
                  <option value="纸单">纸单（日期/区间，登记即核验）</option>
                  <option value="补报">补报（精确时间，须人工复核）</option>
                </select>
              </label>
              <label v-if="proof.类型 === '纸单'" class="create-field">
                <span>最晚施药日期</span>
                <input v-model="proof.最晚施药日期" type="date" />
              </label>
              <label v-if="proof.类型 === '纸单'" class="create-field">
                <span>最早施药日期（区间时填写）</span>
                <input v-model="proof.最早施药日期" type="date" />
              </label>
              <label v-if="proof.类型 === '补报'" class="create-field">
                <span>精确施药时间</span>
                <input v-model="proof.精确施药时间" type="datetime-local" step="60" />
              </label>
            </div>
            <label class="create-field">
              <span>证明说明</span>
              <input v-model="proof.证明说明" placeholder="如：纸单证明最晚三天前施药，无精确时刻" />
            </label>
          </div>
          <button class="btn ghost" type="button" @click="addProof(idx)">添加证明</button>
        </div>
        <button class="btn" type="button" @click="addCreateLine">新增更正行</button>

        <div class="page-actions modal-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-batch" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '一次提交批签' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 补报复核 -->
    <div v-if="reviewTarget" class="modal-backdrop">
      <form class="modal" @submit.prevent="confirmReview(true)">
        <h3>复核补报精确时间 · {{ reviewTarget.batch.批次编号 }}</h3>
        <div v-for="item in pendingProofs" :key="`${item.line.line_id}-${item.proof.proof_id}`" class="review-item">
          <p>
            <strong>{{ item.line.更正地块 }}</strong>
            ｜补报时间：{{ item.proof.精确施药时间 }}
            <span class="muted">（{{ item.proof.证明说明 || '无说明' }}）</span>
          </p>
          <div class="row-actions">
            <button class="btn primary" type="button" @click="confirmReview(true, item.line.line_id, item.proof.proof_id)">
              核验通过
            </button>
            <button class="btn" type="button" @click="confirmReview(false, item.line.line_id, item.proof.proof_id)">
              复核不通过
            </button>
          </div>
        </div>
        <div class="page-actions modal-actions">
          <button class="btn" type="button" @click="reviewTarget = null">关闭</button>
        </div>
      </form>
    </div>

    <!-- 修正重投 -->
    <div v-if="resubmitTarget" class="modal-backdrop">
      <form class="modal wide" @submit.prevent="submitResubmit">
        <h3>修正重投 · {{ resubmitTarget.batch.批次编号 }}</h3>
        <p class="muted">
          已签行（{{ resubmitTarget.signedSummary }}）沿用原签字与覆盖，必须原样随传；仅退回行可修改证明后重新校验。
        </p>
        <div v-for="(line, idx) in resubmitTarget.lines" :key="idx" class="line-editor">
          <div class="line-editor-head">
            <strong>{{ line.更正地块 }}（{{ line.更正面积 }}）</strong>
            <span :class="line.__状态 === '已签' ? 'tag ok' : 'tag bad'">{{ line.__状态 }}</span>
          </div>
          <p v-if="line.__状态 === '退回'" class="error-text">原退回原因：{{ line.__退回原因 }}</p>
          <fieldset :disabled="line.__状态 === '已签'" class="resubmit-fieldset">
            <div v-for="(proof, pIdx) in line.proofs" :key="pIdx" class="proof-editor">
              <div class="form-grid">
                <label class="create-field">
                  <span>证明类型</span>
                  <select v-model="proof.类型">
                    <option value="纸单">纸单</option>
                    <option value="补报">补报</option>
                  </select>
                </label>
                <label v-if="proof.类型 === '纸单'" class="create-field">
                  <span>最晚施药日期</span>
                  <input v-model="proof.最晚施药日期" type="date" />
                </label>
                <label v-if="proof.类型 === '纸单'" class="create-field">
                  <span>最早施药日期（可选）</span>
                  <input v-model="proof.最早施药日期" type="date" />
                </label>
                <label v-if="proof.类型 === '补报'" class="create-field">
                  <span>精确施药时间</span>
                  <input v-model="proof.精确施药时间" type="datetime-local" step="60" />
                </label>
              </div>
              <label class="create-field">
                <span>证明说明</span>
                <input v-model="proof.证明说明" />
              </label>
            </div>
            <button v-if="line.__状态 === '退回'" class="btn ghost" type="button" @click="line.proofs.push(blankProof())">
              添加证明
            </button>
          </fieldset>
        </div>
        <div class="page-actions modal-actions">
          <button class="btn" type="button" @click="resubmitTarget = null">取消</button>
          <button class="btn primary" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '再次提交' }}
          </button>
        </div>
      </form>
    </div>

    <datalist id="plot-options">
      <option v-for="plot in plots" :key="plot.id" :value="String(plot.登记编号)">
        {{ plot.面积亩数 }}亩
      </option>
    </datalist>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  listEntries,
  listPesticideBatches,
  resubmitPesticideBatch,
  reviewSupplement,
  submitPesticideBatch,
  type BatchLineInput,
  type BatchProofInput,
} from '@/api/backend-service'
import type { BatchReceipt, EntryRow } from '@/data/types'

type CreateForm = {
  施药记录ID: number | undefined
  负责人: string
  lines: (BatchLineInput & { proofs: BatchProofInput[] })[]
}

type ResubmitLine = BatchLineInput & { __状态: string; __退回原因: string }

const batches = ref<BatchReceipt[]>([])
const pesticides = ref<EntryRow[]>([])
const plots = ref<EntryRow[]>([])
const errorMessage = ref('')
const infoMessage = ref('')
const submitting = ref(false)
const showCreate = ref(false)
const expanded = ref<number | null>(null)
const reviewTarget = ref<{ batch: BatchReceipt } | null>(null)
const resubmitTarget = ref<{
  batch: BatchReceipt
  lines: ResubmitLine[]
  signedSummary: string
} | null>(null)

const blankProof = (): BatchProofInput => ({
  类型: '纸单',
  精确施药时间: '',
  最早施药日期: '',
  最晚施药日期: '',
  证明说明: '',
})

const blankLine = (): CreateForm['lines'][number] => ({
  更正地块: '',
  更正面积: '',
  proofs: [blankProof()],
})

const createForm = ref<CreateForm>({
  施药记录ID: undefined,
  负责人: '',
  lines: [blankLine()],
})

const expandedReceipt = computed(() => batches.value.find((b) => b.id === expanded.value) ?? null)

// 已存在批签单的施药记录不再出现在发起入口，强制更正合并回原单
const batchedSourceIds = computed(() => new Set(batches.value.map((b) => findPesticideId(b.原登记编号))))
const availablePesticides = computed(() =>
  pesticides.value.filter((p) => p.status === '已确认' && !batchedSourceIds.value.has(Number(p.id))),
)

const pendingProofs = computed(() => {
  if (!reviewTarget.value) return []
  const result: { line: BatchReceipt['lines'][number]; proof: BatchReceipt['lines'][number]['证明清单'][number] }[] = []
  for (const line of reviewTarget.value.batch.lines) {
    for (const proof of line.证明清单) {
      if (proof.类型 === '补报' && proof.证明状态 === '待复核') {
        result.push({ line, proof })
      }
    }
  }
  return result
})

function findPesticideId(登记编号: string): number {
  return Number(pesticides.value.find((p) => p.登记编号 === 登记编号)?.id ?? -1)
}

function proofClass(status: string): string {
  if (status === '已核验') return 'tag ok'
  if (status === '复核不通过') return 'tag bad'
  return 'tag warn'
}

function hasPendingSupplement(batch: BatchReceipt): boolean {
  return batch.lines.some((line) => line.证明清单.some((p) => p.类型 === '补报' && p.证明状态 === '待复核'))
}

function toggleDetail(id: number) {
  expanded.value = expanded.value === id ? null : id
}

function openCreate() {
  errorMessage.value = ''
  createForm.value = { 施药记录ID: undefined, 负责人: '', lines: [blankLine()] }
  showCreate.value = true
}

function addCreateLine() {
  createForm.value.lines.push(blankLine())
}

function removeCreateLine(index: number) {
  createForm.value.lines.splice(index, 1)
}

function addProof(lineIndex: number) {
  createForm.value.lines[lineIndex].proofs.push(blankProof())
}

function normalizePayload(lines: BatchLineInput[]): BatchLineInput[] {
  return lines.map((line) => ({
    line_id: line.line_id,
    更正地块: line.更正地块.trim(),
    更正面积: line.更正面积.trim(),
    proofs: line.proofs
      .map((proof) => ({
        类型: proof.类型,
        精确施药时间: proof.精确施药时间?.trim() || undefined,
        最早施药日期: proof.最早施药日期?.trim() || undefined,
        最晚施药日期: proof.最晚施药日期?.trim() || undefined,
        证明说明: proof.证明说明?.trim() || undefined,
      }))
      .filter((proof) => proof.精确施药时间 || proof.最晚施药日期 || proof.最早施药日期 || proof.证明说明),
  }))
}

async function submitCreate() {
  if (!createForm.value.施药记录ID) {
    errorMessage.value = '请选择一条已确认施药记录'
    return
  }
  submitting.value = true
  errorMessage.value = ''
  try {
    const result = await submitPesticideBatch({
      施药记录ID: createForm.value.施药记录ID,
      负责人: createForm.value.负责人.trim() || undefined,
      lines: normalizePayload(createForm.value.lines),
    })
    infoMessage.value = result.message
    showCreate.value = false
    expanded.value = result.receipt.id
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '批签提交失败'
  } finally {
    submitting.value = false
  }
}

function openReview(batch: BatchReceipt) {
  reviewTarget.value = { batch }
}

async function confirmReview(approve: boolean, lineId?: number, proofId?: number) {
  if (!reviewTarget.value || lineId === undefined || proofId === undefined) return
  errorMessage.value = ''
  try {
    const result = await reviewSupplement(reviewTarget.value.batch.id, lineId, proofId, approve)
    infoMessage.value = result.message
    await reload()
    const refreshed = batches.value.find((b) => b.id === reviewTarget.value?.batch.id)
    reviewTarget.value = refreshed && hasPendingSupplement(refreshed) ? { batch: refreshed } : null
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '补报复核失败'
  }
}

function openResubmit(batch: BatchReceipt) {
  errorMessage.value = ''
  const lines: ResubmitLine[] = batch.lines.map((line) => ({
    line_id: line.line_id,
    更正地块: line.更正地块,
    更正面积: line.更正面积,
    proofs: line.证明清单.length
      ? line.证明清单.map((p) => ({
          类型: (p.类型 === '补报' ? '补报' : '纸单') as BatchProofInput['类型'],
          精确施药时间: p.精确施药时间,
          最早施药日期: p.最早施药日期,
          最晚施药日期: p.最晚施药日期,
          证明说明: p.证明说明,
        }))
      : [blankProof()],
    __状态: line.状态,
    __退回原因: line.退回原因,
  }))
  const signed = batch.lines.filter((l) => l.状态 === '已签').map((l) => l.更正地块).join('、')
  resubmitTarget.value = { batch, lines, signedSummary: signed }
}

async function submitResubmit() {
  if (!resubmitTarget.value) return
  submitting.value = true
  errorMessage.value = ''
  try {
    const result = await resubmitPesticideBatch(
      resubmitTarget.value.batch.id,
      { lines: normalizePayload(resubmitTarget.value.lines) },
    )
    infoMessage.value = result.message
    resubmitTarget.value = null
    expanded.value = result.receipt.id
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '重投失败'
  } finally {
    submitting.value = false
  }
}

async function reload() {
  errorMessage.value = ''
  try {
    const [batchPage, pesticidePage, plotPage] = await Promise.all([
      listPesticideBatches(),
      listEntries('pesticide'),
      listEntries('plot'),
    ])
    batches.value = batchPage.items
    pesticides.value = pesticidePage.items
    plots.value = plotPage.items
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '批签数据读取失败'
  }
}

onMounted(reload)
</script>
