// Tên cột bảng Sổ theo dõi theo ngôn ngữ đang chọn (#1046 đợt 119): máy chủ trả tên cột tiếng Việt
// (`cot[].ten` của so-theo-doi); khóa cột sổ/quy chủ dùng lại bảng Lịch sử (KHOA_COT_SO_LS), cột
// Kiểm tra thêm khóa riêng; cột lạ (sổ cấu trúc khác) giữ nguyên tên máy chủ. Khóa cột gửi/lưu không đổi.
import { chu, type KhoaChu } from '../../ngon-ngu'
import { KHOA_COT_SO_LS } from '../lich_su/lich-su'

const KHOA_COT_SO: Record<string, KhoaChu> = { ...KHOA_COT_SO_LS, 'Kiểm tra': 'std.cot_kiem_tra' }

export const nhanCotSo = (ten: string): string => (KHOA_COT_SO[ten] ? chu(KHOA_COT_SO[ten]) : ten)
