<script setup lang="ts">
// Thẻ "Cần quy chủ" (06-ban-do.md mục 3.1.2 điểm 3, đã xoá 17/12/2026, D.50, D.80): còn / tổng, Ẩn đã quy chủ (mặc định bật), ô Tờ theo tờ đang xem (tự chọn
// tờ khác thì giữ tới lần tờ đang xem đổi), ô Thửa. Chọn thửa → trang mở tờ, tô đỏ + phóng tới, mở thẻ (cảnh báo khi tờ chưa đọc ở bộ chính).
import { computed, ref, watch } from 'vue'

export interface DongQc { ma: string; to: string; thua: string; loai_dat: string; dien_tich: string; sheet: string; da_quy_chu: boolean; chu: string }
export interface CanQuyChu {
  co_buoc_1: boolean; loi: string; con: number; tong: number; to_co_ban_do: string[]; to_bo_chinh: string[]; ten_bo_chinh: string; ds: DongQc[]
}

const props = defineProps<{ dl: CanQuyChu; toDangXem: string }>()
const emit = defineEmits<{ moThua: [to: string, ma: string] }>()

const KHONG = '__chon__'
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
const dsTo = computed(() => [...theoTo.value.keys()].sort((a, b) => (/^\d+$/.test(a) && /^\d+$/.test(b) ? Number(a) - Number(b) : a.localeCompare(b))))
const lcTo = computed(() => dsTo.value.map(t => ({ value: t, label: `Tờ ${t} · ${theoTo.value.get(t)!.length} thửa` + (props.dl.to_co_ban_do.includes(t) ? '' : ' (chưa có bản đồ)') })))
function m2(v: string) { return v ? `${v} m²` : '' }
const lcThua = computed(() => [{ value: KHONG, label: 'Chọn thửa…' }, ...(theoTo.value.get(toQc.value) ?? []).map(r => ({
  value: r.ma, label: `${r.thua} · ${r.loai_dat} · ${m2(r.dien_tich)} · ${r.sheet}` + (r.da_quy_chu ? ` · đã quy chủ: ${r.chu}` : ''),
}))])

// ô Tờ theo tờ đang xem (T6-303); danh sách đổi mà tờ đã chọn không còn → về tờ đầu
watch(() => props.toDangXem, t => { toQc.value = dsTo.value.includes(t) ? t : (dsTo.value[0] ?? ''); thuaQc.value = KHONG }, { immediate: true })
watch(dsTo, d => { if (!d.includes(toQc.value)) toQc.value = d.includes(props.toDangXem) ? props.toDangXem : (d[0] ?? '') })
watch(toQc, () => { thuaQc.value = KHONG; canhBao.value = '' })
watch(lcThua, l => { if (!l.some(x => x.value === thuaQc.value)) thuaQc.value = KHONG })

function chonThua(ma: string) {
  canhBao.value = ''
  if (!ma || ma === KHONG) return
  if (!props.dl.to_bo_chinh.includes(toQc.value)) {
    canhBao.value = `Tờ ${toQc.value} chưa được đọc từ file bản đồ (${props.dl.ten_bo_chinh}) nên chưa mở được trên bản đồ.`
    return
  }
  emit('moThua', toQc.value, ma)
}
defineExpose({ baoKhongCo: (ma: string, to: string) => { canhBao.value = `Thửa ${ma} có trong Bước 1 nhưng không có trên bản vẽ tờ ${to}.` } })
</script>

<template>
  <div class="flex flex-col gap-2 rounded-xl border border-[var(--gtdd-vien)] p-4">
    <div class="flex items-center justify-between gap-2">
      <h4 class="text-lg"><strong class="font-semibold">Cần quy chủ</strong> · {{ dl.con }}/{{ dl.tong }}</h4>
      <USwitch v-model="anXong" label="Ẩn đã quy chủ" size="sm" />
    </div>
    <UAlert v-if="dl.loi" color="error" variant="subtle" :description="dl.loi" />
    <UAlert v-else-if="!ds.length" color="success" variant="subtle" description="Không còn thửa nào cần quy chủ." />
    <div v-else class="grid grid-cols-5 gap-3">
      <USelect v-model="toQc" :items="lcTo" class="col-span-2 w-full" aria-label="Tờ" />
      <USelect v-model="thuaQc" :items="lcThua" class="col-span-3 w-full" aria-label="Thửa" @update:model-value="chonThua(String($event))" />
    </div>
    <UAlert v-if="canhBao" color="warning" variant="subtle" :description="canhBao" />
  </div>
</template>
