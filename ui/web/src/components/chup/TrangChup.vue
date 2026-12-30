<script setup lang="ts">
// Trang Điện thoại của bản web (18/11/2026 Chụp CCCD + ký; 19/11/2026 thêm Hồ sơ, Ký bù, Tripod — người dùng: iPhone chưa build được app
// Bá Nin Quét vì không có máy Mac, "mở thêm 1 cách kết nối và chạy trên web rồi gửi thông tin lên như khi trước"): điện thoại quét mã QR
// Ghép điện thoại của trang Tiếp nhận / Nhập đơn bằng camera thường → /lam-viec/chup?[muc=ho_so&]ghep=<mã>. Không vỏ, không thanh bên
// (App.vue rẽ sang đây).
// - Mã trên địa chỉ → POST /api/v1/dang-nhap/ma-ghep (web.ts dangNhapMaGhep): phiên của CÙNG người tạo mã, trong cookie HttpOnly của
//   phiên trình duyệt (01/12/2026 — F5 còn, đóng trình duyệt là hết; trước đó sessionStorage của thẻ) + địa bàn của mã; bỏ mã khỏi địa
//   chỉ ngay (mã một lần).
// - Năm mục (UTabs, nhớ mục đang mở trong thẻ): Hồ sơ (MucHoSo — chụp GCN / GT cho trang Tiếp nhận), CCCD, ký (MucDon — vào đơn đang
//   mở của trang Nhập đơn), Chỉ in CCCD (ChiInCccd — chụp hai mặt in A4, không cần đơn, 30/12/2026 #1767), Ký bù (MucKyBu — đơn đã lưu
//   chưa ký), Tripod (MucTripod — máy tính bấm chụp). Mã của trang Tiếp nhận mở sẵn
//   mục Hồ sơ (?muc=ho_so), của trang Nhập đơn mục CCCD, ký.
// Ảnh CCCD / hồ sơ là dữ liệu cá nhân: không ghi log. CCCD, ký, Ký bù, Tripod không nhớ ảnh ở trình duyệt (ảnh xem lại chỉ là URL blob
// trong bộ nhớ của trang). Riêng ảnh mục Hồ sơ CHƯA GỬI ĐƯỢC (mất mạng) nằm trong IndexedDB của trình duyệt này tới khi gửi xong
// (28/11/2026, CN-7 — hang-doi-gui.ts): gắn Gmail người chụp, tối đa 24 giờ; xóa khi gửi xong, khi bấm Bỏ, khi người khác đăng nhập,
// khi Đăng xuất. IndexedDB không dùng được thì giữ trong bộ nhớ như cũ.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useToast } from '@nuxt/ui/composables'
import { LoiApi } from '../../api/client'
import { ganToast } from '../../api/thong-bao'
import { layPhien } from '../../api/trung-tam'
import { chuyenPhienCu, dangNhapMaGhep, napNguoiWeb, phienWeb, web } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { chu, ngonNgu } from '../../ngon-ngu'
import { DONG_CHO_3 } from '../../gioi-han'
import { batPhuVungAnToan, CAC_MUC, cacMucChup, KHOA_DIA_BAN_CHUP, KHOA_MUC_CHUP, maGhepTuUrl, type MucChup, mucTuUrl } from './chup'
import MucDon from './MucDon.vue'
import MucHoSo from './MucHoSo.vue'
import MucKyBu from './MucKyBu.vue'
import MucTripod from './MucTripod.vue'
import ChiInCccd from '../nhap_don/ChiInCccd.vue'

ganToast(useToast())
// logo tương đối theo <base href> như DangNhapWeb (viết qua biến để trình dịch không coi là import)
const LOGO = 'favicon.svg'

const doc = (k: string) => { try { return sessionStorage.getItem(k) } catch { return null } }
const ghi = (k: string, v: string) => { try { sessionStorage.setItem(k, v) } catch { /* trình duyệt chặn lưu */ } }

const tinhTrang = ref<'dang' | 'can_ma' | 'loi' | 'san'>('dang')
const loi = ref('')
const diaBan = ref<number | null>(null)
const muc = ref<MucChup>(mucTuUrl(location.search) ?? (doc(KHOA_MUC_CHUP) as MucChup | null) ?? 'don')
if (!CAC_MUC.some(m => m.value === muc.value)) muc.value = 'don'
watch(muc, m => ghi(KHOA_MUC_CHUP, m), { immediate: true })
const cacMuc = computed(() => cacMucChup())

let boPhuVungAnToan = () => {}
onBeforeUnmount(() => boPhuVungAnToan())
onMounted(async () => {
  boPhuVungAnToan = batPhuVungAnToan()
  document.title = chu('chup.tieu_de')
  const ma = maGhepTuUrl(location.search)
  if (ma) {
    history.replaceState(null, '', location.pathname)        // mã một lần: không để lại trên địa chỉ / lịch sử
    try {
      const db = await dangNhapMaGhep(ma)
      if (db !== null) ghi(KHOA_DIA_BAN_CHUP, String(db))
    } catch (e) {
      loi.value = e instanceof LoiApi && e.status === 401 ? chu('chup.ma_da_dung')
        : e instanceof LoiApi ? e.loi : chu('chup.khong_toi_may_chu')
      tinhTrang.value = 'loi'
      return
    }
  }
  if (!ma) {
    try {
      await chuyenPhienCu()                                  // chuỗi phiên giao diện cũ trong thẻ → cookie
    } catch (e) {
      loi.value = e instanceof LoiApi ? e.loi : chu('chup.khong_toi_may_chu')
      tinhTrang.value = 'loi'
      return
    }
  }
  diaBan.value = Number(doc(KHOA_DIA_BAN_CHUP)) || null
  napNguoiWeb()                                              // Gmail của phiên (F5 không qua mã): ảnh chờ gửi gắn theo người
  if (!phienWeb() || diaBan.value === null) {
    tinhTrang.value = 'can_ma'
    return
  }
  await layPhien(true)
  tinhTrang.value = 'san'
})
// hết phiên giữa chừng (hết hạn, thiết bị bị thu hồi): quét mã mới
watch(() => web.canDangNhap, het => { if (het) tinhTrang.value = 'can_ma' })
watch(ngonNgu, () => { document.title = chu('chup.tieu_de') })
</script>

<template>
  <div class="chup">
    <header class="chup__dau">
      <img :src="LOGO" alt="" class="size-6">
      <h1 class="text-base font-semibold">{{ chu('chup.tieu_de') }}</h1>
    </header>

    <div v-if="tinhTrang === 'dang'" class="flex flex-col gap-3">
      <USkeleton v-for="i in DONG_CHO_3" :key="i" class="h-24 w-full" />
    </div>
    <UEmpty v-else-if="tinhTrang === 'can_ma'" :icon="bieuTuong('smartphone')" :title="chu('chup.quet_ma')"
            :description="chu('chup.quet_ma_mo_ta')" variant="naked" class="min-h-[var(--gtdd-khung-trong-cao-toi-thieu)]" />
    <UEmpty v-else-if="tinhTrang === 'loi'" :icon="bieuTuong('error')" :title="chu('chup.khong_mo_duoc')" :description="loi" variant="naked"
            class="min-h-[var(--gtdd-khung-trong-cao-toi-thieu)]" />
    <template v-else-if="diaBan !== null">
      <UTabs v-model="muc" :items="cacMuc" :content="false" class="w-full" />
      <MucHoSo v-if="muc === 'ho_so'" :dia-ban="diaBan" />
      <MucDon v-else-if="muc === 'don'" :dia-ban="diaBan" />
      <!-- Chỉ in CCCD giữ sống bằng v-show để danh sách người không mất khi chuyển mục đi/về;
           chưa vào mục thì active=false nên chưa mở phiên người nào -->
      <ChiInCccd v-show="muc === 'chi_in'" :active="muc === 'chi_in'" :dia-ban-id="diaBan" :tripod="false"
                 don-form-id="" :muc-giay="[]" dien-thoai />
      <MucKyBu v-if="muc === 'ky_bu'" :dia-ban="diaBan" />
      <MucTripod v-else-if="muc === 'tripod'" :dia-ban="diaBan" />
    </template>
  </div>
</template>

<style scoped>
/* Đệm cộng vùng an toàn (trang bật viewport-fit=cover lúc mở — chup.ts batPhuVungAnToan): tai thỏ, góc bo, vạch Home không che đầu trang / nút cuối trang */
.chup { display: flex; flex-direction: column; gap: var(--gtdd-khoang-12); max-width: var(--gtdd-trang-chup-rong-toi-da); min-height: var(--gtdd-trang-chup-cao-toi-thieu); margin: var(--gtdd-khoang-0) auto;
  padding: calc(var(--gtdd-khoang-12) + env(safe-area-inset-top)) max(var(--gtdd-khoang-16), env(safe-area-inset-right)) calc(var(--gtdd-khoang-24) + env(safe-area-inset-bottom))
    max(var(--gtdd-khoang-16), env(safe-area-inset-left));
  background: var(--ui-bg); }
.chup__dau { display: flex; align-items: center; gap: var(--gtdd-khoang-8); }
:deep(button) { touch-action: manipulation; user-select: none; }
/* Ô nhập của trang điện thoại ≥ 16 px: nhỏ hơn thì iOS tự phóng to trang khi chạm vào ô (UInput / USelect cỡ lg là 14 px) */
:deep(input), :deep(select), :deep(textarea) { font-size: var(--gtdd-co-chu-16); }
</style>
