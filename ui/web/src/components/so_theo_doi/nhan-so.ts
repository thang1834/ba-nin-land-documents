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

// Câu lỗi máy chủ Sổ theo dõi hiện theo ngôn ngữ (#1046 đợt 140): routers/so_theo_doi.py + tracker_io.validate
// (qua trung_tam/theo_doi.kiem_thay_doi). English trước đây chỉ còn câu chung theo mã (du_lieu_sai/khong_co…)
// nên nơi gọi khớp câu gốc tiếng Việt (LoiApi.loiGoc) qua helper này, không khớp thì giữ câu chung theo mã.
// Tiếng Việt nguyên từng chữ; tên cột/thôn/email/mã hồ sơ giữ nguyên (cột + giá trị chọn dịch qua nhanCotSo/
// nhanGiaTriSo như bảng), câu lạ hiện nguyên văn.
const chuThonSo = (v: string): string =>
  v === 'TDP' ? chu('qtth.chu_tdp') : v === 'thôn / TDP' ? chu('qtth.chu_thon_tdp') : chu('qtth.chu_thon')

const KHOA_LOI_SO: Record<string, KhoaChu> = {
  'Lọc phải là một trong (tất cả), Đã nộp, Chưa nộp.': 'std.loi_loc',
  'Không có địa bàn này.': 'std.loi_khong_co_dia_ban',
  'Địa bàn chưa khai thôn cũ để xem theo đó.': 'std.loi_chua_khai_thon_cu',
  'Sổ không có sheet đó.': 'std.loi_sheet',
  'Máy chủ chưa nối Google Drive nên chưa có bản Google Sheet — báo quản trị viên.': 'std.loi_chua_drive_sheet',
  'Chưa có sổ theo dõi của địa bàn này.': 'std.loi_chua_co_so',
  'Địa chỉ Gmail không hợp lệ.': 'std.loi_gmail',
  'Không có dòng này trong sổ theo dõi.': 'std.loi_khong_co_dong',
  'Dòng này chưa ghi mã hồ sơ ở cột Hồ sơ GCN/GT hay Đơn ĐKĐĐ.': 'std.loi_dong_chua_ma',
  'Hồ sơ của dòng này không có file đó — mở lại hộp Xem hồ sơ.': 'std.loi_ho_so_khong_file',
  'Máy chủ chưa đặt thư mục kho tệp nên chưa xem được hồ sơ — báo quản trị viên.': 'std.loi_chua_kho_xem',
  'File này của hồ sơ chưa có trên máy chủ.': 'std.loi_tep_chua_co',
  'Dòng này vừa được người khác sửa — chưa ghi; xem bản mới rồi sửa lại.': 'std.loi_dong_vua_sua',
}

/** Một lỗi validate của tracker_io (`{mã}: cột "{cột}" không được sửa trên web` / `{mã}: "{cột}" phải là
 *  một trong ['…', '…']` — danh sách là chữ Python của DROPDOWNS); null khi lạ. */
function nhanLoiValidateSo(v: string): string | null {
  let m = v.match(/^(.+?): cột "(.+)" không được sửa trên web$/)
  if (m) return chu('std.cot_khong_sua', { k: m[1]!, c: nhanCotSo(m[2]!) })
  m = v.match(/^(.+?): "(.+)" phải là một trong \[(.+)\]$/)
  if (m) {
    const cot = m[2]!
    const ds = m[3]!.split(', ').map(x => x.replace(/^'|'$/g, ''))
    return chu('std.cot_lua_chon', { k: m[1]!, c: nhanCotSo(cot), ds: ds.map(x => `'${nhanGiaTriSo(cot, x)}'`).join(', ') })
  }
  return null
}

export function nhanLoiSo(v: string | null | undefined): string {
  if (!v) return ''
  if (KHOA_LOI_SO[v]) return chu(KHOA_LOI_SO[v])
  let m = v.match(/^Không có cột "(.+)" để sắp xếp\.$/)
  if (m) return chu('std.loi_cot_sap', { cot: nhanCotSo(m[1]!) })
  m = v.match(/^Địa bàn chưa khai tờ bản đồ của (thôn \/ TDP|thôn|TDP) để xem theo đó\.$/)
  if (m) return chu('std.loi_chua_khai_to', { thon: chuThonSo(m[1]!) })
  m = v.match(/^Chọn Xem theo (thôn \/ TDP|thôn|TDP) \/ thôn cũ trước khi chọn \1\.$/)
  if (m) return chu('std.loi_chon_xem_theo', { thon: chuThonSo(m[1]!) })
  m = v.match(/^Không có "(.+)" trong danh sách (thôn cũ|thôn \/ TDP|thôn|TDP)\.$/)
  if (m) return chu('std.loi_khong_co_thon', { thon: m[1]!, ds: m[2] === 'thôn cũ' ? chu('std.thon_cu').toLowerCase() : chuThonSo(m[2]!) })
  m = v.match(/^(\S+) không có trong danh sách chia sẻ\.$/)
  if (m) return chu('std.loi_email_khong_co', { email: m[1]! })
  m = v.match(/^Chưa có hồ sơ (.+) trên máy chủ \(chưa OCR, hoặc mã trong sổ sai\) — kiểm lại mã ở cột Hồ sơ GCN\/GT \/ Đơn ĐKĐĐ\.$/)
  if (m) return chu('std.loi_chua_co_ho_so_ma', { ma: m[1]! })
  // kiem_thay_doi ghép nhiều lỗi validate bằng '; ' — dịch hết mới hiện, có câu lạ giữ nguyên cả chuỗi
  const phan = v.split('; ').map(nhanLoiValidateSo)
  if (phan.every(x => x !== null)) return phan.join('; ')
  return v
}
