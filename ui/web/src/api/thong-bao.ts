// Thông báo nổi (toast) kiểu tối góc trên phải (01 mục 9). Gọi được ngoài component: dùng hàng chờ, UApp gắn useToast lúc khởi động.
import type { LoiApi } from './client'

type Muc = 'info' | 'warning' | 'error' | 'success'
export interface NutThongBao { label: string; onClick: () => void }
type Toast = { add: (t: { title?: string; description?: string; icon?: string; duration?: number; actions?: Record<string, unknown>[] }) => unknown }

let toast: Toast | null = null
const cho: Array<Parameters<Toast['add']>[0]> = []

const BIEU_TUONG: Record<Muc, string> = {
  info: 'material-symbols-light:info-outline',
  warning: 'material-symbols-light:warning-outline',
  error: 'material-symbols-light:error-outline',
  success: 'material-symbols-light:check-circle-outline',
}

export function ganToast(t: Toast) {
  toast = t
  while (cho.length) t.add(cho.shift()!)
}

/** Thông báo nổi. 18/11/2026: lỗi ('error') không tự tắt và có nút Chép lỗi (người dùng rời bàn / đọc chưa kịp vẫn thấy, gửi được
 *  nguyên câu); `nut`: nút thêm (vd Mở trang) — có nút thì cũng không tự tắt. */
export function thongBao(cau: string, muc: Muc = 'info', giay = 5, nut: NutThongBao[] = []) {
  const ds = muc === 'error' ? [...nut, { label: 'Chép lỗi', onClick: () => { void navigator.clipboard?.writeText(cau).catch(() => {}) } }] : nut
  const t = { title: cau, icon: BIEU_TUONG[muc], duration: ds.length ? 0 : giay * 1000,
    actions: ds.length ? ds.map(n => ({ label: n.label, color: 'neutral', variant: 'outline', size: 'xs', onClick: n.onClick })) : undefined }
  if (toast) toast.add(t)
  else cho.push(t)
}

export function baoLoi(e: LoiApi) {
  thongBao(e.loi, e.status === 423 || e.status === 409 ? 'warning' : 'error', 8)
}
