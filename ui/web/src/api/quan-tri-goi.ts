// Trang Quản trị của BẢN ĐÓNG GÓI hiện theo đăng nhập (16/11/2026, người dùng: "giờ đóng gói thì đóng gói full trừ ocr thôi. Đăng nhập
// tài khoản admin thì hiển thị phần admin"). Gói có đủ trang Quản trị (pages/quan_tri.vue — địa bàn, bộ bản đồ, kho Drive, nhóm Máy chủ
// trung tâm; trừ mục Đóng gói), nhưng máy chủ giao diện của gói không liệt kê nó ở thanh bên (ui/api/trang.py ds_trang). Vỏ thêm trang phía
// trình duyệt (như trang Cài đặt — api/noi-lam.ts) khi app trao phiên máy chủ trung tâm và Gmail đó là quản trị viên. Ẩn ở thanh bên
// không phải là chặn: mọi tuyến /api/quan-tri-… của gói tự kiểm phiên quản trị viên (ui/api/quyen_quan_tri.py; client.ts gửi kèm phiên).
// Bản mã nguồn đã có trang trong danh sách → không làm gì.
import { trangThai, type Trang } from './trang-thai'
import { layPhien, trungTam } from './trung-tam'

export const TRANG_QUAN_TRI: Trang = { ma: 'quan_tri', tieu_de: 'Quản trị', nhom: 'Quản trị', bieu_tuong: 'admin_panel_settings',
  duong_dan: '/quan_tri', mac_dinh: false, can_dia_ban: false, can_kho: false }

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
