// Nguồn dữ liệu của trang Sổ theo dõi (15/11/2026): sổ ở MÁY NÀY (ui/api/routers/so_theo_doi.py — file xlsx hoặc Google Sheet của kho)
// hay ở MÁY CHỦ TRUNG TÂM (trung_tam/routers/so_theo_doi.py — docs/may-chu-trung-tam.md mục 5h). Hai nguồn trả cùng một dạng cho trang.
// Khác nhau khi làm trên máy chủ trung tâm:
// - lưu THEO DÒNG: mỗi thửa một lệnh sửa mang `phien_ban` của dòng lúc đọc. Người khác vừa sửa dòng đó (409 kèm bản mới): ô nào của
//   mình mà họ KHÔNG đụng tới thì ghi tiếp lên bản mới; ô họ cũng vừa sửa thì không đè, báo trùng kèm giá trị đang có;
// - chưa có: sắp theo cột, ô "Chỉ dòng có cảnh báo", cột Mở hồ sơ (trang ẩn các thứ này), liên kết Google Sheet.
import { api, LoiApi } from '../../api/client'
import { trungTam } from '../../api/trung-tam'
import { chuoi, type DemSua } from '../chung/dem-sua'

export interface CotMay { ten: string; sua: boolean; lua_chon: string[] | null; an_san: boolean; thieu: boolean }
export interface MoHoSo { ma: string; phien: string; url?: string }
export type Dong = Record<string, unknown> & { _mo: MoHoSo | null }
export interface TrangSo {
  che_do: string; phien_ban: string; sheets: { ma: string; nhan: string }[]; sheet: string; cot: CotMay[]; thieu: string[]
  canh_bao_cau_truc: string; link_sheet: { url: string; duong_dan: string } | null; tong: number; so_khop: number; trang: number
  so_trang: number; moi_trang: number; cau_dong: string; dong: Dong[]; sap: string; giam: boolean
}
export interface XungDot { khoa: string; cot: string; ly_do: string; hien_tai?: string }
export interface KetQua { ghi_may: number; ghi: [string, string][]; xung_dot: XungDot[]; khong_co: string[]; canh_bao: string[]; cau: string }
export interface LocSo { sheet: string; gcn: string; don: string; tim: string; canhBao: boolean; trang: number; sap?: string; giam?: boolean }

export interface NguonSo {
  doc(l: LocSo): Promise<TrangSo>
  /** Ghi mọi ô trong đệm của sheet (kể cả thửa đang bị lọc khuất). */
  luu(sheet: string, dem: DemSua): Promise<KetQua>
  docLai(): Promise<void>
}

// ------------------------------------------------------------------------------------------------ máy này
export const nguonMay: NguonSo = {
  doc: l => api.get<TrangSo>('/api/so-theo-doi/dong', {
    sheet: l.sheet || undefined, gcn: l.gcn, don: l.don, tim: l.tim || undefined, canh_bao: l.canhBao || undefined, trang: l.trang,
    sap: l.sap || undefined, giam: l.giam || undefined,
  }),
  luu: (sheet, dem) => api.post<KetQua>('/api/so-theo-doi/luu', {
    sheet, thay_doi: Object.fromEntries(Object.entries(dem).map(([k, d]) => [k, { ...d.o }])),
  }),
  docLai: async () => { await api.post('/api/so-theo-doi/doc-lai') },
}

// ------------------------------------------------------------------------------------------------ máy chủ trung tâm
export const CHE_DO_TRUNG_TAM = 'trung_tam'
export const MOI_TRANG = 500
export const CAU_CHUA_CO_SO = 'Chưa có sổ theo dõi của địa bàn này trên máy chủ trung tâm — quản trị viên đẩy sổ lên trước.'
export const LY_DO_TRUNG = 'người khác vừa sửa ô này'

interface SoTt {
  cot: string[]; cot_vang: string[]; lua_chon: Record<string, string[]>; an_san: string[]
  cac_tab: { ten: string; nhan: string; tong: number }[]; tab: string; tong: number; dong: Record<string, unknown>[]
}
const nghin = (n: number) => n.toLocaleString('vi-VN')

export function taoNguonTrungTam(diaBanId: () => number | null): NguonSo {
  /** Sửa một dòng; 409 → ô người kia không đụng tới thì ghi tiếp lên bản mới (một lần), ô họ cũng sửa thì báo trùng. */
  async function luuDong(khoa: string, dong: Record<string, unknown>, o: Record<string, { goc: string; moi: string }>, kq: KetQua) {
    let thay = Object.fromEntries(Object.entries(o).map(([c, x]) => [c, x.moi]))
    let phienBan = Number(dong.phien_ban)
    for (let lan = 0; lan < 2 && Object.keys(thay).length; lan++) {
      try {
        await trungTam.patch(`/api/v1/so-theo-doi/${Number(dong.id)}`, { phien_ban: phienBan, thay_doi: thay })
        for (const c of Object.keys(thay)) kq.ghi.push([khoa, c])
        return
      } catch (e) {
        if (!(e instanceof LoiApi)) throw e
        if (e.status === 404) {
          kq.khong_co.push(khoa)
          return
        }
        const moi = e.than.hien_tai as Record<string, unknown> | undefined
        if (e.ma !== 'du_lieu_doi' || !moi) throw e
        const con: Record<string, string> = {}
        for (const [c, v] of Object.entries(thay)) {
          if (chuoi(moi[c]) === o[c]!.goc) con[c] = v
          else if (chuoi(moi[c]) !== v) kq.xung_dot.push({ khoa, cot: c, ly_do: LY_DO_TRUNG, hien_tai: chuoi(moi[c]) })
          else kq.ghi.push([khoa, c])                    // người kia vừa ghi đúng giá trị mình định ghi
        }
        thay = con
        phienBan = Number(moi.phien_ban)
        if (lan === 1) for (const c of Object.keys(thay)) kq.xung_dot.push({ khoa, cot: c, ly_do: 'dòng đang được người khác sửa liên tục — lưu lại sau' })
      }
    }
  }

  return {
    async doc(l) {
      const id = diaBanId()
      if (id === null) throw new LoiApi(404, 'chua_co_so', CAU_CHUA_CO_SO)
      const r = await trungTam.get<SoTt>(`/api/v1/dia-ban/${id}/so-theo-doi`, {
        tab: l.sheet || undefined, tim: l.tim || undefined, gcn: l.gcn, don: l.don, bo_qua: (Math.max(1, l.trang) - 1) * MOI_TRANG, gioi_han: MOI_TRANG,
      })
      if (!r.cac_tab.length) throw new LoiApi(404, 'chua_co_so', CAU_CHUA_CO_SO)
      const soTrang = Math.max(1, Math.ceil(r.tong / MOI_TRANG))
      const trang = Math.min(Math.max(1, l.trang), soTrang)
      if (trang !== l.trang && r.tong) return this.doc({ ...l, trang })        // trang vượt số trang (lọc vừa thu hẹp): về trang cuối
      const dau = (trang - 1) * MOI_TRANG
      return {
        che_do: CHE_DO_TRUNG_TAM, phien_ban: '', sheets: r.cac_tab.map(t => ({ ma: t.ten, nhan: t.nhan })), sheet: r.tab,
        cot: r.cot.map(c => ({ ten: c, sua: r.cot_vang.includes(c), lua_chon: r.lua_chon[c] ?? null, an_san: r.an_san.includes(c), thieu: false })),
        thieu: [], canh_bao_cau_truc: '', link_sheet: null, tong: r.cac_tab.find(t => t.ten === r.tab)?.tong ?? r.tong, so_khop: r.tong, trang,
        so_trang: soTrang, moi_trang: MOI_TRANG, sap: '', giam: false,
        cau_dong: r.tong ? `Dòng ${nghin(dau + 1)}–${nghin(dau + r.dong.length)} / ${nghin(r.tong)}` : 'Không có dòng nào khớp bộ lọc.',
        dong: r.dong.map(d => ({ ...d, _mo: null })),
      }
    },
    async luu(_sheet, dem) {
      const kq: KetQua = { ghi_may: 0, ghi: [], xung_dot: [], khong_co: [], canh_bao: [], cau: '' }
      for (const [khoa, d] of Object.entries(dem)) await luuDong(khoa, d.dong, { ...d.o }, kq)
      const n = new Set(kq.ghi.map(x => x[0])).size
      kq.cau = n ? `Đã lưu ${n} thửa lên máy chủ trung tâm.` : ''
      return kq
    },
    async docLai() { /* máy chủ trung tâm không giữ bản nhớ nào của sổ: trang đọc lại là có bản mới nhất */ },
  }
}
