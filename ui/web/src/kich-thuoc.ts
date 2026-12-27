// Hằng số kích thước JS dùng chung (#1049 đợt 72): chiều cao khung
// bảng/log/bản đồ và bề rộng cột truyền qua prop số trực tiếp (px/%),
// không đọc var() CSS, nên các số còn viết thẳng tại chỗ dùng đã thành
// hằng số đúng giá trị cũ ở đây. Cao 0 (cao theo nội dung) giữ literal.

/** Cao khung nhật ký việc máy thợ (bước 1, OCR bước 4, việc máy thợ). */
export const CAO_LOG_VIEC = 520
/** Cao khung nhật ký việc đang chạy / bảng chọn file bộ bản đồ. */
export const CAO_KHUNG_420 = 420
/** Cao bảng kế hoạch đổi tên theo mã GCN. */
export const CAO_BANG_DOI_TEN = 620
/** Cao bảng xem trước / hồ sơ báo cáo rà soát OCR. */
export const CAO_BANG_360 = 360
/** Cao bảng nhật ký đọc mã / đổi tên. */
export const CAO_BANG_400 = 400
/** Cao bảng gom báo cáo rà soát OCR. */
export const CAO_BANG_GOM = 240
/** Cao bảng chia phiên rà soát OCR. */
export const CAO_BANG_CHIA_PHIEN = 340
/** Cao bảng bản gộp bảng. */
export const CAO_BANG_BAN_GOP = 168
/** Cao bảng tổng hợp thôn / bề rộng mặc định cột theo ngày (px). */
export const CAO_BANG_TONG_HOP_THON = 300
export const RONG_COT_THEO_NGAY = 300
/** Cao khung bản đồ trang Bản đồ (bằng mặc định MapView). */
export const CAO_BAN_DO = 560

/** SplitPane: tỉ lệ khối trái mặc định/giới hạn (%) và cao tối thiểu (px). */
export const CHIA_MAC_DINH = 40
export const CHIA_TOI_THIEU = 25
export const CHIA_TOI_DA = 70
export const CHIA_CAO_TOI_THIEU = 420
/** SplitPane trang Nhập đơn: hai khối bằng nhau. */
export const CHIA_DEU = 50
export const CHIA_CAO_BAN_DAU = 620

/** Cỡ logo thanh bên / mục thanh bên (px, vuông). */
export const CO_LOGO = 24
/** Cỡ logo màn đăng nhập web (px, vuông). */
export const CO_LOGO_DANG_NHAP = 40
