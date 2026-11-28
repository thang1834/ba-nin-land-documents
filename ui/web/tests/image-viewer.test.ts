// Khung xem ảnh trang (components/chung/ImageViewer.vue) — phần dùng chung với trang Tiếp nhận (19/11/2026): trang đang xem do trang cha
// giữ (chiSo + sự kiện `trang`), xoay ngoài (⟳ phát `xoay`, phím R để trang cha), tắt xoay, bỏ nút Văn bản. Dữ liệu giả.
import { afterEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ui from '@nuxt/ui/vue-plugin'
import ImageViewer, { type TrangAnh } from '../src/components/chung/ImageViewer.vue'
import { bocGoiY } from './boc-goi-y'

// 28/11/2026: nút thanh công cụ có UTooltip — cần plugin Nuxt UI và TooltipProvider (bocGoiY); sự kiện / hàm của khung qua kv(w)
const Vo = bocGoiY(ImageViewer)
const global = { plugins: [ui] }
const kv = (w: ReturnType<typeof mount>) => w.findComponent(ImageViewer)

afterEach(() => { document.body.innerHTML = ''; sessionStorage.clear() })

const tr = (k: string, kind: string, label: string): TrangAnh => ({ k, kind, label, w: 1000, h: 1400, text: '', text_focus: '', url: '' })
const TRANG = [tr('1', 'gcn', 'GCN 1/2'), tr('2', 'gcn', 'GCN 2/2'), tr('3', 'gt', 'GT 1/1')]
const nut = (w: ReturnType<typeof mount>, chu: string) => w.findAll('button').find(b => b.text() === chu)

describe('ImageViewer — dùng chung', () => {
  it('chiSo: mở đúng trang trang cha giữ, đổi chiSo thì lật theo, ◀ ▶ báo lại bằng sự kiện trang', async () => {
    const w = mount(Vo, { global, props: { trang: TRANG, idDong: 'a', khoaNho: 'thu', chiSo: 1 }, attachTo: document.body })
    await flushPromises()
    expect(w.find('.nhan').text()).toBe('GCN 2/2')
    await w.setProps({ chiSo: 2 })
    expect(w.find('.nhan').text()).toBe('GT 1/1')
    await nut(w, '▶')!.trigger('click')
    expect(kv(w).emitted('trang')!.at(-1)).toEqual([0])
    expect(w.find('.nhan').text()).toBe('GCN 1/2')
    await w.setProps({ chiSo: 0 })                       // trang cha nhận sự kiện, giữ trang mới
    await nut(w, 'GT (thẻ) · 1 trang')!.trigger('click')
    expect(kv(w).emitted('trang')!.at(-1)).toEqual([2])
    w.unmount()
  })

  it('kieuXoay ngoai: ⟳ phát xoay, không xoay tại chỗ; phím R không chặn (để trang cha); tat: không có ⟳', async () => {
    const w = mount(Vo, { global, props: { trang: TRANG, idDong: 'a', khoaNho: 'thu', kieuXoay: 'ngoai' }, attachTo: document.body })
    await w.vm.$nextTick()
    await nut(w, '⟳')!.trigger('click')
    expect(kv(w).emitted('xoay')).toHaveLength(1)
    expect((w.find('.anh').element as HTMLElement).style.transform).toBe('rotate(0deg)')
    const e = new KeyboardEvent('keydown', { key: 'r', bubbles: true, cancelable: true })
    w.find('.gtdd-anh').element.dispatchEvent(e)
    expect(e.defaultPrevented).toBe(false)
    expect(kv(w).emitted('xoay')).toHaveLength(1)
    await w.setProps({ kieuXoay: 'tat' })
    expect(nut(w, '⟳')).toBeUndefined()
    w.unmount()
  })

  it('mặc định giữ như Rà soát OCR: ⟳ xoay tại chỗ, có nút Văn bản; coVanBan false thì bỏ nút', async () => {
    const w = mount(Vo, { global, props: { trang: TRANG, idDong: 'a', khoaNho: 'thu' }, attachTo: document.body })
    await w.vm.$nextTick()
    await nut(w, '⟳')!.trigger('click')
    expect(kv(w).emitted('xoay')).toBeUndefined()
    expect((w.find('.anh').element as HTMLElement).style.transform).toBe('rotate(90deg)')
    expect(nut(w, 'Văn bản')).toBeDefined()
    await w.setProps({ coVanBan: false })
    expect(nut(w, 'Văn bản')).toBeUndefined()
    w.unmount()
  })

  it('nút chỉ có ký hiệu có tên đọc được (aria-label, thay title cũ); bấm nút trả tiêu điểm về khung để phím chạy tiếp (28/11/2026)', async () => {
    const w = mount(Vo, { global, props: { trang: TRANG, idDong: 'a', khoaNho: 'thu' }, attachTo: document.body })
    await flushPromises()
    const ten = w.findAll('.gtdd-anh__thanh button').map(b => b.attributes('aria-label') ?? b.text())
    expect(ten).toEqual(expect.arrayContaining(['GCN · 2 trang', 'GT (thẻ) · 1 trang', 'Trang trước', 'Trang sau', 'Xoay 90°', 'Theo ô: đang bật', 'Văn bản']))
    await w.find('button[aria-label="Trang sau"]').trigger('click')
    expect(document.activeElement).toBe(w.find('.gtdd-anh').element)
    expect(w.find('.nhan').text()).toBe('GCN 2/2')
    await w.find('button[aria-label="Theo ô: đang bật"]').trigger('click')
    expect(w.find('button[aria-label="Theo ô: đang tắt"]').exists()).toBe(true)
    w.unmount()
  })
})
