// Lệnh của APP Bá Nin (vo_app — docs/app-windows.md) cho trang giao diện, ngoài `phien_trung_tam` (trung-tam.ts). Từ app 0.5.0 cửa sổ vỏ
// chỉ còn màn đăng nhập (16/11/2026, người dùng: "ở ngoài chỉ đăng nhập thôi vào giao diện chính có page của quản trị") nên tài khoản,
// bản app, thư mục Bá Nin, địa chỉ máy chủ trung tâm hiện ở trang Cài đặt / Quản trị của giao diện:
// - `thong_tin_app` → bản app, thư mục, địa chỉ máy chủ (đọc từ cài đặt của app).
// - `kiem_ban_moi` → bản app / gói mã mới trên máy chủ trung tâm (máy chủ và thư mục app tự đọc, trang không truyền).
// - `ve_vo` → xin trang của app làm việc trang này không làm được (đăng nhập lại, đăng xuất, cập nhật, đổi thư mục, đổi máy chủ):
//   cửa sổ chuyển về trang của app (app 0.6.0 — một cửa sổ; 0.5.0: cửa sổ giao diện đóng, vỏ hiện lại); xong tự chuyển lại giao diện.
// Mở giao diện bằng trình duyệt thường (không trong app) thì không có lệnh nào → `trongApp()` false, các khối này ẩn.
// App 0.7.0 (16/11/2026, người dùng chọn "Chỉ mở bản web") là cửa sổ của BẢN WEB (/lam-viec/ — web.ts): cùng bốn lệnh, nhưng không
// còn Thư mục Bá Nin / gói mã (`thu_muc`, `goi_ma` không có) và bản web lấy phiên của app thay nút Google (trung-tam.ts, AppShell).
// Bản app sau 0.7.0 (18/11/2026) thêm `ten_may` (tên máy — nhắm máy thợ của quản trị viên) và `chon_thu_muc` (hộp chọn thư mục — Đổi tên
// theo mã GCN trên thư mục bất kỳ của máy này); trang phải chạy được khi app chưa có hai lệnh đó (tenMay / chonThuMuc trả '').
// Capability của cửa sổ giao diện: vo_app/src-tauri/capabilities/giao-dien.json.

import { chu } from '../ngon-ngu'

/** `thu_muc`: Thư mục Bá Nin — chỉ app 0.6.x (đã thôi dùng: giao diện cục bộ 8501 gỡ 24/11/2026); app 0.7.0 (bản web) không có. */
export interface ThongTinApp { ban: string; thu_muc?: string; may_chu: string }
export type TrangThaiGoi = 'chua_chon' | 'ma_nguon' | 'chua_dang_nhap' | 'chua_phat_hanh' | 'moi_nhat' | 'co_ban_moi'
export interface BanMoi {
  app: { ban_moi: string | null; ghi_chu: string }
  /** Chỉ app 0.6.x: gói mã của Thư mục Bá Nin. */
  goi_ma?: { trang_thai: TrangThaiGoi; dang_co?: string; ban_moi?: string; ghi_chu?: string; co_tai?: number }
}
export type ViecVo = 'dang_nhap' | 'dang_xuat' | 'cap_nhat' | 'chon_thu_muc' | 'doi_may_chu'

type HamInvoke = (lenh: string, tham?: Record<string, unknown>) => Promise<unknown>
let invokeHam: () => HamInvoke | null = () =>
  (globalThis as { __TAURI_INTERNALS__?: { invoke?: HamInvoke } }).__TAURI_INTERNALS__?.invoke ?? null

/** Chỉ cho test: thay cách gọi lệnh của app (null = không trong app). */
export function _datInvoke(f: HamInvoke | null) {
  invokeHam = () => f
}

/** Trang đang chạy trong cửa sổ giao diện của app Bá Nin (có lệnh Tauri). */
export const trongApp = () => !!invokeHam()

const cauLoiApp = () => chu('app.khong_tra_loi')

async function goi<T>(lenh: string, tham?: Record<string, unknown>): Promise<T> {
  const invoke = invokeHam()
  if (!invoke) throw new Error(chu('app.khong_chay_trong_app'))
  try {
    return (await invoke(lenh, tham)) as T
  } catch (e) {
    throw new Error(typeof e === 'string' ? e : cauLoiApp(), { cause: e })           // lệnh của app trả lỗi là một câu tiếng Việt
  }
}

export const thongTinApp = () => goi<ThongTinApp>('thong_tin_app')
export const kiemBanMoi = () => goi<BanMoi>('kiem_ban_moi')
/** Xin trang của app làm `viec`; cửa sổ chuyển sang trang đó ngay sau lời gọi. `duLieu`: địa chỉ máy chủ mới (doi_may_chu). */
export const veVo = (viec: ViecVo, duLieu = '') => goi<void>('ve_vo', { viec, duLieu })

// 18/11/2026 (OCR qua 9router chỉ quản trị viên, trên máy của họ): hai lệnh mới của vỏ app — app 0.7.0 đang cài chưa có, nên cả hai
// không bao giờ ném lỗi: thiếu lệnh / ngoài app → '' (trang nhắm máy thợ nào của quản trị viên, chỉ có ô gõ đường dẫn).
/** Tên máy đang mở app (COMPUTERNAME) — máy chủ nhắm việc OCR / đổi tên vào máy thợ cùng tên máy. '' khi không có. */
export async function tenMay(): Promise<string> {
  if (!trongApp()) return ''
  try {
    return String((await goi<string>('ten_may')) ?? '').trim()
  } catch {
    return ''
  }
}
/** Hộp chọn thư mục của Windows → đường dẫn đầy đủ; bấm Hủy, thiếu lệnh hay ngoài app → ''. */
export async function chonThuMuc(): Promise<string> {
  if (!trongApp()) return ''
  try {
    return String((await goi<string | null>('chon_thu_muc')) ?? '')
  } catch {
    return ''
  }
}

/** Báo app đã tải sẵn bản đồ xong lúc `luc` (ISO) — mở app lúc mất mạng thì app vào thẳng trang Bản đồ đã lưu (app 0.8.0, lệnh
 *  `bao_ban_do_ngoai_tuyen`). Ngoài app / app cũ chưa có lệnh → bỏ qua, không ném lỗi. */
export async function baoBanDoNgoaiTuyen(luc: string): Promise<void> {
  if (!trongApp()) return
  try {
    await goi<void>('bao_ban_do_ngoai_tuyen', { luc })
  } catch { /* app trước 0.8.0 */ }
}

/** Có gì để cập nhật không (bản app mới, hay gói mã mới cho thư mục Bá Nin). */
export const coBanMoi = (b: BanMoi | null) => !!b && (!!b.app.ban_moi || b.goi_ma?.trang_thai === 'co_ban_moi')
