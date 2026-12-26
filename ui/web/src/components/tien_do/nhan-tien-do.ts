// Nhãn máy chủ của sáu ô số + thanh Tiến độ hiện theo ngôn ngữ (#1046 đợt 67): máy chủ trả chữ tiếng Việt
// (ui/core/tien_do_hien.py o_so/thanh), trang ánh xạ sang khóa td.* — tiếng Việt nguyên văn, nhãn/câu lạ
// giữ nguyên chữ máy chủ. Gợi ý dài (goi_y) còn nguyên văn, để đợt sau.
import { chu, type KhoaChu } from '../../ngon-ngu'

const KHOA_O_SO: Record<string, KhoaChu> = {
  'Thửa Bước 1': 'td.cot_thua_buoc1', 'Hồ sơ quét': 'td.cot_ho_so_quet', 'Đã OCR': 'td.cot_da_ocr',
  'Dòng đã kiểm': 'td.cot_dong_da_kiem', 'Báo cáo Bước 5': 'td.o_bao_cao_buoc5', 'Đã thu GCN (sổ)': 'td.cot_da_thu_gcn_so',
}

export const nhanOSo = (v: string): string => (KHOA_O_SO[v] ? chu(KHOA_O_SO[v]) : v)

/** Dòng phụ của ô số: 'còn N cần quy chủ' / 'còn N' / 'N hồ sơ đã bàn giao' / '+N ngoài phân loại' (N giữ nguyên cách ghi số máy chủ). */
export function nhanPhuOSo(v: string): string {
  let m = v.match(/^còn (.+) cần quy chủ$/)
  if (m) return chu('td.phu_con_can_quy_chu', { n: m[1]! })
  m = v.match(/^còn (.+)$/)
  if (m) return chu('td.phu_con', { n: m[1]! })
  m = v.match(/^(.+) hồ sơ đã bàn giao$/)
  if (m) return chu('td.phu_da_ban_giao', { n: m[1]! })
  m = v.match(/^\+(.+) ngoài phân loại$/)
  if (m) return chu('td.phu_ngoai_phan_loai', { n: m[1]! })
  return v
}

const KHOA_THANH: Record<string, KhoaChu> = {
  'Quy chủ': 'td.thanh_quy_chu', 'Hồ sơ đã nộp': 'td.thanh_ho_so_da_nop', 'OCR hồ sơ': 'td.thanh_ocr_ho_so',
  'Rà soát OCR': 'td.thanh_ra_soat_ocr', 'Bàn giao': 'td.thanh_ban_giao',
}

/** Chữ thanh 'Nhãn: a/b (p %)' — chỉ dịch nhãn trước dấu hai chấm, số/tỉ lệ giữ nguyên. */
export function nhanChuThanh(v: string): string {
  const m = v.match(/^([^:]+): (.+)$/)
  return m && KHOA_THANH[m[1]!] ? `${chu(KHOA_THANH[m[1]!]!)}: ${m[2]}` : v
}

const KHOA_CHU_THICH: Record<string, KhoaChu> = {
  'thửa cần quy chủ đã có tên chủ': 'td.thanh_chu_thich_quy_chu',
  'thửa có chủ đã thu GCN hoặc nộp đơn ĐKĐĐ (theo sổ)': 'td.thanh_chu_thich_ho_so_da_nop',
  'hồ sơ quét đã có kết quả Bước 4': 'td.thanh_chu_thich_ocr_ho_so',
  'dòng rà soát đã kiểm hoặc loại bỏ': 'td.thanh_chu_thich_ra_soat_ocr',
  'hồ sơ đã kiểm đã đánh dấu bàn giao (sổ bàn giao)': 'td.thanh_chu_thich_ban_giao',
}

export const nhanChuThichThanh = (v: string): string => (KHOA_CHU_THICH[v] ? chu(KHOA_CHU_THICH[v]) : v)
