// Nhớ trạng thái trang qua F5 / rời trang rồi quay lại (18/11/2026, người dùng: "gợi ý cải thiện để công việc thực hiện trơn chu hơn" —
// bộ lọc, trang, ô chưa lưu không mất khi tải lại). Hai chỗ nhớ:
//   - sessionStorage: riêng tab đang mở, còn qua F5, mất khi đóng tab (không lẫn sang tab / máy khác);
//   - địa chỉ (?khóa=giá trị): bộ lọc của trang hiện trên địa chỉ — F5, chép địa chỉ gửi người khác mở đúng chỗ.
// Trình duyệt chặn lưu (chế độ riêng tư, đầy) thì chỉ mất phần nhớ, trang vẫn chạy.

export type KhoPhien = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>

export function khoPhien(): KhoPhien | null {
  try { return sessionStorage } catch { return null }
}

/** Đọc một giá trị JSON đã nhớ; chưa có / hỏng / bị chặn → null. */
export function docPhien<T = unknown>(khoa: string, kho: KhoPhien | null = khoPhien()): T | null {
  try {
    const s = kho?.getItem(khoa)
    return s ? JSON.parse(s) as T : null
  } catch {
    return null
  }
}

/** Nhớ giá trị (null / undefined = xóa khóa). false khi không nhớ được (bị chặn, đầy). */
export function ghiPhien(khoa: string, v: unknown, kho: KhoPhien | null = khoPhien()): boolean {
  if (!kho) return false
  try {
    if (v === null || v === undefined) kho.removeItem(khoa)
    else kho.setItem(khoa, JSON.stringify(v))
    return true
  } catch {
    return false
  }
}

/** Bỏ khỏi kho (mặc định sessionStorage của thẻ) các khóa đúng tên trong `ds` hoặc mở đầu bằng `<tên>:`; bị chặn thì thôi. */
export function boKhoa(ds: readonly string[], kho: () => Storage = () => sessionStorage): void {
  try {
    const k = kho()
    for (const ten of Object.keys(k)) if (ds.some(p => ten === p || ten.startsWith(`${p}:`))) k.removeItem(ten)
  } catch { /* trình duyệt chặn lưu */ }
}

// ---- bộ lọc ↔ ?query của địa chỉ: chỉ ghi khóa khác mặc định (địa chỉ gọn); đọc lại theo kiểu của giá trị mặc định
export type GiaTriLoc = string | number | boolean
export type BoLoc = Record<string, GiaTriLoc>

/** Bộ lọc → query (chuỗi); khóa đang ở giá trị mặc định thì bỏ. Đúng / sai ghi '1' / '0'. */
export function locSangQuery<T extends BoLoc>(gt: T, macDinh: T): Record<string, string> {
  const q: Record<string, string> = {}
  for (const k of Object.keys(macDinh)) {
    const v = gt[k]
    if (v === undefined || v === macDinh[k]) continue
    q[k] = typeof v === 'boolean' ? (v ? '1' : '0') : String(v)
  }
  return q
}

/** Query (route.query hoặc bản đã nhớ) → các khóa của bộ lọc có trong đó, đúng kiểu; không có khóa nào → null. Số phải là số nguyên ≥ 1
 *  (số trang); khóa lạ bỏ qua. */
export function locTuQuery<T extends BoLoc>(q: Record<string, unknown> | null | undefined, macDinh: T): Partial<T> | null {
  if (!q || typeof q !== 'object') return null
  const out: Partial<Record<string, GiaTriLoc>> = {}
  let co = false
  for (const k of Object.keys(macDinh)) {
    let v = q[k]
    if (Array.isArray(v)) v = v[0]
    if (typeof v !== 'string') continue
    const md = macDinh[k]
    if (typeof md === 'boolean') out[k] = v === '1'
    else if (typeof md === 'number') {
      const n = Number(v)
      if (!Number.isInteger(n) || n < 1) continue
      out[k] = n
    } else out[k] = v
    co = true
  }
  return co ? out as Partial<T> : null
}

/** Query mới của trang: giữ các khóa không thuộc bộ lọc, thay các khóa của bộ lọc bằng `q`. */
export function ghepQuery(hien: Record<string, unknown>, q: Record<string, string>, macDinh: BoLoc): Record<string, unknown> {
  return { ...Object.fromEntries(Object.entries(hien).filter(([k]) => !(k in macDinh))), ...q }
}

/** Hai query có như nhau không (so theo khóa / giá trị, không theo thứ tự khóa). */
export function cungQuery(a: Record<string, unknown>, b: Record<string, unknown>): boolean {
  const ka = Object.keys(a), kb = Object.keys(b)
  return ka.length === kb.length && ka.every(k => JSON.stringify(a[k]) === JSON.stringify(b[k]))
}
