<script setup lang="ts">
// Nhãn trạng thái bước ở góc tiêu đề khung tham số (st.badge — 03 mục 3.4), dựng trên UBadge của Nuxt UI: biểu tượng + chữ, màu đi
// cùng thanh bước (green → xanh, orange → vàng cam, còn lại xám).
import { computed } from 'vue'
import { bieuTuong } from '../../bieu-tuong'

const props = defineProps<{ mau: string; bt: string; chu: string }>()
const mauNhan = computed(() => (props.mau === 'green' ? 'success' as const : props.mau === 'orange' ? 'warning' as const : 'neutral' as const))
</script>

<template>
  <UBadge :label="chu" :icon="bieuTuong(bt)" :color="mauNhan" variant="subtle" size="lg" class="rounded-full whitespace-nowrap" />
</template>
