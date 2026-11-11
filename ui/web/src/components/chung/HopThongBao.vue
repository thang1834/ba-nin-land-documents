<script setup lang="ts">
// Hộp thông báo bốn mức (st.info / warning / error / success) — câu có markdown nhẹ, ở lại tới khi trang đổi (khung kết quả bền).
import { computed } from 'vue'
import MarkdownNhe from './MarkdownNhe.vue'

const props = defineProps<{ muc?: 'info' | 'warning' | 'error' | 'success'; cau: string; tieuDe?: string }>()

const kieu = computed(() => {
  switch (props.muc ?? 'info') {
    case 'warning': return { mau: 'warning' as const, bieuTuong: 'material-symbols-light:warning-outline' }
    case 'error': return { mau: 'error' as const, bieuTuong: 'material-symbols-light:error-outline' }
    case 'success': return { mau: 'success' as const, bieuTuong: 'material-symbols-light:check-circle-outline' }
    default: return { mau: 'neutral' as const, bieuTuong: 'material-symbols-light:info-outline' }
  }
})
</script>

<template>
  <UAlert :color="kieu.mau" variant="subtle" :icon="kieu.bieuTuong" :title="tieuDe">
    <template #description>
      <MarkdownNhe :cau="cau" />
      <slot />
    </template>
  </UAlert>
</template>
