// Logic thuần của bảng thôn (hộp Danh sách thôn / TDP — 01 mục 4.2): luôn có một dòng trống cuối để thêm, tích ô đầu dòng rồi bấm thùng
// rác để bỏ, đổi tên giữ các tờ của dòng (D.16), thân gửi máy chủ bỏ dòng không tên (B8d). Kiểm tên / tờ / trùng do máy chủ làm.

export interface DongThon {
  khoa: number
  ten: string
  to_ban_do: string[]
  so_ho_so: number
  chon: boolean
}

let dem = 0

export function dongMoi(ten = '', to: string[] = [], soHoSo = 0): DongThon {
  return { khoa: ++dem, ten, to_ban_do: [...to], so_ho_so: soHoSo, chon: false }
}

/** Bảo đảm cuối bảng có đúng một dòng trống (gõ vào dòng trống cuối là thêm dòng mới). */
export function giuDongTrongCuoi(ds: DongThon[]): DongThon[] {
  const out = [...ds]
  while (out.length > 1 && !out[out.length - 1]!.ten.trim() && !out[out.length - 2]!.ten.trim()
         && !out[out.length - 1]!.to_ban_do.length && !out[out.length - 2]!.to_ban_do.length) out.pop()
  const cuoi = out[out.length - 1]
  if (!cuoi || cuoi.ten.trim() || cuoi.to_ban_do.length) out.push(dongMoi())
  return out
}

export function boDongDaChon(ds: DongThon[]): DongThon[] {
  return giuDongTrongCuoi(ds.filter(d => !d.chon))
}

export function thanGui(ds: DongThon[], them: string[]) {
  return { dong: ds.filter(d => d.ten.trim()).map(d => ({ ten: d.ten, to_ban_do: d.to_ban_do })), them }
}

/** Bản chụp nội dung bảng để biết bảng đã khác lúc mở chưa (12/11/2026 — hộp không đóng vì bấm nhầm khi còn thay đổi chưa lưu):
 *  tên + tờ của mọi dòng có chữ (kể cả dòng mới có tờ, chưa có tên) và các gợi ý đã bấm; ô tích đầu dòng và dòng trống không tính. */
export function banChup(ds: DongThon[], them: string[]): string {
  return JSON.stringify([ds.filter(d => d.ten.trim() || d.to_ban_do.length).map(d => [d.ten, d.to_ban_do]), them])
}

/** Lựa chọn cột Tờ: tờ đã đọc + tờ đã khai ở mọi dòng, xếp theo số (tờ không phải số sau cùng). */
export function luaChonTo(toChon: string[], ds: DongThon[]): string[] {
  const tat = new Set([...toChon, ...ds.flatMap(d => d.to_ban_do)])
  return [...tat].sort((a, b) => {
    const x = /^\d+$/.test(a), y = /^\d+$/.test(b)
    if (x && y) return Number(a) - Number(b)
    if (x !== y) return x ? -1 : 1
    return a.localeCompare(b, 'vi')
  })
}
