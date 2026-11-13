// Logic thuần của hai tab Quy đổi tờ và Địa chỉ 2 cấp (trang Quản trị địa bàn, 12/11/2026): đổi qua lại giữa cấu hình của máy chủ
// (dia_ban.json "quy_doi_to" / "dia_chi_2_cap" — cùng hình dạng với một mục của config.QUY_DOI_TO / DIA_CHI_2_CAP) và trạng thái form.
// Máy chủ kiểm và chuẩn hóa lại (config.chuan_quy_doi_to / chuan_dia_chi_2_cap); ở đây chỉ dựng thân gửi.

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

// ---------------------------------------------------------------- địa chỉ 2 cấp
// thon_doi: thôn cũ → thôn mới; thôn cũ tách về nhiều thôn mới (Hoàng Lạt cũ → Vũ Xá + Hoàng Lạt) → danh sách, trên form là mỗi thôn mới một dòng
export interface CauHinhDiaChi { xa_moi?: string; tinh_moi?: string; xa_cu?: string[]; thon_doi?: Record<string, string | string[]> }
export interface DongThonDoi { khoa: number; cu: string; moi: string }
export interface FormDiaChi { capXa: string; tenXa: string; capTinh: string; tenTinh: string; xaCu: string[]; thonDoi: DongThonDoi[] }

/** "Xã Cẩm Lý" + ['Xã','Phường','Đặc khu'] → { cap: 'Xã', ten: 'Cẩm Lý' }; không mở đầu bằng chữ cấp nào → cap ''. */
export function tachCap(chuoi: string, cacCap: string[]): { cap: string; ten: string } {
  const s = chuoi.trim().replace(/\s+/g, ' ')
  const cap = [...cacCap].sort((a, b) => b.length - a.length).find(c => s.toLowerCase().startsWith(c.toLowerCase() + ' ')) ?? ''
  return { cap, ten: cap ? s.slice(cap.length + 1) : s }
}

export const thonDoiMoi = (cu = '', moi = ''): DongThonDoi => ({ khoa: ++dem, cu, moi })

/** Cấu hình của máy chủ → form; chưa có cấu hình thì tên lấy theo tên có dấu của địa bàn [tỉnh, xã], cấp để trống. */
export function formDiaChi(c: CauHinhDiaChi, capXa: string[], capTinh: string[], ten: string[]): FormDiaChi {
  const xa = tachCap(c.xa_moi ?? '', capXa), tinh = tachCap(c.tinh_moi ?? '', capTinh)
  return { capXa: xa.cap, tenXa: xa.ten || ten[1] || '', capTinh: tinh.cap, tenTinh: tinh.ten || ten[0] || '', xaCu: [...(c.xa_cu ?? [])],
    thonDoi: Object.entries(c.thon_doi ?? {}).flatMap(([cu, moi]) => [moi].flat().map(m => thonDoiMoi(cu, m))) }
}

/** Form → cấu hình gửi máy chủ: dòng thiếu một bên thì bỏ; nhiều dòng cùng thôn cũ → thôn cũ ấy mang danh sách thôn mới (bỏ trùng). */
export function cauHinhDiaChi(f: FormDiaChi): CauHinhDiaChi {
  const doi: Record<string, string | string[]> = {}
  for (const d of f.thonDoi) {
    const cu = d.cu.trim(), moi = d.moi.trim()
    if (!cu || !moi) continue
    const da = cu in doi ? [doi[cu]].flat() : []
    if (!da.includes(moi)) doi[cu] = da.length ? [...da, moi] : moi
  }
  return { xa_moi: `${f.capXa} ${f.tenXa.trim()}`.trim(), tinh_moi: `${f.capTinh} ${f.tenTinh.trim()}`.trim(), xa_cu: f.xaCu, thon_doi: doi }
}

/** Chữ sau "Kính gửi:" của đơn (như scripts/3_generate_forms.kinh_gui_mac_dinh): "Xã Cẩm Lý" → "Ủy ban nhân dân xã Cẩm Lý". */
export function kinhGui(f: FormDiaChi): string {
  return f.capXa && f.tenXa.trim() ? `Ủy ban nhân dân ${f.capXa.toLowerCase()} ${f.tenXa.trim()}` : ''
}
