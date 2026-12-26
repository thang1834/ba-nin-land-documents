// Nhãn hiển thị của giá trị trạng thái máy chủ trả (#1046 đợt 64): giá trị gốc tiếng Việt giữ nguyên để so sánh /
// gửi lại máy chủ, chỉ chữ hiện trên thẻ thửa, tooltip, chú giải bản đồ và bảng Cần quy chủ theo ngôn ngữ đang chọn.
// Giá trị lạ (máy chủ thêm trạng thái mới) hiện nguyên văn thay vì mất chữ.
import { chu, type KhoaChu } from '../../../ngon-ngu'

const KHOA_PHAN_LOAI: Record<string, KhoaChu> = {
  'Đã xác minh': 'tt.phan_loai_da_xac_minh', 'Có chủ': 'tt.phan_loai_co_chu', 'Chưa có chủ': 'tt.phan_loai_chua_co_chu',
  'Đất UBND': 'tt.phan_loai_dat_ubnd', 'Cần rà soát': 'tt.phan_loai_can_ra_soat', 'Khác': 'tt.phan_loai_khac',
  'Không có trong danh sách phân loại': 'tt.phan_loai_ngoai_danh_sach', 'TDP khác': 'tt.phan_loai_tdp_khac',
}
const KHOA_DON: Record<string, KhoaChu> = {
  'đã thu đơn': 'tt.trang_thai_da_thu_don', 'đã thu hồi': 'tt.trang_thai_da_thu_hoi', 'đã scan gcn': 'tt.trang_thai_da_scan_gcn',
  'đã kiểm, chưa ký': 'tt.trang_thai_da_kiem_chua_ky', 'bán': 'tt.trang_thai_ban', 'đất đấu thầu': 'tt.trang_thai_dat_dau_thau',
}
const KHOA_IN: Record<string, KhoaChu> = { 'đã in': 'tt.in_da_in', 'chưa in': 'tt.in_chua_in' }

const nhan = (bang: Record<string, KhoaChu>, v: unknown): string => {
  const s = v === null || v === undefined ? '' : String(v)
  const khoa = bang[s]
  return khoa ? chu(khoa) : s
}
/** Trạng thái phân loại thửa (ui/core/ban_do.py TRANG_THAI). */
export const nhanTrangThaiThua = (v: unknown): string => nhan(KHOA_PHAN_LOAI, v)
/** Trạng thái đơn của thửa (tab Tiến độ đơn). */
export const nhanTrangThaiDon = (v: unknown): string => nhan(KHOA_DON, v)
/** Ô In lại của thửa. */
export const nhanInLai = (v: unknown): string => nhan(KHOA_IN, v)
