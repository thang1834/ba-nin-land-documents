<script setup lang="ts">
// Tab Thông tin của trang Quản trị địa bàn (12/11/2026): ba khung sửa ngay trên mặt trang, mỗi khung một nút Lưu riêng —
//   Tên hiển thị: tên có dấu của tỉnh / thành phố và phường / xã (PUT /ten → dia_ban.json "ten"; đi theo thư mục địa bàn và bản đóng gói);
//   Mã xã: mã ĐVHC cấp xã 5 chữ số (PUT /ma-xa) — nội dung hộp Mã xã cũ (01 mục 4.3);
//   Danh sách đã làm: file BIEU 01 trong dau_vao/excel/ + sheet, chọn là đọc thử ngay (PUT /da-lam) — nội dung hộp Danh sách đã làm cũ
//   (01 mục 4.4): file đã chọn mà đọc lỗi → Lưu khóa; file đang khai không còn trong thư mục → cảnh báo.
// Mọi lệnh ghi qua cổng ngữ cảnh (tab khác đổi địa bàn → 409, không ghi); đang chạy việc → nút Lưu khóa (máy chủ cũng 423).
import { computed, onMounted, ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { datNguCanh, trangThai, type NguCanh } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import MarkdownNhe from '../chung/MarkdownNhe.vue'

const KHONG = '— không —'
const CHU_THICH_TEN = 'Tên có dấu hiện ở ô Địa bàn làm việc, tiêu đề tab trình duyệt, dòng ký của đơn và báo cáo. Lưu trong `dia_ban.json` của '
  + 'địa bàn nên máy nào cũng hiện như nhau. Thư mục dữ liệu không đổi tên.'
const CHU_THICH_MA_XA = 'Mã đơn vị hành chính cấp xã sau sáp nhập, đúng 5 chữ số (Cẩm Lý `07519`). Máy điền vào cột B *Mã ĐVHC cấp xã* của '
  + 'báo cáo BIEU 01 và dùng đặt mã hồ sơ `CHUACOGIAY_<mã xã>_<tờ>_<thửa>` cho đơn đăng ký chưa có GCN.'
const CHU_THICH_DA_LAM = 'Báo cáo BIEU 01 của những hồ sơ GCN **đã thu, đã nhập trước đây** (Biểu 1), đặt trong `dau_vao/excel/` của địa bàn. '
  + 'Hồ sơ có mã trong file này: Bước 4 không OCR, Bước 5 không xuất và không đánh dấu sổ, trang Rà soát báo. Chọn *— không —* để bỏ.'

interface DaLam { tep: string[]; file_chon: string; sheet: string; sheet_mac_dinh: string; canh_bao: string }

const emit = defineEmits<{ doi: [] }>()
const v = useViec()
const nc = computed(() => trangThai.nguCanh)
const dangChay = computed(() => !!(v.tt?.dang_chay ?? nc.value?.dang_chay))

// ---- tên hiển thị
const tenTinh = ref('')
const tenXa = ref('')
function napTen() {
  tenTinh.value = nc.value?.ten_tinh ?? ''
  tenXa.value = nc.value?.ten_xa ?? ''
}
const tenDoi = computed(() => tenTinh.value.trim() !== (nc.value?.ten_tinh ?? '') || tenXa.value.trim() !== (nc.value?.ten_xa ?? ''))
const luuTen = useHanhDong(async () => {
  datNguCanh(await api.put<NguCanh>('/api/quan-tri-dia-ban/ten', { tinh: tenTinh.value, xa: tenXa.value }), false)
  napTen()
  thongBao('Đã lưu tên hiển thị của địa bàn.', 'success')
  emit('doi')
})

// ---- mã xã
const maXa = ref('')
const maXaDaLuu = ref('')
const ma = computed(() => maXa.value.trim())
const loiMaXa = computed(() => (ma.value && !/^\d{5}$/.test(ma.value)
  ? `Mã xã "${ma.value}" không đúng: cần đúng 5 chữ số theo danh mục đơn vị hành chính cấp xã (ví dụ 07519)` : ''))
const luuMaXa = useHanhDong(async () => {
  await api.put('/api/quan-tri-dia-ban/ma-xa', { ma_xa: ma.value })
  maXaDaLuu.value = ma.value
  thongBao('Đã lưu mã xã.', 'success')
  emit('doi')
})

// ---- danh sách đã làm
const d = ref<DaLam | null>(null)
const file = ref(KHONG)
const sheet = ref('')
const daLuu = ref({ file: KHONG, sheet: '' })
const docThu = ref<{ cau: string } | null>(null)
const loiDoc = ref('')
const dangDoc = ref(false)
let lan = 0
let hen: ReturnType<typeof setTimeout> | null = null

async function napDaLam() {
  d.value = null
  loiDoc.value = ''
  try {
    d.value = await api.get<DaLam>('/api/quan-tri-dia-ban/da-lam')
    file.value = d.value.file_chon || KHONG
    sheet.value = d.value.sheet
    daLuu.value = { file: file.value, sheet: sheet.value }
  } catch (e) {
    loiDoc.value = e instanceof LoiApi ? e.loi : 'Không đọc được khai báo danh sách đã làm.'
  }
}
watch([file, sheet], () => {
  docThu.value = null
  loiDoc.value = ''
  if (hen) clearTimeout(hen)
  if (file.value === KHONG || !d.value) return
  hen = setTimeout(async () => {
    const so = ++lan
    dangDoc.value = true
    try {
      const r = await api.post<{ cau: string }>('/api/quan-tri-dia-ban/da-lam/doc-thu', { file: file.value, sheet: sheet.value })
      if (so === lan) docThu.value = r
    } catch (e) {
      if (so === lan) loiDoc.value = e instanceof LoiApi ? e.loi : 'Không đọc được file.'
    } finally {
      if (so === lan) dangDoc.value = false
    }
  }, 300)
})
const luaChon = computed(() => [KHONG, ...(d.value?.tep ?? [])])
const daLamDoi = computed(() => file.value !== daLuu.value.file || (file.value !== KHONG && sheet.value !== daLuu.value.sheet))
const khoaLuuDaLam = computed(() => !d.value || dangChay.value || !daLamDoi.value || (file.value !== KHONG && (!docThu.value || dangDoc.value)))
const luuDaLam = useHanhDong(async () => {
  await api.put('/api/quan-tri-dia-ban/da-lam', { file: file.value === KHONG ? null : file.value, sheet: sheet.value })
  thongBao(file.value === KHONG ? 'Đã bỏ khai báo danh sách đã làm.' : 'Đã lưu danh sách đã làm.', 'success')
  await napDaLam()
  emit('doi')
})

async function nap() {
  napTen()
  maXa.value = maXaDaLuu.value = ''
  try {
    maXa.value = maXaDaLuu.value = (await api.get<{ ma_xa: string }>('/api/quan-tri-dia-ban/khai-bao')).ma_xa
  } catch { /* chưa đọc được: ô trống */ }
  await napDaLam()
}
onMounted(nap)
</script>

<template>
  <div class="grid grid-cols-1 items-start gap-4 pt-3 xl:grid-cols-3">
    <section class="gtdd-qt-khung">
      <h3 class="font-semibold">Tên hiển thị</h3>
      <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="CHU_THICH_TEN" /></p>
      <UFormField label="Tỉnh / thành phố"><UInput v-model="tenTinh" class="w-full" /></UFormField>
      <UFormField label="Phường / xã"><UInput v-model="tenXa" class="w-full" /></UFormField>
      <div class="flex gap-2">
        <UButton label="Lưu tên" color="primary" size="sm" :disabled="dangChay || !tenDoi || !tenTinh.trim() || !tenXa.trim()"
                 :loading="luuTen.dang.value" @click="luuTen.chay()" />
        <UButton v-if="tenDoi" label="Hoàn tác" color="neutral" variant="outline" size="sm" @click="napTen" />
      </div>
    </section>

    <section class="gtdd-qt-khung">
      <h3 class="font-semibold">Mã xã</h3>
      <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="CHU_THICH_MA_XA" /></p>
      <UFormField label="Mã xã"><UInput v-model="maXa" :maxlength="5" placeholder="chưa khai" class="w-full" /></UFormField>
      <UAlert v-if="loiMaXa" color="error" variant="subtle" :description="loiMaXa" />
      <div class="flex gap-2">
        <UButton label="Lưu mã xã" color="primary" size="sm" :disabled="dangChay || !ma || !!loiMaXa || ma === maXaDaLuu"
                 :loading="luuMaXa.dang.value" @click="luuMaXa.chay()" />
        <UButton v-if="maXa !== maXaDaLuu" label="Hoàn tác" color="neutral" variant="outline" size="sm" @click="maXa = maXaDaLuu" />
      </div>
    </section>

    <section class="gtdd-qt-khung">
      <h3 class="font-semibold">Danh sách đã làm</h3>
      <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="CHU_THICH_DA_LAM" /></p>
      <UAlert v-if="d?.canh_bao" color="warning" variant="subtle" :description="d.canh_bao" />
      <UFormField label="File đã làm (trong dau_vao/excel/)"><USelect v-model="file" :items="luaChon" :disabled="!d" class="w-full" /></UFormField>
      <UFormField label="Sheet"><UInput v-model="sheet" :placeholder="d?.sheet_mac_dinh" :disabled="!d" class="w-full" /></UFormField>
      <p v-if="dangDoc" class="text-sm text-[var(--gtdd-chu-phu)]">Đang đọc thử file…</p>
      <p v-else-if="docThu" class="text-sm text-[var(--gtdd-chu-phu)]">{{ docThu.cau }}</p>
      <UAlert v-if="loiDoc" color="error" variant="subtle" :description="loiDoc" />
      <div class="flex gap-2">
        <UButton label="Lưu danh sách đã làm" color="primary" size="sm" :disabled="khoaLuuDaLam" :loading="luuDaLam.dang.value"
                 @click="luuDaLam.chay()" />
        <UButton v-if="daLamDoi" label="Hoàn tác" color="neutral" variant="outline" size="sm" @click="napDaLam" />
      </div>
    </section>
  </div>
</template>
