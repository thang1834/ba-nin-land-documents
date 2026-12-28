// Kiểm trùng xuyên trang lúc nhập (29/11/2026 — docs/ke-hoach-cai-thien.md CN-5; máy chủ: POST /api/v1/dia-ban/{id}/kiem-trung thân JSON
// — số CCCD không nằm trong địa chỉ; trung_tam/kiem_trung.py). Ô mã GCN / tờ–thửa / số CCCD đổi → giãn gõ GIAN_KIEM_MS rồi hỏi máy chủ nơi
// khác đã có ĐÚNG khóa đó (Tiếp nhận, Nhập đơn, Rà soát OCR, Sổ theo dõi, Đã làm); lượt mới hủy lượt cũ, không tự thử lại. Chưa đủ dạng
// (mã dưới 5 chữ số, tờ / thửa thiếu, CCCD không đủ 9 / 12 số) thì không hỏi; khóa có thể còn đang gõ dở (CCCD 9 số — tiền tố của số 12
// chữ số; tờ hay thửa một chữ số) thì giãn GIAN_DAI_MS. Chỉ cảnh báo, không chặn lưu; lỗi mạng / quá tải → im lặng (không có cảnh báo).
// Mở bản kia theo cách của tìm toàn cục (queryMo của tim-toan-cuc.ts).
import { reactive } from 'vue'
import { chu, type KhoaChu } from '../../ngon-ngu'
import type { LocationQueryRaw } from 'vue-router'
import { tenTrang, type Trang } from '../../api/trang-thai'
import { type MucTimTt, nhanNhanTim, nhanPhuTim, queryMo } from './tim-toan-cuc'

export const GIAN_KIEM_MS = 600
export const GIAN_DAI_MS = 1500

/** Giá trị các ô của trang; ô nào không có thì để trống. */
export interface OKiem { ma?: string; to?: string; thua?: string; cccd?: string; boQuaDon?: string | number | null; boQuaTn?: number | null }
export interface ThamKiem { ma?: string; to_thua?: string; cccd?: string; bo_qua_don?: number; bo_qua_tn?: number }

export type MucTrung = Omit<MucTimTt, 'dong'> & { dong?: string | number; khop: string[] }
export interface NhomTrung { ma: string; ds: MucTrung[]; con_nua: boolean }
export interface KetQuaKiem { nhom: NhomTrung[] }
export type GoiKiem = (diaBanId: number, tham: ThamKiem, huy: AbortSignal) => Promise<KetQuaKiem>

// Tên nhóm/khớp qua khóa trung.* (#1046) để đổi ngôn ngữ tự vẽ lại; nhóm lạ giữ mã máy chủ.
const KHOA_NHOM: Record<string, KhoaChu> = { tiep_nhan: 'trung.tiep_nhan', nhap_don: 'trung.nhap_don', ra_soat_ocr: 'trung.ra_soat_ocr',
  so_theo_doi: 'trung.so_theo_doi', da_lam: 'trung.da_lam' }
const KHOA_KHOP: Record<string, KhoaChu> = { ma: 'trung.khop_ma', to_thua: 'trung.khop_to_thua', cccd: 'trung.khop_cccd' }
const tenNhom = (ma: string) => (KHOA_NHOM[ma] ? chu(KHOA_NHOM[ma]) : ma)
const tenKhop = (k: string) => (KHOA_KHOP[k] ? chu(KHOA_KHOP[k]) : k)
const TO_THUA = /^\d{1,5}[a-z]?$/i
const so = (v: unknown) => (typeof v === 'number' || (typeof v === 'string' && /^\d+$/.test(v)) ? Number(v) : 0)

/** Ô của trang → tham số gửi máy chủ; không ô nào đủ dạng → null (không hỏi). */
export function thamKiem(o: OKiem): ThamKiem | null {
  const t: ThamKiem = {}
  const ma = (o.ma ?? '').split(/\s+/).filter(Boolean).join(' ')
  if ((ma.match(/\d/g)?.length ?? 0) >= 5) t.ma = ma
  const to = (o.to ?? '').trim(), thua = (o.thua ?? '').trim()
  if (TO_THUA.test(to) && TO_THUA.test(thua)) t.to_thua = `${to}/${thua}`
  const cccd = (o.cccd ?? '').replace(/[\s.-]/g, '')
  if (/^(\d{9}|\d{12})$/.test(cccd)) t.cccd = cccd
  if (!t.ma && !t.to_thua && !t.cccd) return null
  if (so(o.boQuaDon) > 0) t.bo_qua_don = so(o.boQuaDon)
  if (so(o.boQuaTn) > 0) t.bo_qua_tn = so(o.boQuaTn)
  return t
}

export interface DongTrung { nhan: string; phu: string; to?: { path: string; query: LocationQueryRaw } }
export interface NhomCanhBao { ma: string; tieuDe: string; ds: DongTrung[]; conNua: boolean }

/** Kết quả → các nhóm cảnh báo (chỉ nhóm có kết quả). Dòng mở được bản kia khi trang đó có trong bản này và đủ khóa (queryMo);
 *  phụ = phần phụ của máy chủ · trùng gì. */
export function nhomCanhBao(kq: KetQuaKiem | null, dsTrang: Trang[]): NhomCanhBao[] {
  return (kq?.nhom ?? []).filter(n => n.ds.length).map(n => {
    const t = dsTrang.find(x => x.ma === n.ma)
    return { ma: n.ma, tieuDe: KHOA_NHOM[n.ma] ? tenNhom(n.ma) : (t ? tenTrang(t) : n.ma), conNua: n.con_nua, ds: n.ds.map(m => {
      const q = t && typeof m.dong !== 'number' ? queryMo(n.ma, m as MucTimTt) : null
      const khop = chu('trung.trung', { khop: m.khop.map(tenKhop).join(', ') })
      return { nhan: nhanNhanTim(n.ma, m.nhan), phu: [nhanPhuTim(m.phu), khop].filter(Boolean).join(' · '), ...(q ? { to: { path: t!.duong_dan, query: q } } : {}) }
    }) }
  })
}

/** Nhãn nút cảnh báo: một nơi → tên nơi đó; nhiều nơi → số nơi. */
export const nhanCanhBao = (ds: NhomCanhBao[]) => (ds.length === 1 ? chu('trung.da_co_o', { noi: ds[0]!.tieuDe }) : chu('trung.da_co_nhieu', { so: ds.length }))
/** aria-label của nút: đọc rõ là cảnh báo trùng và số bản sẽ thấy khi bấm. */
export const ariaCanhBao = (ds: NhomCanhBao[]) => chu('trung.aria', { nhan: nhanCanhBao(ds).toLowerCase(), so: ds.reduce((s, n) => s + n.ds.length, 0) })

/** Khóa có thể là phần đầu của khóa đang gõ (CCCD 9 số trước khi đủ 12; tờ hay thửa một chữ số) → chờ lâu hơn mới hỏi. */
export const coTheGoDo = (t: ThamKiem) => t.cccd?.length === 9 || (t.to_thua ?? '').split('/').some(x => /^\d[a-z]?$/i.test(x))

/** Bộ kiểm của một chỗ nhập: dat(địa bàn, ô) mỗi lần ô đổi; dung() khi rời trang. Tham số không đổi → không hỏi lại; đổi → bỏ cảnh báo
 *  cũ ngay (khỏi báo nhầm cho giá trị mới), hỏi sau GIAN_KIEM_MS (khóa có thể đang gõ dở: GIAN_DAI_MS). */
export function taoBoKiem(goi: GoiKiem, cho = GIAN_KIEM_MS, choDai = GIAN_DAI_MS) {
  const tt = reactive({ ketQua: null as KetQuaKiem | null })
  let hen: ReturnType<typeof setTimeout> | undefined
  let luot: AbortController | null = null
  let khoa = ''
  function dung() {
    clearTimeout(hen)
    luot?.abort()
    luot = null
    khoa = ''
  }
  function dat(diaBanId: number | null | undefined, o: OKiem) {
    const tham = diaBanId == null ? null : thamKiem(o)
    const k = tham ? JSON.stringify([diaBanId, tham]) : ''
    if (k === khoa) return
    dung()
    tt.ketQua = null
    if (!tham) return
    khoa = k
    hen = setTimeout(() => {
      const l = luot = new AbortController()
      goi(diaBanId!, tham, l.signal).then(kq => { if (!l.signal.aborted) tt.ketQua = kq }, () => { /* việc phụ: lỗi thì thôi, không báo */ })
    }, coTheGoDo(tham) ? choDai : cho)
  }
  return { tt, dat, dung }
}
