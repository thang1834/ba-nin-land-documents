// Logic thuần của bảng Tờ bản đồ (mục Tờ bản đồ của giao diện quản trị địa bàn, 13/11/2026): bảng nhìn từ phía TỜ — mỗi tờ một dòng,
// chọn các thôn có tờ đó (ngược với bảng thôn: mỗi thôn một dòng, chọn các tờ). Máy chủ kiểm tên thôn, số tờ và ghi lại "to_ban_do" của
// mọi thôn trong thon.json (PUT /to); ở đây chỉ đếm, lọc, thêm dòng và dựng thân gửi.

export interface DongTo {
  to: string
  thon: string[]
  /** Tên các bộ bản đồ đã đọc tờ này ở trang Bản đồ; rỗng = chưa đọc. */
  bo: string[]
  /** Tờ ghi trên GCN cũ ứng với tờ này theo bảng quy đổi ("Vũ Xá 1"); rỗng = không quy đổi. */
  tu: string[]
}

export type LocTo = 'tat_ca' | 'chua_gan' | 'chung' | 'chua_doc'

export const LOC: { ma: LocTo; nhan: string }[] = [
  { ma: 'tat_ca', nhan: 'Tất cả' },
  { ma: 'chua_gan', nhan: 'Chưa gán thôn' },
  { ma: 'chung', nhan: 'Tờ chung nhiều thôn' },
  { ma: 'chua_doc', nhan: 'Chưa đọc bản đồ' },
]

const khop: Record<LocTo, (d: DongTo) => boolean> = {
  tat_ca: () => true,
  chua_gan: d => !d.thon.length,
  chung: d => d.thon.length > 1,
  chua_doc: d => !d.bo.length,
}

export function demTo(ds: DongTo[]): Record<LocTo, number> & { da_gan: number } {
  const dem = (l: LocTo) => ds.filter(khop[l]).length
  return { tat_ca: ds.length, chua_gan: dem('chua_gan'), chung: dem('chung'), chua_doc: dem('chua_doc'), da_gan: ds.length - dem('chua_gan') }
}

/** Số tờ của các dòng khớp bộ lọc và ô tìm (tìm theo số tờ, tên thôn, tờ cũ — không phân biệt hoa thường). */
export function locTo(ds: DongTo[], loc: LocTo, tim: string): string[] {
  const t = tim.trim().toLowerCase()
  return ds.filter(d => khop[loc](d) && (!t || [d.to, ...d.thon, ...d.tu].some(x => x.toLowerCase().includes(t))))
    .map(d => d.to)
}

function soSanh(a: string, b: string): number {
  const x = /^\d+$/.test(a), y = /^\d+$/.test(b)
  if (x && y) return Number(a) - Number(b)
  if (x !== y) return x ? -1 : 1
  return a.localeCompare(b, 'vi')
}

/** Chuỗi gõ ở ô Thêm tờ ("251, 260-262") → các số tờ; phần không đọc được trả ở `loi`. Dãy tối đa 500 tờ như máy chủ. */
export function docDayTo(chuoi: string): { to: string[]; loi: string[] } {
  const to: string[] = [], loi: string[] = []
  for (const phan of chuoi.split(/[,;\s]+/).filter(Boolean)) {
    const m = /^(\d+)[-–](\d+)$/.exec(phan)
    if (m) {
      const a = Number(m[1]), b = Number(m[2])
      if (a > b || b - a > 500) loi.push(phan)
      else for (let i = a; i <= b; i++) to.push(String(i))
    } else if (/^[0-9A-Za-z]+$/.test(phan)) to.push(/^\d+$/.test(phan) ? String(Number(phan)) : phan)
    else loi.push(phan)
  }
  return { to: [...new Set(to)], loi }
}

/** Thêm các tờ chưa có vào bảng (chưa gán thôn, chưa đọc), giữ bảng xếp theo số tờ. → bảng mới + các tờ vừa thêm. */
export function themTo(ds: DongTo[], to: string[]): { ds: DongTo[]; moi: string[] } {
  const da = new Set(ds.map(d => d.to))
  const moi = to.filter(t => !da.has(t))
  return { ds: [...ds, ...moi.map(t => ({ to: t, thon: [], bo: [], tu: [] }))].sort((a, b) => soSanh(a.to, b.to)), moi }
}

/** Thân gửi PUT /to: chỉ các tờ có thôn (tờ không còn thôn nào thì không gửi — máy chủ ghi lại toàn bộ theo bảng). */
export function thanGuiTo(ds: DongTo[]) {
  return { dong: ds.filter(d => d.thon.length).map(d => ({ to: d.to, thon: d.thon })) }
}
