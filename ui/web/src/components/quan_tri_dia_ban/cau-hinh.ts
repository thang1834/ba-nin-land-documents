// Logic thuần của tab Quy đổi tờ (trang Quản trị địa bàn, 12/11/2026): đổi qua lại giữa cấu hình của máy chủ (dia_ban.json "quy_doi_to"
// — cùng hình dạng với một mục của config.QUY_DOI_TO) và trạng thái form. Máy chủ kiểm và chuẩn hóa lại (config.chuan_quy_doi_to); ở đây
// chỉ dựng thân gửi. Phần Địa chỉ 2 cấp bỏ 14/11/2026: cấp xã + xã cũ ở hộp Sửa xã (MucXa), tên thôn cũ ở hộp Sửa thôn (MucThon).

// ---------------------------------------------------------------- quy đổi tờ
export type KieuQuyDoi = 'khong' | 'chung' | 'xa_cu'
export interface KhoangTo { khoa: number; to_tu: string; to_den: string; cong: string }
export interface MucXaCu extends KhoangTo { ten: string; to_doi_thua: string }
export interface FormQuyDoi { kieu: KieuQuyDoi; chung: KhoangTo[]; xaCu: MucXaCu[]; xaMoi: string; thonXaCu: Record<string, string> }

interface KhoangGoc { to_tu?: unknown; to_den?: unknown; cong?: unknown }
interface XaCuGoc extends KhoangGoc { ten?: unknown; to_doi_thua?: unknown }
export interface BangQuyDoi { mac_dinh?: KhoangGoc[]; xa_cu?: XaCuGoc[]; xa_moi?: string; thon_xa_cu?: Record<string, string> }

let dem = 0
const chu = (v: unknown) => (v === undefined || v === null ? '' : String(v))

export const khoangMoi = (g: KhoangGoc = {}): KhoangTo => ({ khoa: ++dem, to_tu: chu(g.to_tu), to_den: chu(g.to_den), cong: chu(g.cong ?? (g.to_tu === undefined ? '' : 0)) })
export const xaCuMoi = (g: XaCuGoc = {}): MucXaCu =>
  ({ ...khoangMoi(g), ten: chu(g.ten), to_doi_thua: Array.isArray(g.to_doi_thua) ? g.to_doi_thua.join(', ') : chu(g.to_doi_thua) })

/** Bảng của máy chủ → form. Bảng rỗng → kiểu "khong"; có xa_cu → "xa_cu"; còn lại "chung". */
export function formQuyDoi(bang: BangQuyDoi, thon: string[]): FormQuyDoi {
  const xa = bang.xa_cu ?? [], md = bang.mac_dinh ?? []
  const theo: Record<string, string> = {}
  for (const t of thon) theo[t] = bang.thon_xa_cu?.[t] ?? ''
  return { kieu: xa.length ? 'xa_cu' : md.length ? 'chung' : 'khong', chung: md.map(khoangMoi), xaCu: xa.map(xaCuMoi),
    xaMoi: bang.xa_moi ?? '', thonXaCu: theo }
}

const khoang = (k: KhoangTo) => ({ to_tu: k.to_tu.trim(), to_den: k.to_den.trim(), cong: k.cong.trim() || 0 })
const coChu = (k: KhoangTo) => !!(k.to_tu.trim() || k.to_den.trim() || k.cong.trim())

/** Form → bảng gửi máy chủ (dòng trống hoàn toàn thì bỏ; kiểu "khong" → {} = đã khai "không có bảng"). */
export function bangQuyDoi(f: FormQuyDoi): BangQuyDoi {
  if (f.kieu === 'chung') return { mac_dinh: f.chung.filter(coChu).map(khoang) }
  if (f.kieu !== 'xa_cu') return {}
  const thon = Object.fromEntries(Object.entries(f.thonXaCu).filter(([, x]) => x))
  return { ...(f.xaMoi.trim() ? { xa_moi: f.xaMoi.trim() } : {}),
    xa_cu: f.xaCu.filter(m => m.ten.trim() || coChu(m)).map(m => ({ ten: m.ten.trim(), ...khoang(m), ...(m.to_doi_thua.trim() ? { to_doi_thua: m.to_doi_thua.trim() } : {}) })),
    ...(Object.keys(thon).length ? { thon_xa_cu: thon } : {}) }
}
