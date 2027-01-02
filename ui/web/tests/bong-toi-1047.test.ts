// Bóng nổi bản tối (#1047): token bóng hộp kính bản đồ / danh sách xổ ô chọn lưới / thẻ thông báo /
// cột phải bản đồ trước đây chỉ có một giá trị alpha đen 0,08–0,18 của bản sáng — trên nền tối
// #212121/#171717 bóng gần như mất, bề mặt nổi chỉ còn viền tách khỏi nền. Bản tối ở khối .dark giữ
// nguyên hình học (hướng + độ mờ), chỉ đậm alpha; bản sáng giữ nguyên giá trị cũ.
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
