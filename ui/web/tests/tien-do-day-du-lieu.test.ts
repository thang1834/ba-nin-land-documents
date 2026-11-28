// Nút Đẩy dữ liệu từ máy quản trị ở trang Tiến độ (components/tien_do/DayDuLieu.vue, 28/11/2026 — CN-4): chỉ quản trị viên thấy; bấm là
// xếp việc day_len cho địa bàn đang xem (kèm tên máy đang mở app); việc đang mở rồi thì báo, không lỗi.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { TooltipProvider } from 'reka-ui'
import ui from '@nuxt/ui/vue-plugin'
import DayDuLieu from '../src/components/tien_do/DayDuLieu.vue'
import * as MT from '../src/components/may_tho/may-tho'
import * as TT from '../src/api/trung-tam'
import * as TB from '../src/api/thong-bao'

vi.mock('../src/components/may_tho/may-tho', async goc => ({
  ...(await goc<typeof import('../src/components/may_tho/may-tho')>()), xepDayLen: vi.fn(),
}))
vi.mock('../src/api/trung-tam', async goc => {
  const g = await goc<typeof import('../src/api/trung-tam')>()
  return { ...g, trungTam: { ...g.trungTam, get: vi.fn() } }
})
vi.mock('../src/api/thong-bao', async goc => ({ ...(await goc<typeof import('../src/api/thong-bao')>()), thongBao: vi.fn() }))
vi.mock('../src/components/tien_do/nguon', () => ({ idDiaBan: () => 5 }))
vi.mock('../src/api/app-ba-nin', () => ({ tenMay: async () => 'MAY-A' }))

const Vo = defineComponent({ render: () => h(TooltipProvider, null, () => h(DayDuLieu)) })
const nut = () => [...document.body.querySelectorAll('button')].find(b => b.textContent?.trim() === 'Đẩy dữ liệu từ máy quản trị')
async function dung(vai: string) {
  vi.mocked(TT.trungTam.get).mockResolvedValue({ nguoi: { vai } })
  const w = mount(Vo, { global: { plugins: [ui] }, attachTo: document.body })
  await flushPromises()
  return w
}
afterEach(() => { vi.clearAllMocks(); document.body.innerHTML = '' })
enableAutoUnmount(afterEach)

describe('DayDuLieu — nút Đẩy dữ liệu từ máy quản trị', () => {
  it('người không phải quản trị viên: không có nút', async () => {
    await dung('nhan_vien')
    expect(nut()).toBeUndefined()
  })

  it('quản trị viên bấm: xếp việc đẩy cho địa bàn đang xem kèm tên máy; việc đang mở rồi thì báo "đang chờ hoặc đang chạy"', async () => {
    const viec = { id: 3, loai: 'day_len' } as MT.ViecTho
    vi.mocked(MT.xepDayLen).mockResolvedValueOnce({ viec, daCo: false }).mockResolvedValueOnce({ viec, daCo: true })
    await dung('admin')
    nut()!.click()
    await vi.waitFor(() => expect(TB.thongBao).toHaveBeenCalledTimes(1))
    expect(MT.xepDayLen).toHaveBeenCalledWith(5, 'MAY-A')
    expect(vi.mocked(TB.thongBao).mock.calls[0]).toEqual([expect.stringContaining('Đã xếp việc đẩy dữ liệu'), 'success'])
    nut()!.click()
    await vi.waitFor(() => expect(TB.thongBao).toHaveBeenCalledTimes(2))
    expect(vi.mocked(TB.thongBao).mock.calls[1]).toEqual([expect.stringContaining('đang chờ hoặc đang chạy rồi'), 'info'])
  })
})
