// Nền khả năng truy cập (28/11/2026 — kế hoạch cải thiện UX-3, UX-7): chữ phụ đủ tương phản trên các nền nó nằm trên, không chữ dưới
// 12 px ngoài nhãn vẽ trên bản đồ, ô nhập của lớp phủ bản đồ có tên đọc, chỉ trang điện thoại bật viewport-fit=cover.
/// <reference types="node" />
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { beforeEach, describe, expect, it } from 'vitest'
import { taoBanDo, type DuLieuTo } from '../src/components/chung/ban-do/ban-do-leaflet'
import { batPhuVungAnToan } from '../src/components/chup/chup'

// Đọc thẳng từ đĩa (Vitest chạy ở ui/web): Vitest thay nội dung file .css bằng chuỗi rỗng, kể cả khi nhập kèm ?raw
const doc = (duongDan: string) => readFileSync(join(process.cwd(), duongDan), 'utf8')
const mainCss = doc('src/assets/main.css')
const banDoCss = doc('src/components/chung/ban-do/ban-do.css')
const indexHtml = doc('index.html')

// Tỉ lệ tương phản WCAG 2 giữa hai màu #rrggbb
const kenh = (v: number) => { const s = v / 255; return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4 }
const doSang = (m: string) => {
  const [r, g, b] = [1, 3, 5].map(i => kenh(parseInt(m.slice(i, i + 2), 16))) as [number, number, number]
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
const tuongPhan = (a: string, b: string) => {
  const [sang, toi] = [doSang(a), doSang(b)].sort((x, y) => y - x) as [number, number]
  return (sang + 0.05) / (toi + 0.05)
}
const bien = (ten: string) => {
  const m = new RegExp(`--${ten}:\\s*(#[0-9a-fA-F]{6})\\b`).exec(mainCss)
  if (!m) throw new Error(`main.css không có biến ${ten} dạng #rrggbb`)
  return m[1]!
}

describe('khả năng truy cập: tương phản chữ phụ', () => {
  it('hàm tính đúng hai mốc đã biết', () => {
    expect(tuongPhan('#000000', '#ffffff')).toBeCloseTo(21, 5)
    expect(tuongPhan('#767676', '#ffffff')).toBeCloseTo(4.54, 2)
  })

  // nền mà chữ phụ thật sự nằm trên: trang, nền phụ (cột STT, ô khóa), thanh bên, mục đang rê chuột / dòng đang chọn
  it.each(['gtdd-nen', 'gtdd-nen-phu', 'gtdd-thanh-ben', 'gtdd-muc-re'])('chữ phụ trên %s ≥ 4,5 : 1', nen => {
    expect(tuongPhan(bien('gtdd-chu-phu'), bien(nen))).toBeGreaterThanOrEqual(4.5)
  })

  it('chữ phụ của Nuxt UI: muted theo biến chung, dimmed ≥ 4,5 : 1 trên nền trắng', () => {
    expect(mainCss).toMatch(/--ui-text-muted:\s*var\(--gtdd-chu-phu\)/)
    expect(tuongPhan(bien('gtdd-chu-mo'), bien('gtdd-nen'))).toBeGreaterThanOrEqual(4.5)
  })
})

describe('khả năng truy cập: cỡ chữ', () => {
  // chữ vẽ trên bản đồ (số thửa, tên chủ, nhãn tờ — DOM lẫn canvas) theo mức phóng của bản đồ, không theo cỡ chữ giao diện
  const GIU_RIENG: string[] = [] // ban-do.css + ban-do-leaflet.ts đã token hoá (#1049 đợt 24 + 30), giá trị khoá ở ui-token.test.ts

  it('không chữ dưới 12 px ngoài nhãn vẽ trên bản đồ', () => {
    const tep = (readdirSync(join(process.cwd(), 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const CO = /font-size:\s*(\d+(?:\.\d+)?)px|font:\s*[^;}'"]*?(\d+(?:\.\d+)?)px|\.font\s*=\s*['"][^'"]*?(\d+(?:\.\d+)?)px|text-\[(\d+(?:\.\d+)?)px\]/g
    const nho = tep.filter(f => [...doc(`src/${f}`).matchAll(CO)].some(m => Number(m[1] ?? m[2] ?? m[3] ?? m[4]) < 12)).sort()
    expect(nho).toEqual(GIU_RIENG)
  })
})

describe('khả năng truy cập: lớp phủ bản đồ', () => {
  beforeEach(() => localStorage.setItem('gtdd_ban_do', JSON.stringify({ nen: 'Không nền' })))

  it('mọi ô nhập / ô chọn dựng tay có tên đọc (aria-label hoặc nằm trong <label>)', () => {
    const el = document.createElement('div')
    document.body.appendChild(el)
    const bd = taoBanDo(el, { chonThua: () => {}, doiTo: () => {}, full: () => {}, timChu: async () => ({ co_buoc_1: true, loi: '', tong: 0, ds: [] }),
      moThua: () => {}, moIn: () => {} })
    const to: DuLieuTo = { to: '73', dia_ban: 't/p', khung: null, tam: [21.27, 106.1], mau_trang_thai: {}, ds_to: ['73'],
      bo: { chinh: { ma: 'a', ten: 'A', mau: '#000000' }, phu: { ma: 'b', ten: 'B', mau: '#e53935' } },
      chinh: { type: 'FeatureCollection', features: [] }, phu: { type: 'FeatureCollection', features: [] } }
    try {
      bd.datDuLieu(to)
      const o = [...el.querySelectorAll<HTMLElement>('input, select, textarea')]
      expect(o.length).toBeGreaterThanOrEqual(5)                       // ô tìm, ô màu, các ô đánh dấu
      expect(o.filter(e => !e.getAttribute('aria-label') && !e.closest('label')).map(e => e.className)).toEqual([])
      expect(el.querySelector('.bdk-tim')!.getAttribute('aria-label')).toBe('Tìm thửa')
    } finally {
      bd.huy()
      el.remove()
    }
  })
})

describe('trang điện thoại: vùng an toàn', () => {
  // viewport-fit=cover chỉ bật lúc trang Chụp mở: các trang thường (bố cục máy tính) để trình duyệt tự chừa vùng tai thỏ
  it('thẻ viewport của index.html không có viewport-fit; trang Chụp bật lúc mở, gỡ thì trả về giá trị cũ', () => {
    const cu = /<meta name="viewport" content="([^"]*)"/.exec(indexHtml)?.[1] ?? ''
    expect(cu).toContain('width=device-width')
    expect(cu).not.toContain('viewport-fit')
    const the = document.createElement('meta')
    the.setAttribute('name', 'viewport')
    the.setAttribute('content', cu)
    document.head.appendChild(the)
    try {
      const bo = batPhuVungAnToan()
      expect(the.getAttribute('content')).toBe(`${cu}, viewport-fit=cover`)
      batPhuVungAnToan()()                                             // bật lần hai (đã có rồi): không thêm, không gỡ của lần đầu
      expect(the.getAttribute('content')).toBe(`${cu}, viewport-fit=cover`)
      bo()
      expect(the.getAttribute('content')).toBe(cu)
    } finally {
      the.remove()
    }
    expect(() => batPhuVungAnToan()()).not.toThrow()                   // trang không có thẻ viewport: không làm gì
  })
})

describe('khả năng truy cập: forced-colors (Windows High Contrast)', () => {
  it('tiêu điểm + vùng chọn + mục đang chọn dùng màu hệ thống, ảnh/canvas giữ màu thật (#1047)', () => {
    const khoi = /@media \(forced-colors: active\) \{([\s\S]*?)\n\}/.exec(mainCss)?.[1] ?? ''
    expect(khoi).toContain('outline-color: Highlight')
    expect(khoi).toContain('background: Highlight')
    expect(khoi).toContain('color: HighlightText')
    expect(khoi).toContain('[aria-selected="true"]')
    expect(khoi).toContain('forced-color-adjust: none')
  })

  it('điều khiển gốc + con trỏ nhập chữ theo token chính sáng/tối, không xanh mặc định (#1047)', () => {
    const khoi = /html, body \{([\s\S]*?)\n\}/.exec(mainCss)?.[1] ?? ''
    expect(khoi).toContain('accent-color: var(--gtdd-chinh)')
    expect(khoi).toContain('caret-color: var(--gtdd-chinh)')
  })

  it('vệt chạm màn cảm ứng theo token nền bật sáng/tối, link bản đồ không giữ vệt xanh Leaflet (#1047)', () => {
    const khoi = /html, body \{([\s\S]*?)\n\}/.exec(mainCss)?.[1] ?? ''
    expect(khoi).toContain('-webkit-tap-highlight-color: var(--gtdd-nen-bat);')
    expect(banDoCss).toContain('.gtdd-ban-do a { -webkit-tap-highlight-color: var(--gtdd-nen-bat); }')
  })
})
