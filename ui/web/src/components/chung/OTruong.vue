<script setup lang="ts">
// Nhãn ô nhập kèm biểu tượng ? (help của Streamlit) — câu giải thích hiện khi rê chuột.
import { bieuTuong } from '../../bieu-tuong'

defineProps<{ nhan: string; goiY?: string }>()
</script>

<template>
  <label class="flex min-w-0 flex-col gap-1 text-sm">
    <span class="inline-flex items-center gap-1">{{ nhan }}
      <UTooltip v-if="goiY" :text="goiY" :content="{ side: 'top' }" class="max-w-sm">
        <UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" />
      </UTooltip>
    </span>
    <slot />
  </label>
</template>
