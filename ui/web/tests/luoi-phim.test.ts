// Phím đổi dòng trong ô gõ của EditableGrid (Sổ theo dõi) — 12/11/2026.
import { describe, expect, it } from 'vitest'
import { huongDong, type PhimO } from '../src/components/chung/luoi-phim'

const phim = (key: string, them: Partial<PhimO> = {}): PhimO =>
  ({ key, shiftKey: false, ctrlKey: false, metaKey: false, altKey: false, isComposing: false, ...them })

describe('huongDong', () => {
  it('Enter / ↓ xuống dòng kế, Shift+Enter / ↑ lên dòng trước', () => {
    expect(huongDong(phim('Enter'))).toBe(1)
    expect(huongDong(phim('ArrowDown'))).toBe(1)
    expect(huongDong(phim('Enter', { shiftKey: true }))).toBe(-1)
    expect(huongDong(phim('ArrowUp'))).toBe(-1)
  })

  it('phím khác, Shift + mũi tên (bôi đen chữ) → 0', () => {
    expect(huongDong(phim('a'))).toBe(0)
    expect(huongDong(phim('Tab'))).toBe(0)
    expect(huongDong(phim('ArrowLeft'))).toBe(0)
    expect(huongDong(phim('ArrowDown', { shiftKey: true }))).toBe(0)
    expect(huongDong(phim('ArrowUp', { shiftKey: true }))).toBe(0)
  })

  it('đang gõ dấu tiếng Việt hoặc kèm Ctrl / ⌘ / Alt (Ctrl+Enter = Lưu của trang) → 0', () => {
    expect(huongDong(phim('Enter', { isComposing: true }))).toBe(0)
    expect(huongDong(phim('Enter', { ctrlKey: true }))).toBe(0)
    expect(huongDong(phim('Enter', { metaKey: true }))).toBe(0)
    expect(huongDong(phim('ArrowDown', { altKey: true }))).toBe(0)
  })
})
