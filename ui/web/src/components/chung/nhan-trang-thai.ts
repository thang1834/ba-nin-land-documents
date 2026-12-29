// Nhãn hiển thị của giá trị trạng thái máy chủ trả (#1046 đợt 64; #1672 đưa từ chung/ban-do/ lên chung/ vì thẻ thửa,
// Lịch sử, Quản trị trung tâm cùng dùng — để trong ban-do/ tạo vòng module ban-do <-> nhan-the-thua): giá trị gốc tiếng Việt giữ nguyên để so sánh /
// gửi lại máy chủ, chỉ chữ hiện trên thẻ thửa, tooltip, chú giải bản đồ và bảng Cần quy chủ theo ngôn ngữ đang chọn.
// Giá trị lạ (máy chủ thêm trạng thái mới) hiện nguyên văn thay vì mất chữ.
import { chu, type KhoaChu } from '../../ngon-ngu'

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

/** Lý do rà soát của thửa (#1046 đợt 124): 5 mẫu cố định scripts/1_process_land_data.py ghi vào cột
 * Lý do của sheet Cần rà soát (thành `ly_do_ra_soat`); lý do lạ (sửa tay trên sheet) hiện nguyên văn. */
export const nhanLyDoRaSoat = (v: unknown): string => {
  const s = v === null || v === undefined ? '' : String(v)
  if (s === 'Thiếu số tờ hoặc số thửa (không gom/xóa như trùng)') return chu('tt.ly_do_thieu_to_thua')
  if (s === 'Trống mã loại đất') return chu('tt.ly_do_trong_ma')
  let m = s.match(/^Giá trị lạ ở cột "(.+)": (.+) \(không coi là thu hồi\)$/)
  if (m) return chu('tt.ly_do_gia_tri_la_thu_hoi', { cot: m[1], gia_tri: m[2] })
  m = s.match(/^Mã loại đất ghép "(.+)": phân loại theo mã đầu "(.+)", cần xác nhận$/)
  if (m) return chu('tt.ly_do_ma_ghep', { ma: m[1], ma_dau: m[2] })
  m = s.match(/^Mã loại đất "(.+)" không có trong danh mục$/)
  if (m) return chu('tt.ly_do_ma_khong_danh_muc', { ma: m[1] })
  return s
}

/** Lý do thửa khác bộ bản đồ kia (`khac` của geojson — ui/core/ban_do._differs + Rust parity, nối '; ')
 *  theo ngôn ngữ (#1046 đợt 136): loại đất/tên chủ/số giữ nguyên, phần lạ giữ nguyên văn. */
export function nhanKhacBo(v: string | null | undefined): string {
  if (!v) return ''
  return v.split('; ').map(phan => {
    let m = phan.match(/^loại đất (\S+) → (\S+)$/)
    if (m) return chu('bdo.khac_loai_dat', { cu: m[1]!, moi: m[2]! })
    m = phan.match(/^chủ "([\s\S]*)" → "([\s\S]*)"$/)
    if (m) return chu('bdo.khac_chu', { cu: m[1]!, moi: m[2]! })
    m = phan.match(/^diện tích (\S+) → (\S+) m²$/)
    if (m) return chu('bdo.khac_dien_tich', { cu: m[1]!, moi: m[2]! })
    if (phan === 'ranh khác (tâm dịch)') return chu('bdo.khac_ranh')
    return phan
  }).join('; ')
}

/** Cảnh báo thửa trên bản vẽ (`canh_bao` của thửa — scripts/ban_do/ghep.py + Rust parity, nối '; ')
 *  theo ngôn ngữ (#1046 đợt 136): danh sách số/loại đất giữ nguyên dạng máy ghi, phần lạ giữ nguyên văn. */
export function nhanCanhBaoThua(v: string | null | undefined): string {
  if (!v) return ''
  return v.split('; ').map(phan => {
    let m = phan.match(/^nhiều số thửa chưa chọn được theo diện tích: (\[.*\])$/)
    if (m) return chu('tt.cb_nhieu_so_chua_chon', { ds: m[1]! })
    m = phan.match(/^nhiều số thửa trong một thửa: (\[.*\])$/)
    if (m) return chu('tt.cb_nhieu_so_trong_thua', { ds: m[1]! })
    m = phan.match(/^diện tích nhãn (\S+) khác diện tích tính (\S+)$/)
    if (m) return chu('tt.cb_dien_tich_nhan', { nhan: m[1]!, tinh: m[2]! })
    m = phan.match(/^nhiều loại đất: (\[.*\])$/)
    if (m) return chu('tt.cb_nhieu_loai_dat', { ds: m[1]! })
    m = phan.match(/^số thửa lấy từ nhãn đặt ngoài thửa \(cách (\S+) m\)$/)
    if (m) return chu('tt.cb_so_tu_nhan_ngoai', { m: m[1]! })
    m = phan.match(/^trùng số thửa (\S+)$/)
    if (m) return chu('tt.cb_trung_so_thua', { so: m[1]! })
    if (phan === 'không có số thửa') return chu('tt.cb_khong_so_thua')
    return phan
  }).join('; ')
}

/** Tên sheet nguồn Bước 1 (`sheet_nguon`/`sheet` của thửa — SHEET_NGUON của trung_tam/dong_bo_tdp.py)
 *  theo ngôn ngữ (#1046 đợt 137); tên lạ (sheet sửa tay) hiện nguyên văn. */
const KHOA_SHEET_NGUON: Record<string, KhoaChu> = {
  'Đất ở': 'tt.sheet_dat_o', 'Đất NN': 'tt.sheet_dat_nn', 'Đất khác': 'tt.sheet_dat_khac',
}
export const nhanSheetNguon = (v: unknown): string => nhan(KHOA_SHEET_NGUON, v)
