// Sáng/tối của trang gói trong app (#1047, 28/12/2026): mặc định theo hệ thống, lựa chọn đã lưu ở origin vỏ
// thắng hệ thống, hệ thống đổi thì giao diện đổi theo (khi đang để theo hệ thống), token tối trong main.css
// khớp giá trị bản web. Trước đây vỏ chỉ sáng.
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cheDo, cheDoKeTiep, dangToi, datCheDo, ganCheDo } from '../src/sang-toi'

const mainCss = readFileSync(join(process.cwd(), 'src/main.css'), 'utf8')
const appVue = readFileSync(join(process.cwd(), 'src/App.vue'), 'utf8')
const viteConfig = readFileSync(join(process.cwd(), 'vite.config.ts'), 'utf8')

/** Giả lập prefers-color-scheme của hệ thống, trả hàm bắn sự kiện đổi. */
function heThongToi(toi: boolean) {
  let nghe: ((e: MediaQueryListEvent) => void) | null = null
  vi.stubGlobal('matchMedia', (q: string) => ({
    matches: toi && q.includes('dark'),
    media: q,
    addEventListener: (_: string, f: (e: MediaQueryListEvent) => void) => { nghe = f },
    removeEventListener: () => { nghe = null },
  }))
  return (toiMoi: boolean) => nghe?.({ matches: toiMoi } as MediaQueryListEvent)
}

beforeEach(() => {
  localStorage.clear()
  document.documentElement.classList.remove('dark')
  document.documentElement.removeAttribute('style')
})
afterEach(() => { vi.unstubAllGlobals() })

describe('sáng/tối vỏ desktop (#1047)', () => {
  it('mặc định theo hệ thống: hệ thống tối → lớp .dark, hệ thống sáng → không', () => {
    heThongToi(true)
    expect(ganCheDo()).toBe('he-thong')
    expect(dangToi.value).toBe(true)
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    expect(document.documentElement.style.colorScheme).toBe('dark')
    heThongToi(false)
    ganCheDo()
    expect(dangToi.value).toBe(false)
    expect(document.documentElement.classList.contains('dark')).toBe(false)
    expect(document.documentElement.style.colorScheme).toBe('light')
  })

  it('hệ thống đổi sáng/tối thì giao diện đổi theo khi đang để theo hệ thống', () => {
    const doi = heThongToi(false)
    ganCheDo()
    expect(document.documentElement.classList.contains('dark')).toBe(false)
    doi(true)
    expect(dangToi.value).toBe(true)
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    doi(false)
    expect(document.documentElement.classList.contains('dark')).toBe(false)
  })

  it('lựa chọn đã lưu thắng hệ thống; giá trị lưu lạ → theo hệ thống', () => {
    heThongToi(true)
    localStorage.setItem('gtdd_che_do', 'sang')
    expect(ganCheDo()).toBe('sang')
    expect(dangToi.value).toBe(false)
    expect(document.documentElement.classList.contains('dark')).toBe(false)
    localStorage.setItem('gtdd_che_do', 'toi')
    heThongToi(false)
    expect(ganCheDo()).toBe('toi')
    expect(dangToi.value).toBe(true)
    localStorage.setItem('gtdd_che_do', 'xanh')
    expect(ganCheDo()).toBe('he-thong')
    expect(dangToi.value).toBe(false)
    expect(cheDo.value).toBe('he-thong')
  })

  it('chọn tay áp ngay, lưu lại và thắng hệ thống đổi; nút chuyển quay vòng 3 chế độ', () => {
    const doi = heThongToi(true)
    ganCheDo()
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    datCheDo('sang')
    expect(cheDo.value).toBe('sang')
    expect(localStorage.getItem('gtdd_che_do')).toBe('sang')
    expect(document.documentElement.classList.contains('dark')).toBe(false)
    expect(document.documentElement.style.colorScheme).toBe('light')
    doi(false); doi(true)   // hệ thống đổi không lật lựa chọn tay
    expect(document.documentElement.classList.contains('dark')).toBe(false)
    datCheDo('toi')
    expect(localStorage.getItem('gtdd_che_do')).toBe('toi')
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    datCheDo('he-thong')
    expect(document.documentElement.classList.contains('dark')).toBe(true)   // hệ thống đang tối
    expect(cheDoKeTiep('he-thong')).toBe('sang')
    expect(cheDoKeTiep('sang')).toBe('toi')
    expect(cheDoKeTiep('toi')).toBe('he-thong')
  })

  it('App.vue có nút chuyển sáng/tối ở đầu trang, biểu tượng đóng gói sẵn trong bundle', () => {
    expect(appVue).toContain('data-thu="nut-che-do"')
    expect(appVue).toContain('datCheDo(cheDoKeTiep(cheDo))')
    expect(appVue).toContain(':aria-label="nhanCheDo"')
    for (const icon of ['lucide:monitor', 'lucide:sun', 'lucide:moon']) {
      expect(appVue, icon).toContain(icon)
      expect(viteConfig, icon).toContain(`'${icon}'`)
    }
  })

  it('main.css có khối .dark khai đủ token --ui-* và --gtdd-* mà :root đè, giá trị khớp bản web', () => {
    const khoi = /\.dark\s*\{([\s\S]*?)\n\}/.exec(mainCss)?.[1] ?? ''
    expect(khoi.length).toBeGreaterThan(0)
    for (const bien of ['--ui-primary', '--ui-bg', '--ui-text', '--ui-border', '--ui-success', '--ui-warning',
      '--ui-error', '--ui-info', '--ui-text-muted', '--ui-text-dimmed', '--gtdd-chinh', '--gtdd-nen',
      '--gtdd-nen-trang', '--gtdd-chu', '--gtdd-vien', '--gtdd-chu-phu', '--gtdd-chu-mo',
      '--gtdd-mau-thanh-cong', '--gtdd-mau-canh-bao', '--gtdd-mau-loi', '--gtdd-mau-thong-tin']) {
      expect(khoi, bien).toContain(`${bien}:`)
    }
    expect(khoi).toContain('--gtdd-nen: #212121')
    expect(khoi).toContain('--gtdd-nen-trang: #171717')
    expect(khoi).toContain('--gtdd-chu: #ececec')
    expect(khoi).toContain('--gtdd-mau-loi: #fca5a5')
    expect(mainCss).not.toContain('chỉ giao diện sáng')
    expect(mainCss).toContain('background: var(--gtdd-nen-trang)')
  })
})
