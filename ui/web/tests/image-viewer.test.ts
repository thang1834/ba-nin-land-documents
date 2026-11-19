// Khung xem ảnh trang (components/chung/ImageViewer.vue) — phần dùng chung với trang Tiếp nhận (19/11/2026): trang đang xem do trang cha
// giữ (chiSo + sự kiện `trang`), xoay ngoài (⟳ phát `xoay`, phím R để trang cha), tắt xoay, bỏ nút Văn bản. Dữ liệu giả.
import { afterEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ImageViewer, { type TrangAnh } from '../src/components/chung/ImageViewer.vue'

afterEach(() => { document.body.innerHTML = ''; sessionStorage.clear() })

const tr = (k: string, kind: string, label: string): TrangAnh => ({ k, kind, label, w: 1000, h: 1400, text: '', text_focus: '', url: '' })
const TRANG = [tr('1', 'gcn', 'GCN 1/2'), tr('2', 'gcn', 'GCN 2/2'), tr('3', 'gt', 'GT 1/1')]
const nut = (w: ReturnType<typeof mount>, chu: string) => w.findAll('button').find(b => b.text() === chu)

describe('ImageViewer — dùng chung', () => {
  it('chiSo: mở đúng trang trang cha giữ, đổi chiSo thì lật theo, ◀ ▶ báo lại bằng sự kiện trang', async () => {
    const w = mount(ImageViewer, { props: { trang: TRANG, idDong: 'a', khoaNho: 'thu', chiSo: 1 }, attachTo: document.body })
    await flushPromises()
    expect(w.find('.nhan').text()).toBe('GCN 2/2')
    await w.setProps({ chiSo: 2 })
    expect(w.find('.nhan').text()).toBe('GT 1/1')
    await nut(w, '▶')!.trigger('click')
    expect(w.emitted('trang')!.at(-1)).toEqual([0])
    expect(w.find('.nhan').text()).toBe('GCN 1/2')
    await w.setProps({ chiSo: 0 })                       // trang cha nhận sự kiện, giữ trang mới
    await nut(w, 'GT (thẻ) · 1 trang')!.trigger('click')
    expect(w.emitted('trang')!.at(-1)).toEqual([2])
    w.unmount()
  })

  it('kieuXoay ngoai: ⟳ phát xoay, không xoay tại chỗ; phím R không chặn (để trang cha); tat: không có ⟳', async () => {
    const w = mount(ImageViewer, { props: { trang: TRANG, idDong: 'a', khoaNho: 'thu', kieuXoay: 'ngoai' }, attachTo: document.body })
    await w.vm.$nextTick()
    await nut(w, '⟳')!.trigger('click')
    expect(w.emitted('xoay')).toHaveLength(1)
    expect((w.find('.anh').element as HTMLElement).style.transform).toBe('rotate(0deg)')
    const e = new KeyboardEvent('keydown', { key: 'r', bubbles: true, cancelable: true })
    w.find('.gtdd-anh').element.dispatchEvent(e)
    expect(e.defaultPrevented).toBe(false)
    expect(w.emitted('xoay')).toHaveLength(1)
    await w.setProps({ kieuXoay: 'tat' })
    expect(nut(w, '⟳')).toBeUndefined()
    w.unmount()
  })

  it('mặc định giữ như Rà soát OCR: ⟳ xoay tại chỗ, có nút Văn bản; coVanBan false thì bỏ nút', async () => {
    const w = mount(ImageViewer, { props: { trang: TRANG, idDong: 'a', khoaNho: 'thu' }, attachTo: document.body })
    await w.vm.$nextTick()
    await nut(w, '⟳')!.trigger('click')
    expect(w.emitted('xoay')).toBeUndefined()
    expect((w.find('.anh').element as HTMLElement).style.transform).toBe('rotate(90deg)')
    expect(nut(w, 'Văn bản')).toBeDefined()
    await w.setProps({ coVanBan: false })
    expect(nut(w, 'Văn bản')).toBeUndefined()
    w.unmount()
  })
})
