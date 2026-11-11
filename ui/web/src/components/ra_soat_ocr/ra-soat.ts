// Logic phía trình duyệt của trang Rà soát OCR (thuần TS, có test Vitest): lọc, điều hướng theo ID, nhãn ô chọn, thống kê, chuẩn ngày
// khi dán vào ô J. Quy tắc giá trị ghi bảng do MÁY CHỦ làm (05 rủi ro 2) — ở đây chỉ hiển thị / điều hướng.

export const CHUA = 'Chưa kiểm'
export const DA = 'Đã kiểm'
export const LOAI = 'Loại bỏ'
export const TRANG_THAI = [CHUA, DA, LOAI] as const
export const MAU: Record<string, string> = { do: '🔴', xanh: '🟢', vang: '🟡', '': '⚪' }
const THU_TU_MUC = ['do', 'xanh', 'vang', '']

export interface DongRs {
  _id: string; _ma_ho_so: string; _trang_thai: string; _ghi_chu_kiem: string; _phan_loai: string; _issues: string[]; _yellow: string[]
  muc: string; la_dong_don: boolean; ly_do_khong_xoa: string; _goi_y_D?: string
  [cot: string]: unknown
}

export interface Loc { tt: string[]; ma: string; thieu: boolean }

/** Bản nháp form một dòng: ô theo chữ cột (chữ thô), trạng thái, ghi chú người kiểm. */
export interface NhapForm { o: Record<string, string>; tt: string; gc: string }

/** Trạng thái hiển thị: ngoài danh mục (gõ tay trong Excel) coi là Chưa kiểm (05 mục 9 "Khác"). */
export function ttHien(s: string): string {
  return (TRANG_THAI as readonly string[]).includes(s) ? s : CHUA
}

/** Bộ lọc (05 mục 3.3): trạng thái để trống = mọi trạng thái; thiếu C/D/I/J = phân loại không bắt đầu bằng "Đủ". Trạng thái ngoài
 *  danh mục lọc như Chưa kiểm (khớp thanh trạng thái — quyết định cho D.90). */
export function loc(rows: DongRs[], l: Loc): DongRs[] {
  return rows.filter(r => (!l.tt.length || l.tt.includes(ttHien(r._trang_thai))) && (l.ma === '(tất cả)' || r._ma_ho_so === l.ma)
    && (!l.thieu || !r._phan_loai.startsWith('Đủ')))
}

/** Vị trí dòng theo ID; ID không còn trong danh sách (vừa lưu, rời bộ lọc) → giữ vị trí cũ, kẹp — dòng kế trượt vào đúng chỗ (D.73). */
export function chiSoDong(view: DongRs[], id: string | null, viTriCu = 0): number {
  if (!view.length) return 0
  const i = view.findIndex(r => r._id === id)
  return i >= 0 ? i : Math.min(Math.max(viTriCu, 0), view.length - 1)
}

/** ID dòng kế sau vị trí idx (tính TRƯỚC khi lưu); dòng cuối → null (D.75: kẹp về dòng cuối). */
export function dongKeId(view: DongRs[], idx: number): string | null {
  return idx + 1 < view.length ? view[idx + 1]!._id : null
}

export function nhanDong(r: DongRs): string {
  return `${MAU[r.muc] ?? '⚪'} ${r._id} — ${(r.H as string) || '(chưa có tên)'} — ${r._trang_thai}`
}

export function nhanHoSo(ma: string, rows: DongRs[], dangXem: boolean): string {
  const muc = rows.map(r => r.muc).sort((a, b) => THU_TU_MUC.indexOf(a) - THU_TU_MUC.indexOf(b))[0] ?? ''
  const xong = rows.filter(r => ttHien(r._trang_thai) !== CHUA).length
  return `${dangXem ? '👉 ' : ''}${MAU[muc]} ${ma} — ${rows.length} dòng · ${xong}/${rows.length} đã kiểm`
}

/** {mã hồ sơ: [vị trí trong view]} theo thứ tự xuất hiện. */
export function theoHoSo(view: DongRs[]): Map<string, number[]> {
  const m = new Map<string, number[]>()
  view.forEach((r, i) => { const ds = m.get(r._ma_ho_so); if (ds) ds.push(i); else m.set(r._ma_ho_so, [i]) })
  return m
}

/** Thống kê trên MỌI dòng (không theo lọc): trạng thái lạ tính chưa kiểm (D.87). */
export function thongKe(rows: DongRs[]) {
  const n = rows.length
  const da = rows.filter(r => r._trang_thai === DA).length
  const loai = rows.filter(r => r._trang_thai === LOAI).length
  const chua = n - da - loai
  return { n, da, loai, chua, xong: da + loai, pt: n ? Math.round((100 * (da + loai)) / n) : 0 }
}

/** Ngày dán vào ô J ở cách viết khác → dd/mm/yyyy (khớp ra_soat.doc_ngay / DAN_NGAY_JS — #133); không phải ngày có thật → null. */
export function chuanNgay(s: string): string | null {
  s = (s || '').normalize('NFC').trim()
  let m: RegExpExecArray | null
  let d: number, mo: number, y: number
  if ((m = /^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?$/.exec(s))) { y = +m[1]!; mo = +m[2]!; d = +m[3]! }
  else if ((m = /^(\d{1,2})\s*[-/.\s]\s*(\d{1,2})\s*[-/.\s]\s*(\d{4})$/.exec(s) ?? /^(\d{2})(\d{2})(\d{4})$/.exec(s)
    ?? /^ng[àa]y\s*(\d{1,2})\s*th[áa]ng\s*(\d{1,2})\s*n[ăa]m\s*(\d{4})$/i.exec(s))) { d = +m[1]!; mo = +m[2]!; y = +m[3]! }
  else return null
  const t = new Date(y, mo - 1, d)
  const hai = (n: number) => (n > 9 ? '' : '0') + n
  return y >= 1800 && y <= 2100 && t.getFullYear() === y && t.getMonth() === mo - 1 && t.getDate() === d ? `${hai(d)}/${hai(mo)}/${y}` : null
}

/** Ô K: vị trí trong Nam / Nữ của giá trị đang có ('nam', ' NỮ ', 'Nu'…); trống / lạ → '' (chưa chọn — Lưu giữ nguyên). */
export function gioiTinh(v: unknown): string {
  const s = String(v ?? '').normalize('NFC').trim().toLowerCase()
  return s === 'nam' ? 'Nam' : s === 'nữ' || s === 'nu' ? 'Nữ' : ''
}

/** Form nạp từ dòng trong bảng: mỗi cột của bố cục một ô chữ thô (K giới tính chuẩn hóa Nam / Nữ / trống), trạng thái hiển thị, ghi chú. */
export function nhapTuDong(d: DongRs, cot: string[]): NhapForm {
  const o: Record<string, string> = {}
  for (const c of cot) o[c] = c === 'K' ? gioiTinh(d[c]) : String(d[c] ?? '')
  return { o, tt: ttHien(d._trang_thai), gc: d._ghi_chu_kiem }
}

/** Số ô trên form khác dòng trong bảng (chưa Lưu) — kể cả trạng thái và ghi chú; 0 = rời trang không mất gì (rà soát 11/11/2026). */
export function soOChuaLuu(nhap: NhapForm, goc: NhapForm): number {
  let n = 0
  for (const [c, v] of Object.entries(nhap.o)) if (v !== (goc.o[c] ?? '')) n++
  if (nhap.tt !== goc.tt) n++
  if (nhap.gc !== goc.gc) n++
  return n
}

/** Sau khi Lưu / ＋ / 🗑 trả về (soát PR #148): trong lúc chờ người dùng có thể đã tự chọn dòng khác (ô Hồ sơ / Dòng / bộ lọc không
 *  khóa). `idGui` = dòng lúc bấm, `idHien` = dòng đang chọn khi phản hồi về (TRƯỚC khi nạp lại bảng).
 *  - Người dùng vẫn ở dòng đã gửi: ＋ → dòng mới; Lưu-kế (không ô trùng) → dòng kế; Xóa → dòng kế / trước; form nạp lại từ bảng.
 *  - Đã tự sang dòng khác: KHÔNG đổi dòng, KHÔNG nạp lại form — giữ nháp của dòng đang gõ.
 *  → { curId: dòng cần chọn (undefined = giữ), napForm }. */
export function sauThaoTac(p: { kieu: 'luu' | 'ke' | 'them' | 'xoa'; idGui: string; idHien: string | null; keId: string | null
  idMoi?: string | null; coXungDot?: boolean }): { curId: string | null | undefined; napForm: boolean } {
  if (p.idHien !== p.idGui) return { curId: undefined, napForm: false }
  if (p.kieu === 'them' && p.idMoi) return { curId: p.idMoi, napForm: true }
  if (p.kieu === 'ke' && p.keId && !p.coXungDot) return { curId: p.keId, napForm: true }
  if (p.kieu === 'xoa') return { curId: p.keId, napForm: true }
  return { curId: undefined, napForm: true }
}
