<script setup lang="ts">
// Trang Chụp CCCD + ký của bản web (18/11/2026, người dùng: "còn ở trên web này thì mở qua trang chụp cccd, ký đi"): điện thoại quét mã QR
// Ghép điện thoại của trang Nhập đơn bằng camera thường → /lam-viec/chup?ghep=<mã>. Không vỏ, không thanh bên (App.vue rẽ sang đây).
// - Mã trên địa chỉ → POST /api/v1/dang-nhap/ma-ghep (web.ts dangNhapMaGhep): phiên của CÙNG người tạo mã, giữ trong sessionStorage của
//   thẻ như bản web (F5 còn, đóng thẻ là hết) + địa bàn của mã; bỏ mã khỏi địa chỉ ngay (mã một lần).
// - Đơn đang mở của người đó ở địa bàn: GET /api/v1/dia-ban/{id}/don-mo, đọc lại mỗi vài giây khi trang đang hiện — máy tính bấm Đơn mới
//   thì trang tự sang đơn mới.
// - Chụp mặt trước / mặt sau (input file capture=environment — máy ảnh của điện thoại), Ký (KyToanMan) → POST /api/v1/dia-ban/{id}/
//   nhap-don/anh vào đơn đang mở: máy chủ cắt thẻ, đọc thẻ, chuẩn hóa chữ ký ngay rồi trả kết quả; trang máy tính kéo về như ảnh khác.
// Ảnh CCCD là dữ liệu cá nhân: không ghi log, không nhớ ở trình duyệt (ảnh xem lại chỉ là URL blob trong bộ nhớ của trang).
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useToast } from '@nuxt/ui/composables'
import { LoiApi } from '../../api/client'
import { ganToast, thongBao } from '../../api/thong-bao'
import { layPhien, trungTam } from '../../api/trung-tam'
import { dangNhapMaGhep, phienWeb, web } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import KyToanMan from './KyToanMan.vue'
import { cauDaGui, chuanDon, type DonMoDt, KHOA_DIA_BAN_CHUP, type LoaiAnh, maGhepTuUrl, TEN_LOAI, trangThaiMuc } from './chup'

ganToast(useToast())
const NHIP_MS = 4000
// logo tương đối theo <base href> như DangNhapWeb (viết qua biến để trình dịch không coi là import)
const LOGO = 'favicon.svg'
const MUC: LoaiAnh[] = ['truoc', 'sau', 'chu_ky']

const tinhTrang = ref<'dang' | 'can_ma' | 'loi' | 'san'>('dang')
const loi = ref('')
const diaBan = ref<number | null>(null)
const don = ref<DonMoDt | null>(null)
const dangGui = ref<LoaiAnh | null>(null)
const moKy = ref(false)
const xem = reactive<Partial<Record<LoaiAnh, string>>>({})
const oTep = reactive<Partial<Record<LoaiAnh, HTMLInputElement | null>>>({})
const hoTen = computed(() => don.value?.cccd?.ho_ten ?? '')

const doc = (k: string) => { try { return sessionStorage.getItem(k) } catch { return null } }
const ghi = (k: string, v: string) => { try { sessionStorage.setItem(k, v) } catch { /* trình duyệt chặn lưu */ } }

function boXem() {
  for (const k of MUC) {
    if (xem[k]) URL.revokeObjectURL(xem[k]!)
    delete xem[k]
  }
}

/** Đọc đơn đang mở; đơn khác đơn đang xem → bỏ ảnh xem lại của đơn trước. */
async function docDon() {
  if (diaBan.value === null) return
  try {
    const moi = chuanDon(await trungTam.get<DonMoDt>(`/api/v1/dia-ban/${diaBan.value}/don-mo`))
    if (don.value && moi.id !== don.value.id) {
      boXem()
      if (moi.id !== null) thongBao('Đã sang đơn mới', 'info')
    }
    don.value = moi
    tinhTrang.value = 'san'
  } catch (e) {
    if (!phienWeb()) return                              // 401: trung-tam.ts đã bỏ phiên → watch dưới
    if (tinhTrang.value !== 'san') {
      loi.value = e instanceof LoiApi ? e.loi : 'Không tới được máy chủ — kiểm mạng rồi thử lại.'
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
  document.title = 'Bá Nin · Chụp CCCD, ký'
  const ma = maGhepTuUrl(location.search)
  if (ma) {
    history.replaceState(null, '', location.pathname)        // mã một lần: không để lại trên địa chỉ / lịch sử
    try {
      const db = await dangNhapMaGhep(ma)
      if (db !== null) ghi(KHOA_DIA_BAN_CHUP, String(db))
    } catch (e) {
      loi.value = e instanceof LoiApi && e.status === 401 ? 'Mã đã dùng hoặc hết hạn — tạo mã mới trên máy tính rồi quét lại.'
        : e instanceof LoiApi ? e.loi : 'Không tới được máy chủ — kiểm mạng rồi thử lại.'
      tinhTrang.value = 'loi'
      return
    }
  }
  diaBan.value = Number(doc(KHOA_DIA_BAN_CHUP)) || null
  if (!phienWeb() || diaBan.value === null) {
    tinhTrang.value = 'can_ma'
    return
  }
  await layPhien(true)
  await docDon()
  hen = setInterval(nhip, NHIP_MS)
  document.addEventListener('visibilitychange', khiHien)
})
onBeforeUnmount(() => {
  if (hen) clearInterval(hen)
  document.removeEventListener('visibilitychange', khiHien)
  boXem()
})
// hết phiên giữa chừng (12 giờ, thiết bị bị thu hồi): quét mã mới
watch(() => web.canDangNhap, het => { if (het) tinhTrang.value = 'can_ma' })

async function gui(loai: LoaiAnh, tep: Blob, ten: string) {
  if (diaBan.value === null || don.value?.id == null) return
  dangGui.value = loai
  try {
    const f = new FormData()
    f.append('don_id', String(don.value.id))
    f.append('loai', loai)
    f.append('tep', tep, ten)
    const moi = chuanDon(await trungTam.guiForm<DonMoDt & { id: string }>(`/api/v1/dia-ban/${diaBan.value}/nhap-don/anh`, f))
    don.value = moi
    if (xem[loai]) URL.revokeObjectURL(xem[loai]!)
    xem[loai] = URL.createObjectURL(tep)
    const b = cauDaGui(moi, loai)
    thongBao(b.cau, b.muc)
    if (loai === 'chu_ky') moKy.value = false
  } catch (e) {
    if (e instanceof LoiApi && e.status === 404) {
      thongBao('Đơn này đã đóng trên máy tính — chờ đơn mới.', 'warning')
      void docDon()
    } else if (phienWeb()) thongBao(e instanceof LoiApi ? e.loi : 'Gửi không được — thử lại.', 'error')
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
  if (tep) void gui(loai, tep, tep.name || `${loai}.jpg`)
}
const nhanNut = (loai: LoaiAnh) => (loai === 'chu_ky' ? (trangThaiMuc(don.value, loai).co ? 'Ký lại' : 'Ký')
  : trangThaiMuc(don.value, loai).co ? 'Chụp lại' : `Chụp ${TEN_LOAI[loai].toLowerCase()}`)
</script>

<template>
  <div class="chup">
    <header class="chup__dau">
      <img :src="LOGO" alt="" class="size-6">
      <h1 class="text-base font-semibold">Chụp CCCD, ký</h1>
    </header>

    <div v-if="tinhTrang === 'dang'" class="flex flex-col gap-3">
      <USkeleton v-for="i in 3" :key="i" class="h-24 w-full" />
    </div>
    <UEmpty v-else-if="tinhTrang === 'can_ma'" :icon="bieuTuong('smartphone')" title="Quét mã trên máy tính"
            description="Trang Nhập đơn → Ghép điện thoại, quét mã bằng camera." variant="naked" class="min-h-[60vh]" />
    <UEmpty v-else-if="tinhTrang === 'loi'" :icon="bieuTuong('error')" title="Không mở được" :description="loi" variant="naked"
            class="min-h-[60vh]" />
    <UEmpty v-else-if="don?.id == null" :icon="bieuTuong('edit_document')" title="Chưa có đơn đang mở"
            description="Mở trang Nhập đơn trên máy tính." variant="naked" class="min-h-[60vh]" />
    <template v-else>
      <p class="chup__ten">
        <span class="text-[var(--ui-text-muted)]">Đơn đang mở</span>
        <b v-if="hoTen">{{ hoTen }}</b>
      </p>
      <UCard v-for="loai in MUC" :key="loai" :ui="{ body: 'p-3 sm:p-3' }">
        <div class="flex items-center gap-3">
          <img v-if="xem[loai]" :src="xem[loai]" alt="" class="chup__xem" :class="{ 'chup__xem--ky': loai === 'chu_ky' }">
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-2">
              <span class="font-medium">{{ TEN_LOAI[loai] }}</span>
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
.chup { display: flex; flex-direction: column; gap: 12px; max-width: 520px; min-height: 100dvh; margin: 0 auto; padding: 12px 16px 24px;
  background: var(--ui-bg); }
.chup__dau { display: flex; align-items: center; gap: 8px; }
.chup__ten { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px; font-size: 15px; }
.chup__xem { flex: none; width: 64px; height: 42px; object-fit: cover; border-radius: 4px; border: 1px solid var(--ui-border); }
.chup__xem--ky { object-fit: contain; background: #fff; }
button { touch-action: manipulation; user-select: none; }
</style>
