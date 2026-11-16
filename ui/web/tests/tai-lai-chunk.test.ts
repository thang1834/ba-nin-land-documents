// Tải lại trang khi tải chunk lỗi sau khi đưa bản mới lên (src/api/tai-lai-chunk.ts): nhận đúng lỗi tải module / CSS, tải lại một lần
// tới đúng đường đang đi, không lặp trong CACH_LAN_MS, lỗi khác không tải lại.
import { describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { CACH_LAN_MS, ganTaiLaiChunk, KHOA_TAI_LAI, laLoiTaiChunk, taiLaiMotLan } from '../src/api/tai-lai-chunk'

function kho() {
  const m = new Map<string, string>()
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v) }, m }
}

describe('Tải lại trang khi tải chunk lỗi', () => {
  it('nhận lỗi tải module / CSS của các trình duyệt, bỏ qua lỗi khác', () => {
    for (const cau of ['Failed to fetch dynamically imported module: https://banin.id.vn/lam-viec/assets/nhap_don-Bf2BYwY1.js',
      'error loading dynamically imported module', 'Importing a module script failed.', 'Unable to preload CSS for /assets/nhap_don-YcVUaXYb.css'])
      expect(laLoiTaiChunk(new TypeError(cau)), cau).toBe(true)
    expect(laLoiTaiChunk(new Error('Mất kết nối máy chủ'))).toBe(false)
    expect(laLoiTaiChunk(undefined)).toBe(false)
  })

  it('tải lại một lần, lần lỗi sau trong CACH_LAN_MS thì thôi, quá hạn thì tải lại được nữa', () => {
    const k = kho()
    const tai = vi.fn()
    expect(taiLaiMotLan(tai, k, 1_000_000)).toBe(true)
    expect(k.m.get(KHOA_TAI_LAI)).toBe('1000000')
    expect(taiLaiMotLan(tai, k, 1_000_000 + CACH_LAN_MS - 1)).toBe(false)
    expect(taiLaiMotLan(tai, k, 1_000_000 + CACH_LAN_MS)).toBe(true)
    expect(tai).toHaveBeenCalledTimes(2)
    const chan = { getItem: () => { throw new Error('chặn') }, setItem: () => { throw new Error('chặn') } }
    expect(taiLaiMotLan(tai, chan, 5)).toBe(true)                    // kho bị chặn: vẫn tải lại
  })

  it('chuyển trang lỗi vì chunk → tải lại ở đúng đường đang đi tới (kèm gốc /lam-viec/)', async () => {
    sessionStorage.removeItem(KHOA_TAI_LAI)
    const router = createRouter({ history: createMemoryHistory('/lam-viec/'), routes: [
      { path: '/', component: { template: '<div />' } },
      { path: '/nhap_don', component: () => Promise.reject(new TypeError('Failed to fetch dynamically imported module: /lam-viec/assets/nhap_don-cu.js')) },
    ] })
    const w = { location: { href: '', reload: vi.fn() }, addEventListener: vi.fn() }
    const henCho: (() => void)[] = []
    ganTaiLaiChunk(router, w as unknown as Window, f => henCho.push(f))
    const nghe = w.addEventListener.mock.calls.find(c => c[0] === 'vite:preloadError')![1] as (ev: Event) => void
    await router.push('/').catch(() => undefined)
    // vite:preloadError (CSS của chunk) đến TRƯỚC lỗi chuyển trang: không chặn lỗi, chỉ hẹn tải lại
    const ev = { preventDefault: vi.fn() } as unknown as Event
    nghe(ev)
    expect(ev.preventDefault).not.toHaveBeenCalled()
    expect(w.location.reload).not.toHaveBeenCalled()
    await router.push('/nhap_don?a=1').catch(() => undefined)
    expect(w.location.href).toBe('/lam-viec/nhap_don?a=1')                       // tới đúng đường đang đi
    henCho.forEach(f => f())                                                        // lượt hẹn: mốc vừa đặt chặn, không tải lại lần hai
    expect(w.location.reload).not.toHaveBeenCalled()
    sessionStorage.removeItem(KHOA_TAI_LAI)
    nghe(ev)
    henCho.at(-1)!()                                                                // không qua chuyển trang: lượt hẹn tải lại trang
    expect(w.location.reload).toHaveBeenCalledOnce()
  })
})
