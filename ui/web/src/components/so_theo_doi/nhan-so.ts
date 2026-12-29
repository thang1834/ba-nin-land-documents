// Tên cột + giá trị ô chọn / cột Kiểm tra bảng Sổ theo dõi theo ngôn ngữ đang chọn (#1046 đợt 119, 125):
// máy chủ trả tên cột và giá trị tiếng Việt (`cot[].ten`, `lua_chon` DROPDOWNS của 2_gcn_tracker,
// câu công thức KIEM_TRA_MAU); khóa cột sổ/quy chủ dùng lại bảng Lịch sử (KHOA_COT_SO_LS), cột
// Kiểm tra thêm khóa riêng; cột/giá trị lạ (sổ cấu trúc khác, sửa tay) giữ nguyên văn. Khóa cột
// và giá trị gửi/lưu không đổi — chỉ chữ hiển thị.
import { chu, type KhoaChu } from '../../ngon-ngu'
import { KHOA_COT_SO_LS } from '../lich_su/lich-su'

const KHOA_COT_SO: Record<string, KhoaChu> = { ...KHOA_COT_SO_LS, 'Kiểm tra': 'std.cot_kiem_tra' }

export const nhanCotSo = (ten: string): string => (KHOA_COT_SO[ten] ? chu(KHOA_COT_SO[ten]) : ten)

/** Khóa giá trị ô chọn theo cột + giá trị máy chủ (DROPDOWNS của scripts/2_gcn_tracker.py);
 *  dùng lại khóa giá trị Lịch sử ls.gt_* (đợt 109) và tt.phan_loai_da_xac_minh. */
const KHOA_GT_SO: Record<string, Record<string, KhoaChu>> = {
  'Xác minh chủ': { 'Chưa xác minh': 'ls.gt_chua_xac_minh', 'Đã xác minh': 'tt.phan_loai_da_xac_minh', 'Đã đối chiếu': 'ls.gt_da_doi_chieu' },
  'Chủ sử dụng xác minh': { 'Chưa xác minh': 'ls.gt_chua_xac_minh', 'Đã xác minh': 'tt.phan_loai_da_xac_minh', 'Đã đối chiếu': 'ls.gt_da_doi_chieu' },
  'Tình trạng cấp GCN': { 'Chưa xác minh': 'ls.gt_chua_xac_minh', 'Đã cấp': 'ls.gt_da_cap', 'Chưa cấp': 'ls.gt_chua_cap' },
  'Tình trạng giấy': { 'Chưa rõ': 'ls.gt_chua_ro', 'Còn giữ': 'ls.gt_con_giu', 'Báo mất': 'ls.gt_bao_mat', 'Hư hỏng': 'ls.gt_hu_hong' },
  'Đã thu CCCD': { 'Chưa': 'ls.gt_chua', 'Đã thu CCCD': 'ls.gt_da_thu_cccd' },
  'Đã thu GCN': { 'Chưa': 'ls.gt_chua', 'Đã thu GCN': 'td.cot_da_thu_gcn', 'Không áp dụng': 'ls.gt_khong_ap_dung' },
  // câu công thức cột Kiểm tra (KIEM_TRA_MAU) — cùng khóa cảnh báo quy tắc lúc sửa (dem-sua.ts)
  'Kiểm tra': {
    'Chưa cấp GCN → Đã thu GCN phải là Không áp dụng': 'std.kiem_chua_cap',
    'Báo mất: ghi lý do chưa thu, không đánh Không áp dụng': 'std.kiem_bao_mat',
    'Đã xác minh nhưng trống chủ sử dụng': 'std.kiem_da_xac_minh',
  },
}

/** Giá trị ô Sổ theo dõi theo ngôn ngữ: chỉ khớp mẫu đã biết theo đúng cột (ô chọn + Kiểm tra);
 *  giá trị lạ/sửa tay và cột khác giữ nguyên văn. */
export function nhanGiaTriSo(cot: string, v: string): string {
  const khoa = KHOA_GT_SO[cot]?.[v]
  return khoa ? chu(khoa) : v
}
