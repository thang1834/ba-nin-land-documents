// MỌI lời gọi sang phần Rust / plugin của Tauri đi qua file này — test (Vitest) thay cả module bằng bản giả.
// Lệnh Rust trả lỗi là một câu tiếng Việt cho người dùng (chuỗi), hiện nguyên văn.
import { getVersion } from '@tauri-apps/api/app'
import { invoke } from '@tauri-apps/api/core'
import { load } from '@tauri-apps/plugin-store'

/** Phần cài đặt trang của app dùng (cai_dat.json). Khóa `thuMuc` của app 0.6.x (Thư mục Bá Nin) để nguyên trong file, không đọc / ghi. */
export interface Settings {
  /** Địa chỉ máy chủ trung tâm (docs/may-chu-trung-tam.md). */
  server: string
  /** Thiết bị máy chủ đã cấp cho máy này ở lần đăng nhập trước — gửi lại để dùng tiếp thiết bị đó. */
  deviceId: number | null
  /** Lúc bản web tải sẵn bản đồ xong (ISO, '' = chưa) — bản web ghi bằng lệnh bao_ban_do_ngoai_tuyen (src-tauri/src/ngoai_tuyen.rs). */
  offlineMapAt?: string
}

export interface User { email: string, ho_ten: string, vai: 'admin' | 'nhan_vien' }
export interface Permission { dia_ban: string, ten_xa: string, vai: 'sua' | 'xem' }
/** Thân của GET /api/v1/toi (phần vỏ dùng). */
export interface CurrentUser { nguoi: User, quyen: Permission[] }

const SETTINGS_FILE = 'cai_dat.json'

export async function readSettings(): Promise<Settings> {
  const store = await load(SETTINGS_FILE)
  return { server: (await store.get<string>('mayChu')) ?? '', deviceId: (await store.get<number>('thietBiId')) ?? null,
    offlineMapAt: (await store.get<string>('banDoNgoaiTuyen')) ?? '' }
}

/** Bỏ mốc bản đồ đã tải sẵn (đăng xuất — bản web đã xóa dữ liệu lưu của nó). */
export async function clearOfflineMap(): Promise<void> {
  const store = await load(SETTINGS_FILE)
  await store.delete('banDoNgoaiTuyen')
  await store.save()
}

/** Câu lỗi của lệnh `toi` khi không tới được máy chủ (src-tauri/src/dang_nhap.rs CONNECTION_ERROR — giữ đúng từng chữ). */
export const CONNECTION_ERROR = 'Không kết nối được máy chủ trung tâm — kiểm tra mạng và địa chỉ ở thẻ Cài đặt.'

export async function writeSettings(c: Settings): Promise<void> {
  const store = await load(SETTINGS_FILE)
  await store.set('mayChu', c.server)
  await store.set('thietBiId', c.deviceId)
  await store.save()
}

/** Cửa sổ chuyển trang sang bản web của máy chủ trung tâm (`<máy chủ>/lam-viec/`); `trang` 'ban_do': thẳng trang Bản đồ (mất mạng). */
export const openWebApp = (page?: 'ban_do') => invoke<void>('vao_giao_dien', page ? { trang: page } : {})

/** Việc bản web xin trang của app làm (src-tauri/src/vao.rs `ve_vo` — cửa sổ chuyển về trang của app kèm ?viec=…&du_lieu=…). */
export type ShellTask = 'dang_nhap' | 'dang_xuat' | 'cap_nhat' | 'doi_may_chu'
export interface ShellRequest { task: ShellTask, data: string }
const SHELL_TASKS: readonly string[] = ['dang_nhap', 'dang_xuat', 'cap_nhat', 'doi_may_chu']
/** Đọc việc được xin từ chuỗi hỏi của trang (`?viec=dang_xuat&du_lieu=`); không có / việc lạ → null. */
export function readShellRequest(search: string): ShellRequest | null {
  const q = new URLSearchParams(search)
  const task = q.get('viec') ?? ''
  return SHELL_TASKS.includes(task) ? { task: task as ShellTask, data: q.get('du_lieu') ?? '' } : null
}
/** Địa chỉ đã chuẩn hóa (chỉ phần gốc, không dấu / cuối); rỗng thì trả rỗng. Sai → ném câu lỗi. */
export const validateServerAddress = (address: string) => invoke<string>('kiem_dia_chi_may_chu', { diaChi: address })

// Đăng nhập máy chủ trung tâm (src-tauri/src/dang_nhap.rs). Phiên đăng nhập nằm trong kho bí mật của Windows, phần giao diện này
// không bao giờ nhận được nó — chỉ nhận người, quyền và mã thiết bị.
/** Mở trình duyệt đăng nhập Gmail, chờ tới khi xong (tối đa 5 phút, hủy bằng cancelSignIn). */
export const signIn = (server: string, deviceId: number | null) =>
  invoke<{ thiet_bi_id: number, nguoi: User }>('dang_nhap', { mayChu: server, thietBiId: deviceId })
export const cancelSignIn = () => invoke<void>('huy_dang_nhap')
/** Người đang đăng nhập; null khi chưa đăng nhập hoặc phiên đã hết / thiết bị bị thu hồi. */
export const currentUser = (server: string) => invoke<CurrentUser | null>('toi', { mayChu: server })
export const signOut = (server: string) => invoke<void>('dang_xuat', { mayChu: server })

// App tự cập nhật (src-tauri/src/cap_nhat.rs): bản mới lấy từ máy chủ trung tâm, bộ cài phải đúng chữ ký của quản trị mới cài.
/** Số bản app đang chạy, ví dụ "0.1.0". */
export const appVersion = () => getVersion()
/** ban_moi = null: không có bản nào mới hơn (hoặc chưa nhập máy chủ, máy chủ chưa phát hành bản nào). */
export const checkForUpdate = (server: string) => invoke<{ ban_moi: string | null, ghi_chu: string }>('kiem_cap_nhat', { mayChu: server })
/** Tải + cài bản mới. Thành công thì app thoát rồi tự mở lại — lời hứa này chỉ kết thúc khi có lỗi. */
export const installUpdate = (server: string) => invoke<void>('cai_cap_nhat', { mayChu: server })
