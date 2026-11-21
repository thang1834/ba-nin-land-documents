<script setup lang="ts">
// Trang Chạy bước Excel, Nơi làm = Máy chủ trung tâm: Bước 1 (phân loại / tách theo thôn / thôn cũ) chạy NGAY TRÊN MÁY CHỦ (18/11/2026 —
// người dùng: "chạy bước 1 này giữ nguyên như đang có local đi chứ không có máy thợ gì hết"; trước đó xếp cho máy thợ): bấm ▶ Chạy Bước 1
// là máy làm việc của máy chủ nhận ngay (trung_tam/buoc_1.py), khung đang chạy + Log tự cập nhật + ⏹ Dừng hiện dưới nút như khối việc
// của trang trên máy (ViecDangChay.vue). File Excel TDP tải lên
// cây tệp của địa bàn trên máy chủ (dau_vao/excel/); kết quả của phiên nằm ở dot/<mã phiên>/ trên máy chủ, tải về ở bảng Kết quả. Bước 1
// phân loại xong thì máy chủ ghi số Bước 1 của địa bàn (trang Tiến độ, Bản đồ) và tự chạy Bước 2 (thêm thửa vào sổ theo dõi —
// docs/may-chu-trung-tam.md mục 5n, 5h); việc đó hiện cùng bảng việc.
// 17/11/2026 — ngang với trang trên máy (chay_buoc/ChayBuoc.vue + FormExcel.vue): ô phiên ghi kèm TDP / bước đã có, kiểm mã phiên lúc gõ
// + dòng "TDP … · Đã có: Bước …", ô Tổ dân phố của phiên bắt buộc có gợi ý theo tên file, câu cảnh báo trước khi chạy (phiên đã có kết quả
// Bước 1 sẽ bị ghi đè…) do máy chủ dựng (POST …/buoc-1/kiem), hộp hỏi khi tải file Excel trùng tên, khung kết quả lần chạy gần nhất.
// 17/11/2026 — Bước 0 — Kiểm tra (luồng Excel) như thanh bước "0 · Kiểm tra" của trang trên máy: nút ▶ Chạy Bước 0 — Kiểm tra dùng chính
// các ô của chế độ Phân loại (file TDP mới / cũ, Tổng hợp thửa đã xử lý, mã phiên), chạy NGAY trên máy chủ (POST …/buoc-0, vài giây, không
// qua bảng việc); kết quả + Log ở KetQuaBuoc0.vue.
// 17/11/2026 — ô Tổng hợp thửa đã xử lý đang chọn một file Excel: nút "Lưu làm danh sách đã làm của địa bàn" (hộp xác nhận) lưu file đó
// thành danh sách đã làm của địa bàn trên máy chủ (PUT …/da-lam) — như "chọn là lưu" của trang trên máy (FormExcel.vue), nhưng phải bấm
// xác nhận vì danh sách trên máy chủ dùng chung cho mọi người; trước đó chỉ quản trị viên đưa lên được bằng lệnh đẩy.
// 19/11/2026 (người dùng xem trong app: Chạy bước Excel / Đổi tên / OCR "không giống bản local"): bố cục như trang trên máy (ChayBuoc.vue
// luồng excel + FormExcel.vue) — hàng Mã phiên đang làm / Mã phiên mới ở trên cùng, thanh bước 0 · Kiểm tra → 1 · Phân loại, MỘT khung
// cho bước đang chọn (tiêu đề + nhãn trạng thái; Bước 1 có ô Chế độ / Lọc theo chủ / Tổ dân phố của phiên), MỘT nút ▶ Chạy chạy bước
// đang chọn, kết quả lần chạy dưới khung, khối Log cuối trang (nhật ký Bước 1 gần nhất). Tải Excel TDP lên máy chủ gập trong
// "⬆ Tải Excel TDP từ máy này lên máy chủ" như khung tải lên kho của trang trên máy (mở sẵn khi máy chủ chưa có file). Bảng việc và bảng
// Kết quả phiên (tải về) giữ dưới khung — bản web không có thư mục dot/ để mở.
// 21/11/2026 — nút "Mở danh sách phân loại" cạnh ▶ Chạy (Bước 1, phiên đã có PHAN_LOAI_DAT.xlsx): mở bản Google Sheet của phiên.
// Cùng ngày (người dùng: "khi quy chủ trên bản đồ thì cũng ghi vào danh sách phân loại"): Sheet là file Bước 1 PHỦ quy chủ, tự cập nhật
// 5 phút một lần (trung_tam/phan_loai_sheet.py); nút Chia sẻ (hộp so_theo_doi/ChiaSeSheet.vue); Tải về file đó cũng là bản phủ.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import ConfirmPopover from '../chung/ConfirmPopover.vue'
import LogView from '../chung/LogView.vue'
import NhanTrangThai from '../chung/NhanTrangThai.vue'
import OTruong from '../chung/OTruong.vue'
import ThanhBuoc from '../chung/ThanhBuoc.vue'
import type { BuocThanh } from '../chung/thanh-buoc'
import { useNhatKyViec } from './nhat-ky-viec'
import { mucPhien, UI_O_PHIEN } from '../chay_buoc/nhan-phien'
import { KHAC, MOI, NONE } from '../chay_buoc/trang-thai'
import { gioMay } from '../ra_soat_ocr/bao-cao-tt'
import KetQuaBuoc0 from './KetQuaBuoc0.vue'
import KetQuaBuoc1 from './KetQuaBuoc1.vue'
import { cauLuuDaLam, dsTep, duongPhanLoai, excelTrungTen, kiemBuoc1, chiaSePhanLoai, kiemTraBuoc0, luuDaLam, luuVe, moTa, nguCanhBuoc1, NHAN_KIEU_BUOC_1, sheetPhanLoai, taiLenExcel, taiTep,
  THU_MUC_EXCEL, viecBuoc1DangChay, viecBuoc1GanNhat, xepBuoc1, type KetQuaBuoc0 as KqBuoc0, type KiemBuoc1, type NguCanhBuoc1, type TepCay, type ThamSoBuoc1, type ViecTho } from './may-tho'
import ViecDangChay from './ViecDangChay.vue'
import ViecMayTho from './ViecMayTho.vue'
import ChiaSeSheet from '../so_theo_doi/ChiaSeSheet.vue'

const props = defineProps<{ diaBanId: number }>()

const DIA_BAN = '(danh sách đã làm của địa bàn)'
const LOC_CHU = [{ value: 'tat_ca', label: 'Tất cả' }, { value: 'co_chu', label: 'Đã có chủ' }, { value: 'can_quy_chu', label: 'Cần quy chủ' }]
const CHE_DO = Object.entries(NHAN_KIEU_BUOC_1).map(([value, label]) => ({ value, label }))
const HELP_CHE_DO = 'Phân loại: gộp, lọc, phân loại từ Excel của tổ dân phố. · Tách theo thôn: không đọc lại Excel — tách danh sách phân loại đã '
  + 'có của phiên thành mỗi thôn một file theo tờ bản đồ của thôn. · Tách theo thôn cũ: như Tách theo thôn nhưng mỗi thôn cũ (trước sáp nhập) một file.'
const HELP_PHIEN = 'Một mã phiên cho một lần chạy Bước 1; mỗi tổ dân phố một phiên. Mọi kết quả nằm trong dot/<mã phiên>/ trên máy chủ. Chọn '
  + 'phiên đã có hoặc đặt mã mới.'
const HELP_MA_MOI = 'Chữ, số, gạch dưới/gạch ngang; không dùng / \\ : (ngày gõ 29-10). Phiên đã có thì chọn ở ô Mã phiên đang làm. Mặc định phien_<ngày>.'
const HELP_CU = 'File Excel khác của cùng tổ dân phố để gộp với File TDP mới (trùng thửa thì lấy dòng của file mới); để trống (— không —) '
  + 'khi tổ chỉ có một file: Bước 1 bỏ bước gộp.'
const HELP_DA_XU_LY = 'Bảng tổng hợp hồ sơ / thửa đã xử lý (Biểu 1): Bước 1 bỏ thửa có trong bảng (theo số tờ / số thửa). Danh sách đã làm của địa '
  + 'bàn là bảng đang lưu trên máy chủ — dùng chung với Bước 4, Bước 5 và trang Rà soát OCR; hoặc chọn một file Excel đã tải lên cho riêng '
  + 'lần chạy này (bấm Lưu làm danh sách đã làm của địa bàn để file đó thành danh sách của địa bàn). — không — là KHÔNG lọc thửa đã xử lý.'
const NUT_LUU_DA_LAM = 'Lưu làm danh sách đã làm của địa bàn'
const HELP_TDP = 'Mỗi TDP một phiên Bước 1. Tên này ghi vào cột TDP của PHAN_LOAI_DAT và là phạm vi lọc theo thôn ở trang Bản đồ, Tiến độ. '
  + 'Gợi ý từ tên file TDP mới ("TDP Bích Động_1.xlsx" → Bích Động).'
const HELP_BUOC_0 = 'Bước 0 — Kiểm tra: mở thử các file Excel đã chọn (đủ cột bắt buộc, số dòng), xem mã phiên đã có kết quả Bước 1 chưa, sổ '
  + 'theo dõi đã có chưa — chạy ngay trên máy chủ trong vài giây, không ghi gì.'
const HELP_LOC_CHU = 'Tất cả: mọi thửa. Đã có chủ: chỉ thửa đã có tên ở cột Thông tin chủ (kể cả thửa vừa quy chủ). Cần quy chủ: chỉ thửa '
  + 'cột Thông tin chủ còn trống. Hai lựa chọn sau ghi file riêng, tên thêm " - đã có chủ" / " - cần quy chủ", không đè bản đủ.'

const excel = ref<TepCay[]>([])
const ketQua = ref<TepCay[]>([])
const nc = ref<NguCanhBuoc1 | null>(null)
const kiem = ref<KiemBuoc1 | null>(null)
const dangTai = ref(true)
const loi = ref('')
const lanNap = ref(0)
const chonPhien = ref(MOI)
const maMoi = ref('')
const chonSau = ref('')                              // vừa xếp với Phiên mới → khi phiên có kết quả thì ô chuyển sang
const ts = ref({ kieu: 'phan_loai', moi: '', cu: NONE, da_xu_ly: NONE, da_xu_ly_sheet: 'BIEU 01', loc_chu: 'tat_ca' })
const tdpChon = ref(KHAC)
const tdpGo = ref('')
let tdpCuaTep: string | null = null                  // file TDP mới mà ô Tổ dân phố đang theo (đổi file → gợi ý mới)
let daDatDaLam = false                               // ô Tổng hợp thửa đã xử lý đã nhận mặc định của địa bàn (một lần)

const goiYMay = `phien_${new Date().toLocaleDateString('sv')}`
const maGoiY = computed(() => nc.value?.ma_phien_goi_y || goiYMay)
const dot = computed(() => (chonPhien.value === MOI ? maMoi.value.trim() || maGoiY.value : chonPhien.value))
const phanLoai = computed(() => ts.value.kieu === 'phan_loai')
const luaChonPhien = computed(() => [{ label: MOI, value: MOI }, ...(nc.value?.phien ?? []).map(p => mucPhien(p.ma, p))])
const tenFile = (d: string) => d.slice(THU_MUC_EXCEL.length)
const luaChonExcel = computed(() => excel.value.map(t => ({ label: tenFile(t.duong), value: t.duong })))
const luaChonCu = computed(() => [{ label: NONE, value: NONE }, ...luaChonExcel.value])
const daLam = computed(() => nc.value?.da_lam)
const luaChonDaXuLy = computed(() => [{ label: NONE, value: NONE },
  ...(daLam.value?.co ? [{ label: `Danh sách đã làm của địa bàn (${daLam.value.ten})`, value: DIA_BAN }] : []), ...luaChonExcel.value])
const ketQuaPhien = computed(() => ketQua.value.filter(t => t.duong.startsWith(`dot/${dot.value}/`)))
const tdp = computed(() => (tdpChon.value === KHAC ? tdpGo.value.trim() : tdpChon.value))
const tdpLuaChon = computed(() => {
  const t = nc.value?.tdp
  return t?.goi_y ? [...t.lua_chon, KHAC] : [KHAC, ...(t?.lua_chon ?? [])]
})
const loiMa = computed(() => (nc.value?.phien_chon.ma === dot.value ? nc.value.phien_chon.loi_ma : ''))
const chuThich = computed(() => (chonPhien.value !== MOI && nc.value?.phien_chon.ma === dot.value ? nc.value.phien_chon.chu_thich : ''))

function thamSo(): ThamSoBuoc1 {
  const t = ts.value
  return { kieu: t.kieu, dot: dot.value, moi: t.moi, cu: t.cu === NONE ? '' : t.cu, da_xu_ly: t.da_xu_ly === NONE || t.da_xu_ly === DIA_BAN ? '' : t.da_xu_ly,
    da_xu_ly_sheet: t.da_xu_ly_sheet || 'BIEU 01', tdp: tdp.value, loc_chu: t.loc_chu, da_lam_dia_ban: t.da_xu_ly === DIA_BAN }
}

// ---------------------------------------------------------------- đọc máy chủ
let soNc = 0
async function napNguCanh() {
  const n = ++soNc
  const [ma, moi] = [dot.value, phanLoai.value ? ts.value.moi : '']
  try {
    const r = await nguCanhBuoc1(props.diaBanId, ma, moi)
    if (n !== soNc) return
    nc.value = r
    if (chonPhien.value !== MOI && !r.phien.some(p => p.ma === chonPhien.value)) chonPhien.value = MOI       // phiên không còn
    if (chonSau.value && chonPhien.value === MOI && r.phien.some(p => p.ma === chonSau.value)) [chonPhien.value, chonSau.value] = [chonSau.value, '']
    if (!daDatDaLam) {
      daDatDaLam = true
      if (r.da_lam.co) ts.value.da_xu_ly = DIA_BAN
    }
    if (tdpCuaTep !== moi) {                        // đổi file → ô tạo lại: gợi ý mới, không giữ TDP của file trước
      tdpCuaTep = moi
      tdpChon.value = r.tdp.mac_dinh || KHAC
      tdpGo.value = ''
    } else if (!tdpLuaChon.value.includes(tdpChon.value)) tdpChon.value = KHAC
  } catch (e) {
    if (n === soNc) loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được phiên Bước 1 trên máy chủ.'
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
    loi.value = er instanceof LoiApi ? er.loi : 'Không đọc được file trên máy chủ.'
  } finally {
    dangTai.value = false
  }
}
void nap()
let henNc: ReturnType<typeof setTimeout> | null = null
watch(() => [dot.value, phanLoai.value ? ts.value.moi : ''], () => {
  if (henNc) clearTimeout(henNc)
  henNc = setTimeout(() => { void napNguCanh() }, 250)
})

// ---------------------------------------------------------------- kiểm lựa chọn (máy chủ dựng câu lỗi / cảnh báo)
const canTdp = computed(() => phanLoai.value && !tdp.value)
const canhBaoChay = ref('')
let henKiem: ReturnType<typeof setTimeout> | null = null
let soKiem = 0
async function kiemLai() {
  const n = ++soKiem
  if (loiMa.value || (phanLoai.value && (!ts.value.moi || canTdp.value))) {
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
watch(() => [JSON.stringify(thamSo()), loiMa.value, lanNap.value, ketQua.value.length], () => {
  canhBaoChay.value = ''
  if (henKiem) clearTimeout(henKiem)
  henKiem = setTimeout(() => { void kiemLai() }, 250)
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
const NUT_CHI_MOI = 'Chỉ tải file chưa có'
const taiLen = useHanhDong(async (ds: File[]) => {
  choHoi.value = []
  if (!ds.length) return
  for (const f of ds) await taiLenExcel(props.diaBanId, f)
  thongBao(`Đã đưa ${ds.length} file lên máy chủ`, 'success')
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
    thongBao(`Đã lưu danh sách đã làm của địa bàn: ${r.ten} — ${r.so_ma.toLocaleString('vi-VN')} mã GCN, ${r.so_thua.toLocaleString('vi-VN')} thửa`, 'success')
    await napNguCanh()
    if (ts.value.da_xu_ly === tep && nc.value?.da_lam.co) ts.value.da_xu_ly = DIA_BAN
  } catch (e) {
    loiDaLam.value = e instanceof LoiApi ? e.loi : 'Không lưu được danh sách đã làm của địa bàn.'
  }
}

// ---------------------------------------------------------------- xếp việc
const lyDoKhoa = computed(() => {
  if (loiMa.value) return loiMa.value
  if (phanLoai.value && !ts.value.moi) return 'Chọn File TDP mới.'
  if (canTdp.value) return 'Cần tên tổ dân phố.'
  if (taiLen.dang.value) return 'Đang tải file lên — chờ tải xong rồi bấm ▶ Chạy Bước 1.'
  if (dangChay.value) return 'Máy chủ đang chạy Bước 1 — chờ xong (hoặc ⏹ Dừng) rồi chạy lần khác.'
  return kiem.value?.loi ?? ''
})
const xep = useHanhDong(async () => {
  const daThay = kiem.value?.ghi_de ? dot.value : ''
  try {
    const r = await xepBuoc1(props.diaBanId, thamSo(), daThay)
    canhBaoChay.value = ''
    thongBao(r.daCo ? `${moTa(r.viec)} đang chạy rồi — theo dõi Log bên dưới` : `Máy chủ bắt đầu chạy ${moTa(r.viec)}`, r.daCo ? 'info' : 'success')
    if (chonPhien.value === MOI) chonSau.value = dot.value
    dangChay.value = r.viec
    lanNap.value++
  } catch (e) {
    if (e instanceof LoiApi && e.ma === 'ghi_de_buoc1') {             // người khác vừa chạy Bước 1 phiên này — chưa xếp, hiện cảnh báo
      canhBaoChay.value = e.loi
      kiem.value = { loi: '', truong: '', canh_bao: (e.than.canh_bao as string[] | undefined) ?? kiem.value?.canh_bao ?? [], ghi_de: true }
      return
    }
    throw e
  }
}, { imLang: false })

// ---------------------------------------------------------------- Bước 0 — Kiểm tra (chạy ngay trên máy chủ)
const kqBuoc0 = ref<{ kq: KqBuoc0; phien: string } | null>(null)
const lyDoKhoa0 = computed(() => {
  if (loiMa.value) return loiMa.value
  if (!ts.value.moi) return 'Chọn File TDP mới.'
  if (taiLen.dang.value) return 'Đang tải file lên — chờ tải xong rồi kiểm.'
  return ''
})
const buoc0 = useHanhDong(async () => {
  const phien = dot.value
  kqBuoc0.value = { kq: await kiemTraBuoc0(props.diaBanId, { ...thamSo(), kieu: 'phan_loai' }), phien }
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
const COT_KQ: Cot<TepCay>[] = [
  { khoa: 'duong', nhan: 'File', giaTri: t => t.duong.slice(`dot/${dot.value}/`.length), lop: 'whitespace-normal' },
  { khoa: 'co', nhan: 'Cỡ (KB)', so: true, giaTri: t => Math.ceil(t.co / 1024) },
  { khoa: 'sua_luc', nhan: 'Cập nhật', giaTri: t => gioMay(t.sua_luc) },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]
// nút Mở danh sách phân loại (21/11/2026): PHAN_LOAI_DAT.xlsx của phiên đang chọn mở trên Google Sheets (trung_tam/phan_loai_sheet.py)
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
const MO_TA_CHIA_SE = 'Người được chia sẻ mở link bằng Gmail của mình và chỉ xem được danh sách phân loại của phiên này: file Bước 1, '
  + 'Tên chủ / Ghi chú / Thông tin chủ đã quy chủ chữ đỏ đậm, thửa đã có hồ sơ vàng cả dòng, tab Quy chủ trên bản đồ. Google Sheet tự cập nhật vài phút một lần; link không đổi.'
function sauViec(v: ViecTho) {
  if (v.loai !== 'buoc_1') return                    // Bước 2 ghi vào sổ theo dõi trong CSDL, không đổi file của phiên
  void nap()
}

// ---------------------------------------------------------------- thanh bước + khung của bước đang chọn (như trang trên máy)
const buoc = ref(1)
// màu / biểu tượng / chữ như tien_trinh.TRANG_THAI_BUOC của trang trên máy
const ttBuoc1 = computed(() => (dangChay.value ? { mau: 'orange', bieu_tuong: 'timelapse', chu: 'Đang chạy trên máy chủ' }
  : nc.value?.phien_chon.ma === dot.value && nc.value.phien_chon.co_buoc_1 ? { mau: 'green', bieu_tuong: 'check_circle', chu: 'Đã có kết quả' }
    : { mau: 'gray', bieu_tuong: 'radio_button_unchecked', chu: 'Chưa chạy' }))
const TT_BUOC0 = { mau: 'gray', bieu_tuong: 'checklist', chu: 'Chỉ kiểm tra, không tạo file' }
const buocDs = computed<BuocThanh[]>(() => [{ so: 0, ten: 'Kiểm tra', ...TT_BUOC0 }, { so: 1, ten: 'Phân loại', ...ttBuoc1.value }])
const ttBuoc = computed(() => (buoc.value === 0 ? TT_BUOC0 : ttBuoc1.value))
const NHAN_BUOC: Record<number, string> = { 0: 'Bước 0 — Kiểm tra · Luồng Excel đất đai', 1: 'Bước 1 — Gộp, lọc, phân loại' }
const coOTep = computed(() => buoc.value === 0 || phanLoai.value)       // ô file Excel: Bước 0 và Bước 1 chế độ Phân loại
const lyDoKhoaBuoc = computed(() => (buoc.value === 0 ? lyDoKhoa0.value : lyDoKhoa.value))
const dangGui = computed(() => (buoc.value === 0 ? buoc0.dang.value : xep.dang.value))
function chay() {
  if (buoc.value === 0) void buoc0.chay()
  else void xep.chay()
}
// ⬆ Tải Excel TDP lên máy chủ: gập như khung tải lên kho của trang trên máy; mở sẵn khi máy chủ chưa có file nào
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
    <!-- 1. hàng ngữ cảnh: mã phiên (như trang trên máy) -->
    <div class="flex flex-wrap items-end gap-3">
      <OTruong nhan="Mã phiên đang làm" :goi-y="HELP_PHIEN" class="w-72">
        <USelect v-model="chonPhien" :items="luaChonPhien" :ui="UI_O_PHIEN" class="w-full" />
      </OTruong>
      <!-- ô rỗng thật, mã gợi ý là chữ mờ -->
      <OTruong v-if="chonPhien === MOI" nhan="Mã phiên mới" :goi-y="HELP_MA_MOI" class="w-72">
        <UInput v-model="maMoi" :placeholder="maGoiY" class="w-full" />
      </OTruong>
      <span v-else-if="chuThich" class="pb-2 text-sm text-[var(--gtdd-chu-phu)]">{{ chuThich }}</span>
    </div>
    <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
    <UAlert v-if="loiMa" color="error" variant="subtle" :description="loiMa" />

    <template v-if="!loiMa">
      <!-- 2. thanh bước -->
      <ThanhBuoc v-model="buoc" :buoc="buocDs" />

      <!-- 3. đang chạy (Bước 1 chạy ngay trên máy chủ) -->
      <ViecDangChay v-if="dangChay" :key="dangChay.id" :viec="dangChay" @dung="lanNap++" />

      <!-- 4. khung tham số của bước đang chọn -->
      <section class="flex flex-col gap-4 rounded-xl border border-[var(--gtdd-vien)] p-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h4 class="min-w-0 text-lg font-semibold">{{ NHAN_BUOC[buoc] }}</h4>
          <NhanTrangThai :mau="ttBuoc.mau" :bt="ttBuoc.bieu_tuong" :chu="ttBuoc.chu" class="shrink-0" />
        </div>

        <div v-if="buoc === 1" class="flex flex-wrap gap-3">
          <OTruong nhan="Chế độ" :goi-y="HELP_CHE_DO" class="w-72">
            <USelect v-model="ts.kieu" :items="CHE_DO" class="w-full" />
          </OTruong>
          <OTruong v-if="!phanLoai" nhan="Lọc theo chủ" :goi-y="HELP_LOC_CHU" class="w-56">
            <USelect v-model="ts.loc_chu" :items="LOC_CHU" class="w-full" />
          </OTruong>
        </div>
        <p v-if="buoc === 1 && ts.kieu === 'tach_thon'" class="text-sm text-[var(--gtdd-chu-phu)]">
          Tách danh sách phân loại đã có của phiên <strong>{{ dot }}</strong> (kể cả tên đã quy chủ) thành mỗi thôn một file Excel đủ các sheet,
          theo tờ bản đồ của thôn (quản trị viên khai ở trang Quản trị, cột Tờ bản đồ). Chạy lại sau khi quy chủ thêm hoặc sửa tờ của thôn để lấy
          bản mới.
        </p>
        <p v-else-if="buoc === 1 && ts.kieu === 'tach_thon_cu'" class="text-sm text-[var(--gtdd-chu-phu)]">
          Tách danh sách phân loại đã có của phiên <strong>{{ dot }}</strong> (kể cả tên đã quy chủ) thành mỗi thôn cũ một file Excel đủ các
          sheet, theo tờ bản đồ của thôn cũ (quản trị viên khai ở trang Quản trị). Chạy lại sau khi quy chủ thêm hoặc sửa tờ của thôn cũ để lấy
          bản mới.
        </p>

        <template v-if="coOTep">
          <UCollapsible v-model:open="moTaiLen">
            <UButton label="⬆ Tải Excel TDP từ máy này lên máy chủ" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
            <template #content>
              <div class="pt-2">
                <UFileUpload v-model="tepChon" multiple accept=".xlsx,.xlsm,.xls" :preview="false" label="Tải file Excel TDP lên máy chủ"
                             description="Kéo thả hoặc bấm để chọn — trùng tên với file đã có thì hỏi trước khi thay" :icon="bieuTuong('tai_len')"
                             :disabled="taiLen.dang.value" class="w-full" />
              </div>
            </template>
          </UCollapsible>
          <UAlert v-if="!dangTai && !excel.length" color="warning" variant="subtle"
                  description="Máy chủ chưa có file Excel TDP nào của địa bàn — tải lên ở khung trên." />
          <!-- lưới 2 cột cho mọi hàng ô (Bước 0 cột phải trống) để các ô thẳng mép với nhau -->
          <div class="grid gap-3 md:grid-cols-2">
            <OTruong nhan="File TDP mới" goi-y="Ưu tiên khi trùng thửa với file cũ">
              <USelect v-model="ts.moi" :items="luaChonExcel" placeholder="(chưa có file)" class="w-full" />
            </OTruong>
            <div v-if="buoc === 1" class="flex flex-col gap-3">
              <OTruong nhan="Tổ dân phố của phiên" :goi-y="HELP_TDP">
                <USelect v-model="tdpChon" :items="tdpLuaChon" class="w-full" />
              </OTruong>
              <OTruong v-if="tdpChon === KHAC" nhan="Tên tổ dân phố">
                <UInput v-model="tdpGo" placeholder="Bích Động" class="w-full" />
              </OTruong>
            </div>
          </div>
          <div class="grid gap-3 md:grid-cols-2">
            <OTruong nhan="File TDP cũ để gộp" :goi-y="HELP_CU">
              <USelect v-model="ts.cu" :items="luaChonCu" class="w-full" />
            </OTruong>
            <OTruong nhan="Tổng hợp thửa đã xử lý" :goi-y="HELP_DA_XU_LY">
              <USelect v-model="ts.da_xu_ly" :items="luaChonDaXuLy" class="w-full" />
            </OTruong>
          </div>
          <div v-if="laTepDaXuLy" class="grid items-end gap-3 md:grid-cols-2">
            <OTruong nhan="Sheet đã xử lý">
              <UInput v-model="ts.da_xu_ly_sheet" class="w-full" />
            </OTruong>
            <div>
              <ConfirmPopover :nhan-nut="NUT_LUU_DA_LAM" xac-nhan="Xác nhận lưu" :mo-ta="cauLuuDaLam(tenFile(ts.da_xu_ly), daLam?.co ? daLam.ten : '')"
                              :hanh-dong="luuDanhSachDaLam" />
            </div>
          </div>
          <UAlert v-if="loiDaLam" color="error" variant="subtle" :description="loiDaLam" />
          <p v-if="ts.da_xu_ly === DIA_BAN && daLam" class="text-sm text-[var(--gtdd-chu-phu)]">
            Danh sách đã làm của địa bàn trên máy chủ: {{ daLam.ten }} — {{ daLam.so_ma.toLocaleString('vi-VN') }} mã GCN,
            {{ daLam.so_thua.toLocaleString('vi-VN') }} thửa.
          </p>
          <UAlert v-if="buoc === 1 && canTdp && ts.moi" color="warning" variant="subtle" description="Cần tên tổ dân phố — nút Chạy chỉ bật khi đã có." />
        </template>

        <template v-if="buoc === 1">
          <UAlert v-if="kiem?.loi" color="error" variant="subtle" :description="kiem.loi" />
          <UAlert v-for="(w, i) in kiem?.canh_bao ?? []" :key="i" color="warning" variant="subtle" :description="w" />
          <UAlert v-if="canhBaoChay" color="warning" variant="subtle" :description="canhBaoChay" />
        </template>
        <div class="flex flex-wrap items-center gap-3">
          <UTooltip :text="lyDoKhoaBuoc || (buoc === 0 ? HELP_BUOC_0 : '')" :disabled="!lyDoKhoaBuoc && buoc !== 0">
            <UButton label="▶ Chạy" color="primary" size="lg" :disabled="!!lyDoKhoaBuoc" :loading="dangGui" @click="chay" />
          </UTooltip>
          <UTooltip v-if="buoc === 1 && coPhanLoai"
                    :text="`PHAN_LOAI_DAT.xlsx của phiên ${dot} — quy chủ chữ đỏ, thửa đã có hồ sơ vàng cả dòng — mở trên Google Sheets (chỉ xem, tự cập nhật vài phút một lần)`">
            <UButton label="Mở danh sách phân loại" :icon="bieuTuong('open_in_new')" color="neutral" variant="outline" size="lg"
                     :loading="moPhanLoai.dang.value" @click="moPhanLoai.chay()" />
          </UTooltip>
          <UTooltip v-if="buoc === 1 && coPhanLoai" text="Cho Gmail khác xem Google Sheet danh sách phân loại của phiên">
            <UButton label="Chia sẻ" :icon="bieuTuong('share')" color="neutral" variant="outline" size="lg" @click="hopChiaSe = true" />
          </UTooltip>
          <ChiaSeSheet v-if="hopChiaSe" v-model:open="hopChiaSe" :dia-ban-id="diaBanId" :nguon="chiaSePhanLoai(diaBanId, dot)"
                       :tieu-de="`Chia sẻ danh sách phân loại ${dot} trên Google Sheets`" :mo-ta="MO_TA_CHIA_SE" />
        </div>
      </section>

      <!-- 5. kết quả lần chạy gần nhất -->
      <KetQuaBuoc0 v-if="buoc === 0 && kqBuoc0" :kq="kqBuoc0.kq" :phien="kqBuoc0.phien" />
      <KetQuaBuoc1 v-if="buoc === 1 && viecKq && !dangChay" :viec="viecKq" />
    </template>

    <ViecMayTho :dia-ban-id="diaBanId" :loai="['buoc_1', 'buoc_2']" :lan-nap="lanNap" tieu-de="Bước 1 và Bước 2 đã chạy trên máy chủ"
                trong="Chưa chạy Bước 1 nào trên máy chủ." @xong="sauViec" @ds="docViec" />

    <section class="flex flex-col gap-2">
      <p class="text-sm font-medium">Kết quả phiên {{ dot }} trên máy chủ</p>
      <BangDuLieu :cot="COT_KQ" :dong="ketQuaPhien" khoa-dong="duong" :nhan-dong="t => t.duong" :dang-tai="dangTai" :co-trang="0" khong-tim
                  trong="Phiên này chưa có file kết quả trên máy chủ.">
        <template #o-thao_tac="{ dong }">
          <div class="flex justify-end">
            <UButton label="Tải về" :icon="bieuTuong('tai')" color="neutral" variant="outline" size="xs" :loading="dangTaiVe === dong.duong"
                     :aria-label="`Tải về ${dong.duong}`" @click="taiVe.chay(dong)" />
          </div>
        </template>
      </BangDuLieu>
    </section>

    <!-- 6. log: nhật ký lần chạy Bước 1 gần nhất -->
    <UCollapsible v-model:open="moLog">
      <UButton label="Log" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
      <template #content>
        <div class="flex flex-col gap-2 pt-2">
          <UAlert v-if="loiNk" color="error" variant="subtle" :description="loiNk" />
          <LogView :dong="nk.dong" :cao="520" :cho-tai="nk.dong.length > 0" :trong="viecLog ? 'Chưa có log của lần chạy này.' : '(chưa có)'" />
        </div>
      </template>
    </UCollapsible>

    <UModal v-model:open="moHoi" title="Thay file đã có trên máy chủ?" :ui="{ content: 'max-w-md' }">
      <template #body>
        <p class="text-sm">
          Máy chủ đã có file cùng tên: <strong>{{ trungTen.join(', ') }}</strong>. Tải lên sẽ thay file cũ — Bước 1 chạy sau đó đọc file mới.
        </p>
      </template>
      <template #footer>
        <div class="flex w-full flex-wrap justify-end gap-2">
          <UButton label="Không tải" color="neutral" variant="outline" @click="choHoi = []" />
          <UButton v-if="chuaCo.length" :label="NUT_CHI_MOI" color="neutral" variant="outline" @click="taiLen.chay(chuaCo)" />
          <UButton label="Thay file cũ" color="warning" @click="taiLen.chay([...choHoi])" />
        </div>
      </template>
    </UModal>
  </div>
</template>
