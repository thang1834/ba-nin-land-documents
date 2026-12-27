// Chế độ Bảng của trang Rà soát OCR (18/11/2026, người dùng chốt): bảng hiện mọi dòng của hồ sơ đang xem (GCN nhiều thửa thì mỗi thửa
// một dòng), sửa thẳng trong bảng rồi Lưu một lần — mọi dòng thành Đã kiểm, trừ dòng đang Loại bỏ. "⇅ Đồng bộ thửa" chép các cột thửa
// từ dòng đầu của mỗi thửa sang các dòng cùng thửa; các dòng cùng thửa khác nhau ở cột thửa thì tô ô lệch + câu cảnh báo, vẫn cho Lưu
// (GCN có khi ghi khác thật). "Cùng thửa" = cùng số tờ T + số thửa U trên GCN (trống cả hai: không nhận được thửa, không ghép).
// Logic thuần TS (test Vitest); bản nháp từng dòng vẫn nằm ở trang (form + kho nháp theo dòng) như chế độ Form.
import { DA, LOAI, type DongRs, type NhapForm } from './ra-soat'
import { chu } from '../../ngon-ngu'

/** Cột thửa được chép / so: tờ-thửa BĐĐC, địa chỉ thửa, phân loại thửa, loại đất – diện tích – nguồn gốc 1/2/3. T, U là khóa thửa. */
export const COT_THUA = ['V', 'W', 'X', 'AY', 'Z', 'AA', 'AB', 'AE', 'AF', 'AG', 'AJ', 'AK', 'AL'] as const
const COT_LOAI_DAT = new Set(['Z', 'AE', 'AJ'])

/** Một dòng của bảng hồ sơ: ID + bản nháp đang hiện (giá trị bảng phủ phần đã gõ). */
export interface DongBang { id: string; f: NhapForm }

const chuO = (v: string | undefined) => (v ?? '').normalize('NFC').trim()
/** Giá trị để so hai dòng: cắt khoảng trắng, NFC; loại đất không phân biệt hoa / thường (máy chủ ghi chữ hoa). */
const soSanh = (c: string, v: string | undefined) => (COT_LOAI_DAT.has(c) ? chuO(v).toUpperCase() : chuO(v))

/** Khóa thửa "T|U" của bản nháp; T và U đều trống → null (không nhận được thửa). */
export function khoaThua(f: NhapForm): string | null {
  const t = chuO(f.o.T), u = chuO(f.o.U)
  return t || u ? `${t}|${u}` : null
}

/** Nhóm dòng cùng thửa theo thứ tự bảng (dòng đầu đứng đầu nhóm); chỉ nhóm từ 2 dòng. */
export function nhomThua(ds: DongBang[]): DongBang[][] {
  const m = new Map<string, DongBang[]>()
  for (const d of ds) {
    const k = khoaThua(d.f)
    if (k === null) continue
    const g = m.get(k)
    if (g) g.push(d)
    else m.set(k, [d])
  }
  return [...m.values()].filter(g => g.length > 1)
}

/** Cột thửa có ở cả hai bản nháp (cột không thuộc form của loại dòng thì bỏ qua). */
const cotChung = (a: NhapForm, b: NhapForm) => COT_THUA.filter(c => c in a.o && c in b.o)

/** Ô lệch: 'ID|cột' của các dòng (không phải dòng đầu) có cột thửa khác dòng đầu cùng thửa. */
export function oLech(ds: DongBang[]): Set<string> {
  const out = new Set<string>()
  for (const [dau, ...con] of nhomThua(ds))
    for (const d of con)
      for (const c of cotChung(dau!.f, d.f)) if (soSanh(c, d.f.o[c]) !== soSanh(c, dau!.f.o[c])) out.add(`${d.id}|${c}`)
  return out
}

/** Câu cảnh báo, mỗi thửa có dòng lệch một câu: "Tờ 5 / thửa 120: dòng A#2 khác dòng đầu (A#1) ở X, AA." */
export function cauLech(ds: DongBang[]): string[] {
  const lech = oLech(ds)
  const out: string[] = []
  for (const [dau, ...con] of nhomThua(ds)) {
    const phan = con.map(d => [d.id, COT_THUA.filter(c => lech.has(`${d.id}|${c}`))] as const).filter(([, c]) => c.length)
    if (!phan.length) continue
    const [t, u] = khoaThua(dau!.f)!.split('|')
    const ten = [t && chu('rs.to_lon', { to: t }), u && chu('rs.thua_so', { thua: u })].filter(Boolean).join(' / ')
    out.push(`${ten}: ${phan.map(([id, c]) => chu('rs.lech_dong', { id, dau: dau!.id, cot: c.join(', ') })).join('; ')}.`)
  }
  return out
}

/** ⇅ Đồng bộ thửa: các ô cần đặt [ID, cột, giá trị của dòng đầu] — chỉ ô đang khác dòng đầu. */
export function dongBoThua(ds: DongBang[]): [string, string, string][] {
  const out: [string, string, string][] = []
  for (const [dau, ...con] of nhomThua(ds))
    for (const d of con)
      for (const c of cotChung(dau!.f, d.f)) if (soSanh(c, d.f.o[c]) !== soSanh(c, dau!.f.o[c])) out.push([d.id, c, dau!.f.o[c] ?? ''])
  return out
}

/** Trạng thái ghi khi Lưu bảng: dòng đang Loại bỏ giữ Loại bỏ, còn lại Đã kiểm. */
export function ttKhiLuu(tt: string): string {
  return tt === LOAI ? LOAI : DA
}

/** Dòng mở sau khi lưu xong hồ sơ `ma` mà các dòng của nó rời bộ lọc: dòng đầu của hồ sơ kế trong danh sách đang lọc (`view`), không có
 *  thì của hồ sơ liền trước; chỉ có hồ sơ này → null. Tính TRƯỚC khi lưu. */
export function dongSauHoSo(view: DongRs[], ma: string): string | null {
  const cuoi = view.map(r => r._ma_ho_so).lastIndexOf(ma)
  if (cuoi < 0) return null
  const sau = view.slice(cuoi + 1).find(r => r._ma_ho_so !== ma)
  if (sau) return sau._id
  const dau = view.findIndex(r => r._ma_ho_so === ma)
  const truoc = view.slice(0, dau).reverse().find(r => r._ma_ho_so !== ma)
  return truoc ? view.find(r => r._ma_ho_so === truoc._ma_ho_so)!._id : null
}

/** Sau khi lưu: phần nháp còn trong kho của dòng đã lưu mà trùng đúng bản đã gửi thì bỏ (bảng giờ mang giá trị đó); ô gõ thêm trong lúc
 *  chờ (khác bản đã gửi) giữ lại. → phần còn lại, hoặc null khi không còn gì. */
export function boPhanDaGui(s: { o: Record<string, string>; tt?: string; gc?: string }, gui: NhapForm) {
  const o = Object.fromEntries(Object.entries(s.o).filter(([c, v]) => v !== gui.o[c]))
  const tt = s.tt !== undefined && ttKhiLuu(s.tt) !== gui.tt ? s.tt : undefined
  const gc = s.gc !== undefined && s.gc !== gui.gc ? s.gc : undefined
  return Object.keys(o).length || tt !== undefined || gc !== undefined ? { o, ...(tt !== undefined && { tt }), ...(gc !== undefined && { gc }) } : null
}

// ---- thêm dòng trong lưới (18/11/2026, người dùng: chuột phải thêm / xóa dòng như Excel; nút thêm n dòng như Nhập đơn cho GCN nhiều
// thửa). Dòng mới tạo trên máy chủ bằng lệnh Thêm dòng chép có sẵn (vào cuối hồ sơ, Chưa kiểm), rồi nháp của nó = cột người của dòng
// gốc (cả phần đang gõ dở), cột thửa + tờ / thửa để trống cho thửa khác — chưa ghi gì, bấm Lưu mới ghi.
/** Số dòng thêm tối đa mỗi lần bấm (mỗi dòng một lần gọi máy chủ). */
export const SO_THEM_MAX = 20
/** Số dòng sẽ thêm theo ô số cạnh nút: số nguyên 1–SO_THEM_MAX; ô trống / không phải số / nhỏ hơn 1 → 1. */
export function soThem(v: unknown): number {
  const n = Math.floor(Number(v))
  return Number.isFinite(n) && n >= 1 ? Math.min(n, SO_THEM_MAX) : 1
}
/** Ô của dòng mới: chép các ô `o` của dòng gốc, để trống T, U và cột thửa. */
export function oDongMoi(o: Record<string, string>): Record<string, string> {
  const trong = new Set<string>(['T', 'U', ...COT_THUA])
  return Object.fromEntries(Object.entries(o).map(([c, v]) => [c, trong.has(c) ? '' : v]))
}

// ---- chọn nhiều dòng để xóa cùng lúc (18/11/2026, người dùng: "có thể bôi đen nhiều dòng để xoá cùng lúc") — như bấm số dòng của
// Excel: bấm chọn một dòng, Shift + bấm / kéo chọn một đoạn từ dòng neo, Ctrl / ⌘ + bấm thêm / bỏ một dòng.
export type KieuBam = 'mot' | 'doi' | 'vung'
/** Chọn sau một lần bấm ô STT / ID dòng `i` của danh sách `ids` (thứ tự lưới). → các ID đã chọn theo thứ tự lưới + dòng neo mới. */
export function chonKhiBam(ids: string[], chon: string[], neo: number | null, i: number, kieu: KieuBam): { chon: string[]; neo: number } {
  if (kieu === 'vung' && neo !== null && neo < ids.length) {
    const [a, b] = neo < i ? [neo, i] : [i, neo]
    return { chon: ids.slice(a, b + 1), neo }
  }
  if (kieu === 'doi') {
    const co = new Set(chon)
    if (co.has(ids[i]!)) co.delete(ids[i]!)
    else co.add(ids[i]!)
    return { chon: ids.filter(x => co.has(x)), neo: i }
  }
  return { chon: [ids[i]!], neo: i }
}

// ---- lưới gõ như Excel (18/11/2026, người dùng: "cải thiện phần nhập dạng grid này như excel" → "Làm cả 3 đợt")
/** Ctrl + V một khối ô (TSV của Excel) ở ô (dòng i0, cột c0): trải sang phải theo thứ tự cột `cots`, xuống dưới theo `ids` (chỉ các dòng
 *  đang có — không tự thêm dòng: dòng là dòng của bảng rà soát), bỏ ô khóa (`khoa(id, cột)`) — ô khóa vẫn chiếm một cột của khối như
 *  Excel. → [ID, cột, giá trị] cần ghi. */
export function danVaoLuoi(khoi: readonly (readonly string[])[], ids: readonly string[], cots: readonly string[], i0: number, c0: string,
  khoa: (id: string, cot: string) => boolean): [string, string, string][] {
  const out: [string, string, string][] = []
  const j0 = cots.indexOf(c0)
  if (j0 < 0) return out
  khoi.forEach((hang, di) => {
    const id = ids[i0 + di]
    if (id === undefined) return
    hang.forEach((v, dj) => {
      const c = cots[j0 + dj]
      if (c !== undefined && !khoa(id, c)) out.push([id, c, v])
    })
  })
  return out
}

// ---- vùng nhiều ô (19/11/2026, người dùng: "có thể bôi đen nhiều dòng, cột" → chép / xóa / gõ một giá trị cho cả vùng / dán vào vùng):
// ô neo (ô đang gõ khi bắt đầu vùng) + ô cuối, theo chỉ số dòng / chỉ số cột của lưới — như vùng chọn của Excel.
export interface VungO { neoD: number; neoC: number; d: number; c: number }
export interface BienVung { d0: number; d1: number; c0: number; c1: number }
export function bienVung(v: VungO): BienVung {
  return { d0: Math.min(v.neoD, v.d), d1: Math.max(v.neoD, v.d), c0: Math.min(v.neoC, v.c), c1: Math.max(v.neoC, v.c) }
}
/** Vùng có từ hai ô trở lên (một ô = chỉ là ô đang gõ, không phải vùng). */
export function laNhieuO(v: VungO | null): v is VungO {
  return !!v && (v.neoD !== v.d || v.neoC !== v.c)
}
/** Ô cuối của vùng dời một bước (Shift + mũi tên), không ra ngoài lưới `soDong` × `soCot`. */
export function moRongVung(v: VungO, dd: number, dc: number, soDong: number, soCot: number): VungO {
  return { ...v, d: Math.min(Math.max(v.d + dd, 0), soDong - 1), c: Math.min(Math.max(v.c + dc, 0), soCot - 1) }
}
/** Các hàng ô của vùng: [[ID, cột]…] theo dòng, mỗi hàng theo thứ tự cột của lưới. */
export function oCuaVung(b: BienVung, ids: readonly string[], cots: readonly string[]): [string, string][][] {
  const out: [string, string][][] = []
  for (let i = b.d0; i <= b.d1 && i < ids.length; i++) out.push(cots.slice(b.c0, b.c1 + 1).map(c => [ids[i]!, c]))
  return out
}

/** Ô ngày cấp D của lưới: bảng giữ yyyy-mm-dd, ô hiện dd/mm/yyyy. Giá trị lạ (không phải yyyy-mm-dd) hiện nguyên văn. */
export function ngayHien(v: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v ?? '')
  return m ? `${m[3]}/${m[2]}/${m[1]}` : v ?? ''
}
/** Chữ gõ ở ô D (30072003, 30/7/2003, 2003-07-30…) → yyyy-mm-dd để lưu; trống → ''; không phải ngày có thật → null (giữ chữ, báo). */
export function ngayLuu(s: string, chuanNgay: (s: string) => string | null): string | null {
  if (!s.trim()) return ''
  const d = chuanNgay(s)
  if (!d) return null
  const [n, t, y] = d.split('/')
  return `${y}-${t}-${n}`
}

/** Ctrl + C các dòng đã chọn: TSV (ô cách Tab, dòng cách xuống dòng) theo thứ tự cột của lưới — dán được vào Excel. Tab / xuống dòng
 *  trong ô thành dấu cách. */
export function tsvDong(ds: readonly string[][]): string {
  return ds.map(h => h.map(v => (v ?? '').replace(/[\t\r\n]+/g, ' ')).join('\t')).join('\n')
}

// ---- Thứ tự + ẩn cột của lưới chế độ Bảng (19/11/2026, người dùng: "có thể kéo rộng/hẹp cho các cột, chuyển các cột … thao tác excel cơ bản
// ấy" + "có cả ẩn cột"): người dùng kéo tiêu đề đổi chỗ, chuột phải ẩn; nhớ trên máy theo khóa của lưới.
/** Cột theo thứ tự đã nhớ (`thuTu`, cột không còn thì bỏ; cột mới chưa có trong thứ tự thì chèn sau cột đứng trước nó ở thứ tự gốc), bỏ
 *  cột trong `an`. */
export function sapCot<T extends { khoa: string }>(cot: readonly T[], thuTu: readonly string[], an: readonly string[]): T[] {
  const goc = cot.map(c => c.khoa)
  const ds = thuTu.filter((k, i) => goc.includes(k) && thuTu.indexOf(k) === i)
  goc.forEach((k, i) => {
    if (ds.includes(k)) return
    const truoc = goc.slice(0, i).reverse().find(x => ds.includes(x))
    ds.splice(truoc ? ds.indexOf(truoc) + 1 : 0, 0, k)
  })
  const bo = new Set(an)
  return ds.filter(k => !bo.has(k)).map(k => cot.find(c => c.khoa === k)!)
}
/** Thứ tự mới khi kéo cột `k` thả trước cột `truoc` (null = cuối). */
export function doiChoCot(thuTu: readonly string[], k: string, truoc: string | null): string[] {
  const ds = thuTu.filter(x => x !== k)
  const i = truoc === null ? -1 : ds.indexOf(truoc)
  ds.splice(i < 0 ? ds.length : i, 0, k)
  return ds
}
