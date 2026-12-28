// Hằng số thời gian JS dùng chung (#1049 đợt 71, 77): setTimeout/setInterval
// nhận số mili giây trực tiếp, không đọc var() CSS, nên các độ trễ/nhịp
// còn viết thẳng trong src đã thành hằng số đúng giá trị cũ ở đây.
// Trễ 0 (chờ lượt tô/dựng kế tiếp) giữ nguyên literal 0 tại chỗ dùng.

/** Nhịp một giây: đồng hồ việc đang chạy, đếm ngược ghép điện thoại. */
export const NHIP_GIAY_MS = 1000

/** Gộp thay đổi rồi nạp lại: trạng thái OCR bước 4 (gọn nhất). */
export const TRE_NAP_GON_MS = 200
/** Gộp thay đổi rồi nạp/kiểm lại: bước 1, đổi tên GCN, thêm địa bàn. */
export const TRE_NAP_MS = 250
/** Đọc lại bảng/sổ sau sự kiện hoặc khi gõ lọc. */
export const TRE_DOC_LAI_MS = 300
/** Gõ tìm tên trên bản đồ rồi mới gọi tìm. */
export const TRE_TIM_TEN_MS = 350
/** Gõ tìm đơn/tiếp nhận rồi mới gọi tìm. */
export const TRE_TIM_MS = 300
/** Gom sự kiện quy chủ trên bản đồ vào một lượt đọc lại. */
export const TRE_GOM_SU_KIEN_MS = 500
/** Gộp thay đổi rồi nạp/ghi nháp: đơn, tiếp nhận, rà soát OCR. */
export const TRE_NAP_CHAM_MS = 400
/** Gõ đơn rồi mới lưu nháp. */
export const TRE_LUU_NHAP_MS = 600

/** Xoá dấu "đã chép" ở trình xem ảnh. */
export const TRE_XOA_DAU_CHEP_ANH_MS = 700
/** Xoá dấu "đã chép" neo mục ở trang hướng dẫn. */
export const TRE_XOA_DAU_CHEP_NEO_MS = 1500

/** Đo khung in sau khi dựng. */
export const TRE_DO_KHUNG_IN_MS = 50
/** Đo lại khung in khi kích thước đổi. */
export const TRE_DO_LAI_KHUNG_IN_MS = 30

/** Cập nhật kích thước bản đồ sau khi khung đổi. */
export const TRE_CAP_NHAT_BAN_DO_MS = 50
/** Cập nhật thanh quẹt so sánh bản đồ. */
export const TRE_QUET_BAN_DO_MS = 300
/** Hiện dấu đang nạp lớp bản đồ (tránh nháy khi nạp nhanh). */
export const TRE_HIEN_DANG_NAP_MS = 300
/** Chờ ảnh bản đồ in giải mã xong. */
export const TRE_GIAI_MA_ANH_MS = 300

/** Thu hồi URL tệp tải xuống sau khi bấm tải. */
export const TRE_THU_HOI_URL_MS = 10_000
/** Thu hồi URL đơn in (giữ lâu hơn cho tab in). */
export const TRE_THU_HOI_URL_DON_MS = 120_000

/** Trễ hiện tooltip (Nuxt UI nhận số mili giây trực tiếp). */
export const TRE_TOOLTIP_MS = 150

/** Thời gian hiện thông báo nổi mặc định của Nuxt UI toaster (ms). */
export const THOI_GIAN_THONG_BAO_MS = 5000
/** Giây hiện thông báo nổi: mặc định / dài (lỗi, việc xong, lỗi lạ) / ngắn (chép không được). */
export const GIAY_THONG_BAO_MAC_DINH = 5
export const GIAY_THONG_BAO_DAI = 8
export const GIAY_THONG_BAO_NGAN = 4

/** Tripod điện thoại: nhịp chờ khung camera đầu tiên + chờ thử lại khi mất mạng. */
export const NHIP_CHO_KHUNG_TRIPOD_MS = 100
export const TRE_THU_LAI_TRIPOD_MS = 2000
/** Cách tối thiểu giữa hai lượt tự đồng bộ Drive khi mở tab Tiến độ thẻ thửa. */
export const CACH_TU_DONG_BO_DRIVE_MS = 60_000

/** Nhịp hỏi phiên Chỉ in CCCD khi còn thiếu mặt / ảnh đang xử lý nền. */
export const NHIP_HOI_PHIEN_CCCD_MS = 2000
