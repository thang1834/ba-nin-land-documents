// Khung Lịch sử của một hồ sơ Tiếp nhận (CN-11, 29/11/2026): kiểu dữ liệu GET /api/v1/tiep-nhan/{id}/lich-su và chữ hiện của từng thao tác.
import { chu } from '../../ngon-ngu'
import { nhanChiTietLs, nhanTenHoanTac, nhanTenViecLs } from './nhan-lich-su-ho-so'

export interface ViecLs { hanh_dong: string; ten: string; chi_tiet: string }
export interface ThaoTacLs {
  luot: string; luc: string; ai: string; tu_dong: boolean; viec: ViecLs[]; da_hoan_tac: boolean; hoan_tac_duoc: boolean
}
export interface LichSuHoSoTt { thao_tac: ThaoTacLs[]; hoan_tac: { luot: string; ten: string } | null; ly_do: string }

/** Người làm: tên, việc nền của máy chủ thì "Máy chủ". */
export const nguoiLam = (t: Pick<ThaoTacLs, 'ai' | 'tu_dong'>) => (t.tu_dong ? chu('tn.may_chu') : t.ai || chu('tn.khong_ro'))

/** Một dòng chữ cho một việc: "Xoay trang · GCN 1 · 90°". */
export const cauViec = (v: ViecLs) => (v.chi_tiet ? `${nhanTenViecLs(v.ten)} · ${nhanChiTietLs(v.chi_tiet)}` : nhanTenViecLs(v.ten))

/** Câu hỏi lại trước khi hoàn tác. */
export const cauHoiHoanTac = (ten: string) => chu('tn.cau_hoi_hoan_tac', { ten: nhanTenHoanTac(ten) })
