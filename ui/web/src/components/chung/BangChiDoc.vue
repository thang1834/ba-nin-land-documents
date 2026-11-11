<script setup lang="ts">
// Bảng chỉ đọc (ReadonlyTable — thay st.dataframe): bấm tiêu đề cột để sắp xếp (lần ba về thứ tự gốc), ⬇ Tải CSV (UTF-8 có BOM, mở
// thẳng bằng Excel), cao tối đa rồi cuộn với tiêu đề dính (Q12: giữ sắp xếp + tải CSV ở các bảng đang là st.dataframe). Ô là văn bản
// thuần (không v-html). Bảng lớn sửa được (Sổ, Rà soát): EditableGrid của phiên C3.
import { computed, ref } from 'vue'
import type { Cot } from './bang'

const props = withDefaults(defineProps<{ cot: Cot[]; dong: Record<string, unknown>[]; cao?: number; tenCsv?: string; trong?: string }>(),
  { cao: 0, tenCsv: '', trong: 'Chưa có dữ liệu' })

const sapTheo = ref<{ khoa: string; tang: boolean } | null>(null)

const hien = computed(() => {
  const s = sapTheo.value
  if (!s) return props.dong
  const c = props.cot.find(x => x.khoa === s.khoa)
  return [...props.dong].sort((a, b) => {
    const x = a[s.khoa], y = b[s.khoa]
    if (x === y) return 0
    if (x === null || x === undefined || x === '') return 1
    if (y === null || y === undefined || y === '') return -1
    const kq = c?.so ? Number(x) - Number(y) : String(x).localeCompare(String(y), 'vi')
    return s.tang ? kq : -kq
  })
})

function bamCot(khoa: string) {
  const s = sapTheo.value
  sapTheo.value = !s || s.khoa !== khoa ? { khoa, tang: true } : s.tang ? { khoa, tang: false } : null
}

function chu(v: unknown) {
  return v === null || v === undefined ? '' : String(v)
}

function taiCsv() {
  const o = (v: unknown) => `"${chu(v).replace(/"/g, '""')}"`
  const dong = [props.cot.map(c => o(c.nhan)).join(','), ...hien.value.map(d => props.cot.map(c => o(d[c.khoa])).join(','))]
  const blob = new Blob(['﻿' + dong.join('\r\n')], { type: 'text/csv;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `${props.tenCsv || 'bang'}.csv`
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
}
</script>

<template>
  <div class="gtdd-bang flex flex-col items-start gap-1">
    <div class="gtdd-bang__khung w-full" :style="cao ? { maxHeight: `${cao}px` } : undefined">
      <table>
        <thead>
          <tr>
            <th v-for="c in cot" :key="c.khoa" :class="{ so: c.so }" @click="bamCot(c.khoa)">
              {{ c.nhan }}<span v-if="sapTheo?.khoa === c.khoa">{{ sapTheo.tang ? ' ↑' : ' ↓' }}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(d, i) in hien" :key="i">
            <td v-for="c in cot" :key="c.khoa" :class="{ so: c.so }">{{ chu(d[c.khoa]) }}</td>
          </tr>
          <tr v-if="!hien.length" class="trong">
            <td :colspan="cot.length"><UEmpty icon="material-symbols-light:inbox-outline" :title="trong" variant="naked" size="sm" class="p-3" /></td>
          </tr>
        </tbody>
      </table>
    </div>
    <UButton v-if="tenCsv && hien.length" label="⬇ Tải CSV" color="neutral" variant="ghost" size="xs" @click="taiCsv" />
  </div>
</template>

<style scoped>
.gtdd-bang__khung { overflow: auto; border: 1px solid var(--gtdd-vien); border-radius: 12px; }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th { position: sticky; top: 0; background: var(--gtdd-nen-phu); text-align: left; font-weight: 500; padding: 6px 10px;
  border-bottom: 1px solid var(--gtdd-vien); cursor: pointer; white-space: nowrap; user-select: none; }
td { padding: 5px 10px; border-bottom: 1px solid #f0f0f0; white-space: nowrap; }
.so { text-align: right; font-variant-numeric: tabular-nums; }
tbody tr:not(.trong):hover { background: #fafafa; }
</style>
