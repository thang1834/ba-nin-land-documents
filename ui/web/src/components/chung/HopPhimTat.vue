<script setup lang="ts">
// Hộp "Phím tắt" (18/11/2026): mở bằng `?` (không đang gõ trong ô) hoặc nút ở trang Hỏi đáp. 19/11/2026 chia tab (người dùng: "tab đầu
// là phím tắt chung của các trang, và các tab còn lại là phím tắt của trang đó"): tab Chung = phím chung + phím nhảy trang g + chữ; mỗi
// nhóm phím của trang đang mở (khai bằng api/phim-trang.usePhimTrang) một tab — nhóm mặc định "Trang này" mang tên trang. Mở hộp ở
// trang có phím riêng thì tab đầu của trang đó được chọn sẵn.
import { computed, ref, watch } from 'vue'
import { PHIM_CHUNG, phimTrang, type PhimTrang } from '../../api/phim-trang'
import { CHU_TRANG, hienPhim } from '../../api/bang-phim'
import { tenTrang as tenTrangTheoNgonNgu, type Trang} from '../../api/trang-thai'
import { chu } from '../../ngon-ngu'

const mo = defineModel<boolean>('mo', { default: false })
const props = defineProps<{ dsTrang: Trang[]; tenTrang?: string }>()

const nhomTrang = computed(() => {
  const out = new Map<string, PhimTrang[]>()
  for (const p of phimTrang.value.filter(x => x.kbds?.length)) {
    const n = p.nhom ?? (props.tenTrang || chu('vo.trang_nay'))
    out.set(n, [...(out.get(n) ?? []), p])
  }
  return [...out]
})
const nhayTrang = computed(() => props.dsTrang.filter(t => CHU_TRANG[t.ma]).map(t => ({ nhan: tenTrangTheoNgonNgu(t), chu: CHU_TRANG[t.ma]! })))
const phimChung = computed(() => PHIM_CHUNG.value)
const tabs = computed(() => [{ label: chu('chung.chung'), value: 'chung' }, ...nhomTrang.value.map(([ten]) => ({ label: ten, value: ten }))])
const tab = ref('chung')
watch(mo, m => { if (m) tab.value = nhomTrang.value[0]?.[0] ?? 'chung' })
const dsTab = computed(() => nhomTrang.value.find(([ten]) => ten === tab.value)?.[1] ?? [])
</script>

<template>
  <UModal v-model:open="mo" :title="chu('chung.phim_tat')" :description="chu('chung.phim_tat_mo_ta')" :ui="{ content: 'sm:max-w-3xl' }">
    <template #body>
      <div class="flex flex-col gap-4 text-sm">
        <UTabs v-if="tabs.length > 1" v-model="tab" :items="tabs" :content="false" variant="link" class="w-full" />
        <div v-if="tab === 'chung'" class="grid gap-x-8 gap-y-5 md:grid-cols-2">
          <section class="flex flex-col gap-1.5">
            <h3 class="font-medium">{{ chu('chung.chung') }}</h3>
            <div v-for="(p, i) in phimChung" :key="i" class="flex items-center justify-between gap-3">
              <span class="min-w-0">{{ p.nhan }}</span>
              <span class="flex shrink-0 items-center gap-0.5"><UKbd v-for="k in hienPhim(p.kbds ?? [])" :key="k" :value="k" size="sm" /></span>
            </div>
          </section>
          <section v-if="nhayTrang.length" class="flex flex-col gap-1.5">
            <h3 class="font-medium">{{ chu('chung.sang_trang') }}</h3>
            <div v-for="t in nhayTrang" :key="t.chu" class="flex items-center justify-between gap-3">
              <span class="min-w-0">{{ t.nhan }}</span>
              <span class="flex shrink-0 items-center gap-0.5"><UKbd value="G" size="sm" /><UKbd :value="t.chu.toUpperCase()" size="sm" /></span>
            </div>
          </section>
        </div>
        <div v-else class="grid gap-x-8 gap-y-1.5 md:grid-cols-2">
          <div v-for="(p, i) in dsTab" :key="i" class="flex items-center justify-between gap-3">
            <span class="min-w-0">{{ p.nhan }}</span>
            <span class="flex shrink-0 items-center gap-0.5"><UKbd v-for="k in hienPhim(p.kbds ?? [])" :key="k" :value="k" size="sm" /></span>
          </div>
        </div>
      </div>
    </template>
  </UModal>
</template>
