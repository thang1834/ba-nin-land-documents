// Hằng số kích thước JS dùng chung (#1049 đợt 72, 77, 78): chiều cao khung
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

/** Khung xem ảnh: tỉ lệ phóng tối thiểu/tối đa (lần so với cỡ gốc). */
export const PHONG_ANH_TOI_THIEU = 0.05
export const PHONG_ANH_TOI_DA = 8
/** Khung xem ảnh: hệ số phóng/thu một bước phím + nhấp đúp. */
export const BUOC_PHONG_ANH = 1.25
export const BUOC_THU_ANH = 0.8
export const HE_SO_PHONG_DUP = 2
/** Khung xem ảnh: phóng lăn chuột tối đa mỗi sự kiện + hệ số khi giữ Ctrl. */
export const HE_SO_LAN_ANH_TOI_DA = 1.2
export const HE_SO_LAN_ANH_CTRL = 0.01
/** Khung xem ảnh tới ô: tỉ lệ phóng tối đa khi có hộp / chỉ có dòng. */
export const PHONG_TOI_O_TOI_DA = 4
export const PHONG_TOI_DONG_TOI_DA = 3
/** Khung xem ảnh tới ô: đệm bề rộng hộp, bề rộng hộp tối thiểu và phần cao trang hiện (tỉ lệ trang). */
export const DEM_HOP_O = 0.1
export const RONG_HOP_O_TOI_THIEU = 0.35
export const TI_LE_CAO_DONG = 0.5
/** Khung xem ảnh: lề khung đỏ quanh hộp, lề trên + cao dải vàng dòng (tỉ lệ trang). */
export const LE_KHUNG_O = 0.004
export const LE_DAI_DONG = 0.06
export const CAO_DAI_DONG = 0.12
/** Khung in: cao ban đầu trước khi đo + cao tối thiểu theo nội dung (px). */
export const CAO_KHUNG_IN_BAN_DAU = 400
export const CAO_KHUNG_IN_TOI_THIEU = 200
/** Bản đồ: tỉ lệ điểm ảnh canvas nhãn tối đa; thanh vuốt so sánh giới hạn (% bề rộng). */
export const TI_LE_DIEM_ANH_TOI_DA = 2
export const VUOT_SO_SANH_TOI_THIEU = 2
export const VUOT_SO_SANH_TOI_DA = 98
/** Ký toàn màn: bề dày nét tối thiểu/tối đa và mẫu số cao khung (px CSS). */
export const DAY_NET_KY_TOI_THIEU = 2.8
export const DAY_NET_KY_TOI_DA = 4.5
export const MAU_SO_CAO_NET_KY = 70
/** Camera tripod điện thoại: bề rộng/cao khung lý tưởng xin trình duyệt (px). */
export const RONG_CAMERA_TRIPOD = 4096
export const CAO_CAMERA_TRIPOD = 3072

/** Đệm dưới vùng trang khi tính cao khung vừa cửa sổ (SplitPane, tiếp nhận). */
export const DEM_DUOI_TRANG = 36
/** Chỗ trống dưới ô chọn lưới dưới ngưỡng này thì danh sách mở lên trên (px). */
export const NGUONG_MO_LEN_DANH_SACH = 200
