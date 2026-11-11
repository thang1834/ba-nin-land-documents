import { describe, it, expect } from 'vitest'
import { vuaNapLai } from '../src/api/nap-lai'

function kho() {
  const m = new Map<string, string>()
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) }
}

describe('nạp lại code', () => {
  it('chỉ báo khi tab đã tải trước đó và dấu nạp lại đổi', () => {
    const k = kho()
    expect(vuaNapLai('', k)).toBe(false)          // tab mở lần đầu
    expect(vuaNapLai('', k)).toBe(false)          // F5, máy chủ chưa nạp lại
    expect(vuaNapLai('a:1', k)).toBe(true)        // F5 sau khi sửa .py
    expect(vuaNapLai('a:1', k)).toBe(false)       // F5 lần nữa, không đổi gì
    expect(vuaNapLai('a:2', k)).toBe(true)
    expect(vuaNapLai('', k)).toBe(false)          // máy chủ khởi động lại: không phải "bản mới"
  })
  it('tab mới mở sau khi máy chủ đã nạp lại không báo', () => {
    expect(vuaNapLai('a:3', kho())).toBe(false)
  })
  it('không có sessionStorage thì không báo, không lỗi', () => {
    expect(vuaNapLai('a:1', null)).toBe(false)
  })
})
