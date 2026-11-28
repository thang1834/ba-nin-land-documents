// Trang Chạy bước OCR trên bản web (components/may_tho/Ocr4TrungTam.vue), 28/11/2026 — người dùng: "cải thiện ui ux phần này bỏ cái
// 4-ocr ở trên đi": không còn thanh bước; chưa chọn thôn thì không còn hộp đỏ "Bước 4 cần đơn vị OCR …" mà có ô Thôn cần OCR ngay trong
// khung (đổi thôn của ngữ cảnh như ô Địa bàn làm việc) và ▶ Chạy khóa kèm lý do ngắn. Dựng thật bằng plugin Nuxt UI; lời gọi máy chủ giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { TooltipProvider } from 'reka-ui'
import ui from '@nuxt/ui/vue-plugin'
import OverlayProvider from '@nuxt/ui/components/OverlayProvider.vue'
import Ocr4TrungTam from '../src/components/may_tho/Ocr4TrungTam.vue'
import * as MT from '../src/components/may_tho/may-tho'
import { datNguCanh, trangThai } from '../src/api/trang-thai'
import { nguCanhWeb, web } from '../src/api/web'

vi.mock('../src/components/may_tho/may-tho', async goc => ({
  ...(await goc<typeof import('../src/components/may_tho/may-tho')>()),
  tinhTrangOcr: vi.fn(), tinhTrangMayTho: vi.fn(), dsViec: vi.fn(), dsPhienTaoLai: vi.fn(), nhatKyViec: vi.fn(),
}))
const gia = vi.mocked(MT)

const DB = { id: 5, ma: 'hn/cam_ly', ten_tinh: 'Bắc Ninh', ten_xa: 'Cẩm Lý', cap_xa: 'Xã' }
const TT = { loai: 'gcn' as const, don_vi: 'Vũ Xá', phien: 'ocr_vu_xa', co_ho_so: true, co_the_ep: false,
  o_so: [{ nhan: 'Hồ sơ', gia_tri: 12 }, { nhan: 'Đã OCR', gia_tri: 0 }], cau: 'Đơn vị có 12 hồ sơ, 0 đã OCR — lần này OCR 12 hồ sơ.' }

const Trang = defineComponent({ render: () => h(Ocr4TrungTam, { diaBanId: 5 }) })
const Vo = defineComponent({ render: () => h(TooltipProvider, null, () => [h(RouterView), h(OverlayProvider)]) })
async function dung() {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: Trang }] })
  void router.push('/')
  await router.isReady()
  const w = mount(Vo, { global: { plugins: [router, ui] }, attachTo: document.body })
  await cho(() => gia.dsViec.mock.calls.length > 0 && gia.tinhTrangMayTho.mock.calls.length > 0)
  await flushPromises()
  return w
}
const nut = (chu: string) => [...document.body.querySelectorAll<HTMLButtonElement>('button')].find(b => b.textContent?.trim() === chu)
async function cho(dk: () => boolean) {
  await vi.waitFor(() => { if (!dk()) throw new Error('chưa') }, { timeout: 3000 })
}

beforeEach(() => {
  web.dsDiaBan = [DB]
  web.dsThon = ['Vũ Xá', 'Trung Tâm']
  datNguCanh(nguCanhWeb(DB, ''), false)
  gia.tinhTrangOcr.mockResolvedValue(TT)
  gia.tinhTrangMayTho.mockResolvedValue({ quan_tri: true, dich: null, cau: 'Chưa có máy thợ nào đang chạy.' } as unknown as MT.TinhTrangMayTho)
  gia.dsViec.mockResolvedValue([])
  gia.dsPhienTaoLai.mockResolvedValue([])
  gia.nhatKyViec.mockResolvedValue({ nguon: '', tong: 0, dau: 1, dong: [], trang_thai: 'cho', tien_do: 0, thong_bao: '' })
})
afterEach(() => { vi.clearAllMocks(); document.body.innerHTML = ''; localStorage.clear() })
enableAutoUnmount(afterEach)

describe('Ocr4TrungTam — bố cục 28/11/2026', () => {
  it('không còn thanh bước "4 · OCR"; chưa chọn thôn: ô Thôn cần OCR, không hộp đỏ, ▶ Chạy khóa kèm lý do ngắn', async () => {
    const w = await dung()
    expect(w.text()).toContain('Bước 4 — OCR hồ sơ quét')
    expect(w.text()).not.toContain('4 · OCR')
    expect(w.text()).not.toContain('Bước 4 cần đơn vị OCR')
    expect(w.text()).toContain('Thôn cần OCR')
    expect(w.text()).toContain('Chọn thôn cần OCR.')
    expect(nut('▶ Chạy')!.disabled).toBe(true)
    expect(nut('Đưa thư mục hồ sơ lên')).toBeDefined()
    expect(gia.tinhTrangOcr).not.toHaveBeenCalled()
  })

  it('thôn đã chọn (ngữ cảnh): đọc hồ sơ của thôn, hiện ô số + câu; đổi thôn trong ngữ cảnh thì đọc lại theo thôn mới', async () => {
    datNguCanh(nguCanhWeb(DB, 'Vũ Xá'), false)
    const w = await dung()
    await cho(() => w.text().includes('lần này OCR 12 hồ sơ'))
    expect(gia.tinhTrangOcr.mock.calls.at(-1)![1]).toMatchObject({ don_vi: 'Vũ Xá', loai: 'gcn' })
    expect(w.text()).not.toContain('Chọn thôn cần OCR.')
    datNguCanh(nguCanhWeb(DB, 'Trung Tâm'))
    await cho(() => gia.tinhTrangOcr.mock.calls.some(c => c[1].don_vi === 'Trung Tâm'))
    expect(trangThai.nguCanh?.tdp).toBe('Trung Tâm')
  })

  it('thôn chưa có hồ sơ: một dòng nhắc Đưa thư mục hồ sơ lên ở khối hồ sơ (không lặp lại cạnh nút ▶ Chạy)', async () => {
    datNguCanh(nguCanhWeb(DB, 'Vũ Xá'), false)
    gia.tinhTrangOcr.mockResolvedValue({ ...TT, co_ho_so: false, o_so: [], cau: '' })
    const w = await dung()
    await cho(() => w.text().includes('Đơn vị chưa có hồ sơ'))
    expect(w.text().split('Đơn vị chưa có hồ sơ').length - 1).toBe(1)
    expect(nut('▶ Chạy')!.disabled).toBe(true)
  })
})
