<script setup lang="ts">
// Trang Chạy bước Excel (máy chủ trung tâm): Bước 1 (phân loại / tách theo thôn / thôn cũ) chạy NGAY TRÊN MÁY CHỦ (18/11/2026 —
// người dùng: "chạy bước 1 này giữ nguyên như đang có local đi chứ không có máy thợ gì hết"; trước đó xếp cho máy thợ): bấm ▶ Chạy Bước 1
// là máy làm việc của máy chủ nhận ngay (trung_tam/buoc_1.py), khung đang chạy + Log tự cập nhật + ⏹ Dừng hiện dưới nút như khối việc
// của trang trên máy (ViecDangChay.vue). File Excel TDP tải lên
// cây tệp của địa bàn trên máy chủ (dau_vao/excel/); kết quả nằm ở dot/<mã phiên>/phan_loai/ trên máy chủ, tải về ở bảng Kết quả. Bước 1
// phân loại xong thì máy chủ ghi số Bước 1 của địa bàn (trang Tiến độ, Bản đồ) và tự chạy Bước 2 (thêm thửa vào sổ theo dõi —
// docs/may-chu-trung-tam.md mục 5n, 5h); việc đó hiện cùng bảng việc.
// 17/11/2026 — ngang với trang trên máy (chay_buoc/ChayBuoc.vue + FormExcel.vue): câu cảnh báo trước khi chạy (đã có kết quả Bước 1 sẽ bị
// ghi đè…) do máy chủ dựng (POST …/buoc-1/kiem), hộp hỏi khi tải file Excel trùng tên, khung kết quả lần chạy gần nhất.
// 22/11/2026 — không còn ô Mã phiên đang làm / Mã phiên mới / Tổ dân phố của phiên: phiên và TDP do máy chủ tự chọn (ngu-canh →
// danh_sach, trung_tam/may_tho.danh_sach_buoc_1); địa bàn có danh sách phân loại của nhiều tổ thì hiện một ô Tổ dân phố.
// 28/11/2026 (CN-4): nút Thêm tổ dân phố (chế độ Phân loại) — ô Tổ dân phố mới + Mã phiên gửi đúng tdp / dot của Bước 1 (= --tdp / --dot).
// 17/11/2026 — ô Tổng hợp thửa đã xử lý đang chọn một file Excel: nút "Lưu làm danh sách đã làm của địa bàn" (hộp xác nhận) lưu file đó
// thành danh sách đã làm của địa bàn trên máy chủ (PUT …/da-lam) — như "chọn là lưu" của trang trên máy (FormExcel.vue), nhưng phải bấm
// xác nhận vì danh sách trên máy chủ dùng chung cho mọi người; trước đó chỉ quản trị viên đưa lên được bằng lệnh đẩy.
// 28/11/2026 (người dùng: "bỏ phần kiểm tra này đi, nó không còn cần thiết" + "Bước 1 — Gộp, lọc, phân loại thì improve UI/UX phần này"):
// bỏ Bước 0 — Kiểm tra và thanh bước (trang chỉ còn một bước; tuyến POST …/buoc-0 của máy chủ giữ cho dòng lệnh / máy thợ). Một khung
// Bước 1 theo thứ tự làm việc: Chế độ (thẻ ngay dưới tiêu đề) → File đầu vào (nút Tải Excel TDP lên mở khung kéo thả; mở sẵn khi máy chủ
// chưa có file) → Lọc theo chủ (chế độ tách) → thông báo gom một hộp (lỗi đỏ / cảnh báo vàng dạng danh sách) → ▶ Chạy kèm lý do khóa
// ngắn → kết quả lần chạy, bảng Kết quả Bước 1 (nhóm + tên file, không đường dẫn), bảng việc, khối Log cuối trang.
// 21/11/2026 — nút "Mở danh sách phân loại" cạnh ▶ Chạy (Bước 1, đã có PHAN_LOAI_DAT.xlsx): mở bản Google Sheet.
// Cùng ngày (người dùng: "khi quy chủ trên bản đồ thì cũng ghi vào danh sách phân loại"): Sheet là file Bước 1 PHỦ quy chủ, tự cập nhật
// 5 phút một lần (trung_tam/phan_loai_sheet.py); nút Chia sẻ (hộp so_theo_doi/ChiaSeSheet.vue); Tải về file đó cũng là bản phủ.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { CAO_LOG_VIEC } from '../../kich-thuoc'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { capXaDangChon } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { chu, dinhDangSo } from '../../ngon-ngu'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { chuThon, chuThonNho } from '../chung/cap-don-vi'
import ConfirmPopover from '../chung/ConfirmPopover.vue'
import LogView from '../chung/LogView.vue'
import NhanTrangThai from '../chung/NhanTrangThai.vue'
import OTruong from '../chung/OTruong.vue'
import { nhanCanhBaoBuoc1, nhanLoiBuoc1 } from './nhan-may-tho'
import { useNhatKyViec } from './nhat-ky-viec'
import { chonDanhSach, dotGoiY, loiTdpMoi, NONE } from '../chay_buoc/trang-thai'
import { gioMay } from '../ra_soat_ocr/bao-cao-tt'
import KetQuaBuoc1 from './KetQuaBuoc1.vue'
import { cauLuuDaLam, dsTep, duongPhanLoai, excelTrungTen, kiemBuoc1, chiaSePhanLoai, luuDaLam, luuVe, moTa, nguCanhBuoc1, NHAN_KIEU_BUOC_1, nhomKetQuaBuoc1, sheetPhanLoai, taiLenExcel, taiTep,
  luuNhatKy, THU_MUC_EXCEL, viecBuoc1DangChay, viecBuoc1GanNhat, xepBuoc1, type KiemBuoc1, type NguCanhBuoc1, type TepCay, type ThamSoBuoc1, type ViecTho } from './may-tho'
import ViecDangChay from './ViecDangChay.vue'
import ViecMayTho from './ViecMayTho.vue'
import ChiaSeSheet from '../so_theo_doi/ChiaSeSheet.vue'
import { TRE_NAP_MS } from '../../thoi-gian'

const props = defineProps<{ diaBanId: number }>()

const DIA_BAN = '(danh sách đã làm của địa bàn)'
const LOC_CHU = computed(() => [{ value: 'tat_ca', label: chu('b1tt.loc_tat_ca') }, { value: 'co_chu', label: chu('b1tt.loc_co_chu') },
  { value: 'can_quy_chu', label: chu('b1tt.loc_can_quy') }])
const CHE_DO = computed(() => Object.entries(NHAN_KIEU_BUOC_1).map(([value, khoa]) => ({ value, label: chu(khoa) })))
// chữ thôn theo cấp địa bàn ('thôn' / 'TDP', 27/11/2026); tên chế độ Tách theo thôn giữ nguyên
const tn = computed(() => chuThonNho(capXaDangChon()))
const HELP_CHE_DO = computed(() => chu('b1tt.giup_che_do', { cap: tn.value }))
const HELP_CU = computed(() => chu('b1tt.giup_cu'))
const HELP_DA_XU_LY = computed(() => chu('b1tt.giup_da_xu_ly'))
const NUT_LUU_DA_LAM = computed(() => chu('b1tt.nut_luu_da_lam'))
const NUT_TAI_LEN = computed(() => chu('b1tt.nut_tai_len'))
const HELP_LOC_CHU = computed(() => chu('b1tt.giup_loc_chu'))

const excel = ref<TepCay[]>([])
const ketQua = ref<TepCay[]>([])
const nc = ref<NguCanhBuoc1 | null>(null)
const kiem = ref<KiemBuoc1 | null>(null)
const dangTai = ref(true)
const loi = ref('')
const lanNap = ref(0)
const ts = ref({ kieu: 'phan_loai', moi: '', cu: NONE, da_xu_ly: NONE, da_xu_ly_sheet: 'BIEU 01', loc_chu: 'tat_ca' })
const tdpTheo = ref('')                              // ô Tổ dân phố (chỉ khi có danh sách của nhiều tổ; '' = chưa chọn)
let tdpCuaTep: string | null = null                  // file TDP mới mà ô Tổ dân phố đang theo (đổi file → theo tên file mới)
let daDatDaLam = false                               // ô Tổng hợp thửa đã xử lý đã nhận mặc định của địa bàn (một lần)

const danhSach = computed(() => chonDanhSach(nc.value?.danh_sach, tdpTheo.value))
const nhieuTdp = computed(() => (nc.value?.danh_sach.length ?? 0) > 1)
const tdpChon = computed({ get: () => danhSach.value?.tdp, set: (x: string | undefined) => { tdpTheo.value = x ?? '' } })
// 28/11/2026 (CN-4): danh sách phân loại của một tổ dân phố mới ngay trên trang (trước: dòng lệnh --dot <mã khác> --tdp "<tên tổ>") —
// nút Thêm tổ dân phố mở hai ô Tổ dân phố mới (--tdp) và Mã phiên (--dot, tự gợi ý theo tên tổ tới khi người dùng sửa).
const tdpMoi = ref<{ ten: string; dot: string } | null>(null)
let dotTuSua = false
watch(() => tdpMoi.value?.ten, (ten) => { if (tdpMoi.value && !dotTuSua) tdpMoi.value.dot = dotGoiY(ten ?? '') })
const dotMoi = computed({ get: () => tdpMoi.value?.dot ?? '', set: (x: string) => { if (tdpMoi.value) { tdpMoi.value.dot = x; dotTuSua = true } } })
function moTdpMoi() {
  dotTuSua = false
  tdpMoi.value = { ten: '', dot: '' }
}
watch(() => ts.value.kieu, (k) => { if (k !== 'phan_loai') tdpMoi.value = null })     // hai chế độ tách làm trên danh sách đã có
const dot = computed(() => (tdpMoi.value ? tdpMoi.value.dot.trim() : danhSach.value?.phien ?? ''))
const phanLoai = computed(() => ts.value.kieu === 'phan_loai')
const tenFile = (d: string) => d.slice(THU_MUC_EXCEL.length)
const luaChonExcel = computed(() => excel.value.map(t => ({ label: tenFile(t.duong), value: t.duong })))
const luaChonCu = computed(() => [{ label: chu('b1tt.khong_chon'), value: NONE }, ...luaChonExcel.value])
const daLam = computed(() => nc.value?.da_lam)
const luaChonDaXuLy = computed(() => [{ label: chu('b1tt.khong_chon'), value: NONE },
  ...(daLam.value?.co ? [{ label: chu('b1tt.ds_da_lam_ten', { ten: daLam.value.ten }), value: DIA_BAN }] : []), ...luaChonExcel.value])
const ketQuaPhien = computed(() => ketQua.value.filter(t => t.duong.startsWith(`dot/${dot.value}/`)))

function thamSo(): ThamSoBuoc1 {
  const t = ts.value
  return { kieu: t.kieu, dot: dot.value, moi: t.moi, cu: t.cu === NONE ? '' : t.cu, da_xu_ly: t.da_xu_ly === NONE || t.da_xu_ly === DIA_BAN ? '' : t.da_xu_ly,
    da_xu_ly_sheet: t.da_xu_ly_sheet || 'BIEU 01', tdp: tdpMoi.value ? tdpMoi.value.ten.trim() : danhSach.value?.tdp ?? '', loc_chu: t.loc_chu,
    da_lam_dia_ban: t.da_xu_ly === DIA_BAN }
}

// ---------------------------------------------------------------- đọc máy chủ
let soNc = 0
async function napNguCanh() {
  const n = ++soNc
  const moi = ts.value.moi
  try {
    const r = await nguCanhBuoc1(props.diaBanId, moi)
    if (n !== soNc) return
    nc.value = r
    if (!daDatDaLam) {
      daDatDaLam = true
      if (r.da_lam.co) ts.value.da_xu_ly = DIA_BAN
    }
    if (tdpCuaTep !== moi || !tdpTheo.value) {      // đổi file (hay chưa chọn) → theo tên file, không giữ tổ của file trước
      tdpCuaTep = moi
      tdpTheo.value = r.tdp_theo_file
    }
  } catch (e) {
    if (n === soNc) loi.value = e instanceof LoiApi ? e.loi : chu('b1tt.loi_doc_ds')
  }
}
async function nap() {
  dangTai.value = true
  try {
    const [e, k] = await Promise.all([dsTep(props.diaBanId, THU_MUC_EXCEL), dsTep(props.diaBanId, 'dot/')])
    excel.value = e
    ketQua.value = k
    loi.value = ''
    // ô bắt buộc: file đã mất / chưa chọn → file đầu; ô tùy chọn: file đã mất → — không —
    const co = new Set(e.map(t => t.duong))
    if (!co.has(ts.value.moi)) ts.value.moi = e[0]?.duong ?? ''
    if (ts.value.cu !== NONE && !co.has(ts.value.cu)) ts.value.cu = NONE
    if (![NONE, DIA_BAN].includes(ts.value.da_xu_ly) && !co.has(ts.value.da_xu_ly)) ts.value.da_xu_ly = NONE
    await napNguCanh()
  } catch (er) {
    loi.value = er instanceof LoiApi ? er.loi : chu('b1tt.loi_doc_tep')
  } finally {
    dangTai.value = false
  }
}
void nap()
let henNc: ReturnType<typeof setTimeout> | null = null
watch(() => ts.value.moi, () => {
  if (henNc) clearTimeout(henNc)
  henNc = setTimeout(() => { void napNguCanh() }, TRE_NAP_MS)
})

// ---------------------------------------------------------------- kiểm lựa chọn (máy chủ dựng câu lỗi / cảnh báo)
const canhBaoChay = ref('')
let henKiem: ReturnType<typeof setTimeout> | null = null
let soKiem = 0
async function kiemLai() {
  const n = ++soKiem
  if ((tdpMoi.value ? !!loiTdpMoi(tdpMoi.value, nc.value?.danh_sach ?? []) : !danhSach.value) || (phanLoai.value && !ts.value.moi)) {
    kiem.value = null
    return
  }
  try {
    const k = await kiemBuoc1(props.diaBanId, thamSo())
    if (n === soKiem) kiem.value = k
  } catch {
    if (n === soKiem) kiem.value = null             // lỗi tạm: nút vẫn bấm được, máy chủ kiểm lại lúc xếp
  }
}
watch(() => [JSON.stringify(thamSo()), lanNap.value, ketQua.value.length], () => {
  canhBaoChay.value = ''
  if (henKiem) clearTimeout(henKiem)
  henKiem = setTimeout(() => { void kiemLai() }, TRE_NAP_MS)
}, { immediate: true })
onBeforeUnmount(() => {
  soNc++
  soKiem++
  if (henNc) clearTimeout(henNc)
  if (henKiem) clearTimeout(henKiem)
})

// ---------------------------------------------------------------- tải Excel lên (trùng tên: hỏi trước khi thay)
const tepChon = ref<File[] | null>(null)
const choHoi = ref<File[]>([])
const trungTen = computed(() => excelTrungTen(choHoi.value, excel.value))
const chuaCo = computed(() => choHoi.value.filter(f => !trungTen.value.includes(f.name.trim())))
const moHoi = computed({ get: () => !!choHoi.value.length, set: (x: boolean) => { if (!x) choHoi.value = [] } })
const NUT_CHI_MOI = computed(() => chu('b1tt.nut_chi_moi'))
const taiLen = useHanhDong(async (ds: File[]) => {
  choHoi.value = []
  if (!ds.length) return
  for (const f of ds) await taiLenExcel(props.diaBanId, f)
  thongBao(chu('b1tt.da_tai_len', { n: ds.length }), 'success')
  await nap()
})
watch(tepChon, (ds) => {
  if (!ds?.length) return
  const chon = [...ds]
  tepChon.value = null
  if (excelTrungTen(chon, excel.value).length) choHoi.value = chon
  else void taiLen.chay(chon)
})

// ---------------------------------------------------------------- lưu file đang chọn làm danh sách đã làm của địa bàn
const laTepDaXuLy = computed(() => ![NONE, DIA_BAN].includes(ts.value.da_xu_ly))
const loiDaLam = ref('')
watch(() => [ts.value.da_xu_ly, ts.value.da_xu_ly_sheet], () => { loiDaLam.value = '' })
async function luuDanhSachDaLam() {
  const tep = ts.value.da_xu_ly
  loiDaLam.value = ''
  try {
    const r = await luuDaLam(props.diaBanId, tep, ts.value.da_xu_ly_sheet)
    thongBao(chu('b1tt.da_luu_da_lam', { ten: r.ten, so_ma: dinhDangSo(r.so_ma), so_thua: dinhDangSo(r.so_thua) }), 'success')
    await napNguCanh()
    if (ts.value.da_xu_ly === tep && nc.value?.da_lam.co) ts.value.da_xu_ly = DIA_BAN
  } catch (e) {
    loiDaLam.value = e instanceof LoiApi ? e.loi : chu('b1tt.loi_luu_da_lam')
  }
}

// ---------------------------------------------------------------- xếp việc
const lyDoChuaCo = computed(() => (tdpMoi.value ? loiTdpMoi(tdpMoi.value, nc.value?.danh_sach ?? [])
  : danhSach.value ? '' : nhieuTdp.value ? chu('b1tt.chua_chon_tdp') : chu('b1tt.dang_doc_ds')))
const lyDoKhoa = computed(() => {
  if (lyDoChuaCo.value) return lyDoChuaCo.value
  if (phanLoai.value && !ts.value.moi) return excel.value.length ? chu('b1tt.chon_file_moi') : chu('b1tt.tai_len_truoc')
  if (taiLen.dang.value) return chu('b1tt.khoa_dang_tai')
  if (dangChay.value) return chu('b1tt.khoa_dang_chay')
  return nhanLoiBuoc1(kiem.value?.loi)
})
const xep = useHanhDong(async () => {
  const daThay = kiem.value?.ghi_de ? dot.value : ''
  try {
    const r = await xepBuoc1(props.diaBanId, thamSo(), daThay)
    canhBaoChay.value = ''
    thongBao(chu(r.daCo ? 'b1tt.da_co_chay' : 'b1tt.bat_dau_chay', { ten: moTa(r.viec) }), r.daCo ? 'info' : 'success')
    if (tdpMoi.value) {                              // tổ mới: chạy xong thì ô Tổ dân phố có tổ này — chọn sẵn nó
      tdpTheo.value = tdpMoi.value.ten.trim()
      tdpMoi.value = null
    }
    dangChay.value = r.viec
    lanNap.value++
  } catch (e) {
    if (e instanceof LoiApi && e.ma === 'ghi_de_buoc1') {             // người khác vừa chạy Bước 1 — chưa xếp, hiện cảnh báo
      canhBaoChay.value = e.loi
      kiem.value = { loi: '', truong: '', canh_bao: (e.than.canh_bao as string[] | undefined) ?? kiem.value?.canh_bao ?? [], ghi_de: true }
      return
    }
    throw e
  }
}, { imLang: false })

// ---------------------------------------------------------------- đang chạy / kết quả (đọc từ bảng việc, hỏi lại mỗi 3 giây khi có việc mở)
const viecKq = ref<ViecTho | null>(null)
const dangChay = ref<ViecTho | null>(null)
function docViec(ds: ViecTho[]) {
  viecKq.value = viecBuoc1GanNhat(ds)
  dangChay.value = viecBuoc1DangChay(ds)
}
const dangTaiVe = ref('')
const taiVe = useHanhDong(async (t: TepCay) => {
  dangTaiVe.value = t.duong
  try {
    luuVe(await taiTep(props.diaBanId, t.duong, t.duong === duongPhanLoai(dot.value)), t.duong.split('/').pop()!)
  } finally {
    dangTaiVe.value = ''
  }
})
// không hiện đường dẫn: nhóm (thư mục con) + tên file; lọc theo nhóm ở thanh công cụ của bảng
const COT_KQ = computed<Cot<TepCay>[]>(() => [
  { khoa: 'nhom', nhan: chu('b1tt.cot_nhom'), loc: 'chon', giaTri: t => nhomKetQuaBuoc1(t.duong, dot.value).nhom },
  { khoa: 'duong', nhan: chu('b1tt.cot_file'), giaTri: t => nhomKetQuaBuoc1(t.duong, dot.value).ten, lop: 'whitespace-normal' },
  { khoa: 'co', nhan: chu('b1tt.cot_co'), so: true, giaTri: t => Math.ceil(t.co / 1024) },
  { khoa: 'sua_luc', nhan: chu('b1tt.cot_cap_nhat'), giaTri: t => gioMay(t.sua_luc) },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
])
// nút Mở danh sách phân loại (21/11/2026): PHAN_LOAI_DAT.xlsx đang có mở trên Google Sheets (trung_tam/phan_loai_sheet.py)
const coPhanLoai = computed(() => ketQua.value.some(t => t.duong === duongPhanLoai(dot.value)))
const moPhanLoai = useHanhDong(async () => {
  const tab = window.open('', '_blank')                  // mở thẻ ngay lúc bấm (sau await trình duyệt chặn cửa sổ bật lên)
  try {
    const { url } = await sheetPhanLoai(props.diaBanId, dot.value)
    if (tab) tab.location.href = url
    else window.open(url, '_blank', 'noopener')
  } catch (e) {
    tab?.close()
    throw e
  }
})
const hopChiaSe = ref(false)
const MO_TA_CHIA_SE = computed(() => chu('b1tt.mo_ta_chia_se'))
function sauViec(v: ViecTho) {
  if (v.loai !== 'buoc_1') return                    // Bước 2 ghi vào sổ theo dõi trong CSDL, không đổi file kết quả Bước 1
  void nap()
}

// ---------------------------------------------------------------- nhãn trạng thái + thông báo của khung
// màu / biểu tượng / chữ như tien_trinh.STAGE_STATUS_STYLES của trang trên máy
const ttBuoc1 = computed(() => (dangChay.value ? { mau: 'orange', bieu_tuong: 'timelapse', chu: chu('b1tt.tt_dang_chay') }
  : danhSach.value?.co ? { mau: 'green', bieu_tuong: 'check_circle', chu: chu('b1tt.tt_da_co') }
    : { mau: 'gray', bieu_tuong: 'radio_button_unchecked', chu: chu('b1tt.tt_chua') }))
// cảnh báo máy chủ dựng + câu 409 ghi đè + nhắc chọn tổ: MỘT hộp vàng, mỗi câu một dòng (trước: mỗi câu một hộp chồng nhau)
const canhBao = computed(() => [...(nhieuTdp.value && !danhSach.value && !tdpMoi.value ? [chu('b1tt.chua_chon_tdp')] : []),
  ...(kiem.value?.canh_bao ?? []).map(nhanCanhBaoBuoc1),
  ...(canhBaoChay.value ? [nhanCanhBaoBuoc1(canhBaoChay.value)] : [])])
// lỗi đã hiện ở hộp đỏ / câu đã có trong hộp vàng thì không nhắc lại cạnh nút ▶ Chạy
const lyDoCanhNut = computed(() => (lyDoKhoa.value && lyDoKhoa.value !== nhanLoiBuoc1(kiem.value?.loi) && !canhBao.value.includes(lyDoKhoa.value)
  ? lyDoKhoa.value : ''))
// khung kéo thả Tải Excel TDP lên: mở bằng nút ở hàng File đầu vào; mở sẵn khi máy chủ chưa có file nào
const moTaiLen = ref(false)
watch(() => [dangTai.value, excel.value.length], () => { if (!dangTai.value && !excel.value.length) moTaiLen.value = true })

// ---------------------------------------------------------------- khối Log cuối trang: nhật ký lần chạy Bước 1 gần nhất (đang chạy trước)
const viecLog = computed(() => dangChay.value ?? viecKq.value)
const { nk, loi: loiNk } = useNhatKyViec(() => viecLog.value)
const moLog = ref(false)
watch(() => dangChay.value?.id, (id) => { if (id) moLog.value = true })

// quay lại thẻ (vừa tải file ở nơi khác…) thì đọc lại như trang trên máy
function khiQuayLai() {
  if (document.visibilityState === 'visible') void nap()
}
onMounted(() => document.addEventListener('visibilitychange', khiQuayLai))
onBeforeUnmount(() => document.removeEventListener('visibilitychange', khiQuayLai))
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- ô Tổ dân phố: chỉ khi địa bàn có danh sách phân loại của nhiều tổ (như trang trên máy); Thêm tổ dân phố (chế độ Phân loại) mở
         hai ô của danh sách mới -->
    <div v-if="nhieuTdp || (phanLoai && nc)" class="flex flex-wrap items-end gap-3">
      <OTruong v-if="nhieuTdp && !tdpMoi" :nhan="chuThon(capXaDangChon())" :goi-y="chu('b1tt.giup_tdp')" class="w-72">
        <USelect v-model="tdpChon" :items="(nc?.danh_sach ?? []).map(d => d.tdp)" :placeholder="chu('b1tt.chua_chon')" class="w-full" />
      </OTruong>
      <template v-if="tdpMoi">
        <OTruong :nhan="chu('b1tt.to_moi')" :goi-y="chu('b1tt.giup_tdp_moi')" class="w-72">
          <UInput v-model="tdpMoi.ten" :placeholder="chu('b1tt.vd_to')" class="w-full" />
        </OTruong>
        <OTruong :nhan="chu('b1tt.ma_phien')" :goi-y="chu('b1tt.giup_dot_moi')" class="w-72">
          <UInput v-model="dotMoi" class="w-full" />
        </OTruong>
        <UButton :label="chu('b1tt.huy')" color="neutral" variant="ghost" @click="tdpMoi = null" />
      </template>
      <UButton v-else-if="phanLoai" :label="chu('b1tt.nut_them_tdp')" :icon="bieuTuong('add')" color="neutral" variant="outline" size="sm" @click="moTdpMoi" />
    </div>
    <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />

    <!-- đang chạy (Bước 1 chạy ngay trên máy chủ) -->
    <ViecDangChay v-if="dangChay" :key="dangChay.id" :viec="dangChay" @dung="lanNap++" />

    <!-- khung Bước 1: chế độ → file đầu vào / tùy chọn → thông báo → ▶ Chạy -->
    <section class="flex flex-col gap-4 rounded-xl border border-[var(--gtdd-vien)] p-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h4 class="min-w-0 text-lg font-semibold">{{ chu('b1tt.tieu_de') }}</h4>
        <NhanTrangThai :mau="ttBuoc1.mau" :bt="ttBuoc1.bieu_tuong" :chu="ttBuoc1.chu" class="shrink-0" />
      </div>

      <!-- 1. chế độ: ba thẻ thấy hết một lúc (trước: ô chọn) -->
      <div class="flex flex-wrap items-center gap-2">
        <UTabs v-model="ts.kieu" :items="CHE_DO" :content="false" size="sm" :aria-label="chu('b1tt.che_do')" />
        <UTooltip :text="HELP_CHE_DO" :content="{ side: 'top' }" class="max-w-sm">
          <UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" tabindex="-1" />
        </UTooltip>
      </div>

      <!-- 2a. Phân loại: file đầu vào -->
      <div v-if="phanLoai" class="flex flex-col gap-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <p class="text-sm font-medium">{{ chu('b1tt.file_dau_vao') }}</p>
          <UButton :label="NUT_TAI_LEN" :icon="bieuTuong('tai_len')" color="neutral" variant="outline" size="sm"
                   :trailing-icon="bieuTuong('mo_rong')" :ui="{ trailingIcon: moTaiLen ? 'rotate-[var(--gtdd-xoay-180)]' : '' }"
                   @click="moTaiLen = !moTaiLen" />
        </div>
        <UFileUpload v-if="moTaiLen" v-model="tepChon" multiple accept=".xlsx,.xlsm,.xls" :preview="false" :label="chu('b1tt.keo_tha')"
                     :description="chu('b1tt.keo_tha_mo_ta')" :icon="bieuTuong('tai_len')"
                     :disabled="taiLen.dang.value" class="w-full" />
        <!-- ba ô cùng cỡ, thẳng hàng (lưới 3 cột trên màn rộng) -->
        <div class="grid gap-3 md:grid-cols-3">
          <OTruong :nhan="chu('b1tt.file_moi')" :goi-y="chu('b1tt.giup_file_moi')">
            <USelect v-model="ts.moi" :items="luaChonExcel" :placeholder="chu('b1tt.chua_co_file')" class="w-full" />
          </OTruong>
          <OTruong :nhan="chu('b1tt.file_cu')" :goi-y="HELP_CU">
            <USelect v-model="ts.cu" :items="luaChonCu" class="w-full" />
          </OTruong>
          <OTruong :nhan="chu('b1tt.tong_hop_da_xu_ly')" :goi-y="HELP_DA_XU_LY">
            <USelect v-model="ts.da_xu_ly" :items="luaChonDaXuLy" class="w-full" />
          </OTruong>
        </div>
        <div v-if="laTepDaXuLy" class="grid items-end gap-3 md:grid-cols-3">
          <OTruong :nhan="chu('b1tt.sheet_da_xu_ly')">
            <UInput v-model="ts.da_xu_ly_sheet" class="w-full" />
          </OTruong>
          <div class="md:col-span-2">
            <ConfirmPopover :nhan-nut="NUT_LUU_DA_LAM" :xac-nhan="chu('b1tt.xac_nhan_luu')" :mo-ta="cauLuuDaLam(tenFile(ts.da_xu_ly), daLam?.co ? daLam.ten : '')"
                            :hanh-dong="luuDanhSachDaLam" />
          </div>
        </div>
        <UAlert v-if="loiDaLam" color="error" variant="subtle" :description="loiDaLam" />
        <p v-if="ts.da_xu_ly === DIA_BAN && daLam" class="text-sm text-[var(--gtdd-chu-phu)]">
          {{ chu('b1tt.ds_da_lam_so', { so_ma: dinhDangSo(daLam.so_ma), so_thua: dinhDangSo(daLam.so_thua) }) }}
        </p>
      </div>

      <!-- 2b. Tách theo thôn / thôn cũ: không đọc Excel, chỉ có Lọc theo chủ -->
      <div v-else class="flex flex-col gap-3">
        <p class="text-sm text-[var(--gtdd-chu-phu)]">
          {{ ts.kieu === 'tach_thon' ? chu('b1tt.tach_thon', { cap: tn }) : chu('b1tt.tach_thon_cu') }} {{ chu('b1tt.tach_mo_ta') }}
        </p>
        <OTruong :nhan="chu('b1tt.loc_theo_chu')" :goi-y="HELP_LOC_CHU" class="w-full md:w-72">
          <USelect v-model="ts.loc_chu" :items="LOC_CHU" class="w-full" />
        </OTruong>
      </div>

      <!-- 3. thông báo gom một chỗ: lỗi đỏ, cảnh báo vàng mỗi câu một dòng -->
      <UAlert v-if="kiem?.loi" color="error" variant="subtle" :description="nhanLoiBuoc1(kiem.loi)" />
      <UAlert v-if="canhBao.length" color="warning" variant="subtle" :icon="bieuTuong('warning')">
        <template #description>
          <ul class="flex flex-col gap-1">
            <li v-for="(w, i) in canhBao" :key="i">{{ w }}</li>
          </ul>
        </template>
      </UAlert>

      <!-- 4. ▶ Chạy (khóa kèm lý do ngắn) + mở / chia sẻ danh sách phân loại -->
      <div class="flex flex-wrap items-center gap-3 border-t border-[var(--gtdd-vien)] pt-4">
        <UButton :label="chu('b1tt.chay')" color="primary" size="lg" :disabled="!!lyDoKhoa" :loading="xep.dang.value" @click="xep.chay()" />
        <span v-if="lyDoCanhNut" class="text-sm text-[var(--gtdd-chu-phu)]">{{ lyDoCanhNut }}</span>
        <div v-if="coPhanLoai" class="ml-auto flex flex-wrap items-center gap-2">
          <UTooltip :text="chu('b1tt.mo_ds_goi_y')">
            <UButton :label="chu('b1tt.mo_ds')" :icon="bieuTuong('open_in_new')" color="neutral" variant="outline"
                     :loading="moPhanLoai.dang.value" @click="moPhanLoai.chay()" />
          </UTooltip>
          <UTooltip :text="chu('b1tt.chia_se_goi_y')">
            <UButton :label="chu('b1tt.chia_se')" :icon="bieuTuong('share')" color="neutral" variant="outline" @click="hopChiaSe = true" />
          </UTooltip>
        </div>
        <ChiaSeSheet v-if="hopChiaSe" v-model:open="hopChiaSe" :dia-ban-id="diaBanId" :nguon="chiaSePhanLoai(diaBanId, dot)"
                     :tieu-de="chu('b1tt.chia_se_tieu_de', { tdp: nhieuTdp ? ` ${tdpChon}` : '' })" :mo-ta="MO_TA_CHIA_SE" />
      </div>
    </section>

    <!-- kết quả: lần chạy gần nhất, file kết quả, rồi lịch sử việc -->
    <KetQuaBuoc1 v-if="viecKq && !dangChay" :viec="viecKq" />

    <section class="flex flex-col gap-2">
      <p class="text-sm font-medium">{{ chu('b1tt.ket_qua_tieu_de') }}</p>
      <BangDuLieu :cot="COT_KQ" :dong="ketQuaPhien" khoa-dong="duong" :nhan-dong="t => t.duong" :dang-tai="dangTai"
                  :trong="chu('b1tt.ket_qua_trong')">
        <template #o-thao_tac="{ dong }">
          <div class="flex justify-end">
            <UButton :label="chu('b1tt.tai_ve')" :icon="bieuTuong('tai')" color="neutral" variant="outline" size="xs" :loading="dangTaiVe === dong.duong"
                     :aria-label="chu('b1tt.tai_ve_aria', { ten: dong.duong })" @click="taiVe.chay(dong)" />
          </div>
        </template>
      </BangDuLieu>
    </section>

    <ViecMayTho :dia-ban-id="diaBanId" :loai="['buoc_1', 'buoc_2']" :lan-nap="lanNap" :tieu-de="chu('vmt.buoc12_tieu_de')"
                :trong="chu('vmt.buoc12_trong')" @xong="sauViec" @ds="docViec" />

    <!-- log: nhật ký lần chạy Bước 1 gần nhất -->
    <UCollapsible v-model:open="moLog">
      <UButton :label="chu('b1tt.nhat_ky')" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
      <template #content>
        <div class="flex flex-col gap-2 pt-2">
          <UAlert v-if="loiNk" color="error" variant="subtle" :description="loiNk" />
          <LogView :dong="nk.dong" :cao="CAO_LOG_VIEC" :cho-tai="nk.dong.length > 0" :trong="viecLog ? chu('b1tt.nk_trong_chay') : chu('b1tt.nk_chua_co')"
                   :tai-ve="() => luuNhatKy(nk.dong, `buoc_1_${viecLog?.id ?? ''}.txt`)" />
        </div>
      </template>
    </UCollapsible>

    <UModal v-model:open="moHoi" :title="chu('b1tt.thay_file_tieu_de')" :ui="{ content: 'max-w-md' }">
      <template #body>
        <p class="text-sm">
          {{ chu('b1tt.thay_file_truoc') }}<strong>{{ trungTen.join(', ') }}</strong>{{ chu('b1tt.thay_file_sau') }}
        </p>
      </template>
      <template #footer>
        <div class="flex w-full flex-wrap justify-end gap-2">
          <UButton :label="chu('b1tt.khong_tai')" color="neutral" variant="outline" @click="choHoi = []" />
          <UButton v-if="chuaCo.length" :label="NUT_CHI_MOI" color="neutral" variant="outline" @click="taiLen.chay(chuaCo)" />
          <UButton :label="chu('b1tt.thay_file_cu')" color="warning" @click="taiLen.chay([...choHoi])" />
        </div>
      </template>
    </UModal>
  </div>
</template>
