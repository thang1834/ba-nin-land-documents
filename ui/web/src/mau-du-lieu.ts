// Màu dữ liệu phía JS (#1049 đợt 43): Leaflet / canvas / biểu đồ nhận chuỗi màu trực tiếp,
// không đọc var() của CSS, nên token phía JS là các hằng số này — giá trị chép nguyên trạng
// đang dùng, đổi màu chỉ sửa một chỗ. Màu giao diện thường vẫn ở token --gtdd-* (main.css).

export const MAU_TRANG = '#fff'
export const MAU_DEN = '#000'

// Nền trang hai chế độ (#1047): meta theme-color + script chống nháy trong index.html không đọc var() trước khi CSS
// tải xong, sang-toi.ts cập nhật meta — khớp token --gtdd-nen sáng/tối ở main.css (ui-token.test.ts khóa).
export const MAU_NEN_SANG = '#ffffff'
export const MAU_NEN_TOI = '#212121'

// Bản đồ: bộ chính/phụ, viền thửa, TDP khác, rê chuột, nổi bật, ranh xứ đồng.
export const MAU_BO_CHINH = '#333'              // màu bộ chính mặc định + nhãn bộ chính ở chú giải / gạt so sánh
export const MAU_BO_PHU_MAC_DINH = '#e53935'    // viền bộ phụ khi bộ chưa có màu riêng + màu gợi ý bộ mới
export const MAU_VIEN_THUA = '#333333'          // viền thửa trên nền sáng
export const MAU_VIEN_THUA_TOI = '#ffffff'      // viền / nền mờ thửa trên nền tối (vệ tinh / chế độ tối)
export const MAU_TDP_KHAC = '#b0bec5'           // viền thửa TDP khác trên nền sáng
export const MAU_TDP_KHAC_TOI = '#e0e0e0'       // viền thửa TDP khác trên nền tối
export const MAU_RE = '#ffeb3b'                 // viền thửa đang rê chuột
export const MAU_NOI_BAT = '#ff1744'            // thửa nổi bật / tìm thấy
export const MAU_RANH_XU_DONG = '#8d6e63'       // ranh xứ đồng
export const MAU_BO_PHU_THIEU = '#999'          // nhãn bộ phụ khi chưa có bộ phụ
export const MAU_KHONG_HOP_LE = '#999999'       // màu bộ không đúng dạng #rrggbb
export const MAU_VIEN_NHAN_TOI = 'rgba(0,0,0,.8)'       // viền chữ nhãn lớp tất cả tờ trên nền tối
export const MAU_VIEN_NHAN_SANG = 'rgba(255,255,255,.9)' // viền chữ nhãn lớp tất cả tờ trên nền sáng
export const MAU_NEN_NHAN_TO = 'rgba(0,0,0,.62)'         // nền nhãn tờ lớp tất cả tờ

// Biểu đồ: bảng màu phân loại (kiểu Tableau 10), chuỗi đen một loại, "(cả xã)".
export const BANG_MAU_BIEU_DO = ['#4E79A7', '#F28E2B', '#59A14F', '#E15759', '#76B7B2', '#EDC948', '#B07AA1', '#FF9DA7', '#9C755F', '#BAB0AC']
export const MAU_CHUOI_DEN = '#0d0d0d'          // chuỗi đen máy chủ trả / đường cộng dồn
export const MAU_CHUOI_DEN_TOI = '#ececec'      // chuỗi đen ở chế độ tối
export const MAU_CA_XA_SANG = '#525252'         // "(cả xã)" trên nền sáng
export const MAU_CA_XA_TOI = '#a3a3a3'          // "(cả xã)" trên nền tối

// Hình tròn người đang làm (cùng người cùng màu ở mọi chỗ, như Google Docs).
export const BANG_MAU_NGUOI_DANG_LAM = ['#2563eb', '#16a34a', '#db2777', '#9333ea', '#ea580c', '#0891b2', '#ca8a04', '#dc2626']

// Vòng rà soát trang Tiến độ.
export const MAU_LOAI_BO_TIEN_DO = '#9ca3af'
export const MAU_CHUA_KIEM_SANG = '#e5e5e5'
export const MAU_CHUA_KIEM_TOI = '#525252'      // tối: xám trầm thay xám sáng chói
