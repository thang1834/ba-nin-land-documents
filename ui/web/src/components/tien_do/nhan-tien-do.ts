// Nhãn máy chủ của sáu ô số + thanh Tiến độ hiện theo ngôn ngữ (#1046 đợt 67): máy chủ trả chữ tiếng Việt
// (ui/core/tien_do_hien.py o_so/thanh), trang ánh xạ sang khóa td.* — tiếng Việt nguyên văn, nhãn/câu lạ
// giữ nguyên chữ máy chủ. Gợi ý dài (goi_y) + câu chưa có kết quả theo ngôn ngữ từ đợt 68.
import { chu, type KhoaChu } from '../../ngon-ngu'
import type { Cot } from '../chung/bang'
import type { DuLieuBieuDo } from '../chung/bieu-do'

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

const KHOA_GOI_Y: Record<string, KhoaChu> = {
  'Thửa trong kết quả Bước 1, kể cả thửa UBND': 'td.goi_y_o_thua_buoc1',
  'Thư mục hồ sơ trong dau_vao/ho_so_quet/<thôn>/': 'td.goi_y_o_ho_so_quet',
  'Hồ sơ đã có kết quả Bước 4 (tong_ket.json của phiên thôn)': 'td.goi_y_o_da_ocr',
  'Trạng thái Đã kiểm + Loại bỏ trên tổng dòng của các bảng rà soát': 'td.goi_y_o_dong_da_kiem',
  'Dòng Đã thu GCN trong sheet THEO DÕI của sổ (danh sách phân loại ban đầu; Bước 5 tự đánh dấu) — chưa có sổ theo dõi': 'td.goi_y_o_da_thu_gcn_chua_so',
}

/** Gợi ý dài của sáu ô số: câu cố định ánh xạ thẳng, câu kèm số tách số giữ nguyên cách ghi máy chủ. */
export function nhanGoiYOSo(v: string): string {
  if (KHOA_GOI_Y[v]) return chu(KHOA_GOI_Y[v])
  let m = v.match(/^Thửa trong kết quả Bước 1, kể cả thửa UBND: (.+) có chủ \(đã xử lý — đi tiếp luồng scan GCN \/ đơn ĐKĐĐ\), (.+) cần quy chủ \(đất ở \/ nông nghiệp chưa có chủ \+ UBND \+ đất khác\)$/)
  if (m) return chu('td.goi_y_o_thua_buoc1_chi_tiet', { co_chu: m[1]!, can: m[2]! })
  m = v.match(/^Số file báo cáo đã xuất; (.+)\/(.+) thôn đã có báo cáo\. Sổ bàn giao: (.+) hồ sơ đã bàn giao, (.+) hồ sơ đã kiểm chờ bàn giao$/)
  if (m) return chu('td.goi_y_o_bao_cao_ban_giao', { a: m[1]!, b: m[2]!, c: m[3]!, d: m[4]! })
  m = v.match(/^Số file báo cáo đã xuất; (.+)\/(.+) thôn đã có báo cáo$/)
  if (m) return chu('td.goi_y_o_bao_cao', { a: m[1]!, b: m[2]! })
  m = v.match(/^Dòng Đã thu GCN trong sheet THEO DÕI của sổ \(danh sách phân loại ban đầu; Bước 5 tự đánh dấu\); sổ (.+) thửa, (.+) đã nộp đơn ĐKĐĐ\. Sheet HỒ SƠ OCR — thửa có hồ sơ mà không có trong danh sách phân loại, tính riêng: (.+) thửa, (.+) đã thu GCN$/)
  if (m) return chu('td.goi_y_o_da_thu_gcn_chi_tiet', { so_thua: m[1]!, don: m[2]!, ngoai_thua: m[3]!, ngoai_gcn: m[4]! })
  return v
}

/** Câu máy chủ khi địa bàn chưa có kết quả bước nào; câu lạ giữ nguyên. */
export const nhanCauTienDo = (v: string): string => (v.startsWith('Địa bàn chưa có kết quả bước nào —') ? chu('td.cau_chua_co_kq') : v)

// Nhãn biểu đồ + tab Theo thời gian máy chủ trả (#1046 đợt 69): loại/trục/nhóm của bốn biểu đồ Tiến độ,
// nhãn + đơn vị sự kiện, chỉ số mốc, cột bảng tăng theo kỳ, câu một mốc và chú thích kỳ. Tên thôn/nhãn kỳ
// là dữ liệu nên giữ nguyên; nhãn lạ hiện nguyên văn. Giá trị gốc không đổi, chỉ chữ hiện theo ngôn ngữ.
const KHOA_BIEU_DO: Record<string, KhoaChu> = {
  'Nhóm': 'td.cot_nhom', 'Thôn': 'td.bd_thon', 'Thửa': 'td.cot_thua', 'Hồ sơ quét': 'td.cot_ho_so_quet',
  'Dòng rà soát': 'td.bd_dong_ra_soat', 'Đã kiểm': 'td.cot_da_kiem', 'Loại bỏ': 'td.cot_loai_bo',
  'Chưa kiểm': 'td.cot_chua_kiem', 'Đã OCR': 'td.cot_da_ocr', 'Chưa OCR': 'td.bd_chua_ocr',
  'Có chủ': 'td.cot_co_chu', 'Đã quy chủ': 'td.cot_da_quy_chu', 'Chưa quy chủ': 'td.cot_chua_quy_chu',
  'Đã thu GCN': 'td.cot_da_thu_gcn', 'Đã nộp đơn ĐKĐĐ': 'td.cot_da_nop_don', 'Còn thu hồ sơ / đơn': 'td.cot_con_thu',
  'Đất ở': 'td.nhom_dat_o', 'Đất nông nghiệp': 'td.nhom_dat_nn', 'Đất UBND': 'td.nhom_dat_ubnd',
  'Đất khác': 'td.nhom_dat_khac', 'Tổng': 'td.nhom_tong', '(chưa gán thôn)': 'td.chua_gan_thon',
  'Hồ sơ OCR mới': 'td.sk_ho_so_ocr_moi', 'Lần xuất báo cáo Bước 5': 'td.sk_xuat_bao_cao',
  'Thửa phân loại Bước 1': 'td.sk_thua_phan_loai', 'Dòng đã kiểm': 'td.cot_dong_da_kiem',
  'Thửa đã thu GCN (sổ)': 'td.chi_so_thua_thu_gcn', 'Thửa đã nộp đơn ĐKĐĐ (sổ)': 'td.chi_so_thua_nop_don',
  'Hồ sơ đã OCR': 'td.chi_so_ho_so_da_ocr', 'Thửa đã quy chủ (Bước 1)': 'td.chi_so_thua_quy_chu',
  'Kỳ': 'td.cot_ky',
}
const KHOA_DON_VI: Record<string, KhoaChu> = {
  'hồ sơ': 'td.don_vi_ho_so', 'lần': 'td.don_vi_lan', 'thửa': 'td.don_vi_thua',
}

export const nhanSuKien = (v: string): string => (KHOA_BIEU_DO[v] ? chu(KHOA_BIEU_DO[v]) : v)
export const nhanDonVi = (v: string): string => (KHOA_DON_VI[v] ? chu(KHOA_DON_VI[v]) : v)

/** Nhãn trục số: 'Hồ sơ OCR mới (hồ sơ)' / 'Cộng dồn (hồ sơ)' — dịch cả nhãn lẫn đơn vị trong ngoặc. */
export function nhanTrucSo(v: string | undefined): string | undefined {
  if (!v) return v
  const m = v.match(/^(.+) \(([^()]+)\)$/)
  if (m && KHOA_DON_VI[m[2]!]) {
    if (m[1] === 'Cộng dồn') return chu('td.bd_cong_don_truc', { don_vi: nhanDonVi(m[2]!) })
    if (KHOA_BIEU_DO[m[1]!]) return `${chu(KHOA_BIEU_DO[m[1]!]!)} (${nhanDonVi(m[2]!)})`
  }
  return nhanSuKien(v)
}

/** Một biểu đồ máy chủ trả → bản hiện theo ngôn ngữ (trục, thứ tự nhóm, loại, từng dòng); màu/số giữ nguyên. */
export function nhanBieuDoTienDo(dl: DuLieuBieuDo): DuLieuBieuDo {
  return {
    ...dl,
    truc_nhom: dl.truc_nhom ? nhanSuKien(dl.truc_nhom) : dl.truc_nhom,
    truc_so: nhanTrucSo(dl.truc_so),
    thu_tu: dl.thu_tu?.map(nhanSuKien),
    loai: dl.loai.map(nhanSuKien),
    dong: dl.dong.map(d => ({ ...d, nhom: nhanSuKien(d.nhom), loai: nhanSuKien(d.loai) })),
  }
}

/** Cột bảng tăng theo kỳ: tiêu đề 'Kỳ' + năm chỉ số mốc theo ngôn ngữ; khóa trường giữ nguyên. */
export const nhanCotKy = (cot: Cot[]): Cot[] => cot.map(c => ({ ...c, nhan: nhanSuKien(c.nhan) }))

/** Câu khi mới có một mốc chụp; số/ngày giữ nguyên cách ghi máy chủ, câu lạ giữ nguyên. */
export function nhanCauMotMoc(v: string): string {
  const m = v.match(/^Mới có một mốc \((.+)\): dòng đã kiểm (.+), đã thu GCN (.+), hồ sơ đã OCR (.+)\. Từ ngày mai mở trang mới có đường theo ngày và bảng tăng theo kỳ\.$/)
  return m ? chu('td.cau_mot_moc', { ngay: m[1]!, da_kiem: m[2]!, da_thu_gcn: m[3]!, da_ocr: m[4]! }) : v
}

const KHOA_CHU_THICH_KY: Record<string, KhoaChu> = {
  'Tăng trong tuần (mốc cuối kỳ trừ mốc cuối kỳ trước; kỳ đầu bằng 0)': 'td.chu_thich_ky_tuan',
  'Tăng trong tháng (mốc cuối kỳ trừ mốc cuối kỳ trước; kỳ đầu bằng 0)': 'td.chu_thich_ky_thang',
}
export const nhanChuThichKy = (v: string): string => (KHOA_CHU_THICH_KY[v] ? chu(KHOA_CHU_THICH_KY[v]) : v)
