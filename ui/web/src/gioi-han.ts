// Hằng số giới hạn hiển thị/nhập liệu JS dùng chung (#1049 đợt 73, 75, 76, 77, 78, 79): số mục
// liệt kê tối đa trong thông báo/mô tả và số ký tự chép lỗi nhận số
// trực tiếp, không đọc var() CSS, nên các số còn viết thẳng tại chỗ
// dùng đã thành hằng số đúng giá trị cũ ở đây. Cắt chuỗi ngày ISO
// slice(0, 10) là định dạng ngày, không phải giới hạn hiển thị.

/** Số mục tóm tắt tối đa: tên file quá lớn, mã dòng rời trang. */
export const SO_MUC_TOM_TAT = 5
/** Số mục liệt kê tối đa: file bỏ qua, mã sửa, thửa chưa lưu. */
export const SO_MUC_LIET_KE = 10
/** Số mục chi tiết tối đa: tờ không rõ nguồn, mã bàn giao hạn lưu. */
export const SO_MUC_CHI_TIET = 20
/** Số việc máy thợ gần nhất hiện trong danh sách việc. */
export const SO_VIEC_GAN_NHAT = 30
/** Số ký tự tối đa của chi tiết lỗi lạ để chép gửi hỗ trợ. */
export const KY_TU_CHEP_LOI_TOI_DA = 4000

/** Độ dài mã ĐVHC (xã) nhập ở quản trị địa bàn. */
export const DAI_MA_DVHC = 5
/** Số ký tự tối đa ghi chú bàn giao báo cáo rà soát OCR. */
export const DAI_GHI_CHU_BAN_GIAO_TOI_DA = 300
/** Số ký tự tối đa ô kỳ báo cáo ngày gõ tay. */
export const DAI_KY_BAO_CAO_TOI_DA = 80
/** Số máy thợ tối đa chia việc OCR bước 4. */
export const SO_MAY_OCR_TOI_DA = 8
/** Số luồng OCR song song mặc định khi máy thợ chưa báo. */
export const WORKERS_OCR_MAC_DINH = 4
/** Số dòng ô ghi chú thẻ thửa / thông báo xác nhận nhập đơn. */
export const DONG_GHI_CHU = 3
/** Số dòng ô thôn cũ / nơi nhận nhập đơn. */
export const DONG_NGAN = 2
/** Số dòng ô điền nhanh nhập đơn. */
export const DONG_DIEN_NHANH = 6

/** Số dòng/mục khung chờ (skeleton) theo thang dùng chung: ít (chia sẻ/báo cáo ngắn, thẻ chụp, ô lọc) / hồ sơ / kỳ tiến độ / báo cáo ngày + ô số tổng quan / mặc định KhungCho + tiếp nhận / hướng dẫn / sổ theo dõi. */
export const DONG_CHO_3 = 3
export const DONG_CHO_4 = 4
export const DONG_CHO_5 = 5
export const DONG_CHO_6 = 6
export const DONG_CHO_MAC_DINH = 8
export const DONG_CHO_10 = 10
export const DONG_CHO_12 = 12

/** Số thông báo nổi tối đa cùng lúc: web / trang Chụp điện thoại. */
export const SO_THONG_BAO_TOI_DA = 5
export const SO_THONG_BAO_CHUP = 2
/** Số lượt chờ khung camera đầu tiên của tripod điện thoại. */
export const SO_LAN_CHO_KHUNG_TRIPOD = 20

/** Số sha256 mỗi lô hỏi máy chủ tệp còn thiếu khi đưa hồ sơ quét. */
export const SO_SHA_MOI_LO = 500
/** Số việc máy thợ tải về mỗi lần đọc danh sách việc của địa bàn. */
export const SO_VIEC_MAY_THO_TAI = 100
/** Số ký tự ngữ cảnh trước chỗ khớp khi trích đoạn hỏi đáp hướng dẫn. */
export const KY_TU_NGU_CANH_HOI_DAP = 40
/** Số tờ tối đa của một dãy tờ gõ tay ở quản trị bản đồ (như máy chủ). */
export const SO_TO_MOI_DAI_TOI_DA = 500

/** Số mục bộ đệm thời gian tải tài nguyên của trình duyệt. */
export const DEM_THOI_GIAN_TAI_NGUYEN = 3000
/** Bề rộng dòng khung chờ chữ: nền % và bước giảm theo vòng 3 dòng. */
export const RONG_CHO_CHU_NEN = 100
export const RONG_CHO_CHU_BUOC = 12
export const RONG_CHO_CHU_VONG = 3
