// "Báo khi xong" (28/11/2026 — docs/ke-hoach-cai-thien.md CN-1): việc CHÍNH NGƯỜI NÀY xếp vừa xong / lỗi / bị dừng lúc đang ở tab khác →
// thông báo của trình duyệt (Notification API). CHỈ xin quyền khi người dùng tự bật công tắc Báo khi xong (ViecMayTho.vue); lựa chọn nhớ
// trong localStorage của máy (không phải dữ liệu cá nhân). Câu thông báo không mang dữ liệu hồ sơ: chỉ nhãn việc + kết quả ("OCR Bước 4 —
// Thôn A đã xong"); việc Đổi tên bỏ phần đường dẫn thư mục. Trình duyệt không hỗ trợ / người dùng từ chối / cửa sổ app không cho
// (webview): ẩn công tắc, không báo lỗi gì.
import { reactive } from 'vue'
import type { TrangThaiViec } from './viec'
import { chu, type KhoaChu } from '../ngon-ngu'

export const KHOA_BAO_KHI_XONG = 'banin_bao_khi_xong'
const KET_QUA: Record<string, KhoaChu> = { xong: 'bht.da_xong', loi: 'bht.loi', dung: 'bv.da_dung' }

type Lop = typeof Notification
const lop = (): Lop | null => (typeof Notification === 'undefined' ? null : Notification)
function nho(): boolean {
  try {
    return localStorage.getItem(KHOA_BAO_KHI_XONG) === '1'
  } catch {
    return false
  }
}
function ghiNho(bat: boolean) {
  try {
    localStorage.setItem(KHOA_BAO_KHI_XONG, bat ? '1' : '0')
  } catch { /* chế độ riêng tư: chỉ nhớ trong phiên này */ }
}

/** `coThe`: hiện công tắc (trình duyệt có Notification và chưa bị từ chối); `bat`: đang bật (đã chọn VÀ trình duyệt đã cho phép). */
export const baoKhiXong = reactive({ coThe: false, bat: false })

/** Đọc lại quyền của trình duyệt + lựa chọn đã nhớ (lúc nạp, và sau mỗi lần đổi). */
export function docBaoKhiXong() {
  const N = lop()
  baoKhiXong.coThe = !!N && N.permission !== 'denied'
  baoKhiXong.bat = !!N && N.permission === 'granted' && nho()
}
docBaoKhiXong()

/** Bật / tắt công tắc. Bật mà chưa có quyền thì xin (hộp hỏi của trình duyệt); bị từ chối / đóng hộp → vẫn tắt, không báo lỗi. */
export async function datBaoKhiXong(bat: boolean) {
  const N = lop()
  if (bat && N && N.permission === 'default') {
    try {
      await N.requestPermission()
    } catch { /* webview không cho hỏi */ }
  }
  ghiNho(bat && !!N && N.permission === 'granted')
  docBaoKhiXong()
}

/** Câu của thông báo: nhãn việc + kết quả, không dữ liệu hồ sơ; '' = việc chưa kết thúc. */
export function cauBaoHeThong(tt: TrangThaiViec): string {
  if (tt.dang_chay || !tt.ket_qua || !tt.nhan) return ''
  const nhan = tt.loai.startsWith('doi_ten') ? tt.nhan.split(' — ')[0]! : tt.nhan     // Đổi tên: bỏ đường dẫn thư mục
  return `${nhan} ${chu(KET_QUA[tt.ket_qua]!)}`
}

/** Gọi khi một việc của chính người này vừa kết thúc (thanh bên): tab đang ẩn + đã bật → thông báo của trình duyệt. Trả true khi đã báo. */
export function baoHeThong(tt: TrangThaiViec): boolean {
  const N = lop()
  const cau = cauBaoHeThong(tt)
  if (!cau || !N || !baoKhiXong.bat || N.permission !== 'granted' || !document.hidden) return false
  try {
    new N('Bá Nin', { body: cau, tag: tt.ma_viec, icon: 'favicon.svg' })      // cùng `tag`: nhiều tab cùng mở chỉ hiện một thông báo
    return true
  } catch {                                                                    // trình duyệt điện thoại / webview không cho tạo trực tiếp
    return false
  }
}
