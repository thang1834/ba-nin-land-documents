// Đệm ô chưa lưu của Sổ theo dõi nhớ qua F5 (18/11/2026): bản sao đệm (dem-sua.ts, theo từng SHEET) ghi vào sessionStorage của tab theo
// nơi làm + địa bàn (khóa `gtdd_so_dem:<ngữ cảnh>`), đọc lại khi trang nạp sổ của đúng ngữ cảnh đó. Lúc đọc lại, ô của dòng đang hiện mà
// sổ đã đổi khác giá trị gốc (người khác / Bước 5 vừa ghi) thì bỏ — không ghi đè việc người khác bằng giá trị gõ từ trước; dòng không có
// trên trang đang hiện giữ nguyên (lúc Lưu máy chủ vẫn so giá trị gốc từng ô và báo ô bị ghi ngoài / dòng không còn).
import { chuoi, type DemSua, type DongSua, type OSua } from './dem-sua'

export const khoaDemNho = (nguCanh: string) => `gtdd_so_dem:${nguCanh}`

/** Đệm các sheet → bản ghi nhớ (bỏ sheet không còn ô nào); không còn gì → null (xóa khóa). */
export function banDem(theoSheet: Record<string, DemSua>): Record<string, DemSua> | null {
  const out: Record<string, DemSua> = {}
  for (const [s, d] of Object.entries(theoSheet)) if (Object.keys(d).length) out[s] = d
  return Object.keys(out).length ? out : null
}

const laVat = (x: unknown): x is Record<string, unknown> => !!x && typeof x === 'object' && !Array.isArray(x)

/** Bản ghi nhớ → đệm các sheet, chỉ giữ phần đúng khuôn { sheet: { khóa: { dong: {…}, o: { cột: { goc, moi } } } } } (hỏng / lạ → bỏ). */
export function docDem(x: unknown): Record<string, DemSua> {
  const out: Record<string, DemSua> = {}
  if (!laVat(x)) return out
  for (const [s, dem] of Object.entries(x)) {
    if (!laVat(dem)) continue
    const ds: DemSua = {}
    for (const [k, d] of Object.entries(dem)) {
      if (!k || !laVat(d) || !laVat(d.dong) || !laVat(d.o)) continue
      const o: Record<string, OSua> = {}
      for (const [c, v] of Object.entries(d.o)) {
        if (laVat(v) && typeof v.goc === 'string' && typeof v.moi === 'string' && v.goc !== v.moi) o[c] = { goc: v.goc, moi: v.moi }
      }
      if (Object.keys(o).length) ds[k] = { dong: d.dong, o } satisfies DongSua
    }
    if (Object.keys(ds).length) out[s] = ds
  }
  return out
}

/** Số ô trong đệm các sheet. */
export function soO(theoSheet: Record<string, DemSua>): number {
  return Object.values(theoSheet).reduce((n, d) => n + Object.values(d).reduce((m, r) => m + Object.keys(r.o).length, 0), 0)
}

/** Ô vừa đọc lại của các dòng đang hiện: sổ đã mang đúng giá trị mới → rời đệm (như boTrungSo); sổ đã đổi khác giá trị gốc → bỏ, đếm.
 *  Dòng không có trong `dong` giữ nguyên. Sửa tại chỗ, trả số ô bị bỏ vì sổ đã đổi. */
export function boDoiGoc(dem: DemSua, dong: Record<string, unknown>[], khoaDong: string): number {
  let bo = 0
  for (const r of dong) {
    const k = String(r[khoaDong] ?? '')
    const d = dem[k]
    if (!d) continue
    for (const [c, o] of Object.entries(d.o)) {
      const hien = chuoi(r[c])
      if (hien === o.moi) delete d.o[c]
      else if (hien !== o.goc) { delete d.o[c]; bo++ }
    }
    if (!Object.keys(d.o).length) delete dem[k]
  }
  return bo
}
