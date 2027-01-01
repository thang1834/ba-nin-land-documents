<script setup lang="ts">
// Thẻ "Cần quy chủ" (06-ban-do.md mục 3.1.2 điểm 3, đã xoá 17/12/2026, D.50, D.80): còn / tổng, Ẩn đã quy chủ (mặc định bật), ô Tờ theo tờ đang xem (tự chọn
// tờ khác thì giữ tới lần tờ đang xem đổi), ô Thửa. Chọn thửa → trang mở tờ, tô đỏ + phóng tới, mở thẻ (cảnh báo khi tờ chưa đọc ở bộ chính).
// Sheet con "không có số thửa trong tờ bản đồ" (21/12/2026): tab thứ hai của thẻ — thửa sheet TDP mà số thửa không có trên tờ bản đồ
// (máy chủ so trong can-quy-chu.khong_so_thua), lọc theo tờ, bảng dùng chung BangDuLieu (phân trang mặc định 15 dòng).
import { computed, ref, watch } from 'vue'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import type { Cot } from '../chung/bang'
import { chu } from '../../ngon-ngu'
import { nhanSheetNguon, nhanTrangThaiDon } from '../chung/nhan-trang-thai'

export interface DongQc { ma: string; to: string; thua: string; loai_dat: string; dien_tich: string; sheet: string; da_quy_chu: boolean; chu: string }
export interface DongKhongSoThua { ma: string; to: string; thua: string; chu: string; loai_dat: string; dien_tich: string; sheet: string; trang_thai_don: string }
export interface CanQuyChu {
  co_buoc_1: boolean; loi: string; con: number; tong: number; to_co_ban_do: string[]; to_bo_chinh: string[]; ten_bo_chinh: string; ds: DongQc[]
  khong_so_thua?: DongKhongSoThua[]
}

const props = defineProps<{ dl: CanQuyChu; toDangXem: string }>()
const emit = defineEmits<{ moThua: [to: string, ma: string] }>()

const KHONG = '__chon__'
const CHUA_CO_TO = '__chua_co_to__'   // thửa cần quy chủ thiếu số tờ (to rỗng): mục ô Tờ mang sentinel, value rỗng làm Reka SelectItem ném lỗi như #1369
const TAT_CA_TO = '__tat_ca_to__'   // ô chọn không nhận giá trị rỗng (Reka SelectItem ném lỗi — toast "Có lỗi ngoài dự kiến" 24/12/2026)
const tab = ref<'can_quy_chu' | 'khong_so_thua'>('can_quy_chu')
const kst = computed(() => props.dl.khong_so_thua ?? [])
const toKst = ref(TAT_CA_TO)
// dòng thiếu số tờ (to rỗng) vẫn hiện ở "Tất cả tờ" nhưng không thành mục lọc: mục value rỗng cũng làm SelectItem ném lỗi
const dsToKst = computed(() => [...new Set(kst.value.map(r => r.to).filter(Boolean))].sort((a, b) => (/^\d+$/.test(a) && /^\d+$/.test(b) ? Number(a) - Number(b) : a.localeCompare(b))))
const lcToKst = computed(() => [{ value: TAT_CA_TO, label: chu('qc.tat_ca_to', { n: kst.value.length }) },
  ...dsToKst.value.map(t => ({ value: t, label: chu('qc.to_n_thua', { to: t, n: kst.value.filter(r => r.to === t).length }) }))])
const dongKst = computed(() => kst.value.filter(r => toKst.value === TAT_CA_TO || r.to === toKst.value))
const cotKst = computed<Cot<DongKhongSoThua>[]>(() => [
  { khoa: 'ma', nhan: chu('qc.cot_to_thua') },
  { khoa: 'chu', nhan: chu('qc.cot_chu') },
  { khoa: 'loai_dat', nhan: chu('qc.cot_loai_dat') },
  { khoa: 'dien_tich', nhan: chu('qc.cot_dien_tich'), so: true, giaTri: r => m2(r.dien_tich) },
  { khoa: 'sheet', nhan: chu('qc.cot_sheet'), giaTri: r => nhanSheetNguon(r.sheet) + (r.trang_thai_don ? ` · ${nhanTrangThaiDon(r.trang_thai_don)}` : '') },
])
watch(kst, () => { if (toKst.value !== TAT_CA_TO && !dsToKst.value.includes(toKst.value)) toKst.value = TAT_CA_TO })
const anXong = ref(true)
const toQc = ref('')
const thuaQc = ref(KHONG)
const canhBao = ref('')

const ds = computed(() => props.dl.ds.filter(r => !anXong.value || !r.da_quy_chu))
const theoTo = computed(() => {
  const m = new Map<string, DongQc[]>()
  for (const r of ds.value) {
    if (!m.has(r.to)) m.set(r.to, [])
    m.get(r.to)!.push(r)
  }
  return m
})
const dsTo = computed(() => [...theoTo.value.keys()].map(t => t || CHUA_CO_TO)
  .sort((a, b) => (a === CHUA_CO_TO ? 1 : b === CHUA_CO_TO ? -1 : /^\d+$/.test(a) && /^\d+$/.test(b) ? Number(a) - Number(b) : a.localeCompare(b))))
const nhomTo = (t: string) => theoTo.value.get(t === CHUA_CO_TO ? '' : t) ?? []
const lcTo = computed(() => dsTo.value.map(t => ({ value: t, label: t === CHUA_CO_TO
  ? chu('qc.chua_co_so_to', { n: nhomTo(t).length })
  : chu('qc.to_n_thua', { to: t, n: nhomTo(t).length }) + (props.dl.to_co_ban_do.includes(t) ? '' : chu('qc.chua_co_ban_do')) })))
function m2(v: string) { return v ? `${v} m²` : '' }
const lcThua = computed(() => [{ value: KHONG, label: chu('qc.chon_thua') }, ...nhomTo(toQc.value).map(r => ({
  value: r.ma, label: `${r.thua} · ${r.loai_dat} · ${m2(r.dien_tich)} · ${nhanSheetNguon(r.sheet)}` + (r.da_quy_chu ? chu('qc.da_quy_chu', { chu: r.chu }) : ''),
}))])

// ô Tờ theo tờ đang xem (T6-303); danh sách đổi mà tờ đã chọn không còn → về tờ đầu
watch(() => props.toDangXem, t => { toQc.value = dsTo.value.includes(t) ? t : (dsTo.value[0] ?? ''); thuaQc.value = KHONG }, { immediate: true })
watch(dsTo, d => { if (!d.includes(toQc.value)) toQc.value = d.includes(props.toDangXem) ? props.toDangXem : (d[0] ?? '') })
watch(toQc, () => { thuaQc.value = KHONG; canhBao.value = '' })
watch(lcThua, l => { if (!l.some(x => x.value === thuaQc.value)) thuaQc.value = KHONG })

function chonThua(ma: string) {
  canhBao.value = ''
  if (!ma || ma === KHONG) return
  if (toQc.value === CHUA_CO_TO) {
    canhBao.value = chu('qc.thua_chua_co_so_to')
    return
  }
  if (!props.dl.to_bo_chinh.includes(toQc.value)) {
    canhBao.value = chu('qc.to_chua_doc', { to: toQc.value, ten: props.dl.ten_bo_chinh })
    return
  }
  emit('moThua', toQc.value, ma)
}
defineExpose({ baoKhongCo: (ma: string, to: string) => { canhBao.value = chu('qc.thua_khong_tren_ban_ve', { ma, to }) } })
</script>

<template>
  <div class="flex flex-col gap-2 rounded-xl border border-[var(--gtdd-vien)] p-4">
    <div class="flex flex-wrap items-center gap-1" role="tablist" :aria-label="chu('qc.aria_sheet')">
      <UButton size="sm" :variant="tab === 'can_quy_chu' ? 'solid' : 'ghost'" color="neutral" role="tab"
        :aria-selected="tab === 'can_quy_chu'" @click="tab = 'can_quy_chu'">{{ chu('qc.can_quy_chu') }} · {{ dl.con }}/{{ dl.tong }}</UButton>
      <UButton size="sm" :variant="tab === 'khong_so_thua' ? 'solid' : 'ghost'" color="neutral" role="tab"
        :aria-selected="tab === 'khong_so_thua'" @click="tab = 'khong_so_thua'">{{ chu('qc.khong_so_thua') }} · {{ kst.length }}</UButton>
    </div>
    <template v-if="tab === 'can_quy_chu'">
      <div class="flex items-center justify-end gap-2">
        <USwitch v-model="anXong" :label="chu('qc.an_da_quy_chu')" size="sm" />
      </div>
      <UAlert v-if="dl.loi" color="error" variant="subtle" :description="dl.loi" />
      <UAlert v-else-if="!ds.length" color="success" variant="subtle" :description="chu('qc.khong_con')" />
      <div v-else class="grid grid-cols-5 gap-3">
        <USelect v-model="toQc" :items="lcTo" class="col-span-2 w-full" :aria-label="chu('qc.to')" />
        <USelect v-model="thuaQc" :items="lcThua" class="col-span-3 w-full" :aria-label="chu('qc.thua')" @update:model-value="chonThua(String($event))" />
      </div>
      <UAlert v-if="canhBao" color="warning" variant="subtle" :description="canhBao" />
    </template>
    <template v-else>
      <UAlert v-if="dl.loi" color="error" variant="subtle" :description="dl.loi" />
      <UAlert v-else-if="!kst.length" color="success" variant="subtle" :description="chu('qc.moi_thua_co_so')" />
      <template v-else>
        <USelect v-model="toKst" :items="lcToKst" class="w-full" :aria-label="chu('qc.loc_theo_to')" />
        <BangDuLieu :cot="cotKst" :dong="dongKst" khoa-dong="ma" :nhan-dong="r => r.ma" />
      </template>
    </template>
  </div>
</template>
