// Khung Lịch sử + Hoàn tác của hồ sơ Tiếp nhận (CN-11, 29/11/2026): phần thuần lich-su-ho-so.ts và LichSuHoSo.vue dựng thật bằng Nuxt UI,
// máy chủ giả (trungTam.get / post).
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import ui from '@nuxt/ui/vue-plugin'
import OverlayProvider from '@nuxt/ui/components/OverlayProvider.vue'
import { TooltipProvider } from 'reka-ui'
import { trungTam } from '../src/api/trung-tam'
import LichSuHoSo from '../src/components/tiep_nhan/LichSuHoSo.vue'
import { cauHoiHoanTac, cauViec, type LichSuHoSoTt, nguoiLam } from '../src/components/tiep_nhan/lich-su-ho-so'
import type { HoSoTt } from '../src/components/tiep_nhan/trung-tam'

vi.mock('../src/api/trung-tam', async goc => {
  const m = await goc<typeof import('../src/api/trung-tam')>()
  return { ...m, trungTam: { ...m.trungTam, get: vi.fn(), post: vi.fn() } }
})
const doc = vi.mocked(trungTam.get)
const gui = vi.mocked(trungTam.post)

const LS: LichSuHoSoTt = {
  thao_tac: [
    { luot: 'b', luc: '2026-11-29T09:10:00+07:00', ai: 'Lan', tu_dong: false, da_hoan_tac: false, hoan_tac_duoc: true,
      viec: [{ hanh_dong: 'xoay_trang', ten: 'Xoay trang', chi_tiet: 'GCN 1 · 90°' }] },
    { luot: 'a', luc: '2026-11-29T09:00:00+07:00', ai: '', tu_dong: true, da_hoan_tac: true, hoan_tac_duoc: false,
      viec: [{ hanh_dong: 'goi_y_ma', ten: 'Tự đọc mã bìa', chi_tiet: '' }] },
  ],
  hoan_tac: { luot: 'b', ten: 'Xoay trang' }, ly_do: '',
}
const HS = { id: 7, ma: 'AB 12345678', rev: 4 } as HoSoTt

describe('lich-su-ho-so.ts', () => {
  it('chữ hiện', () => {
    expect(cauViec({ hanh_dong: 'x', ten: 'Xoay trang', chi_tiet: 'GCN 1 · 90°' })).toBe('Xoay trang · GCN 1 · 90°')
    expect(cauViec({ hanh_dong: 'huy', ten: 'Hủy', chi_tiet: '' })).toBe('Hủy')
    expect([nguoiLam({ ai: 'Lan', tu_dong: false }), nguoiLam({ ai: '', tu_dong: true }), nguoiLam({ ai: '', tu_dong: false })])
      .toEqual(['Lan', 'Máy chủ', 'Không rõ'])
    expect(cauHoiHoanTac('Xoay trang')).toBe('Hoàn tác "Xoay trang"? Hồ sơ trở về đúng như trước thao tác đó.')
  })
})

describe('LichSuHoSo.vue', () => {
  afterEach(() => { document.body.innerHTML = ''; vi.clearAllMocks() })
  function dung() {
    const mo = ref(true)
    const xong = vi.fn()
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => null } }] })
    const Vo = defineComponent({ setup: () => () => h(TooltipProvider, null, () => [
      h(LichSuHoSo, { open: mo.value, 'onUpdate:open': (v: boolean) => { mo.value = v }, hoSo: HS, onDaHoanTac: xong }),
      h(OverlayProvider)]) })
    return { w: mount(Vo, { global: { plugins: [router, ui] }, attachTo: document.body }), xong }
  }
  const chu = () => document.body.textContent ?? ''
  const nut = (nhan: string) => [...document.body.querySelectorAll<HTMLButtonElement>('button')].find(b => b.textContent?.trim() === nhan)
  const cho = (dk: () => unknown) => vi.waitFor(() => { if (!dk()) throw new Error('chưa') })

  it('liệt kê thao tác, hoàn tác sau khi hỏi lại', async () => {
    doc.mockResolvedValue(LS)
    gui.mockResolvedValue({})
    const { w, xong } = dung()
    await cho(() => chu().includes('Xoay trang · GCN 1 · 90°'))
    expect(doc).toHaveBeenCalledWith('/api/v1/tiep-nhan/7/lich-su')
    expect(chu()).toContain('Máy chủ')
    expect(chu()).toContain('Đã hoàn tác')
    expect(chu()).toContain('09:10 29/11/2026')
    expect(document.querySelectorAll('[data-thao-tac]').length).toBe(2)
    nut('Hoàn tác')!.click()
    await cho(() => chu().includes(cauHoiHoanTac('Xoay trang')))
    const nuts = [...document.body.querySelectorAll<HTMLButtonElement>('button')].filter(b => b.textContent?.trim() === 'Hoàn tác')
    nuts[nuts.length - 1].click()                                     // nút của hộp hỏi
    await cho(() => gui.mock.calls.length)
    expect(gui).toHaveBeenCalledWith('/api/v1/tiep-nhan/7/hoan-tac', { luot: 'b', rev: 4 })
    await cho(() => xong.mock.calls.length)
    w.unmount()
  })

  it('không hoàn tác được: nút mờ, hiện lý do', async () => {
    doc.mockResolvedValue({ ...LS, hoan_tac: null, ly_do: 'Hồ sơ đã chuyển vào OCR — không hoàn tác được (Thu hồi nếu cần sửa).' })
    const { w } = dung()
    await cho(() => chu().includes('Hồ sơ đã chuyển vào OCR'))
    expect(nut('Hoàn tác')!.disabled).toBe(true)
    w.unmount()
  })
})
