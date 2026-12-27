<script setup lang="ts">
// Mục CCCD + ký của trang Điện thoại (TrangChup.vue — 18/11/2026, người dùng: "còn ở trên web này thì mở qua trang chụp cccd, ký đi"):
// - Đơn đang mở của người đó ở địa bàn: GET /api/v1/dia-ban/{id}/don-mo, đọc lại mỗi vài giây khi trang đang hiện — máy tính bấm Đơn mới
//   thì trang tự sang đơn mới.
// - Chụp mặt trước / mặt sau (input file capture=environment — máy ảnh của điện thoại), Ký (KyToanMan) → POST /api/v1/dia-ban/{id}/
//   nhap-don/anh vào đơn đang mở: khi máy chủ chạy bản Rust của tuyến đó (header X-BaNin-Anh-Don — api/anh-don.ts) mặt thẻ cắt ngay
//   trên điện thoại kèm vùng mã QR gốc (cat_anh/gui_anh.ts, 02/12/2026), không thì gửi ảnh chụp gốc như trước; máy chủ đọc mã QR,
//   chuẩn hóa chữ ký ngay rồi trả kết quả (làm rõ thẻ / đọc chữ in là việc của máy thợ); trang máy tính kéo về như ảnh khác.
// Ảnh CCCD là dữ liệu cá nhân: không ghi log, không nhớ ở trình duyệt (ảnh xem lại chỉ là URL blob trong bộ nhớ của trang).
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { LoiApi } from '../../api/client'
import { thongBao } from '../../api/thong-bao'
import { trungTam } from '../../api/trung-tam'
import { phienWeb } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import KyToanMan from './KyToanMan.vue'
import { anhDonRust } from '../../api/anh-don'
import { anhDeGui } from './cat_anh/gui_anh'
import { chu } from '../../ngon-ngu'
import { DONG_CHO_3 } from '../../gioi-han'
import { cauDaGui, chuanDon, type DonMoDt, type LoaiAnh, tenLoai, trangThaiMuc } from './chup'

const props = defineProps<{ diaBan: number }>()
const NHIP_MS = 4000
const MUC: LoaiAnh[] = ['truoc', 'sau', 'chu_ky']

const tinhTrang = ref<'dang' | 'loi' | 'san'>('dang')
const loi = ref('')
const don = ref<DonMoDt | null>(null)
const dangGui = ref<LoaiAnh | null>(null)
const moKy = ref(false)
const xem = reactive<Partial<Record<LoaiAnh, string>>>({})
const oTep = reactive<Partial<Record<LoaiAnh, HTMLInputElement | null>>>({})
const hoTen = computed(() => don.value?.cccd?.ho_ten ?? '')

function boXem() {
  for (const k of MUC) {
    if (xem[k]) URL.revokeObjectURL(xem[k]!)
    delete xem[k]
  }
}

/** Đọc đơn đang mở; đơn khác đơn đang xem → bỏ ảnh xem lại của đơn trước. */
async function docDon() {
  try {
    // hỏi theo nhịp NHIP_MS: lượt sau là lần thử lại → tắt thử lại của lớp gọi chung
    const moi = chuanDon(await trungTam.get<DonMoDt>(`/api/v1/dia-ban/${props.diaBan}/don-mo`, undefined, { thuLai: false }))
    if (don.value && moi.id !== don.value.id) {
      boXem()
      if (moi.id !== null) thongBao(chu('chup.da_sang_don_moi'), 'info')
    }
    don.value = moi
    tinhTrang.value = 'san'
  } catch (e) {
    if (!phienWeb()) return                              // 401: trung-tam.ts đã bỏ phiên → TrangChup về màn quét mã
    if (tinhTrang.value !== 'san') {
      loi.value = e instanceof LoiApi ? e.loi : chu('chup.khong_toi_may_chu')
      tinhTrang.value = 'loi'
    }
  }
}

let hen: ReturnType<typeof setInterval> | null = null
function nhip() {
  if (document.visibilityState === 'visible' && !dangGui.value && !moKy.value) void docDon()
}
const khiHien = () => { if (document.visibilityState === 'visible') void docDon() }

onMounted(async () => {
  await docDon()
  hen = setInterval(nhip, NHIP_MS)
  document.addEventListener('visibilitychange', khiHien)
})
onBeforeUnmount(() => {
  if (hen) clearInterval(hen)
  document.removeEventListener('visibilitychange', khiHien)
  boXem()
})

async function gui(loai: LoaiAnh, tep: Blob, ten: string, qr: Blob[] = []) {
  if (don.value?.id == null) return
  dangGui.value = loai
  try {
    const f = new FormData()
    f.append('don_id', String(don.value.id))
    f.append('loai', loai)
    f.append('tep', tep, ten)
    for (const v of qr) f.append('qr', v, 'qr.jpg')       // vùng mã QR cắt từ ảnh gốc — máy chủ đọc mã trên đó trước thẻ đã cắt
    const moi = chuanDon(await trungTam.guiForm<DonMoDt & { id: string }>(`/api/v1/dia-ban/${props.diaBan}/nhap-don/anh`, f))
    don.value = moi
    if (xem[loai]) URL.revokeObjectURL(xem[loai]!)
    xem[loai] = URL.createObjectURL(tep)
    const b = cauDaGui(moi, loai)
    thongBao(b.cau, b.muc)
    if (loai === 'chu_ky') moKy.value = false
  } catch (e) {
    if (e instanceof LoiApi && e.status === 404) {
      thongBao(chu('chup.don_da_dong'), 'warning')
      void docDon()
    } else if (phienWeb()) thongBao(e instanceof LoiApi ? e.loi : chu('chup.gui_khong_duoc'), 'error')
  } finally {
    dangGui.value = null
  }
}

function chup(loai: LoaiAnh) {
  if (loai === 'chu_ky') moKy.value = true
  else oTep[loai]?.click()
}
function chonTep(loai: LoaiAnh, e: Event) {
  const o = e.target as HTMLInputElement
  const tep = o.files?.[0]
  o.value = ''
  if (!tep) return
  // cắt thẻ trên điện thoại chỉ khi máy chủ chạy bản Rust của nạp ảnh (api/anh-don.ts); không thì gửi ảnh chụp gốc như trước
  if (anhDonRust()) void catRoiGui(loai, tep)
  else void gui(loai, tep, tep.name || `${loai}.jpg`)
}
/** Cắt thẻ trên điện thoại rồi gửi; không thấy thẻ thì gửi cả ảnh thu nhỏ (máy chủ tự cắt). */
async function catRoiGui(loai: LoaiAnh, tep: File) {
  dangGui.value = loai
  let g: { anh: Blob; ten: string; qr: Blob[] }
  try {
    g = await anhDeGui(tep, 'GT', true)
  } finally {
    dangGui.value = null
  }
  await gui(loai, g.anh, g.ten, g.qr)
}
const nhanNut = (loai: LoaiAnh) => (loai === 'chu_ky' ? chu(trangThaiMuc(don.value, loai).co ? 'chup.ky_lai' : 'chup.ky')
  : trangThaiMuc(don.value, loai).co ? chu('chup.chup_lai') : chu('chup.chup_loai', { loai: tenLoai(loai).toLowerCase() }))
</script>

<template>
  <div class="flex flex-col gap-3">
    <div v-if="tinhTrang === 'dang'" class="flex flex-col gap-3">
      <USkeleton v-for="i in DONG_CHO_3" :key="i" class="h-24 w-full" />
    </div>
    <UEmpty v-else-if="tinhTrang === 'loi'" :icon="bieuTuong('error')" :title="chu('chup.khong_mo_duoc')" :description="loi" variant="naked"
            class="min-h-[var(--gtdd-khung-trong-cao-toi-thieu-vua)]" />
    <UEmpty v-else-if="don?.id == null" :icon="bieuTuong('edit_document')" :title="chu('chup.chua_co_don')"
            :description="chu('chup.mo_nhap_don')" variant="naked" class="min-h-[var(--gtdd-khung-trong-cao-toi-thieu-vua)]" />
    <template v-else>
      <p class="chup__ten">
        <span class="text-[var(--ui-text-muted)]">{{ chu('chup.don_dang_mo') }}</span>
        <b v-if="hoTen">{{ hoTen }}</b>
      </p>
      <UCard v-for="loai in MUC" :key="loai" :ui="{ body: 'p-3 sm:p-3' }">
        <div class="flex items-center gap-3">
          <img v-if="xem[loai]" :src="xem[loai]" alt="" class="chup__xem" :class="{ 'chup__xem--ky': loai === 'chu_ky' }">
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-2">
              <span class="font-medium">{{ tenLoai(loai) }}</span>
              <UBadge :label="trangThaiMuc(don, loai).nhan" :color="trangThaiMuc(don, loai).mau" variant="subtle" size="sm" />
            </div>
            <p v-for="(c, i) in trangThaiMuc(don, loai).canhBao" :key="i" class="mt-1 text-xs text-[var(--ui-warning)]">{{ c }}</p>
          </div>
          <UButton :label="nhanNut(loai)" :icon="bieuTuong(loai === 'chu_ky' ? 'ky' : 'add_a_photo')" size="lg"
                   :color="trangThaiMuc(don, loai).co ? 'neutral' : 'primary'" :variant="trangThaiMuc(don, loai).co ? 'outline' : 'solid'"
                   :loading="dangGui === loai" :disabled="!!dangGui && dangGui !== loai" @click="chup(loai)" />
        </div>
        <input v-if="loai !== 'chu_ky'" :ref="el => { oTep[loai] = el as HTMLInputElement | null }" type="file" accept="image/*"
               capture="environment" class="hidden" @change="chonTep(loai, $event)">
      </UCard>
    </template>
    <KyToanMan v-model:open="moKy" :dang="dangGui === 'chu_ky'" @xong="b => gui('chu_ky', b, 'chu_ky.png')" />
  </div>
</template>

<style scoped>
.chup__ten { display: flex; flex-wrap: wrap; align-items: baseline; gap: var(--gtdd-khoang-6); font-size: var(--gtdd-co-chu-15); }
.chup__xem { flex: var(--gtdd-khong-gian); width: var(--gtdd-khoang-64); height: var(--gtdd-khoang-42); object-fit: cover; border-radius: var(--gtdd-bo-goc-4); border: var(--gtdd-khoang-1) solid var(--ui-border); }
.chup__xem--ky { object-fit: contain; background: var(--gtdd-nen-giay); }
</style>
