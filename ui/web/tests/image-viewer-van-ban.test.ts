// Khung ảnh Rà soát OCR (ImageViewer) — 19/11/2026, chuyển từ bản mở rộng Streamlit: bảng Văn bản gọn (`loc` của máy chủ, bấm một dòng
// là chép, mục của ô đang chọn tô vàng, trang không có `loc` thì giữ văn bản gốc) và nút 📍 Theo ô bật / tắt (nhớ localStorage).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ui from '@nuxt/ui/vue-plugin'
import ImageViewer, { type TrangAnh } from '../src/components/chung/ImageViewer.vue'
import { bocGoiY } from './boc-goi-y'

// 28/11/2026: nút thanh công cụ có UTooltip — cần plugin Nuxt UI và TooltipProvider (bocGoiY); sự kiện / hàm của khung qua kv(w)
const Vo = bocGoiY(ImageViewer)
const global = { plugins: [ui] }
const kv = (w: ReturnType<typeof mount>) => w.findComponent(ImageViewer)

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
  return mount(Vo, { global, attachTo: document.body,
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
    ;(kv(w).vm as unknown as { toiO: (c: string) => void }).toiO('H')
    await flushPromises()
    expect(w.find('.o').exists()).toBe(true)
    expect(w.find('.vb-to').text()).toContain('NGUYỄN VĂN AN')
    await nut(w, '📍').trigger('click')
    expect(w.find('.o').exists()).toBe(false)
    expect(localStorage.getItem('gtdd_theo_o')).toBe('0')
    w.unmount()
    const w2 = gan()
    await flushPromises()
    ;(kv(w2).vm as unknown as { toiO: (c: string) => void }).toiO('H')
    await flushPromises()
    expect(w2.find('.o').exists()).toBe(false)
    expect(nut(w2, '📍').classes()).not.toContain('on')
  })
})

// 22/11/2026 người dùng: "khi tắt chức năng theo ô, ấn vào dòng excel vẫn tự nhảy hình ảnh" — bấm dòng khác của cùng hồ sơ trong lưới
describe('ImageViewer — sang dòng khác', () => {
  beforeEach(() => {
    localStorage.clear()
    sessionStorage.clear()
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(500)
    vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(700)
  })
  afterEach(() => { vi.restoreAllMocks(); document.body.innerHTML = '' })

  /** Mở dòng 1, sang trang 2, xoay, phóng, mở bảng Văn bản — rồi đổi dòng như trang làm: ID đổi trước, danh sách trang (mảng mới) về sau. */
  async function xemDo(tat: boolean) {
    const w = mount(Vo, { global, attachTo: document.body,
      props: { trang: TRANG, idDong: 'HS1#1', idHoSo: 'HS1', khoaNho: 'gtdd_viewer:thu', viTri: VI_TRI } })
    await flushPromises()
    if (tat) await nut(w, '📍').trigger('click')
    await nut(w, '▶').trigger('click')
    await nut(w, '⟳').trigger('click')
    await flushPromises()
    ;(kv(w).vm as unknown as { lam: (a: string) => void }).lam('in')
    await nut(w, 'Văn bản').trigger('click')
    await flushPromises()
    return w
  }
  const kieu = (w: ReturnType<typeof gan>) => ({ nhan: w.find('.nhan').text(), hop: (w.find('.hop').element as HTMLElement).style.transform,
    xoay: (w.find('.anh').element as HTMLElement).style.transform, vanBan: w.find('.van-ban').exists() })
  async function sangDong(w: ReturnType<typeof gan>, idDong: string, idHoSo: string) {
    await w.setProps({ idDong, idHoSo })
    await flushPromises()
    await w.setProps({ trang: TRANG.map(t => ({ ...t })) })
    await flushPromises()
  }

  it('📍 tắt, dòng khác cùng hồ sơ: giữ trang, phóng, vị trí, góc xoay, bảng Văn bản', async () => {
    const w = await xemDo(true)
    const truoc = kieu(w)
    expect(truoc).toMatchObject({ nhan: 'GCN 2/2', xoay: 'rotate(90deg)', vanBan: true })
    await sangDong(w, 'HS1#2', 'HS1')
    expect(kieu(w)).toEqual(truoc)
    await sangDong(w, 'HS1#1', 'HS1')
    expect(kieu(w)).toEqual(truoc)
  })

  it('📍 tắt, phóng ảnh trong lúc trang của dòng mới chưa về: giữ chỗ vừa phóng', async () => {
    const w = await xemDo(true)
    await w.setProps({ idDong: 'HS1#2', idHoSo: 'HS1' })
    ;(kv(w).vm as unknown as { lam: (a: string) => void }).lam('in')
    await flushPromises()
    const truoc = kieu(w)
    await w.setProps({ trang: TRANG.map(t => ({ ...t })) })
    await flushPromises()
    expect(kieu(w)).toEqual(truoc)
  })

  it('📍 tắt, sang hồ sơ khác: về trang đầu cùng loại giấy, vừa khung', async () => {
    const w = await xemDo(true)
    await sangDong(w, 'HS2#1', 'HS2')
    expect(kieu(w)).toEqual({ nhan: 'GCN 1/2', hop: 'translate(0px,0px) scale(0.5)', xoay: 'rotate(0deg)', vanBan: false })
  })

  it('📍 bật: sang dòng khác cùng hồ sơ như trước — trang đầu cùng loại giấy, vừa khung', async () => {
    const w = await xemDo(false)
    await sangDong(w, 'HS1#2', 'HS1')
    expect(kieu(w)).toEqual({ nhan: 'GCN 1/2', hop: 'translate(0px,0px) scale(0.5)', xoay: 'rotate(0deg)', vanBan: false })
  })

  // 22/11/2026: bấm ô của dòng KHÁC — toiO gọi ngay khi dòng đổi, lúc ảnh + vị trí ô của dòng đó chưa về (trước đó ảnh về trang đầu, bấm lần hai mới tới)
  const toiO = (w: ReturnType<typeof gan>, c: string) => (kv(w).vm as unknown as { toiO: (c: string) => void }).toiO(c)
  const khung = (w: ReturnType<typeof gan>) => { const o = w.find('.o'); return o.exists() ? (o.element as HTMLElement).style.top : '' }
  const VI_TRI_2 = { H: { k: 'a.pdf#2', bbox: [0.1, 0.5, 0.5, 0.6] }, E: { k: 'a.pdf#1', bbox: [0.1, 0.7, 0.5, 0.8] } }
  const trangVe = (w: ReturnType<typeof gan>, viTri: Record<string, unknown>) => w.setProps({ trang: TRANG.map(t => ({ ...t })), viTri } as never)

  it('📍 bật, bấm ô của dòng khác: đợi ảnh dòng đó về rồi tới đúng ô; trong lúc đợi ảnh đứng yên', async () => {
    const w = gan()
    await flushPromises()
    toiO(w, 'H')
    await flushPromises()
    const truoc = kieu(w)
    expect(khung(w)).toBe('274.4px')
    await w.setProps({ idDong: 'HS1#2' })
    toiO(w, 'H')
    await flushPromises()
    expect(kieu(w)).toEqual(truoc)                                              // chưa về: không nhảy về trang đầu
    expect(khung(w)).toBe('')                                                   // khung đỏ của dòng trước thì bỏ
    await trangVe(w, VI_TRI_2)
    await flushPromises()
    expect(kieu(w).nhan).toBe('GCN 2/2')
    expect(khung(w)).toBe('694.4px')
  })

  it('📍 bật, bấm hai ô liền của dòng khác lúc ảnh chưa về: tới ô bấm sau', async () => {
    const w = gan()
    await flushPromises()
    await w.setProps({ idDong: 'HS1#2' })
    toiO(w, 'H')
    toiO(w, 'E')
    await trangVe(w, VI_TRI_2)
    await flushPromises()
    expect(kieu(w).nhan).toBe('GCN 1/2')
    expect(khung(w)).toBe('974.4px')
  })

  it('📍 bật, đã bấm ô rồi lại sang dòng nữa không bấm ô: không tới ô bấm trước', async () => {
    const w = gan()
    await flushPromises()
    await w.setProps({ idDong: 'HS1#2' })
    toiO(w, 'H')
    await w.setProps({ idDong: 'HS1#3' })
    await trangVe(w, VI_TRI_2)
    await flushPromises()
    expect(kieu(w).nhan).toBe('GCN 1/2')
    expect(khung(w)).toBe('')
  })
})
