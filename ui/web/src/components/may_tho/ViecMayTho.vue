<script setup lang="ts">
// Bảng "Việc ở máy thợ" của một địa bàn trên máy chủ trung tâm: các việc thuộc `loai` (mới nhất trước), trạng thái + tiến độ, Hủy việc đang
// mở, xem nhật ký. Có việc đang mở thì hỏi lại mỗi 3 giây, không thì mỗi 20 giây (người khác xếp việc). `lanNap` đổi (trang vừa xếp việc)
// → đọc lại ngay. Phát `xong` khi một việc đang theo dõi vừa kết thúc ở trạng thái xong — trang đọc lại dữ liệu của nó; phát `ds` (danh
// sách việc vừa đọc) sau mỗi lượt đọc — trang dựng khung kết quả lần chạy gần nhất từ đó.
// 17/11/2026 — nút Nhật ký mở hộp có LogView.vue (như khối Log của trang trên máy: Chỉ cảnh báo & lỗi, ⬇ Tải log): việc máy thợ đang làm
// thì xem nhật ký chạy trực tiếp (máy thợ gửi dần — GET /viec/{id}/nhat-ky-truc-tiep, hỏi lại mỗi NHIP_HOI_MS khi hộp mở, chỉ lấy phần
// mới); việc xong thì nhật ký cuối. Máy thợ bản cũ không gửi dần: hộp báo chưa có cho tới khi việc xong.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import LogView from '../chung/LogView.vue'
import { gioMay } from '../ra_soat_ocr/bao-cao-tt'
import { cauTrangThai, coNhatKy, dangMo, dsViec, huyViec, luuNhatKy, moTa, nhatKyViec, NHIP_HOI_MS, noiNhatKy, sauNhatKy,
  type DongNhatKy, type ViecTho } from './may-tho'

const props = withDefaults(defineProps<{ diaBanId: number; loai: string[]; lanNap?: number; tieuDe?: string; trong?: string }>(),
  { lanNap: 0, tieuDe: 'Việc ở máy thợ', trong: 'Chưa có việc nào — xếp việc ở trên, máy thợ đang chạy sẽ nhận.' })
const emit = defineEmits<{ xong: [v: ViecTho]; ds: [ds: ViecTho[]] }>()

const ds = ref<ViecTho[]>([])
const dangTai = ref(true)
const loi = ref('')
const nhatKy = ref<ViecTho | null>(null)
const moNhatKy = computed({ get: () => !!nhatKy.value, set: (x: boolean) => { if (!x) nhatKy.value = null } })

let hen: ReturnType<typeof setTimeout> | null = null
let luot = 0
const dangMoTruoc = new Set<number>()
async function nap() {
  const l = ++luot
  if (hen) clearTimeout(hen)
  try {
    const moi = await dsViec(props.diaBanId, props.loai)
    if (l !== luot) return
    for (const v of moi) {
      if (dangMoTruoc.has(v.id) && !dangMo(v)) {
        dangMoTruoc.delete(v.id)
        if (v.trang_thai === 'xong') emit('xong', v)
      }
      if (dangMo(v)) dangMoTruoc.add(v.id)
    }
    ds.value = moi
    loi.value = ''
    emit('ds', moi)
  } catch (e) {
    if (l !== luot) return
    loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách việc.'
  } finally {
    if (l === luot) {
      dangTai.value = false
      hen = setTimeout(() => { void nap() }, ds.value.some(dangMo) ? NHIP_HOI_MS : 20_000)
    }
  }
}
watch(() => [props.diaBanId, props.loai.join(','), props.lanNap], (m, c) => {
  if (c && m[0] !== c[0]) {
    ds.value = []
    dangMoTruoc.clear()
    dangTai.value = true
  }
  void nap()
}, { immediate: true })
onBeforeUnmount(() => {
  luot++
  if (hen) clearTimeout(hen)
})

const huy = useHanhDong(async (v: ViecTho) => {
  await huyViec(v.id)
  thongBao('Đã hủy việc')
  await nap()
})

const mau = (v: ViecTho) => (v.trang_thai === 'xong' ? (v.ket_qua?.canh_bao ? 'text-[var(--ui-warning)]' : 'text-[var(--ui-success)]')
  : v.trang_thai === 'loi' || v.qua_han ? 'text-[var(--ui-error)]' : v.trang_thai === 'huy' ? 'text-[var(--gtdd-chu-phu)]' : '')
const COT: Cot<ViecTho>[] = [
  { khoa: 'mo_ta', nhan: 'Việc', giaTri: moTa, lop: 'whitespace-normal' },
  { khoa: 'trang_thai', nhan: 'Trạng thái', giaTri: cauTrangThai, lop: 'whitespace-normal' },
  { khoa: 'tao_luc', nhan: 'Xếp lúc', giaTri: v => (v.tao_luc ? gioMay(v.tao_luc) : '') },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]

// ---------------------------------------------------------------- nhật ký (chạy trực tiếp / cuối)
const nk = ref<{ nguon: string; dong: DongNhatKy[] }>({ nguon: '', dong: [] })
const nkTrangThai = ref('')
const nkLoi = ref('')
let henNk: ReturnType<typeof setTimeout> | null = null
let luotNk = 0
async function napNhatKy() {
  const v = nhatKy.value
  if (!v) return
  const l = ++luotNk
  if (henNk) clearTimeout(henNk)
  let mo = dangMo(v)
  try {
    const r = await nhatKyViec(v.id, sauNhatKy(nk.value))
    if (l !== luotNk) return
    nk.value = noiNhatKy(nk.value, r)
    nkTrangThai.value = r.trang_thai === 'dang_lam' ? `Đang làm${r.tien_do ? ` ${r.tien_do}%` : ''}${r.thong_bao ? ` — ${r.thong_bao}` : ''}` : ''
    nkLoi.value = ''
    mo = r.trang_thai === 'cho' || r.trang_thai === 'dang_lam'
  } catch (e) {
    if (l !== luotNk) return
    nkLoi.value = e instanceof LoiApi ? e.loi : 'Không đọc được nhật ký.'
  }
  if (l === luotNk && mo && nhatKy.value) henNk = setTimeout(() => { void napNhatKy() }, NHIP_HOI_MS)
}
watch(() => nhatKy.value?.id, () => {
  luotNk++
  if (henNk) clearTimeout(henNk)
  nk.value = { nguon: '', dong: [] }
  nkTrangThai.value = nkLoi.value = ''
  if (nhatKy.value) void napNhatKy()
})
onBeforeUnmount(() => {
  luotNk++
  if (henNk) clearTimeout(henNk)
})
const trongNhatKy = computed(() => (nhatKy.value && dangMo(nhatKy.value)
  ? 'Chưa có nhật ký — máy thợ gửi dần vài giây một lần khi script in ra (máy thợ bản cũ chỉ gửi nhật ký khi việc xong).'
  : 'Việc này không để lại nhật ký.'))
</script>

<template>
  <section class="flex flex-col gap-2">
    <div class="flex items-center justify-between gap-2">
      <p class="text-sm font-medium">{{ tieuDe }}</p>
      <UButton label="Đọc lại" :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" size="xs" @click="nap()" />
    </div>
    <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
    <BangDuLieu :cot="COT" :dong="ds" khoa-dong="id" :nhan-dong="moTa" :dang-tai="dangTai" :co-trang="0" khong-tim
                :trong="trong">
      <template #o-trang_thai="{ dong }">
        <span :class="mau(dong)">{{ cauTrangThai(dong) }}</span>
        <UProgress v-if="dong.trang_thai === 'dang_lam' && dong.tien_do" :model-value="dong.tien_do" size="xs" class="mt-1 max-w-48" />
      </template>
      <template #o-thao_tac="{ dong }">
        <div class="flex justify-end gap-1 whitespace-nowrap">
          <UButton v-if="coNhatKy(dong)" label="Nhật ký" color="neutral" variant="ghost"
                   size="xs" :aria-label="`Nhật ký ${moTa(dong)}`" @click="nhatKy = dong" />
          <UButton v-if="dangMo(dong)" label="Hủy" :icon="bieuTuong('stop_circle')" color="neutral" variant="outline" size="xs"
                   :loading="huy.dang.value" :aria-label="`${moTa(dong)} — hủy việc`" @click="huy.chay(dong)" />
        </div>
      </template>
    </BangDuLieu>
    <UModal v-model:open="moNhatKy" :title="nhatKy ? moTa(nhatKy) : ''" :description="nhatKy ? cauTrangThai(nhatKy) : ''" :ui="{ content: 'max-w-4xl' }">
      <template #body>
        <div class="flex flex-col gap-2">
          <p v-if="nkTrangThai" class="text-sm text-[var(--gtdd-chu-phu)]">{{ nkTrangThai }} — nhật ký tự cập nhật.</p>
          <UAlert v-if="nkLoi" color="error" variant="subtle" :description="nkLoi" />
          <LogView :dong="nk.dong" :cao="520" :cho-tai="nk.dong.length > 0" :trong="trongNhatKy"
                   :tai-ve="() => luuNhatKy(nk.dong, `viec_${nhatKy?.id ?? ''}.txt`)" />
        </div>
      </template>
    </UModal>
  </section>
</template>
