<script setup lang="ts">
// Nhãn ô nhập kèm biểu tượng ? (help của Streamlit) — câu giải thích hiện khi rê chuột. 28/11/2026: UFormField thay <label> bọc ô
// (nhãn nối với ô qua id của UFormField — UInput / USelect… tự nhận id).
import { bieuTuong } from '../../bieu-tuong'

defineProps<{ nhan: string; goiY?: string }>()
</script>

<template>
  <UFormField :label="nhan" class="min-w-0">
    <template #label>
      <span class="inline-flex items-center gap-1">{{ nhan }}
        <UTooltip v-if="goiY" :text="goiY" :content="{ side: 'top' }" class="max-w-sm">
          <!-- tabindex -1: Chrome coi <svg> có trình nghe focus (của UTooltip) là điểm dừng Tab — Tab phải vào thẳng ô nhập -->
          <UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" tabindex="-1" />
        </UTooltip>
      </span>
    </template>
    <slot />
  </UFormField>
</template>
