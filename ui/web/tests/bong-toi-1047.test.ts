// Bóng nổi bản tối (#1047): token bóng hộp kính bản đồ / danh sách xổ ô chọn lưới / thẻ thông báo /
// cột phải bản đồ trước đây chỉ có một giá trị alpha đen 0,08–0,18 của bản sáng — trên nền tối
// #212121/#171717 bóng gần như mất, bề mặt nổi chỉ còn viền tách khỏi nền. Bản tối ở khối .dark giữ
// nguyên hình học (hướng + độ mờ), chỉ đậm alpha; bản sáng giữ nguyên giá trị cũ. Thang bóng
// Tailwind/Nuxt UI shadow-2xs…2xl (alpha sáng 0,05–0,25) cũng vậy.
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

const mainCss = readFileSync(join(__dirname, '..', 'src', 'assets', 'main.css'), 'utf8')

const BONG: Record<string, [string, string]> = {
  '--gtdd-bong-noi': ['0 4px 16px rgba(0,0,0,.18)', '0 4px 16px rgba(0,0,0,.55)'],
  '--gtdd-bong-noi-nhat': ['0 6px 20px rgba(0,0,0,.08)', '0 6px 20px rgba(0,0,0,.5)'],
  '--gtdd-bong-toast': ['0 4px 12px rgba(0,0,0,.1)', '0 4px 12px rgba(0,0,0,.5)'],
  '--gtdd-bong-cot': ['-4px 0 16px rgba(0,0,0,.12)', '-4px 0 16px rgba(0,0,0,.5)'],
  '--gtdd-bong-cot-duoi': ['0 -4px 16px rgba(0,0,0,.12)', '0 -4px 16px rgba(0,0,0,.5)'],
}

const alpha = (giaTri: string) => Number(giaTri.match(/rgba\(0,0,0,(\.?\d+)\)/)![1])
const hinhHoc = (giaTri: string) => giaTri.replace(/rgba\(0,0,0,\.?\d+\)/, '')

describe('bóng nổi bản tối (#1047)', () => {
  it('đủ cặp sáng nguyên trạng + tối, khai đúng một lần mỗi chế độ, bản tối nằm trong khối .dark', () => {
    const khoiToi = mainCss.split('\n.dark {')[1] ?? ''
    for (const [ten, [sang, toi]] of Object.entries(BONG)) {
      const khai = mainCss.match(new RegExp(`${ten}:\\s*([^;]+);`, 'g')) ?? []
      expect(khai, ten).toEqual([`${ten}: ${sang};`, `${ten}: ${toi};`])
      expect(khoiToi, ten).toContain(`${ten}: ${toi};`)
    }
  })

  it('bản tối cùng hình học với bản sáng, alpha đậm hơn hẳn để thấy trên nền tối', () => {
    for (const [ten, [sang, toi]] of Object.entries(BONG)) {
      expect(hinhHoc(toi), ten).toBe(hinhHoc(sang))
      expect(alpha(toi), ten).toBeGreaterThanOrEqual(0.5)
      expect(alpha(toi), ten).toBeGreaterThan(alpha(sang) * 2)
    }
  })
})

const THANG: Record<string, [string, string]> = {
  '--gtdd-bong-2xs': ['0 1px rgb(0 0 0 / 0.05)', '0 1px rgb(0 0 0 / 0.3)'],
  '--gtdd-bong-xs': ['0 1px 2px 0 rgb(0 0 0 / 0.05)', '0 1px 2px 0 rgb(0 0 0 / 0.3)'],
  '--gtdd-bong-sm': [
    '0 1px 3px 0 rgb(0 0 0 / 0.1), 0 1px 2px -1px rgb(0 0 0 / 0.1)',
    '0 1px 3px 0 rgb(0 0 0 / 0.45), 0 1px 2px -1px rgb(0 0 0 / 0.45)'],
  '--gtdd-bong-md': [
    '0 4px 6px -1px rgb(0 0 0 / 0.1), 0 2px 4px -2px rgb(0 0 0 / 0.1)',
    '0 4px 6px -1px rgb(0 0 0 / 0.45), 0 2px 4px -2px rgb(0 0 0 / 0.45)'],
  '--gtdd-bong-lg': [
    '0 10px 15px -3px rgb(0 0 0 / 0.1), 0 4px 6px -4px rgb(0 0 0 / 0.1)',
    '0 10px 15px -3px rgb(0 0 0 / 0.45), 0 4px 6px -4px rgb(0 0 0 / 0.45)'],
  '--gtdd-bong-xl': [
    '0 20px 25px -5px rgb(0 0 0 / 0.1), 0 8px 10px -6px rgb(0 0 0 / 0.1)',
    '0 20px 25px -5px rgb(0 0 0 / 0.45), 0 8px 10px -6px rgb(0 0 0 / 0.45)'],
  '--gtdd-bong-2xl': ['0 25px 50px -12px rgb(0 0 0 / 0.25)', '0 25px 50px -12px rgb(0 0 0 / 0.6)'],
}

const alphas = (giaTri: string) =>
  [...giaTri.matchAll(/rgb\(0 0 0 \/ ([\d.]+)\)/g)].map(m => Number(m[1]))
const hinhHocThang = (giaTri: string) => giaTri.replace(/rgb\(0 0 0 \/ [\d.]+\)/g, '')

describe('thang bóng Tailwind/Nuxt UI bản tối (#1047)', () => {
  it('đủ cặp sáng nguyên trạng + tối trong khối .dark, khai đúng một lần mỗi chế độ', () => {
    const khoiToi = mainCss.split('\n.dark {')[1] ?? ''
    for (const [ten, [sang, toi]] of Object.entries(THANG)) {
      const khai = mainCss.match(new RegExp(`${ten}:\\s*([^;]+);`, 'g')) ?? []
      expect(khai, ten).toEqual([`${ten}: ${sang};`, `${ten}: ${toi};`])
      expect(khoiToi, ten).toContain(`${ten}: ${toi};`)
    }
  })

  it('bản tối cùng hình học, mọi alpha đậm hơn bản sáng và ít nhất 0,3', () => {
    for (const [ten, [sang, toi]] of Object.entries(THANG)) {
      expect(hinhHocThang(toi), ten).toBe(hinhHocThang(sang))
      const aSang = alphas(sang)
      const aToi = alphas(toi)
      expect(aToi.length, ten).toBe(aSang.length)
      aToi.forEach((a, i) => {
        expect(a, ten).toBeGreaterThanOrEqual(0.3)
        expect(a, ten).toBeGreaterThan(aSang[i]!)
      })
    }
  })
})
