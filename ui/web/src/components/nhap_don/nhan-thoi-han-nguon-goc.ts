// Nhãn gợi ý Thời hạn / Nguồn gốc của mặc định Nhập đơn máy chủ trả hiện theo ngôn ngữ (#1046 đợt 116 —
// TERM_OPTIONS/ORIGIN_OPTIONS của ui/core/don_dang_ky.py, danh sách nguồn gốc của scripts/ocr/validate.py):
// chỉ nhãn trong danh sách chọn đổi theo ngôn ngữ, giá trị gửi máy chủ/in trên đơn giữ nguyên từng chữ;
// gợi ý lạ (máy chủ thêm) hiện nguyên văn.
import { chu, type KhoaChu } from '../../ngon-ngu'
import type { MucChon } from '../chung/OChon.vue'

const KHOA_THOI_HAN: Record<string, KhoaChu> = {
  'Lâu dài': 'nd.th_lau_dai', '50 năm': 'nd.th_50_nam',
}
const KHOA_NGUON_GOC: Record<string, KhoaChu> = {
  'Công nhận QSDĐ như giao đất không thu tiền sử dụng đất': 'nd.ng_cn_khong_thu',
  'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất': 'nd.ng_cn_co_thu',
  'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất': 'nd.ng_nn_cn_khong_thu',
  'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất': 'nd.ng_nn_cn_co_thu',
  'Nhà nước giao đất không thu tiền sử dụng đất': 'nd.ng_nn_giao_khong_thu',
  'Nhà nước giao đất có thu tiền sử dụng đất': 'nd.ng_nn_giao_co_thu',
  'Nhà nước giao đất để quản lý': 'nd.ng_nn_giao_quan_ly',
  'Nhận chuyển nhượng đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất': 'nd.ng_chuyen_nhuong_co_thu',
  'Nhận chuyển nhượng đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất': 'nd.ng_chuyen_nhuong_khong_thu',
  'Được tặng cho đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất': 'nd.ng_tang_cho_co_thu',
  'Được tặng cho đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất': 'nd.ng_tang_cho_khong_thu',
  'Nhận thừa kế đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất': 'nd.ng_thua_ke_co_thu',
  'Nhận thừa kế đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất': 'nd.ng_thua_ke_khong_thu',
}

const muc = (ds: string[], khoa: Record<string, KhoaChu>): MucChon[] =>
  ds.map(v => ({ value: v, label: khoa[v] ? chu(khoa[v]) : v }))

export const mucThoiHan = (ds: string[]): MucChon[] => muc(ds, KHOA_THOI_HAN)
export const mucNguonGoc = (ds: string[]): MucChon[] => muc(ds, KHOA_NGUON_GOC)
