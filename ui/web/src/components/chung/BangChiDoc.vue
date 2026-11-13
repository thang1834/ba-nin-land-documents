<script setup lang="ts">
// Bảng chỉ đọc (ReadonlyTable — thay st.dataframe). Từ 13/11/2026 là vỏ của bảng dùng chung bang/BangDuLieu.vue (cột STT, sắp xếp khi
// bấm tiêu đề, tìm trong bảng, ẩn / hiện cột, phân trang, Tải CSV, tiêu đề dính khi có `cao`); giữ nguyên props để các trang không đổi.
// Bảng lớn sửa được (Sổ theo dõi): EditableGrid.
import type { Cot } from './bang'
import BangDuLieu from './bang/BangDuLieu.vue'

withDefaults(defineProps<{ cot: Cot[]; dong: Record<string, unknown>[]; cao?: number; tenCsv?: string; trong?: string }>(),
  { cao: 0, tenCsv: '', trong: 'Chưa có dữ liệu' })
</script>

<template>
  <BangDuLieu :cot="cot" :dong="dong" :cao="cao" :ten-csv="tenCsv" :trong="trong" />
</template>
