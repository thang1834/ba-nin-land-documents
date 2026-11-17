// Nguồn của hộp Đối chiếu chủ (DoiChieuChu.vue — 17/11/2026): đơn đã lưu và danh sách phân loại ở MÁY NÀY (ui/api/routers/
// nhap_don_doi_chieu.py — sổ đơn + nhật ký quy chủ Excel) hay ở MÁY CHỦ TRUNG TÂM (trung_tam/routers/doi_chieu_chu.py — đơn trong bảng
// don_dkdd, Thông tin chủ ghi vào quy_chu_sua như thẻ thửa trang Bản đồ; docs/may-chu-trung-tam.md mục 5m). Hai nguồn trả cùng một dạng
// nên hộp dùng một màn hình; chỉ câu nói chỗ ghi khác nhau.
import { api } from '../../api/client'
import { trungTam } from '../../api/trung-tam'
import type { BangLech } from './doi-chieu'

export interface NguonDoiChieu {
  bang(): Promise<BangLech>
  dungTenDon(ids: string[]): Promise<{ so_thua: number; bo_qua: number }>
  giuNguyen(ids: string[]): Promise<{ so_dong: number; bo_qua: number }>
  /** Câu dưới câu hỏi Dùng tên trên đơn: ghi vào đâu. */
  cauGhi: string
}

export const CAU_GHI_MAY = 'Ghi vào nhật ký quy chủ (ban_do/nhat_ky_quy_chu.xlsx, cột Thông tin chủ, tên cũ → tên mới) rồi ghi nền file '
  + 'phân loại. Xóa đơn sau đó không trả lại tên cũ.'
export const CAU_GHI_TT = 'Ghi vào quy chủ trên máy chủ trung tâm (cột Thông tin chủ, nhật ký tên cũ → tên mới) như quy chủ trên Bản đồ. '
  + 'Hủy đơn sau đó không trả lại tên cũ.'

/** diaBan: id địa bàn trên máy chủ trung tâm (trang Nhập đơn khi Nơi làm = Máy chủ trung tâm / bản web); không có → máy này. */
export function nguonDoiChieu(diaBan?: number | null): NguonDoiChieu {
  if (diaBan == null) {
    return {
      bang: () => api.get<BangLech>('/api/nhap-don/doi-chieu-chu'),
      dungTenDon: ids => api.post('/api/nhap-don/doi-chieu-chu/dung-ten-don', { ids }),
      giuNguyen: ids => api.post('/api/nhap-don/doi-chieu-chu/giu-nguyen', { ids }),
      cauGhi: CAU_GHI_MAY,
    }
  }
  const goc = `/api/v1/dia-ban/${diaBan}/nhap-don/doi-chieu-chu`
  return {
    bang: () => trungTam.get<BangLech>(goc),
    dungTenDon: ids => trungTam.post(`${goc}/dung-ten-don`, { ids }),
    giuNguyen: ids => trungTam.post(`${goc}/giu-nguyen`, { ids }),
    cauGhi: CAU_GHI_TT,
  }
}
