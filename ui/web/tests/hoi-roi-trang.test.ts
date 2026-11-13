// Hỏi lại trước khi chuyển trang trong ứng dụng (hoi-roi-trang.ts + HopHoiRoiTrang.vue): hộp UModal của Nuxt UI thay window.confirm.
// Dựng thật bằng plugin Nuxt UI + OverlayProvider (trong ứng dụng do UApp cấp) + vue-router bộ nhớ.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import ui from '@nuxt/ui/vue-plugin'
import OverlayProvider from '@nuxt/ui/components/OverlayProvider.vue'
import { useHoiRoiTrang } from '../src/components/chung/hoi-roi-trang'

let cau = ''
const TrangA = defineComponent({ setup() { useHoiRoiTrang(() => cau); return () => h('p', 'trang A') } })
const TrangB = defineComponent({ render: () => h('p', 'trang B') })
const Vo = defineComponent({ render: () => [h(RouterView), h(OverlayProvider)] })

async function dung() {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: TrangA }, { path: '/b', component: TrangB }] })
  void router.push('/')
  await router.isReady()
  const w = mount(Vo, { global: { plugins: [router, ui] }, attachTo: document.body })
  return { router, w }
}
const hop = () => document.body.querySelector('[role="dialog"]')
const nut = (chu: string) => [...document.body.querySelectorAll<HTMLButtonElement>('[role="dialog"] button')].find(b => b.textContent?.trim() === chu)!
async function cho(dk: () => boolean) {
  await vi.waitFor(() => { if (!dk()) throw new Error('chưa') })
}

afterEach(() => { cau = ''; document.body.innerHTML = '' })

describe('useHoiRoiTrang', () => {
  it('không còn gì dở: chuyển trang luôn, không mở hộp', async () => {
    const { router, w } = await dung()
    await router.push('/b')
    expect(router.currentRoute.value.path).toBe('/b')
    expect(hop()).toBeNull()
    w.unmount()
  })

  it('còn việc dở: mở hộp "Rời trang?" kèm câu của trang; Ở lại → vẫn ở trang cũ', async () => {
    cau = 'Còn 2 thửa chưa lưu ở Sổ theo dõi — rời trang thì các ô này mất.'
    const { router, w } = await dung()
    const di = router.push('/b')
    await cho(() => !!hop())
    expect(hop()!.textContent).toContain('Rời trang?')
    expect(hop()!.textContent).toContain(cau)
    nut('Ở lại').click()
    await di
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/')
    expect(w.text()).toContain('trang A')
    w.unmount()
  })

  it('bấm Rời trang → sang trang mới', async () => {
    cau = 'Đơn đang nhập chưa lưu vào hồ sơ, chưa in — rời trang thì các ô đã gõ mất.'
    const { router, w } = await dung()
    const di = router.push('/b')
    await cho(() => !!hop())
    nut('Rời trang').click()
    await di
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/b')
    expect(w.text()).toContain('trang B')
    w.unmount()
  })

  it('nút × của hộp = ở lại', async () => {
    cau = 'Còn 1 dòng đã sửa trên bảng chưa đổi tên — rời trang thì các ô này mất.'
    const { router, w } = await dung()
    const di = router.push('/b')
    await cho(() => !!hop())
    document.body.querySelector<HTMLButtonElement>('[role="dialog"] button[aria-label]')!.click()
    await di
    expect(router.currentRoute.value.path).toBe('/')
    w.unmount()
  })
})

// 13/11/2026 (người dùng): hộp thoại luôn là thành phần Nuxt UI — không alert / confirm / prompt của trình duyệt trong mã nguồn giao diện
describe('mã nguồn giao diện', () => {
  it('không gọi alert / confirm / prompt thuần của trình duyệt', () => {
    const nguon = import.meta.glob('../src/**/*.{vue,ts}', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
    expect(Object.keys(nguon).length).toBeGreaterThan(50)
    const sai = Object.entries(nguon).filter(([, ma]) => /(^|[^\w.])(window\.)?(alert|confirm|prompt)\(/m.test(ma)).map(([f]) => f)
    expect(sai).toEqual([])
  })
})
