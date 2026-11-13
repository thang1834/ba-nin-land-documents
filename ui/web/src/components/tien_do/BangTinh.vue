<script setup lang="ts">
// Bảng của trang Tiến độ (thay st.table): rộng cả trang, ô tự xuống dòng (dãy tờ dài), dấu xuống dòng trong ô được giữ (cột Thôn cũ gộp
// vào: mỗi thôn cũ một dòng) — 07 D.63. Từ 13/11/2026 là vỏ của bảng dùng chung chung/bang/BangDuLieu.vue (cột STT, sắp xếp, tìm, ẩn /
// hiện cột, phân trang).
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'

defineProps<{ cot: Cot[]; dong: Record<string, unknown>[] }>()
</script>

<template>
  <BangDuLieu :cot="cot" :dong="dong" xuong-dong />
</template>
