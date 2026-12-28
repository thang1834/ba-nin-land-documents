// Nguồn dữ liệu của trang Bản đồ (15/11/2026): MÁY CHỦ TRUNG TÂM (trung_tam/routers/ban_do.py — docs/may-chu-trung-tam.md mục 5j):
// - bản đồ + Bước 1 do quản trị viên đẩy lên bằng lệnh day_len; quy chủ trên thẻ thửa ghi vào máy chủ (16/11/2026 — người có quyền sửa
//   địa bàn; quyền xem thì thẻ chỉ xem);
// - Thôn / TDP: ô riêng của trang (tham số `tdp`, các TDP có phiên Bước 1 riêng trên máy chủ — tq.tdp_ds);
// - quản trị viên đẩy bản đồ mới → sự kiện 'ban_do' → trang đọc lại; người khác quy chủ → sự kiện 'quy_chu' → trang đọc lại thửa đó (`nghe`).
import { LoiApi } from '../../api/client'
import { ngheSuKien, trungTam } from '../../api/trung-tam'
import type { CanQuyChu } from './TheCanQuyChu.vue'
import type { DuLieuTo, KetQuaTimChu, ToTatCa } from '../chung/ban-do/ban-do-leaflet'
import type { DichQuyChu, KetQuaLuu, The } from '../chung/ban-do/tu-luu-quy-chu'
import type { TongQuan } from './tong-quan'
import { chu, type KhoaChu } from '../../ngon-ngu'
import { nhanLoiDocTo } from './nhan-loi-to'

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
  /** Nghe thay đổi từ sau sự kiện `tu` → hàm dừng. banDo: bản đồ / Bước 1 vừa đẩy lên;
   *  quyChu(mã): một thửa vừa được quy chủ (kể cả do chính trang này). */
  nghe(tu: number, ng: { banDo: () => void; quyChu: (ma: string) => void }): (() => void) | null
}

// ------------------------------------------------------------------------------------------------ máy chủ trung tâm
export const CAU_CHUA_CHON_DIA_BAN: KhoaChu = 'bdo.chua_chon_dia_ban'

/** Cảnh báo tờ máy chủ dựng (`canh_bao` của tờ — trung_tam/ban_do.py + Rust parity, đúng 1 mẫu tờ đánh lại số thửa)
 *  → câu theo ngôn ngữ đang chọn; tên xã cũ giữ nguyên, câu lạ hiện nguyên văn. */
export function nhanCanhBaoTo(cau: string): string {
  const m = cau.match(/^Tờ (\S+) đã đánh lại số thửa sau sáp nhập — số thửa trên bản vẽ (.+) cũ \(tờ (\S+)\) có thể khác Bước 1: kiểm số thửa trước khi quy chủ\.$/)
  return m ? chu('bdo.cb_danh_lai', { to: m[1]!, xa: m[2]!, to_cu: m[3]! }) : cau
}

/** Lỗi tờ máy chủ dựng (`loi` của tờ: khung "Tờ {tờ} ({bộ}): {lỗi đọc}") → khung + bốn mẫu câu lỗi đọc tờ
 *  (nhanLoiDocTo, #1046 đợt 122) theo ngôn ngữ đang chọn, tên bộ giữ nguyên; câu lạ hiện nguyên văn. */
export function nhanLoiTo(cau: string): string {
  const m = cau.match(/^Tờ (\S+) \((.+)\): ([\s\S]+)$/)
  return m ? chu('bdo.loi_to', { to: m[1]!, bo: m[2]!, loi: nhanLoiDocTo(m[3]!) }) : cau
}

/** Nhãn tờ máy chủ dựng (`nhan` của tờ: `sheet_label`/`two_level_sheet_label` — "{tờ}", "{tờ} (cả N bộ)",
 *  "{tờ} (chỉ {bộ})", "{tờ} · {xã cũ}[ {tờ cũ}]", kèm " · N thửa {TDP}" khi xem theo TDP) → phần khung
 *  theo ngôn ngữ đang chọn, số tờ/tên bộ/tên xã cũ/tên TDP giữ nguyên; nhãn lạ hiện nguyên văn. */
export function nhanNhanTo(nhan: string): string {
  if (!nhan) return nhan
  let goc = nhan, hau = ''
  const mt = goc.match(/ · (\d+) thửa (.+)$/)
  if (mt) { hau = chu('bdo.nhan_thua_tdp', { n: mt[1]!, tdp: mt[2]! }); goc = goc.slice(0, mt.index) }
  const mc = goc.match(/^(.+) \(cả (\d+) bộ\)$/)
  if (mc) return mc[1]! + ' ' + chu('bdo.nhan_ca_bo', { n: mc[2]! }) + hau
  const mh = goc.match(/^(.+) \(chỉ (.+)\)$/)
  if (mh) return mh[1]! + ' ' + chu('bdo.nhan_chi_bo', { bo: mh[2]! }) + hau
  return goc + hau
}

/** diaBanId(): địa bàn trên máy chủ; tdp(): Thôn / TDP đang chọn ở ô của trang ('' = cả xã) — gửi kèm mọi lượt đọc / lưu theo TDP. */
export function taoNguonTrungTam(diaBanId: () => number | null, tdp: () => string = () => ''): NguonBanDo {
  const goc = () => {
    const id = diaBanId()
    if (id === null) throw new LoiApi(404, 'chua_chon_dia_ban', chu(CAU_CHUA_CHON_DIA_BAN))
    return `/api/v1/dia-ban/${id}/ban-do`
  }
  const theoTdp = (tham: Tham = {}) => (tdp() ? { ...tham, tdp: tdp() } : tham)
  return {
    quyChu: tq => !!tq?.sua_duoc,
    dichQuyChu: {
      the: async tham => trungTam.get<The>(`${goc()}/thua`, theoTdp(tham)),
      luu: async than => trungTam.put<KetQuaLuu>(`${goc()}/quy-chu`, { ...than, tdp: tdp() }),
      luuDon: async than => trungTam.put<KetQuaLuu>(`${goc()}/trang-thai-don`, { ...than, tdp: tdp() }),
      chuyenHangLoat: async (ma, doi) => trungTam.put(`${goc()}/trang-thai-don/hang-loat`, { ma, ...doi }),
      timChu: async q => trungTam.get(`${goc()}/tim-chu`, { q }),
      sheetDrive: async tdp => trungTam.get(`${goc()}/sheet-drive`, { tdp }),
      dongBoSheet: async (tdp, cheDo, maKeHoach) => trungTam.post(`${goc()}/dong-bo-sheet`,
        { tdp, che_do: cheDo, ...(maKeHoach ? { ma_ke_hoach: maKeHoach } : {}) }),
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
