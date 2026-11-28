// Trang Chạy bước Excel trên bản web (components/may_tho/Buoc1TrungTam.vue), 18/11/2026: Bước 1 chạy NGAY trên máy chủ, không qua máy thợ —
// nhãn như trang trên máy (▶ Chạy, không còn chữ "máy thợ"; 28/11/2026 bỏ Bước 0 và thanh bước); bấm chạy là gửi việc và hiện khung đang chạy ngay; việc Bước 1 đang
// chạy → khung "Đang chạy … trên máy chủ" + Log (nhật ký máy chủ gửi dần) + ⏹ Dừng, nút chạy khóa; Dừng → hủy việc.
// Dựng thật bằng plugin Nuxt UI + OverlayProvider; lời gọi máy chủ (may-tho.ts) giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { TooltipProvider } from 'reka-ui'
import ui from '@nuxt/ui/vue-plugin'
import OverlayProvider from '@nuxt/ui/components/OverlayProvider.vue'
import Buoc1TrungTam from '../src/components/may_tho/Buoc1TrungTam.vue'
import * as MT from '../src/components/may_tho/may-tho'
import type { NguCanhBuoc1, ViecTho } from '../src/components/may_tho/may-tho'

vi.mock('../src/components/may_tho/may-tho', async goc => ({
  ...(await goc<typeof import('../src/components/may_tho/may-tho')>()),
  dsTep: vi.fn(), nguCanhBuoc1: vi.fn(), kiemBuoc1: vi.fn(), xepBuoc1: vi.fn(), dsViec: vi.fn(), nhatKyViec: vi.fn(), huyViec: vi.fn(),
}))
const gia = vi.mocked(MT)

const TEP = { duong: 'dau_vao/excel/TDP Thôn A.xlsx', sha256: 'a', co: 2048, phien_ban: 1, sua_luc: '2026-11-18T08:00:00+07:00' }
const NC: NguCanhBuoc1 = {
  danh_sach: [{ phien: 'p1', tdp: 'Thôn A', co: true }], tdp_theo_file: 'Thôn A', da_lam: { co: false, ten: '', sheet: '', so_ma: 0, so_thua: 0 },
}
const b1 = (trang_thai: ViecTho['trang_thai'], them: Partial<ViecTho> = {}): ViecTho =>
  ({ id: 9, loai: 'buoc_1', tham_so: { kieu: 'phan_loai', dot: 'p1' }, trang_thai, tien_do: 0, thong_bao: null, ket_qua: null, loi: null,
    qua_han: false, tao_luc: '2026-11-18T08:00:00+07:00', xong_luc: null, ...them })

const Trang = defineComponent({ render: () => h(Buoc1TrungTam, { diaBanId: 5 }) })
const Vo = defineComponent({ render: () => h(TooltipProvider, null, () => [h(RouterView), h(OverlayProvider)]) })
async function dung(choKiem = true) {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: Trang }, { path: '/so_theo_doi', component: Trang },
    { path: '/nhap_don', component: Trang }] })
  void router.push('/')
  await router.isReady()
  const w = mount(Vo, { global: { plugins: [router, ui] }, attachTo: document.body })
  await cho(() => gia.dsViec.mock.calls.length > 0 && (!choKiem || gia.kiemBuoc1.mock.calls.length > 0))
  await flushPromises()
  return w
}
const nut = (chu: string) => [...document.body.querySelectorAll<HTMLButtonElement>('button')].find(b => b.textContent?.trim() === chu)
async function cho(dk: () => boolean) {
  await vi.waitFor(() => { if (!dk()) throw new Error('chưa') }, { timeout: 3000 })
}

beforeEach(() => {
  gia.dsTep.mockImplementation(async (_id: number, tienTo: string) => (tienTo === MT.THU_MUC_EXCEL ? [TEP] : []))
  gia.nguCanhBuoc1.mockResolvedValue(NC)
  gia.kiemBuoc1.mockResolvedValue({ loi: '', truong: '', canh_bao: [], ghi_de: false })
  gia.dsViec.mockResolvedValue([])
  gia.nhatKyViec.mockResolvedValue({ nguon: '', tong: 0, dau: 1, dong: [], trang_thai: 'cho', tien_do: 0, thong_bao: '' })
})
afterEach(() => { vi.clearAllMocks(); document.body.innerHTML = '' })
enableAutoUnmount(afterEach)                                                         // không để hẹn giờ của trang chạy tiếp sau khi test xong

describe('Buoc1TrungTam — Bước 1 chạy trên máy chủ', () => {
  it('nhãn như trang trên máy, không còn máy thợ; bấm ▶ Chạy là gửi việc và hiện khung đang chạy ngay', async () => {
    gia.xepBuoc1.mockResolvedValue({ viec: b1('cho'), daCo: false })
    const w = await dung()
    expect(w.text()).toContain('Bước 1 — Gộp, lọc, phân loại')
    expect(w.text()).not.toContain('máy thợ')
    expect(nut('Xếp Bước 1 cho máy thợ')).toBeUndefined()
    gia.dsViec.mockResolvedValue([b1('cho')])                                        // máy chủ đã ghi việc khi trả lời
    nut('▶ Chạy')!.click()
    await cho(() => gia.xepBuoc1.mock.calls.length === 1)
    expect(gia.xepBuoc1.mock.calls[0]![1]).toMatchObject({ kieu: 'phan_loai', dot: 'p1', moi: TEP.duong, tdp: 'Thôn A' })
    await cho(() => w.text().includes('Đã gửi Bước 1 — Phân loại — chờ máy chủ bắt đầu chạy'))
    expect(nut('⏹ Dừng')).toBeDefined()
    expect(nut('▶ Chạy')!.disabled).toBe(true)
  })

  it('việc Bước 1 đang chạy: câu "Đang chạy … trên máy chủ", Log nhật ký máy chủ gửi dần; ⏹ Dừng → Xác nhận dừng hủy việc', async () => {
    gia.dsViec.mockResolvedValue([b1('dang_lam', { thong_bao: 'Máy chủ đang chạy Bước 1', bat_dau_luc: new Date().toISOString() })])
    gia.nhatKyViec.mockResolvedValue({ nguon: 'truc_tiep', tong: 2, dau: 1, trang_thai: 'dang_lam', tien_do: 0, thong_bao: 'Máy chủ đang chạy Bước 1',
      dong: [{ so: 1, chu: '[BƯỚC 1] Đọc file', lop: 'step' }, { so: 2, chu: '   ✓ dau_vao/excel/TDP Thôn A.xlsx: 2 dòng', lop: 'ok' }] })
    gia.huyViec.mockResolvedValue(b1('huy'))
    const w = await dung()
    await cho(() => w.text().includes('✓ dau_vao/excel/TDP Thôn A.xlsx: 2 dòng'))
    expect(w.text()).toContain('Đang chạy Bước 1 — Phân loại trên máy chủ')
    expect(gia.nhatKyViec).toHaveBeenCalledWith(9, 0)
    expect(nut('▶ Chạy')!.disabled).toBe(true)
    nut('⏹ Dừng')!.click()
    await cho(() => !!nut('Xác nhận dừng'))
    nut('Xác nhận dừng')!.click()
    await cho(() => gia.huyViec.mock.calls.length === 1)
    expect(gia.huyViec).toHaveBeenCalledWith(9)
  })

  it('22/11/2026: không còn ô phiên; phiên + TDP lấy từ máy chủ (một danh sách thì không có ô Tổ dân phố)', async () => {
    const w = await dung()
    expect(w.text()).not.toMatch(/[Pp]hiên/)
    expect(w.text()).not.toContain('Tổ dân phố')
    expect(w.text()).toContain('Đã có kết quả')
    expect(gia.nguCanhBuoc1).toHaveBeenLastCalledWith(5, TEP.duong)
    expect(gia.kiemBuoc1.mock.calls.at(-1)![1]).toMatchObject({ dot: 'p1', tdp: 'Thôn A' })
  })

  it('danh sách của nhiều tổ: tên file không khớp tổ nào thì phải chọn ở ô Tổ dân phố, nút ▶ Chạy khóa, không gửi gì', async () => {
    const hai = [{ phien: 'p2', tdp: 'Thôn B', co: true }, { phien: 'p1', tdp: 'Thôn A', co: true }]
    gia.nguCanhBuoc1.mockResolvedValue({ ...NC, danh_sach: hai, tdp_theo_file: '' })
    const w = await dung(false)
    await cho(() => w.text().includes('Chọn tổ dân phố ở ô Tổ dân phố đầu trang'))
    expect(w.text()).toContain('(chưa chọn)')
    expect(nut('▶ Chạy')!.disabled).toBe(true)
    expect(gia.kiemBuoc1).not.toHaveBeenCalled()
  })

  it('danh sách của nhiều tổ: tên file khớp một tổ thì ô Tổ dân phố theo tên file', async () => {
    const hai = [{ phien: 'p2', tdp: 'Thôn B', co: true }, { phien: 'p1', tdp: 'Thôn A', co: true }]
    gia.nguCanhBuoc1.mockResolvedValue({ ...NC, danh_sach: hai, tdp_theo_file: 'Thôn A' })
    const w = await dung()
    expect(w.text()).not.toContain('Chọn tổ dân phố ở ô')
    expect(gia.kiemBuoc1.mock.calls.at(-1)![1]).toMatchObject({ dot: 'p1', tdp: 'Thôn A' })
  })

  it('28/11/2026 (CN-4): Thêm tổ dân phố — ô Tổ dân phố mới + Mã phiên tự gợi ý, gửi đúng tdp / dot; tên trùng tổ đã có thì khóa', async () => {
    gia.xepBuoc1.mockResolvedValue({ viec: b1('cho', { tham_so: { kieu: 'phan_loai', dot: 'buoc_1_bich_dong', tdp: 'Bích Động' } }), daCo: false })
    const w = await dung()
    nut('Thêm tổ dân phố')!.click()
    await cho(() => w.text().includes('Tổ dân phố mới'))
    const go = async (o: HTMLInputElement, chu: string) => { o.value = chu; o.dispatchEvent(new Event('input')); await flushPromises() }
    const oTen = document.body.querySelector<HTMLInputElement>('input[placeholder="vd Bích Động"]')!
    await go(oTen, 'Thôn A')
    await cho(() => w.text().includes('Tổ "Thôn A" đã có danh sách phân loại'))
    expect(nut('▶ Chạy')!.disabled).toBe(true)
    await go(oTen, 'Bích Động')
    const oMa = [...document.body.querySelectorAll<HTMLInputElement>('input')].find(o => o.value === 'buoc_1_bich_dong')
    expect(oMa).toBeDefined()
    await cho(() => !nut('▶ Chạy')!.disabled && gia.kiemBuoc1.mock.calls.at(-1)![1].dot === 'buoc_1_bich_dong')
    expect(gia.kiemBuoc1.mock.calls.at(-1)![1]).toMatchObject({ kieu: 'phan_loai', dot: 'buoc_1_bich_dong', tdp: 'Bích Động' })
    nut('▶ Chạy')!.click()
    await cho(() => gia.xepBuoc1.mock.calls.length === 1)
    expect(gia.xepBuoc1.mock.calls[0]![1]).toMatchObject({ dot: 'buoc_1_bich_dong', tdp: 'Bích Động', moi: TEP.duong })
    await cho(() => !w.text().includes('Tổ dân phố mới'))                          // đã gửi: về ô Tổ dân phố (tổ mới chọn sẵn khi chạy xong)
  })

  it('28/11/2026: không còn Bước 0 — Kiểm tra / thanh bước; cảnh báo của máy chủ gom MỘT hộp vàng, mỗi câu một dòng', async () => {
    gia.kiemBuoc1.mockResolvedValue({ loi: '', truong: '', ghi_de: true,
      canh_bao: ['Danh sách phân loại đã có kết quả Bước 1 — sẽ bị ghi đè', 'Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp'] })
    const w = await dung()
    await cho(() => w.text().includes('sẽ bị ghi đè'))
    expect(w.text()).not.toContain('Kiểm tra')
    expect(w.text()).not.toContain('0 ·')
    expect(nut('▶ Chạy Bước 0 — Kiểm tra')).toBeUndefined()
    const hop = [...document.body.querySelectorAll('[data-slot="root"]')].filter(e => e.textContent?.includes('sẽ bị ghi đè'))
    expect(hop).toHaveLength(1)
    expect(hop[0]!.querySelectorAll('li')).toHaveLength(2)
    expect(nut('▶ Chạy')!.disabled).toBe(false)
  })

  it('máy chủ chưa có file Excel TDP: khung kéo thả mở sẵn, ▶ Chạy khóa kèm lý do ngắn cạnh nút', async () => {
    gia.dsTep.mockResolvedValue([])
    const w = await dung(false)
    await cho(() => w.text().includes('Tải file Excel TDP lên trước.'))
    expect(w.text()).toContain('Kéo thả file Excel TDP vào đây')
    expect(nut('▶ Chạy')!.disabled).toBe(true)
    expect(w.text()).not.toContain('Máy chủ chưa có file Excel TDP nào')
  })

  it('bảng Kết quả Bước 1: cột Nhóm + tên file, không hiện đường dẫn dot/ … / phan_loai/', async () => {
    const kq = (duong: string) => ({ ...TEP, duong })
    gia.dsTep.mockImplementation(async (_id: number, tienTo: string) => (tienTo === MT.THU_MUC_EXCEL ? [TEP]
      : [kq('dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx'), kq('dot/p1/phan_loai/theo_thon/An Đức phân loại đất.xlsx')]))
    const w = await dung()
    await cho(() => w.text().includes('An Đức phân loại đất.xlsx'))
    expect(w.text()).toContain('Theo thôn')
    expect(w.text()).not.toContain('phan_loai/theo_thon/')
    expect(nut('Mở danh sách phân loại')).toBeDefined()
  })
})
