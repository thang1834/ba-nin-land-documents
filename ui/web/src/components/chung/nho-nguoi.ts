// Bản nhớ mang DỮ LIỆU HỒ SƠ trong trình duyệt (ô đang sửa dở, đơn đang nhập dở: họ tên, số định danh, địa chỉ thửa) — 28/11/2026,
// docs/ke-hoach-cai-thien.md BM-12 + phần còn lại của CN-9. Máy ở xã dùng chung: nhiều người đăng nhập lần lượt trên cùng trình duyệt,
// cùng thẻ. Quy tắc chung (mỗi nơi ghi / đọc tự giữ khuôn của mình: ra_soat_ocr/nhap-nho.ts, chung/dem-nho.ts, nhap_don/don.ts):
//   - bản nhớ mang Gmail người ghi + lúc ghi; lúc đọc phải đúng người đang đăng nhập (bản của người khác không bao giờ được nạp) và
//     chưa quá NHO_NGUOI_HAN_MS;
//   - đăng xuất / hết phiên 401 (api/web.ts datPhienWeb(null), api/ngoai-tuyen.ts xoaNgoaiTuyen) → donNhoNguoi: bỏ hết và KHÓA GHI —
//     trang còn đang mở (sắp bị gỡ, ghi nốt lúc rời trang) không viết lại bản vừa dọn; trang được dựng lại (vỏ chỉ dựng trang khi đã
//     có phiên đăng nhập) gọi moGhiNho.
// Thêm bản nhớ mới mang dữ liệu hồ sơ thì thêm khóa vào KHOA_THE (sessionStorage của thẻ) / KHOA_MAY (localStorage của máy). Tùy chọn
// giao diện (độ rộng cột, cột ẩn, công tắc, bộ lọc, tờ đang xem) không thuộc loại này — để nguyên qua đăng xuất.
import { boKhoa } from './nho-phien'

export const NHO_NGUOI_HAN_MS = 24 * 3600 * 1000

/** Đúng tên, hoặc tiền tố trước dấu `:` — nháp Rà soát OCR, đệm ô chưa lưu của Sổ theo dõi (theo địa bàn), ô mã GCN đã sửa của trang
 *  Đổi tên theo mã GCN. */
const KHOA_THE = ['gtdd_rs_nhap', 'gtdd_so_dem', 'gtdd_doi_ten_sua']
/** Nháp đơn mới / đơn đã lưu đang sửa của trang Nhập đơn. */
const KHOA_MAY = ['gtdd_nd_nhap', 'gtdd_nd_nhap_sua']

let daDangXuat = false

/** Đã đăng xuất / hết phiên mà trang chưa được dựng lại: nơi ghi bản nhớ theo người không ghi gì. */
export const khoaGhiNho = (): boolean => daDangXuat

/** Đăng xuất / hết phiên: bỏ mọi bản nhớ mang dữ liệu hồ sơ và khóa ghi. */
export function donNhoNguoi(): void {
  daDangXuat = true
  boKhoa(KHOA_THE)
  boKhoa(KHOA_MAY, () => localStorage)
}

/** Một trang có bản nhớ theo người vừa được dựng (đã có phiên đăng nhập): cho ghi lại. */
export function moGhiNho(): void {
  daDangXuat = false
}
