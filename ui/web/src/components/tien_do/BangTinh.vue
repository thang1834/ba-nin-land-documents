<script setup lang="ts">
// Bảng tĩnh của trang Tiến độ (thay st.table): rộng cả trang, đủ mọi dòng, không cuộn ngang, ô tự xuống dòng (dãy tờ dài) — 07 D.63.
// Ô là văn bản thuần; dấu xuống dòng trong ô được giữ (cột Thôn cũ gộp vào: mỗi thôn cũ một dòng).
import type { Cot } from '../chung/bang'

defineProps<{ cot: Cot[]; dong: Record<string, unknown>[] }>()

function chu(v: unknown) {
  return v === null || v === undefined ? '' : String(v)
}
</script>

<template>
  <div class="gtdd-bang-tinh-khung">
    <table class="gtdd-bang-tinh">
      <thead>
        <tr><th v-for="c in cot" :key="c.khoa" :class="{ so: c.so }">{{ c.nhan }}</th></tr>
      </thead>
      <tbody>
        <tr v-for="(d, i) in dong" :key="i">
          <td v-for="c in cot" :key="c.khoa" :class="{ so: c.so }">{{ chu(d[c.khoa]) }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
/* khung viền bo 12 px như BangChiDoc để hai bảng trên cùng tab nhìn giống nhau; overflow-x chỉ để phòng, bảng tự xuống dòng nên không cuộn */
.gtdd-bang-tinh-khung { border: 1px solid var(--gtdd-vien); border-radius: 12px; overflow-x: auto; }
.gtdd-bang-tinh { width: 100%; border-collapse: collapse; font-size: 14px; table-layout: auto; }
th { text-align: left; font-weight: 500; padding: 6px 10px; border-bottom: 1px solid var(--gtdd-vien); background: var(--gtdd-nen-phu); }
td { padding: 5px 10px; border-bottom: 1px solid #f0f0f0; white-space: pre-line; overflow-wrap: anywhere; vertical-align: top; }
.so { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
</style>
