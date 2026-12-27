// Logic thuần của bảng Tờ bản đồ (mục Tờ bản đồ của trang Quản trị, 13/11/2026): bảng nhìn từ phía TỜ — mỗi tờ một dòng chỉ đọc, cột
// thao tác mở hộp Gán thôn (ngược với bảng thôn: mỗi thôn một dòng, hộp sửa chọn các tờ). Máy chủ kiểm tên thôn, số tờ và ghi lại
// "to_ban_do" của mọi thôn trong thon.json (PUT /to nhận cả bảng); ở đây chỉ đếm, lọc, áp một lần gán vào bảng và dựng thân gửi.
import type { KhoaChu } from '../../ngon-ngu'
import { SO_TO_MOI_DAI_TOI_DA } from '../../gioi-han'

export interface DongTo {
  to: string
  thon: string[]
  /** Tên các bộ bản đồ đã đọc tờ này (mục Bộ bản đồ); rỗng = chưa đọc. */
  bo: string[]
  /** Tờ ghi trên GCN cũ ứng với tờ này theo bảng quy đổi ("Vũ Xá 1"); rỗng = không quy đổi. */
  tu: string[]
}

export type LocTo = 'tat_ca' | 'chua_gan' | 'chung' | 'chua_doc'

// nhãn lọc là khóa qtto.* của ngon-ngu.ts (#1046 đợt 19); {thon} điền chữ thôn/TDP theo cấp ở MucTo
export const LOC: { ma: LocTo; khoa: KhoaChu }[] = [
  { ma: 'tat_ca', khoa: 'qtto.loc_tat_ca' },
  { ma: 'chua_gan', khoa: 'qtto.loc_chua_gan' },
  { ma: 'chung', khoa: 'qtto.loc_chung' },
  { ma: 'chua_doc', khoa: 'qtto.loc_chua_doc' },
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
      if (a > b || b - a > SO_TO_MOI_DAI_TOI_DA) loi.push(phan)
      else for (let i = a; i <= b; i++) to.push(String(i))
    } else if (/^[0-9A-Za-z]+$/.test(phan)) to.push(/^\d+$/.test(phan) ? String(Number(phan)) : phan)
    else loi.push(phan)
  }
  return { to: [...new Set(to)], loi }
}

/** Danh sách tờ → chuỗi gọn để hiện trong bảng: số liền nhau gộp thành dãy ("232, 234-236, 240" — như config.chuoi_day_to của máy chủ);
 *  tờ không phải số giữ nguyên, xếp sau. */
export function chuoiDayTo(ds: string[]): string {
  const so = [...new Set(ds.filter(t => /^\d+$/.test(t)).map(Number))].sort((x, y) => x - y)
  const khac = [...new Set(ds.filter(t => !/^\d+$/.test(t)))]
  const out: string[] = []
  for (let i = 0; i < so.length; i++) {
    let j = i
    while (j + 1 < so.length && so[j + 1] === so[j]! + 1) j++
    out.push(j === i ? String(so[i]) : `${so[i]}-${so[j]}`)
    i = j
  }
  return [...out, ...khac].join(', ')
}

/** Bảng sau khi gán `thon` cho các tờ `to` (hộp Gán thôn của một tờ, hộp Thêm tờ): tờ đã có thì thay danh sách thôn, tờ chưa có thì
 *  thêm dòng; giữ bảng xếp theo số tờ. */
export function ganThon(ds: DongTo[], to: string[], thon: string[]): DongTo[] {
  const can = new Set(to)
  const da = new Set(ds.map(d => d.to))
  return [...ds.map(d => (can.has(d.to) ? { ...d, thon: [...thon] } : d)),
    ...to.filter(t => !da.has(t)).map(t => ({ to: t, thon: [...thon], bo: [], tu: [] }))].sort((x, y) => soSanh(x.to, y.to))
}

/** Thân gửi PUT /to: chỉ các tờ có thôn (tờ không còn thôn nào thì không gửi — máy chủ ghi lại toàn bộ theo bảng). */
export function thanGuiTo(ds: DongTo[]) {
  return { dong: ds.filter(d => d.thon.length).map(d => ({ to: d.to, thon: d.thon })) }
}
