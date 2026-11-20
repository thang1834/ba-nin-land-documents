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
// 18/11/2026: chỉ đơn làm ở trang này (sổ đơn) — hồ sơ phiên OCR đơn ddk_<thôn> chỉ hiện ở trang Rà soát OCR.
// 18/11/2026: menu chuột phải của từng đơn thêm Xem PDF đơn / CCCD, Xuất Word (.docx), Xuất PDF (GET /api/nhap-don/da-luu/tep) — nút
// Xuất file trên hàng nút của trang đã bỏ.
// 18/11/2026 (phím tắt): ↑ ↓ giữa ô tìm và các hàng đơn, Enter mở đơn (nút của hàng); `/` (không đang gõ trong ô) vào ô tìm — cột đang
// thu gọn thì mở ra (components/nhap_don/phim-cot-don.ts). Khai ở hộp Phím tắt nhóm "Đơn đã lưu".
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { usePhimCotDon } from './phim-cot-don'
import { thongBao } from '../../api/thong-bao'
import { trangThai } from '../../api/trang-thai'
import { bieuTuong } from '../../bieu-tuong'
import {
  cauReChuot, conThieu, type DongDaLuu, MUC_XEM_CCCD, MUC_XEM_PDF, MUC_XUAT_PDF, MUC_XUAT_WORD, nhanKhop,
  tieuDeXem, type XemPdf,
  nhanLoaiDon, nhanThua, type TrangDaLuu,
} from './da-luu'
import CotTheoNgay from '../chung/CotTheoNgay.vue'
import DoiChieuChu from './DoiChieuChu.vue'

defineProps<{ dangSua: string }>()
const phat = defineEmits<{ mo: [id: string]; daXoa: [id: string]; xem: [x: XemPdf] }>()

const moDoiChieu = ref(false)
const KHOA_THU = 'gtdd_nd_da_luu_thu'
const NUT_THU = 'Thu gọn cột đơn đã lưu'
const NUT_MO = 'Mở cột đơn đã lưu theo ngày'
const NUT_XOA = 'Xóa đơn'
// Khung cột (thu gọn, kéo khe đổi độ rộng — 12/11/2026, nhấp đúp về mặc định, nhớ theo trình duyệt; ô tìm; các ngày) dùng chung
// components/chung/CotTheoNgay.vue từ 20/11/2026.
const cot = ref<InstanceType<typeof CotTheoNgay> | null>(null)
const khung = computed(() => cot.value?.goc ?? null)
const { phimCot } = usePhimCotDon(khung, () => { if (cot.value?.thu) cot.value.datThu(false); return nextTick() })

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
let henTim: ReturnType<typeof setTimeout> | undefined
let lanTim = 0
watch(tim, v => {
  clearTimeout(henTim)
  henTim = setTimeout(async () => {
    const so = ++lanTim
    if (!v.trim()) { ketQuaTim.value = null; return }
    try {
      const ds = (await api.get<{ ds: DongDaLuu[] }>('/api/nhap-don/da-luu/tim', { tu: v.trim() })).ds
      if (so === lanTim) ketQuaTim.value = ds
    } catch { if (so === lanTim) ketQuaTim.value = [] }
  }, 200)
})
/** Xem một PDF (đơn / CCCD của đơn đã lưu) ngay trong khung bên phải của trang (18/11/2026 — trước đó mở thẻ mới):
 *  trang tải bằng fetch (tuyến cần header ngữ cảnh) rồi hiện. */
function xemTep(tieu_de: string, duong: string, tham: Record<string, string>) {
  phat('xem', { tieu_de, lay: async () => (await api.getTho(duong, tham)).blob() })
}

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
/** Tải một file của đơn về máy (tên do máy chủ đặt); lỗi → thông báo. */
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
  <CotTheoNgay ref="cot" v-model:tim="tim" :khoa-thu="KHOA_THU" :nut-thu="NUT_THU" :nut-mo="NUT_MO" nhan-tim="Tìm mã, họ tên"
               nhan-tim-day-du="Tìm đơn đã lưu theo mã hoặc họ tên" cau-tim="Tìm đơn đã lưu theo mã hoặc họ tên trên mọi ngày"
               :cac-ngay="d?.cac_ngay ?? null" :ngay-chon="d?.ngay" don-vi="đơn đã lưu"
               :so-ray="d ? d.cac_ngay.find(n => n.ngay === d!.hom_nay)?.so ?? 0 : null"
               :cau-ray="`Hôm nay đã lưu ${d?.cac_ngay.find(n => n.ngay === d!.hom_nay)?.so ?? 0} đơn`" @keydown="phimCot" @chon-ngay="chonNgay">
    <template #tren>
      <!-- 14/11/2026: bảng Đối chiếu chủ — thửa có Thông tin chủ (danh sách phân loại) khác họ tên trên đơn đã lưu -->
      <UButton label="Đối chiếu chủ" :icon="bieuTuong('compare_arrows')" color="neutral" variant="ghost" size="xs" class="self-start"
               title="Thửa có Thông tin chủ trong danh sách phân loại khác họ tên trên đơn đã lưu" @click="moDoiChieu = true" />
      <p v-if="loi" class="px-2 text-xs text-error">{{ loi }}</p>
    </template>
    <template v-if="d">
      <p v-if="tim.trim() && ketQuaTim && !ketQuaTim.length" class="dl-trong-chu">Không có đơn nào có mã hoặc họ tên chứa “{{ tim.trim() }}”.</p>
      <p v-else-if="!tim.trim() && !d.ds.length" class="dl-trong-chu">{{ d.ngay === d.hom_nay ? 'Hôm nay chưa lưu đơn nào. Nhập đơn rồi bấm Lưu vào hồ sơ — đơn hiện ở đây để sửa, xóa hoặc chụp lại CCCD.' : 'Ngày này không còn đơn nào.' }}</p>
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
    </template>
    <template #day>
      <template v-if="tim.trim()">{{ (ketQuaTim ?? []).length }} đơn trên mọi ngày</template>
      <template v-else-if="d">
        <span>{{ d.tong.don }} đơn · {{ d.tong.thua }} thửa</span>
        <span v-if="d.tong.thieu_cccd" class="thieu" title="Đơn lưu chưa có ảnh CCCD — mở đơn, chụp / chọn file thẻ rồi Lưu vào hồ sơ">thiếu CCCD: {{ d.tong.thieu_cccd }}</span>
        <UTooltip v-if="d.ds.length" :text="GOI_Y_IN_NGAY">
          <UButton :label="NUT_IN_NGAY" :icon="bieuTuong('print')" color="neutral" variant="ghost" size="xs" :loading="inNgay.dang.value" @click="inNgay.chay()" />
        </UTooltip>
      </template>
    </template>
    <template #sau>
      <DoiChieuChu v-if="moDoiChieu" v-model:open="moDoiChieu" />

      <UModal :open="!!hoiXoa" title="Xóa đơn đã lưu" :ui="{ content: 'max-w-md' }" @update:open="(v: boolean) => { if (!v) hoiXoa = null }">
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
    </template>
  </CotTheoNgay>
</template>
