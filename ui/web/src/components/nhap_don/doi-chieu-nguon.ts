// Nguồn của hộp Đối chiếu chủ (DoiChieuChu.vue — 17/11/2026): đơn đã lưu và danh sách phân loại trên MÁY CHỦ TRUNG TÂM
// (trung_tam/routers/doi_chieu_chu.py — đơn trong bảng don_dkdd, Thông tin chủ ghi vào quy_chu_sua như thẻ thửa trang Bản đồ;
// docs/may-chu-trung-tam.md mục 5m).
import { LoiApi } from '../../api/client'
import { trungTam } from '../../api/trung-tam'
import { CAU_DOC_DIA_BAN } from './don-tt'
import { chu, type KhoaChu } from '../../ngon-ngu'
import type { BangLech } from './doi-chieu'

export interface NguonDoiChieu {
  bang(): Promise<BangLech>
  dungTenDon(ids: string[]): Promise<{ so_thua: number; bo_qua: number }>
  giuNguyen(ids: string[]): Promise<{ so_dong: number; bo_qua: number }>
  /** Câu dưới câu hỏi Dùng tên trên đơn: ghi vào đâu. */
  cauGhi: string
}

export const CAU_GHI_TT: KhoaChu = 'dcc.cau_ghi'

/** diaBan: id địa bàn trên máy chủ trung tâm (chưa đọc xong địa bàn → lời gọi báo đang đọc). */
export function nguonDoiChieu(diaBan?: number | null): NguonDoiChieu {
  const goc = () => {
    if (diaBan == null) throw new LoiApi(0, 'chua_dia_ban', chu(CAU_DOC_DIA_BAN))
    return `/api/v1/dia-ban/${diaBan}/nhap-don/doi-chieu-chu`
  }
  return {
    bang: async () => trungTam.get<BangLech>(goc()),
    dungTenDon: async ids => trungTam.post(`${goc()}/dung-ten-don`, { ids }),
    giuNguyen: async ids => trungTam.post(`${goc()}/giu-nguyen`, { ids }),
    get cauGhi() { return chu(CAU_GHI_TT) },
  }
}
