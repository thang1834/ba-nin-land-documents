// Hỏi lại trước khi chuyển trang trong ứng dụng (hoi-roi-trang.ts + HopHoiRoiTrang.vue): hộp UModal của Nuxt UI thay window.confirm.
// Dựng thật bằng plugin Nuxt UI + OverlayProvider (trong ứng dụng do UApp cấp) + vue-router bộ nhớ.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import ui from '@nuxt/ui/vue-plugin'
import OverlayProvider from '@nuxt/ui/components/OverlayProvider.vue'
import { conViecDo, useHoiDoiDiaBan, useHoiRoiTrang } from '../src/components/chung/hoi-roi-trang'

let cau = ''
let cauDoi = ''                                     // câu của trang A cho việc đổi địa bàn ('' = đổi luôn)
let duocDoi: () => Promise<boolean>                 // hàm ô chọn địa bàn gọi trước khi đổi
const TrangA = defineComponent({ setup() { useHoiRoiTrang(() => cau, { doiDiaBan: () => cauDoi }); return () => h('p', 'trang A') } })
const TrangB = defineComponent({ render: () => h('p', 'trang B') })
const ODiaBan = defineComponent({ setup() { duocDoi = useHoiDoiDiaBan(); return () => null } })
const Vo = defineComponent({ render: () => [h(RouterView), h(ODiaBan), h(OverlayProvider)] })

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

afterEach(() => { cau = ''; cauDoi = ''; document.body.innerHTML = '' })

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

// 18/11/2026: vỏ hỏi conViecDo() trước khi tự tải lại vì có bản mới (api/ban-web.ts)
describe('conViecDo', () => {
  it('theo câu của trang đang mở; trang đã đóng thì thôi', async () => {
    const { router, w } = await dung()
    expect(conViecDo()).toBe(false)
    cau = 'Đơn đang nhập chưa lưu vào hồ sơ — rời trang thì các ô đã gõ mất.'
    expect(conViecDo()).toBe(true)
    cau = ''
    await router.push('/b')
    await flushPromises()
    cau = 'câu của trang A đã đóng'
    expect(conViecDo()).toBe(false)
    w.unmount()
  })
})

// 17/11/2026: đổi địa bàn ở ô Địa bàn làm việc khi trang đang mở còn việc dở mất theo địa bàn (Đổi tên theo mã GCN trên máy chủ trung tâm)
describe('useHoiDoiDiaBan', () => {
  it('trang không còn gì dở: đổi luôn, không mở hộp', async () => {
    const { w } = await dung()
    expect(await duocDoi()).toBe(true)
    expect(hop()).toBeNull()
    w.unmount()
  })

  it('trang còn việc dở: hộp "Đổi địa bàn?" kèm câu của trang; Ở lại → không đổi, Đổi địa bàn → đổi; rời trang không bị hỏi câu này', async () => {
    cauDoi = 'Còn 2 dòng đã sửa trên bảng chưa đổi tên — đổi địa bàn thì các ô này mất.'
    const { router, w } = await dung()
    let kq = duocDoi()
    await cho(() => !!hop())
    expect(hop()!.textContent).toContain('Đổi địa bàn?')
    expect(hop()!.textContent).toContain(cauDoi)
    expect(nut('Rời trang')).toBeUndefined()
    nut('Ở lại').click()
    expect(await kq).toBe(false)
    await cho(() => !hop())
    kq = duocDoi()
    await cho(() => !!hop())
    nut('Đổi địa bàn').click()
    expect(await kq).toBe(true)
    await cho(() => !hop())
    await router.push('/b')                          // câu rời trang rỗng → đi luôn
    expect(router.currentRoute.value.path).toBe('/b')
    w.unmount()
  })

  it('trang đã đóng thì câu của nó không còn được hỏi', async () => {
    cauDoi = 'Còn 1 dòng đã sửa trên bảng chưa đổi tên — đổi địa bàn thì các ô này mất.'
    const { router, w } = await dung()
    await router.push('/b')
    await flushPromises()
    expect(await duocDoi()).toBe(true)
    expect(hop()).toBeNull()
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
