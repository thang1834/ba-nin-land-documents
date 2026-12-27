// Thông báo nổi (toast) kiểu tối góc trên phải (01 mục 9). Gọi được ngoài component: dùng hàng chờ, UApp gắn useToast lúc khởi động.
import type { LoiApi } from './client'
import { chu } from '../ngon-ngu'
import { GIAY_THONG_BAO_DAI, GIAY_THONG_BAO_MAC_DINH } from '../thoi-gian'

type Muc = 'info' | 'warning' | 'error' | 'success'
export interface NutThongBao { label: string; onClick: () => void }
type Toast = { add: (t: { id?: string; title?: string; description?: string; icon?: string; duration?: number; actions?: Record<string, unknown>[] }) => unknown }
/** `chep`: nội dung nút Chép lỗi chép (mặc định chính câu); `maYeuCau`: mã yêu cầu của lỗi gọi máy chủ (LoiApi.maYeuCau); `id`: thông báo
 *  cùng id đang mở thì không hiện thêm cái nữa. */
export interface ThemThongBao { chep?: string; maYeuCau?: string; id?: string }

let toast: Toast | null = null
const cho: Array<Parameters<Toast['add']>[0]> = []

const BIEU_TUONG: Record<Muc, string> = {
  info: 'material-symbols-light:info-outline',
  warning: 'material-symbols-light:warning-outline',
  error: 'material-symbols-light:error-outline',
  success: 'material-symbols-light:check-circle-outline',
}

const hai = (n: number) => String(n).padStart(2, '0')

/** Nội dung nút Chép lỗi (29/11/2026): câu lỗi (hay `noiDung` của nơi gọi), mã yêu cầu nếu có — quản trị viên tìm đúng dòng nhật ký máy
 *  chủ bằng mã này —, lúc báo lỗi (giờ máy) và trang đang mở (đường dẫn, không chuỗi truy vấn). Không thân yêu cầu, không dữ liệu nhập. */
export function chuoiChepLoi(noiDung: string, maYeuCau = '', luc = new Date(), trang = location.pathname): string {
  const gio = `${hai(luc.getDate())}/${hai(luc.getMonth() + 1)}/${luc.getFullYear()} ${hai(luc.getHours())}:${hai(luc.getMinutes())}:${hai(luc.getSeconds())}`
  return [noiDung, ...(maYeuCau ? [chu('chung.chep_ma_yeu_cau', { ma: maYeuCau })] : []), chu('chung.chep_luc', { luc: gio }), chu('chung.chep_trang', { trang })].join('\n')
}

export function ganToast(t: Toast) {
  toast = t
  while (cho.length) t.add(cho.shift()!)
}

/** Thông báo nổi. 18/11/2026: lỗi ('error') không tự tắt và có nút Chép lỗi (người dùng rời bàn / đọc chưa kịp vẫn thấy, gửi được
 *  nguyên câu); `nut`: nút thêm (vd Mở trang) — có nút thì cũng không tự tắt. Chép lỗi chép kèm mã yêu cầu, giờ, trang (chuoiChepLoi —
 *  dựng lúc báo, không phải lúc bấm). */
export function thongBao(cau: string, muc: Muc = 'info', giay = GIAY_THONG_BAO_MAC_DINH, nut: NutThongBao[] = [], them: ThemThongBao = {}) {
  const chep = muc === 'error' ? chuoiChepLoi(them.chep ?? cau, them.maYeuCau) : ''
  // trình duyệt chặn chép: thôi — câu vẫn đang hiện để đọc / chụp màn hình
  const ds = muc === 'error' ? [...nut, { label: chu('chung.chep_loi'), onClick: () => { void navigator.clipboard?.writeText(chep).catch(() => {}) } }] : nut
  const t = { ...(them.id ? { id: them.id } : {}), title: cau, icon: BIEU_TUONG[muc], duration: ds.length ? 0 : giay * 1000,
    actions: ds.length ? ds.map(n => ({ label: n.label, color: 'neutral', variant: 'outline', size: 'xs', onClick: n.onClick })) : undefined }
  if (toast) toast.add(t)
  else cho.push(t)
}

export function baoLoi(e: LoiApi, them: ThemThongBao = {}) {
  thongBao(e.loi, e.status === 423 || e.status === 409 ? 'warning' : 'error', GIAY_THONG_BAO_DAI, [], { maYeuCau: e.maYeuCau, ...them })
}
