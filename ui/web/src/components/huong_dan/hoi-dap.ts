// Phần tính của tab Hỏi đáp (pages/huong_dan.vue), tách ra để test: lọc câu theo ô tìm (cùng luật với huong_dan.tim_hoi_dap của máy
// chủ), đoạn trích có chữ khớp hiện dưới câu hỏi, mã neo của từng câu cho liên kết `huong_dan#<mã>`.
import { khongDau, viTriKhop } from '../chung/chu'
import { KY_TU_NGU_CANH_HOI_DAP } from '../../gioi-han'

export interface Cau { cau_hoi: string; tra_loi: string }
export interface Nhom { ten: string; cau: Cau[] }

/** Chữ gõ ở ô tìm → các từ đã bỏ dấu, chữ thường. */
export function tuTim(tim: string): string[] {
  return khongDau(tim).split(/\s+/).filter(Boolean)
}

/** Giữ câu có đủ mọi từ `tu` trong câu hỏi hoặc trả lời (không dấu, không phân biệt hoa thường); nhóm hết câu thì bỏ. Trong mỗi nhóm
 *  xếp lại cho câu sát ý lên trước: đủ các từ ngay ở câu hỏi, rồi câu có nguyên cụm gõ (các từ liền nhau), rồi phần còn lại — cùng hạng
 *  thì giữ thứ tự cũ. */
export function locNhom(nhom: Nhom[], tu: string[]): Nhom[] {
  if (!tu.length) return nhom
  const cum = tu.join(' ')
  const hang = (c: Cau) => {
    const hoi = khongDau(c.cau_hoi)
    const ca = hoi + ' ' + khongDau(c.tra_loi)
    if (!tu.every(t => ca.includes(t))) return -1
    return tu.every(t => hoi.includes(t)) ? 0 : ca.includes(cum) ? 1 : 2
  }
  return nhom.map(n => {
    const xep = n.cau.map(c => ({ c, h: hang(c) })).filter(x => x.h >= 0)
    return { ten: n.ten, cau: [0, 1, 2].flatMap(h => xep.filter(x => x.h === h).map(x => x.c)) }
  }).filter(n => n.cau.length)
}

/** Markdown của câu trả lời → chữ trơn một dòng (bỏ dấu đậm / nghiêng / mã, kẻ bảng, đầu dòng danh sách). */
export function chuTron(md: string): string {
  return md.replace(/^[\s|:-]*-{3,}[\s|:-]*$/gm, ' ').replace(/^\s*(?:[-+]|\d+\.|#+)\s+/gm, '').replace(/[*`]+/g, '').replace(/\|/g, ' ')
    .replace(/\s+/g, ' ').trim()
}

/** Đoạn trích của câu trả lời hiện dưới câu hỏi khi đang tìm: quanh chỗ có nguyên cụm gõ, không có thì chỗ gom được nhiều từ gõ nhất
 *  (bằng nhau thì chỗ đầu tiên); không cắt giữa từ; '' khi câu trả lời không có chữ khớp. */
export function trichDoan(traLoi: string, tu: string[], dai = 160): string {
  const chu = chuTron(traLoi)
  // mọi chỗ khớp kèm số thứ tự của từ, xếp theo vị trí; cửa sổ trượt dài `dai` đếm số từ khác nhau có mặt
  const cho = tu.flatMap((t, i) => viTriKhop(chu, [t]).map(k => ({ dau: k[0], cuoi: k[1], tu: i }))).sort((x, y) => x.dau - y.dau)
  if (!cho.length) return ''
  const dem = new Map<number, number>()
  const cum = tu.length > 1 ? viTriKhop(chu, [tu.join(' ')])[0] : undefined          // có nguyên cụm gõ thì lấy luôn chỗ đó
  let tot = cum ? { dau: cum[0], cuoi: cum[1] } : cho[0]
  let nhieu = cum ? tu.length : 0
  for (let i = 0, j = 0; i < cho.length && !cum; i++) {
    for (; j < cho.length && cho[j].cuoi - cho[i].dau <= dai - 40; j++) dem.set(cho[j].tu, (dem.get(cho[j].tu) ?? 0) + 1)
    if (dem.size > nhieu) { nhieu = dem.size; tot = cho[i] }
    const con = (dem.get(cho[i].tu) ?? 1) - 1
    if (con > 0) dem.set(cho[i].tu, con)
    else dem.delete(cho[i].tu)
    if (j <= i) j = i + 1
  }
  let dau = Math.max(0, tot.dau - KY_TU_NGU_CANH_HOI_DAP)
  let cuoi = Math.min(chu.length, Math.max(dau + dai, tot.cuoi))
  if (dau > 0) {                                         // không cắt giữa từ
    const c = chu.indexOf(' ', dau)
    if (c >= 0 && c < tot.dau) dau = c + 1
  }
  if (cuoi < chu.length) {
    const c = chu.lastIndexOf(' ', cuoi)
    if (c > tot.cuoi) cuoi = c
  }
  return (dau > 0 ? '… ' : '') + chu.slice(dau, cuoi) + (cuoi < chu.length ? ' …' : '')
}

/** Mã neo của một câu hỏi (liên kết `huong_dan#<mã>`): chữ thường không dấu, nối bằng gạch. */
export function neoCau(cauHoi: string): string {
  return khongDau(cauHoi).replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '')
}

/** Câu có mã neo `neo` (có hay không dấu # đầu đều được). */
export function timTheoNeo(nhom: Nhom[], neo: string): Cau | null {
  const ma = neo.replace(/^#/, '')
  if (!ma) return null
  for (const n of nhom) for (const c of n.cau) if (neoCau(c.cau_hoi) === ma) return c
  return null
}
