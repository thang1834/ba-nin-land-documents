// Chip trạng thái ở sáng/tối (#1047): nền chip là màu nghiệp vụ (trạng thái thửa, màu bộ bản đồ) giữ
// nguyên ý nghĩa ở cả hai chế độ — chỉ chữ đổi đen/trắng theo độ sáng nền (chuTrenMau). UBadge subtle
// (nền màu/10 + chữ cùng màu) và solid của Nuxt UI, chip "Đơn:", chip cột ẩn cũng phải đạt WCAG AA
// 4,5 : 1 ở cả sáng lẫn tối. Bảng màu biểu đồ phân loại giữ nguyên, khóa mức tối thiểu 3 : 1 trên nền tối.
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { chuTrenMau } from '../src/components/chung/mau-chip'

const doc = (...phan: string[]) => readFileSync(join(__dirname, '..', ...phan), 'utf8')
const mainCss = doc('src', 'assets', 'main.css')
const theThua = doc('src', 'components', 'chung', 'TheThua.vue')
const banDo = doc('src', 'components', 'chung', 'ban-do', 'ban-do-leaflet.ts')
const bieuDo = doc('src', 'mau-du-lieu.ts') // BANG_MAU_BIEU_DO gom về mau-du-lieu.ts ở token đợt 43 (#1049)

const kenh = (v: number) => { const s = v / 255; return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4 }
const doSang = (m: string) => {
  const [r, g, b] = [1, 3, 5].map(i => kenh(parseInt(m.slice(i, i + 2), 16))) as [number, number, number]
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
const tuongPhan = (a: string, b: string) => {
  const [sang, toi] = [doSang(a), doSang(b)].sort((x, y) => y - x) as [number, number]
  return (sang + 0.05) / (toi + 0.05)
}
/** Trộn màu fg với nền bg theo tỉ lệ alpha (nền subtle màu/10 của Nuxt UI). */
const tron = (fg: string, bg: string, alpha: number) => '#' + [1, 3, 5].map(i =>
  Math.round(alpha * parseInt(fg.slice(i, i + 2), 16) + (1 - alpha) * parseInt(bg.slice(i, i + 2), 16))
    .toString(16).padStart(2, '0')).join('')

const khoiSang = /:root\s*\{([\s\S]*?)\n\}/.exec(mainCss)![1]!
const khoiToi = /\.dark\s*\{([\s\S]*?)\n\}/.exec(mainCss)![1]!
const bien = (khoi: string, ten: string) => new RegExp(`--${ten}:\\s*(#[0-9a-fA-F]{6})\\b`).exec(khoi)![1]!

describe('chip trạng thái thửa / bộ bản đồ (#1047)', () => {
  // ui/core/ban_do.py TRANG_THAI + scripts/config.py BAN_DO_BO_MAU (màu bộ người dùng tự chọn #rrggbb
  // cũng qua cùng hàm nên mọi nền đều được bảo đảm, không chỉ các màu liệt kê ở đây)
  const NEN: Record<string, string> = {
    'Đã xác minh': '#2962ff', 'Có chủ': '#00c853', 'Chưa có chủ': '#ff9100', 'Đất UBND': '#aa00ff',
    'Cần rà soát': '#e91e63', 'Khác': '#8d6e63', 'Không có trong danh sách phân loại': '#9e9e9e',
    'TDP khác': '#cfd8dc',
    'bộ 1': '#e53935', 'bộ 2': '#1e88e5', 'bộ 3': '#43a047', 'bộ 4': '#fb8c00', 'bộ 5': '#8e24aa',
  }
  const CHU: Record<string, string> = { 'var(--gtdd-den)': '#000000', 'var(--gtdd-chu-tren-mau)': '#ffffff' }

  it.each(Object.entries(NEN))('chữ trên nền %s (%s) đạt AA, nền giữ nguyên', (_ten, nen) => {
    const chu = CHU[chuTrenMau(nen)]!
    expect(chu).toBeDefined()
    expect(tuongPhan(chu, nen)).toBeGreaterThanOrEqual(4.5)
  })

  it('nền sáng lấy chữ đen, nền đậm lấy chữ trắng; màu lạ giữ chữ trắng cũ', () => {
    expect(chuTrenMau('#00c853')).toBe('var(--gtdd-den)')          // xanh lá Có chủ: trắng cũ chỉ 2,24 : 1
    expect(chuTrenMau('#cfd8dc')).toBe('var(--gtdd-den)')          // xám nhạt TDP khác: trắng cũ chỉ 1,45 : 1
    expect(chuTrenMau('#2962ff')).toBe('var(--gtdd-chu-tren-mau)') // xanh dương Đã xác minh: trắng 4,90 : 1
    expect(chuTrenMau('#fff')).toBe('var(--gtdd-den)')
    expect(chuTrenMau('')).toBe('var(--gtdd-chu-tren-mau)')
    expect(chuTrenMau('khong-phai-mau')).toBe('var(--gtdd-chu-tren-mau)')
  })

  it('thẻ thửa và chú giải bản đồ đều chọn chữ theo nền chip', () => {
    expect(theThua).toContain('color: chuTrenMau(p.mau)')
    expect(theThua).toContain('color: chuTrenMau(bo.phu.mau)')
    expect(banDo).toContain('s.style.color = chuTrenMau(MAU[tt]!)')
  })
})

describe('chip UBadge / Đơn / cột ẩn ở sáng và tối (#1047)', () => {
  it.each(['gtdd-mau-thanh-cong', 'gtdd-mau-canh-bao', 'gtdd-mau-loi', 'gtdd-mau-thong-tin'])(
    '%s: subtle (chữ trên nền màu/10) đạt AA trên nền trang + nền phụ, cả sáng lẫn tối', mau => {
      for (const [khoi, nenTrang, nenPhu] of [[khoiSang, '#ffffff', '#f4f4f4'], [khoiToi, '#212121', '#2a2a2a']] as const) {
        const c = bien(khoi, mau)
        expect(tuongPhan(c, tron(c, nenTrang, 0.1)), `${mau} subtle trên ${nenTrang}`).toBeGreaterThanOrEqual(4.5)
        expect(tuongPhan(c, tron(c, nenPhu, 0.1)), `${mau} subtle trên ${nenPhu}`).toBeGreaterThanOrEqual(4.5)
      }
      // solid sáng: chữ trắng trên màu; bản tối màu sáng hơn nên chữ trên nền trang tối cũng đạt AA
      expect(tuongPhan('#ffffff', bien(khoiSang, mau)), `${mau} solid sáng`).toBeGreaterThanOrEqual(4.5)
      expect(tuongPhan(bien(khoiToi, mau), '#212121'), `${mau} tối trên nền trang`).toBeGreaterThanOrEqual(4.5)
    })

  it('chip "Đơn:" (chữ trắng) và chip cột ẩn đạt AA ở cả hai chế độ', () => {
    expect(tuongPhan('#ffffff', bien(khoiSang, 'gtdd-nen-chip-don'))).toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan('#ffffff', bien(khoiToi, 'gtdd-nen-chip-don'))).toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan(bien(khoiSang, 'gtdd-chu-chip-cot-an'), bien(khoiSang, 'gtdd-nen-chip-cot-an')))
      .toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan(bien(khoiToi, 'gtdd-chu-chip-cot-an'), bien(khoiToi, 'gtdd-nen-chip-cot-an')))
      .toBeGreaterThanOrEqual(4.5)
  })

  it('bảng màu biểu đồ phân loại tách khỏi nền tối ≥ 3 : 1 (đồ họa, nhãn chú giải là chữ riêng)', () => {
    const bang = /const BANG_MAU_BIEU_DO = \[([^\]]+)\]/.exec(bieuDo)![1]!
    const mau = [...bang.matchAll(/#[0-9a-fA-F]{6}/g)].map(m => m[0])
    expect(mau.length).toBe(10)
    for (const c of mau) expect(tuongPhan(c, '#212121'), c).toBeGreaterThanOrEqual(3)
  })
})
