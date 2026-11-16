// MỌI lời gọi sang phần Rust / plugin của Tauri đi qua file này — test (Vitest) thay cả module bằng bản giả.
// Lệnh Rust (src-tauri/src/giao_dien.rs) trả lỗi là một câu tiếng Việt cho người dùng (chuỗi), hiện nguyên văn.
import { getVersion } from '@tauri-apps/api/app'
import { invoke } from '@tauri-apps/api/core'
import { listen } from '@tauri-apps/api/event'
import { open } from '@tauri-apps/plugin-dialog'
import { load } from '@tauri-apps/plugin-store'

export interface CaiDat {
  /** Thư mục chứa chay_giao_dien.bat (bản mã nguồn hoặc gói BaNin đã giải nén). */
  thuMuc: string
  /** Địa chỉ máy chủ trung tâm (docs/may-chu-trung-tam.md). */
  mayChu: string
  /** Thiết bị máy chủ đã cấp cho máy này ở lần đăng nhập trước — gửi lại để dùng tiếp thiết bị đó. */
  thietBiId: number | null
}

export interface Nguoi { email: string, ho_ten: string, vai: 'admin' | 'nhan_vien' }
export interface Quyen { dia_ban: string, ten_xa: string, vai: 'sua' | 'xem' }
/** Thân của GET /api/v1/toi (phần vỏ dùng). */
export interface Toi { nguoi: Nguoi, quyen: Quyen[] }

const TEP = 'cai_dat.json'

export async function docCaiDat(): Promise<CaiDat> {
  const kho = await load(TEP)
  return { thuMuc: (await kho.get<string>('thuMuc')) ?? '', mayChu: (await kho.get<string>('mayChu')) ?? '',
    thietBiId: (await kho.get<number>('thietBiId')) ?? null }
}

export async function ghiCaiDat(c: CaiDat): Promise<void> {
  const kho = await load(TEP)
  await kho.set('thuMuc', c.thuMuc)
  await kho.set('mayChu', c.mayChu)
  await kho.set('thietBiId', c.thietBiId)
  await kho.save()
}

/** Hộp chọn thư mục của Windows → đường dẫn, null khi bấm Hủy. */
export async function chonThuMuc(): Promise<string | null> {
  const kq = await open({ directory: true, multiple: false, title: 'Chọn thư mục Bá Nin' })
  return typeof kq === 'string' ? kq : null
}

export const trangThaiMay = () => invoke<boolean>('trang_thai_may')
export const khoiDongGiaoDien = (thuMuc: string) => invoke<void>('khoi_dong_giao_dien', { thuMuc })
/** Thư mục Bá Nin dùng được không; sai → ném câu lỗi. */
export const kiemThuMuc = (thuMuc: string) => invoke<void>('kiem_thu_muc', { thuMuc })
/** Thư mục của giao diện đang chạy: null = không chạy; "" = đang chạy mà không biết thư mục (máy chủ giao diện bản cũ). */
export const thuMucDangChay = () => invoke<string | null>('thu_muc_dang_chay')
/** Cửa sổ chuyển trang sang giao diện trên máy (đã chạy). */
export const vaoGiaoDien = () => invoke<void>('vao_giao_dien')
/** Tắt giao diện đang chạy từ thư mục này (thư mục gói BaNin; Python của máy thì không tắt được — ném câu lỗi). */
export const tatGiaoDien = (thuMuc: string) => invoke<void>('tat_giao_dien', { thuMuc })

/** Việc trang giao diện xin trang của app làm (src-tauri/src/vao.rs `ve_vo` — cửa sổ chuyển về trang của app kèm ?viec=…&du_lieu=…). */
export type ViecVo = 'dang_nhap' | 'dang_xuat' | 'cap_nhat' | 'chon_thu_muc' | 'doi_may_chu'
export interface YeuCauVo { viec: ViecVo, du_lieu: string }
const VIEC_VO: readonly string[] = ['dang_nhap', 'dang_xuat', 'cap_nhat', 'chon_thu_muc', 'doi_may_chu']
/** Đọc việc được xin từ chuỗi hỏi của trang (`?viec=dang_xuat&du_lieu=`); không có / việc lạ → null. */
export function docYeuCau(search: string): YeuCauVo | null {
  const q = new URLSearchParams(search)
  const viec = q.get('viec') ?? ''
  return VIEC_VO.includes(viec) ? { viec: viec as ViecVo, du_lieu: q.get('du_lieu') ?? '' } : null
}
/** Địa chỉ đã chuẩn hóa (chỉ phần gốc, không dấu / cuối); rỗng thì trả rỗng. Sai → ném câu lỗi. */
export const kiemDiaChiMayChu = (diaChi: string) => invoke<string>('kiem_dia_chi_may_chu', { diaChi })

// Đăng nhập máy chủ trung tâm (src-tauri/src/dang_nhap.rs). Phiên đăng nhập nằm trong kho bí mật của Windows, phần giao diện này
// không bao giờ nhận được nó — chỉ nhận người, quyền và mã thiết bị.
/** Mở trình duyệt đăng nhập Gmail, chờ tới khi xong (tối đa 5 phút, hủy bằng huyDangNhap). */
export const dangNhap = (mayChu: string, thietBiId: number | null) =>
  invoke<{ thiet_bi_id: number, nguoi: Nguoi }>('dang_nhap', { mayChu, thietBiId })
export const huyDangNhap = () => invoke<void>('huy_dang_nhap')
/** Người đang đăng nhập; null khi chưa đăng nhập hoặc phiên đã hết / thiết bị bị thu hồi. */
export const toi = (mayChu: string) => invoke<Toi | null>('toi', { mayChu })
export const dangXuat = (mayChu: string) => invoke<void>('dang_xuat', { mayChu })

// App tự cập nhật (src-tauri/src/cap_nhat.rs): bản mới lấy từ máy chủ trung tâm, bộ cài phải đúng chữ ký của quản trị mới cài.
/** Số bản app đang chạy, ví dụ "0.1.0". */
export const banApp = () => getVersion()
/** ban_moi = null: không có bản nào mới hơn (hoặc chưa nhập máy chủ, máy chủ chưa phát hành bản nào). */
export const kiemCapNhat = (mayChu: string) => invoke<{ ban_moi: string | null, ghi_chu: string }>('kiem_cap_nhat', { mayChu })
/** Tải + cài bản mới. Thành công thì app thoát rồi tự mở lại — lời hứa này chỉ kết thúc khi có lỗi. */
export const caiCapNhat = (mayChu: string) => invoke<void>('cai_cap_nhat', { mayChu })

// Cập nhật thư mục Bá Nin (src-tauri/src/goi_ma.rs): phần trang + bước xử lý nằm ở thư mục trên máy, không trong app.
export type TrangThaiGoi = 'chua_chon' | 'ma_nguon' | 'chua_dang_nhap' | 'chua_phat_hanh' | 'moi_nhat' | 'co_ban_moi'
export interface GoiMa {
  trang_thai: TrangThaiGoi
  /** Dòng "Mã nguồn" của thư mục trên máy (commit + ngày). */
  dang_co?: string
  ban_moi?: string
  ghi_chu?: string
  /** Số byte phải tải (gói mã, cộng python/ khi thư viện đổi). */
  co_tai?: number
}
export interface TienDo { buoc: 'tai' | 'tat' | 'chep' | 'khoi_dong', da: number, tong: number }
export const kiemGoiMa = (mayChu: string, thuMuc: string) => invoke<GoiMa>('kiem_goi_ma', { mayChu, thuMuc })
/** Tải + kiểm chữ ký + thay mã trong thư mục; giao diện đang chạy thì tắt rồi bật lại. true = đã thay. */
export const caiGoiMa = (mayChu: string, thuMuc: string) => invoke<boolean>('cai_goi_ma', { mayChu, thuMuc })
/** Nghe tiến độ của caiGoiMa → hàm hủy nghe. */
export const ngheTienDo = (f: (t: TienDo) => void) => listen<TienDo>('cap_nhat_tien_do', e => f(e.payload))
