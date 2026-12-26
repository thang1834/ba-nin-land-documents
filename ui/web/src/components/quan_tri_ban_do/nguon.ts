// Nguồn của mục Bộ bản đồ (trang Quản trị, MucBoBanDo.vue) — 18/11/2026: máy chủ trung tâm (/api/v1/dia-ban/{id}/quan-tri-ban-do/… —
// trung_tam/routers/quan_tri_ban_do.py, CSDL + cây tệp của địa bàn):
// - tải .dgn lên: tệp lên kho theo sha256 rồi ghi vào cây tệp dau_vao/ban_do/<bộ>/ (taiLenTheoSha + duaDgn), xong xếp đọc ở máy thợ;
// - đọc là việc ở máy thợ (MicroStation ở đó) — trang xem / hủy / nhật ký ở bảng Việc đọc bản đồ (ViecMayTho), không có khối Lần đọc;
// - tổng quan của máy chủ không đọc .dgn tại chỗ (doc_duoc false) — ở đây coi là đọc được: máy thợ đọc.
import { LoiApi } from '../../api/client'
import { trungTam } from '../../api/trung-tam'
import type { TongQuan } from '../ban_do/tong-quan'
import { CO_TEP_TOI_DA, coMB, duaDgn, taiLenTheoSha, type TienDoDua, type ViecTho } from '../may_tho/may-tho'
import type { BangFile } from './bo-ban-do'
import { chu } from '../../ngon-ngu'

export type KieuDoc = 'can_doc' | 'chon' | 'tat_ca'
export interface KetQuaTai { da_chay_doc: boolean; tin: string; loi: string; dung_so_to: boolean }
export interface SuaBo { ma: string; ten: string; mau: string; xa_cu?: string }

export interface NguonBoBanDo {
  tongQuan(): Promise<TongQuan>
  soDgn(): Promise<Record<string, number>>
  bangFile(ma: string): Promise<BangFile>
  taoBo(ten: string, mau: string): Promise<{ ma: string }>
  suaBo(than: SuaBo): Promise<unknown>
  datChinh(ma: string): Promise<unknown>
  boBo(ma: string): Promise<{ chinh: string | null }>
  doc(ma: string, kieu: KieuDoc, ten: string[], soTo: string): Promise<{ dung_so_to: boolean; viec?: ViecTho }>
  taiLen(ma: string, soTo: string, tep: File[], baoTien?: (t: TienDoDua) => void): Promise<KetQuaTai>
  xoaKhongRo(ma: string, daThay: number): Promise<{ da_xoa: string[] }>
}

export function nguonTrungTam(diaBanId: number): NguonBoBanDo {
  const goc = `/api/v1/dia-ban/${diaBanId}/quan-tri-ban-do`
  const doc = (ma: string, kieu: KieuDoc, ten: string[], soTo: string) =>
    trungTam.post<{ viec: ViecTho; dung_so_to: boolean }>(`${goc}/doc`, { ma, kieu, ten, so_to: soTo })
  return {
    tongQuan: async () => ({ ...(await trungTam.get<TongQuan>(`/api/v1/dia-ban/${diaBanId}/ban-do/tong-quan`)), doc_duoc: true }),
    soDgn: async () => (await trungTam.get<{ so_dgn: Record<string, number> }>(`${goc}/bo`)).so_dgn,
    bangFile: ma => trungTam.get<BangFile>(`${goc}/bo/file`, { ma }),
    taoBo: (ten, mau) => trungTam.post<{ ma: string }>(`${goc}/bo`, { ten, mau }),
    suaBo: than => trungTam.put(`${goc}/bo`, than),
    datChinh: ma => trungTam.put(`${goc}/bo-chinh`, { ma }),
    boBo: ma => trungTam.del<{ chinh: string | null }>(`${goc}/bo`, { ma }),
    doc,
    /** Chọn .dgn là đưa lên máy chủ (chỉ tải tệp máy chủ chưa có) rồi xếp đọc đúng các file đó ở máy thợ — như "chọn là lưu + đọc ngay". */
    async taiLen(ma, soTo, tep, baoTien) {
      const dgn = tep.filter(f => f.name.toLowerCase().endsWith('.dgn'))
      const boQua = tep.filter(f => !dgn.includes(f)).map(f => chu('bbd.chi_nhan_dgn', { ten: f.name }))
      const lon = dgn.filter(f => f.size > CO_TEP_TOI_DA)
      if (lon.length) {
        return { da_chay_doc: false, tin: '', dung_so_to: false,
          loi: chu('bbd.tep_lon', { ds: lon.map(f => f.name).join(', '), co: coMB(CO_TEP_TOI_DA) }) }
      }
      const loiBoQua = boQua.length ? chu('bbd.khong_tai_len', { ds: boQua.join('; ') }) : ''
      if (!dgn.length) return { da_chay_doc: false, tin: '', loi: loiBoQua, dung_so_to: false }
      const { sha } = await taiLenTheoSha(diaBanId, dgn.map(f => ({ duong: f.name, tep: f })), baoTien)
      const kq = await duaDgn(diaBanId, ma, sha)
      const cau = chu('bbd.da_dua_dgn', { so: dgn.length, them: kq.them, thay: kq.thay, giu: kq.giu })
      try {
        const d = await doc(ma, 'chon', dgn.map(f => f.name), soTo)
        return { da_chay_doc: true, tin: `${cau} ${chu('bbd.da_xep_doc')}`, loi: loiBoQua, dung_so_to: d.dung_so_to }
      } catch (e) {
        if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') return { da_chay_doc: false, tin: cau, loi: [loiBoQua, e.loi].filter(Boolean).join('; '), dung_so_to: false }
        throw e
      }
    },
    xoaKhongRo: (ma, daThay) => trungTam.del<{ da_xoa: string[] }>(`${goc}/to-khong-ro-nguon`, { ma, da_thay: daThay }),
  }
}

/** Nguồn của địa bàn `diaBanId` trên máy chủ trung tâm (KhungDiaBanTt). */
export const nguonBoBanDo = (diaBanId: number): NguonBoBanDo => nguonTrungTam(diaBanId)
