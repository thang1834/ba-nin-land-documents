// Nguồn dữ liệu của trang Bản đồ (15/11/2026): bản đồ ở MÁY NÀY (ui/api/routers/ban_do.py — tờ đọc từ .dgn trên máy hoặc trên kho) hay
// ở MÁY CHỦ TRUNG TÂM (trung_tam/routers/ban_do.py — docs/may-chu-trung-tam.md mục 5j). Hai nguồn trả cùng một dạng cho trang.
// Khác nhau khi xem trên máy chủ trung tâm:
// - chỉ xem: thẻ thửa không có tab Quy chủ (máy chủ chưa nhận quy chủ); dữ liệu do quản trị viên đẩy lên bằng lệnh day_len;
// - phạm vi luôn cả xã (máy chủ không theo Thôn / TDP đang làm ở thanh bên của từng máy);
// - quản trị viên đẩy bản đồ mới → máy chủ phát sự kiện 'ban_do' → trang đang mở tự đọc lại (`nghe`).
import { api, LoiApi } from '../../api/client'
import { ngheSuKien, trungTam } from '../../api/trung-tam'
import type { CanQuyChu } from './TheCanQuyChu.vue'
import type { DuLieuTo, KetQuaTimChu, ToTatCa } from '../chung/ban-do/ban-do-leaflet'
import type { TongQuan } from './tong-quan'

export type MotTo = Omit<DuLieuTo, 'ds_to'> & { loi?: string[]; canh_bao?: string[] }
export type ToTatCaVe = ToTatCa & { loi?: string[] }
type Tham = Record<string, string>

export interface NguonBanDo {
  /** Thẻ thửa có tab Quy chủ (sửa tên chủ / ghi chú) hay chỉ xem. */
  quyChu: boolean
  tongQuan(): Promise<TongQuan>
  to(tham: Tham): Promise<MotTo>
  nhieuTo(tham: Tham): Promise<{ to: ToTatCaVe[] }>
  canQuyChu(tham?: Tham): Promise<CanQuyChu>
  timChu(q: string): Promise<KetQuaTimChu>
  /** Nghe thay đổi bản đồ từ sau sự kiện `tu` → hàm dừng; null khi nguồn không có luồng sự kiện. */
  nghe(tu: number, doi: () => void): (() => void) | null
}

// ------------------------------------------------------------------------------------------------ máy này
export const nguonMay: NguonBanDo = {
  quyChu: true,
  tongQuan: () => api.get<TongQuan>('/api/ban-do/tong-quan'),
  to: tham => api.get<MotTo>('/api/ban-do/to', tham),
  nhieuTo: tham => api.get<{ to: ToTatCaVe[] }>('/api/ban-do/nhieu-to', tham),
  canQuyChu: tham => api.get<CanQuyChu>('/api/ban-do/can-quy-chu', tham),
  timChu: q => api.get<KetQuaTimChu>('/api/ban-do/tim-chu', { q }),
  nghe: () => null,
}

// ------------------------------------------------------------------------------------------------ máy chủ trung tâm
export const CAU_CHUA_CHON_DIA_BAN = 'Chưa chọn địa bàn trên máy chủ trung tâm.'

export function taoNguonTrungTam(diaBanId: () => number | null): NguonBanDo {
  const goc = () => {
    const id = diaBanId()
    if (id === null) throw new LoiApi(404, 'chua_chon_dia_ban', CAU_CHUA_CHON_DIA_BAN)
    return `/api/v1/dia-ban/${id}/ban-do`
  }
  return {
    quyChu: false,
    tongQuan: async () => trungTam.get<TongQuan>(`${goc()}/tong-quan`),
    to: async tham => trungTam.get<MotTo>(`${goc()}/to`, tham),
    nhieuTo: async tham => trungTam.get<{ to: ToTatCaVe[] }>(`${goc()}/nhieu-to`, tham),
    canQuyChu: async tham => trungTam.get<CanQuyChu>(`${goc()}/can-quy-chu`, tham),
    timChu: async q => trungTam.get<KetQuaTimChu>(`${goc()}/tim-chu`, { q }),
    nghe(tu, doi) {
      const id = diaBanId()
      return ngheSuKien(tu, sk => { if (sk.doi_tuong === 'ban_do' && sk.dia_ban_id === id) doi() })
    },
  }
}
