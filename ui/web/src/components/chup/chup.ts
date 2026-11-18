// Trang Chụp CCCD + ký của bản web (18/11/2026 — TrangChup.vue): điện thoại quét mã QR Ghép điện thoại của trang Nhập đơn bằng camera
// thường → /lam-viec/chup?ghep=<mã> (trung_tam/routers/dang_nhap.py, trang 'chup'). Trang không có vỏ (App.vue rẽ sang đây): đổi mã lấy
// phiên của cùng người, đọc đơn đang mở trên máy chủ, gửi ảnh hai mặt CCCD + chữ ký vào đó (máy chủ cắt thẻ, đọc thẻ, chuẩn hóa chữ ký).
// Phần thuần để Vitest thử: nhận trang, đọc mã trên địa chỉ, nhãn trạng thái từng ảnh, toạ độ ký khi khung quay 90°, co giãn nét.
import { GOC_WEB } from '../../api/la-web'

export type LoaiAnh = 'truoc' | 'sau' | 'chu_ky'
export const KHOA_DIA_BAN_CHUP = 'banin_chup_dia_ban'
export const TEN_LOAI: Record<LoaiAnh, string> = { truoc: 'Mặt trước', sau: 'Mặt sau', chu_ky: 'Chữ ký' }

/** Đơn đang mở trên máy chủ: GET /api/v1/dia-ban/{id}/don-mo ({id: null} khi không có) hoặc trả lời của POST …/nhap-don/anh (id chuỗi). */
export interface DonMoDt {
  id: number | null
  rev?: number
  anh?: Partial<Record<LoaiAnh, { cat: boolean; canh_bao?: string[] }>>
  cccd?: { so?: string; ho_ten?: string }
}

/** Trang đang mở là trang Chụp (dưới /lam-viec/ của máy chủ trung tâm). */
export function laTrangChup(duong = typeof location === 'undefined' ? '' : location.pathname): boolean {
  return duong.replace(/\/+$/, '') === `${GOC_WEB}chup`
}

/** Mã ghép trên địa chỉ (?ghep=…) — cùng khuôn mã máy chủ phát (secrets.token_urlsafe); không có / lạ → null. */
export function maGhepTuUrl(tim: string): string | null {
  const ma = new URLSearchParams(tim).get('ghep')?.trim() ?? ''
  return /^[A-Za-z0-9_-]{20,100}$/.test(ma) ? ma : null
}

/** Trả lời của máy chủ → DonMoDt (id chuỗi của nhap-don/anh thành số). */
export function chuanDon(r: { id: number | string | null } & Omit<DonMoDt, 'id'>): DonMoDt {
  return { ...r, id: r.id === null || r.id === '' ? null : Number(r.id) }
}

export interface TrangThaiMuc { co: boolean; mau: 'neutral' | 'success' | 'warning'; nhan: string; canhBao: string[] }
/** Nhãn của một ảnh: chưa có / đã cắt thẻ / cần chụp lại (lời nhắc của máy chủ) / đã ký. */
export function trangThaiMuc(don: DonMoDt | null, loai: LoaiAnh): TrangThaiMuc {
  const a = don?.anh?.[loai]
  if (!a) return { co: false, mau: 'neutral', nhan: 'Chưa có', canhBao: [] }
  const canhBao = a.canh_bao ?? []
  if (loai === 'chu_ky') return { co: true, mau: canhBao.length ? 'warning' : 'success', nhan: 'Đã ký', canhBao }
  if (a.cat && !canhBao.length) return { co: true, mau: 'success', nhan: 'Đã cắt thẻ', canhBao }
  return { co: true, mau: 'warning', nhan: a.cat ? 'Đã cắt thẻ' : 'Chưa cắt được thẻ', canhBao }
}

/** Câu báo sau khi gửi một ảnh. */
export function cauDaGui(don: DonMoDt, loai: LoaiAnh): { cau: string; muc: 'success' | 'warning' } {
  const t = trangThaiMuc(don, loai)
  if (loai === 'chu_ky') return { cau: 'Đã gửi chữ ký', muc: t.mau === 'warning' ? 'warning' : 'success' }
  return t.mau === 'success' ? { cau: `${TEN_LOAI[loai]}: đã cắt thẻ`, muc: 'success' }
    : { cau: t.canhBao[0] ?? `${TEN_LOAI[loai]}: chưa cắt được thẻ — chụp lại`, muc: 'warning' }
}

// ------------------------------------------------------------------------------------------------ khung ký toàn màn hình
export type Diem = [number, number]
export interface Net { r: number; d: Diem[] }

/** Chạm trên màn hình → điểm ảnh của canvas (rong × cao). Khung đang quay 90° (điện thoại cầm dọc): trục ngang của canvas chạy dọc màn
 *  hình từ trên xuống, gốc ở góc trên phải của hình chữ nhật bao. */
export function diemKy(x: number, y: number, hop: { left: number; top: number; right: number; width: number; height: number },
  xoay: boolean, rong: number, cao: number): Diem {
  const u = xoay ? (y - hop.top) / (hop.height || 1) : (x - hop.left) / (hop.width || 1)
  const v = xoay ? (hop.right - x) / (hop.width || 1) : (y - hop.top) / (hop.height || 1)
  return [Math.round(u * rong * 10) / 10, Math.round(v * cao * 10) / 10]
}

/** Khung đổi cỡ (xoay máy, thanh địa chỉ ẩn / hiện): nét đã ký co giãn đều vừa khung mới, ở giữa — không méo, không mất nét. */
export function coGianNet(cac: Net[], cu: [number, number], moi: [number, number]): Net[] {
  if (!cu[0] || !cu[1]) return cac
  const k = Math.min(moi[0] / cu[0], moi[1] / cu[1])
  const dx = (moi[0] - cu[0] * k) / 2, dy = (moi[1] - cu[1] * k) / 2
  return cac.map(n => ({ r: n.r * k, d: n.d.map(([x, y]) => [x * k + dx, y * k + dy] as Diem) }))
}

/** Bề dày nét theo cao khung (điểm ảnh CSS) × tỉ lệ điểm ảnh — khung lớn nét dày hơn đôi chút. */
export function doDayNet(caoCss: number, tiLe: number): number {
  return Math.min(4.5, Math.max(2.8, caoCss / 70)) * tiLe
}
