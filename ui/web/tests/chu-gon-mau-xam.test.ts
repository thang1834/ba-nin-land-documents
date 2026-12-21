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
  // LogView từng giữ #64748b/#94a3b8 riêng; #1049/#1047 đã chuyển sang token --gtdd-log-* ở main.css nên bỏ khỏi danh sách.
  // ImageViewer từng giữ #9ca3af riêng; #1049 đã chuyển sang token --gtdd-anh-chu-trong ở main.css nên bỏ khỏi danh sách.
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
    // chữ giữa các thẻ: bỏ thẻ theo kiểu có tính chuỗi thuộc tính ("…=>…" hay ">" trong giá trị không làm vỡ), rồi tách theo chỗ thẻ
    const TAG = /<\/?[A-Za-z][\w.:-]*(?:"[^"]*"|'[^']*'|[^>"'])*>/g
    for (const x of t.replace(TAG, '\u0001').split('\u0001')) ra.push(x)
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
    // thuộc tính chứa => hay > không làm mất chữ đứng sau thẻ
    expect(doanChu(`<template><UButton @click="() => xong()" :x="a > b">${'Một câu rất dài '.repeat(8)}</UButton></template>`).map(s => s.length > GIOI_HAN)).toEqual([true])
  })
})

describe('câu ghép từ biểu thức không dài quá 100 ký tự', () => {
  // UX-10 (29/11/2026): ca độ dài ở trên chỉ quét chữ tĩnh; ca này quét chuỗi mẫu `…${x}…` và chuỗi nối bằng `+` trong script và trong biểu
  // thức của template, đếm phần chữ cố định (mọi nhánh của biểu thức; &quot; tính một ký tự). Độ dài thật còn cộng dữ liệu nên câu cố định
  // phải ngắn hơn nhiều giới hạn; giải thích dài sang trang Hỏi đáp.
  const GIOI_HAN = 100
  /** Câu ghép dài được giữ: khóa = tệp, giá trị = [mở đầu câu, lý do]. Thêm chỗ mới phải kèm lý do. */
  const GIU_GHEP: Record<string, [string, string][]> = {
    'components/chung/bang/bang-du-lieu.ts': [
      ['`"${trungHoaOCsv(v).replace(', 'bộ dò hiểu nhầm regex /"/g trong ${…} là mở chuỗi: dòng mã xuất CSV, không phải câu hiển thị'],
    ],
    'components/nhap_don/don-tt.ts': [
      ['`${dau}, đã vào OCR', 'hơn giới hạn 5 ký tự (cả hai nhánh cộng lại); người kiểm chéo #907 yêu cầu giữ "rồi Lưu thay đổi" — nút bấm tiếp'],
    ],
    'components/nhap_don/phieu-ke-thua.ts': [
      ['`Đơn đang có ${cu} — áp dụng', 'câu hỏi trước khi đè thửa (chỉ hiện khi áp phiếu nhiều dòng vào đơn một thửa); người kiểm chéo #907 yêu cầu giữ ý "chọn lại mẫu cũ vẫn còn"'],
    ],
    'components/ra_soat_ocr/bao-cao-tt.ts': [
      ['`${so(t.sua_sau_ban_giao)} hồ sơ đã bàn giao', 'cùng chữ với form Bước 5 trên máy (scripts/5_export_ocr_report.py, rust/crates/buoc_5, docs) — đổi phải đổi cả bốn nơi'],
      ['`Còn ${so(n)} dòng chưa kiểm', 'cùng chữ với form Bước 5 trên máy (scripts/5_export_ocr_report.py, rust/crates/buoc_5, docs) — đổi phải đổi cả bốn nơi'],
    ],
  }

  /** Độ dài chữ cố định của chuỗi bắt đầu ở q[i] (nháy đơn / kép / mẫu, kể cả chuỗi lồng trong ${…}) → [độ dài, vị trí sau, có nội suy]. */
  function doc(q: string, i: number): [number, number, boolean] {
    const c = q[i]!
    let j = i + 1, n = 0, noiSuy = false
    while (j < q.length) {
      const ch = q[j]!
      if (ch === '\\') { j += 2; n++; continue }
      if (ch === c) return [n, j + 1, noiSuy]
      if (c === '`' && ch === '$' && q[j + 1] === '{') {
        noiSuy = true; j += 2
        let sau = 1
        while (j < q.length && sau) {
          const k = q[j]!
          if (k === "'" || k === '"' || k === '`') { const [a, b] = doc(q, j); n += a; j = b; continue }
          if (k === '{') sau++
          else if (k === '}') sau--
          j++
        }
        continue
      }
      if (ch === '\n' && c !== '`') return [n, j, noiSuy]
      if (ch === '&' && q.startsWith('&quot;', j)) { n++; j += 6; continue }
      n++; j++
    }
    return [n, j, noiSuy]
  }
  const NOI = /^\s*\+\s*(?:[\w$.?![\]]+(?:\([^()]*\))?(?:\.[\w$]+(?:\([^()]*\))?)*\s*\+\s*)?(?=['"`])/

  /** Thay chú thích (// và /* *\/) bằng khoảng trắng, giữ nguyên chuỗi chứa `//` hay `/*` (https://…, "a // b"). Chuỗi mẫu lồng ${…} coi như một khối. */
  function boChuThich(ma: string): string {
    let ra = ''
    for (let i = 0; i < ma.length;) {
      const c = ma[i]!
      if (c === "'" || c === '"' || c === '`') {
        const j = doc(ma, i)[1]
        ra += ma.slice(i, j); i = j
      } else if (c === '/' && ma[i + 1] === '/') {
        const j = ma.indexOf('\n', i)
        const het = j < 0 ? ma.length : j
        ra += ' '.repeat(het - i); i = het
      } else if (c === '/' && ma[i + 1] === '*') {
        const j = ma.indexOf('*/', i + 2)
        const het = j < 0 ? ma.length : j + 2
        ra += ma.slice(i, het).replace(/[^\n]/g, ' '); i = het
      } else { ra += c; i++ }
    }
    return ra
  }

  /** Mọi câu ghép (chuỗi mẫu có ${…} hay chuỗi nối bằng +) trong một đoạn mã: [chữ cố định, mở đầu câu]. */
  function cauGhep(ma: string): [number, string][] {
    const q = boChuThich(ma)
    const ra: [number, string][] = []
    for (let i = 0; i < q.length;) {
      if (!"'\"`".includes(q[i]!)) { i++; continue }
      const tu = i
      let [n, j, ghep] = doc(q, i)
      for (let m = NOI.exec(q.slice(j)); m; m = NOI.exec(q.slice(j))) {
        if (/[\w$]/.test(m[0].replace(/^\s*\+\s*/, ''))) ghep = true                       // nối với biến / biểu thức; nối chuỗi tĩnh với chuỗi tĩnh thì không
        const [a, b] = doc(q, j + m[0].length)
        n += a; j = b
      }
      if (ghep && /[à-ỹ]/i.test(q.slice(tu, j)) && q[tu + 1] !== '<') ra.push([n, q.slice(tu, tu + 50).replace(/\s+/g, ' ')])
      i = Math.max(j, tu + 1)
    }
    return ra
  }

  /** Câu ghép dài của một tệp .vue (script + biểu thức trong template) hay .ts. */
  function dai(ten: string, nguon: string): string[] {
    const doan: string[] = []
    if (ten.endsWith('.vue')) {
      for (const m of nguon.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/g)) doan.push(m[1]!)
      const t = /<template>([\s\S]*)<\/template>/.exec(nguon)?.[1]?.replace(/<!--[\s\S]*?-->/g, '') ?? ''
      for (const m of t.matchAll(/\s:[\w-]+="([^"]*)"|\{\{([\s\S]*?)\}\}/g)) doan.push(m[1] ?? m[2] ?? '')
    } else doan.push(nguon)
    const giu = (GIU_GHEP[ten] ?? []).map(([dau]) => dau.slice(0, 50))
    return doan.flatMap(d => cauGhep(d)).filter(([n, dau]) => n > GIOI_HAN && !giu.some(g => dau.startsWith(g))).map(([n, dau]) => `${ten} (${n}): ${dau}…`)
  }

  /** Chuỗi TĨNH (kể cả nối bằng + chuỗi tĩnh) dài hơn giới hạn, đứng ngay sau thongBao( / title: / description: / mo_ta: — phần chữ người dùng
   *  đọc thẳng ở script. Giới hạn còn lại: hằng đặt tên rồi mới dùng (const HELP_… = '…'), chuỗi trong mảng / đối tượng khác khóa này, và
   *  `title=` / `description=` trong template (ca "chữ hiển thị tĩnh" ở trên lo phần template) không bị quét. */
  const SAU_TU_KHOA = /\b(?:thongBao\(\s*|(?:title|description|mo_ta)\s*:\s*)(?=['"`])/g
  function cauTinhDai(ma: string): [number, string][] {
    const q = boChuThich(ma)
    const ra: [number, string][] = []
    for (const k of q.matchAll(SAU_TU_KHOA)) {
      const tu = k.index! + k[0].length
      let [n, j, noiSuy] = doc(q, tu)
      for (let m = NOI.exec(q.slice(j)); m; m = NOI.exec(q.slice(j))) { const [a, b, s2] = doc(q, j + m[0].length); n += a; j = b; noiSuy = noiSuy || s2 }
      if (n > GIOI_HAN && /[à-ỹ]/i.test(q.slice(tu, j)) && q[tu + 1] !== '<') ra.push([n, q.slice(tu, tu + 50).replace(/\s+/g, ' ')])
    }
    return ra
  }
  /** Chuỗi tĩnh dài được giữ: khóa = tệp, giá trị = [mở đầu chuỗi, lý do]. */
  const GIU_TINH: Record<string, [string, string][]> = {}

  it('không chuỗi tĩnh dài hơn 100 ký tự ở thongBao( / title / description / mo_ta trong script và .ts (trừ danh sách giữ riêng)', () => {
    const vi_pham = tep(GOC, /\.(vue|ts)$/).flatMap(d => {
      const ten = tuongDoi(d), nguon = readFileSync(d, 'utf8')
      const ma = ten.endsWith('.vue') ? [...nguon.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/g)].map(x => x[1]!).join('\n') : nguon
      const giu = (GIU_TINH[ten] ?? []).map(([dau]) => dau)
      return cauTinhDai(ma).filter(([, dau]) => !giu.some(g => dau.startsWith(g))).map(([n, dau]) => `${ten} (${n}): ${dau}…`)
    })
    expect(vi_pham).toEqual([])
  })

  it('bộ dò chuỗi tĩnh dài thấy thongBao( / title: dài kể cả nối bằng +, bỏ qua chuỗi ngắn và chú thích; chuỗi chứa // không bị cắt', () => {
    const dai1 = 'một câu khá dài '.repeat(7)
    expect(cauTinhDai("thongBao('" + dai1 + "', 'info')").length).toBe(1)
    expect(cauTinhDai("const a = { title: '" + dai1.slice(0, 50) + "' + '" + dai1.slice(0, 60) + "' }").length).toBe(1)
    expect(cauTinhDai("thongBao('Đã lưu', 'success')")).toEqual([])
    expect(cauTinhDai("// thongBao('" + dai1 + "')")).toEqual([])
    expect(cauTinhDai("thongBao('mở https://x.vn/a // " + dai1 + "')").length).toBe(1)               // `//` trong chuỗi không cắt chuỗi
    const bo = boChuThich("const a = 'https://x // y' // chú thích\nconst b = 1 /* c */")
    expect(bo).toContain("'https://x // y'")
    expect(bo).not.toMatch(/chú thích|\/\* c/)
  })

  it('không câu ghép nào có chữ cố định dài hơn 100 ký tự (trừ danh sách giữ riêng)', () => {
    const vi_pham = tep(GOC, /\.(vue|ts)$/).flatMap(d => dai(tuongDoi(d), readFileSync(d, 'utf8')))
    expect(vi_pham).toEqual([])
  })

  it('mỗi chỗ giữ riêng đều có lý do và câu đó còn dài thật', () => {
    for (const [ten, ds] of Object.entries(GIU_GHEP)) {
      const ma = readFileSync(join(GOC, ten), 'utf8')
      for (const [dau, lyDo] of ds) {
        expect(lyDo.length, dau).toBeGreaterThan(10)
        expect(cauGhep(ma).some(([n, d]) => n > GIOI_HAN && d.startsWith(dau.slice(0, 50))), `${ten}: ${dau} không còn dài — bỏ khỏi danh sách`).toBe(true)
      }
    }
  })

  it('bộ dò thấy câu mẫu / câu nối dài; bỏ qua câu ngắn, chuỗi không có chữ Việt, chuỗi tĩnh và chú thích', () => {
    const dai1 = 'một câu khá dài '.repeat(7)
    expect(cauGhep('const a = `' + dai1 + '${x}`').map(([n]) => n > GIOI_HAN)).toEqual([true])
    expect(cauGhep("const a = '" + dai1 + "' + x + ' tiếp'").map(([n]) => n > GIOI_HAN)).toEqual([true])
    expect(cauGhep('const a = c ? `ngắn ${x}` : `' + dai1 + '`').map(([n]) => n > GIOI_HAN)).toEqual([false])   // nhánh dài là chuỗi tĩnh: ca độ dài ở trên lo
    expect(cauGhep('const a = `Đã xóa ${n} dòng`').map(([n]) => n)).toEqual([12])
    expect(cauGhep('const a = `' + 'abc '.repeat(40) + '${x}`')).toEqual([])                                 // không có chữ Việt (selector, CSS…)
    expect(cauGhep("const a = '" + dai1 + "'")).toEqual([])
    expect(cauGhep('// `' + dai1 + '${x}` trong chú thích')).toEqual([])
  })
})
