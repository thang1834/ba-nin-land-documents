// Việc chạy ở MÁY THỢ qua máy chủ trung tâm (GĐ5 — trung_tam/routers/tho.py, docs/may-chu-trung-tam.md mục 5n): trang xếp việc (OCR Bước 4,
// Đổi tên theo mã GCN, đọc bản đồ DGN ở trang Quản trị → Bộ bản đồ), máy Windows quản trị đang chạy `python -m trung_tam.tho` nhận làm rồi trả kết quả lên;
// Bước 1 (18/11/2026) và Bước 2 (thêm thửa vào sổ theo dõi — máy chủ tự xếp khi Bước 1 phân loại xong) do chính máy chủ chạy ngay
// (VIEC_MAY_CHU — trung_tam/buoc_1.py, buoc_2.py). Thuần
// TS, có test Vitest (tests/may-tho.test.ts); phần hiển thị ở ViecMayTho.vue và các khung *TrungTam.vue cùng thư mục.
import { LoiApi } from '../../api/client'
import { trungTam } from '../../api/trung-tam'
import type { ChiaSeSheet, NguonChiaSe } from '../so_theo_doi/nguon'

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

export const NHAN_LOAI: Record<string, string> = {
  ocr: 'OCR Bước 4', buoc_1: 'Bước 1', buoc_2: 'Bước 2 — Sổ theo dõi (tự chạy sau Bước 1)', doc_ban_do: 'Đọc bản đồ DGN', doi_ten_doc: 'Đọc mã GCN', doi_ten_doi: 'Đổi tên theo mã GCN',
}
export const NHAN_KIEU_BUOC_1: Record<string, string> = {
  phan_loai: 'Phân loại', tach_thon: 'Tách theo thôn', tach_thon_cu: 'Tách theo thôn cũ',
}
export const NHIP_HOI_MS = 3000
/** Loại việc do máy làm việc CỦA MÁY CHỦ làm (trung_tam/lam_viec.py), không phải máy thợ. */
export const VIEC_MAY_CHU = new Set(['buoc_1', 'buoc_2'])
/** Việc của máy chủ có nhật ký gửi dần trong lúc chạy (trung_tam/buoc_1.py) — như việc ở máy thợ. */
const MAY_CHU_GUI_NHAT_KY = new Set(['buoc_1'])

export const dangMo = (v: ViecTho) => v.trang_thai === 'cho' || v.trang_thai === 'dang_lam'

/** Mô tả ngắn một việc theo tham số ("OCR Bước 4 — Thôn A (đơn ĐKĐĐ)"). */
export function moTa(v: ViecTho): string {
  const t = v.tham_so ?? {}
  const loai = NHAN_LOAI[v.loai] ?? v.loai
  if (v.loai === 'ocr') {
    if (t.chi_tao_ra_soat) return `Tạo lại bảng rà soát — phiên ${String(t.ma_phien ?? '')}`
    const dv = String(t.don_vi ?? t.thon ?? '')
    const lo = t.lo && t.so_lo ? ` · lô ${String(t.lo)}/${String(t.so_lo)}` : ''
    return `${loai} — ${dv}${t.loai === 'ddk' || t.loai_ho_so === 'ddk' ? ' (đơn ĐKĐĐ)' : ''}${lo}`
  }
  if (v.loai === 'buoc_2') return `${loai} · phiên ${String(t.dot ?? '')}`
  if (v.loai === 'buoc_1') return `${loai} — ${NHAN_KIEU_BUOC_1[String(t.kieu)] ?? t.kieu} · phiên ${String(t.dot ?? '')}`
  if (v.loai === 'doc_ban_do') {
    const dgn = Array.isArray(t.dgn) ? t.dgn.length : 0
    return `${loai} — bộ ${String(t.bo ?? '')}${dgn ? ` · ${dgn} tờ` : ' · mọi tờ'}`
  }
  if (v.loai === 'doi_ten_doc' || v.loai === 'doi_ten_doi') return `${loai} — ${t.duong_dan ? String(t.duong_dan) : [t.goc, t.thu_muc].filter(Boolean).join('/')}`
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
  return `Xong${giay}${tren}${cauSo(kq)}${kq.canh_bao ? ' (có cảnh báo)' : ''}`
}

/** Phần câu "xong" nói về sổ theo dõi: việc Bước 2 (thêm thửa, điền ô, xung đột nguồn) / Bước 1 phân loại đã xếp Bước 2. */
function cauSo(kq: Record<string, unknown>): string {
  const so = kq.so_theo_doi as { them?: number; sua?: number; so_moi?: boolean } | undefined
  if (so && typeof so === 'object') {
    const n = (x: number) => x.toLocaleString('vi-VN')
    const y = []
    if (so.them) y.push(so.so_moi ? `tạo sổ với ${n(so.them)} thửa` : `thêm ${n(so.them)} thửa vào sổ`)
    if (so.sua) y.push(`điền ô xã / tờ-thửa 3 cấp ở ${n(so.sua)} dòng`)
    const xd = Number((kq.xung_dot as { tong?: number } | undefined)?.tong ?? 0)
    if (xd) y.push(`${n(xd)} dòng xung đột nguồn`)
    return ` — ${y.length ? y.join(', ') : 'sổ đã đủ thửa của phiên'}`
  }
  return kq.buoc_2 ? ' — đã xếp Bước 2 vào sổ theo dõi' : ''
}

export function thoiGian(giay: number): string {
  if (giay < 60) return `${giay} giây`
  const p = Math.floor(giay / 60), g = giay % 60
  if (p < 60) return g ? `${p} phút ${g} giây` : `${p} phút`
  return `${Math.floor(p / 60)} giờ ${p % 60} phút`
}

/**
 * Việc của địa bàn thuộc các loại cho trước, mới nhất trước — bản GỌN (?gon=true): `ket_qua` không mang khóa nặng (kế hoạch đổi tên, hai
 * nhật ký, kết quả từng file — tên khóa đã bỏ ở `ket_qua.rut_gon`); cần đủ thì đọc một việc bằng motViec. `loai` null: mọi loại. Cần theo
 * dõi lâu thì dùng api/hang-viec.ts (đọc một lần rồi áp sự kiện), đừng hẹn giờ gọi hàm này.
 */
export async function dsViec(diaBanId: number, loai: string[] | null, gioiHan = 100): Promise<ViecTho[]> {
  const ds = await trungTam.get<ViecTho[]>(`/api/v1/dia-ban/${diaBanId}/viec`, { gioi_han: gioiHan, gon: true })
  return loai ? ds.filter(v => loai.includes(v.loai)).slice(0, 30) : ds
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
export const tinhTrangMayTho = (tenMay: string, cungMay = false) =>
  trungTam.get<TinhTrangMayTho>('/api/v1/may-tho/cua-toi', { ten_may: tenMay || undefined, cung_may: cungMay || undefined })
/** Dòng "9router trên máy này: …" của máy thợ đích (thay nút Kiểm kết nối OCR của bản trên máy). */
export function cau9Router(m: MayThoCuaToi | null): string {
  if (!m) return ''
  const tren = m.may_nay ? 'trên máy này' : `trên máy thợ ${m.ten}`
  if (!m.llm) return `9router ${tren}: máy thợ chưa báo (máy thợ bản cũ — git pull rồi để máy thợ tự chạy lại)`
  return m.llm.ok ? `9router ${tren}: sẵn sàng` : `9router ${tren}: không kết nối được${m.llm.ly_do ? ` (${m.llm.ly_do})` : ''}`
}
/** Câu "Máy thợ nhận việc: …" cho trang Chạy bước OCR / Đổi tên của quản trị viên. */
export function cauMayDich(t: TinhTrangMayTho | null, tenMay: string): string {
  if (!t?.dich) return ''
  const m = t.dich
  return `Máy thợ nhận việc: ${m.ten}${m.ten_may ? ` (${m.ten_may})` : ''}${m.may_nay ? ' — máy này' : tenMay ? '' : ' — mở trong app Bá Nin để chọn đúng máy này'}`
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
  if (r.daCo) return `${moTa(r.viec)} đang chờ / đang chạy rồi — theo dõi ở bảng dưới`
  const n = r.viec.cac_viec?.length ?? 1
  return n > 1 ? `Đã chia OCR ${String(r.viec.tham_so.don_vi ?? '')} thành ${n} lô — mỗi máy thợ đang chạy nhận một lô`
    : `Đã xếp ${moTa(r.viec)} cho máy thợ`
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
  for (let i = 0; i < cacSha.length; i += 500) {
    thieu.push(...(await trungTam.post<{ thieu: string[] }>(`/api/v1/dia-ban/${diaBanId}/tep/thieu`, { sha256: cacSha.slice(i, i + 500) })).thieu)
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
  if (t.buoc === 'bam') return `Đang đọc file ${t.xong + 1}/${t.tong}…`
  if (t.buoc === 'tai') return t.tong ? `Đang tải lên ${t.xong}/${t.tong} file máy chủ chưa có…` : 'Máy chủ đã có đủ file, không phải tải lại.'
  return 'Đang ghi danh sách file…'
}
export const coMB = (byte: number) => `${(byte / 1024 / 1024).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} MB`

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
/** Một phiên có file Bước 1 trên máy chủ (TDP đọc từ phan_loai.json của phiên; da_co: số các bước đã có kết quả). */
export interface PhienBuoc1 { ma: string; tdp: string; tdp_suy: boolean; phan_loai: boolean; da_co: number[]; sua_luc: string }
export interface NguCanhBuoc1 {
  phien: PhienBuoc1[]; ma_phien_goi_y: string
  da_lam: { co: boolean; ten: string; sheet: string; so_ma: number; so_thua: number }
  phien_chon: { ma: string; loi_ma: string; chu_thich: string; co_buoc_1: boolean }
  tdp: { goi_y: string; lua_chon: string[]; mac_dinh: string }
}
/** Mở trang / đổi mã phiên / đổi File TDP mới: phiên Bước 1, câu lỗi mã phiên + dòng "TDP … · Đã có: Bước …", gợi ý Tổ dân phố của phiên. */
export const nguCanhBuoc1 = (diaBanId: number, ma: string, moi: string) =>
  trungTam.get<NguCanhBuoc1>(`/api/v1/dia-ban/${diaBanId}/buoc-1/ngu-canh`, { ma, moi })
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
  return `Lưu ${tenFile} làm danh sách đã làm của địa bàn trên máy chủ`
    + (dangCo ? ` — thay danh sách đang có (${dangCo}).` : '.')
    + ' Danh sách dùng chung cho mọi người: Bước 1 bỏ thửa có trong danh sách, Bước 4 không OCR và Bước 5 không xuất hồ sơ có mã trong'
    + ' danh sách, trang Rà soát OCR báo hồ sơ đã làm.'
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
  const out: KhungKetQuaBuoc1 = { muc: 'success', cau: '', dong: chuoi(kq.dong_thong_ke), dongLoi: chuoi(kq.dong_loi), phanLoai: '',
    phanLoaiLoi: false, xungDot: chuoi(kq.xung_dot), tiepTheo: '' }
  const ten = moTa(v)
  if (v.trang_thai === 'loi') {
    if (!out.dongLoi.length && v.loi) out.dongLoi = [v.loi]
    return { ...out, muc: 'error', dong: [], cau: `${ten} — dừng vì lỗi. Dòng lỗi dưới đây và Nhật ký ở bảng việc nói nguyên nhân — sửa rồi bấm ▶ Chạy Bước 1 lại.` }
  }
  const giay = typeof kq.giay === 'number' ? ` sau ${thoiGian(kq.giay)}` : ''
  const may = kq.may ? ` trên máy ${String(kq.may)}` : ''
  const pl = kq.phan_loai as { so_thua?: number; tdp?: string; loi?: string } | undefined
  if (pl?.loi) Object.assign(out, { phanLoai: pl.loi, phanLoaiLoi: true })
  else if (typeof pl?.so_thua === 'number') {
    out.phanLoai = `Số Bước 1 trên máy chủ đã theo lần chạy này: ${pl.so_thua.toLocaleString('vi-VN')} thửa`
      + `${pl.tdp ? ` của TDP ${pl.tdp}` : ''} — trang Tiến độ và Bản đồ tính theo đó.`
  }
  if (kq.ma_thoat) {
    return { ...out, muc: 'warning', cau: `${ten} — có kết quả nhưng script báo lỗi${giay}${may}${kq.canh_bao ? `: ${String(kq.canh_bao)}` : '.'}` }
  }
  out.cau = `${ten} — xong${giay}${may}.`
  out.tiepTheo = v.tham_so.kieu === 'phan_loai' ? (kq.buoc_2 ? 'so_theo_doi' : '') : 'tach'
  return out
}

// ---------------------------------------------------------------------------------------------- Bước 0 — Kiểm tra (luồng Excel)
/** Một dòng nhật ký như khối Log của trang trên máy (DongLog của api/viec.ts): số thứ tự, chữ, lớp màu (core.logview.classify). */
export interface DongNhatKy { so: number; chu: string; lop: string }
/** Kết quả Bước 0 chạy ngay trên máy chủ (POST /buoc-0 — trung_tam/may_tho.kiem_buoc_0, scripts/0_kiem_tra.py --luong excel). */
export interface KetQuaBuoc0 {
  nhan: string; ma_thoat: number; giay: number; nhat_ky: DongNhatKy[]; dong_loi: string[]; dong_ket_qua: string[]; so_loi: number; so_canh_bao: number
}
/** Thân lệnh Bước 0: các ô Excel + mã phiên của khung Bước 1 (chế độ Phân loại) — Bước 0 không dùng TDP / chế độ tách. */
export function thanBuoc0(t: ThamSoBuoc1) {
  return { dot: t.dot.trim(), moi: t.moi, cu: t.cu, da_xu_ly: t.da_lam_dia_ban ? '' : t.da_xu_ly, da_xu_ly_sheet: t.da_xu_ly_sheet,
    ...(t.da_lam_dia_ban ? { da_lam_dia_ban: true } : {}) }
}
export const kiemTraBuoc0 = (diaBanId: number, t: ThamSoBuoc1) => trungTam.post<KetQuaBuoc0>(`/api/v1/dia-ban/${diaBanId}/buoc-0`, thanBuoc0(t))
/** Khung kết quả Bước 0 (KetQuaBuoc0.vue) — cùng câu với khung kết quả của trang trên máy (KetQuaChay.vue). */
export function khungKetQuaBuoc0(k: KetQuaBuoc0): { muc: 'success' | 'error'; cau: string; dongLoi: string[] } {
  const sau = thoiGian(k.giay)
  if (k.ma_thoat !== 0) {
    return { muc: 'error', dongLoi: k.dong_loi.length ? k.dong_loi : ['Bước 0 dừng mà không báo lý do — xem Log bên dưới.'],
      cau: `${k.nhan} — dừng vì lỗi sau ${sau}. Dòng lỗi dưới đây và khối Log nói nguyên nhân — sửa rồi bấm Chạy Bước 0 lại.` }
  }
  const ket = (k.dong_ket_qua[0] ?? '').replace(/^✅\s*/, '')
  return { muc: 'success', dongLoi: [], cau: `${k.nhan} — xong sau ${sau}.${ket ? ` ${ket}` : ''}` }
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
  setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
}
