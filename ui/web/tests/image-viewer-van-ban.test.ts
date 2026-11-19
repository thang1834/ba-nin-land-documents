// Khung ảnh Rà soát OCR (ImageViewer) — 19/11/2026, chuyển từ bản mở rộng Streamlit: bảng Văn bản gọn (`loc` của máy chủ, bấm một dòng
// là chép, mục của ô đang chọn tô vàng, trang không có `loc` thì giữ văn bản gốc) và nút 📍 Theo ô bật / tắt (nhớ localStorage).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ImageViewer, { type TrangAnh } from '../src/components/chung/ImageViewer.vue'

const thongBao = vi.fn()
vi.mock('../src/api/thong-bao', () => ({ thongBao: (...a: unknown[]) => thongBao(...a) }))

const TRANG: TrangAnh[] = [
  { k: 'a.pdf#1', kind: 'gcn', label: 'GCN 1/2', w: 1000, h: 1400, text: 'Ông: NGUYỄN VĂN AN', text_focus: '', url: '/anh/1',
    loc: [['o', 'H', 'Họ tên', 'NGUYỄN VĂN AN', 0], ['o', 'E', 'Số vào sổ', '00541', 1], ['b', [['T · Tờ', '12'], ['U · Thửa', '125']]],
      ['k', '', 'dòng lạ không nhận ra nhãn']] },
  { k: 'a.pdf#2', kind: 'gcn', label: 'GCN 2/2', w: 1000, h: 1400, text: 'Chữ gốc trang hai', text_focus: '', url: '/anh/2' },
]
const VI_TRI = { H: { k: 'a.pdf#1', bbox: [0.1, 0.2, 0.5, 0.3] } }

function gan() {
  return mount(ImageViewer, { attachTo: document.body,
    props: { trang: TRANG, idDong: 'HS1#1', khoaNho: 'gtdd_viewer:thu', viTri: VI_TRI, coVanBan: true } })
}
const nut = (w: ReturnType<typeof gan>, chu: string) => w.findAll('.gtdd-anh__thanh button').find(b => b.text() === chu)!

describe('ImageViewer — bảng Văn bản gọn', () => {
  let chep: ReturnType<typeof vi.fn>
  beforeEach(() => {
    localStorage.clear()
    sessionStorage.clear()
    thongBao.mockClear()
    chep = vi.fn(() => Promise.resolve())
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: chep }, configurable: true })
  })
  afterEach(() => { document.body.innerHTML = '' })

  it('mỗi thông tin một dòng; bấm dòng / ô bảng là chép', async () => {
    const w = gan()
    await flushPromises()
    await nut(w, 'Văn bản').trigger('click')
    const bang = w.find('.vb-gon')
    expect(bang.exists()).toBe(true)
    expect(bang.findAll('.vb-dong').map(d => d.text())).toEqual(['H · Họ tênNGUYỄN VĂN AN', 'E · Số vào sổ ★00541', 'dòng lạ không nhận ra nhãn'])
    await bang.findAll('.vb-dong')[0]!.trigger('click')
    await flushPromises()
    expect(chep).toHaveBeenCalledWith('NGUYỄN VĂN AN')
    expect(thongBao).not.toHaveBeenCalled()                                      // chép được: chỉ nháy xanh, không báo nổi
    expect(bang.findAll('.vb-dong')[0]!.classes()).toContain('vb-chep')
    await bang.findAll('.vb-o')[1]!.trigger('click')
    expect(chep).toHaveBeenLastCalledWith('125')
  })

  it('trang không có loc: hiện văn bản gốc', async () => {
    const w = gan()
    await flushPromises()
    await nut(w, 'Văn bản').trigger('click')
    await nut(w, '▶').trigger('click')
    expect(w.find('.vb-gon').exists()).toBe(false)
    expect(w.find('pre.van-ban').text()).toContain('Chữ gốc trang hai')
  })

  it('bấm ô: khung đỏ + tô mục cùng cột; tắt 📍 thì không theo ô, nhớ qua lần mở sau', async () => {
    const w = gan()
    await flushPromises()
    await nut(w, 'Văn bản').trigger('click')
    ;(w.vm as unknown as { toiO: (c: string) => void }).toiO('H')
    await flushPromises()
    expect(w.find('.o').exists()).toBe(true)
    expect(w.find('.vb-to').text()).toContain('NGUYỄN VĂN AN')
    await nut(w, '📍').trigger('click')
    expect(w.find('.o').exists()).toBe(false)
    expect(localStorage.getItem('gtdd_theo_o')).toBe('0')
    w.unmount()
    const w2 = gan()
    await flushPromises()
    ;(w2.vm as unknown as { toiO: (c: string) => void }).toiO('H')
    await flushPromises()
    expect(w2.find('.o').exists()).toBe(false)
    expect(nut(w2, '📍').classes()).not.toContain('on')
  })
})
