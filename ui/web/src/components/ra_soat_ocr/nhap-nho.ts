// Nháp trang Rà soát OCR giữ qua lần tải lại trang (18/11/2026 trong trang; 28/11/2026 tách ra đây — docs/ke-hoach-cai-thien.md CN-9:
// thêm người đăng nhập, phiên bản dòng, hạn 24 giờ, dọn khi đăng xuất). Các ô đã gõ mà chưa Lưu (kho nháp theo dòng + dòng đang mở —
// ra-soat.ts) ghi vào sessionStorage của thẻ: còn qua F5 / trang tự tải lại / rời trang rồi quay lại, mất khi đóng thẻ. KHÔNG dùng
// localStorage: nháp mang họ tên, số định danh mà máy dùng chung nhiều người. Cả thẻ chỉ một bản — nháp luôn thuộc một (người, địa bàn,
// phiên, bảng) vì trang bỏ mọi nháp khi đổi phiên / bảng / địa bàn. Mỗi dòng kèm phiên bản của dòng (khóa lạc quan `phien_ban`) lúc
// ghi: mở lại mà dòng đã mang phiên bản khác = người khác vừa lưu — ô đã gõ vẫn đặt lên bản mới (ô chưa đụng tới theo bản mới), trang
// báo, không tự lưu. Bỏ: Lưu / Xóa / ↻ Đọc lại (trang ghi lại theo kho nháp, hết dòng thì xóa bản nhớ), đăng xuất và hết phiên 401
// (api/web.ts datPhienWeb, api/ngoai-tuyen.ts xoaNgoaiTuyen), bản cũ hơn 24 giờ, bản của người / địa bàn khác.
// Trang ghi ngay lần ghi đang chờ khi bị gỡ / pagehide / beforeunload (ô vừa gõ trong 400 ms cuối không mất); sau đăng xuất / hết phiên
// thì ghi bị khóa (dangXuatNhapNho) tới khi trang được dựng lại với phiên mới (moGhiNhapNho) — lần ghi ép đó không viết lại bản vừa dọn.
// Mọi lần đụng sessionStorage đi qua chung/nho-phien.ts (bọc try/catch): chế độ riêng tư, bộ nhớ đầy hay trình duyệt chặn thì chỉ mất
// phần giữ qua tải lại, trang vẫn chạy.
import { docPhien, ghiPhien, khoPhien, type KhoPhien } from '../chung/nho-phien'
import type { NhapSua } from './ra-soat'

export const KHOA_NHAP_NHO = 'gtdd_rs_nhap'
export const NHAP_NHO_HAN_MS = 24 * 3600 * 1000

/** Nơi của nháp: Gmail đang đăng nhập, id địa bàn trên máy chủ (chuỗi), mã phiên, tên bảng. */
export interface NoiNhap { nguoi: string; dia_ban: string; phien: string; bang: string }
/** Một dòng đang sửa dở: ô đã gõ khác bảng + phiên bản của dòng lúc ghi. */
export interface DongNho { sua: NhapSua; pb: string }
/** luc: lần ghi gần nhất (ms); mo: ID dòng đang mở lúc ghi; dong: theo ID dòng. */
export interface BanNhapNho extends NoiNhap { luc: number; mo: string; dong: Record<string, DongNho> }

const laVat = (x: unknown): x is Record<string, unknown> => !!x && typeof x === 'object' && !Array.isArray(x)

function docSua(x: unknown): NhapSua | null {
  if (!laVat(x) || !laVat(x.o)) return null
  const s: NhapSua = { o: {} }
  for (const [c, v] of Object.entries(x.o)) if (typeof v === 'string') s.o[c] = v
  if (typeof x.tt === 'string') s.tt = x.tt
  if (typeof x.gc === 'string') s.gc = x.gc
  return Object.keys(s.o).length || s.tt !== undefined || s.gc !== undefined ? s : null
}

let daDangXuat = false

/** Ghi nháp của `noi` (`dong` theo ID dòng, `mo` = dòng đang mở); không còn dòng nào → xóa bản nhớ. false = trình duyệt không cho nhớ,
 *  hoặc đã đăng xuất / hết phiên (không ghi gì). */
export function ghiNhapNho(noi: NoiNhap, dong: Record<string, DongNho>, mo: string, bay = Date.now(), kho: KhoPhien | null = khoPhien()): boolean {
  if (daDangXuat) return false
  const ban: BanNhapNho | null = Object.keys(dong).length ? { ...noi, luc: bay, mo, dong } : null
  return ghiPhien(KHOA_NHAP_NHO, ban, kho)
}

/** Nháp còn dùng được của đúng người + địa bàn: đúng khuôn, chưa quá 24 giờ; không thì null (bản của người khác không bao giờ trả về). */
export function docNhapNho(nguoi: string, diaBan: string, bay = Date.now(), kho: KhoPhien | null = khoPhien()): BanNhapNho | null {
  const v = docPhien(KHOA_NHAP_NHO, kho)
  if (!laVat(v) || v.nguoi !== nguoi || v.dia_ban !== diaBan || typeof v.phien !== 'string' || typeof v.bang !== 'string'
    || typeof v.luc !== 'number' || bay - v.luc > NHAP_NHO_HAN_MS || bay < v.luc || !laVat(v.dong)) return null
  const dong: Record<string, DongNho> = {}
  for (const [id, d] of Object.entries(v.dong)) {
    const sua = laVat(d) ? docSua(d.sua) : null
    if (id && sua && laVat(d)) dong[id] = { sua, pb: typeof d.pb === 'string' ? d.pb : '' }
  }
  if (!Object.keys(dong).length) return null
  return { nguoi, dia_ban: diaBan, phien: v.phien, bang: v.bang, luc: v.luc, mo: typeof v.mo === 'string' ? v.mo : '', dong }
}

/** Bỏ bản nhớ (nháp không còn khớp bảng đang mở, đã bỏ hết nháp). */
export function boNhapNho(kho: KhoPhien | null = khoPhien()): void {
  ghiPhien(KHOA_NHAP_NHO, null, kho)
}

/** Đăng xuất / hết phiên: bỏ bản nhớ và khóa ghi — trang Rà soát OCR còn đang mở (sắp bị gỡ, sắp rời) không viết lại được. */
export function dangXuatNhapNho(kho: KhoPhien | null = khoPhien()): void {
  daDangXuat = true
  boNhapNho(kho)
}

/** Trang Rà soát OCR vừa được dựng (vỏ chỉ dựng trang khi đã có phiên đăng nhập): cho ghi lại. */
export function moGhiNhapNho(): void {
  daDangXuat = false
}

/** Nháp đọc lại đặt lên bảng vừa nạp. `pbHien(id)` = phiên bản đang có của dòng, null khi dòng không còn trong bảng (đã xóa — bỏ lặng
 *  lẽ). → `dong`: [ID, ô đã gõ] của các dòng còn trong bảng; `doi`: ID các dòng mà phiên bản đã khác lúc ghi (người khác vừa lưu). */
export function apNhapNho(nho: BanNhapNho, pbHien: (id: string) => string | null): { dong: [string, NhapSua][]; doi: string[] } {
  const dong: [string, NhapSua][] = [], doi: string[] = []
  for (const [id, d] of Object.entries(nho.dong)) {
    const pb = pbHien(id)
    if (pb === null) continue
    dong.push([id, d.sua])
    if (pb !== d.pb) doi.push(id)
  }
  return { dong, doi }
}

/** Câu báo sau khi khôi phục: `n` dòng còn ô chưa lưu, trong đó `doi` dòng người khác đã lưu từ lúc mình gõ; n = 0 → '' (không báo). */
export function cauKhoiPhuc(n: number, doi: number): string {
  if (!n) return ''
  return `Đã khôi phục các ô đang sửa dở${n > 1 ? ` của ${n} dòng` : ''}`
    + (doi ? ` — ${doi === n ? '' : `${doi} `}dòng đã có người khác sửa, xem lại trước khi Lưu` : '')
}
