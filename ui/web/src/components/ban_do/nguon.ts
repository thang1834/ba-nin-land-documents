// Nguồn dữ liệu của trang Bản đồ (15/11/2026): bản đồ ở MÁY NÀY (ui/api/routers/ban_do.py — tờ đọc từ .dgn trên máy hoặc trên kho) hay
// ở MÁY CHỦ TRUNG TÂM (trung_tam/routers/ban_do.py — docs/may-chu-trung-tam.md mục 5j). Hai nguồn trả cùng một dạng cho trang.
// Khác nhau khi xem trên máy chủ trung tâm:
// - bản đồ + Bước 1 do quản trị viên đẩy lên bằng lệnh day_len; quy chủ trên thẻ thửa ghi vào máy chủ (16/11/2026 — người có quyền sửa
//   địa bàn; quyền xem thì thẻ chỉ xem);
// - Thôn / TDP: ô riêng của trang (tham số `tdp`, các TDP có phiên Bước 1 riêng trên máy chủ — tq.tdp_ds), không theo thanh bên của máy;
// - quản trị viên đẩy bản đồ mới → sự kiện 'ban_do' → trang đọc lại; người khác quy chủ → sự kiện 'quy_chu' → trang đọc lại thửa đó (`nghe`).
import { api, LoiApi } from '../../api/client'
import { ngheSuKien, trungTam } from '../../api/trung-tam'
import type { CanQuyChu } from './TheCanQuyChu.vue'
import type { DuLieuTo, KetQuaTimChu, ToTatCa } from '../chung/ban-do/ban-do-leaflet'
import type { DichQuyChu, KetQuaLuu, The } from '../chung/ban-do/tu-luu-quy-chu'
import type { TongQuan } from './tong-quan'

export type MotTo = Omit<DuLieuTo, 'ds_to'> & { loi?: string[]; canh_bao?: string[] }
export type ToTatCaVe = ToTatCa & { loi?: string[] }
type Tham = Record<string, string>

export interface NguonBanDo {
  /** Thẻ thửa có tab Quy chủ (sửa tên chủ / ghi chú) khi tổng quan cho phép (máy chủ trung tâm: tq.sua_duoc). */
  quyChu: (tq: TongQuan | null) => boolean
  /** Đọc thẻ / lưu ô quy chủ (tab Quy chủ của thẻ thửa). */
  dichQuyChu: DichQuyChu
  tongQuan(): Promise<TongQuan>
  to(tham: Tham): Promise<MotTo>
  nhieuTo(tham: Tham): Promise<{ to: ToTatCaVe[] }>
  canQuyChu(tham?: Tham): Promise<CanQuyChu>
  timChu(q: string): Promise<KetQuaTimChu>
  /** Nghe thay đổi từ sau sự kiện `tu` → hàm dừng; null khi nguồn không có luồng sự kiện. banDo: bản đồ / Bước 1 vừa đẩy lên;
   *  quyChu(mã): một thửa vừa được quy chủ (kể cả do chính trang này). */
  nghe(tu: number, ng: { banDo: () => void; quyChu: (ma: string) => void }): (() => void) | null
}

// ------------------------------------------------------------------------------------------------ máy này
export const nguonMay: NguonBanDo = {
  quyChu: () => true,
  dichQuyChu: {
    the: tham => api.get<The>('/api/ban-do/thua', tham),
    luu: than => api.put<KetQuaLuu>('/api/ban-do/quy-chu', than),
  },
  tongQuan: () => api.get<TongQuan>('/api/ban-do/tong-quan'),
  to: tham => api.get<MotTo>('/api/ban-do/to', tham),
  nhieuTo: tham => api.get<{ to: ToTatCaVe[] }>('/api/ban-do/nhieu-to', tham),
  canQuyChu: tham => api.get<CanQuyChu>('/api/ban-do/can-quy-chu', tham),
  timChu: q => api.get<KetQuaTimChu>('/api/ban-do/tim-chu', { q }),
  nghe: () => null,
}

// ------------------------------------------------------------------------------------------------ máy chủ trung tâm
export const CAU_CHUA_CHON_DIA_BAN = 'Chưa chọn địa bàn trên máy chủ trung tâm.'

/** diaBanId(): địa bàn trên máy chủ; tdp(): Thôn / TDP đang chọn ở ô của trang ('' = cả xã) — gửi kèm mọi lượt đọc / lưu theo TDP. */
export function taoNguonTrungTam(diaBanId: () => number | null, tdp: () => string = () => ''): NguonBanDo {
  const goc = () => {
    const id = diaBanId()
    if (id === null) throw new LoiApi(404, 'chua_chon_dia_ban', CAU_CHUA_CHON_DIA_BAN)
    return `/api/v1/dia-ban/${id}/ban-do`
  }
  const theoTdp = (tham: Tham = {}) => (tdp() ? { ...tham, tdp: tdp() } : tham)
  return {
    quyChu: tq => !!tq?.sua_duoc,
    dichQuyChu: {
      the: async tham => trungTam.get<The>(`${goc()}/thua`, theoTdp(tham)),
      luu: async than => trungTam.put<KetQuaLuu>(`${goc()}/quy-chu`, { ...than, tdp: tdp() }),
    },
    tongQuan: async () => trungTam.get<TongQuan>(`${goc()}/tong-quan`),
    to: async tham => trungTam.get<MotTo>(`${goc()}/to`, theoTdp(tham)),
    nhieuTo: async tham => trungTam.get<{ to: ToTatCaVe[] }>(`${goc()}/nhieu-to`, theoTdp(tham)),
    canQuyChu: async tham => trungTam.get<CanQuyChu>(`${goc()}/can-quy-chu`, theoTdp(tham)),
    timChu: async q => trungTam.get<KetQuaTimChu>(`${goc()}/tim-chu`, { q }),
    nghe(tu, ng) {
      const id = diaBanId()
      return ngheSuKien(tu, sk => {
        if (sk.dia_ban_id !== id) return
        if (sk.doi_tuong === 'ban_do') ng.banDo()
        else if (sk.doi_tuong === 'quy_chu' && typeof sk.du_lieu?.ma === 'string') ng.quyChu(sk.du_lieu.ma)
      })
    },
  }
}
