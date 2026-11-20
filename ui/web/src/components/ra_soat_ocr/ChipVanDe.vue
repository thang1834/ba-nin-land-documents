<script setup lang="ts">
// Nút "N vấn đề" của dòng đang mở + nhãn "Hồ sơ đã làm" (trang Rà soát OCR). 20/11/2026 người dùng: dời xuống cùng hàng nút Bảng ngang,
// rê chuột hiện tooltip — thay hàng chip riêng dưới ô Phiên (bấm mới xổ hết).
import { bieuTuong } from '../../bieu-tuong'

defineProps<{ issues: string[]; daLam: string | null }>()
</script>

<template>
  <UTooltip v-if="daLam" :text="daLam">
    <UBadge label="Hồ sơ đã làm" :icon="bieuTuong('task_alt')" color="neutral" variant="subtle" size="lg" tabindex="0" />
  </UTooltip>
  <UTooltip v-if="issues.length" :content="{ side: 'bottom', align: 'start' }"
            :ui="{ content: 'h-auto max-w-md flex-col items-start px-3 py-2 text-sm select-text' }">
    <UButton :label="`${issues.length} vấn đề`" :icon="bieuTuong('warning')" color="warning" variant="solid" size="sm"
             :aria-label="`${issues.length} vấn đề: ${issues.join('; ')}`" />
    <template #content>
      <ol class="flex max-h-[60vh] list-decimal flex-col gap-1 overflow-auto pl-5 whitespace-normal">
        <li v-for="(v, i) in issues" :key="i">{{ v }}</li>
      </ol>
    </template>
  </UTooltip>
</template>
