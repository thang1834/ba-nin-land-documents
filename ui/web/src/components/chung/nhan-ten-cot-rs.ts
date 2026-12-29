// Tên cột Rà soát OCR máy chủ trả hiện theo ngôn ngữ (#1046 đợt 74; #1672 tách khỏi ra_soat_ocr/ra-soat.ts lên chung/
// vì khung Lịch sử cũng cần nhãn này mà lich-su-ra-soat.ts dùng lich_su/lich-su.ts — để trong ra_soat_ocr/ tạo vòng
// module lich_su <-> ra_soat_ocr. Module lá: chỉ phụ thuộc ngon-ngu; ra-soat.ts re-export giữ đường import cũ.
import { chu, type KhoaChu } from '../../ngon-ngu'

const KHOA_TEN_COT: Record<string, KhoaChu> = {
  'Số phát hành GCN': 'rsfd.cot_c', 'Ngày cấp GCN': 'rsfd.cot_d', 'Số vào sổ GCN': 'rsfd.cot_e', 'Họ và tên': 'rsfd.cot_h', 'Số định danh / CCCD': 'rsfd.cot_i', 'Ngày sinh': 'rsfd.cot_j', 'Giới tính': 'rsfd.cot_k', 'Địa chỉ thường trú': 'rsfd.cot_l', 'Pháp nhân trên GCN': 'rsfd.cot_m', 'Vai trò pháp nhân': 'rsfd.cot_n', 'Tên người SD hiện tại': 'rsfd.cot_o', 'CCCD người SD hiện tại': 'rsfd.cot_p', 'Địa chỉ người SD hiện tại (2 cấp)': 'rsfd.cot_q', 'Lý do thay đổi': 'rsfd.cot_r', 'Số tờ ghi trên GCN': 'rsfd.cot_t', 'Số thửa ghi trên GCN': 'rsfd.cot_u', 'Số tờ BĐĐC': 'rsfd.cot_v', 'Số thửa BĐĐC': 'rsfd.cot_w', 'Địa chỉ thửa đất': 'rsfd.cot_x', 'Loại đất 1': 'rsfd.cot_z', 'Diện tích 1': 'rsfd.cot_aa', 'Nguồn gốc 1': 'rsfd.cot_ab', 'Loại đất 2': 'rsfd.cot_ae', 'Diện tích 2': 'rsfd.cot_af', 'Nguồn gốc 2': 'rsfd.cot_ag', 'Loại đất 3': 'rsfd.cot_aj', 'Diện tích 3': 'rsfd.cot_ak', 'Nguồn gốc 3': 'rsfd.cot_al', 'Phân loại thửa đất': 'rsfd.cot_ay', 'Số CMND trên GCN': 'rsfd.cot_az',
  'Họ tên': 'rsfd.cot_h', 'Địa chỉ thửa': 'rsfd.cot_x', 'Mã': 'rsfd.cot_c', 'Tờ': 'rsfd.cot_t', 'Thửa': 'rsfd.cot_u',
}
export const nhanTenCotRs = (v: string): string => (KHOA_TEN_COT[v] ? chu(KHOA_TEN_COT[v]) : v)
