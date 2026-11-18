<script setup lang="ts">
// Trang Nhập đơn khi Nơi làm = Máy chủ trung tâm (15/11/2026, GĐ7): đơn ĐKĐĐ đã ký mà điện thoại Bá Nin Quét (lô đơn) gửi qua Internet
// vào máy chủ trung tâm (trung_tam/routers/don_dkdd.py — docs/may-chu-trung-tam.md mục 5m). Cột Theo ngày như trang trên máy; mỗi đơn:
// mở PDF đơn / CCCD (tải bằng fetch có Authorization rồi mở URL blob), Hủy; In cả ngày (một PDF in hai mặt do máy chủ ghép); Chuyển vào
// OCR đơn ĐKĐĐ (việc OCR mỗi thôn cho máy thợ). Tự cập nhật theo luồng sự kiện `don_dkdd`. 16/11/2026: form của trang (đặt trên danh
// sách này) Lưu lên máy chủ được; đơn có chữ ký điện thoại ký bù chờ ghép (POST /don/{id}/chu-ky-cho) → nút Ghép chữ ký: dựng lại đơn
// trên máy bằng dữ liệu đã lưu kèm chữ ký, giữ ngày lưu (/api/nhap-don/dung-don) rồi gọi /ky-bu. Họ tên, mã, thôn là dữ liệu: chỉ hiện
// bằng {{ }}.
// 16/11/2026 (người dùng gửi ảnh trang Nhập đơn trên máy: "cái layout phải như thế này chứ ?"): danh sách thành CỘT TRÁI cạnh form như
// cột đơn đã lưu của chế độ trên máy (DonDaLuu.vue — cùng lớp CSS, cùng độ rộng nhớ, thu gọn được): ô tìm mã / họ tên (GET /don/tim), Ghép
// điện thoại, Theo ngày, đơn của ngày (bấm mở PDF đơn; chuột phải: CCCD, Ghép chữ ký, Hủy), dòng tổng có In cả ngày + Chuyển vào OCR.
// Trước đó là khối rộng cả trang dưới form — trang dài, cả trang cuộn, khung xem trước bị đẩy khỏi màn hình.
// 17/11/2026 — bản web sửa được đơn đã lưu như cột Theo ngày của chế độ trên máy (prop suaDuoc): bấm một đơn còn sửa được (đã lưu, chưa
// chuyển vào OCR — don-tt.ts: suaDuocDon; đơn điện thoại gửi được từ lượt ba) → phát `mo`, trang nạp đơn vào form (POST …/nhap-don/mo-da-luu)
// rồi Lưu lên máy chủ = Lưu thay đổi đúng đơn đó; đơn đang sửa tô nền (dangSua). PDF đơn mở bằng nút PDF cuối hàng (và menu chuột phải);
// đơn không sửa được (đã chuyển) bấm vẫn mở PDF như trước. Hủy đơn đang sửa → phát `daXoa` (trang về Đơn mới).
// 17/11/2026 — nút Đối chiếu chủ như cột đơn đã lưu trên máy (DonDaLuu.vue): cùng hộp DoiChieuChu.vue, nguồn máy chủ trung tâm (diaBan).
// 17/11/2026 (người dùng: "các user làm đơn thì chỉ xem được của họ, admin có thể xem tổng hợp của tất cả user, để có thể in ra") — máy
// chủ chỉ trả đơn do chính người đang đăng nhập lưu (mục cột ghi "Đơn của bạn"); quản trị viên (`xem_tat_ca`) thấy đơn của mọi người,
// dòng phụ của mỗi đơn có tên người làm, ô Người làm lọc theo một người — danh sách, tìm, In cả ngày, Chuyển vào OCR đều theo ô đó.
// Cùng ngày (người dùng gửi ảnh nút Ghép điện thoại ở cột này: "chuyển sang góc phải gần nút đổi chỗ 2 khung"): nút Ghép điện thoại
// nằm ở hàng nút trên khung xem trước của trang (pages/nhap_don.vue gọi `moGhep` qua ref); cột chỉ còn nút đó khi trang không có form
// (prop coNutGhep — chưa có địa bàn trên máy này).
// 18/11/2026 (người dùng: "dựa vào data, những ngày cũ hơn thì gom vào 1 ngày, những ngày mới thì cập nhật cho đúng"): quản trị viên
// (Mọi người) thấy thêm hồ sơ đơn của các phiên OCR đơn ddk_<thôn> (mọi thôn, như đơn) dưới đơn của ngày — HangHoSoDdk.vue: bấm → tải
// kết quả đọc đã đổi sang ô nhập (GET /api/v1/ho-so-ddk/{id}/form) rồi phát `napHoSo`, trang nạp vào form như đơn mới; chuột phải: xem
// PDF (GET /api/v1/ho-so-ddk/{id}/tep/…); mục "Trước 17.11" gom hồ sơ không rõ ngày tới / tới trước 17.11. Đơn đã chuyển vào OCR
// cũng bấm nạp vào form được (18/11/2026 — như sổ đơn trên máy; máy chủ nhắc kết quả OCR đã có không tự đổi).
// 18/11/2026 (người dùng: "chuột phải vào đơn để preview đơn, không hiển thị ở đây"; "chuột phải vào từng đơn để xuất file thủ công"):
// bỏ nút PDF cuối hàng đơn; menu chuột phải thêm Xem PDF đơn / CCCD, Xuất Word (.docx) (GET /dia-ban/{id}/nhap-don/da-luu/{đơn}/word —
// dựng trên máy chủ từ dữ liệu đã lưu), Xuất PDF (tải "<Mã> - GCN.pdf").
// 18/11/2026 — Hủy đơn có cả ở đơn đã chuyển vào OCR (như Xóa đơn trên máy): máy chủ gỡ phần của đơn ở OCR (dòng rà soát Loại bỏ) rồi hủy.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import type { NoiLamDung } from '../../api/noi-lam'
import { thongBao } from '../../api/thong-bao'
import { layPhien, ngheSuKien, trungTam } from '../../api/trung-tam'
import { bieuTuong } from '../../bieu-tuong'
import { type MaGhep, nhanNgay } from '../tiep_nhan/trung-tam'
import { docRongCot, ghiRongCot, kepRongCot, MUC_XEM_CCCD, MUC_XEM_PDF, MUC_XUAT_PDF, MUC_XUAT_WORD, RONG_COT_MAC_DINH, tieuDeXem,
  type XemPdf } from './da-luu'
import DoiChieuChu from './DoiChieuChu.vue'
import HangHoSoDdk from './HangHoSoDdk.vue'
import { type FormHoSo, type HoSoDdk, nhanMucNgay } from './ho-so-ddk'
import { blobSangB64, cauBamDon, cauInNgay, type DonTt, duongInNgay, kyBuDonTt, luaChonNguoiLam, MOI_NGUOI, type NguoiLam, suaDuocDon,
  thamNguoiLam } from './don-tt'

interface DsDon {
  hom_nay: string; ngay: string; cac_ngay: { ngay: string; so: number; nhan?: string }[]; ds: DonTt[]; ho_so?: HoSoDdk[]
  tong: { don: number; thua: number; thieu_cccd: number; thieu_chu_ky: number; chua_chuyen: number; ho_so?: number }; su_kien_id: number
  /** Quản trị viên: thấy đơn của mọi người; nguoi_lam = những người có đơn ở địa bàn + số đơn của ngày đang xem. */
  xem_tat_ca?: boolean; nguoi_lam?: NguoiLam[]
}

// xemTrongTrang (18/11/2026): trang có khung xem trước → Xem PDF / bấm đơn không sửa được (trong app) thì phát `xem` để trang hiện
// PDF ở khung bên phải; không có (trang chưa có form) thì mở thẻ mới như trước.
const props = defineProps<{ nl: NoiLamDung; suaDuoc?: boolean; dangSua?: string; coNutGhep?: boolean; xemTrongTrang?: boolean; hoSoMo?: string }>()
const emit = defineEmits<{ loi: [string]; mo: [id: string]; daXoa: [id: string]; xem: [x: XemPdf]; napHoSo: [r: FormHoSo, id: string, goc: XemPdf] }>()
const ds = ref<DsDon | null>(null)
const ngay = ref('')
const dangGhi = ref(false)
const hoi = ref<'' | 'chuyen' | number>('')               // số = id đơn đang hỏi Hủy
const ghep = ref<MaGhep | null>(null)
const moDoiChieu = ref(false)
const diaBan = computed(() => props.nl.tt.diaBanId)
const donHuy = computed(() => (typeof hoi.value === 'number' ? ds.value?.ds.find(d => d.id === hoi.value) ?? null : null))

// ---- quản trị viên: ô Người làm (mọi người / một người) — lọc danh sách, tìm, In cả ngày, Chuyển vào OCR
const NHAN_NGUOI_LAM = 'Người làm'
const MUC_CUA_BAN = 'Đơn của bạn · theo ngày'
const CAU_CUA_BAN = 'Chỉ hiện đơn do bạn lưu (kể cả đơn điện thoại bạn ghép gửi). Quản trị viên xem được đơn của mọi người.'
const nguoi = ref(MOI_NGUOI)
const xemTatCa = computed(() => !!ds.value?.xem_tat_ca)
const luaChonNguoi = computed(() => luaChonNguoiLam(ds.value?.nguoi_lam))
const thamNguoi = computed(() => thamNguoiLam(nguoi.value))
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

// ---- cột: thu gọn (nhớ theo trình duyệt), kéo khe đổi độ rộng (chung với cột đơn đã lưu của chế độ trên máy — da-luu.ts)
const KHOA_THU = 'gtdd_nd_tt_thu'
const NUT_THU = 'Thu gọn cột đơn trên máy chủ'
const NUT_MO = 'Mở cột đơn trên máy chủ theo ngày'
const KEO_RONG = 'Kéo để đổi độ rộng cột; nhấp đúp về mặc định'
const thu = ref((() => { try { return localStorage.getItem(KHOA_THU) === '1' } catch { return false } })())
function datThu(v: boolean) {
  thu.value = v
  try { localStorage.setItem(KHOA_THU, v ? '1' : '0') } catch { /* trình duyệt chặn lưu */ }
  window.dispatchEvent(new Event('resize'))               // khung form / xem trước tính lại bề rộng
}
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
  e.preventDefault()
  khe.setPointerCapture?.(e.pointerId)
  khe.addEventListener('pointermove', di)
  khe.addEventListener('pointerup', tha)
  khe.addEventListener('pointercancel', tha)
}
function datRong(px: number) {
  rong.value = ghiRongCot(px)
  window.dispatchEvent(new Event('resize'))
}
const soHomNay = computed(() => ds.value?.cac_ngay.find(n => n.ngay === ds.value!.hom_nay)?.so ?? 0)

// ---- tìm theo mã / họ tên trên mọi ngày (GET /dia-ban/{id}/don/tim), trễ 300 ms sau lần gõ cuối
const tim = ref('')
const ketQuaTim = ref<DonTt[] | null>(null)
const ketQuaHoSo = ref<HoSoDdk[]>([])
let henTim: ReturnType<typeof setTimeout> | undefined
let lanTim = 0
watch([tim, diaBan, nguoi], ([v]) => {
  clearTimeout(henTim)
  ketQuaTim.value = null
  ketQuaHoSo.value = []
  if (!v.trim() || diaBan.value == null) return
  const l = ++lanTim
  henTim = setTimeout(async () => {
    try {
      const r = await trungTam.get<{ ds: DonTt[]; ho_so?: HoSoDdk[] }>(`/api/v1/dia-ban/${diaBan.value}/don/tim`,
        { tu: v.trim(), nguoi: thamNguoi.value })
      if (l === lanTim) { ketQuaTim.value = r.ds; ketQuaHoSo.value = r.ho_so ?? [] }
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
const hoSoHien = computed(() => (tim.value.trim() ? ketQuaHoSo.value : ds.value?.ho_so ?? []))
/** Xem một PDF: trong khung bên phải của trang (xemTrongTrang) hoặc thẻ mới. */
function xemTep(tieu_de: string, duong: string) {
  if (props.xemTrongTrang) emit('xem', { tieu_de, lay: () => trungTam.blob(duong) })
  else void moPdf(duong)
}
const moHoSo = (h: HoSoDdk, loai: 'don' | 'cccd') => xemTep(tieuDeXem(h.ho_ten, h.ma, loai), `/api/v1/ho-so-ddk/${h.id}/tep/${loai}`)
/** Bấm một hồ sơ OCR: kết quả đọc đã đổi sang ô nhập → trang nạp vào form như đơn mới; kèm bản quét gốc (đơn + CCCD — loại `ca`) để
 *  khung bên phải hiện thay bản xem trước dựng từ form (18/11/2026). */
async function napHoSo(h: HoSoDdk) {
  try {
    emit('napHoSo', await trungTam.get<FormHoSo>(`/api/v1/ho-so-ddk/${h.id}/form`), String(h.id),
      { tieu_de: tieuDeXem(h.ho_ten, h.ma, 'ca'), lay: () => trungTam.blob(`/api/v1/ho-so-ddk/${h.id}/tep/ca`) })
  } catch (e) { baoLoi(e) }
}
/** Tải một file về máy (tên do máy chủ đặt); lỗi → thông báo. */
async function taiVeTep(duong: string, ten: string) {
  try { await trungTam.taiFile(duong, ten) } catch (e) { baoLoi(e) }
}
const taiHoSo = (h: HoSoDdk) => taiVeTep(`/api/v1/ho-so-ddk/${h.id}/tep/don`, `${h.ma} - GCN.pdf`)
const MUC_SUA = 'Sửa đơn'
const CAU_HUY_DA_CHUYEN = 'Đơn đã chuyển vào OCR: kết quả OCR của đơn được gỡ khỏi phiên (dòng rà soát thành Loại bỏ).'
function cauDon(d: DonTt): string {
  return [d.ho_ten, d.ma, d.nguoi_lam ? `${NHAN_NGUOI_LAM}: ${d.nguoi_lam}` : '', cauBamDon(d, !!props.suaDuoc)].filter(Boolean).join('\n')
}
const duongIn = computed(() => duongInNgay(diaBan.value ?? 0, ds.value?.ngay ?? '', nguoi.value))
const cauIn = computed(() => cauInNgay(xemTatCa.value, tenNguoiLoc.value))
function mucChuotPhai(d: DonTt) {
  return [
    ...(suaDuocDon(d, !!props.suaDuoc) ? [{ label: MUC_SUA, icon: bieuTuong('edit'), onSelect: () => { emit('mo', String(d.id)) } }] : []),
    ...(d.tep.don ? [{ label: MUC_XEM_PDF, icon: bieuTuong('picture_as_pdf'), onSelect: () => { xemTep(tieuDeXem(d.ho_ten, d.ma, 'don'), duongPdf(d)) } }] : []),
    ...(d.tep.cccd ? [{ label: MUC_XEM_CCCD, icon: bieuTuong('description'), onSelect: () => { xemTep(tieuDeXem(d.ho_ten, d.ma, 'cccd'), `/api/v1/don/${d.id}/tep/cccd`) } }] : []),
    { label: MUC_XUAT_WORD, icon: bieuTuong('description'),
      onSelect: () => { void taiVeTep(`/api/v1/dia-ban/${diaBan.value}/nhap-don/da-luu/${d.id}/word`, 'Don_dang_ky.docx') } },
    ...(d.tep.don ? [{ label: MUC_XUAT_PDF, icon: bieuTuong('tai'), onSelect: () => { void taiVeTep(duongPdf(d), `${d.ma} - GCN.pdf`) } }] : []),
    ...(d.chu_ky_cho ? [{ label: 'Ghép chữ ký', icon: bieuTuong('edit'), onSelect: () => { void ghepChuKy(d) } }] : []),
    // đơn đã chuyển vào OCR cũng hủy được (18/11/2026 — như Xóa đơn trên máy): máy chủ gỡ phần của đơn ở OCR trước
    ...(d.trang_thai !== 'huy' ? [{ label: 'Hủy đơn', icon: bieuTuong('delete'), color: 'error' as const, onSelect: () => { hoi.value = d.id } }] : []),
  ]
}
</script>

<template>
  <div class="dl-cot" :class="{ thu }" :style="{ '--dl-rong': rong + 'px' }">
    <div v-if="thu" class="dl-ray">
      <UTooltip :text="NUT_MO">
        <UButton :icon="bieuTuong('mo_thanh_ben')" color="neutral" variant="ghost" size="sm" :aria-label="NUT_MO" @click="datThu(false)" />
      </UTooltip>
      <span v-if="ds" class="dl-so" :title="`Hôm nay đã lưu ${soHomNay} đơn`">{{ soHomNay }}</span>
    </div>
    <div v-else class="dl-trong">
      <div class="flex items-center gap-1">
        <UInput v-model="tim" :icon="bieuTuong('search')" placeholder="Tìm mã, họ tên" aria-label="Tìm đơn trên máy chủ theo mã hoặc họ tên"
                title="Tìm đơn đã lưu trên máy chủ theo mã hoặc họ tên trên mọi ngày" class="min-w-0 flex-1" />
        <UTooltip :text="NUT_THU">
          <UButton :icon="bieuTuong('thu_thanh_ben')" color="neutral" variant="ghost" size="sm" :aria-label="NUT_THU" @click="datThu(true)" />
        </UTooltip>
      </div>
      <UButton v-if="coNutGhep" label="Ghép điện thoại" :icon="bieuTuong('smartphone')" color="neutral" variant="ghost" size="xs" class="self-start"
               title="Mã QR cho Bá Nin Quét: chụp CCCD, ký cho đơn đang nhập, ký bù, gửi lô đơn lên máy chủ" @click="moGhep" />
      <UButton label="Đối chiếu chủ" :icon="bieuTuong('compare_arrows')" color="neutral" variant="ghost" size="xs" class="self-start"
               title="Thửa có Thông tin chủ trong danh sách phân loại khác họ tên trên đơn đã lưu" @click="moDoiChieu = true" />
      <template v-if="ds">
        <USelect v-if="xemTatCa" v-model="nguoi" :items="luaChonNguoi" size="sm" :aria-label="NHAN_NGUOI_LAM"
                 :title="`${NHAN_NGUOI_LAM}: xem, tìm, in và chuyển đơn của mọi người hoặc của một người (số trong ngoặc: đơn của ngày đang xem)`" />
        <p class="dl-muc" :title="xemTatCa ? undefined : CAU_CUA_BAN">{{ xemTatCa ? 'Theo ngày' : MUC_CUA_BAN }}</p>
        <div class="dl-ngay-ds">
          <button v-for="n in ds.cac_ngay" :key="n.ngay" type="button" class="dl-ngay" :class="{ chon: !tim.trim() && n.ngay === ds.ngay }"
                  :title="`${n.so} đơn đã lưu / hồ sơ phiên OCR đơn`" @click="chonNgay(n.ngay)">
            <UIcon :name="bieuTuong('calendar_month')" /><strong>{{ nhanMucNgay(n, nhanNgay) }}</strong><em>{{ n.so }}</em>
          </button>
        </div>
        <p v-if="tim.trim()" class="dl-muc">Kết quả tìm</p>
        <div class="dl-ds">
          <p v-if="tim.trim() && ketQuaTim && !ketQuaTim.length && !ketQuaHoSo.length" class="dl-trong-chu">Không có đơn nào có mã hoặc họ tên chứa “{{ tim.trim() }}”.</p>
          <p v-else-if="!tim.trim() && !ds.ds.length && !hoSoHien.length" class="dl-trong-chu">{{ ds.ngay === ds.hom_nay ? 'Hôm nay chưa có đơn nào — Lưu lên máy chủ ở form, hoặc điện thoại gửi lô đơn.' : 'Ngày này không còn đơn nào.' }}</p>
          <!-- mỗi đơn: bấm → sửa (bản web, đơn còn sửa được) hoặc mở PDF đơn; nút PDF cuối hàng (bản web); chuột phải (phím Menu /
               Shift + F10): Sửa đơn, mở PDF đơn / CCCD, Ghép chữ ký, Hủy đơn -->
          <UContextMenu v-for="d in (tim.trim() ? ketQuaTim ?? [] : ds.ds)" :key="d.id" :items="mucChuotPhai(d)">
            <div class="dl-hang" :class="{ chon: !!dangSua && String(d.id) === dangSua }">
              <button type="button" class="dl-mo" :class="{ 'con-thieu': !d.co_chu_ky || !d.co_gt }" :title="cauDon(d)" @click="bamDon(d)">
                <span class="dl-ten">
                  <strong>{{ d.ho_ten || '(chưa có họ tên)' }}</strong>
                  <small class="dl-loai" :title="`Loại đơn: ${TEN_MAU[d.mau] ?? d.mau}`">{{ TEN_MAU[d.mau] ?? d.mau }}</small>
                </span>
                <span>{{ d.ma }}</span>
                <small>{{ nhanPhu(d) }}</small>
              </button>
              <UTooltip v-if="d.chu_ky_cho" :text="`Ghép chữ ký ${d.chu_ky_cho_boi || 'điện thoại'} gửi (ký bù) — dựng lại đơn kèm chữ ký, giữ ngày lưu`">
                <UButton :icon="bieuTuong('edit')" size="xs" class="self-center" :loading="dangGhep === d.id" :disabled="dangGhep != null"
                         aria-label="Ghép chữ ký" @click="ghepChuKy(d)" />
              </UTooltip>
            </div>
          </UContextMenu>
          <template v-if="hoSoHien.length">
            <p class="dl-muc">Hồ sơ phiên OCR đơn · {{ hoSoHien.length }}</p>
            <HangHoSoDdk v-for="h in hoSoHien" :key="h.id" :h="h" :nhan-ngay="tim.trim() ? nhanMucNgay({ ngay: h.khoa }, nhanNgay) : undefined"
                         :chon="hoSoMo === String(h.id)" @nap="napHoSo(h)" @mo="l => moHoSo(h, l)" @tai="taiHoSo(h)" />
          </template>
        </div>
        <div class="dl-day">
          <template v-if="tim.trim()">{{ (ketQuaTim ?? []).length }} đơn{{ ketQuaHoSo.length ? ` · ${ketQuaHoSo.length} hồ sơ OCR` : '' }} trên mọi ngày</template>
          <template v-else>
            <span v-if="ds.tong.don || !ds.tong.ho_so">{{ ds.tong.don }} đơn · {{ ds.tong.thua }} thửa</span>
            <span v-if="ds.tong.ho_so">{{ ds.tong.ho_so }} hồ sơ OCR</span>
            <span v-if="ds.tong.thieu_cccd" class="thieu">thiếu CCCD: {{ ds.tong.thieu_cccd }}</span>
            <span v-if="ds.tong.thieu_chu_ky" class="thieu">chưa ký: {{ ds.tong.thieu_chu_ky }}</span>
            <span class="flex gap-1">
              <UTooltip :text="cauIn">
                <UButton :icon="bieuTuong('print')" color="neutral" variant="ghost" size="xs" aria-label="In cả ngày" :disabled="!ds.ds.length"
                         @click="moPdf(duongIn)" />
              </UTooltip>
              <UTooltip text="Chuyển vào OCR — đơn đã lưu của ngày vào OCR đơn ĐKĐĐ (máy thợ chạy Bước 4)">
                <UButton :icon="bieuTuong('drive_file_move')" color="neutral" variant="ghost" size="xs" aria-label="Chuyển vào OCR"
                         :disabled="!ds.tong.chua_chuyen || dangGhi" @click="hoi = 'chuyen'" />
              </UTooltip>
            </span>
          </template>
        </div>
      </template>
    </div>

    <div v-if="!thu" class="dl-khe" :title="KEO_RONG" @pointerdown="keo" @dblclick="datRong(RONG_COT_MAC_DINH)" />

    <DoiChieuChu v-if="moDoiChieu && diaBan != null" v-model:open="moDoiChieu" :dia-ban="diaBan" />

    <UModal :open="hoi !== ''" :title="hoi === 'chuyen' ? 'Chuyển đơn vào OCR?' : 'Hủy đơn?'" :ui="{ content: 'max-w-md' }" @update:open="v => { if (!v) hoi = '' }">
      <template #body>
        <p v-if="hoi === 'chuyen'" class="text-sm">Chuyển {{ ds?.tong.chua_chuyen }} đơn đã lưu{{ tenNguoiLoc ? ` của ${tenNguoiLoc}` : '' }} ngày {{ ds ? nhanNgay(ds.ngay) : '' }} vào OCR đơn ĐKĐĐ — máy
          thợ tải đơn về thư mục đơn đã ký của từng thôn rồi chạy Bước 4.</p>
        <p v-else-if="donHuy" class="text-sm">Hủy đơn <code>{{ donHuy.ma }}</code> ({{ donHuy.ho_ten }})? File đơn vẫn giữ trên máy chủ.{{
          donHuy.trang_thai === 'da_chuyen' ? ` ${CAU_HUY_DA_CHUYEN}` : '' }}</p>
      </template>
      <template #footer>
        <div class="flex w-full justify-end gap-2">
          <UButton label="Thôi" color="neutral" variant="ghost" @click="hoi = ''" />
          <UButton :label="hoi === 'chuyen' ? 'Chuyển' : 'Hủy đơn'" :color="hoi === 'chuyen' ? 'primary' : 'error'" @click="xacNhan" />
        </div>
      </template>
    </UModal>
    <UModal :open="!!ghep" title="Ghép điện thoại với máy chủ trung tâm" :ui="{ content: 'max-w-sm' }" @update:open="v => { if (!v) ghep = null }">
      <template #body>
        <div v-if="ghep" class="flex flex-col items-center gap-3 text-sm">
          <img v-if="ghep.qr" :src="ghep.qr" alt="Mã QR ghép nối" class="size-56">
          <p>Quét mã bằng camera điện thoại để chụp CCCD và ký (mã dùng một lần, hạn 10 phút).</p>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full justify-end"><UButton label="Xong" @click="ghep = null" /></div>
      </template>
    </UModal>
  </div>
</template>

<style scoped>
/* Cột trái như cột đơn đã lưu của chế độ trên máy (DonDaLuu.vue — cùng lớp, cùng độ rộng nhớ): cao theo hai khung form / xem trước bên
   cạnh, nội dung đặt tuyệt đối để danh sách dài cuộn bên trong, không đẩy cao cả trang */
.dl-cot { position: relative; flex: 0 0 var(--dl-rong, 250px); min-width: 0; border: 1px solid var(--gtdd-vien); border-radius: 12px; }
.dl-cot.thu { flex-basis: 44px; }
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
.dl-hang { display: flex; gap: 4px; padding-right: 4px; border-radius: 8px; }
.dl-hang:hover { background: #f4f4f4; }
.dl-hang.chon { background: #ececec; }
.dl-mo { display: flex; flex: 1 1 0; min-width: 0; flex-direction: column; gap: 1px; padding: 7px 10px; text-align: left; font-size: 13px; }
.dl-mo strong, .dl-mo span, .dl-mo small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dl-mo strong { font-weight: 500; font-size: 14px; }
.dl-mo.con-thieu strong { color: #c2410c; }
.dl-mo span { color: #5d5d5d; font-family: var(--font-mono, ui-monospace, monospace); font-size: 12px; }
.dl-mo .dl-ten { display: flex; align-items: baseline; gap: 8px; color: inherit; font-family: inherit; font-size: 13px; }
.dl-ten strong { flex: 1 1 0; min-width: 0; }
.dl-ten small { flex: none; }
.dl-ten .dl-loai { padding: 0 6px; border: 1px solid #d9d9d9; border-radius: 999px; font-size: 11px; color: #5d5d5d; }
.dl-mo small { font-size: 12px; color: #8f8f8f; }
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
