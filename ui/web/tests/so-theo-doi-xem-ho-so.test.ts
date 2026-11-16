// Hộp Xem hồ sơ của trang Sổ theo dõi trên máy chủ trung tâm (XemHoSo.vue — 17/11/2026): mở hộp là hỏi hồ sơ của dòng, file đầu (GCN)
// tải bằng fetch có header phiên rồi vào khung bằng URL blob; nhiều file thì chọn bằng thẻ, file đã tải không tải lại; máy chủ báo lỗi
// thì hiện nguyên câu. Dựng thật bằng plugin Nuxt UI, máy chủ giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import ui from '@nuxt/ui/vue-plugin'
import { TooltipProvider } from 'reka-ui'
import { _datMoiTruong } from '../src/api/trung-tam'
import XemHoSo from '../src/components/so_theo_doi/XemHoSo.vue'

const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '100' }
const json = (than: unknown, status = 200) => new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
const HS = { ma: 'AB 000123', phien: 'ocr_thon_a', tep: [{ id: 41, ten: 'AB 000123 - GCN.pdf', so_trang: 4, co: 3 * 1024 * 1024 },
  { id: 42, ten: 'AB 000123 - GT.pdf', so_trang: 2, co: 1024 * 1024 }] }

function datFetch(tra: (duong: string) => Response) {
  const goi: { duong: string; phien: string }[] = []
  _datMoiTruong(async (url, init) => {
    const duong = String(url).replace(PHIEN.may_chu, '')
    goi.push({ duong, phien: (init?.headers as Record<string, string>).Authorization ?? '' })
    return tra(duong)
  }, async () => PHIEN)
  return goi
}
function dung(dongId: number | null) {
  const id = ref(dongId)
  // UTooltip cần TooltipProvider (trong ứng dụng do UApp cấp)
  const Vo = defineComponent({ setup: () => () => h(TooltipProvider, null, () => h(XemHoSo, { dongId: id.value, onDong: () => { id.value = null } })) })
  return { id, w: mount(Vo, { global: { plugins: [ui], stubs: { RouterLink: true } }, attachTo: document.body }) }
}
const chu = () => document.body.textContent ?? ''
const khung = () => document.body.querySelector('iframe')
const the = () => [...document.body.querySelectorAll('[role="tab"]')] as HTMLElement[]

describe('XemHoSo — hộp Xem hồ sơ của Sổ theo dõi trên máy chủ trung tâm', () => {
  // happy-dom mặc định không nạp trang trong khung và in một lỗi cho mỗi khung: cho nạp, nhưng chặn ở chỗ đặt src (khung chỉ nạp
  // about:blank, không gọi mạng) — test đọc địa chỉ đã đặt từ đó
  const caiDat = (globalThis as unknown as { happyDOM: { settings: { enableIframePageLoading: boolean } } }).happyDOM.settings
  let src: string[] = []
  beforeEach(() => {
    src = []
    caiDat.enableIframePageLoading = true
    vi.spyOn(HTMLIFrameElement.prototype, 'src', 'set').mockImplementation(v => { src.push(v) })
  })
  afterEach(() => { vi.restoreAllMocks(); caiDat.enableIframePageLoading = false; document.body.replaceChildren() })

  it('nhiều file: mở file đầu, chọn file khác bằng thẻ, file đã tải không tải lại; đóng hộp thì trả URL blob', async () => {
    const tao = vi.spyOn(URL, 'createObjectURL').mockImplementation(() => `blob:gia-${tao.mock.calls.length}`)
    const tra = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
    const goi = datFetch(d => (d.endsWith('/ho-so') ? json(HS) : new Response('%PDF-1.4', { headers: { 'Content-Type': 'application/pdf' } })))
    const { id, w } = dung(7)
    await flushPromises()
    expect(goi.map(g => g.duong)).toEqual(['/api/v1/so-theo-doi/7/ho-so', '/api/v1/so-theo-doi/7/ho-so/tep/41'])
    expect(goi.every(g => g.phien === 'Bearer chuoi-phien')).toBe(true)              // tuyến cần phiên: tải bằng fetch, không gắn URL trần
    for (const cau of ['Hồ sơ AB 000123', 'Phiên ocr_thon_a', 'AB 000123 - GCN.pdf', 'AB 000123 - GT.pdf', '4 trang · 3 MB', 'Mở ở thẻ mới', 'Tải về']) expect(chu()).toContain(cau)
    expect([src, khung()?.getAttribute('title')]).toEqual([['blob:gia-1'], 'AB 000123 - GCN.pdf'])
    expect(the().map(t => t.textContent?.trim())).toEqual(['AB 000123 - GCN.pdf', 'AB 000123 - GT.pdf'])

    const vm = w.findComponent(XemHoSo).vm as unknown as { chon: string }
    vm.chon = '42'
    await flushPromises()
    expect(goi.at(-1)!.duong).toBe('/api/v1/so-theo-doi/7/ho-so/tep/42')
    expect([src.at(-1), khung()?.getAttribute('title'), chu().includes('2 trang · 1 MB')]).toEqual(['blob:gia-2', 'AB 000123 - GT.pdf', true])
    vm.chon = '41'
    await flushPromises()
    expect([goi.length, src]).toEqual([3, ['blob:gia-1', 'blob:gia-2', 'blob:gia-1']])   // file đã tải: không hỏi máy chủ lần nữa

    id.value = null                                                                  // đóng hộp
    await flushPromises()
    expect(tra.mock.calls.map(c => c[0]).sort()).toEqual(['blob:gia-1', 'blob:gia-2'])
    w.unmount()
  })

  it('một file: không có thẻ chọn; máy chủ chưa có hồ sơ / file thì hiện nguyên câu của máy chủ', async () => {
    vi.spyOn(URL, 'createObjectURL').mockImplementation(() => 'blob:gia')
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
    datFetch(d => (d.endsWith('/ho-so') ? json({ ...HS, tep: [HS.tep[0]] })
      : json({ loi: 'File này của hồ sơ chưa có trên máy chủ.', ma: 'chua_co_tep' }, 404)))
    const mot = dung(7)
    await flushPromises()
    expect([the().length, khung(), chu().includes('AB 000123 - GCN.pdf')]).toEqual([0, null, true])
    expect(chu()).toContain('File này của hồ sơ chưa có trên máy chủ.')
    mot.w.unmount()
    document.body.replaceChildren()

    datFetch(() => json({ loi: 'Chưa có hồ sơ CD 000001 trên máy chủ trung tâm: hồ sơ chưa OCR, hoặc mã gõ tay trong sổ sai.', ma: 'chua_co_ho_so' }, 404))
    const loi = dung(9)
    await flushPromises()
    expect(chu()).toContain('Chưa có hồ sơ CD 000001 trên máy chủ trung tâm')
    expect(khung()).toBeNull()
    loi.w.unmount()
    document.body.replaceChildren()

    const goi = datFetch(() => json(HS))
    const dong = dung(null)                                                          // hộp đóng: không hỏi máy chủ
    await flushPromises()
    expect([goi.length, chu().includes('Xem hồ sơ')]).toEqual([0, false])
    dong.w.unmount()
  })
})
