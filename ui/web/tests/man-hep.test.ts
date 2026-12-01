// Màn hẹp (UX-6, components/chung/man-hep.ts): bề rộng theo matchMedia, ngăn trượt đóng khi đổi bề rộng qua mốc 860 px và khi chọn trang
// ở màn hẹp; màn rộng chuyển trang không thu thanh bên đang mở.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, nextTick, ref } from 'vue'
import { ganDongNganTruot, MOC_HEP, useManHep } from '../src/components/chung/man-hep'

function gaMatchMedia(hep: boolean) {
  const nghe = new Set<(e: MediaQueryListEvent) => void>()
  const mq = { matches: hep, media: MOC_HEP, addEventListener: (_: string, f: (e: MediaQueryListEvent) => void) => nghe.add(f),
    removeEventListener: (_: string, f: (e: MediaQueryListEvent) => void) => nghe.delete(f) }
  vi.stubGlobal('matchMedia', vi.fn(() => mq))
  return { doi: (m: boolean) => { mq.matches = m; for (const f of nghe) f({ matches: m } as MediaQueryListEvent) }, nghe }
}
afterEach(() => { vi.unstubAllGlobals() })

describe('useManHep', () => {
  it('theo matchMedia mốc 859 px, đổi khi kéo / xoay cửa sổ, gỡ nghe khi gỡ thành phần', async () => {
    const g = gaMatchMedia(true)
    let hep = ref(false)
    // eslint-disable-next-line vue/no-ref-as-operand -- gán lại biến (lấy ref của thành phần), không ghi vào ref
    const w = mount(defineComponent({ setup() { hep = useManHep(); return () => null } }))
    expect(window.matchMedia).toHaveBeenCalledWith('(max-width: 859px)')
    expect(hep.value).toBe(true)
    g.doi(false)
    expect(hep.value).toBe(false)
    w.unmount()
    expect(g.nghe.size).toBe(0)
  })
})

describe('ganDongNganTruot', () => {
  function dung(hepDau: boolean) {
    const mo = ref(true), hep = ref(hepDau), duong = ref('/tien_do')
    mount(defineComponent({ setup() { ganDongNganTruot(mo, hep, () => duong.value); return () => null } }))
    return { mo, hep, duong }
  }
  it('màn hẹp: chọn trang (đường dẫn đổi) thì ngăn trượt đóng', async () => {
    const { mo, duong } = dung(true)
    duong.value = '/ban_do'
    await nextTick()
    expect(mo.value).toBe(false)
  })
  it('màn rộng: chuyển trang không thu thanh bên đang mở', async () => {
    const { mo, duong } = dung(false)
    duong.value = '/ban_do'
    await nextTick()
    expect(mo.value).toBe(true)
  })
  it('đổi bề rộng qua mốc (cả hai chiều) thì đóng', async () => {
    const { mo, hep } = dung(false)
    hep.value = true
    await nextTick()
    expect(mo.value).toBe(false)
    mo.value = true
    hep.value = false
    await nextTick()
    expect(mo.value).toBe(false)
  })
})
