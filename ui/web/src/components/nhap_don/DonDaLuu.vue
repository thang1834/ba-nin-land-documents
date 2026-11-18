<script setup lang="ts">
// Cột "Theo ngày" của trang Nhập đơn (11/11/2026 — như trang Tiếp nhận): ô tìm (mã / họ tên, mọi ngày), các ngày có đơn đã Lưu vào hồ sơ
// kèm số đơn, đơn của ngày đang chọn (bấm → nạp vào form để sửa, bấm chuột phải → Xóa đơn, xóa sau khi hỏi lại), dòng tổng "n đơn · m thửa".
// 12/11/2026: hàng đơn gọn lại — họ tên + loại đơn viết tắt (Đất ở / NN / NNNT) cùng một hàng, tờ · thửa (đơn một thửa), số thửa khớp /
// không khớp; không ghi thôn, không ghi tổng số thửa của đơn nhiều thửa, không có dòng tiêu đề "Đơn đã lưu <ngày>" trên danh sách.
// Chiều 12/11/2026 (người dùng): rê chuột không hiện câu "bấm để nạp vào form…"; không ghi giờ lưu và dòng chưa ký / thiếu CCCD — đơn
// còn thiếu thì họ tên đổi màu, rê chuột vào hàng ra giờ lưu + điều còn thiếu (da-luu.cauReChuot).
// 12/11/2026: rê chuột vào hàng đơn ra cả họ tên đầy đủ (cột hẹp cắt họ tên dài); kéo khe ở mép phải cột để đổi độ rộng cột.
// Máy chủ: GET /api/nhap-don/da-luu, /da-luu/tim, /da-luu/in (In cả ngày), POST /da-luu/xoa (ui/api/routers/nhap_don.py). Thu gọn được (nhớ theo trình duyệt).
// Họ tên, mã, thôn là dữ liệu: chỉ hiện bằng {{ }}.
// 18/11/2026: dưới đơn của ngày là hồ sơ đơn của các phiên OCR đơn ddk_<thôn> (mọi thôn — HangHoSoDdk.vue, ho-so-ddk.ts): bấm → tải
// kết quả đọc đã đổi sang ô nhập (GET /api/nhap-don/ho-so-ddk/form) rồi phát `napHoSo`, trang nạp vào form như đơn mới; chuột phải: xem
// PDF đơn / CCCD (GET /api/nhap-don/ho-so-ddk/tep); hồ sơ không rõ ngày tới / tới trước 17.11 nằm ở mục "Trước 17.11".
// 18/11/2026: menu chuột phải của từng đơn thêm Xem PDF đơn / CCCD, Xuất Word (.docx), Xuất PDF (GET /api/nhap-don/da-luu/tep) — nút
// Xuất file trên hàng nút của trang đã bỏ.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { trangThai } from '../../api/trang-thai'
import { bieuTuong } from '../../bieu-tuong'
import {
  cauReChuot, conThieu, docRongCot, type DongDaLuu, ghiRongCot, kepRongCot, MUC_XEM_CCCD, MUC_XEM_PDF, MUC_XUAT_PDF, MUC_XUAT_WORD, nhanKhop,
  tieuDeXem, type XemPdf,
  nhanLoaiDon, nhanThua, RONG_COT_MAC_DINH, type TrangDaLuu,
} from './da-luu'
import DoiChieuChu from './DoiChieuChu.vue'
import HangHoSoDdk from './HangHoSoDdk.vue'
import { type FormHoSo, type HoSoDdk, nhanMucNgay } from './ho-so-ddk'
import { nhanNgay } from '../tiep_nhan/trung-tam'

defineProps<{ dangSua: string; hoSoMo?: string }>()
const phat = defineEmits<{ mo: [id: string]; daXoa: [id: string]; xem: [x: XemPdf]; napHoSo: [r: FormHoSo, id: string, goc: XemPdf] }>()

const moDoiChieu = ref(false)
const KHOA_THU = 'gtdd_nd_da_luu_thu'
const NUT_THU = 'Thu gọn cột đơn đã lưu'
const NUT_MO = 'Mở cột đơn đã lưu theo ngày'
const NUT_XOA = 'Xóa đơn'
const thu = ref((() => { try { return localStorage.getItem(KHOA_THU) === '1' } catch { return false } })())
function datThu(v: boolean) {
  thu.value = v
  try { localStorage.setItem(KHOA_THU, v ? '1' : '0') } catch { /* trình duyệt chặn lưu */ }
  window.dispatchEvent(new Event('resize'))               // khung form / xem trước tính lại bề rộng
}
// 12/11/2026: kéo khe ở mép phải cột để đổi độ rộng (họ tên dài bị cắt "…"), nhấp đúp về mặc định, nhớ theo trình duyệt — như cột của
// trang Tiếp nhận; giới hạn và đọc / ghi nhớ ở da-luu.ts. Khe giữ con trỏ (setPointerCapture): kéo qua khung xem trước (iframe) vẫn
// nhận pointermove. Cột thu gọn và cửa sổ hẹp không có khe.
const KEO_RONG = 'Kéo để đổi độ rộng cột; nhấp đúp về mặc định'
const rong = ref(docRongCot())
function keo(e: PointerEvent) {
  const khe = e.currentTarget as HTMLElement
  const tu = rong.value - e.clientX
  const di = (ev: PointerEvent) => { rong.value = kepRongCot(tu + ev.clientX) }
  const tha = () => {
    khe.removeEventListener('pointermove', di)
    khe.removeEventListener('pointerup', tha)
    khe.removeEventListener('pointercancel', tha)
    datRong(rong.value)
  }
  e.preventDefault()                                      // không bôi đen chữ khi kéo
  khe.setPointerCapture?.(e.pointerId)
  khe.addEventListener('pointermove', di)
  khe.addEventListener('pointerup', tha)
  khe.addEventListener('pointercancel', tha)
}
function datRong(px: number) {
  rong.value = ghiRongCot(px)
  window.dispatchEvent(new Event('resize'))               // như datThu
}

const d = ref<TrangDaLuu | null>(null)
const ngay = ref('')
const loi = ref('')
let lan = 0
async function nap() {
  const so = ++lan
  try {
    const r = await api.get<TrangDaLuu>('/api/nhap-don/da-luu', ngay.value ? { ngay: ngay.value } : undefined)
    if (so !== lan) return
    d.value = r
    ngay.value = r.ngay
    loi.value = ''
  } catch (e) {
    if (so !== lan) return
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') loi.value = e.loi
  }
}
defineExpose({ nap })
watch(() => trangThai.lanDoiNguCanh, () => { ngay.value = ''; tim.value = ''; void nap() })
const khiTieuDiem = () => { void nap() }
onMounted(() => { void nap(); window.addEventListener('focus', khiTieuDiem) })
onBeforeUnmount(() => window.removeEventListener('focus', khiTieuDiem))

const tim = ref('')
const ketQuaTim = ref<DongDaLuu[] | null>(null)
const ketQuaHoSo = ref<HoSoDdk[]>([])
let henTim: ReturnType<typeof setTimeout> | undefined
let lanTim = 0
watch(tim, v => {
  clearTimeout(henTim)
  henTim = setTimeout(async () => {
    const so = ++lanTim
    if (!v.trim()) { ketQuaTim.value = null; ketQuaHoSo.value = []; return }
    try {
      const r = await api.get<{ ds: DongDaLuu[]; ho_so: HoSoDdk[] }>('/api/nhap-don/da-luu/tim', { tu: v.trim() })
      if (so === lanTim) { ketQuaTim.value = r.ds; ketQuaHoSo.value = r.ho_so ?? [] }
    } catch { if (so === lanTim) { ketQuaTim.value = []; ketQuaHoSo.value = [] } }
  }, 200)
})
const hoSoHien = computed(() => (tim.value.trim() ? ketQuaHoSo.value : d.value?.ho_so ?? []))
const nhanNgayTim = (khoa: string) => nhanMucNgay({ ngay: khoa }, nhanNgay)
/** Xem một PDF (đơn / CCCD của đơn đã lưu hay hồ sơ phiên) ngay trong khung bên phải của trang (18/11/2026 — trước đó mở thẻ mới):
 *  trang tải bằng fetch (tuyến cần header ngữ cảnh) rồi hiện. */
function xemTep(tieu_de: string, duong: string, tham: Record<string, string>) {
  phat('xem', { tieu_de, lay: async () => (await api.getTho(duong, tham)).blob() })
}
const TEP_HO_SO = '/api/nhap-don/ho-so-ddk/tep'
const moHoSo = (h: HoSoDdk, loai: 'don' | 'cccd') => xemTep(tieuDeXem(h.ho_ten, h.ma, loai), TEP_HO_SO, { phien: h.phien, ma: h.ma, loai })
/** Bấm một hồ sơ OCR: kết quả đọc đã đổi sang ô nhập → trang nạp vào form như đơn mới; kèm bản quét gốc (đơn + CCCD — loai=ca) để
 *  khung bên phải hiện thay bản xem trước dựng từ form (18/11/2026). */
const napHoSo = useHanhDong(async (h: HoSoDdk) => {
  const tham = { phien: h.phien, ma: h.ma }
  phat('napHoSo', await api.get<FormHoSo>('/api/nhap-don/ho-so-ddk/form', tham), String(h.id),
    { tieu_de: tieuDeXem(h.ho_ten, h.ma, 'ca'), lay: async () => (await api.getTho(TEP_HO_SO, { ...tham, loai: 'ca' })).blob() })
})
const taiHoSo = (h: HoSoDdk) => taiVeTep(TEP_HO_SO, `${h.ma} - GCN.pdf`, { phien: h.phien, ma: h.ma, loai: 'don' })

function chonNgay(n: string) {
  ngay.value = n
  tim.value = ''
  void nap()
}

// Xóa: mục Xóa đơn của menu chuột phải trên hàng đơn → hỏi lại trong hộp thoại; xong nạp lại và báo trang (đơn đang sửa bị xóa → trang
// về Đơn mới)
const hoiXoa = ref<DongDaLuu | null>(null)
const TEP_DON = '/api/nhap-don/da-luu/tep'
const mucChuotPhai = (r: DongDaLuu) => [
  { label: MUC_XEM_PDF, icon: bieuTuong('picture_as_pdf'), onSelect: () => { xemTep(tieuDeXem(r.ho_ten, r.ma, 'don'), TEP_DON, { id: r.id, loai: 'don' }) } },
  ...(r.co_gt ? [{ label: MUC_XEM_CCCD, icon: bieuTuong('description'), onSelect: () => { xemTep(tieuDeXem(r.ho_ten, r.ma, 'cccd'), TEP_DON, { id: r.id, loai: 'cccd' }) } }] : []),
  { label: MUC_XUAT_WORD, icon: bieuTuong('description'), onSelect: () => { void taiVeTep(TEP_DON, 'Don_dang_ky.docx', { id: r.id, loai: 'word' }) } },
  { label: MUC_XUAT_PDF, icon: bieuTuong('tai'), onSelect: () => { void taiVeTep(TEP_DON, `${r.ma} - GCN.pdf`, { id: r.id, loai: 'don' }) } },
  { label: NUT_XOA, icon: bieuTuong('delete'), color: 'error' as const, onSelect: () => { hoiXoa.value = r } },
]
/** Tải một file của đơn / hồ sơ về máy (tên do máy chủ đặt); lỗi → thông báo. */
async function taiVeTep(url: string, ten: string, tham: Record<string, string>) {
  try { await api.taiFile(url, ten, tham) } catch (e) { thongBao(e instanceof LoiApi ? e.loi : 'Không tải được file.', 'error') }
}
const xoa = useHanhDong(async () => {
  const r = hoiXoa.value
  if (!r) return
  const kq = await api.post<{ ma: string; so_dong: number; tra_chu?: number; loi_chu?: string }>('/api/nhap-don/da-luu/xoa', { id: r.id })
  hoiXoa.value = null
  thongBao(`Đã xóa đơn ${kq.ma}` + (kq.so_dong ? ` — ${kq.so_dong} dòng báo cáo đặt Loại bỏ` : '')
    + (kq.tra_chu ? `; Thông tin chủ của ${kq.tra_chu} thửa trong danh sách phân loại trả về như trước` : ''), 'success')
  if (kq.loi_chu) thongBao(kq.loi_chu, 'warning', 10)
  phat('daXoa', r.id)
  if (tim.value.trim()) ketQuaTim.value = (ketQuaTim.value ?? []).filter(x => x.id !== r.id)
  await nap()
})

// 14/11/2026 — In cả ngày (người dùng: "in tất cả đơn", "in 2 mặt", "in đơn kèm cccd"): máy chủ ghép mọi đơn của ngày đang xem, mỗi đơn
// kèm trang CCCD, mỗi file bắt đầu ở tờ giấy mới (GET /da-luu/in). Tối 14/11/2026 (người dùng: "tôi ấn in mà sao nó không in"): bản
// đầu mở PDF ở thẻ mới rồi để người dùng tự bấm in — nay nạp PDF vào khung ẩn rồi mở thẳng hộp in của trình duyệt như nút In đơn
// (chọn in hai mặt ở hộp đó). Khung ẩn không in được (trình duyệt tắt trình xem PDF) thì tải file về để in bằng trình đọc PDF.
const NUT_IN_NGAY = 'In cả ngày'
const GOI_Y_IN_NGAY = 'In mọi đơn của ngày này, mỗi đơn kèm trang CCCD, ghép sẵn để in hai mặt'
const ID_KHUNG_IN = 'dl-khung-in-ngay'
function taiVe(url: string, ten: string) {
  const a = document.createElement('a')
  a.href = url
  a.download = ten
  a.click()
}
function moHopIn(url: string, ten: string) {
  document.getElementById(ID_KHUNG_IN)?.remove()          // lần bấm trước
  const k = document.createElement('iframe')
  k.id = ID_KHUNG_IN
  k.title = NUT_IN_NGAY
  k.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden'
  k.onload = () => {
    setTimeout(() => {                                      // trình xem PDF trong khung cần một nhịp sau load mới in được
      try {
        k.contentWindow!.focus()
        k.contentWindow!.print()
      } catch {
        taiVe(url, ten)
      }
    }, 300)
  }
  k.src = url
  document.body.appendChild(k)
}
const inNgay = useHanhDong(async () => {
  if (!d.value) return
  const r = await api.getTho('/api/nhap-don/da-luu/in', { ngay: d.value.ngay })
  const url = URL.createObjectURL(await r.blob())
  setTimeout(() => URL.revokeObjectURL(url), 600_000)
  moHopIn(url, `Don_${d.value.nhan_ngay}.pdf`)
  const thieu = Number(r.headers.get('X-GTDD-Thieu') || 0)
  if (thieu) thongBao(`${thieu} đơn không còn file đơn trong thư mục hồ sơ — không có trong bản in.`, 'warning', 10)
})
onBeforeUnmount(() => document.getElementById(ID_KHUNG_IN)?.remove())
</script>

<template>
  <div class="dl-cot" :class="{ thu }" :style="{ '--dl-rong': rong + 'px' }">
    <div v-if="thu" class="dl-ray">
      <UTooltip :text="NUT_MO">
        <UButton :icon="bieuTuong('mo_thanh_ben')" color="neutral" variant="ghost" size="sm" :aria-label="NUT_MO" @click="datThu(false)" />
      </UTooltip>
      <span v-if="d" class="dl-so" :title="`Hôm nay đã lưu ${d.cac_ngay.find(n => n.ngay === d!.hom_nay)?.so ?? 0} đơn`">{{ d.cac_ngay.find(n => n.ngay === d!.hom_nay)?.so ?? 0 }}</span>
    </div>
    <div v-else class="dl-trong">
      <div class="flex items-center gap-1">
        <UInput v-model="tim" :icon="bieuTuong('search')" placeholder="Tìm mã, họ tên" aria-label="Tìm đơn đã lưu theo mã hoặc họ tên"
                title="Tìm đơn đã lưu theo mã hoặc họ tên trên mọi ngày" class="min-w-0 flex-1" />
        <UTooltip :text="NUT_THU">
          <UButton :icon="bieuTuong('thu_thanh_ben')" color="neutral" variant="ghost" size="sm" :aria-label="NUT_THU" @click="datThu(true)" />
        </UTooltip>
      </div>
      <!-- 14/11/2026: bảng Đối chiếu chủ — thửa có Thông tin chủ (danh sách phân loại) khác họ tên trên đơn đã lưu -->
      <UButton label="Đối chiếu chủ" :icon="bieuTuong('compare_arrows')" color="neutral" variant="ghost" size="xs" class="self-start"
               title="Thửa có Thông tin chủ trong danh sách phân loại khác họ tên trên đơn đã lưu" @click="moDoiChieu = true" />
      <p v-if="loi" class="px-2 text-xs text-error">{{ loi }}</p>
      <template v-if="d">
        <p class="dl-muc">Theo ngày</p>
        <div class="dl-ngay-ds">
          <button v-for="n in d.cac_ngay" :key="n.ngay" type="button" class="dl-ngay" :class="{ chon: !tim.trim() && n.ngay === d.ngay }"
                  :title="`${n.so} đơn đã lưu / hồ sơ phiên OCR đơn`" @click="chonNgay(n.ngay)">
            <UIcon :name="bieuTuong('calendar_month')" /><strong>{{ n.nhan }}</strong><em>{{ n.so }}</em>
          </button>
        </div>
        <!-- 12/11/2026 (người dùng: "Đơn đã lưu 12.11.26 không cần hiển thị"): danh sách đơn đứng ngay dưới các ngày; chỉ lúc tìm mới có dòng tiêu đề -->
        <p v-if="tim.trim()" class="dl-muc">Kết quả tìm</p>
        <div class="dl-ds">
          <p v-if="tim.trim() && ketQuaTim && !ketQuaTim.length && !ketQuaHoSo.length" class="dl-trong-chu">Không có đơn nào có mã hoặc họ tên chứa “{{ tim.trim() }}”.</p>
          <p v-else-if="!tim.trim() && !d.ds.length && !hoSoHien.length" class="dl-trong-chu">{{ d.ngay === d.hom_nay ? 'Hôm nay chưa lưu đơn nào. Nhập đơn rồi bấm Lưu vào hồ sơ — đơn hiện ở đây để sửa, xóa hoặc chụp lại CCCD.' : 'Ngày này không còn đơn nào.' }}</p>
          <!-- Xóa đơn nằm ở menu chuột phải của hàng, không còn nút thùng rác cạnh từng đơn (12/11/2026, người dùng: "ấn chuột phải thì
               hiển thị option xoá, không hiển thị ở đây"); bàn phím: phím Menu / Shift + F10 khi đang ở hàng -->
          <UContextMenu v-for="r in (tim.trim() ? ketQuaTim ?? [] : d.ds)" :key="r.id" :items="mucChuotPhai(r)">
          <div class="dl-hang" :class="{ chon: r.id === dangSua }">
            <!-- rê chuột: họ tên đầy đủ + giờ lưu + điều còn thiếu (không còn câu "bấm để nạp vào form…"); đơn còn thiếu (chưa ký / thiếu CCCD) đổi màu họ tên -->
            <button type="button" class="dl-mo" :class="{ 'con-thieu': conThieu(r).length }" :title="cauReChuot(r) || undefined" @click="phat('mo', r.id)">
              <!-- loại đơn viết tắt (Đất ở / NN / NNNT) cuối hàng họ tên — 12/11/2026, người dùng: "hiển thị loại đơn nữa, có thể viết tắt"; không ghi thôn, giờ lưu -->
              <span class="dl-ten">
                <strong>{{ r.ho_ten || '(chưa có họ tên)' }}</strong>
                <template v-for="l in [nhanLoaiDon(r.mau)]" :key="'loai'"><small v-if="l" class="dl-loai" :title="`Loại đơn: ${l.day_du}`">{{ l.ngan }}</small></template>
              </span>
              <span v-if="nhanThua(r)">{{ nhanThua(r) }}</span>
              <template v-for="k in [nhanKhop(r)]" :key="'khop'">
                <small v-if="k" class="dl-khop" :title="k.cau">
                  <em v-if="k.co" :class="{ 'text-success': r.khop }">{{ k.co }}</em><template v-if="k.co && k.khong"> · </template><em v-if="k.khong" :class="{ 'text-error': r.khong_khop }">{{ k.khong }}</em>
                </small>
              </template>
              <!-- ngày (chỉ kết quả tìm có) và nhãn đã sửa: dòng dưới, có thì mới hiện -->
              <small v-if="r.nhan_ngay || r.da_sua">{{ [r.nhan_ngay, r.da_sua ? 'đã sửa' : ''].filter(Boolean).join(' · ') }}</small>
            </button>
          </div>
          </UContextMenu>
          <template v-if="hoSoHien.length">
            <p class="dl-muc">Hồ sơ phiên OCR đơn · {{ hoSoHien.length }}</p>
            <HangHoSoDdk v-for="h in hoSoHien" :key="h.id" :h="h" :nhan-ngay="tim.trim() ? nhanNgayTim(h.khoa) : undefined" :chon="hoSoMo === String(h.id)" @nap="napHoSo.chay(h)" @mo="l => moHoSo(h, l)" @tai="taiHoSo(h)" />
          </template>
        </div>
        <div class="dl-day">
          <template v-if="tim.trim()">{{ (ketQuaTim ?? []).length }} đơn{{ ketQuaHoSo.length ? ` · ${ketQuaHoSo.length} hồ sơ OCR` : '' }} trên mọi ngày</template>
          <template v-else>
            <span v-if="d.tong.don || !d.tong.ho_so">{{ d.tong.don }} đơn · {{ d.tong.thua }} thửa</span>
            <span v-if="d.tong.ho_so">{{ d.tong.ho_so }} hồ sơ OCR</span>
            <span v-if="d.tong.thieu_cccd" class="thieu" title="Đơn lưu chưa có ảnh CCCD — mở đơn, chụp / chọn file thẻ rồi Lưu vào hồ sơ">thiếu CCCD: {{ d.tong.thieu_cccd }}</span>
            <UTooltip v-if="d.ds.length" :text="GOI_Y_IN_NGAY">
              <UButton :label="NUT_IN_NGAY" :icon="bieuTuong('print')" color="neutral" variant="ghost" size="xs" :loading="inNgay.dang.value" @click="inNgay.chay()" />
            </UTooltip>
          </template>
        </div>
      </template>
    </div>

    <div v-if="!thu" class="dl-khe" :title="KEO_RONG" @pointerdown="keo" @dblclick="datRong(RONG_COT_MAC_DINH)" />

    <DoiChieuChu v-if="moDoiChieu" v-model:open="moDoiChieu" />

    <UModal :open="!!hoiXoa" title="Xóa đơn đã lưu" :ui="{ content: 'max-w-md' }" @update:open="v => { if (!v) hoiXoa = null }">
      <template #body>
        <div v-if="hoiXoa" class="flex flex-col gap-2 text-sm">
          <p>Xóa đơn của <b>{{ hoiXoa.ho_ten || '(chưa có họ tên)' }}</b> — <code>{{ hoiXoa.ma }}</code> (thôn {{ hoiXoa.thon }})?</p>
          <p class="text-xs text-[var(--gtdd-chu-phu)]">Hồ sơ rời khỏi thư mục đơn đã ký của thôn, dòng báo cáo của nó trong phiên đơn ĐKĐĐ đặt Loại bỏ. Không xóa hẳn: file cũ dời vào thư mục _cu_ của đơn trong sổ đơn đã lưu.</p>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton label="Thôi" color="neutral" variant="outline" class="flex-1 justify-center" @click="hoiXoa = null" />
          <UButton :label="NUT_XOA" color="error" class="flex-1 justify-center" :loading="xoa.dang.value" @click="xoa.chay()" />
        </div>
      </template>
    </UModal>
  </div>
</template>

<style scoped>
/* Cao theo khung form / xem trước bên cạnh (flex stretch): nội dung đặt tuyệt đối để danh sách dài cuộn bên trong, không đẩy cao cả hàng */
.dl-cot { position: relative; flex: 0 0 var(--dl-rong, 250px); min-width: 0; border: 1px solid var(--gtdd-vien); border-radius: 12px; }
.dl-cot.thu { flex-basis: 44px; }
/* khe kéo đổi độ rộng cột: nằm trong khoảng hở 12 px giữa cột và khung form (như .tn-khe của trang Tiếp nhận) */
.dl-khe { position: absolute; top: 0; bottom: 0; right: -12px; width: 10px; cursor: col-resize; touch-action: none; user-select: none; }
.dl-khe::after { content: ""; position: absolute; top: 50%; left: 3px; width: 4px; height: 44px; margin-top: -22px; border-radius: 2px; background: #d9d9d9; }
.dl-khe:hover::after { background: #0d0d0d; }
.dl-trong { position: absolute; inset: 0; display: flex; flex-direction: column; gap: 6px; padding: 10px 8px 0; overflow: hidden; }
.dl-ray { display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 8px 0; }
.dl-so { min-width: 22px; padding: 1px 6px; border-radius: 999px; background: #0d0d0d; color: #fff; font-size: 12px; text-align: center;
  font-variant-numeric: tabular-nums; }
.dl-muc { margin: 6px 0 0 8px; font-size: 12px; font-weight: 600; color: #8f8f8f; }
.dl-ngay-ds { display: flex; flex: 0 1 auto; flex-direction: column; gap: 2px; max-height: 30%; overflow-y: auto; }
.dl-ngay { display: flex; flex: none; align-items: center; gap: 8px; padding: 6px 10px; border-radius: 8px; font-size: 14px; text-align: left; }
.dl-ngay:hover { background: #f4f4f4; }
.dl-ngay strong { font-weight: 500; font-variant-numeric: tabular-nums; }
.dl-ngay em { margin-left: auto; font-style: normal; color: #8f8f8f; }
.dl-ngay.chon, .dl-ngay.chon:hover { background: #0d0d0d; color: #fff; }
.dl-ngay.chon em { color: #fff; }
.dl-ds { flex: 1 1 0; min-height: 0; overflow-y: auto; }
.dl-trong-chu { padding: 10px 8px; font-size: 13px; line-height: 1.4; color: var(--gtdd-chu-phu); }
.dl-hang { display: flex; border-radius: 8px; }
.dl-hang:hover { background: #f4f4f4; }
.dl-hang.chon { background: #ececec; }
.dl-mo { display: flex; flex: 1 1 0; min-width: 0; flex-direction: column; gap: 1px; padding: 7px 10px; text-align: left; font-size: 13px; }
.dl-mo strong, .dl-mo span, .dl-mo small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dl-mo strong { font-weight: 500; font-size: 14px; }
.dl-mo.con-thieu strong { color: #c2410c; }
.dl-mo span { color: #5d5d5d; font-variant-numeric: tabular-nums; }
.dl-mo .dl-ten { display: flex; align-items: baseline; gap: 8px; color: inherit; }
.dl-ten strong { flex: 1 1 0; min-width: 0; }
.dl-ten small { flex: none; }
.dl-ten .dl-loai { padding: 0 6px; border: 1px solid #d9d9d9; border-radius: 999px; font-size: 11px; color: #5d5d5d; }
.dl-mo small { font-size: 12px; color: #8f8f8f; }
.dl-khop em { font-style: normal; font-variant-numeric: tabular-nums; }
.thieu { color: #c2410c; }
.dl-day { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 2px 8px; min-height: 40px; padding: 4px 8px;
  border-top: 1px solid #ececec; font-size: 13px; }
@media (max-width: 859px) {
  .dl-cot { flex: none; height: 300px; }
  .dl-cot.thu { height: 44px; }
  .dl-khe { display: none; }
  .dl-ray { flex-direction: row; padding: 4px 8px; }
}
</style>
