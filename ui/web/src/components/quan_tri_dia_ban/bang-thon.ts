// Logic thuần của bảng thôn (mục Thôn / TDP của trang Quản trị địa bàn — 01 mục 4.2): luôn có một dòng trống cuối để thêm, tích ô đầu dòng rồi
// bấm thùng rác để bỏ, đổi tên giữ các tờ của dòng (D.16), thân gửi máy chủ bỏ dòng không tên (B8d). Kiểm tên / tờ / trùng do máy chủ làm.
// Thôn cũ gộp vào thôn (12/11/2026 — trước đó sửa tay thon.json) gõ trong MỘT ô chữ mỗi dòng: "Triệu: 26, 27; Bưởi: 17" — mỗi thôn cũ
// cách nhau dấu chấm phẩy, sau dấu hai chấm là các tờ theo số của xã cũ (dãy ghi 30-32; không có tờ thì chỉ ghi tên).

export interface ThonCu { ten: string; to: string[] }

export interface DongThon {
  khoa: number
  ten: string
  to_ban_do: string[]
  thon_cu: string
  so_ho_so: number
  chon: boolean
}

let dem = 0

export function dongMoi(ten = '', to: string[] = [], soHoSo = 0, thonCu = ''): DongThon {
  return { khoa: ++dem, ten, to_ban_do: [...to], thon_cu: thonCu, so_ho_so: soHoSo, chon: false }
}

/** Danh sách thôn cũ của máy chủ → chuỗi của ô: [{ten:'Triệu',to:['26','27']},{ten:'Bưởi',to:[]}] → "Triệu: 26, 27; Bưởi". */
export function chuoiThonCu(ds: ThonCu[]): string {
  return ds.map(c => (c.to.length ? `${c.ten}: ${c.to.join(', ')}` : c.ten)).join('; ')
}

/** Chuỗi của ô → danh sách gửi máy chủ (tên gọn khoảng trắng; tờ tách theo dấu phẩy / khoảng trắng, "30-32" để nguyên cho máy chủ đọc dãy). */
export function docThonCu(chuoi: string): ThonCu[] {
  return chuoi.split(';').map(phan => {
    const i = phan.indexOf(':')
    const ten = (i < 0 ? phan : phan.slice(0, i)).trim().replace(/\s+/g, ' ')
    const to = i < 0 ? [] : phan.slice(i + 1).split(/[,\s]+/).map(t => t.trim()).filter(Boolean)
    return { ten, to }
  }).filter(c => c.ten || c.to.length)
}

const trong = (d: DongThon) => !d.ten.trim() && !d.to_ban_do.length && !d.thon_cu.trim()

/** Bảo đảm cuối bảng có đúng một dòng trống (gõ vào dòng trống cuối là thêm dòng mới). */
export function giuDongTrongCuoi(ds: DongThon[]): DongThon[] {
  const out = [...ds]
  while (out.length > 1 && trong(out[out.length - 1]!) && trong(out[out.length - 2]!)) out.pop()
  const cuoi = out[out.length - 1]
  if (!cuoi || !trong(cuoi)) out.push(dongMoi())
  return out
}

export function boDongDaChon(ds: DongThon[]): DongThon[] {
  return giuDongTrongCuoi(ds.filter(d => !d.chon))
}

export function thanGui(ds: DongThon[], them: string[]) {
  return { dong: ds.filter(d => d.ten.trim()).map(d => ({ ten: d.ten, to_ban_do: d.to_ban_do, thon_cu: docThonCu(d.thon_cu) })), them }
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
