// Việc chạy ở MÁY THỢ qua máy chủ trung tâm (GĐ5 — trung_tam/routers/tho.py, docs/may-chu-trung-tam.md mục 5n): trang xếp việc (OCR Bước 4,
// Bước 1, Đổi tên theo mã GCN, đọc bản đồ DGN), máy Windows quản trị đang chạy `python -m trung_tam.tho` nhận làm rồi trả kết quả lên;
// Bước 3 (đơn Word) thì máy chủ tự làm (VIEC_MAY_CHU). Thuần
// TS, có test Vitest (tests/may-tho.test.ts); phần hiển thị ở ViecMayTho.vue và các khung *TrungTam.vue cùng thư mục.
import { LoiApi } from '../../api/client'
import { trungTam } from '../../api/trung-tam'

export type TrangThaiViec = 'cho' | 'dang_lam' | 'xong' | 'loi' | 'huy'
export interface ViecTho {
  id: number; loai: string; tham_so: Record<string, unknown>; trang_thai: TrangThaiViec; tien_do: number; thong_bao: string | null
  ket_qua: Record<string, unknown> | null; loi: string | null; qua_han: boolean; tao_luc: string | null; xong_luc: string | null
}
export interface DonViQuet { loai: 'gcn' | 'ddk'; don_vi: string; so_tep: number; so_ho_so: number }
export interface TepCay { duong: string; sha256: string; co: number; phien_ban: number; sua_luc: string }
export interface ThuMucTho { goc: string; so_pdf: number; con: { ten: string; so_pdf: number }[] }
export interface MayThoDoiTen { id: number; ten: string; dung_cuoi_luc: string; thu_muc: ThuMucTho[] }

export const NHAN_LOAI: Record<string, string> = {
  ocr: 'OCR Bước 4', buoc_1: 'Bước 1', buoc_3: 'Bước 3 — đơn Word', doc_ban_do: 'Đọc bản đồ DGN', doi_ten_doc: 'Đọc mã GCN', doi_ten_doi: 'Đổi tên theo mã GCN',
}
export const NHAN_KIEU_BUOC_1: Record<string, string> = {
  phan_loai: 'Phân loại', tach_thon: 'Tách theo thôn', tach_thon_cu: 'Tách theo thôn cũ',
}
export const NHIP_HOI_MS = 3000
/** Loại việc do máy làm việc CỦA MÁY CHỦ làm (trung_tam/lam_viec.py), không phải máy thợ. */
export const VIEC_MAY_CHU = new Set(['buoc_3'])

export const dangMo = (v: ViecTho) => v.trang_thai === 'cho' || v.trang_thai === 'dang_lam'

/** Mô tả ngắn một việc theo tham số ("OCR Bước 4 — Thôn A (đơn ĐKĐĐ)"). */
export function moTa(v: ViecTho): string {
  const t = v.tham_so ?? {}
  const loai = NHAN_LOAI[v.loai] ?? v.loai
  if (v.loai === 'ocr') {
    const dv = String(t.don_vi ?? t.thon ?? '')
    return `${loai} — ${dv}${t.loai === 'ddk' || t.loai_ho_so === 'ddk' ? ' (đơn ĐKĐĐ)' : ''}`
  }
  if (v.loai === 'buoc_3') return `${loai} · phiên ${String(t.dot ?? '')}`
  if (v.loai === 'buoc_1') return `${loai} — ${NHAN_KIEU_BUOC_1[String(t.kieu)] ?? t.kieu} · phiên ${String(t.dot ?? '')}`
  if (v.loai === 'doc_ban_do') {
    const dgn = Array.isArray(t.dgn) ? t.dgn.length : 0
    return `${loai} — bộ ${String(t.bo ?? '')}${dgn ? ` · ${dgn} tờ` : ' · mọi tờ'}`
  }
  if (v.loai === 'doi_ten_doc' || v.loai === 'doi_ten_doi') return `${loai} — ${[t.goc, t.thu_muc].filter(Boolean).join('/')}`
  return loai
}

/** Câu trạng thái của một việc cho cột Trạng thái. */
export function cauTrangThai(v: ViecTho): string {
  const kq = v.ket_qua ?? {}
  const may = VIEC_MAY_CHU.has(v.loai) ? 'Máy chủ' : 'Máy thợ'
  if (v.trang_thai === 'cho') return `Chờ ${may.toLowerCase()} nhận`
  if (v.trang_thai === 'dang_lam') {
    const tien = v.tien_do ? ` ${Math.round(v.tien_do)}%` : ''
    return `${v.qua_han ? (VIEC_MAY_CHU.has(v.loai) ? 'Máy chủ ngừng giữa chừng' : 'Máy thợ mất liên lạc') : 'Đang làm'}${tien}${v.thong_bao ? ` — ${v.thong_bao}` : ''}`
  }
  if (v.trang_thai === 'huy') return 'Đã hủy'
  if (v.trang_thai === 'loi') return `Lỗi: ${v.loi ?? ''}`.trim()
  const giay = typeof kq.giay === 'number' ? ` trong ${thoiGian(kq.giay)}` : ''
  const tren = kq.may ? ` trên máy ${String(kq.may)}` : ''
  const don = kq.don && typeof kq.don === 'object'
    ? ` — ${Object.values(kq.don as Record<string, number>).reduce((a, b) => a + b, 0)} đơn, ${Number(kq.chua_tao ?? 0)} thửa chưa tạo` : ''
  return `Xong${giay}${tren}${don}${kq.canh_bao ? ' (có cảnh báo)' : ''}`
}

export function thoiGian(giay: number): string {
  if (giay < 60) return `${giay} giây`
  const p = Math.floor(giay / 60), g = giay % 60
  if (p < 60) return g ? `${p} phút ${g} giây` : `${p} phút`
  return `${Math.floor(p / 60)} giờ ${p % 60} phút`
}

/** Việc của địa bàn thuộc các loại cho trước, mới nhất trước. */
export async function dsViec(diaBanId: number, loai: string[]): Promise<ViecTho[]> {
  const ds = await trungTam.get<ViecTho[]>(`/api/v1/dia-ban/${diaBanId}/viec`, { gioi_han: 100 })
  return ds.filter(v => loai.includes(v.loai)).slice(0, 30)
}
export const huyViec = (id: number) => trungTam.post<ViecTho>(`/api/v1/viec/${id}/huy`)
export const motViec = (id: number) => trungTam.get<ViecTho>(`/api/v1/viec/${id}`)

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
export const xepOcr = (diaBanId: number, ts: { don_vi: string; loai: string; ghi_de: boolean; ke_ca_da_lam: boolean }) =>
  xep(`/api/v1/dia-ban/${diaBanId}/ocr`, ts)

// ---------------------------------------------------------------------------------------------- Bước 1
export const THU_MUC_EXCEL = 'dau_vao/excel/'
export const dsTep = (diaBanId: number, tienTo: string) => trungTam.get<TepCay[]>(`/api/v1/dia-ban/${diaBanId}/tep`, { tien_to: tienTo })
export const taiTep = (diaBanId: number, duong: string) =>
  trungTam.blob(`/api/v1/dia-ban/${diaBanId}/tep/tai?duong=${encodeURIComponent(duong)}`)
export const taiLenExcel = (diaBanId: number, tep: File) =>
  trungTam.guiTep<{ duong: string }>(`/api/v1/dia-ban/${diaBanId}/tep-excel`, tep, { ten: tep.name })
export interface ThamSoBuoc1 { kieu: string; dot: string; moi: string; cu: string; da_xu_ly: string; da_xu_ly_sheet: string; tdp: string; loc_chu: string }
export function thanBuoc1(t: ThamSoBuoc1) {
  return t.kieu === 'phan_loai'
    ? { kieu: t.kieu, dot: t.dot.trim(), moi: t.moi, cu: t.cu, da_xu_ly: t.da_xu_ly, da_xu_ly_sheet: t.da_xu_ly_sheet, tdp: t.tdp.trim() }
    : { kieu: t.kieu, dot: t.dot.trim(), loc_chu: t.loc_chu }
}
export const xepBuoc1 = (diaBanId: number, t: ThamSoBuoc1) => xep(`/api/v1/dia-ban/${diaBanId}/buoc-1`, thanBuoc1(t))
/** Các phiên (dot/<mã>/…) đang có file kết quả trên máy chủ, mới sửa nhất trước. */
export function cacPhien(tep: TepCay[]): string[] {
  const moi = new Map<string, string>()
  for (const t of tep) {
    const m = /^dot\/([^/]+)\//.exec(t.duong)
    if (m && (moi.get(m[1]!) ?? '') < t.sua_luc) moi.set(m[1]!, t.sua_luc)
  }
  return [...moi].sort((a, b) => (a[1] < b[1] ? 1 : -1)).map(x => x[0])
}

// ---------------------------------------------------------------------------------------------- Bước 3 (trên máy chủ)
/** Thư mục đơn của Bước 3 (scripts/3_generate_forms.py) → nhãn. */
export const THU_MUC_DON: Record<string, string> = {
  dat_o: 'Đất ở', nong_nghiep_1chu1thua: 'Nông nghiệp một thửa', nong_nghiep_1chunhieuthua: 'Nông nghiệp nhiều thửa',
}
export const thuMucBieuMau = (dot: string) => `dot/${dot}/bieu_mau/`
export const xepBuoc3 = (diaBanId: number, dot: string) => xep(`/api/v1/dia-ban/${diaBanId}/buoc-3`, { dot: dot.trim() })
/** ZIP mọi file dưới một thư mục của cây tệp (máy chủ bỏ thư mục con "_…" — đơn cũ _cu_<giờ>/). */
export const taiZip = (diaBanId: number, tienTo: string) =>
  trungTam.blob(`/api/v1/dia-ban/${diaBanId}/tep/zip?tien_to=${encodeURIComponent(tienTo)}`)
/** Đơn hiện hành của phiên theo thư mục (không tính _cu_<giờ>/) + file lý do chưa tạo. */
export function donCuaPhien(tep: TepCay[], dot: string): { theoThuMuc: Record<string, number>; tong: number; lyDo: TepCay | null } {
  const goc = thuMucBieuMau(dot)
  const theoThuMuc: Record<string, number> = Object.fromEntries(Object.keys(THU_MUC_DON).map(k => [k, 0]))
  let lyDo: TepCay | null = null
  for (const t of tep) {
    if (!t.duong.startsWith(goc)) continue
    const con = t.duong.slice(goc.length).split('/')
    if (con.length === 2 && con[0]! in theoThuMuc && con[1]!.endsWith('.docx')) theoThuMuc[con[0]!]!++
    else if (con.length === 1 && con[0] === `LY_DO_CHUA_TAO_${dot}.xlsx`) lyDo = t
  }
  return { theoThuMuc, tong: Object.values(theoThuMuc).reduce((a, b) => a + b, 0), lyDo }
}

// ---------------------------------------------------------------------------------------------- Đổi tên theo mã GCN
export const dsMayDoiTen = () => trungTam.get<MayThoDoiTen[]>('/api/v1/may-tho/doi-ten')
export interface ChonDoiTen { may_tho: number; goc: string; thu_muc: string }
export const xepDocMa = (diaBanId: number, c: ChonDoiTen, tc: { llm: boolean; gcn: boolean }) =>
  xep(`/api/v1/dia-ban/${diaBanId}/doi-ten/doc`, { ...c, ...tc })
export const xepDoiTen = (diaBanId: number, c: ChonDoiTen, gcn: boolean, sua: Record<string, { ma?: string; doi?: boolean }>) =>
  xep(`/api/v1/dia-ban/${diaBanId}/doi-ten/doi`, { ...c, gcn, sua })
/** Một dòng kế hoạch đổi tên (scripts/doi_ten_gcn.py ke_hoach; `anh` = sha256 ảnh cắt dòng mã trong kho của việc đọc). */
export interface DongKeHoach {
  ten: string; khoa: string; tach: boolean; trang: string; ma_may: string; ma: string; ten_moi: string; tinh_trang: string; ghi_chu: string
  doi: boolean; nguon: string; anh: string
}
export const TEN_TINH_TRANG: Record<string, string> = {
  chua_doc: 'Chưa đọc', da_dung: 'Đã đúng tên', chac: 'Chắc', can_kiem: 'Cần kiểm', khong_ma: 'Chưa có mã', sua_tay: 'Sửa tay',
  ma_sai: 'Mã gõ sai dạng', trung: 'Trùng tên mới', trung_chuyen: 'Trùng mã — chuyển vào thư mục trùng', da_tach: 'Đã tách',
}
/** 'ci540241' / ' CI 540241 ' → 'CI 540241'; sai dạng → '' (như chuan_ma của scripts/doi_ten_gcn.py). */
export function chuanMa(s: string): string {
  const m = /^\s*([A-ZĐ]{1,2})\s*(\d{6}|\d{8})\s*$/.exec(s.normalize('NFC').toUpperCase())
  return m ? `${m[1]} ${m[2]}` : ''
}
export const tenTheoMa = (ma: string, gcn: boolean) => ma.replace(/ /g, '') + (gcn ? '-GCN.pdf' : '.pdf')
export const anhViec = (viecId: number, sha: string) => trungTam.blob(`/api/v1/viec/${viecId}/anh/${sha}`)
/** Việc đọc mã gần nhất (đã xong) của đúng thư mục đang chọn — kế hoạch đổi tên lấy từ kết quả của nó. */
export function viecDocGanNhat(ds: ViecTho[], c: ChonDoiTen): ViecTho | null {
  return ds.find(v => v.loai === 'doi_ten_doc' && v.trang_thai === 'xong' && v.tham_so.may_tho === c.may_tho && v.tham_so.goc === c.goc
    && (v.tham_so.thu_muc ?? '') === c.thu_muc) ?? null
}

// ---------------------------------------------------------------------------------------------- bản đồ DGN
export const xepDocBanDo = (diaBanId: number, bo: string, ghiDe: boolean) =>
  xep(`/api/v1/dia-ban/${diaBanId}/ban-do/doc`, { bo, ghi_de: ghiDe })

/** Lưu Blob về máy với tên cho trước. */
export function luuVe(b: Blob, ten: string) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(b)
  a.download = ten
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
}
