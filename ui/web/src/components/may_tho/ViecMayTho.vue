<script setup lang="ts">
// Bảng "Việc ở máy thợ" của một địa bàn trên máy chủ trung tâm: các việc thuộc `loai` (mới nhất trước), trạng thái + tiến độ, Hủy việc đang
// mở, xem nhật ký. Danh sách theo api/hang-viec.ts (chung với thanh bên: áp sự kiện của máy chủ, đứt luồng thì hỏi định kỳ). `lanNap` đổi
// (trang vừa xếp việc) → đọc lại ngay. Phát `xong` khi một việc đang theo dõi vừa kết thúc ở trạng thái xong — trang đọc lại dữ liệu của nó; phát `ds` (danh
// sách việc vừa đọc) sau mỗi lượt đọc — trang dựng khung kết quả lần chạy gần nhất từ đó.
// 17/11/2026 — nút Nhật ký mở hộp có LogView.vue (như khối Log của trang trên máy: Chỉ cảnh báo & lỗi, ⬇ Tải log): việc máy thợ (hay máy
// chủ — Bước 1) đang làm thì xem nhật ký chạy trực tiếp (gửi dần — nhat-ky-viec.ts, hỏi lại mỗi NHIP_HOI_MS khi hộp mở, chỉ lấy phần
// mới); việc xong thì nhật ký cuối. Máy thợ bản cũ không gửi dần: hộp báo chưa có cho tới khi việc xong.
// 28/11/2026 — công tắc Báo khi xong cạnh nút Đọc lại (api/bao-he-thong.ts): bật thì trình duyệt xin quyền thông báo một lần; việc của
// chính người này xong / lỗi lúc đang ở tab khác → thông báo của trình duyệt. Trình duyệt không hỗ trợ / đã từ chối: không có công tắc.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { CAO_LOG_VIEC } from '../../kich-thuoc'
import { SO_VIEC_GAN_NHAT, SO_VIEC_MAY_THO_TAI } from '../../gioi-han'
import { baoKhiXong, datBaoKhiXong } from '../../api/bao-he-thong'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { theoDoiHangViec } from '../../api/hang-viec'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import LogView from '../chung/LogView.vue'
import { gioMay } from '../ra_soat_ocr/bao-cao-tt'
import { cauTrangThai, coNhatKy, dangMo, huyViec, luuNhatKy, moTa, type ViecTho } from './may-tho'
import { useNhatKyViec } from './nhat-ky-viec'

const props = withDefaults(defineProps<{ diaBanId: number; loai: string[]; lanNap?: number; tieuDe?: string; trong?: string }>(),
  { lanNap: 0 })
const tieuDe = computed(() => props.tieuDe ?? chu('vmt.tieu_de'))
const trong = computed(() => props.trong ?? chu('vmt.trong'))
const emit = defineEmits<{ xong: [v: ViecTho]; ds: [ds: ViecTho[]] }>()

const ds = ref<ViecTho[]>([])
const dangTai = ref(true)
const loi = ref('')
const nhatKy = ref<ViecTho | null>(null)
const moNhatKy = computed({ get: () => !!nhatKy.value, set: (x: boolean) => { if (!x) nhatKy.value = null } })

/** Đọc 100 việc mới nhất của địa bàn, giữ tối đa 30 việc thuộc `loai`. */
let theo: ReturnType<typeof theoDoiHangViec> | null = null
const dangMoTruoc = new Set<number>()
function nhan(tatCa: ViecTho[]) {
  const moi = tatCa.filter(v => props.loai.includes(v.loai)).slice(0, SO_VIEC_GAN_NHAT)
  for (const v of moi) {
    if (dangMoTruoc.has(v.id) && !dangMo(v)) {
      dangMoTruoc.delete(v.id)
      if (v.trang_thai === 'xong') emit('xong', v)
    }
    if (dangMo(v)) dangMoTruoc.add(v.id)
  }
  ds.value = moi
  loi.value = ''
  dangTai.value = false
  emit('ds', moi)
}
const nap = async () => { await theo?.docLai() }
watch(() => props.diaBanId, (id, cu) => {
  if (cu !== undefined) {
    ds.value = []
    dangMoTruoc.clear()
    dangTai.value = true
  }
  const bo = theo
  theo = theoDoiHangViec(id, {
    gioiHan: SO_VIEC_MAY_THO_TAI, nhan,
    loi: e => {
      loi.value = e instanceof LoiApi ? e.loi : chu('vmt.loi_doc_ds')
      dangTai.value = false
    },
  })
  bo?.dung()
}, { immediate: true })
watch(() => [props.loai.join(','), props.lanNap], () => { void nap() })
onBeforeUnmount(() => theo?.dung())

const huy = useHanhDong(async (v: ViecTho) => {
  await huyViec(v.id)
  thongBao(chu('vmt.da_huy_viec'))
  await nap()
})

const mau = (v: ViecTho) => (v.trang_thai === 'xong' ? (v.ket_qua?.canh_bao ? 'text-[var(--ui-warning)]' : 'text-[var(--ui-success)]')
  : v.trang_thai === 'loi' || v.qua_han ? 'text-[var(--ui-error)]' : v.trang_thai === 'huy' ? 'text-[var(--gtdd-chu-phu)]' : '')
const COT = computed<Cot<ViecTho>[]>(() => [
  { khoa: 'mo_ta', nhan: chu('vmt.cot_viec'), giaTri: moTa, lop: 'whitespace-normal' },
  { khoa: 'trang_thai', nhan: chu('vmt.cot_trang_thai'), giaTri: cauTrangThai, lop: 'whitespace-normal' },
  { khoa: 'tao_luc', nhan: chu('vmt.cot_xep_luc'), giaTri: v => (v.tao_luc ? gioMay(v.tao_luc) : '') },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
])

// ---------------------------------------------------------------- nhật ký (chạy trực tiếp / cuối)
const { nk, trangThai: nkTrangThai, loi: nkLoi } = useNhatKyViec(() => nhatKy.value)
const trongNhatKy = computed(() => chu(nhatKy.value && dangMo(nhatKy.value) ? 'vmt.nk_trong_dang_mo' : 'vmt.nk_trong'))
</script>

<template>
  <section class="flex flex-col gap-2">
    <div class="flex items-center justify-between gap-2">
      <p class="text-sm font-medium">{{ tieuDe }}</p>
      <div class="flex items-center gap-3">
        <UTooltip v-if="baoKhiXong.coThe" :text="chu('vmt.bao_khi_xong_goi_y')">
          <USwitch :model-value="baoKhiXong.bat" :label="chu('vmt.bao_khi_xong')" size="xs" @update:model-value="datBaoKhiXong" />
        </UTooltip>
        <UButton :label="chu('vmt.doc_lai')" :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" size="xs" @click="nap()" />
      </div>
    </div>
    <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
    <!-- không chia trang có chủ đích: tối đa 30 việc (nhan) — ít hơn một trang mặc định -->
    <BangDuLieu :cot="COT" :dong="ds" khoa-dong="id" :nhan-dong="moTa" :dang-tai="dangTai" :co-trang="0" khong-tim
                :trong="trong">
      <template #o-trang_thai="{ dong }">
        <span :class="mau(dong)">{{ cauTrangThai(dong) }}</span>
        <UProgress v-if="dong.trang_thai === 'dang_lam' && dong.tien_do" :model-value="dong.tien_do" size="xs" class="mt-1 max-w-48" />
      </template>
      <template #o-thao_tac="{ dong }">
        <div class="flex justify-end gap-1 whitespace-nowrap">
          <UButton v-if="coNhatKy(dong)" :label="chu('vmt.nhat_ky')" color="neutral" variant="ghost"
                   size="xs" :aria-label="chu('vmt.nhat_ky_aria', { ten: moTa(dong) })" @click="nhatKy = dong" />
          <UButton v-if="dangMo(dong)" :label="chu('vmt.huy')" :icon="bieuTuong('stop_circle')" color="neutral" variant="outline" size="xs"
                   :loading="huy.dang.value" :aria-label="chu('vmt.huy_aria', { ten: moTa(dong) })" @click="huy.chay(dong)" />
        </div>
      </template>
    </BangDuLieu>
    <UModal v-model:open="moNhatKy" :title="nhatKy ? moTa(nhatKy) : ''" :description="nhatKy ? cauTrangThai(nhatKy) : ''" :ui="{ content: 'max-w-4xl' }">
      <template #body>
        <div class="flex flex-col gap-2">
          <p v-if="nkTrangThai" class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('vmt.nk_tu_cap_nhat', { trang_thai: nkTrangThai }) }}</p>
          <UAlert v-if="nkLoi" color="error" variant="subtle" :description="nkLoi" />
          <LogView :dong="nk.dong" :cao="CAO_LOG_VIEC" :cho-tai="nk.dong.length > 0" :trong="trongNhatKy"
                   :tai-ve="() => luuNhatKy(nk.dong, `viec_${nhatKy?.id ?? ''}.txt`)" />
        </div>
      </template>
    </UModal>
  </section>
</template>
