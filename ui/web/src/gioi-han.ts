// Hằng số giới hạn hiển thị JS dùng chung (#1049 đợt 73): số mục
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
