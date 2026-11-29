<script setup lang="ts">
// Cột đơn đã lưu của trang Nhập đơn trên máy chủ trung tâm (15/11/2026, GĐ7): đơn ĐKĐĐ đã ký mà điện thoại Bá Nin Quét (lô đơn) gửi qua Internet
// vào máy chủ trung tâm (trung_tam/routers/don_dkdd.py — docs/may-chu-trung-tam.md mục 5m). Cột Theo ngày; mỗi đơn:
// mở PDF đơn / CCCD (tải bằng fetch có Authorization rồi mở URL blob), Hủy; In cả ngày (một PDF in hai mặt do máy chủ ghép); Chuyển vào
// OCR đơn ĐKĐĐ (việc OCR mỗi thôn cho máy thợ). Tự cập nhật theo luồng sự kiện `don_dkdd`. 16/11/2026: form của trang (đặt trên danh
// sách này) Lưu lên máy chủ được; đơn có chữ ký điện thoại ký bù chờ ghép (POST /don/{id}/chu-ky-cho) → nút Ghép chữ ký: dựng lại đơn
// bằng dữ liệu đã lưu kèm chữ ký, giữ ngày lưu (…/nhap-don/dung-don) rồi gọi /ky-bu. Họ tên, mã, thôn là dữ liệu: chỉ hiện
// bằng {{ }}.
// 16/11/2026 (người dùng gửi ảnh trang Nhập đơn: "cái layout phải như thế này chứ ?"): danh sách thành CỘT TRÁI cạnh form (thu gọn
// được, độ rộng nhớ): ô tìm mã / họ tên (GET /don/tim), Ghép
// điện thoại, Theo ngày, đơn của ngày (bấm mở PDF đơn; chuột phải: CCCD, Ghép chữ ký, Hủy), dòng tổng có In cả ngày + Chuyển vào OCR.
// Trước đó là khối rộng cả trang dưới form — trang dài, cả trang cuộn, khung xem trước bị đẩy khỏi màn hình.
// 17/11/2026 — bản web sửa được đơn đã lưu như cột Theo ngày của chế độ trên máy (prop suaDuoc): bấm một đơn còn sửa được (đã lưu, chưa
// chuyển vào OCR — don-tt.ts: suaDuocDon; đơn điện thoại gửi được từ lượt ba) → phát `mo`, trang nạp đơn vào form (POST …/nhap-don/mo-da-luu)
// rồi Lưu lên máy chủ = Lưu thay đổi đúng đơn đó; đơn đang sửa tô nền (dangSua). PDF đơn mở bằng nút PDF cuối hàng (và menu chuột phải);
// đơn không sửa được (đã chuyển) bấm vẫn mở PDF như trước. Hủy đơn đang sửa → phát `daXoa` (trang về Đơn mới).
// 17/11/2026 — nút Đối chiếu chủ: hộp DoiChieuChu.vue, nguồn máy chủ trung tâm (diaBan).
// 17/11/2026 (người dùng: "các user làm đơn thì chỉ xem được của họ, admin có thể xem tổng hợp của tất cả user, để có thể in ra") — máy
// chủ chỉ trả đơn do chính người đang đăng nhập lưu (mục cột ghi "Đơn của bạn"); quản trị viên (`xem_tat_ca`) thấy đơn của mọi người,
// dòng phụ của mỗi đơn có tên người làm, ô Người làm lọc theo một người — danh sách, tìm, In cả ngày, Chuyển vào OCR đều theo ô đó.
// 24/11/2026 (người dùng: "Cùng địa bàn xem và sửa hồ sơ của nhau ở tiếp nhận và nhập đơn, không xoá"): máy chủ trả đơn của mọi người
// ở địa bàn cho mọi người (`xem_tat_ca` luôn true) — ai cũng thấy tên người làm, ô Người làm; Hủy đơn chỉ hiện với đơn `xoa_duoc`
// (người lưu + quản trị viên).
// Cùng ngày (người dùng gửi ảnh nút Ghép điện thoại ở cột này: "chuyển sang góc phải gần nút đổi chỗ 2 khung"): nút Ghép điện thoại
// nằm ở hàng nút trên khung xem trước của trang (pages/nhap_don.vue gọi `moGhep` qua ref); cột chỉ còn nút đó khi trang không có form
// (prop coNutGhep — chưa có địa bàn trên máy này).
// 18/11/2026: chỉ đơn làm ở trang Nhập đơn (bảng don_dkdd) — hồ sơ phiên OCR đơn ddk_<thôn> chỉ hiện ở trang Rà soát OCR. Đơn đã
// chuyển vào OCR cũng bấm nạp vào form được (như sổ đơn trên máy; máy chủ nhắc kết quả OCR đã có không tự đổi).
// 18/11/2026 (người dùng: "chuột phải vào đơn để preview đơn, không hiển thị ở đây"; "chuột phải vào từng đơn để xuất file thủ công"):
// bỏ nút PDF cuối hàng đơn; menu chuột phải thêm Xem PDF đơn / CCCD, Xuất Word (.docx) (GET /dia-ban/{id}/nhap-don/da-luu/{đơn}/word —
// dựng trên máy chủ từ dữ liệu đã lưu), Xuất PDF (tải "<Mã> - GCN.pdf").
// 18/11/2026 — Hủy đơn có cả ở đơn đã chuyển vào OCR (như Xóa đơn trên máy): máy chủ gỡ phần của đơn ở OCR (dòng rà soát Loại bỏ) rồi hủy.
// 18/11/2026 (phím tắt, như cột đơn đã lưu trên máy — phim-cot-don.ts): ↑ ↓ giữa ô tìm và các hàng đơn, Enter mở đơn; `/` vào ô tìm.
// 29/11/2026 (người dùng chốt 28/11: chỉ dùng component Nuxt UI v4): các hàng đơn là UListbox (trước là nút tự dựng, mỗi hàng một
// UContextMenu) — bấm / Enter mở đơn như cũ, ↑ ↓ giữa các hàng do UListbox làm; một UContextMenu chung cho cả danh sách, đơn của menu là
// hàng vừa chuột phải (hoặc hàng đang có con trỏ khi bấm phím Menu / Shift + F10 — chonDonMenu). Đơn đang sửa tô bằng lớp `chon` chứ
// không v-model: Reka dời con trỏ vào hàng được chọn mỗi lần giá trị đổi không do bấm (Đơn mới → con trỏ nhảy khỏi form).
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import type { DiaBanTtDung } from '../../api/dia-ban-tt'
import { thongBao } from '../../api/thong-bao'
import { layPhien, ngheSuKien, trungTam } from '../../api/trung-tam'
import { bieuTuong } from '../../bieu-tuong'
import { type MaGhep, nhanNgay } from '../tiep_nhan/trung-tam'
import CotTheoNgay from '../chung/CotTheoNgay.vue'
import { idHang, KHONG_TYPEAHEAD, khoaDs, mucGiu, MUC_XEM_CCCD, MUC_XEM_PDF, MUC_XUAT_PDF, MUC_XUAT_WORD, tieuDeXem, UI_DS_COT, veHang,
  type XemPdf } from './da-luu'
import LichSu from '../lich_su/LichSu.vue'
import { phamViDiaBan, type PhamVi } from '../lich_su/lich-su'
import DoiChieuChu from './DoiChieuChu.vue'
import { usePhimCotDon } from './phim-cot-don'
import { blobSangB64, cauBamDon, cauInNgay, type DonTt, duongInNgay, kyBuDonTt, luaChonNguoiLam, MOI_NGUOI, type NguoiLam, suaDuocDon,
  thamNguoiLam } from './don-tt'

interface DsDon {
  hom_nay: string; ngay: string; cac_ngay: { ngay: string; so: number }[]; ds: DonTt[]
  tong: { don: number; thua: number; thieu_cccd: number; thieu_chu_ky: number; chua_chuyen: number; ngoai_ds?: number | null }; su_kien_id: number
  /** Quản trị viên: thấy đơn của mọi người; nguoi_lam = những người có đơn ở địa bàn + số đơn của ngày đang xem. */
  xem_tat_ca?: boolean; nguoi_lam?: NguoiLam[]
}

// xemTrongTrang (18/11/2026): trang có khung xem trước → Xem PDF / bấm đơn không sửa được (trong app) thì phát `xem` để trang hiện
// PDF ở khung bên phải; không có (trang chưa có form) thì mở thẻ mới như trước.
const props = defineProps<{ db: DiaBanTtDung; suaDuoc?: boolean; dangSua?: string; coNutGhep?: boolean; xemTrongTrang?: boolean }>()
const emit = defineEmits<{ loi: [string]; mo: [id: string]; daXoa: [id: string]; xem: [x: XemPdf] }>()
const ds = ref<DsDon | null>(null)
const ngay = ref('')
const dangGhi = ref(false)
const hoi = ref<'' | 'chuyen' | number>('')               // số = id đơn đang hỏi Hủy
const ghep = ref<MaGhep | null>(null)
const moDoiChieu = ref(false)
const diaBan = computed(() => props.db.tt.diaBanId)
const donHuy = computed(() => (typeof hoi.value === 'number' ? ds.value?.ds.find(d => d.id === hoi.value) ?? null : null))

// ---- ô Người làm (mọi người / một người) — lọc danh sách, tìm, In cả ngày, Chuyển vào OCR
const NHAN_NGUOI_LAM = 'Người làm'
const MUC_CUA_BAN = 'Đơn của bạn · theo ngày'
const CAU_CUA_BAN = 'Chỉ hiện đơn do bạn lưu (kể cả đơn điện thoại bạn ghép gửi). Quản trị viên xem được đơn của mọi người.'
const nguoi = ref(MOI_NGUOI)
const xemTatCa = computed(() => !!ds.value?.xem_tat_ca)
const luaChonNguoi = computed(() => luaChonNguoiLam(ds.value?.nguoi_lam))
const thamNguoi = computed(() => thamNguoiLam(nguoi.value))
// Mục xổ của nút Người làm (đánh dấu người đang chọn; số trong ngoặc: đơn của ngày đang xem) và tên đang chọn cho chú thích rê chuột.
const mucNguoi = computed(() => [luaChonNguoi.value.map(m => ({
  label: m.label, type: 'checkbox' as const, checked: nguoi.value === m.value, onSelect: () => { nguoi.value = m.value },
}))])
const tenNguoiChon = computed(() => luaChonNguoi.value.find(m => m.value === nguoi.value)?.label ?? 'Mọi người')
// Số liệu ở dòng đáy cột (biểu tượng + số — 20/11/2026): đơn, thửa luôn hiện; thiếu CCCD, chưa ký, ngoài DS phân khai chỉ khi > 0.
const soLieu = computed(() => {
  const t = ds.value?.tong
  if (!t) return []
  return [
    { ten: 'don', bieu_tuong: 'description', so: t.don, cau: `${t.don} đơn`, cam: false },
    { ten: 'thua', bieu_tuong: 'grid_on', so: t.thua, cau: `${t.thua} thửa`, cam: false },
    { ten: 'cccd', bieu_tuong: 'id_card', so: t.thieu_cccd, cau: `${t.thieu_cccd} đơn thiếu CCCD`, cam: true },
    { ten: 'ky', bieu_tuong: 'ky', so: t.thieu_chu_ky, cau: `${t.thieu_chu_ky} đơn chưa ký`, cam: true },
    { ten: 'ngoai', bieu_tuong: 'wrong_location', so: t.ngoai_ds ?? 0, cau: `${t.ngoai_ds ?? 0} thửa ngoài danh sách phân khai Bước 1`, cam: true },
  ].filter(m => !m.cam || m.so > 0)
})
const tenNguoiLoc = computed(() => ds.value?.nguoi_lam?.find(n => String(n.id) === nguoi.value)?.ten ?? '')

function baoLoi(e: unknown) {
  const cau = e instanceof LoiApi ? e.loi : 'Máy chủ trung tâm báo lỗi — thử lại.'
  thongBao(cau, 'error')
  if (e instanceof LoiApi && (e.status === 0 || e.status === 401)) emit('loi', cau)
}

let lan = 0
async function nap() {
  if (diaBan.value == null) return
  const l = ++lan
  try {
    const d = await trungTam.get<DsDon>(`/api/v1/dia-ban/${diaBan.value}/don`, { ngay: ngay.value || undefined, nguoi: thamNguoi.value })
    if (l !== lan) return
    ds.value = d
    emit('loi', '')
    batNghe(d.su_kien_id)
  } catch (e) {
    if (l === lan) baoLoi(e)
  }
}
let dung: (() => void) | null = null
let hen: ReturnType<typeof setTimeout> | undefined
function batNghe(tu: number) {
  if (dung) return
  dung = ngheSuKien(tu, sk => {
    if (sk.doi_tuong !== 'don_dkdd' || sk.dia_ban_id !== diaBan.value) return
    clearTimeout(hen)
    hen = setTimeout(() => { void nap() }, 400)
  })
}
watch(diaBan, () => { dung?.(); dung = null; ds.value = null; ngay.value = ''; nguoi.value = MOI_NGUOI; void nap() }, { immediate: true })
watch(nguoi, () => { void nap() })
onBeforeUnmount(() => { dung?.(); clearTimeout(hen) })

function chonNgay(n: string) { ngay.value = n; void nap() }

/** Mở PDF (đơn / CCCD / In cả ngày) ở tab mới: tải bằng fetch (cần Authorization) rồi URL blob. */
async function moPdf(duong: string) {
  const tab = window.open('', '_blank')
  try {
    const url = URL.createObjectURL(await trungTam.blob(duong))
    if (tab) tab.location.href = url
    else window.location.assign(url)
    setTimeout(() => URL.revokeObjectURL(url), 120_000)
  } catch (e) {
    tab?.close()
    baoLoi(e)
  }
}

async function ghi(viec: () => Promise<unknown>, xong: string) {
  dangGhi.value = true
  try {
    await viec()
    thongBao(xong, 'success')
    await nap()
  } catch (e) { baoLoi(e) } finally { dangGhi.value = false }
}
function xacNhan() {
  const v = hoi.value
  hoi.value = ''
  if (v === 'chuyen' && ds.value) {
    const than = { ngay: ds.value.ngay, ...(thamNguoi.value ? { nguoi: Number(thamNguoi.value) } : {}) }
    void ghi(() => trungTam.post(`/api/v1/dia-ban/${diaBan.value}/don/chuyen`, than), 'Đã chuyển đơn vào OCR — máy thợ chạy Bước 4 đơn ĐKĐĐ')
  } else if (typeof v === 'number') {
    const d = ds.value?.ds.find(x => x.id === v)
    if (d) void ghi(async () => { await trungTam.del(`/api/v1/don/${d.id}`, { phien_ban: d.phien_ban }); emit('daXoa', String(d.id)) }, 'Đã hủy đơn')
  }
}
const duongPdf = (d: DonTt) => `/api/v1/don/${d.id}/tep/don`
/** Bấm một đơn: đơn còn sửa được (bản web) → trang nạp vào form; không thì mở PDF đơn như trước. */
function bamDon(d: DonTt) {
  if (suaDuocDon(d, !!props.suaDuoc)) emit('mo', String(d.id))
  else if (d.tep.don) xemTep(tieuDeXem(d.ho_ten, d.ma, 'don'), duongPdf(d))
}
async function moGhep() {
  try {
    const p = await layPhien()
    ghep.value = await trungTam.post<MaGhep>('/api/v1/ma-ghep', { dia_ban_id: diaBan.value, goc: p?.may_chu, trang: 'chup' })
  } catch (e) { baoLoi(e) }
}
defineExpose({ nap, moGhep })
// Ghép chữ ký điện thoại gửi (ký bù) vào đơn đã lưu: dựng lại đơn trên máy bằng dữ liệu đã lưu (form.than) kèm chữ ký, giữ ngày lưu
const dangGhep = ref<number | null>(null)
async function ghepChuKy(d: DonTt) {
  if (diaBan.value == null || dangGhep.value != null) return
  dangGhep.value = d.id
  try {
    // dựng lại bằng dữ liệu đã lưu, giữ ngày in trên đơn (form.ngay_don — bản web giữ từ 17/11/2026; đơn cũ hơn → ngày lưu): don-tt.ts
    const chuKy = await blobSangB64(await trungTam.blob(`/api/v1/don/${d.id}/tep/chu_ky_cho`))
    const r = await kyBuDonTt(diaBan.value, d.id, { chu_ky: chuKy })
    thongBao(`Đã ghép chữ ký vào đơn ${d.ma} — đơn giữ ngày ${nhanNgay(r.ngay)}`, 'success')
    await nap()
  } catch (e) { baoLoi(e) } finally { dangGhep.value = null }
}
const TEN_MAU: Record<string, string> = { dat_o: 'Đất ở', nn1: 'NN', nnN: 'NNNT' }

// ---- cột: thu gọn (nhớ theo trình duyệt), kéo khe đổi độ rộng, ô tìm, các ngày — components/chung/CotTheoNgay.vue (20/11/2026; độ rộng chung
// với cột đơn đã lưu của chế độ trên máy — da-luu.ts)
const KHOA_THU = 'gtdd_nd_tt_thu'
const NUT_THU = 'Thu gọn cột đơn trên máy chủ'
const NUT_MO = 'Mở cột đơn trên máy chủ theo ngày'
const cot = ref<InstanceType<typeof CotTheoNgay> | null>(null)
const khung = computed(() => cot.value?.goc ?? null)
const { phimCot } = usePhimCotDon(khung, () => { if (cot.value?.thu) cot.value.datThu(false); return nextTick() })
const cacNgay = computed(() => ds.value?.cac_ngay.map(n => ({ ...n, nhan: nhanNgay(n.ngay) })) ?? null)
const soHomNay = computed(() => ds.value?.cac_ngay.find(n => n.ngay === ds.value!.hom_nay)?.so ?? 0)

// ---- tìm theo mã / họ tên trên mọi ngày (GET /dia-ban/{id}/don/tim), trễ 300 ms sau lần gõ cuối
const tim = ref('')
const ketQuaTim = ref<DonTt[] | null>(null)
let henTim: ReturnType<typeof setTimeout> | undefined
let lanTim = 0
watch([tim, diaBan, nguoi], ([v]) => {
  clearTimeout(henTim)
  ketQuaTim.value = null
  if (!v.trim() || diaBan.value == null) return
  const l = ++lanTim
  henTim = setTimeout(async () => {
    try {
      const r = await trungTam.get<{ ds: DonTt[] }>(`/api/v1/dia-ban/${diaBan.value}/don/tim`, { tu: v.trim(), nguoi: thamNguoi.value })
      if (l === lanTim) ketQuaTim.value = r.ds
    } catch (e) { if (l === lanTim) baoLoi(e) }
  }, 300)
})
onBeforeUnmount(() => clearTimeout(henTim))

/** Dòng phụ của một đơn: giờ (ngày khi là kết quả tìm) · người làm (quản trị viên đang xem mọi người) · thôn · số thửa · điều còn
 *  thiếu / trạng thái. */
function nhanPhu(d: DonTt): string {
  return [tim.value.trim() ? nhanNgay(d.ngay_luu) : d.gio, thamNguoi.value ? '' : d.nguoi_lam ?? '', d.thon, `${d.so_thua} thửa`,
    !d.co_chu_ky && !d.chu_ky_cho ? 'chưa ký' : '',
    d.chu_ky_cho ? 'chữ ký chờ ghép' : '', !d.co_gt ? 'thiếu CCCD' : '', d.ky_bu_luc ? 'ký bù' : '', d.trang_thai === 'da_chuyen' ? 'đã chuyển' : '']
    .filter(Boolean).join(' · ')
}
/** Xem một PDF: trong khung bên phải của trang (xemTrongTrang) hoặc thẻ mới. */
function xemTep(tieu_de: string, duong: string) {
  if (props.xemTrongTrang) emit('xem', { tieu_de, lay: () => trungTam.blob(duong) })
  else void moPdf(duong)
}
/** Tải một file về máy (tên do máy chủ đặt); lỗi → thông báo. */
async function taiVeTep(duong: string, ten: string) {
  try { await trungTam.taiFile(duong, ten) } catch (e) { baoLoi(e) }
}
const MUC_SUA = 'Sửa đơn'
const CAU_HUY_DA_CHUYEN = 'Đơn đã chuyển vào OCR: kết quả OCR của đơn được gỡ khỏi phiên (dòng rà soát thành Loại bỏ).'
function cauDon(d: DonTt): string {
  return [d.ho_ten, d.ma, d.nguoi_lam ? `${NHAN_NGUOI_LAM}: ${d.nguoi_lam}` : '', cauBamDon(d, !!props.suaDuoc)].filter(Boolean).join('\n')
}
const duongIn = computed(() => duongInNgay(diaBan.value ?? 0, ds.value?.ngay ?? '', nguoi.value))
const cauIn = computed(() => cauInNgay(xemTatCa.value, tenNguoiLoc.value))
// lịch sử của một đơn (chỉ xem) — khung Lịch sử dùng chung
const lichSuDon = ref<{ ma: string; phamVi: PhamVi[] } | null>(null)
const moLichSu = ref(false)
function xemLichSu(d: DonTt) {
  if (diaBan.value == null) return
  lichSuDon.value = { ma: d.ma, phamVi: phamViDiaBan(diaBan.value, { loai: 'don', ma: d.ma, don_id: d.id }) }
  moLichSu.value = true
}
function mucChuotPhai(d: DonTt) {
  return [
    ...(suaDuocDon(d, !!props.suaDuoc) ? [{ label: MUC_SUA, icon: bieuTuong('edit'), onSelect: () => { emit('mo', String(d.id)) } }] : []),
    ...(d.tep.don ? [{ label: MUC_XEM_PDF, icon: bieuTuong('picture_as_pdf'), onSelect: () => { xemTep(tieuDeXem(d.ho_ten, d.ma, 'don'), duongPdf(d)) } }] : []),
    ...(d.tep.cccd ? [{ label: MUC_XEM_CCCD, icon: bieuTuong('description'), onSelect: () => { xemTep(tieuDeXem(d.ho_ten, d.ma, 'cccd'), `/api/v1/don/${d.id}/tep/cccd`) } }] : []),
    { label: MUC_XUAT_WORD, icon: bieuTuong('description'),
      onSelect: () => { void taiVeTep(`/api/v1/dia-ban/${diaBan.value}/nhap-don/da-luu/${d.id}/word`, 'Don_dang_ky.docx') } },
    ...(d.tep.don ? [{ label: MUC_XUAT_PDF, icon: bieuTuong('tai'), onSelect: () => { void taiVeTep(duongPdf(d), `${d.ma} - GCN.pdf`) } }] : []),
    ...(d.chu_ky_cho ? [{ label: 'Ghép chữ ký', icon: bieuTuong('edit'), onSelect: () => { void ghepChuKy(d) } }] : []),
    { label: 'Lịch sử', icon: bieuTuong('lich_su'), onSelect: () => { xemLichSu(d) } },
    // đơn đã chuyển vào OCR cũng hủy được (18/11/2026 — như Xóa đơn trên máy): máy chủ gỡ phần của đơn ở OCR trước
    ...(d.trang_thai !== 'huy' && d.xoa_duoc !== false
      ? [{ label: 'Hủy đơn', icon: bieuTuong('delete'), color: 'error' as const, onSelect: () => { hoi.value = d.id } }] : []),
  ]
}
// ---- hàng của UListbox: đơn của ngày hoặc kết quả tìm; bấm / Enter → bamDon
const dsDon = computed(() => (ds.value ? (tim.value.trim() ? ketQuaTim.value ?? [] : ds.value.ds) : []))
const nhoMucDon = new Map()
const mucDon = computed(() => mucGiu(dsDon.value, d => `dl-hang${props.dangSua && String(d.id) === props.dangSua ? ' chon' : ''}`,
  (d, lop) => ({ id: d.id, don: d, ...KHONG_TYPEAHEAD, class: lop, onSelect: () => { bamDon(d) } }), nhoMucDon))
// danh sách đổi (luồng sự kiện, đổi ngày, tìm) → dựng lại UListbox (khoaDs); con trỏ đang ở một hàng thì về đúng đơn đó
const khoaDon = computed(() => khoaDs(dsDon.value))
watch(khoaDon, () => {
  const id = idHang(document.activeElement)
  if (id != null) setTimeout(() => veHang(cot.value?.goc, id), 0)            // sau lượt tô hàng đầu của Reka lúc dựng (da-luu.ts)
})
// menu chuột phải: đơn theo id (luồng sự kiện đổi / bỏ đơn khi menu đang mở → mục menu dùng bản mới; đơn mất thì đóng menu)
const idMenu = ref<number | null>(null)
const donMenu = computed(() => dsDon.value.find(d => d.id === idMenu.value) ?? null)
const moMenu = ref(false)
watch(donMenu, d => {
  if (d || !moMenu.value) return
  moMenu.value = false
  thongBao('Đơn vừa đổi trên máy chủ, không còn trong danh sách — menu đã đóng.', 'warning')
})
/** Trước khi menu chuột phải mở: đơn của hàng dưới chuột (phím Menu: hàng đang có con trỏ); ngoài mọi hàng → không mở menu. */
function chonDonMenu(e: MouseEvent) {
  const id = idHang(e.target)
  idMenu.value = dsDon.value.some(d => d.id === id) ? id : null
  if (idMenu.value == null) e.stopPropagation()
}
</script>

<template>
  <CotTheoNgay ref="cot" v-model:tim="tim" :khoa-thu="KHOA_THU" :nut-thu="NUT_THU" :nut-mo="NUT_MO" nhan-tim="Tìm mã, họ tên"
               nhan-tim-day-du="Tìm đơn trên máy chủ theo mã hoặc họ tên" cau-tim="Tìm đơn đã lưu trên máy chủ theo mã hoặc họ tên trên mọi ngày"
               :cac-ngay="cacNgay" :ngay-chon="ds?.ngay" don-vi="đơn đã lưu" :muc-ngay="xemTatCa ? 'Theo ngày' : MUC_CUA_BAN"
               :muc-ngay-title="xemTatCa ? undefined : CAU_CUA_BAN" :so-ray="ds ? soHomNay : null" :cau-ray="`Hôm nay đã lưu ${soHomNay} đơn`"
               @keydown="phimCot" @chon-ngay="chonNgay">
    <template #tren>
      <UButton v-if="coNutGhep" label="Ghép điện thoại" :icon="bieuTuong('smartphone')" color="neutral" variant="ghost" size="xs" class="self-start"
               title="Mã QR cho Bá Nin Quét: chụp CCCD, ký cho đơn đang nhập, ký bù, gửi lô đơn lên máy chủ" @click="moGhep" />
    </template>
    <!-- 20/11/2026 (người dùng: "làm tương tự phần tìm kiếm và xem này" như trang Tiếp nhận): Người làm là nút biểu tượng nhóm cùng hàng
         ô tìm, bấm xổ danh sách; đang lọc một người thì nút tô nền, rê chuột xem đang chọn ai -->
    <template #canh-tim>
      <UDropdownMenu v-if="ds && xemTatCa" :items="mucNguoi" :content="{ align: 'end' }" :ui="{ content: 'min-w-56 max-h-96 overflow-auto' }">
        <UTooltip :text="`${NHAN_NGUOI_LAM}: ${tenNguoiChon} — xem, tìm, in và chuyển đơn của người đó`">
          <UButton :icon="bieuTuong('group')" :aria-label="`${NHAN_NGUOI_LAM}: ${tenNguoiChon}`" color="neutral"
                   :variant="nguoi === MOI_NGUOI ? 'ghost' : 'soft'" />
        </UTooltip>
      </UDropdownMenu>
    </template>
    <template v-if="ds">
      <p v-if="tim.trim() && ketQuaTim && !ketQuaTim.length" class="dl-trong-chu">Không có đơn nào có mã hoặc họ tên chứa “{{ tim.trim() }}”.</p>
      <p v-else-if="!tim.trim() && !ds.ds.length" class="dl-trong-chu">{{ ds.ngay === ds.hom_nay ? 'Hôm nay chưa có đơn nào — Lưu lên máy chủ ở form, hoặc điện thoại gửi lô đơn.' : 'Ngày này không còn đơn nào.' }}</p>
      <!-- mỗi đơn (hàng UListbox): bấm / Enter → sửa (bản web, đơn còn sửa được) hoặc mở PDF đơn; chuột phải (phím Menu / Shift + F10):
           Sửa đơn, mở PDF đơn / CCCD, Xuất, Ghép chữ ký, Lịch sử, Hủy đơn — một menu chung, đơn của menu chọn ở chonDonMenu -->
      <UContextMenu v-if="mucDon.length" v-model:open="moMenu" :items="donMenu ? mucChuotPhai(donMenu) : []">
        <div @contextmenu.capture="chonDonMenu">
          <UListbox :key="khoaDon" :items="mucDon" by="id" selection-behavior="replace" :highlight-on-hover="false" aria-label="Đơn đã lưu"
                    :ui="UI_DS_COT">
            <template #item="{ item: { don: d } }">
              <div class="dl-mo" :class="{ 'con-thieu': !d.co_chu_ky || !d.co_gt }" :title="cauDon(d)" :data-hang="d.id">
                <span class="dl-ten">
                  <strong>{{ d.ho_ten || '(chưa có họ tên)' }}</strong>
                  <small class="dl-loai" :title="`Loại đơn: ${TEN_MAU[d.mau] ?? d.mau}`">{{ TEN_MAU[d.mau] ?? d.mau }}</small>
                </span>
                <span>{{ d.ma }}</span>
                <small>{{ nhanPhu(d) }}</small>
              </div>
              <!-- nút trong hàng: bấm / Enter / Space không đi tiếp lên hàng (không mở đơn); phím khác (Alt + N, Ctrl + S, Esc) như thường.
                   Không là điểm dừng Tab (nút trong role option): bàn phím dùng mục Ghép chữ ký của menu chuột phải -->
              <span v-if="d.chu_ky_cho" class="flex self-center" @click.stop @keydown.enter.space.stop>
                <UTooltip :text="`Ghép chữ ký ${d.chu_ky_cho_boi || 'điện thoại'} gửi (ký bù) — dựng lại đơn kèm chữ ký, giữ ngày lưu`">
                  <UButton :icon="bieuTuong('edit')" size="xs" :loading="dangGhep === d.id" :disabled="dangGhep != null" tabindex="-1"
                           aria-label="Ghép chữ ký" @click="ghepChuKy(d)" />
                </UTooltip>
              </span>
            </template>
          </UListbox>
        </div>
      </UContextMenu>
    </template>
    <template #day>
      <template v-if="tim.trim()">{{ (ketQuaTim ?? []).length }} đơn trên mọi ngày</template>
      <template v-else-if="ds">
        <!-- 20/11/2026 (người dùng: "có thể dùng icon thay vì text"): số liệu của ngày là biểu tượng + số, tên ở chú thích rê chuột (soLieu);
             thiếu CCCD / chưa ký / ngoài DS phân khai (thửa trên đơn không có trong danh sách phân khai Bước 1 — chu_don.dem_ngoai_ds) tô
             cam, chỉ hiện khi > 0 -->
        <span class="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 tabular-nums">
          <UTooltip v-for="m in soLieu" :key="m.ten" :text="m.cau">
            <span class="inline-flex items-center gap-0.5" :class="{ thieu: m.cam }" :aria-label="m.cau">
              <UIcon :name="bieuTuong(m.bieu_tuong)" class="size-4 shrink-0" />{{ m.so }}
            </span>
          </UTooltip>
        </span>
        <span class="flex gap-1">
          <UTooltip :text="cauIn">
            <UButton :icon="bieuTuong('print')" color="neutral" variant="ghost" size="xs" aria-label="In cả ngày" :disabled="!ds.ds.length"
                     @click="moPdf(duongIn)" />
          </UTooltip>
          <!-- 20/11/2026 (người dùng: "chuyển xuống chỗ nút in cả ngày và chỉ hiện icon thôi") — trước ở dưới ô tìm, có chữ -->
          <UTooltip text="Đối chiếu chủ — thửa có Thông tin chủ trong danh sách phân loại khác họ tên trên đơn đã lưu">
            <UButton :icon="bieuTuong('compare_arrows')" color="neutral" variant="ghost" size="xs" aria-label="Đối chiếu chủ" @click="moDoiChieu = true" />
          </UTooltip>
          <UTooltip text="Chuyển vào OCR — đơn đã lưu của ngày vào OCR đơn ĐKĐĐ (máy thợ chạy Bước 4)">
            <UButton :icon="bieuTuong('drive_file_move')" color="neutral" variant="ghost" size="xs" aria-label="Chuyển vào OCR"
                     :disabled="!ds.tong.chua_chuyen || dangGhi" @click="hoi = 'chuyen'" />
          </UTooltip>
        </span>
      </template>
    </template>
    <template #sau>
      <LichSu v-if="lichSuDon" v-model:open="moLichSu" :tieu-de="`Lịch sử — đơn ${lichSuDon.ma}`" :pham-vi="lichSuDon.phamVi" />
      <DoiChieuChu v-if="moDoiChieu && diaBan != null" v-model:open="moDoiChieu" :dia-ban="diaBan" />

      <UModal :open="hoi !== ''" :title="hoi === 'chuyen' ? 'Chuyển đơn vào OCR?' : 'Hủy đơn?'" :ui="{ content: 'max-w-md' }" @update:open="(v: boolean) => { if (!v) hoi = '' }">
        <template #body>
          <p v-if="hoi === 'chuyen'" class="text-sm">Chuyển {{ ds?.tong.chua_chuyen }} đơn đã lưu{{ tenNguoiLoc ? ` của ${tenNguoiLoc}` : '' }} ngày {{ ds ? nhanNgay(ds.ngay) : '' }} vào OCR đơn ĐKĐĐ — máy
            thợ tải đơn về thư mục đơn đã ký của từng thôn rồi chạy Bước 4.</p>
          <p v-else-if="donHuy" class="text-sm">Hủy đơn <code>{{ donHuy.ma }}</code> ({{ donHuy.ho_ten }})? File đơn vẫn giữ trên máy chủ.{{
            donHuy.trang_thai === 'da_chuyen' ? ` ${CAU_HUY_DA_CHUYEN}` : '' }}</p>
        </template>
        <template #footer>
          <div class="flex w-full justify-end gap-2">
            <UButton :label="hoi === 'chuyen' ? 'Hủy' : 'Không hủy'" color="neutral" variant="ghost" @click="hoi = ''" />
            <UButton :label="hoi === 'chuyen' ? 'Chuyển' : 'Hủy đơn'" :color="hoi === 'chuyen' ? 'primary' : 'error'" @click="xacNhan" />
          </div>
        </template>
      </UModal>
      <UModal :open="!!ghep" title="Ghép điện thoại với máy chủ trung tâm" :ui="{ content: 'max-w-sm' }" @update:open="(v: boolean) => { if (!v) ghep = null }">
        <template #body>
          <div v-if="ghep" class="flex flex-col items-center gap-3 text-sm">
            <img v-if="ghep.qr" :src="ghep.qr" alt="Mã QR ghép nối" class="size-56">
            <p>Quét mã bằng camera điện thoại để chụp CCCD và ký trên trình duyệt (mã dùng một lần, hạn 10 phút). Trang đó còn có Ký bù đơn
              đã lưu và Tripod.</p>
          </div>
        </template>
        <template #footer>
          <div class="flex w-full justify-end"><UButton label="Xong" @click="ghep = null" /></div>
        </template>
      </UModal>
    </template>
  </CotTheoNgay>
</template>

<style scoped>
/* Khung cột, các ngày, hàng, dòng đáy: components/chung/CotTheoNgay.vue. Riêng cột máy chủ: mã đơn chữ đều nét, cỡ nhỏ hơn họ tên. */
.dl-mo span { font-family: var(--font-mono, ui-monospace, monospace); font-size: 12px; }
.dl-mo .dl-ten { font-family: inherit; font-size: 13px; }
</style>
