<script setup lang="ts">
// Nhắc ở một mục của thanh bên (28/11/2026 — api/viec-ton.ts nhacMuc): huy hiệu số (hồ sơ tồn, báo cáo chờ bàn giao — quá 99 ghi "99+",
// 0 thì không có gì) hoặc chấm trạng thái máy thợ (xanh: đang chạy, xám: đang tắt). Nhắc chỉ có câu (không số, không chấm — dòng chưa
// kiểm của Rà soát OCR) thì không vẽ gì: câu nằm ở tooltip / aria-label của mục. Dải thu gọn: UChip gắn ở góc biểu tượng (khe mặc
// định), câu đọc được do mục tự đặt vào tooltip / aria-label của nó. `roi`: thanh bên mở — UBadge / chấm đứng riêng cuối dòng, tự mang
// tooltip và aria-label.
import { computed } from 'vue'
import type { NhacMuc } from '../../api/viec-ton'

const props = defineProps<{ nhac?: NhacMuc | null; roi?: boolean }>()
const co = computed(() => !!(props.nhac?.so || props.nhac?.cham))
// chấm máy thợ tắt màu xám theo token chữ mờ (sáng #767676 / tối #a3a3a3, #1047; màu `neutral` của UChip là đen)
const ui = computed(() => ({ base: props.nhac?.so ? 'px-1' : props.nhac?.cham === 'tat' ? 'bg-[var(--gtdd-chu-mo)]' : '' }))
const mau = computed(() => (props.nhac?.cham === 'song' ? 'success' : 'neutral'))
</script>

<template>
  <UChip v-if="!roi" :show="co" :text="nhac?.so || undefined" :size="nhac?.so ? '3xl' : 'md'" :color="mau" :ui="ui">
    <slot />
  </UChip>
  <UTooltip v-else-if="nhac && co" :text="nhac.cau">
    <span class="ml-auto inline-flex items-center" role="img" :aria-label="nhac.cau">
      <UBadge v-if="nhac.so" :label="nhac.so" color="neutral" variant="subtle" size="sm" class="rounded-full" />
      <UChip v-else standalone inset size="md" :color="mau" :ui="ui" class="mr-1" />
    </span>
  </UTooltip>
</template>
