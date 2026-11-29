// Bố cục hai khung của trang Nhập đơn (port KEO_DOI_JS của trang Streamlit, PR #158): kéo khe / đổi chỗ hai khung dùng SplitPane
// (nhớ KHOA_TRAI / KHOA_DOI). Phóng bản xem trước chỉ bằng lăn chuột trong khung (script của don_dang_ky._JS tự nhớ mức) — cụm nút
// − % + đã bỏ 18/11/2026 (người dùng: "không cần hiển thị cái thu nhỏ phóng to này, lăn chuột là được rồi").
import type { DongThua } from './don'

/** Độ rộng khung đầu (%, SplitPane). Khóa mới — trang Streamlit nhớ 'gtdd_nd_trai' theo px, đọc lại thành % sẽ sai. */
export const KHOA_TRAI = 'gtdd_nd_trai_pt'
/** Đổi chỗ hai khung: '1' / '0' (như trang Streamlit). */
export const KHOA_DOI = 'gtdd_nd_doi'
// ---- Lật trang bản xem trước từ trang chính (như KEO_DOI_JS): ← PageUp trang trước, → PageDown trang sau — khi con trỏ không ở ô
// nhập / ô chọn / nhóm nút chọn (phím mũi tên của chính ô đó) và không có hộp thoại / bảng nổi nào đang mở. Bấm vào tờ thì phím do script
// trong khung xử lý (cả ↑ ↓), trang chính không nhận.
export const PHIM_LAT: Readonly<Record<string, 1 | -1>> = { ArrowRight: 1, PageDown: 1, ArrowLeft: -1, PageUp: -1 }
/** Phần tử tự dùng phím mũi tên / PageUp PageDown: không chuyển phím khi con trỏ nằm trong (cả ô trong popover / hộp thoại Nuxt UI).
 *  Trừ danh sách đơn đã lưu (UListbox lớp `dl-listbox`, 29/11/2026): nó chỉ dùng ↑ ↓ Home End, ← → PageUp PageDown vẫn lật trang như khi
 *  hàng còn là nút. */
export const KHONG_CHUYEN_PHIM = 'input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="combobox"], '
  + '[role="listbox"]:not(.dl-listbox), [role="slider"], [role="radiogroup"], [role="menu"], [role="dialog"], [role="alertdialog"]'

export interface SuKienPhim {
  key: string; altKey: boolean; ctrlKey: boolean; metaKey: boolean; defaultPrevented: boolean; target: EventTarget | null
}

/** Hướng lật trang (1 / −1) nếu trang chính nên chuyển phím này sang bản xem trước, 0 nếu không. */
export function huongLat(e: SuKienPhim, hopDangMo = false): 0 | 1 | -1 {
  const d = PHIM_LAT[e.key]
  if (!d || hopDangMo || e.altKey || e.ctrlKey || e.metaKey || e.defaultPrevented) return 0
  const t = e.target as Element | null
  if (t && typeof t.closest === 'function' && t.closest(KHONG_CHUYEN_PHIM)) return 0
  return d
}

// ---- Ctrl + P (⌘ + P trên Mac) ở trang Nhập đơn = nút In đơn (12/11/2026): hộp in của trình duyệt mở từ trang chính in cả trang ứng
// dụng chứ không phải tờ đơn. Không nhận khi kèm Shift / Alt, khi giữ phím lặp lại, khi có hộp thoại đang mở hay chưa có bản xem trước
// (nút In đơn đang khóa) — khi đó phím về trình duyệt như thường.
export function laPhimIn(e: Pick<KeyboardEvent, 'key' | 'ctrlKey' | 'metaKey' | 'altKey' | 'shiftKey' | 'repeat'>, hopDangMo = false,
  coXemTruoc = true): boolean {
  if (hopDangMo || !coXemTruoc || e.repeat || e.altKey || e.shiftKey || !(e.ctrlKey || e.metaKey)) return false
  return e.key.toLowerCase() === 'p'
}

type KhoDoc = Pick<Storage, 'getItem'>
type KhoGhi = Pick<Storage, 'setItem'>

function khoMacDinh(): Storage | null {
  try { return localStorage } catch { return null }
}

// ---- Lưới nhiều thửa: thứ tự cột kéo đổi được (11/11/2026, người dùng: "cho phép đổi vị trí cột đi"). Cột số dòng (đầu) đứng yên
// (12/11/2026: cột × cuối đã bỏ — Xóa dòng ở menu chuột phải của ô STT); tám cột dữ liệu kéo tiêu đề để đổi chỗ, nhớ theo trình duyệt.
// Chỉ đổi cách bày trên form — trang Danh sách các thửa đất của đơn in vẫn theo mẫu Word.
export const COT_THUA = ['thua', 'to', 'pl', 'dia_chi', 'dien_tich', 'loai_dat', 'thoi_han', 'nguon_goc'] as const
export type KhoaCotThua = typeof COT_THUA[number]
/** Thứ tự cột của lưới nhiều thửa: JSON mảng khóa cột. */
export const KHOA_COT_THUA = 'gtdd_nd_cot_thua'

/** Giá trị đã nhớ có đúng là một hoán vị của COT_THUA không (thiếu / thừa / trùng / lạ → false: về mặc định, không đoán). */
export function thuTuCotHopLe(ds: unknown): ds is KhoaCotThua[] {
  return Array.isArray(ds) && ds.length === COT_THUA.length && COT_THUA.every(k => ds.includes(k))
}

/** Dời cột `tu` tới ngay trước (`sau` = false) hoặc ngay sau cột `den`; cùng một cột / khóa lạ → trả nguyên thứ tự (mảng mới). */
export function doiCho(ds: readonly KhoaCotThua[], tu: KhoaCotThua, den: KhoaCotThua, sau: boolean): KhoaCotThua[] {
  if (tu === den || !ds.includes(tu) || !ds.includes(den)) return [...ds]
  const con = ds.filter(k => k !== tu)
  con.splice(con.indexOf(den) + (sau ? 1 : 0), 0, tu)
  return con
}

/** Thứ tự đã nhớ; chưa có / hỏng / trình duyệt chặn lưu → thứ tự mặc định. */
export function docCotThua(kho: KhoDoc | null = khoMacDinh()): KhoaCotThua[] {
  try {
    const ds: unknown = JSON.parse(kho?.getItem(KHOA_COT_THUA) ?? 'null')
    return thuTuCotHopLe(ds) ? [...ds] : [...COT_THUA]
  } catch {
    return [...COT_THUA]
  }
}

/** Nhớ thứ tự (thứ tự mặc định cũng ghi — đọc lại ra đúng mặc định). */
export function ghiCotThua(ds: readonly KhoaCotThua[], kho: KhoGhi | null = khoMacDinh()): void {
  try { kho?.setItem(KHOA_COT_THUA, JSON.stringify(ds)) } catch { /* trình duyệt chặn lưu */ }
}

/** Đang ở thứ tự mặc định? (nút "Thứ tự cột mặc định" chỉ hiện khi đã đổi) */
export function cotThuaMacDinh(ds: readonly KhoaCotThua[]): boolean {
  return ds.length === COT_THUA.length && ds.every((k, i) => k === COT_THUA[i])
}

// ---- Lưới nhiều thửa: chép một ô / cả dòng sang dòng khác như Excel (11/11/2026, người dùng: "chưa có các chức năng của excel như kéo
// từ dòng 1 xuống dưới thì các dòng giống nhau luôn") — kéo ô vuông ở góc ô đang gõ (một cột) hoặc ở cột số dòng (cả dòng), Ctrl + D.
/** Trường của một dòng ứng với từng cột: PL là dấu máy tính, không có trường. */
export const TRUONG_COT: Readonly<Record<KhoaCotThua, readonly (keyof DongThua)[]>> = {
  thua: ['thua'], to: ['to'], pl: [], dia_chi: ['dia_chi'], dien_tich: ['dien_tich'], loai_dat: ['loai_dat'],
  thoi_han: ['thoi_han'], nguon_goc: ['nguon_goc'],
}
/** Cột được chép: một cột, hoặc '*' = cả dòng. */
export type CotDien = KhoaCotThua | '*'

/** Chép giá trị cột `cot` của dòng `tu` sang mọi dòng giữa `tu` và `den` (kéo xuống hay kéo lên; `den` ngoài bảng thì kẹp lại).
 *  Sửa tại chỗ, trả chỉ số các dòng đã nhận (không gồm dòng nguồn). */
export function dienDong(bang: DongThua[], tu: number, den: number, cot: CotDien): number[] {
  const nguon = bang[tu]
  if (!nguon) return []
  const truong = (cot === '*' ? COT_THUA : [cot]).flatMap(k => TRUONG_COT[k])
  const dau = Math.max(0, Math.min(tu, den))
  const cuoi = Math.min(bang.length - 1, Math.max(tu, den))
  const nhan: number[] = []
  for (let i = dau; i <= cuoi; i++) {
    if (i === tu) continue
    for (const t of truong) bang[i]![t] = nguon[t]
    nhan.push(i)
  }
  return truong.length ? nhan : []
}

// ---- Lưới nhiều thửa: ← → sang ô bên cạnh như Excel (12/11/2026, người dùng: "ấn mũi tên xuống thì xuống dòng được, nhưng ấn ngang
// thì chưa"). Ô là ô gõ chữ nên ← → trước hết là của con trỏ chữ: chỉ rời ô khi con trỏ đã ở mép phía đó, hoặc cả ô đang bôi đen (ô vừa
// vào bằng phím — trang bôi đen cả ô khi vào, gõ là thay như Excel).
/** Phím ← → có đưa ra khỏi ô không: −1 sang ô bên trái, 1 sang ô bên phải, 0 = để con trỏ chữ đi trong ô. `dau` / `cuoi` =
 *  selectionStart / selectionEnd của ô, `dai` = số ký tự. Đang bôi đen một phần → 0 (phím thu vùng bôi đen như thường). */
export function huongRoiO(phim: string, dau: number | null, cuoi: number | null, dai: number): 0 | 1 | -1 {
  const caO = dau === 0 && cuoi === dai
  if (phim === 'ArrowLeft') return caO || (dau === 0 && cuoi === 0) ? -1 : 0
  if (phim === 'ArrowRight') return caO || (dau === dai && cuoi === dai) ? 1 : 0
  return 0
}

/** Cột có ô nhập kế cột `cot` về phía `huong` theo thứ tự đang bày (bỏ qua PL — dấu máy tính, không có ô); hết hàng / khóa lạ → null. */
export function cotKe(thuTu: readonly KhoaCotThua[], cot: KhoaCotThua, huong: 1 | -1): KhoaCotThua | null {
  const tu = thuTu.indexOf(cot)
  if (tu < 0) return null
  for (let i = tu + huong; i >= 0 && i < thuTu.length; i += huong) {
    if (TRUONG_COT[thuTu[i]!].length) return thuTu[i]!
  }
  return null
}

/** Dòng lưới đang nằm dưới con trỏ: `day` = mép dưới (px) của từng dòng theo thứ tự; trên dòng đầu → 0, dưới dòng cuối → dòng cuối. */
export function dongTaiY(day: readonly number[], y: number): number {
  const i = day.findIndex(d => y < d)
  return i < 0 ? Math.max(0, day.length - 1) : i
}

// ---- Lưới nhiều thửa: dán một khối ô chép từ Excel / Google Sheets (14/11/2026, học từ CamScan_v2) — Ctrl + V ở một ô: khối trải ra từ
// ô đó sang phải (theo thứ tự cột đang bày, bỏ qua PL) và xuống dưới, thiếu dòng thì trang thêm dòng.
/** Chữ trong bộ nhớ tạm dạng bảng (TSV của Excel: ô cách bằng Tab, dòng cách bằng xuống dòng; ô có Tab / xuống dòng / dấu " thì nằm
 *  trong "…" với "" là một dấu ") → mảng dòng × ô, khoảng trắng trong ô gọn lại. Bỏ dòng trống ở cuối (Excel luôn thêm một). */
export function tachDan(chu: string): string[][] {
  const s = chu.replace(/\r\n?/g, '\n')
  const dong: string[][] = []
  let hang: string[] = []
  let o = ''
  let i = 0
  while (i < s.length) {
    const c = s[i]!
    if (c === '"' && o === '') {                        // ô trong ngoặc kép: tới dấu " đóng (không phải "")
      let j = i + 1
      let v = ''
      while (j < s.length && !(s[j] === '"' && s[j + 1] !== '"')) {
        v += s[j]
        j += s[j] === '"' ? 2 : 1
      }
      if (j < s.length && (j + 1 === s.length || s[j + 1] === '\t' || s[j + 1] === '\n')) {
        o = v
        i = j + 1
        continue
      }
    }
    if (c === '\t') { hang.push(o); o = '' } else if (c === '\n') { hang.push(o); dong.push(hang); hang = []; o = '' } else o += c
    i++
  }
  if (o !== '' || hang.length) { hang.push(o); dong.push(hang) }
  while (dong.length && dong[dong.length - 1]!.every(x => !x.trim())) dong.pop()
  return dong.map(h => h.map(x => x.replace(/\s+/g, ' ').trim()))
}

/** Khối dán có nhiều hơn một ô không — một ô thì để ô nhập tự dán như thường (chèn ở con trỏ chữ). */
export const laKhoiDan = (khoi: readonly (readonly string[])[]): boolean => khoi.length > 1 || (khoi[0]?.length ?? 0) > 1

/** Ghi khối `khoi` vào `bang` từ dòng `dong`, cột `cot`; cột đi theo `thuTu` (thứ tự đang bày), bỏ qua cột không có ô (PL); ô thừa bên
 *  phải bỏ. `bang` phải đã đủ dòng (dong + khoi.length). Sửa tại chỗ, trả chỉ số các dòng đã ghi. */
export function danKhoi(bang: DongThua[], dong: number, cot: KhoaCotThua, khoi: readonly (readonly string[])[],
  thuTu: readonly KhoaCotThua[]): number[] {
  const tu = thuTu.indexOf(cot)
  if (tu < 0) return []
  const cac = thuTu.slice(tu).filter(k => TRUONG_COT[k].length)
  const ghi: number[] = []
  khoi.forEach((hang, k) => {
    const r = bang[dong + k]
    if (!r) return
    hang.slice(0, cac.length).forEach((v, j) => { for (const t of TRUONG_COT[cac[j]!]) r[t] = v })
    ghi.push(dong + k)
  })
  return ghi
}

// ---- Lưới nhiều thửa: bôi đen một khối ô để sửa nhiều dòng (27/11/2026, người dùng: "cho phép bôi đen để edit nhiều dòng") — kéo
// chuột qua các ô, Shift + bấm hay Shift + mũi tên mở rộng khối từ ô đang gõ; gõ / chọn giá trị ở ô đang gõ → mọi ô của khối nhận cùng giá trị,
// Delete / Backspace xóa cả khối, Ctrl + C chép khối dạng bảng (dán sang Excel được).
/** Một ô của lưới: dòng + cột (khóa cột). */
export interface ViTriO { dong: number; cot: KhoaCotThua }
/** Khối ô: ô neo (`dau` — ô đang gõ, nơi giá trị gõ vào) và ô đối diện (`cuoi`). */
export interface VungO { dau: ViTriO; cuoi: ViTriO }

/** Khối có từ hai ô trở lên không (một ô = sửa như thường). */
export const laNhieuO = (v: VungO | null | undefined): v is VungO =>
  !!v && (v.dau.dong !== v.cuoi.dong || v.dau.cot !== v.cuoi.cot)

/** Biên của khối theo thứ tự cột đang bày: dòng [d0, d1], vị trí cột [c0, c1]. Cột lạ → null. */
export function bienVung(v: VungO, thuTu: readonly KhoaCotThua[]): { d0: number; d1: number; c0: number; c1: number } | null {
  const a = thuTu.indexOf(v.dau.cot), b = thuTu.indexOf(v.cuoi.cot)
  if (a < 0 || b < 0) return null
  return { d0: Math.min(v.dau.dong, v.cuoi.dong), d1: Math.max(v.dau.dong, v.cuoi.dong), c0: Math.min(a, b), c1: Math.max(a, b) }
}

/** Ô (dòng, cột) có nằm trong khối không — tô nền. */
export function trongVung(v: VungO | null | undefined, thuTu: readonly KhoaCotThua[], dong: number, cot: KhoaCotThua): boolean {
  if (!laNhieuO(v)) return false
  const b = bienVung(v, thuTu)
  const c = thuTu.indexOf(cot)
  return !!b && dong >= b.d0 && dong <= b.d1 && c >= b.c0 && c <= b.c1
}

/** Các ô sửa được (bỏ cột PL — dấu máy tính) của khối, dòng nằm trong bảng; từng dòng theo thứ tự cột đang bày. */
export function oCuaVung(v: VungO, thuTu: readonly KhoaCotThua[], soDong: number): ViTriO[] {
  const b = bienVung(v, thuTu)
  if (!b) return []
  const ra: ViTriO[] = []
  for (let d = b.d0; d <= Math.min(b.d1, soDong - 1); d++) {
    for (let c = b.c0; c <= b.c1; c++) if (TRUONG_COT[thuTu[c]!].length) ra.push({ dong: d, cot: thuTu[c]! })
  }
  return ra
}

/** Ghi `gt` vào mọi ô sửa được của khối. Sửa tại chỗ, trả chỉ số các dòng đã ghi (không trùng). */
export function ghiVung(bang: DongThua[], v: VungO, thuTu: readonly KhoaCotThua[], gt: string): number[] {
  const dong = new Set<number>()
  for (const o of oCuaVung(v, thuTu, bang.length)) {
    for (const t of TRUONG_COT[o.cot]) bang[o.dong]![t] = gt
    dong.add(o.dong)
  }
  return [...dong]
}

/** Một ô cho bảng dán Excel: có Tab / xuống dòng / dấu " thì bọc "…", " thành "". */
const oTsv = (s: string): string => (/[\t\n\r"]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s)
/** Chữ của khối dạng bảng (TSV — ô cách Tab, dòng cách xuống dòng, như Excel chép ra): dán sang Excel / lưới này được (tachDan đọc lại). */
export function chepVung(bang: readonly DongThua[], v: VungO, thuTu: readonly KhoaCotThua[]): string {
  const b = bienVung(v, thuTu)
  if (!b) return ''
  const cot = thuTu.slice(b.c0, b.c1 + 1).filter(k => TRUONG_COT[k].length)
  const dong: string[] = []
  for (let d = b.d0; d <= Math.min(b.d1, bang.length - 1); d++) {
    const r = bang[d]!
    dong.push(cot.map(k => oTsv(TRUONG_COT[k].map(t => r[t]).join(' '))).join('\t'))
  }
  return dong.join('\n')
}

/** Shift + mũi tên: dời ô đối diện của khối (`v` null → khối bắt đầu ở `neo`) một dòng / một cột có ô (bỏ PL), kẹp trong bảng. */
export function moRongVung(v: VungO | null, neo: ViTriO, thuTu: readonly KhoaCotThua[], soDong: number, dDong: -1 | 0 | 1,
  dCot: -1 | 0 | 1): VungO {
  const g = v ?? { dau: neo, cuoi: neo }
  const dong = Math.max(0, Math.min(soDong - 1, g.cuoi.dong + dDong))
  const cot = dCot ? cotKe(thuTu, g.cuoi.cot, dCot) ?? g.cuoi.cot : g.cuoi.cot
  return { dau: g.dau, cuoi: { dong, cot } }
}
