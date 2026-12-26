// Màn hẹp (UX-6, components/chung/man-hep.ts): bề rộng theo matchMedia, ngăn trượt đóng khi đổi bề rộng qua mốc 860 px và khi chọn trang
// ở màn hẹp; màn rộng chuyển trang không thu thanh bên đang mở. Trang Quản trị (16/12/2026): thanh bên riêng 248 px thành ngăn trượt
// USlideover dưới 860 px (nút ☰ ở hàng đầu trang, chọn mục thì đóng, vùng trang bỏ lề trái — AppShell).
import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import ui from '@nuxt/ui/vue-plugin'
import { defineComponent, nextTick, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ganDongNganTruot, MOC_HEP, useManHep } from '../src/components/chung/man-hep'
import ThanhBenQuanTri from '../src/components/quan_tri_dia_ban/ThanhBenQuanTri.vue'
import { bocGoiY } from './boc-goi-y'

const nguon = import.meta.glob('../src/**/*.vue', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
const tep = (ten: string) => Object.entries(nguon).find(([f]) => f.endsWith(`/${ten}`))![1]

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

describe('trang Quản trị ở màn hẹp (UX-6)', () => {
  it('ruột thanh bên: bấm một mục (hay Về chương trình) phát chon để ngăn trượt đóng; bấm chỗ không phải liên kết thì không', async () => {
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:p(.*)*', component: { render: () => null } }] })
    await router.push('/quan_tri')
    const w = mount(bocGoiY(ThanhBenQuanTri), {
      props: { menu: [{ label: 'Tổng quan', to: '/quan_tri', active: true }, { label: 'Xã / phường', to: '/quan_tri/xa' }], chayWeb: '' },
      global: { plugins: [router, ui] }, attachTo: document.body,
    })
    const ben = w.findComponent(ThanhBenQuanTri)
    await w.find('.gtdd-qtb__ten').trigger('click')
    expect(ben.emitted('chon')).toBeUndefined()
    const muc = w.findAll('a').find(a => a.text().includes('Xã / phường'))!
    await muc.trigger('click')
    expect(ben.emitted('chon')).toHaveLength(1)
    await w.find('a[aria-label="Về chương trình"]').trigger('click')
    expect(ben.emitted('chon')).toHaveLength(2)
    w.unmount()
  })
  it('dưới 860 px: ngăn trượt USlideover bên trái + nút ☰ mở, đóng khi chọn mục / đổi đường dẫn; màn rộng thanh bên cố định như cũ', () => {
    const qt = tep('quan_tri.vue')
    expect(qt).toContain('const hep = useManHep()')
    expect(qt).toContain('ganDongNganTruot(moBen, hep, () => route.path)')
    expect(qt).toMatch(/<USlideover v-if="hep" v-model:open="moBen" side="left"/)
    expect(qt).toContain('<ThanhBenQuanTri :menu="menu" :chay-web="chayWeb" an-ten @chon="moBen = false" />')
    expect(qt).toMatch(/<aside v-else class="gtdd-qt__ben" :aria-label="chu\('qtb\.quan_tri'\)">/)
    expect(qt).toMatch(/v-if="hep"[^>]*:aria-label="chu\('qtb\.mo_danh_sach'\)" @click="moBen = true"/)
  })
  it('AppShell: màn hẹp bỏ lề trái 248 px của trang Quản trị như mọi trang', () => {
    const vo = tep('AppShell.vue')
    const hep = /@media \(max-width: 859px\) \{([\s\S]*?)\n\}/.exec(vo)![1]!
    expect(hep).toContain('.gtdd-vo__trang { margin-left: var(--gtdd-khoang-0);')
    expect(hep).not.toContain(':not(.gtdd-vo__trang--quan-tri)')
    expect(vo).toContain('.gtdd-vo__trang--quan-tri { margin-left: var(--gtdd-quan-tri-rong); }')   // màn rộng giữ lề 248 px
  })
})
