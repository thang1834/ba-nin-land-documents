// Khung Lịch sử của một hồ sơ Tiếp nhận (CN-11, 29/11/2026): kiểu dữ liệu GET /api/v1/tiep-nhan/{id}/lich-su và chữ hiện của từng thao tác.

export interface ViecLs { hanh_dong: string; ten: string; chi_tiet: string }
export interface ThaoTacLs {
  luot: string; luc: string; ai: string; tu_dong: boolean; viec: ViecLs[]; da_hoan_tac: boolean; hoan_tac_duoc: boolean
}
export interface LichSuHoSoTt { thao_tac: ThaoTacLs[]; hoan_tac: { luot: string; ten: string } | null; ly_do: string }

/** Người làm: tên, việc nền của máy chủ thì "Máy chủ". */
export const nguoiLam = (t: Pick<ThaoTacLs, 'ai' | 'tu_dong'>) => (t.tu_dong ? 'Máy chủ' : t.ai || 'Không rõ')

/** Một dòng chữ cho một việc: "Xoay trang · GCN 1 · 90°". */
export const cauViec = (v: ViecLs) => (v.chi_tiet ? `${v.ten} · ${v.chi_tiet}` : v.ten)

/** Câu hỏi lại trước khi hoàn tác. */
export const cauHoiHoanTac = (ten: string) => `Hoàn tác "${ten}"? Hồ sơ trở về đúng như trước thao tác đó.`
