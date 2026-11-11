<script setup lang="ts">
// Nhãn trạng thái bước ở góc tiêu đề khung tham số (st.badge — 03 mục 3.4): biểu tượng + chữ cùng màu với thanh bước.
import { bieuTuong } from '../../bieu-tuong'

defineProps<{ mau: string; bt: string; chu: string }>()
</script>

<template>
  <span class="inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-[var(--gtdd-nen-phu)] px-2.5 py-1 text-sm" :class="`gtdd-mau-${mau}`">
    <UIcon :name="bieuTuong(bt)" class="size-4" />{{ chu }}
  </span>
</template>
