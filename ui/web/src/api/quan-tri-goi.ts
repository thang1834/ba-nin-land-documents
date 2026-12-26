// Trang Quản trị hiện theo đăng nhập (16/11/2026, người dùng: "Đăng nhập tài khoản admin thì hiển thị phần admin"): vỏ thêm trang phía
// trình duyệt (như trang Cài đặt — api/web.ts) khi Gmail đang đăng nhập là quản trị viên máy chủ trung tâm. Ẩn ở thanh bên không phải là
// chặn: mọi tuyến quản trị của máy chủ trung tâm tự kiểm vai của phiên.
import { trangThai, type Trang } from './trang-thai'
import { layPhien, trungTam } from './trung-tam'

export const TRANG_QUAN_TRI: Trang = { ma: 'quan_tri', tieu_de: 'Quản trị', nhom: 'Quản trị', khoa_tieu_de: 'vo.trang_quan_tri',
  khoa_nhom: 'vo.trang_quan_tri', bieu_tuong: 'admin_panel_settings',
  duong_dan: '/quan_tri', mac_dinh: false, can_dia_ban: false }

/** Gọi một lần lúc vỏ khởi động (sau khi có danh sách trang). Không có phiên, không phải quản trị viên hay máy chủ không trả lời → thôi. */
export async function themTrangQuanTri() {
  const ds = trangThai.khoiDong?.trang
  if (!ds || ds.some(t => t.ma === TRANG_QUAN_TRI.ma)) return
  if (!(await layPhien())) return
  try {
    const toi = await trungTam.get<{ nguoi: { vai: string } }>('/api/v1/toi')
    if (toi.nguoi.vai === 'admin' && !ds.some(t => t.ma === TRANG_QUAN_TRI.ma)) ds.push({ ...TRANG_QUAN_TRI })
  } catch { /* mất mạng / hết phiên: không có trang, mở lại app thì thử lại */ }
}
