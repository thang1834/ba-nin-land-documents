// Hồ sơ đơn ĐKĐĐ trong các phiên OCR đơn của thôn (ddk_<thôn> — quét / OCR, không làm ở trang Nhập đơn) ở cột Theo ngày (18/11/2026,
// người dùng: "dựa vào data, những ngày cũ hơn thì gom vào 1 ngày, những ngày mới thì cập nhật cho đúng"). Cùng ngày ("Đối với các đơn
// được scan và ocr đã xử lý thì cũng load data ra nhé. Ngoài ra cái chế độ ocr chỉ xem này bỏ đi"): bấm → kết quả đọc nạp vào form như
// đơn mới (GET …/ho-so-ddk/form — core/nhap_don_form.form_ocr); PDF đơn / CCCD ở menu chuột phải.
// Máy chủ: ui/core/don_phien_ddk.py (khóa ngày, mục "Trước 17.11"), GET /api/nhap-don/da-luu (trên máy) và GET /api/v1/dia-ban/{id}/don
// (máy chủ trung tâm) trả `ho_so` của ngày đang xem. Tách khỏi HangHoSoDdk.vue để test không cần Nuxt UI.

/** Một hồ sơ phiên đơn. id: trên máy '<phiên>/<mã>', trên máy chủ trung tâm id hồ sơ. gio: giờ hồ sơ vào phiên — '' ở mục "Trước 17.11". */
export interface HoSoDdk {
  id: string | number; ma: string; ho_ten: string; thon: string; phien: string; so_thua: number; luc: string; khoa: string; gio: string
  co_don: boolean; co_gt: boolean
}

/** Khóa ngày của mục gộp hồ sơ không rõ ngày tới / tới trước 17.11 (máy chủ trả kèm nhãn "Trước 17.11"). */
export const KHOA_TRUOC = 'truoc'
export const NHAN_LOAI = 'OCR'
export const CAU_LOAI = 'Hồ sơ đơn quét, đã OCR'

/** Dòng phụ của một hồ sơ: ngày (kết quả tìm) hoặc giờ · thôn · số thửa · thiếu CCCD. */
export function nhanPhuHoSo(h: HoSoDdk, nhanNgay?: string): string {
  return [nhanNgay ?? h.gio, h.thon, h.so_thua ? `${h.so_thua} thửa` : '', h.co_gt ? '' : 'thiếu CCCD'].filter(Boolean).join(' · ')
}

/** Chữ rê chuột: họ tên đầy đủ, mã, phiên, cách mở. */
export function cauHoSo(h: HoSoDdk): string {
  return [h.ho_ten, h.ma, `Phiên ${h.phien}`, 'Bấm: nạp vào form · chuột phải: xem PDF, xuất PDF'].filter(Boolean).join('\n')
}

/** GET /api/nhap-don/ho-so-ddk/form (trên máy) | /api/v1/ho-so-ddk/{id}/form (máy chủ trung tâm): ô nhập của trang dựng từ kết quả đọc. */
export interface FormHoSo { ma: string; phien: string; form: Record<string, unknown>; ngay_don: string }

/** Nhãn một mục ngày: mục gộp dùng nhãn máy chủ gửi, ngày thường → 'dd.mm.yy' qua `nhanNgay`. */
export function nhanMucNgay(n: { ngay: string; nhan?: string }, nhanNgay: (iso: string) => string): string {
  return n.ngay === KHOA_TRUOC ? n.nhan || 'Trước 17.11' : nhanNgay(n.ngay)
}
