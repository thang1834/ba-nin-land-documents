// MỌI lời gọi sang phần Rust / plugin của Tauri đi qua file này — test (Vitest) thay cả module bằng bản giả.
// Lệnh Rust trả lỗi là một câu tiếng Việt cho người dùng (chuỗi), hiện nguyên văn.
import { getVersion } from '@tauri-apps/api/app'
import { invoke } from '@tauri-apps/api/core'
import { load } from '@tauri-apps/plugin-store'

/** Phần cài đặt trang của app dùng (cai_dat.json). Khóa `thuMuc` của app 0.6.x (Thư mục Bá Nin) để nguyên trong file, không đọc / ghi. */
export interface CaiDat {
  /** Địa chỉ máy chủ trung tâm (docs/may-chu-trung-tam.md). */
  mayChu: string
  /** Thiết bị máy chủ đã cấp cho máy này ở lần đăng nhập trước — gửi lại để dùng tiếp thiết bị đó. */
  thietBiId: number | null
  /** Lúc bản web tải sẵn bản đồ xong (ISO, '' = chưa) — bản web ghi bằng lệnh bao_ban_do_ngoai_tuyen (src-tauri/src/ngoai_tuyen.rs). */
  banDoNgoaiTuyen?: string
}

export interface Nguoi { email: string, ho_ten: string, vai: 'admin' | 'nhan_vien' }
export interface Quyen { dia_ban: string, ten_xa: string, vai: 'sua' | 'xem' }
/** Thân của GET /api/v1/toi (phần vỏ dùng). */
export interface Toi { nguoi: Nguoi, quyen: Quyen[] }

const TEP = 'cai_dat.json'

export async function docCaiDat(): Promise<CaiDat> {
  const kho = await load(TEP)
  return { mayChu: (await kho.get<string>('mayChu')) ?? '', thietBiId: (await kho.get<number>('thietBiId')) ?? null,
    banDoNgoaiTuyen: (await kho.get<string>('banDoNgoaiTuyen')) ?? '' }
}

/** Bỏ mốc bản đồ đã tải sẵn (đăng xuất — bản web đã xóa dữ liệu lưu của nó). */
export async function xoaBanDoNgoaiTuyen(): Promise<void> {
  const kho = await load(TEP)
  await kho.delete('banDoNgoaiTuyen')
  await kho.save()
}

/** Câu lỗi của lệnh `toi` khi không tới được máy chủ (src-tauri/src/dang_nhap.rs MAT_KET_NOI — giữ đúng từng chữ). */
export const MAT_KET_NOI = 'Không kết nối được máy chủ trung tâm — kiểm tra mạng và địa chỉ ở thẻ Cài đặt.'

export async function ghiCaiDat(c: CaiDat): Promise<void> {
  const kho = await load(TEP)
  await kho.set('mayChu', c.mayChu)
  await kho.set('thietBiId', c.thietBiId)
  await kho.save()
}

/** Cửa sổ chuyển trang sang bản web của máy chủ trung tâm (`<máy chủ>/lam-viec/`); `trang` 'ban_do': thẳng trang Bản đồ (mất mạng). */
export const vaoGiaoDien = (trang?: 'ban_do') => invoke<void>('vao_giao_dien', trang ? { trang } : {})

/** Việc bản web xin trang của app làm (src-tauri/src/vao.rs `ve_vo` — cửa sổ chuyển về trang của app kèm ?viec=…&du_lieu=…). */
export type ViecVo = 'dang_nhap' | 'dang_xuat' | 'cap_nhat' | 'doi_may_chu'
export interface YeuCauVo { viec: ViecVo, du_lieu: string }
const VIEC_VO: readonly string[] = ['dang_nhap', 'dang_xuat', 'cap_nhat', 'doi_may_chu']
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
