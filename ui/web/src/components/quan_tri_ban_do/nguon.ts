// Nguồn của mục Bộ bản đồ (trang Quản trị, MucBoBanDo.vue) — 18/11/2026, người dùng chốt "làm theo đề xuất": bản web / app Windows làm
// được như bản trên máy. Trên máy: máy chủ giao diện (/api/quan-tri-ban-do/… — ui/api/routers/quan_tri_ban_do.py, thư mục ban_do/ trên
// máy, đọc bằng MicroStation qua bộ chạy). Nơi làm = Máy chủ trung tâm (bản web luôn vậy): máy chủ trung tâm (/api/v1/dia-ban/{id}/
// quan-tri-ban-do/… — trung_tam/routers/quan_tri_ban_do.py, CSDL + cây tệp của địa bàn), CÙNG KHUÔN thân gửi và trả lời. Chỗ khác:
// - tải .dgn lên: tệp lên kho theo sha256 rồi ghi vào cây tệp dau_vao/ban_do/<bộ>/ (taiLenTheoSha + duaDgn), xong xếp đọc ở máy thợ;
// - đọc là việc ở máy thợ (MicroStation ở đó) — trang xem / hủy / nhật ký ở bảng Việc đọc bản đồ (ViecMayTho), không có khối Lần đọc;
// - tổng quan của máy chủ không đọc .dgn tại chỗ (doc_duoc false) — ở đây coi là đọc được: máy thợ đọc.
import { api, LoiApi } from '../../api/client'
import { trungTam } from '../../api/trung-tam'
import type { TongQuan } from '../ban_do/tong-quan'
import { CO_TEP_TOI_DA, coMB, duaDgn, taiLenTheoSha, type TienDoDua, type ViecTho } from '../may_tho/may-tho'
import type { BangFile } from './bo-ban-do'

export type KieuDoc = 'can_doc' | 'chon' | 'tat_ca'
export interface KetQuaTai { da_chay_doc: boolean; tin: string; loi: string; dung_so_to: boolean }
export interface SuaBo { ma: string; ten: string; mau: string; xa_cu?: string }

export interface NguonBoBanDo {
  /** true: máy chủ trung tâm (đọc ở máy thợ). */
  trungTam: boolean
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

const MAY = '/api/quan-tri-ban-do'

const nguonMay: NguonBoBanDo = {
  trungTam: false,
  tongQuan: () => api.get<TongQuan>('/api/ban-do/tong-quan'),
  soDgn: async () => (await api.get<{ so_dgn: Record<string, number> }>(`${MAY}/bo`)).so_dgn,
  bangFile: ma => api.get<BangFile>(`${MAY}/bo/file`, { ma }),
  taoBo: (ten, mau) => api.post<{ ma: string }>(`${MAY}/bo`, { ten, mau }),
  suaBo: than => api.put(`${MAY}/bo`, than),
  datChinh: ma => api.put(`${MAY}/bo-chinh`, { ma }),
  boBo: ma => api.del<{ chinh: string | null }>(`${MAY}/bo`, { ma }),
  doc: (ma, kieu, ten, soTo) => api.post<{ dung_so_to: boolean }>(`${MAY}/doc`, { ma, kieu, ten, so_to: soTo }),
  taiLen: (ma, soTo, tep) => {
    const f = new FormData()
    f.append('ma', ma)
    f.append('so_to', soTo)
    for (const x of tep) f.append('tep', x, x.name)
    return api.taiLen<KetQuaTai>(`${MAY}/tai-len`, f)
  },
  xoaKhongRo: (ma, daThay) => api.del<{ da_xoa: string[] }>(`${MAY}/to-khong-ro-nguon`, { ma, da_thay: daThay }),
}

export function nguonTrungTam(diaBanId: number): NguonBoBanDo {
  const goc = `/api/v1/dia-ban/${diaBanId}/quan-tri-ban-do`
  const doc = (ma: string, kieu: KieuDoc, ten: string[], soTo: string) =>
    trungTam.post<{ viec: ViecTho; dung_so_to: boolean }>(`${goc}/doc`, { ma, kieu, ten, so_to: soTo })
  return {
    trungTam: true,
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
      const boQua = tep.filter(f => !dgn.includes(f)).map(f => `${f.name} — chỉ nhận file .dgn`)
      const lon = dgn.filter(f => f.size > CO_TEP_TOI_DA)
      if (lon.length) {
        return { da_chay_doc: false, tin: '', dung_so_to: false,
          loi: `Không tải lên: ${lon.map(f => f.name).join(', ')} lớn hơn ${coMB(CO_TEP_TOI_DA)}, máy chủ không nhận.` }
      }
      const loiBoQua = boQua.length ? `Không tải lên: ${boQua.join('; ')}` : ''
      if (!dgn.length) return { da_chay_doc: false, tin: '', loi: loiBoQua, dung_so_to: false }
      const { sha } = await taiLenTheoSha(diaBanId, dgn.map(f => ({ duong: f.name, tep: f })), baoTien)
      const kq = await duaDgn(diaBanId, ma, sha)
      const cau = `Đã đưa ${dgn.length} file .dgn lên máy chủ — thêm ${kq.them}, thay ${kq.thay}, giữ ${kq.giu}.`
      try {
        const d = await doc(ma, 'chon', dgn.map(f => f.name), soTo)
        return { da_chay_doc: true, tin: `${cau} Đã xếp đọc ở máy thợ.`, loi: loiBoQua, dung_so_to: d.dung_so_to }
      } catch (e) {
        if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') return { da_chay_doc: false, tin: cau, loi: [loiBoQua, e.loi].filter(Boolean).join('; '), dung_so_to: false }
        throw e
      }
    },
    xoaKhongRo: (ma, daThay) => trungTam.del<{ da_xoa: string[] }>(`${goc}/to-khong-ro-nguon`, { ma, da_thay: daThay }),
  }
}

/** diaBanId (khe #trung-tam của KhungNoiLam): máy chủ trung tâm; không có: máy chủ giao diện trên máy. */
export const nguonBoBanDo = (diaBanId?: number): NguonBoBanDo => (diaBanId == null ? nguonMay : nguonTrungTam(diaBanId))
