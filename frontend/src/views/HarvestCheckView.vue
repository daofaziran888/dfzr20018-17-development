<template>
  <section class="page" data-module="harvest-check">
    <header class="page-head">
      <div>
        <h2>采收开工核对</h2>
        <p class="page-desc">
          开工请求按施药批签回执同时核对实际地块与施药间隔。采收只读实际覆盖到本地块的已签施药日期；
          补报时间未复核时可保持待核，或据可验证作业时间区间完成检查，结果区分仍缺证范围。
        </p>
      </div>
    </header>

    <form class="filter-bar check-form" @submit.prevent="runCheck">
      <label class="filter-item">
        <span>采收地块</span>
        <input v-model="form.地块" list="harvest-plot-options" required placeholder="如 PLOT-EAST-1" data-testid="check-plot" />
      </label>
      <label class="filter-item">
        <span>计划采收日期</span>
        <input v-model="form.计划采收日期" type="date" required data-testid="check-date" />
      </label>
      <label class="filter-item">
        <span>核验模式</span>
        <select v-model="form.模式" data-testid="check-mode">
          <option value="strict">严格（补报未核则保持待核）</option>
          <option value="range">区间（据可验证作业时间范围核验）</option>
        </select>
      </label>
      <button class="btn primary" type="submit" :disabled="loading" data-testid="check-submit">
        {{ loading ? '核对中…' : '开工核对' }}
      </button>
    </form>

    <p v-if="errorMessage" class="error-text" role="alert">{{ errorMessage }}</p>

    <template v-if="result">
      <div class="check-summary" :class="summaryClass">
        <div>
          <span class="stat-label">总体结论</span>
          <strong class="verdict">{{ result.总体结论 }}</strong>
        </div>
        <div>
          <span class="stat-label">处置建议</span>
          <p class="verdict-advice">{{ result.处置建议 }}</p>
        </div>
        <div>
          <span class="stat-label">已签覆盖地块</span>
          <p>{{ result.已签覆盖地块.length ? result.已签覆盖地块.join('、') : '无' }}</p>
        </div>
      </div>

      <h3 class="section-title">本地块覆盖核对（只读已签施药日期）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>来源</th><th>施药/批签</th><th>覆盖面积</th><th>间隔期</th>
              <th>施药日期范围</th><th>距最晚施药</th><th>结论</th><th>说明</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(item, idx) in result.覆盖核对" :key="idx">
              <td>{{ item.来源 }}</td>
              <td>{{ item.原登记编号 }}<span v-if="item.批次编号">（{{ item.批次编号 }}）</span></td>
              <td>{{ item.覆盖面积 }}</td>
              <td>{{ item.安全间隔期 }}</td>
              <td>{{ item.最早施药日期 || '—' }} ~ {{ item.最晚施药日期 || '—' }}</td>
              <td>{{ item.距最晚施药天数 ?? '—' }} 天</td>
              <td><span :class="lineClass(item.结论)">{{ item.结论 }}</span></td>
              <td>{{ item.说明 }}</td>
            </tr>
            <tr v-if="!result.覆盖核对.length">
              <td colspan="8" class="empty-state">该地块没有任何已签施药覆盖</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h3 class="section-title">仍缺证 / 退回范围（不纳入本地块已签覆盖）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>批签单</th><th>地块</th><th>面积</th><th>退回原因</th></tr>
          </thead>
          <tbody>
            <tr v-for="(item, idx) in result.仍缺证范围" :key="idx">
              <td>{{ item.批次编号 }}</td>
              <td>{{ item.地块 }}</td>
              <td>{{ item.覆盖面积 }}</td>
              <td class="error-text">{{ item.退回原因 }}</td>
            </tr>
            <tr v-if="!result.仍缺证范围.length">
              <td colspan="4" class="empty-state">无缺证范围</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <datalist id="harvest-plot-options">
      <option v-for="plot in plots" :key="plot.id" :value="String(plot.登记编号)">{{ plot.面积亩数 }}亩</option>
    </datalist>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { harvestStartCheck, listEntries } from '@/api/backend-service'
import type { EntryRow, HarvestStartResult } from '@/data/types'

const plots = ref<EntryRow[]>([])
const loading = ref(false)
const errorMessage = ref('')
const result = ref<HarvestStartResult | null>(null)
const form = ref({
  地块: 'PLOT-EAST-1',
  计划采收日期: new Date().toISOString().slice(0, 10),
  模式: 'strict' as 'strict' | 'range',
})

const summaryClass = computed(() => {
  const verdict = result.value?.总体结论 ?? ''
  if (verdict.startsWith('通过')) return 'summary-pass'
  if (verdict.includes('待核')) return 'summary-hold'
  return 'summary-block'
})

function lineClass(结论: string): string {
  if (结论.startsWith('通过')) return 'tag ok'
  if (结论.includes('待核')) return 'tag warn'
  return 'tag bad'
}

async function runCheck() {
  loading.value = true
  errorMessage.value = ''
  try {
    result.value = await harvestStartCheck({ ...form.value })
  } catch (error) {
    result.value = null
    errorMessage.value = error instanceof Error ? error.message : '开工核对失败'
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  try {
    const page = await listEntries('plot')
    plots.value = page.items
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '地块台账读取失败'
  }
})
</script>
