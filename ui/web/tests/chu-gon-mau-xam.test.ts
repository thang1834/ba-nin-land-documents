// Giao diện gọn, màu chữ phụ dùng chung (UX-3, UX-10; người dùng chốt 13/11 và 28/11/2026):
//  - không viết cứng mã màu xám cho chữ trong src/ (.vue + assets/*.css + ban-do.css) — dùng var(--gtdd-chu-phu), var(--gtdd-bieu-tuong),
//    var(--ui-text-muted), var(--ui-text-dimmed) hay lớp text-muted / text-dimmed / text-toned của chủ đề Nuxt UI;
//  - đoạn chữ hiển thị tĩnh trong <template> không dài quá 100 ký tự (phần giải thích dài sang trang Hỏi đáp).
// Câu ghép từ biểu thức (`${…}`, toán tử ba ngôi) không thuộc phạm vi ca độ dài vì độ dài thật phụ thuộc dữ liệu.
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { describe, expect, it } from 'vitest'

const GOC = join(__dirname, '..', 'src')

function tep(thu: string, duoi: RegExp): string[] {
  return readdirSync(thu).flatMap(ten => {
    const duong = join(thu, ten)
    if (statSync(duong).isDirectory()) return tep(duong, duoi)
    return duoi.test(ten) ? [duong] : []
  })
}
const tuongDoi = (d: string) => relative(GOC, d).replaceAll('\\', '/')

/** Chỗ được giữ màu xám riêng: khóa = tệp, giá trị = [chuỗi màu được giữ, lý do]. Thêm chỗ mới phải kèm lý do. */
const GIU_MAU: Record<string, [string[], string]> = {
  'assets/main.css': [['#64748b', '#94a3b8'], 'khung log .gtdd-log nền tối #0f172a: chữ xám nhạt riêng, không theo chủ đề sáng'],
  'components/chung/LogView.vue': [['#64748b', '#94a3b8'], 'cùng khung log nền tối'],
  'components/chung/ImageViewer.vue': [['#9ca3af'], 'trình xem ảnh nền #111 / thanh công cụ tối: chữ trạng thái trống và nút trên nền tối'],
}

/** Màu xám: hex ba hoặc sáu chữ số, các kênh lệch nhau ≤ 40 (xám trung tính hoặc xám pha xanh kiểu slate), sáng trong khoảng #40–#d0. */
function laXam(hex: string): boolean {
  const h = hex.length === 3 ? [...hex].map(c => c + c).join('') : hex
  const k = [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16))
  return Math.max(...k) - Math.min(...k) <= 40 && Math.min(...k) >= 0x40 && Math.max(...k) <= 0xd0
}

function xamCung(noiDung: string, giu: string[]): string[] {
  const loi: string[] = []
  // thuộc tính color (không phải background-color / border-color…) viết hex
  for (const m of noiDung.matchAll(/(?<![-\w])color\s*:\s*#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b/g)) {
    if (laXam(m[1].toLowerCase()) && !giu.includes('#' + m[1].toLowerCase())) loi.push(m[0])
  }
  // lớp Tailwind màu xám cho chữ
  for (const m of noiDung.matchAll(/\btext-(?:gray|slate|zinc|stone|neutral)-(?:[3-7]00)\b/g)) loi.push(m[0])
  // giá trị tùy ý kiểu text-[#6b7280]
  for (const m of noiDung.matchAll(/\btext-\[#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\]/g)) {
    if (laXam(m[1].toLowerCase())) loi.push(m[0])
  }
  return loi
}

describe('màu chữ xám dùng chung của chủ đề', () => {
  const dsTep = tep(GOC, /\.(vue|css)$/)

  it('quét được cả .vue và .css', () => {
    expect(dsTep.some(d => d.endsWith('.vue'))).toBe(true)
    expect(dsTep.some(d => d.endsWith('.css'))).toBe(true)
  })

  it('không còn mã màu xám viết cứng cho chữ ngoài các khung nền tối đã liệt kê', () => {
    const vi_pham: string[] = []
    for (const d of dsTep) {
      const ten = tuongDoi(d)
      for (const x of xamCung(readFileSync(d, 'utf8'), GIU_MAU[ten]?.[0] ?? [])) vi_pham.push(`${ten}: ${x}`)
    }
    expect(vi_pham).toEqual([])
  })

  it('bộ dò bắt được màu xám viết cứng và không bắt nhầm màu khác', () => {
    expect(xamCung('a { color: #6b7280; }', [])).toEqual(['color: #6b7280'])
    expect(xamCung('a { color: #666; }', [])).toEqual(['color: #666'])
    expect(xamCung('<i class="text-gray-500 text-slate-400">', [])).toEqual(['text-gray-500', 'text-slate-400'])
    expect(xamCung('a { color: #b71c1c; background-color: #6b7280; border-color: #888; color: var(--gtdd-chu-phu); color: #222; }', [])).toEqual([])
    expect(xamCung('a { color: #64748b; }', ['#64748b'])).toEqual([])
  })

  it('mỗi chỗ giữ riêng đều có lý do và còn thật sự dùng màu đó', () => {
    for (const [ten, [mau, lyDo]] of Object.entries(GIU_MAU)) {
      const nd = readFileSync(join(GOC, ten), 'utf8').toLowerCase()
      expect(lyDo.length, ten).toBeGreaterThan(10)
      for (const m of mau) expect(nd.includes(m), `${ten} không còn dùng ${m} — bỏ khỏi danh sách`).toBe(true)
    }
  })
})

describe('chữ hiển thị tĩnh không dài quá 100 ký tự', () => {
  const GIOI_HAN = 100
  /** Đoạn dài được giữ: khóa = tệp, giá trị = [mở đầu đoạn, lý do]. Thêm chỗ mới phải kèm lý do. */
  const GIU_DAI: Record<string, [string, string][]> = {}

  /** Chữ nằm giữa thẻ trong <template> (bỏ {{ … }}, gộp khoảng trắng) và giá trị thuộc tính chữ viết thẳng (không có dấu hai chấm đầu). */
  function doanChu(vue: string): string[] {
    const m = vue.match(/<template>([\s\S]*)<\/template>/)
    if (!m) return []
    const t = m[1].replace(/<!--[\s\S]*?-->/g, '')
    const ra: string[] = []
    for (const x of t.matchAll(/>([^<>]*)</g)) ra.push(x[1])
    for (const x of t.matchAll(/\s(?:title|description|placeholder|label|aria-label|text)="([^"]*)"/g)) ra.push(x[1])
    return ra.map(s => s.replace(/\{\{[\s\S]*?\}\}/g, 'X').replace(/\s+/g, ' ').trim()).filter(s => /[à-ỹ]/i.test(s))
  }

  it('không đoạn nào dài hơn 100 ký tự (trừ danh sách giữ riêng)', () => {
    const vi_pham: string[] = []
    for (const d of tep(GOC, /\.vue$/)) {
      const ten = tuongDoi(d)
      const giu = (GIU_DAI[ten] ?? []).map(([dau]) => dau)
      for (const s of doanChu(readFileSync(d, 'utf8'))) {
        if (s.length > GIOI_HAN && !giu.some(dau => s.startsWith(dau))) vi_pham.push(`${ten} (${s.length}): ${s.slice(0, 70)}…`)
      }
    }
    expect(vi_pham).toEqual([])
  })

  it('bộ dò thấy đoạn dài và bỏ qua câu ghép từ biểu thức', () => {
    const dai = 'Một câu rất dài '.repeat(8)
    expect(doanChu(`<template><p>${dai}</p></template>`).map(s => s.length > GIOI_HAN)).toEqual([true])
    expect(doanChu(`<template><UAlert description="${dai}" /></template>`).length).toBe(1)
    expect(doanChu(`<template><UAlert :description="\`${dai}\`" /></template>`)).toEqual([])
    expect(doanChu('<template><p>Xóa {{ n }} dòng</p></template>')).toEqual(['Xóa X dòng'])
  })
})
