<script setup lang="ts">
// Nút "N vấn đề" của dòng đang mở + nhãn "Hồ sơ đã làm" (trang Rà soát OCR). 20/11/2026 người dùng: dời xuống cùng hàng nút Bảng ngang,
// rê chuột hiện tooltip — thay hàng chip riêng dưới ô Phiên (bấm mới xổ hết).
// 20/11/2026: nhãn vàng "<tên> cũng đang mở hồ sơ này" khi người khác đang mở cùng hồ sơ (cungLam — dang-lam.ts; chỉ máy chủ trung tâm);
// đặt sau nút vấn đề (người dùng 20/11: nút vấn đề lên trước nhãn).
import { computed } from 'vue'
import { bieuTuong } from '../../bieu-tuong'
import { nhanVanDeRs } from './nhan-van-de'
import { chu } from '../../ngon-ngu'
import { gopTen } from './dang-lam'

const props = withDefaults(defineProps<{ issues: string[]; daLam: string | null; cungLam?: string[] }>(), { cungLam: () => [] })
// Câu vấn đề máy chủ dựng hiện theo ngôn ngữ (#1046 đợt 129); đổi ngôn ngữ vẽ lại qua computed.
const issuesHien = computed(() => props.issues.map(nhanVanDeRs))
</script>

<template>
  <UTooltip v-if="daLam" :text="daLam">
    <UBadge :label="chu('cvd.da_lam')" :icon="bieuTuong('task_alt')" color="neutral" variant="subtle" size="lg" tabindex="0" />
  </UTooltip>
  <UTooltip v-if="issues.length" :content="{ side: 'bottom', align: 'start' }"
            :ui="{ content: 'h-auto max-w-md flex-col items-start px-3 py-2 text-sm select-text' }">
    <UButton :label="chu('cvd.van_de', { so: issues.length })" :icon="bieuTuong('warning')" color="warning" variant="solid" size="sm"
             :aria-label="chu('cvd.van_de_aria', { so: issues.length, ds: issuesHien.join('; ') })" />
    <template #content>
      <ol class="flex max-h-[var(--gtdd-danh-sach-cuon-cao-toi-da)] list-decimal flex-col gap-1 overflow-auto pl-5 whitespace-normal">
        <li v-for="(v, i) in issuesHien" :key="i">{{ v }}</li>
      </ol>
    </template>
  </UTooltip>
  <UTooltip v-if="cungLam.length" :text="chu('cvd.cung_lam_tooltip', { ten: cungLam.join(', ') })">
    <UBadge :label="chu('cvd.cung_lam', { ten: gopTen(cungLam) })" :icon="bieuTuong('group')" color="warning" variant="subtle" size="lg"
            tabindex="0" />
  </UTooltip>
</template>
