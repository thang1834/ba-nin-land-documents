// Việc chạy ở MÁY THỢ qua máy chủ trung tâm (GĐ5 — trung_tam/routers/tho.py, docs/may-chu-trung-tam.md mục 5n): trang xếp việc (OCR Bước 4,
// Đổi tên theo mã GCN, đọc bản đồ DGN ở trang Quản trị → Bộ bản đồ), máy Windows quản trị đang chạy `python -m trung_tam.tho` nhận làm rồi trả kết quả lên;
// Bước 1 (18/11/2026), Bước 2 (thêm thửa vào sổ theo dõi — máy chủ tự xếp khi Bước 1 phân loại xong), Bước 5 (xuất báo cáo) và ghi
// sổ theo dõi nền do chính máy chủ chạy ngay (VIEC_MAY_CHU — trung_tam/lam_viec.py). Thuần
// TS, có test Vitest (tests/may-tho.test.ts); phần hiển thị ở ViecMayTho.vue và các khung *TrungTam.vue cùng thư mục.
import { LoiApi } from '../../api/client'
import { trungTam, type TuyChonDoc } from '../../api/trung-tam'
import { chu, dinhDangSo, type KhoaChu } from '../../ngon-ngu'
import type { ChiaSeSheet, NguonChiaSe } from '../so_theo_doi/nguon'
import { TRE_THU_HOI_URL_MS } from '../../thoi-gian'
import { nhanDongLoiBuoc1, nhanDongThongKeBuoc1, nhanLoiViec, nhanThongBaoViec } from './nhan-viec'
import { nhanLoiBuoc1, nhanLyDoRouter } from './nhan-may-tho'

export { nhanLoiViec, nhanThongBaoViec } from './nhan-viec'
import { SO_SHA_MOI_LO, SO_VIEC_GAN_NHAT, SO_VIEC_MAY_THO_TAI } from '../../gioi-han'

export type TrangThaiViec = 'cho' | 'dang_lam' | 'xong' | 'loi' | 'huy'
export interface ViecTho {
  id: number; loai: string; tham_so: Record<string, unknown>; trang_thai: TrangThaiViec; tien_do: number; thong_bao: string | null
  ket_qua: Record<string, unknown> | null; loi: string | null; qua_han: boolean; tao_luc: string | null; xong_luc: string | null
  bat_dau_luc?: string | null
}
export interface DonViQuet { loai: 'gcn' | 'ddk'; don_vi: string; so_tep: number; so_ho_so: number }
export interface TepCay { duong: string; sha256: string; co: number; phien_ban: number; sua_luc: string }
export interface ThuMucTho { goc: string; so_pdf: number; con: { ten: string; so_pdf: number }[] }
export interface MayThoDoiTen { id: number; ten: string; dung_cuoi_luc: string; thu_muc: ThuMucTho[] }

export const NHAN_LOAI: Record<string, KhoaChu> = {
  ocr: 'vmt.loai_ocr', buoc_1: 'vmt.loai_buoc_1', buoc_2: 'vmt.loai_buoc_2', doc_ban_do: 'vmt.loai_doc_ban_do',
  doi_ten_doc: 'vmt.loai_doi_ten_doc', doi_ten_doi: 'vmt.loai_doi_ten_doi', day_len: 'vmt.loai_day_len',
  // Việc nền máy chủ tự xếp (BO_QUA ở api/hang-viec.ts ẩn khỏi thanh bên) + Bước 5: vẫn có nhãn để moTa không hiện mã thô
  // khi việc lọt vào bảng/thông báo khác (i18n đợt 123, #1046).
  bao_cao: 'vmt.loai_bao_cao', cap_nhat_so: 'vmt.loai_cap_nhat_so', doc_bia: 'vmt.loai_doc_bia', do_gt: 'vmt.loai_do_gt',
  sheet_bcn: 'vmt.loai_sheet_bcn', xoa_anh: 'vmt.loai_xoa_anh', anh_trang: 'vmt.loai_anh_trang',
  anh_ra_soat: 'vmt.loai_anh_ra_soat', doc_phieu: 'vmt.loai_doc_phieu', anh_don: 'vmt.loai_anh_don',
}
export const NHAN_KIEU_BUOC_1: Record<string, KhoaChu> = {
  phan_loai: 'vmt.kieu_phan_loai', tach_thon: 'vmt.kieu_tach_thon', tach_thon_cu: 'vmt.kieu_tach_thon_cu',
}
export const NHIP_HOI_MS = 3000
/** Loại việc do máy làm việc CỦA MÁY CHỦ làm (= CAC_LOAI của trung_tam/lam_viec.py), không phải máy thợ — quá hạn thuê thì "Máy chủ
 *  ngừng giữa chừng" chứ không "Máy thợ mất liên lạc" (24/11/2026: Bước 5 kéo hồ sơ lâu bị gọi nhầm là máy thợ). */
export const VIEC_MAY_CHU = new Set(['buoc_1', 'buoc_2', 'bao_cao', 'cap_nhat_so', 'doc_bia', 'do_gt', 'sheet_bcn', 'xoa_anh'])
/** Việc của máy chủ có nhật ký gửi dần trong lúc chạy (trung_tam/buoc_1.py) — như việc ở máy thợ. */
const MAY_CHU_GUI_NHAT_KY = new Set(['buoc_1'])

export const dangMo = (v: ViecTho) => v.trang_thai === 'cho' || v.trang_thai === 'dang_lam'

/** Mô tả ngắn một việc theo tham số ("OCR Bước 4 — Thôn A (đơn ĐKĐĐ)"). */
export function moTa(v: ViecTho): string {
  const t = v.tham_so ?? {}
  const loai = NHAN_LOAI[v.loai] ? chu(NHAN_LOAI[v.loai]) : v.loai
  if (v.loai === 'ocr') {
    if (t.chi_tao_ra_soat) return chu('vmt.tao_lai_ra_soat', { ma: String(t.ma_phien ?? '') })
    const dv = String(t.don_vi ?? t.thon ?? '')
    const lo = t.lo && t.so_lo ? chu('vmt.lo', { lo: String(t.lo), so: String(t.so_lo) }) : ''
    return `${loai} — ${dv}${t.loai === 'ddk' || t.loai_ho_so === 'ddk' ? chu('vmt.don_ddk') : ''}${lo}`
  }
  if (v.loai === 'buoc_1') return `${loai} — ${NHAN_KIEU_BUOC_1[String(t.kieu)] ? chu(NHAN_KIEU_BUOC_1[String(t.kieu)]) : t.kieu}${t.tdp ? ` · ${String(t.tdp)}` : ''}`
  if (v.loai === 'doc_ban_do') {
    const dgn = Array.isArray(t.dgn) ? t.dgn.length : 0
    return loai + (dgn ? chu('vmt.bo_to', { bo: String(t.bo ?? ''), n: dgn }) : chu('vmt.bo_moi_to', { bo: String(t.bo ?? '') }))
  }
  if (v.loai === 'doi_ten_doc' || v.loai === 'doi_ten_doi') return `${loai} — ${t.duong_dan ? String(t.duong_dan) : [t.goc, t.thu_muc].filter(Boolean).join('/')}`
  if (v.loai === 'day_len' && t.tu_dong) return loai + chu('vmt.tu_chay')
  return loai
}

/** Câu trạng thái của một việc cho cột Trạng thái. */
export function cauTrangThai(v: ViecTho): string {
  const kq = v.ket_qua ?? {}
  if (v.trang_thai === 'cho') return chu(VIEC_MAY_CHU.has(v.loai) ? 'vmt.cho_may_chu' : 'vmt.cho_may_tho')
  if (v.trang_thai === 'dang_lam') {
    const tien = v.tien_do ? ` ${Math.round(v.tien_do)}%` : ''
    return `${chu(v.qua_han ? (VIEC_MAY_CHU.has(v.loai) ? 'vmt.may_chu_ngung' : 'vmt.may_tho_mat') : 'vmt.dang_lam')}${tien}${v.thong_bao ? ` — ${nhanThongBaoViec(v.thong_bao)}` : ''}`
  }
  if (v.trang_thai === 'huy') return chu('vmt.da_huy')
  if (v.trang_thai === 'loi') return chu('vmt.loi', { loi: nhanLoiViec(v.loi) }).trim()
  const giay = typeof kq.giay === 'number' ? chu('vmt.xong_trong', { tg: thoiGian(kq.giay) }) : ''
  const tren = kq.may ? chu('b1.tren_may', { may: String(kq.may) }) : ''
  return `${chu('vmt.xong')}${giay}${tren}${cauSo(kq)}${kq.canh_bao ? chu('vmt.co_canh_bao') : ''}`
}

/** Phần câu "xong" nói về sổ theo dõi: việc Bước 2 (thêm thửa, điền ô, xung đột nguồn) / Bước 1 phân loại đã xếp Bước 2. */
function cauSo(kq: Record<string, unknown>): string {
  const so = kq.so_theo_doi as { them?: number; sua?: number; so_moi?: boolean } | undefined
  if (so && typeof so === 'object') {
    const n = (x: number) => dinhDangSo(x)
    const y = []
    if (so.them) y.push(chu(so.so_moi ? 'vmt.tao_so' : 'vmt.them_so', { n: n(so.them) }))
    if (so.sua) y.push(chu('vmt.dien_o', { n: n(so.sua) }))
    const xd = Number((kq.xung_dot as { tong?: number } | undefined)?.tong ?? 0)
    if (xd) y.push(chu('vmt.xung_dot', { n: n(xd) }))
    return ` — ${y.length ? y.join(', ') : chu('vmt.so_du')}`
  }
  return kq.buoc_2 ? chu('vmt.xep_buoc_2') : ''
}

export function thoiGian(giay: number): string {
  if (giay < 60) return chu('b1.tg_giay', { n: giay })
  const p = Math.floor(giay / 60), g = giay % 60
  if (p < 60) return g ? chu('b1.tg_phut_giay', { p, g }) : chu('b1.tg_phut', { p })
  return chu('b1.tg_gio_phut', { h: Math.floor(p / 60), p: p % 60 })
}

/**
 * Việc của địa bàn thuộc các loại cho trước, mới nhất trước — bản GỌN (?gon=true): `ket_qua` không mang khóa nặng (kế hoạch đổi tên, hai
 * nhật ký, kết quả từng file — tên khóa đã bỏ ở `ket_qua.rut_gon`); cần đủ thì đọc một việc bằng motViec. `loai` null: mọi loại. Cần theo
 * dõi lâu thì dùng api/hang-viec.ts (đọc một lần rồi áp sự kiện), đừng hẹn giờ gọi hàm này.
 */
export async function dsViec(diaBanId: number, loai: string[] | null, gioiHan = SO_VIEC_MAY_THO_TAI): Promise<ViecTho[]> {
  const ds = await trungTam.get<ViecTho[]>(`/api/v1/dia-ban/${diaBanId}/viec`, { gioi_han: gioiHan, gon: true })
  return loai ? ds.filter(v => loai.includes(v.loai)).slice(0, SO_VIEC_GAN_NHAT) : ds
}
export const huyViec = (id: number) => trungTam.post<ViecTho>(`/api/v1/viec/${id}/huy`)
/** Một việc, `ket_qua` đầy đủ. */
export const motViec = (id: number) => trungTam.get<ViecTho>(`/api/v1/viec/${id}`)
/** `ket_qua` của việc có khóa `khoa` — kể cả khi danh sách gọn đã bỏ khóa đó (ghi trong `rut_gon`). */
export function coKetQua(v: ViecTho, khoa: string): boolean {
  const kq = v.ket_qua ?? {}
  return kq[khoa] != null || (Array.isArray(kq.rut_gon) && kq.rut_gon.includes(khoa))
}

/** Xếp việc; máy chủ báo việc cùng loại đang mở (409 da_co) → trả việc đó kèm cờ `daCo` để trang theo dõi nó, không báo lỗi. */
export async function xep(duong: string, than: unknown): Promise<{ viec: ViecTho; daCo: boolean }> {
  try {
    return { viec: await trungTam.post<ViecTho>(duong, than), daCo: false }
  } catch (e) {
    if (e instanceof LoiApi && e.ma === 'da_co' && e.than.hien_tai) return { viec: e.than.hien_tai as ViecTho, daCo: true }
    throw e
  }
}

// ---------------------------------------------------------------------------------------------- OCR Bước 4
export const dsDonViQuet = (diaBanId: number) => trungTam.get<DonViQuet[]>(`/api/v1/dia-ban/${diaBanId}/ho-so-quet`)
/** Xếp OCR một đơn vị; so_may > 1: máy chủ chia hồ sơ chưa OCR thành lô, mỗi lô một việc cho một máy thợ (trả việc lô 1 kèm cac_viec). */
/**
 * Xếp OCR một đơn vị; so_may > 1: máy chủ chia hồ sơ chưa OCR thành lô, mỗi lô một việc cho một máy thợ (trả việc lô 1 kèm cac_viec).
 * 18/11/2026: chỉ quản trị viên (403 chi_quan_tri_llm), việc nhắm máy thợ của người xếp — `ten_may` (lệnh ten_may của app) chọn máy thợ cùng
 * tên máy; `workers` = ô Hồ sơ xử lý song song (bỏ trống: máy thợ tự đặt); `sap_xep` false = bỏ tích Tự xếp hồ sơ vào thư mục riêng.
 */
export const xepOcr = (diaBanId: number, ts: { don_vi: string; loai: string; ghi_de: boolean; ke_ca_da_lam: boolean; so_may?: number; ocr_lai?: string[];
  ten_may?: string; workers?: number; sap_xep?: boolean }) =>
  xep(`/api/v1/dia-ban/${diaBanId}/ocr`, ts) as Promise<{ viec: ViecTho & { cac_viec?: ViecTho[] }; daCo: boolean }>
/** Quản trị viên xếp việc đẩy dữ liệu của địa bàn từ máy quản trị (nút ở trang Tiến độ, 28/11/2026): máy thợ có data/ chạy
 *  trung_tam/day_len.py; `ten_may` (lệnh ten_may của app) ưu tiên máy thợ cùng tên máy. Chưa có máy thợ nhận → 409 chua_co_may_tho. */
export const xepDayLen = (diaBanId: number, tenMay = '') => xep(`/api/v1/dia-ban/${diaBanId}/day-len`, { ten_may: tenMay })
/** Trần ô "Hồ sơ xử lý song song" (= TRAN_WORKERS của trung_tam/may_tho.py). */
export const WORKERS_TOI_DA = 16

// ---------------------------------------------------------------------------------------------- máy thợ của quản trị viên + 9router
/** Một máy thợ của người đang đăng nhập (GET /may-tho/cua-toi): tên máy nó báo, còn hỏi việc không, 9router của nó trả lời không. */
export interface MayThoCuaToi {
  id: number; ten: string; ten_may: string; hoat_dong: boolean; dung_cuoi_luc: string; may_nay: boolean
  llm: { ok: boolean; ly_do: string } | null
}
/** quan_tri false: người dùng thường — trang ẩn nút chạy OCR / công tắc model OCR. dich: máy thợ sẽ nhận việc gọi 9router; cau: vì sao chưa có. */
export interface TinhTrangMayTho { quan_tri: boolean; may: MayThoCuaToi[]; dich: MayThoCuaToi | null; cau: string }
/** cungMay (trang Chạy bước OCR): không có máy thợ của mình trên máy này thì nhận máy thợ cùng máy của quản trị viên khác (như Bước 4). */
export const tinhTrangMayTho = (tenMay: string, cungMay = false, tc?: TuyChonDoc) =>
  trungTam.get<TinhTrangMayTho>('/api/v1/may-tho/cua-toi', { ten_may: tenMay || undefined, cung_may: cungMay || undefined }, tc)
/** Dòng "9router trên máy này: …" của máy thợ đích (thay nút Kiểm kết nối OCR của bản trên máy). */
export function cau9Router(m: MayThoCuaToi | null): string {
  if (!m) return ''
  const tren = m.may_nay ? chu('vmt.tren_may_nay') : chu('vmt.tren_may_tho', { ten: m.ten })
  if (!m.llm) return chu('vmt.router_chua_bao', { tren })
  return m.llm.ok ? chu('vmt.router_san_sang', { tren })
    : chu('vmt.router_khong_ket_noi', { tren, ly_do: m.llm.ly_do ? ` (${nhanLyDoRouter(m.llm.ly_do)})` : '' })
}
/** Câu "Máy thợ nhận việc: …" cho trang Chạy bước OCR / Đổi tên của quản trị viên. */
export function cauMayDich(t: TinhTrangMayTho | null, tenMay: string): string {
  if (!t?.dich) return ''
  const m = t.dich
  return chu('vmt.nhan_viec', { ten: m.ten, ten_may: m.ten_may ? ` (${m.ten_may})` : '',
    duoi: m.may_nay ? chu('vmt.may_nay') : tenMay ? '' : chu('vmt.mo_app') })
}
/** Ô số liệu (Metric) máy chủ dựng như trang trên máy. */
export interface OSo { nhan: string; gia_tri: number; goi_y?: string }
/**
 * Bước 4 của một đơn vị trên máy chủ (GET /ocr/tinh-trang — cùng lõi với /api/luong-ocr/ho-so-don-vi và /don-dkdd của trang trên máy):
 * ô số Hồ sơ · Đã OCR · Chưa OCR xong · Đã làm · Có PDF mới · Chờ OCR, câu "lần này OCR …", Ép chạy lại hiện được không, hồ sơ OCR lại được;
 * đơn ĐKĐĐ: mã xã, file nằm rời.
 */
export interface TinhTrangOcr {
  loai: 'gcn' | 'ddk'; don_vi: string; phien: string; co_ho_so: boolean; co_the_ep: boolean; o_so?: OSo[]; cau?: string
  da_lam?: { co: boolean; ten: string; canh_bao: string }; ma_ocr_lai?: string[]; ma_pdf_moi?: string[]
  ma_xa?: string; so_roi?: number; roi?: string[]; thu_muc?: string
}
export const tinhTrangOcr = (diaBanId: number, t: { don_vi: string; loai: 'gcn' | 'ddk'; ghi_de: boolean; ke_ca_da_lam: boolean; ocr_lai: string[] }) =>
  trungTam.get<TinhTrangOcr>(`/api/v1/dia-ban/${diaBanId}/ocr/tinh-trang`, { don_vi: t.don_vi, loai: t.loai, ghi_de: t.ghi_de,
    ke_ca_da_lam: t.ke_ca_da_lam, ocr_lai: t.ocr_lai.length ? t.ocr_lai.join(',') : undefined })
/** Hồ sơ có PDF mới mà OCR lại được — nút "Chọn N hồ sơ có PDF mới" của ô OCR lại hồ sơ chọn. */
export const pdfMoiOcrLai = (t: TinhTrangOcr | null) => (t?.ma_pdf_moi ?? []).filter(m => (t?.ma_ocr_lai ?? []).includes(m))
/** Hồ sơ đang chọn OCR lại mà không còn OCR lại được (vừa OCR, đổi thôn) thì bỏ khỏi lựa chọn. */
export const locOcrLai = (chon: string[], t: TinhTrangOcr | null) => chon.filter(m => (t?.ma_ocr_lai ?? []).includes(m))
/** Phiên OCR của địa bàn trên máy chủ (ô Phiên cần dựng lại bảng rà soát); phiên của đơn vị đang chọn lên đầu. */
export async function dsPhienTaoLai(diaBanId: number, dauTien: string[] = []): Promise<string[]> {
  const ds = (await trungTam.get<{ ma: string }[]>(`/api/v1/dia-ban/${diaBanId}/phien-ocr`)).map(p => p.ma)
  return [...dauTien.filter(m => ds.includes(m)), ...ds.filter(m => !dauTien.includes(m))]
}
/** Chế độ Chỉ tạo lại bảng rà soát: máy thợ dựng bảng mới từ kết quả đã có của phiên (không OCR). */
export const xepTaoLai = (diaBanId: number, phien: string) => xep(`/api/v1/dia-ban/${diaBanId}/ocr/tao-lai`, { phien })
/** Câu báo sau khi xếp OCR. */
export function cauDaXepOcr(r: { viec: ViecTho & { cac_viec?: ViecTho[] }; daCo: boolean }): string {
  if (r.daCo) return chu('vmt.dang_cho_chay', { ten: moTa(r.viec) })
  const n = r.viec.cac_viec?.length ?? 1
  return n > 1 ? chu('vmt.chia_lo', { don_vi: String(r.viec.tham_so.don_vi ?? ''), n })
    : chu('vmt.da_xep', { ten: moTa(r.viec) })
}

// ---------------------------------------------------------------------------------------------- đưa tệp lên theo sha256
/** Cỡ tối đa một tệp tải lên kho của địa bàn (= CO_TEP_TOI_DA của trung_tam/routers/don_dkdd.py). */
export const CO_TEP_TOI_DA = 60 * 1024 * 1024
/** Đuôi file Bước 4 đọc được trong thư mục hồ sơ quét (PDF, ảnh trang). */
export const DUOI_HO_SO = ['.pdf', '.jpg', '.jpeg', '.png', '.tif', '.tiff']
export interface TepDua { duong: string; tep: Blob }
export interface TienDoDua { buoc: 'bam' | 'tai' | 'ghi'; xong: number; tong: number }

/**
 * File chọn bằng ô chọn thư mục (webkitRelativePath 'Thôn A/HS1/GCN.pdf') → thư mục đã chọn ('Thôn A') + file trong đó với đường dẫn tính
 * từ thư mục ấy ('HS1/GCN.pdf'); chọn từng file thì đường dẫn là tên file. Bỏ file / thư mục ẩn (tên bắt đầu bằng dấu chấm — như
 * day_len.liet_ke_nguon) và file không có đuôi trong `duoi` (đếm vào boQua).
 */
export function tepTrongThuMuc(files: ArrayLike<File>, duoi: string[]): { thuMuc: string; tep: TepDua[]; boQua: number } {
  let thuMuc = ''
  const tep: TepDua[] = []
  let boQua = 0
  for (const f of Array.from(files)) {
    const phan = ((f as File & { webkitRelativePath?: string }).webkitRelativePath || f.name).split('/').filter(Boolean)
    if (phan.length > 1) {
      const goc = phan.shift()!
      thuMuc ||= goc
    }
    if (phan.some(x => x.startsWith('.'))) continue
    if (!duoi.some(d => f.name.toLowerCase().endsWith(d))) { boQua++; continue }
    tep.push({ duong: phan.join('/'), tep: f })
  }
  tep.sort((a, b) => (a.duong < b.duong ? -1 : a.duong > b.duong ? 1 : 0))
  return { thuMuc, tep, boQua }
}

export async function sha256Tep(b: Blob): Promise<string> {
  const h = new Uint8Array(await crypto.subtle.digest('SHA-256', await b.arrayBuffer()))
  return Array.from(h, x => x.toString(16).padStart(2, '0')).join('')
}

/**
 * Tải tệp lên kho của địa bàn chỉ phần máy chủ chưa có (như day_len, docs/may-chu-trung-tam.md mục 5i): băm sha256 từng tệp, hỏi máy chủ
 * thiếu tệp nào (lô 500), tải phần thiếu (3 tệp một lúc) → {đường dẫn: sha256}, số tệp đã tải, số byte đã tải.
 */
export async function taiLenTheoSha(diaBanId: number, ds: TepDua[], bao: (t: TienDoDua) => void = () => {}):
  Promise<{ sha: Record<string, string>; daTai: number; byteTai: number }> {
  const sha: Record<string, string> = {}
  const tepCua = new Map<string, Blob>()
  for (const [i, t] of ds.entries()) {
    bao({ buoc: 'bam', xong: i, tong: ds.length })
    const s = await sha256Tep(t.tep)
    sha[t.duong] = s
    tepCua.set(s, t.tep)
  }
  const cacSha = [...tepCua.keys()]
  const thieu: string[] = []
  for (let i = 0; i < cacSha.length; i += SO_SHA_MOI_LO) {
    thieu.push(...(await trungTam.post<{ thieu: string[] }>(`/api/v1/dia-ban/${diaBanId}/tep/thieu`, { sha256: cacSha.slice(i, i + SO_SHA_MOI_LO) })).thieu)
  }
  let daTai = 0, byteTai = 0, ke = 0
  bao({ buoc: 'tai', xong: 0, tong: thieu.length })
  async function luong() {
    while (ke < thieu.length) {
      const s = thieu[ke++]!
      const b = tepCua.get(s)!
      await trungTam.guiTep(`/api/v1/dia-ban/${diaBanId}/tep/${s}`, b)
      daTai++
      byteTai += b.size
      bao({ buoc: 'tai', xong: daTai, tong: thieu.length })
    }
  }
  await Promise.all([luong(), luong(), luong()])
  bao({ buoc: 'ghi', xong: 0, tong: 1 })
  return { sha, daTai, byteTai }
}
export interface KetQuaDua { them: number; thay: number; giu: number }
/** Cỡ tối đa một file ZIP hồ sơ quét (= CO_ZIP_TOI_DA của trung_tam/ho_so_quet.py — trần thân yêu cầu của máy chủ). */
export const CO_ZIP_TOI_DA = 300 * 1024 * 1024
/**
 * Một file .zip hồ sơ quét của một đơn vị → máy chủ giải nén an toàn (lõi Bước 4 ingest.check_zip: '..', đường dẫn tuyệt đối, zip bomb;
 * chỉ PDF / ảnh, mỗi file ≤ 60 MB) vào hồ sơ quét của đơn vị. `bo_qua`: file trong ZIP không lấy (≤ 50) kèm lý do.
 */
export const duaZipHoSoQuet = (diaBanId: number, loai: 'gcn' | 'ddk', donVi: string, zip: File) =>
  trungTam.guiTep<KetQuaDua & { don_vi: string; so_tep: number; bo_qua: { ten: string; ly_do: string }[]; so_bo_qua: number }>(
    `/api/v1/dia-ban/${diaBanId}/ho-so-quet/zip`, zip, { don_vi: donVi.trim(), loai, ten: zip.name })
/** Thư mục hồ sơ quét chờ OCR của một đơn vị → máy chủ (tệp đã tải lên bằng taiLenTheoSha). */
export const duaHoSoQuet = (diaBanId: number, loai: 'gcn' | 'ddk', donVi: string, sha: Record<string, string>) =>
  trungTam.put<KetQuaDua & { don_vi: string; bo: number }>(`/api/v1/dia-ban/${diaBanId}/ho-so-quet`,
    { loai, don_vi: donVi.trim(), tep: Object.entries(sha).map(([duong, sha256]) => ({ duong, sha256 })) })
/** File .dgn của một bộ → cây tệp dau_vao/ban_do/<bộ>/ trên máy chủ (tên file giữ nguyên). */
export const duaDgn = (diaBanId: number, bo: string, sha: Record<string, string>) =>
  trungTam.put<KetQuaDua & { bo: string }>(`/api/v1/dia-ban/${diaBanId}/ban-do/dgn`,
    { bo, tep: Object.entries(sha).map(([ten, sha256]) => ({ ten, sha256 })) })
/** Câu tiến độ của taiLenTheoSha. */
export function cauTienDo(t: TienDoDua | null): string {
  if (!t) return ''
  if (t.buoc === 'bam') return chu('dhq.tien_doc', { xong: t.xong + 1, tong: t.tong })
  if (t.buoc === 'tai') return t.tong ? chu('dhq.tien_tai', { xong: t.xong, tong: t.tong }) : chu('dhq.tien_du')
  return chu('dhq.tien_ghi')
}
export const coMB = (byte: number) => `${dinhDangSo(byte / 1024 / 1024, { maximumFractionDigits: 1 })} MB`

// ---------------------------------------------------------------------------------------------- Bước 1
export const THU_MUC_EXCEL = 'dau_vao/excel/'
export const dsTep = (diaBanId: number, tienTo: string) => trungTam.get<TepCay[]>(`/api/v1/dia-ban/${diaBanId}/tep`, { tien_to: tienTo })
/** phuQuyChu: danh sách phân loại của phiên → bản đã phủ quy chủ (như Google Sheet của phiên — trung_tam/phan_loai_sheet.py). */
export const taiTep = (diaBanId: number, duong: string, phuQuyChu = false) =>
  trungTam.blob(`/api/v1/dia-ban/${diaBanId}/tep/tai?duong=${encodeURIComponent(duong)}${phuQuyChu ? '&phu_quy_chu=true' : ''}`)
/** Danh sách phân loại của phiên trong cây tệp (= trung_tam/buoc_2.duong_nguon). */
export const duongPhanLoai = (dot: string) => `dot/${dot}/phan_loai/PHAN_LOAI_DAT.xlsx`
/** Nút Mở danh sách phân loại: máy chủ đưa PHAN_LOAI_DAT.xlsx của phiên lên Google Sheet cố định của phiên, cho Gmail người bấm quyền xem → link. */
export const sheetPhanLoai = (diaBanId: number, dot: string) =>
  trungTam.post<{ url: string }>(`/api/v1/dia-ban/${diaBanId}/buoc-1/google-sheet`, { dot })
/** Chia sẻ Google Sheet danh sách phân loại của phiên theo Gmail (quyền sửa địa bàn) — hộp so_theo_doi/ChiaSeSheet.vue. */
export function chiaSePhanLoai(diaBanId: number, dot: string): NguonChiaSe {
  const u = `/api/v1/dia-ban/${diaBanId}/buoc-1/google-sheet/chia-se`
  return {
    chiaSe: () => trungTam.get<ChiaSeSheet>(u, { dot }),
    them: (email: string) => trungTam.post<{ cau: string }>(`${u}?dot=${encodeURIComponent(dot)}`, { email }),
    bo: (email: string) => trungTam.del<{ cau: string }>(u, { dot, email }),
  }
}
export const taiLenExcel = (diaBanId: number, tep: File) =>
  trungTam.guiTep<{ duong: string }>(`/api/v1/dia-ban/${diaBanId}/tep-excel`, tep, { ten: tep.name })
export interface ThamSoBuoc1 {
  kieu: string; dot: string; moi: string; cu: string; da_xu_ly: string; da_xu_ly_sheet: string; tdp: string; loc_chu: string
  /** Lọc thửa đã xử lý bằng danh sách đã làm của địa bàn trên máy chủ thay cho một file `da_xu_ly`. */
  da_lam_dia_ban?: boolean
}
export function thanBuoc1(t: ThamSoBuoc1) {
  return t.kieu === 'phan_loai'
    ? { kieu: t.kieu, dot: t.dot.trim(), moi: t.moi, cu: t.cu, da_xu_ly: t.da_lam_dia_ban ? '' : t.da_xu_ly, da_xu_ly_sheet: t.da_xu_ly_sheet,
        tdp: t.tdp.trim(), ...(t.da_lam_dia_ban ? { da_lam_dia_ban: true } : {}) }
    : { kieu: t.kieu, dot: t.dot.trim(), loc_chu: t.loc_chu }
}
/**
 * Xếp Bước 1. `daThayGhiDe`: mã phiên mà trang đã cho người dùng thấy câu "sẽ bị ghi đè" ('' = chưa thấy) — phiên đã có kết quả mà chưa
 * thấy (người khác vừa chạy) thì máy chủ trả 409 ghi_de_buoc1 kèm `canh_bao`, chưa xếp; bỏ trống tham số = không kiểm.
 */
export const xepBuoc1 = (diaBanId: number, t: ThamSoBuoc1, daThayGhiDe?: string) =>
  xep(`/api/v1/dia-ban/${diaBanId}/buoc-1`, daThayGhiDe === undefined ? thanBuoc1(t) : { ...thanBuoc1(t), da_thay_ghi_de: daThayGhiDe })
/** Một danh sách phân loại để làm việc: phiên + TDP máy chủ tự chọn (trung_tam/may_tho.danh_sach_buoc_1); co: đã có kết quả Bước 1. */
export interface DanhSachBuoc1 { phien: string; tdp: string; co: boolean }
export interface NguCanhBuoc1 {
  danh_sach: DanhSachBuoc1[]
  /** Mục của danh_sach trùng tên File TDP mới ('' = không có). */
  tdp_theo_file: string
  da_lam: { co: boolean; ten: string; sheet: string; so_ma: number; so_thua: number }
}
/** Mở trang / đổi File TDP mới: danh sách phân loại để làm việc (phiên, TDP), danh sách đã làm của địa bàn. */
export const nguCanhBuoc1 = (diaBanId: number, moi: string) =>
  trungTam.get<NguCanhBuoc1>(`/api/v1/dia-ban/${diaBanId}/buoc-1/ngu-canh`, { moi })
export interface KiemBuoc1 { loi: string; truong: string; canh_bao: string[]; ghi_de: boolean }
/** Kiểm lựa chọn trước khi bấm chạy: câu lỗi (khóa nút) + cảnh báo (phiên đã có kết quả Bước 1 sẽ bị ghi đè…) — máy chủ dựng câu. */
export const kiemBuoc1 = (diaBanId: number, t: ThamSoBuoc1) => trungTam.post<KiemBuoc1>(`/api/v1/dia-ban/${diaBanId}/buoc-1/kiem`, thanBuoc1(t))
export interface DaLamDaLuu { ten: string; sheet: string; so_dong: number; so_ma: number; so_thua: number }
/** Ô Tổng hợp thửa đã xử lý: lưu file Excel đã tải lên (`tep` = dau_vao/excel/<tên>) làm danh sách đã làm của ĐỊA BÀN trên máy chủ —
 *  thay danh sách đang có, dùng chung cho Bước 1, Bước 4, Bước 5 và trang Rà soát OCR. Máy chủ đọc thử trước, không đọc được → 422. */
export const luuDaLam = (diaBanId: number, tep: string, sheet: string) =>
  trungTam.put<DaLamDaLuu>(`/api/v1/dia-ban/${diaBanId}/da-lam`, { tep, sheet: sheet.trim() })
/** Câu của hộp xác nhận trước khi lưu danh sách đã làm của địa bàn (`dangCo` = tên danh sách đang có trên máy chủ, '' khi chưa có). */
export function cauLuuDaLam(tenFile: string, dangCo: string): string {
  return chu('b1tt.luu_da_lam_xac_nhan', { ten: tenFile, thay: dangCo ? chu('b1tt.luu_da_lam_thay', { dang_co: dangCo }) : '' })
}
/** File sắp tải lên trùng tên (so NFC) với file đã có trong dau_vao/excel/ của máy chủ → tên các file sẽ bị thay. */
export function excelTrungTen(chon: { name: string }[], daCo: TepCay[]): string[] {
  const co = new Set(daCo.map(t => t.duong.slice(THU_MUC_EXCEL.length).normalize('NFC')))
  return chon.map(f => f.name.trim()).filter(ten => co.has(ten.normalize('NFC')))
}
/**
 * Việc Bước 1 gần nhất của địa bàn (bỏ việc đã hủy) cho khung kết quả lần chạy gần nhất — chỉ khi nó đã kết thúc (xong / lỗi); việc gần
 * nhất còn chờ / đang chạy thì chưa có khung (bảng việc đang hiện tiến độ), như khung kết quả của trang trên máy.
 */
export function viecBuoc1GanNhat(ds: ViecTho[]): ViecTho | null {
  const v = ds.find(x => x.loai === 'buoc_1' && x.trang_thai !== 'huy')
  return v && !dangMo(v) ? v : null
}
/** Việc Bước 1 còn chờ / đang chạy trên máy chủ (cũ nhất trước — máy chủ làm lần lượt) cho khung đang chạy (ViecDangChay.vue). */
export function viecBuoc1DangChay(ds: ViecTho[]): ViecTho | null {
  return ds.filter(x => x.loai === 'buoc_1' && dangMo(x)).at(-1) ?? null
}
/** Nội dung khung kết quả lần chạy Bước 1 gần nhất (KetQuaBuoc1.vue) — dựng từ `ket_qua` máy chủ đã ghi cho việc. */
export interface KhungKetQuaBuoc1 {
  muc: 'success' | 'warning' | 'error'
  cau: string                 // câu đầu khung
  dong: string[]              // dòng thống kê của script (✅ …)
  dongLoi: string[]           // ≤ 3 dòng ✗ cuối
  phanLoai: string            // bảng Bước 1 trên máy chủ đã cập nhật / không cập nhật được
  phanLoaiLoi: boolean
  xungDot: string[]           // file kết quả ghi sang tên khác vì file trên máy chủ vừa bị thay
  tiepTheo: 'so_theo_doi' | 'tach' | ''
}
export function khungKetQuaBuoc1(v: ViecTho): KhungKetQuaBuoc1 {
  const kq = v.ket_qua ?? {}
  const chuoi = (x: unknown) => (Array.isArray(x) ? x.filter((d): d is string => typeof d === 'string' && !!d) : [])
  const out: KhungKetQuaBuoc1 = { muc: 'success', cau: '', dong: chuoi(kq.dong_thong_ke).map(nhanDongThongKeBuoc1), dongLoi: chuoi(kq.dong_loi).map(nhanDongLoiBuoc1), phanLoai: '',
    phanLoaiLoi: false, xungDot: chuoi(kq.xung_dot), tiepTheo: '' }
  const ten = moTa(v)
  if (v.trang_thai === 'loi') {
    if (!out.dongLoi.length && v.loi) out.dongLoi = [nhanLoiViec(v.loi)]
    return { ...out, muc: 'error', dong: [], cau: chu('b1.loi_dung', { ten }) }
  }
  const giay = typeof kq.giay === 'number' ? chu('b1.sau', { tg: thoiGian(kq.giay) }) : ''
  const may = kq.may ? chu('b1.tren_may', { may: String(kq.may) }) : ''
  const pl = kq.phan_loai as { so_thua?: number; tdp?: string; loi?: string } | undefined
  if (pl?.loi) Object.assign(out, { phanLoai: nhanLoiBuoc1(pl.loi), phanLoaiLoi: true })
  else if (typeof pl?.so_thua === 'number') {
    out.phanLoai = chu('b1.phan_loai_cap_nhat', { so: dinhDangSo(pl.so_thua),
      tdp: pl.tdp ? chu('b1.cua_tdp', { tdp: pl.tdp }) : '' })
  }
  if (kq.ma_thoat) {
    return { ...out, muc: 'warning', cau: chu('b1.canh_bao_kq', { ten, sau: giay, may, canh_bao: kq.canh_bao ? `: ${nhanLoiViec(String(kq.canh_bao))}` : '.' }) }
  }
  out.cau = chu('b1.xong', { ten, sau: giay, may })
  out.tiepTheo = v.tham_so.kieu === 'phan_loai' ? (kq.buoc_2 ? 'so_theo_doi' : '') : 'tach'
  return out
}

// ---------------------------------------------------------------------------------------------- nhật ký, file kết quả Bước 1
/** Một dòng nhật ký như khối Log của trang trên máy (DongLog của api/viec.ts): số thứ tự, chữ, lớp màu (core.logview.classify). */
export interface DongNhatKy { so: number; chu: string; lop: string }
/** Bảng Kết quả Bước 1 của trang Chạy bước Excel (28/11/2026 — không hiện đường dẫn): file trong dot/<phiên>/ → nhóm (thư mục con
 *  phan_loai/theo_thon/ …) + tên file. */
export function nhomKetQuaBuoc1(duong: string, dot: string): { nhom: string; ten: string } {
  const con = duong.startsWith(`dot/${dot}/`) ? duong.slice(`dot/${dot}/`.length) : duong
  const ten = con.split('/').pop() ?? con
  const nhom = con.startsWith('phan_loai/theo_thon_cu/') ? chu('b1.nhom_theo_thon_cu') : con.startsWith('phan_loai/theo_thon/') ? chu('b1.nhom_theo_thon')
    : con.startsWith('phan_loai/') ? chu('b1.nhom_phan_loai') : chu('b1.nhom_khac')
  return { nhom, ten }
}
/** Lưu các dòng nhật ký thành file .txt (UTF-8 có BOM như ⬇ Tải log của trang trên máy). */
export function luuNhatKy(dong: { chu: string }[], ten: string) {
  luuVe(new Blob(['﻿' + dong.map(d => d.chu).join('\r\n')], { type: 'text/plain;charset=utf-8' }), ten)
}

// ---------------------------------------------------------------------------------------------- nhật ký của việc (chạy trực tiếp)
/**
 * Nhật ký một việc (GET /viec/{id}/nhat-ky-truc-tiep — trung_tam/may_tho.doc_nhat_ky_truc_tiep): `truc_tiep` = dòng máy thợ gửi dần lúc
 * chạy (phần đuôi máy chủ giữ), `ket_qua` = nhật ký cuối khi việc đã xong (cả máy thợ bản cũ), '' = chưa có. `dong`: chỉ dòng số > sau.
 */
export interface NhatKyViec {
  nguon: '' | 'truc_tiep' | 'ket_qua'; tong: number; dau: number; dong: DongNhatKy[]; trang_thai: TrangThaiViec; tien_do: number
  thong_bao: string
}
export const nhatKyViec = (id: number, sau = 0) => trungTam.get<NhatKyViec>(`/api/v1/viec/${id}/nhat-ky-truc-tiep`, { sau })
/** Số dòng nhật ký trang giữ cho một việc (máy chủ giữ ≤ 1000 dòng cuối; trang nối thêm khi hỏi theo nhịp). */
export const TRAN_DONG_XEM = 2000
/**
 * Nối phần mới vào nhật ký đang xem: cùng nguồn và liền số (`dau` ≤ dòng cuối + 1) → nối; đổi nguồn (việc vừa xong — sang nhật ký cuối)
 * hoặc máy chủ đã bỏ bớt phần đầu vượt quá chỗ đang xem → thay cả. Giữ ≤ TRAN_DONG_XEM dòng cuối.
 */
export function noiNhatKy(cu: { nguon: string; dong: DongNhatKy[] }, moi: NhatKyViec): { nguon: string; dong: DongNhatKy[] } {
  const cuoi = cu.dong.length ? cu.dong[cu.dong.length - 1]!.so : 0
  const lien = cu.nguon === moi.nguon && cu.dong.length > 0 && moi.dau <= cuoi + 1
  const dong = lien ? [...cu.dong, ...moi.dong.filter(d => d.so > cuoi)] : moi.dong
  return { nguon: moi.nguon, dong: dong.slice(-TRAN_DONG_XEM) }
}
/** Số dòng cuối đang xem — gửi làm `sau` ở lần hỏi kế (0 khi chưa có hay nguồn khác). */
export const sauNhatKy = (x: { dong: DongNhatKy[] }) => (x.dong.length ? x.dong[x.dong.length - 1]!.so : 0)
/** Việc có nhật ký để xem: máy thợ / máy chủ (Bước 1) đang làm (nhật ký gửi dần — máy thợ bản cũ thì hộp báo chưa có), hoặc việc đã có nhật ký cuối. */
export function coNhatKy(v: ViecTho): boolean {
  const k = v.ket_qua ?? {}
  return (v.trang_thai === 'dang_lam' && (!VIEC_MAY_CHU.has(v.loai) || MAY_CHU_GUI_NHAT_KY.has(v.loai))) || !!(k.nhat_ky || k.canh_bao || k.nhat_ky_chay)
}

// ---------------------------------------------------------------------------------------------- Đổi tên theo mã GCN
export const dsMayDoiTen = () => trungTam.get<MayThoDoiTen[]>('/api/v1/may-tho/doi-ten')
/** Thư mục đổi tên: thư mục máy thợ đã khai (goc + thu_muc), hoặc — chỉ quản trị viên, 18/11/2026 — thư mục bất kỳ trên máy của họ
 *  (`duong_dan`, may_tho = máy thợ của họ trên máy này). */
export interface ChonDoiTen { may_tho: number; goc: string; thu_muc: string; duong_dan?: string }
/** Số luồng đọc song song máy chủ nhận cho một việc đọc mã (DoiTenVao.song_song của trung_tam/routers/tho.py). */
export const SONG_SONG_TOI_DA = 8
export const xepDocMa = (diaBanId: number, c: ChonDoiTen, tc: { llm: boolean; gcn: boolean; song_song?: number; doc_lai?: boolean }) =>
  xep(`/api/v1/dia-ban/${diaBanId}/doi-ten/doc`, { ...c, ...tc })
export const xepDoiTen = (diaBanId: number, c: ChonDoiTen, gcn: boolean, sua: Record<string, { ma?: string; doi?: boolean }>) =>
  xep(`/api/v1/dia-ban/${diaBanId}/doi-ten/doi`, { ...c, gcn, sua })
/** Một dòng bảng kế hoạch đổi tên (như `bang` của /api/doi-ten/ke-hoach trên máy; `anh` = sha256 ảnh cắt dòng mã trong kho của việc). */
export interface DongDoiTen {
  ten: string; khoa: string; tach: boolean; trang: string; ma_may: string; anh: string; doi: boolean; ma: string; ten_moi: string
  tinh_trang: string; khoa_tt: string; ghi_chu: string; doi_duoc: boolean
}
export interface KeHoachDoiTen {
  bang: DongDoiTen[]; tom_tat: string; chu_thich: { ten: string; ghi_chu: string }[]; se_doi: number; so_tach: number
  xem_truoc: { ten: string; ten_moi: string; nguon: string }[]
}
/**
 * Bảng kế hoạch của một việc đọc mã / đổi tên đã xong, MÁY CHỦ tính lại theo ô sửa của trang bằng lõi scripts/doi_ten_gcn.py (mã gõ sai
 * dạng, trùng tên mới, file trùng mã chuyển vào _trung) — trình duyệt không tự tính tên mới.
 */
export const keHoachDoiTen = (viecId: number, gcn: boolean, sua: Record<string, { ma?: string; doi?: boolean }>) =>
  trungTam.post<KeHoachDoiTen>(`/api/v1/viec/${viecId}/doi-ten/ke-hoach`, { gcn, sua })
export const anhViec = (viecId: number, sha: string) => trungTam.blob(`/api/v1/viec/${viecId}/anh/${sha}`)
/**
 * Việc gần nhất (đã xong) của đúng thư mục đang chọn có mang kế hoạch — việc đọc mã, hoặc việc đổi tên (máy thợ trả kế hoạch SAU khi
 * đổi, nên bảng tự nạp lại; máy thợ bản cũ không trả thì lấy lần đọc mã trước đó). `ds` là danh sách gọn: việc trả về chưa mang kế
 * hoạch — trang đọc đủ bằng motViec.
 */
export function viecCoKeHoach(ds: ViecTho[], c: ChonDoiTen): ViecTho | null {
  return ds.find(v => (v.loai === 'doi_ten_doc' || v.loai === 'doi_ten_doi') && v.trang_thai === 'xong' && coKetQua(v, 'ke_hoach')
    && v.tham_so.may_tho === c.may_tho && v.tham_so.goc === c.goc && (v.tham_so.thu_muc ?? '') === c.thu_muc
    && String(v.tham_so.duong_dan ?? '') === (c.duong_dan ?? '')) ?? null
}
/**
 * Số luồng đọc song song cho thanh kéo: máy thợ báo {goi_y, toi_da} của nó trong kết quả mỗi việc đọc mã — lấy việc đọc gần nhất của
 * máy đó (thư mục nào cũng được); máy chưa đọc lần nào → gợi ý 2, tối đa SONG_SONG_TOI_DA (máy thợ tự kẹp theo máy nó khi chạy).
 */
export function soLuongDoc(ds: ViecTho[], mayTho: number | null): { goiY: number; toiDa: number } {
  const s = (ds.find(v => v.loai === 'doi_ten_doc' && v.tham_so.may_tho === mayTho && v.ket_qua?.so_luong)?.ket_qua?.so_luong ?? {}) as
    { goi_y?: number; toi_da?: number }
  const toiDa = Math.max(1, Math.min(Number(s.toi_da) || SONG_SONG_TOI_DA, SONG_SONG_TOI_DA))
  return { goiY: Math.max(1, Math.min(Number(s.goi_y) || 2, toiDa)), toiDa }
}
/** Dòng cấu hình máy thợ (CPU / RAM / GPU, gợi ý số luồng, số đo tốc độ — doi_ten_gcn.cau_may) ở lần đọc mã gần nhất của máy đó; '' = chưa có. */
export function cauMayDoc(ds: ViecTho[], mayTho: number | null): string {
  const v = ds.find(x => x.loai === 'doi_ten_doc' && x.tham_so.may_tho === mayTho && typeof x.ket_qua?.cau_may === 'string')
  return v ? String(v.ket_qua!.cau_may) : ''
}

/** Lưu Blob về máy với tên cho trước. */
export function luuVe(b: Blob, ten: string) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(b)
  a.download = ten
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), TRE_THU_HOI_URL_MS)
}
