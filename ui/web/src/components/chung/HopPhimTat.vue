<script setup lang="ts">
// Hộp "Phím tắt" (18/11/2026): mở bằng `?` (không đang gõ trong ô) — phím chung, phím nhảy trang g + chữ, rồi phím / lệnh của trang đang
// mở theo nhóm (trang khai bằng api/phim-trang.usePhimTrang). Phím trong ô / lưới (Enter, ← →, Ctrl+D…) do trang khai ở nhóm riêng.
import { computed } from 'vue'
import { CHU_TRANG, PHIM_CHUNG, phimTrang, type PhimTrang } from '../../api/phim-trang'
import type { Trang } from '../../api/trang-thai'

const mo = defineModel<boolean>('mo', { default: false })
const props = defineProps<{ dsTrang: Trang[] }>()

const nhom = computed(() => {
  const out = new Map<string, PhimTrang[]>()
  for (const p of [...PHIM_CHUNG, ...phimTrang.value.filter(x => x.kbds?.length)]) {
    const n = p.nhom ?? 'Trang này'
    out.set(n, [...(out.get(n) ?? []), p])
  }
  return [...out]
})
const nhayTrang = computed(() => props.dsTrang.filter(t => CHU_TRANG[t.ma]).map(t => ({ nhan: t.tieu_de, chu: CHU_TRANG[t.ma]! })))
</script>

<template>
  <UModal v-model:open="mo" title="Phím tắt" description="Bấm ? ở bất kỳ trang nào để mở lại hộp này" :ui="{ content: 'sm:max-w-3xl' }">
    <template #body>
      <div class="grid gap-x-8 gap-y-5 text-sm md:grid-cols-2">
        <section v-for="[ten, ds] in nhom" :key="ten" class="flex flex-col gap-1.5">
          <h3 class="font-medium">{{ ten }}</h3>
          <div v-for="(p, i) in ds" :key="i" class="flex items-center justify-between gap-3">
            <span class="min-w-0">{{ p.nhan }}</span>
            <span class="flex shrink-0 items-center gap-0.5"><UKbd v-for="k in p.kbds" :key="k" :value="k" size="sm" /></span>
          </div>
        </section>
        <section v-if="nhayTrang.length" class="flex flex-col gap-1.5">
          <h3 class="font-medium">Sang trang (bấm g rồi chữ)</h3>
          <div v-for="t in nhayTrang" :key="t.chu" class="flex items-center justify-between gap-3">
            <span class="min-w-0">{{ t.nhan }}</span>
            <span class="flex shrink-0 items-center gap-0.5"><UKbd value="g" size="sm" /><UKbd :value="t.chu" size="sm" /></span>
          </div>
        </section>
      </div>
    </template>
  </UModal>
</template>
