<script setup lang="ts">
// Khung Lịch sử của một hồ sơ Tiếp nhận (CN-11, 29/11/2026) — trượt ra từ mép phải như khung Lịch sử của Rà soát OCR: các thao tác mới nhất
// trước (ai, lúc nào, việc gì), thao tác đã hoàn tác gạch mờ; nút Hoàn tác trả hồ sơ về trước thao tác gần nhất (hỏi lại trước), bấm tiếp thì
// lùi tiếp. Không hoàn tác được (đã chuyển vào OCR, Thu hồi, …) thì nút mờ, lý do ở lời nhắc. Máy chủ: trung_tam/tiep_nhan_hoan_tac.py.
import { useOverlay } from '@nuxt/ui/composables'
import { ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { trungTam } from '../../api/trung-tam'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { DONG_CHO_4 } from '../../gioi-han'
import HopHoiRoiTrang from '../chung/HopHoiRoiTrang.vue'
import { gioLs } from '../lich_su/lich-su'
import { cauHoiHoanTac, cauViec, type LichSuHoSoTt, nguoiLam } from './lich-su-ho-so'
import { nhanLyDoHoanTac, nhanTenHoanTac } from './nhan-lich-su-ho-so'
import type { HoSoTt } from './trung-tam'

const props = defineProps<{ hoSo: HoSoTt | null }>()
const mo = defineModel<boolean>('open', { required: true })
const emit = defineEmits<{ daHoanTac: [] }>()
const overlay = useOverlay()

const ls = ref<LichSuHoSoTt | null>(null)
const loi = ref('')
const dangNap = ref(false)
let lan = 0

async function nap() {
  const h = props.hoSo
  if (!h || !mo.value) return
  const l = ++lan
  dangNap.value = true
  loi.value = ''
  try {
    const d = await trungTam.get<LichSuHoSoTt>(`/api/v1/tiep-nhan/${h.id}/lich-su`)
    if (l === lan) ls.value = d
  } catch (e) {
    if (l === lan) loi.value = e instanceof LoiApi ? e.loi : chu('tn.loi_doc_lich_su')
  } finally {
    if (l === lan) dangNap.value = false
  }
}
// mở khung, đổi hồ sơ, hồ sơ vừa đổi (rev — kể cả ở máy khác): đọc lại
watch(() => [mo.value, props.hoSo?.id], () => { ls.value = null; void nap() }, { immediate: true })
watch(() => props.hoSo?.rev, () => { void nap() })

const lam = useHanhDong(async () => {
  const h = props.hoSo, ht = ls.value?.hoan_tac
  if (!h || !ht) return
  const hop = overlay.create(HopHoiRoiTrang, { destroyOnClose: true })
  if ((await hop.open({ cau: cauHoiHoanTac(ht.ten), tieuDe: chu('tn.hoan_tac_hoi_tieu'), nhanRoi: chu('tn.hoan_tac'), nhanO: chu('tn.huy'), mau: 'primary' })) !== true) return
  try {
    await trungTam.post(`/api/v1/tiep-nhan/${h.id}/hoan-tac`, { luot: ht.luot, rev: h.rev })
    thongBao(chu('tn.da_hoan_tac_cau', { ten: nhanTenHoanTac(ht.ten) }), 'success')
  } finally {
    emit('daHoanTac')
    await nap()
  }
})
</script>

<template>
  <USlideover v-model:open="mo" :title="chu('tn.lich_su_ho_so')" :description="hoSo?.ma || undefined" :ui="{ content: 'sm:max-w-md', body: 'flex flex-col gap-3' }">
    <template #body>
      <div class="flex items-center gap-2">
        <UTooltip :text="ls?.hoan_tac ? chu('tn.hoan_tac_tooltip', { ten: nhanTenHoanTac(ls.hoan_tac.ten) }) : nhanLyDoHoanTac(ls?.ly_do) || chu('tn.dang_doc_lich_su')">
          <UButton :label="chu('tn.hoan_tac')" :icon="bieuTuong('undo')" size="sm" :disabled="!ls?.hoan_tac || lam.dang.value" :loading="lam.dang.value"
                   @click="lam.chay()" />
        </UTooltip>
        <span v-if="ls?.hoan_tac" class="truncate text-sm text-muted">{{ nhanTenHoanTac(ls.hoan_tac.ten) }}</span>
        <span v-else-if="ls?.ly_do" class="text-sm text-muted">{{ nhanLyDoHoanTac(ls.ly_do) }}</span>
      </div>
      <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
      <div v-for="t in ls?.thao_tac ?? []" :key="t.luot" class="tn-ls" :class="{ 'tn-ls-bo': t.da_hoan_tac, 'tn-ls-ke': t.hoan_tac_duoc }" data-thao-tac>
        <div class="flex items-center gap-2">
          <strong class="truncate">{{ nguoiLam(t) }}</strong>
          <UBadge v-if="t.da_hoan_tac" :label="chu('tn.da_hoan_tac')" color="neutral" variant="subtle" size="sm" />
          <span class="tn-ls-phu ml-auto">{{ gioLs(t.luc) }}</span>
        </div>
        <span v-for="(v, i) in t.viec" :key="i">{{ cauViec(v) }}</span>
      </div>
      <UEmpty v-if="ls && !ls.thao_tac.length" :icon="bieuTuong('lich_su')" :title="chu('tn.chua_lich_su')" variant="naked" size="sm" />
      <div v-if="dangNap && !ls" class="flex flex-col gap-2"><USkeleton v-for="i in DONG_CHO_4" :key="i" class="h-12 w-full" /></div>
    </template>
  </USlideover>
</template>

<style scoped>
.tn-ls { border: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-radius: var(--gtdd-bo-goc-lon); padding: var(--gtdd-khoang-8) var(--gtdd-khoang-12); display: flex; flex-direction: column; gap: var(--gtdd-khoang-2); font-size: var(--gtdd-co-chu-14); }
.tn-ls-ke { border-color: var(--ui-primary); }
.tn-ls-bo { opacity: var(--gtdd-do-mo-60); }
.tn-ls-bo > span { text-decoration: line-through; }
.tn-ls-phu { font-size: var(--gtdd-co-chu-12); color: var(--gtdd-chu-phu); white-space: nowrap; }
</style>
