// MỌI lời gọi sang phần Rust / plugin của Tauri đi qua file này — test (Vitest) thay cả module bằng bản giả.
// Lệnh Rust (src-tauri/src/giao_dien.rs) trả lỗi là một câu tiếng Việt cho người dùng (chuỗi), hiện nguyên văn.
import { invoke } from '@tauri-apps/api/core'
import { open } from '@tauri-apps/plugin-dialog'
import { load } from '@tauri-apps/plugin-store'

export interface CaiDat {
  /** Thư mục chứa chay_giao_dien.bat (bản mã nguồn hoặc gói BaNin đã giải nén). */
  thuMuc: string
  /** Địa chỉ máy chủ trung tâm — dùng từ khi có đăng nhập (docs/may-chu-trung-tam.md). */
  mayChu: string
}

const TEP = 'cai_dat.json'

export async function docCaiDat(): Promise<CaiDat> {
  const kho = await load(TEP)
  return { thuMuc: (await kho.get<string>('thuMuc')) ?? '', mayChu: (await kho.get<string>('mayChu')) ?? '' }
}

export async function ghiCaiDat(c: CaiDat): Promise<void> {
  const kho = await load(TEP)
  await kho.set('thuMuc', c.thuMuc)
  await kho.set('mayChu', c.mayChu)
  await kho.save()
}

/** Hộp chọn thư mục của Windows → đường dẫn, null khi bấm Hủy. */
export async function chonThuMuc(): Promise<string | null> {
  const kq = await open({ directory: true, multiple: false, title: 'Chọn thư mục Bá Nin' })
  return typeof kq === 'string' ? kq : null
}

export const trangThaiMay = () => invoke<boolean>('trang_thai_may')
export const khoiDongGiaoDien = (thuMuc: string) => invoke<void>('khoi_dong_giao_dien', { thuMuc })
export const moGiaoDien = () => invoke<void>('mo_giao_dien')
/** Địa chỉ đã chuẩn hóa (chỉ phần gốc, không dấu / cuối); rỗng thì trả rỗng. Sai → ném câu lỗi. */
export const kiemDiaChiMayChu = (diaChi: string) => invoke<string>('kiem_dia_chi_may_chu', { diaChi })
