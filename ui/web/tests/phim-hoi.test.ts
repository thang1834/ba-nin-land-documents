// Phím `?` mở hộp Phím tắt cả khi đang gõ trong ô nhập một dòng (19/11/2026, người dùng: "ấn ? chưa mở lên cái show phím tắt" — trang Rà
// soát OCR luôn giữ con trỏ trong ô); ô nhiều dòng / contenteditable vẫn gõ được dấu ?.
import { describe, expect, it } from 'vitest'
import { laPhimHoi } from '../src/api/phim-trang'

const phim = (o: Partial<KeyboardEvent> = {}) =>
  ({ key: '?', ctrlKey: false, metaKey: false, altKey: false, isComposing: false, defaultPrevented: false, ...o }) as KeyboardEvent

describe('laPhimHoi', () => {
  it('? ở trang, ở ô nhập một dòng, ở ô chọn: mở hộp', () => {
    expect(laPhimHoi(phim(), document.body)).toBe(true)
    expect(laPhimHoi(phim(), document.createElement('input'))).toBe(true)
    expect(laPhimHoi(phim(), null)).toBe(true)
  })
  it('ô nhiều dòng, contenteditable: gõ dấu ? như thường', () => {
    expect(laPhimHoi(phim(), document.createElement('textarea'))).toBe(false)
    const d = document.createElement('div')
    d.contentEditable = 'true'
    document.body.appendChild(d)
    expect(laPhimHoi(phim(), d)).toBe(false)
    d.remove()
  })
  it('phím khác, có Ctrl / ⌘ / Alt, đang gõ dấu tiếng Việt, đã có nơi khác dùng: không tính', () => {
    for (const o of [{ key: '/' }, { ctrlKey: true }, { metaKey: true }, { altKey: true }, { isComposing: true }, { defaultPrevented: true }])
      expect(laPhimHoi(phim(o), document.body)).toBe(false)
  })
  it('Ctrl / ⌘ + /: mở ở mọi chỗ, kể cả ô nhiều dòng (20/11/2026 — bộ gõ tiếng Việt giữ phím ?)', () => {
    const ta = document.createElement('textarea')
    for (const o of [{ key: '/', ctrlKey: true }, { key: '/', metaKey: true }]) {
      expect(laPhimHoi(phim(o), document.body)).toBe(true)
      expect(laPhimHoi(phim(o), ta)).toBe(true)
      expect(laPhimHoi(phim({ ...o, altKey: true }), document.body)).toBe(false)
      expect(laPhimHoi(phim({ ...o, defaultPrevented: true }), document.body)).toBe(false)
    }
  })
})
