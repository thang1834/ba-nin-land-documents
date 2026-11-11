// Chữ đứng trước ba ô chọn của khối "Địa bàn làm việc" ở thanh bên (11/11/2026, người dùng: "làm lại UI UX chỗ này cho hợp lí hơn — ví
// dụ Bắc Ninh giờ là thành phố rồi"): cấp đơn vị THẬT của địa bàn đang chọn do máy chủ trả (cap_tinh 'Thành phố' / 'Tỉnh', cap_xa 'Xã' /
// 'Phường' / 'Đặc khu' — config.cap_tinh, cap_xa đọc DIA_CHI_2_CAP); '' = máy chủ chưa biết → chữ chung. Tên truy cập (aria-label) của
// ô luôn là tên chung NHAN_* — các câu hướng dẫn ở trang khác gọi "ô Phường / xã", "ô Thôn / TDP của thanh bên".
export const NHAN_TINH = 'Tỉnh / thành phố'
export const NHAN_XA = 'Phường / xã'
export const NHAN_THON = 'Thôn / TDP'

/** Dòng tỉnh: 'Thành phố' / 'Tỉnh'; chưa biết → 'Tỉnh / TP' (cột chữ hẹp, tên đầy đủ ở title). */
export const chuTinh = (cap?: string | null): string => cap || 'Tỉnh / TP'

/** Dòng phường / xã: 'Xã' / 'Phường' / 'Đặc khu'; chưa biết → 'Phường / xã'. */
export const chuXa = (cap?: string | null): string => cap || NHAN_XA

/** Dòng thôn theo cấp của địa bàn: xã có Thôn, phường có TDP (tổ dân phố); cấp khác / chưa biết → 'Thôn / TDP'. */
export const chuThon = (capXa?: string | null): string => capXa === 'Xã' ? 'Thôn' : capXa === 'Phường' ? 'TDP' : NHAN_THON
