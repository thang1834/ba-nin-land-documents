// Chế độ tripod (12/11/2026): điện thoại gắn trên giá, người vận hành bấm Chụp (hoặc phím tắt) ở trang Tiếp nhận hồ sơ / Nhập đơn
// đăng ký — từ 16/11/2026 chỉ qua máy chủ trung tâm (trung_tam/routers/tripod.py, điện thoại Bá Nin Quét cùng tài khoản; máy chủ tiếp
// nhận 8510 đã bỏ). Phần thuần dùng chung của hai trang: nhãn điện thoại tripod, phím tắt, câu sau khi chụp.
import { chu, type KhoaChu } from '../../ngon-ngu'

/** Điện thoại tripod (components/tiep_nhan/trung-tam.ts tripodTuMayChu): sẵn sàng (đang giữ lượt chờ lệnh) chưa, tên máy, cỡ ảnh nó báo, 'anh' = ảnh tĩnh đủ độ
 *  phân giải (Android Chrome) | 'khung' = khung hình video (Safari iPhone). */
export interface Tripod { san_sang: boolean; ten: string; rong: number; cao: number; kieu: string }
/** Ảnh gốc của một lần chụp tripod + câu cảnh báo của máy chủ khi ảnh quá nhỏ để đọc chữ. */
export interface AnhTripod { rong: number; cao: number; kieu: string; canh_bao: string }

export const PHIM_CHUP = 'F8'        // Tiếp nhận: chụp vào loại đang chọn; Nhập đơn: mặt trước
export const PHIM_MAT_SAU = 'F9'     // Nhập đơn: mặt sau; Tiếp nhận: chụp một trang GT (12/11/2026)
export const KHOA_CHUA_CO_TRIPOD: KhoaChu = 'tn.chua_co_tripod'

const coAnh = (t: { rong: number; cao: number }) => t.rong > 0 && t.cao > 0
const loaiAnh = (kieu: string) => (kieu === 'anh' ? chu('tn.tripod_anh_chup') : chu('tn.tripod_khung_hinh'))

/** "Điện thoại của Lan · ảnh chụp 4000×3000" — tên máy tripod kèm cỡ ảnh nó sẽ gửi (chưa báo cỡ thì chỉ tên). */
export function nhanTripod(t: Tripod | null | undefined): string {
  if (!t?.san_sang) return ''
  return [t.ten || chu('tn.tripod_dien_thoai'), coAnh(t) ? `${loaiAnh(t.kieu)} ${t.rong}×${t.cao}` : ''].filter(Boolean).join(' · ')
}

/** Phím tắt của chế độ tripod: 'F8' | 'F9' khi đúng phím trần (không kèm Ctrl / Alt / Shift / ⌘, không phải giữ phím lặp lại, không có
 *  hộp thoại đang mở); còn lại ''. Phím chức năng nên dùng được cả khi con trỏ đang ở trong ô gõ. */
export function phimTripod(e: Pick<KeyboardEvent, 'key' | 'ctrlKey' | 'altKey' | 'metaKey' | 'shiftKey' | 'repeat'>, coHopThoai = false): '' | 'F8' | 'F9' {
  if (coHopThoai || e.repeat || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey) return ''
  return e.key === PHIM_CHUP ? 'F8' : e.key === PHIM_MAT_SAU ? 'F9' : ''
}

/** Câu báo sau một lần chụp: "Đã chụp GCN trang 2 — ảnh chụp 4000×3000". */
export function cauDaChup(viec: string, a: AnhTripod | null | undefined): string {
  return chu('tn.tripod_da_chup', { viec }) + (a && coAnh(a) ? ` — ${loaiAnh(a.kieu)} ${a.rong}×${a.cao}` : '')
}
