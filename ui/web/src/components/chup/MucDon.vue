<script setup lang="ts">
// Mục CCCD + ký của trang Điện thoại (TrangChup.vue — 18/11/2026, người dùng: "còn ở trên web này thì mở qua trang chụp cccd, ký đi"):
// - Đơn đang mở của người đó ở địa bàn: GET /api/v1/dia-ban/{id}/don-mo, đọc lại mỗi vài giây khi trang đang hiện — máy tính bấm Đơn mới
//   thì trang tự sang đơn mới.
// - Một nút "Chụp CCCD" duy nhất (29/12/2026 — Walter: hai nút mặt trước / mặt sau hơi thừa, chụp xong phải chờ load mới chụp tiếp
//   được): nút ghi mặt sắp chụp, chụp mặt trước xong ấn tiếp chụp mặt sau ngay; chụp lại từng mặt ở nút nhỏ trên thẻ ảnh của mặt đó.
//   Ảnh vừa chụp hiện xem trước ngay, cắt thẻ + gửi chạy nền theo hàng đợi tuần tự (chup-cccd.ts) — trạng thái đang xử lý / lỗi hiện
//   ở từng mặt, không khóa chéo mặt kia. Ký (KyToanMan) giữ nút riêng trên thẻ chữ ký.
// - Gửi POST /api/v1/dia-ban/{id}/nhap-don/anh vào đơn đang mở: khi máy chủ chạy bản Rust của tuyến đó (header X-BaNin-Anh-Don —
//   api/anh-don.ts) mặt thẻ cắt ngay trên điện thoại kèm vùng mã QR gốc (cat_anh/gui_anh.ts, 02/12/2026), không thì gửi ảnh chụp gốc
//   như trước; máy chủ đọc mã QR, chuẩn hóa chữ ký ngay rồi trả kết quả (làm rõ thẻ / đọc chữ in là việc của máy thợ); trang máy tính
//   kéo về như ảnh khác. Không đổi API máy chủ.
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
import { matKeTiep, taoHangDoiNen, type MatCccd } from './chup-cccd'

const props = defineProps<{ diaBan: number }>()
const NHIP_MS = 4000
const MUC: LoaiAnh[] = ['truoc', 'sau', 'chu_ky']

const tinhTrang = ref<'dang' | 'loi' | 'san'>('dang')
const loi = ref('')
const don = ref<DonMoDt | null>(null)
const moKy = ref(false)
const xem = reactive<Partial<Record<LoaiAnh, string>>>({})
const oTep = reactive<Partial<Record<LoaiAnh, HTMLInputElement | null>>>({})
/** Số việc cắt/gửi nền đang chờ của từng mặt (> 0 = mặt đó đang xử lý; mặt kia vẫn chụp được). */
const dangXuLy = reactive<Record<LoaiAnh, number>>({ truoc: 0, sau: 0, chu_ky: 0 })
/** Lỗi gửi gần nhất của từng mặt — hiện trên thẻ của mặt đó, chụp lại được, không khóa mặt kia. */
const loiGui = reactive<Partial<Record<LoaiAnh, string>>>({})
const hangDoi = taoHangDoiNen()
const hoTen = computed(() => don.value?.cccd?.ho_ten ?? '')
/** Mặt nút chính chụp kế tiếp: đã có trên máy chủ hoặc vừa chụp đang xử lý nền đều tính là có; đủ hai mặt → null. */
const matKe = computed<MatCccd | null>(() => matKeTiep({
  truoc: !!don.value?.anh?.truoc || dangXuLy.truoc > 0,
  sau: !!don.value?.anh?.sau || dangXuLy.sau > 0,
}))
const nhanNutChinh = computed(() => (matKe.value
  ? chu('chup.chup_cccd_mat', { mat: tenLoai(matKe.value).toLowerCase() })
  : chu('chup.chup_cccd_du')))

function boXem() {
  for (const k of MUC) {
    if (xem[k]) URL.revokeObjectURL(xem[k]!)
    delete xem[k]
    delete loiGui[k]
  }
}

/** Đọc đơn đang mở; đơn khác đơn đang xem → bỏ ảnh xem lại của đơn trước. Lượt đọc cũ hơn kết quả gửi vừa về (rev nhỏ hơn)
 *  bị bỏ — nhịp đọc chạy cả khi đang gửi nền nên không được kéo trạng thái lùi lại. */
async function docDon() {
  try {
    // hỏi theo nhịp NHIP_MS: lượt sau là lần thử lại → tắt thử lại của lớp gọi chung
    const moi = chuanDon(await trungTam.get<DonMoDt>(`/api/v1/dia-ban/${props.diaBan}/don-mo`, undefined, { thuLai: false }))
    if (don.value && moi.id === don.value.id && (moi.rev ?? 0) < (don.value.rev ?? 0)) return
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
  // đang gửi nền vẫn đọc nhịp: kết quả xử lý từng mặt về qua đây; rev cũ bị docDon bỏ qua
  if (document.visibilityState === 'visible' && !moKy.value) void docDon()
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

/** Xếp một việc cắt/gửi nền cho một mặt: trả lời ngay để chụp mặt kế tiếp; lỗi hiện ở đúng mặt đó. */
function guiNen(loai: LoaiAnh, viec: () => Promise<void>) {
  dangXuLy[loai]++
  delete loiGui[loai]
  void hangDoi.them(async () => {
    try {
      await viec()
    } finally {
      dangXuLy[loai]--
    }
  }).catch(() => undefined)                              // viec tự báo lỗi theo mặt; hàng đợi không dừng vì một mặt hỏng
}

async function gui(loai: LoaiAnh, donId: number, tep: Blob, ten: string, qr: Blob[] = []) {
  try {
    const f = new FormData()
    f.append('don_id', String(donId))
    f.append('loai', loai)
    f.append('tep', tep, ten)
    for (const v of qr) f.append('qr', v, 'qr.jpg')       // vùng mã QR cắt từ ảnh gốc — máy chủ đọc mã trên đó trước thẻ đã cắt
    const moi = chuanDon(await trungTam.guiForm<DonMoDt & { id: string }>(`/api/v1/dia-ban/${props.diaBan}/nhap-don/anh`, f))
    if (don.value?.id !== donId) return                   // đã sang đơn khác trong lúc gửi nền: không kéo kết quả của đơn cũ về
    don.value = moi
    if (xem[loai]) URL.revokeObjectURL(xem[loai]!)
    xem[loai] = URL.createObjectURL(tep)
    const b = cauDaGui(moi, loai)
    thongBao(b.cau, b.muc)
    if (loai === 'chu_ky') moKy.value = false
  } catch (e) {
    if (e instanceof LoiApi && e.status === 404) {
      loiGui[loai] = chu('chup.don_da_dong')
      thongBao(chu('chup.don_da_dong'), 'warning')
      void docDon()
    } else if (phienWeb()) {
      loiGui[loai] = e instanceof LoiApi ? e.loi : chu('chup.gui_khong_duoc')
      thongBao(loiGui[loai]!, 'error')
    }
  }
}

function chup(loai: LoaiAnh) {
  if (loai === 'chu_ky') moKy.value = true
  else oTep[loai]?.click()
}
function chonTep(loai: MatCccd, e: Event) {
  const o = e.target as HTMLInputElement
  const tep = o.files?.[0]
  o.value = ''
  const donId = don.value?.id
  if (!tep || donId == null) return
  // xem trước ngay ảnh vừa chụp, trước khi cắt/gửi nền xong
  if (xem[loai]) URL.revokeObjectURL(xem[loai]!)
  xem[loai] = URL.createObjectURL(tep)
  // cắt thẻ trên điện thoại chỉ khi máy chủ chạy bản Rust của nạp ảnh (api/anh-don.ts); không thì gửi ảnh chụp gốc như trước
  guiNen(loai, async () => {
    if (anhDonRust()) {
      const g = await anhDeGui(tep, 'GT', true)
      await gui(loai, donId, g.anh, g.ten, g.qr)
    } else await gui(loai, donId, tep, tep.name || `${loai}.jpg`)
  })
}
function guiKy(b: Blob) {
  const donId = don.value?.id
  if (donId == null) return
  moKy.value = false                                     // đóng khung ký ngay; gửi nền, lỗi hiện trên thẻ chữ ký
  guiNen('chu_ky', () => gui('chu_ky', donId, b, 'chu_ky.png'))
}
const nhanChupLai = (loai: MatCccd) => chu('chup.chup_lai_loai', { loai: tenLoai(loai).toLowerCase() })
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
      <!-- một nút chụp duy nhất: mặt sắp chụp ghi ngay trên nút; mặt trước đang xử lý nền không khóa nút chụp mặt sau -->
      <UButton :label="nhanNutChinh" :icon="bieuTuong('add_a_photo')" size="xl" class="min-h-16 w-full justify-center text-base"
               :color="matKe ? 'primary' : 'neutral'" :variant="matKe ? 'solid' : 'outline'" :disabled="!matKe"
               @click="matKe && chup(matKe)" />
      <UCard v-for="loai in MUC" :key="loai" :ui="{ body: 'p-3 sm:p-3' }">
        <div class="flex items-center gap-3">
          <img v-if="xem[loai]" :src="xem[loai]" alt="" class="chup__xem" :class="{ 'chup__xem--ky': loai === 'chu_ky' }">
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-2">
              <span class="font-medium">{{ tenLoai(loai) }}</span>
              <UBadge v-if="dangXuLy[loai] > 0" :label="chu('chup.dang_xu_ly')" color="warning" variant="subtle" size="sm" />
              <UBadge v-else :label="trangThaiMuc(don, loai).nhan" :color="trangThaiMuc(don, loai).mau" variant="subtle" size="sm" />
            </div>
            <p v-if="loiGui[loai]" class="mt-1 text-xs text-[var(--ui-error)]">{{ loiGui[loai] }}</p>
            <p v-for="(c, i) in trangThaiMuc(don, loai).canhBao" :key="i" class="mt-1 text-xs text-[var(--ui-warning)]">{{ c }}</p>
          </div>
          <UButton v-if="loai === 'chu_ky'" :label="chu(trangThaiMuc(don, loai).co ? 'chup.ky_lai' : 'chup.ky')" :icon="bieuTuong('ky')" size="lg"
                   :color="trangThaiMuc(don, loai).co ? 'neutral' : 'primary'" :variant="trangThaiMuc(don, loai).co ? 'outline' : 'solid'"
                   :loading="dangXuLy.chu_ky > 0" @click="chup('chu_ky')" />
          <!-- chụp lại từng mặt: nút nhỏ trên thẻ ảnh, không bị mặt kia đang xử lý khóa -->
          <UTooltip v-else :text="nhanChupLai(loai)">
            <UButton :icon="bieuTuong('add_a_photo')" size="lg" color="neutral" variant="ghost"
                     :aria-label="nhanChupLai(loai)" @click="chup(loai)" />
          </UTooltip>
        </div>
        <input v-if="loai !== 'chu_ky'" :ref="el => { oTep[loai] = el as HTMLInputElement | null }" type="file" accept="image/*"
               capture="environment" class="hidden" @change="chonTep(loai, $event)">
      </UCard>
    </template>
    <KyToanMan v-model:open="moKy" :dang="dangXuLy.chu_ky > 0" @xong="guiKy" />
  </div>
</template>

<style scoped>
.chup__ten { display: flex; flex-wrap: wrap; align-items: baseline; gap: var(--gtdd-khoang-6); font-size: var(--gtdd-co-chu-15); }
.chup__xem { flex: var(--gtdd-khong-gian); width: var(--gtdd-khoang-64); height: var(--gtdd-khoang-42); object-fit: cover; border-radius: var(--gtdd-bo-goc-4); border: var(--gtdd-khoang-1) solid var(--ui-border); }
.chup__xem--ky { object-fit: contain; background: var(--gtdd-nen-giay); }
</style>
