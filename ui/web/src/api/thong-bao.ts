// Thông báo nổi (toast) kiểu tối góc trên phải (01 mục 9). Gọi được ngoài component: dùng hàng chờ, UApp gắn useToast lúc khởi động.
import type { LoiApi } from './client'

type Muc = 'info' | 'warning' | 'error' | 'success'
type Toast = { add: (t: { title?: string; description?: string; icon?: string; duration?: number }) => unknown }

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

export function thongBao(cau: string, muc: Muc = 'info', giay = 5) {
  const t = { title: cau, icon: BIEU_TUONG[muc], duration: giay * 1000 }
  if (toast) toast.add(t)
  else cho.push(t)
}

export function baoLoi(e: LoiApi) {
  thongBao(e.loi, e.status === 423 || e.status === 409 ? 'warning' : 'error', 8)
}
