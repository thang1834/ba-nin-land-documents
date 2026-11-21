// Nguồn dữ liệu của trang Sổ theo dõi (15/11/2026): sổ ở MÁY NÀY (ui/api/routers/so_theo_doi.py — file xlsx hoặc Google Sheet của kho)
// hay ở MÁY CHỦ TRUNG TÂM (trung_tam/routers/so_theo_doi.py — docs/may-chu-trung-tam.md mục 5h). Hai nguồn trả cùng một dạng cho trang.
// Khác nhau khi làm trên máy chủ trung tâm:
// - lưu THEO DÒNG: mỗi thửa một lệnh sửa mang `phien_ban` của dòng lúc đọc. Người khác vừa sửa dòng đó (409 kèm bản mới): ô nào của
//   mình mà họ KHÔNG đụng tới thì ghi tiếp lên bản mới; ô họ cũng vừa sửa thì không đè, báo trùng kèm giá trị đang có;
// - TỰ CẬP NHẬT (16/11/2026): trang nghe luồng sự kiện của máy chủ — dòng người khác vừa sửa thay tại chỗ, sổ đổi cả loạt (Bước 2,
//   Bước 5, nhập lại) thì đọc lại trang;
// - sắp theo cột và ô "Chỉ dòng có cảnh báo" làm ở máy chủ như trên máy (16/11/2026);
// - cột Mở hồ sơ thành cột XEM HỒ SƠ (17/11/2026): hồ sơ nằm trong kho tệp của máy chủ nên không mở thư mục được — máy chủ tìm hồ sơ
//   của dòng theo đúng quy tắc cột Mở hồ sơ trên máy rồi trả `_mo` {ma, phien, co}; bấm ô là xem PDF của hồ sơ (XemHoSo.vue —
//   hoSoCuaDong / tepHoSo bên dưới);
// - XEM THEO THÔN / THÔN CŨ (20/11/2026): `theo` + `thon` gửi lên máy chủ — máy chủ trả `nhom_thon` (tổng hợp từng thôn của cả sheet)
//   và chỉ thửa của thôn đang chọn (quy tắc Tách theo thôn của Bước 1: tờ chung tính cho mọi thôn có tờ đó);
// - Google Sheet cố định "Sổ theo dõi theo thôn" (20/11/2026 — trung_tam/so_theo_doi_sheet.py): mở + chia sẻ theo Gmail (sheetSo bên dưới);
//   trang máy này không có hai phần trên (máy không trả `co_thon` / `google_sheet`).
import { api, LoiApi } from '../../api/client'
import { ngheSuKien, trungTam } from '../../api/trung-tam'
import { chuoi, type DemSua } from '../chung/dem-sua'

export interface CotMay { ten: string; sua: boolean; lua_chon: string[] | null; an_san: boolean; thieu: boolean }
/** Ô Mở hồ sơ của một dòng. `url`: thư mục hồ sơ trên Drive (chế độ kho); `co`: máy chủ trung tâm có hồ sơ đó không (cột Xem hồ sơ). */
export interface MoHoSo { ma: string; phien: string; url?: string; co?: boolean }
export type Dong = Record<string, unknown> & { _mo: MoHoSo | null }
export interface TrangSo {
  che_do: string; phien_ban: string; sheets: { ma: string; nhan: string }[]; sheet: string; cot: CotMay[]; thieu: string[]
  canh_bao_cau_truc: string; link_sheet: { url: string; duong_dan: string } | null; tong: number; so_khop: number; trang: number
  so_trang: number; moi_trang: number; cau_dong: string; dong: Dong[]; sap: string; giam: boolean
  /** Con trỏ sự kiện lúc đọc (chỉ máy chủ trung tâm): nghe từ sau sự kiện này. */
  su_kien_id?: number
  /** Các cột mà ô Xem hồ sơ đọc (chỉ máy chủ trung tâm): dòng người khác vừa sửa mà đổi một cột này thì đọc lại trang. */
  cot_mo?: string[]
  /** Xem theo thôn (chỉ máy chủ trung tâm): '' | 'thon' | 'thon_cu', thôn đang chọn, tổng hợp từng thôn (null khi không xem theo thôn). */
  theo?: string
  thon?: string
  nhom_thon?: NhomThon[] | null
  /** Địa bàn đã khai tờ của thôn / thôn cũ — có thì hiện ô Xem theo. */
  co_thon?: boolean
  co_thon_cu?: boolean
  /** Máy chủ nối Google Drive: có Google Sheet "Sổ theo dõi theo thôn". */
  google_sheet?: boolean
  /** Tài khoản có quyền sửa địa bàn (nút Chia sẻ). */
  duoc_sua?: boolean
}
/** Một thôn (thôn cũ) trong tổng hợp: số thửa, đã nộp hồ sơ GCN/GT, đã nộp đơn ĐKĐĐ, còn thiếu (chưa nộp cả hai). */
export interface NhomThon { ten: string; tong: number; gcn: number; don: number; thieu: number }
/** Sự kiện của sổ trên máy chủ trung tâm: một dòng vừa được sửa (kèm bản mới), hoặc sổ đổi cả loạt (Bước 2 / Bước 5 / nhập lại). */
export type SuKienSo = { kieu: 'dong'; tab: string; dong: Record<string, unknown> } | { kieu: 'so' }

/** Thay dòng vừa được người khác sửa vào trang đang hiện → true khi có dòng được thay. Dòng không nằm trong trang (sheet khác, trang
 *  khác, bị lọc khuất) hoặc trang đã có bản đó / bản mới hơn (chính mình vừa lưu rồi đọc lại) thì thôi. Ô Xem hồ sơ (`_mo`) giữ của
 *  dòng cũ — sự kiện không mang phần này; mã hồ sơ của dòng đổi (doiMaHoSo) thì trang đọc lại. */
export function apSuKienDong(so: TrangSo, sk: Extract<SuKienSo, { kieu: 'dong' }>): boolean {
  if (sk.tab !== so.sheet) return false
  const i = so.dong.findIndex(d => Number(d.id) === Number(sk.dong.id))
  if (i < 0 || Number(so.dong[i]!.phien_ban) >= Number(sk.dong.phien_ban)) return false
  const moi = { ...sk.dong, STT: so.dong[i]!.STT, _mo: so.dong[i]!._mo }
  so.dong = so.dong.map((d, j) => (j === i ? moi : d))         // mảng MỚI: bảng chỉ dựng lại dòng khi danh sách đổi, không theo dõi từng phần tử
  return true
}
/** Bản mới của dòng có đổi mã / phiên hồ sơ (các cột `cot_mo`) so với bản đang hiện không — đổi thì ô Xem hồ sơ phải hỏi lại máy chủ. */
export function doiMaHoSo(cu: Record<string, unknown>, moi: Record<string, unknown>, cotMo: string[] = []): boolean {
  return cotMo.some(c => chuoi(cu[c]) !== chuoi(moi[c]))
}
export interface XungDot { khoa: string; cot: string; ly_do: string; hien_tai?: string }
export interface KetQua { ghi_may: number; ghi: [string, string][]; xung_dot: XungDot[]; khong_co: string[]; canh_bao: string[]; cau: string }
export interface LocSo {
  sheet: string; gcn: string; don: string; hoac?: boolean; tim: string; canhBao: boolean; trang: number; sap?: string; giam?: boolean; theo?: string; thon?: string
}

export interface NguonSo {
  doc(l: LocSo): Promise<TrangSo>
  /** Ghi mọi ô trong đệm của sheet (kể cả thửa đang bị lọc khuất). */
  luu(sheet: string, dem: DemSua): Promise<KetQua>
  docLai(): Promise<void>
  /** Nghe thay đổi của sổ từ sau sự kiện `tu` (chỉ máy chủ trung tâm) → hàm dừng. */
  nghe?(tu: number, nhan: (sk: SuKienSo) => void, ketNoi: (co: boolean) => void): () => void
}

// ------------------------------------------------------------------------------------------------ máy này
export const nguonMay: NguonSo = {
  doc: l => api.get<TrangSo>('/api/so-theo-doi/dong', {
    sheet: l.sheet || undefined, gcn: l.gcn, don: l.don, hoac: l.hoac || undefined, tim: l.tim || undefined, canh_bao: l.canhBao || undefined, trang: l.trang,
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
export const CAU_CHUA_CO_SO = 'Chưa có sổ theo dõi của địa bàn này — chạy Bước 1 (Phân loại) ở trang Chạy bước Excel.'
export const LY_DO_TRUNG = 'người khác vừa sửa ô này'

interface SoTt {
  cot: string[]; cot_vang: string[]; lua_chon: Record<string, string[]>; an_san: string[]
  cac_tab: { ten: string; nhan: string; tong: number }[]; tab: string; tong: number; dong: Record<string, unknown>[]; su_kien_id?: number
  sap?: string; giam?: boolean; cot_mo?: string[]
  theo?: string; thon?: string; nhom_thon?: NhomThon[] | null; co_thon?: boolean; co_thon_cu?: boolean; google_sheet?: boolean; duoc_sua?: boolean
}
/** Hồ sơ của một dòng sổ trên máy chủ trung tâm: file PDF của hồ sơ (GCN trước GT). */
export interface TepHoSo { id: number; ten: string; so_trang: number; co: number }
export interface HoSoDong { ma: string; phien: string; tep: TepHoSo[] }
export const hoSoCuaDong = (dongId: number) => trungTam.get<HoSoDong>(`/api/v1/so-theo-doi/${dongId}/ho-so`)
/** Nội dung một file PDF của hồ sơ — tuyến cần header phiên nên tải bằng fetch rồi mở bằng URL blob. */
export const tepHoSo = (dongId: number, tepId: number) => trungTam.blob(`/api/v1/so-theo-doi/${dongId}/ho-so/tep/${tepId}`)
const nghin = (n: number) => n.toLocaleString('vi-VN')

/** Google Sheet "Sổ theo dõi theo thôn" của địa bàn trên máy chủ trung tâm: mở (máy chủ đưa bản mới nhất lên, cho Gmail người bấm quyền
 *  xem → link), danh sách / thêm / bỏ Gmail xem được (quyền sửa địa bàn). */
export interface ChiaSeSheet { url: string; nguoi: { email: string; vai: string }[] }
/** Ba lời gọi chia sẻ một Google Sheet của máy chủ — hộp ChiaSeSheet.vue dùng chung (Sổ theo dõi theo thôn, Danh sách phân loại). */
export interface NguonChiaSe {
  chiaSe: () => Promise<ChiaSeSheet>
  them: (email: string) => Promise<{ cau: string }>
  bo: (email: string) => Promise<{ cau: string }>
}
export function sheetSo(diaBanId: number) {
  const u = `/api/v1/dia-ban/${diaBanId}/so-theo-doi`
  return {
    mo: () => trungTam.post<{ url: string }>(`${u}/google-sheet`),
    chiaSe: () => trungTam.get<ChiaSeSheet>(`${u}/chia-se`),
    them: (email: string) => trungTam.post<{ cau: string }>(`${u}/chia-se`, { email }),
    bo: (email: string) => trungTam.del<{ cau: string }>(`${u}/chia-se`, { email }),
  }
}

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
        tab: l.sheet || undefined, tim: l.tim || undefined, gcn: l.gcn, don: l.don, hoac: l.hoac || undefined, canh_bao: l.canhBao || undefined, sap: l.sap || undefined,
        giam: l.giam || undefined, theo: l.theo || undefined, thon: l.thon || undefined, bo_qua: (Math.max(1, l.trang) - 1) * MOI_TRANG, gioi_han: MOI_TRANG,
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
        so_trang: soTrang, moi_trang: MOI_TRANG, sap: r.sap ?? '', giam: !!r.giam, su_kien_id: r.su_kien_id, cot_mo: r.cot_mo ?? [],
        cau_dong: r.tong ? `Dòng ${nghin(dau + 1)}–${nghin(dau + r.dong.length)} / ${nghin(r.tong)}` : 'Không có dòng nào khớp bộ lọc.',
        dong: r.dong.map(d => ({ ...d, _mo: (d._mo as MoHoSo | null | undefined) ?? null })),      // máy chủ bản cũ không trả _mo: ô trống
        theo: r.theo ?? '', thon: r.thon ?? '', nhom_thon: r.nhom_thon ?? null, co_thon: !!r.co_thon, co_thon_cu: !!r.co_thon_cu,
        google_sheet: !!r.google_sheet, duoc_sua: !!r.duoc_sua,
      }
    },
    async luu(_sheet, dem) {
      const kq: KetQua = { ghi_may: 0, ghi: [], xung_dot: [], khong_co: [], canh_bao: [], cau: '' }
      for (const [khoa, d] of Object.entries(dem)) await luuDong(khoa, d.dong, { ...d.o }, kq)
      const n = new Set(kq.ghi.map(x => x[0])).size
      kq.cau = n ? `Đã lưu ${n} thửa.` : ''
      return kq
    },
    async docLai() { /* máy chủ trung tâm không giữ bản nhớ nào của sổ: trang đọc lại là có bản mới nhất */ },
    nghe(tu, nhan, ketNoi) {
      return ngheSuKien(tu, sk => {
        if (sk.dia_ban_id !== diaBanId()) return
        if (sk.doi_tuong === 'theo_doi') nhan({ kieu: 'so' })
        else if (sk.doi_tuong === 'theo_doi_thua' && sk.loai === 'sua' && sk.du_lieu.dong) {
          nhan({ kieu: 'dong', tab: String(sk.du_lieu.tab ?? ''), dong: sk.du_lieu.dong as Record<string, unknown> })
        }
      }, { ketNoi })
    },
  }
}
