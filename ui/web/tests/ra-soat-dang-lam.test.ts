// Rà soát OCR — ai đang làm hồ sơ nào (components/ra_soat_ocr/dang-lam.ts, 20/11/2026): gom tên theo phiên / hồ sơ, nhãn, vòng gửi lên máy
// chủ trung tâm (PUT / DELETE /api/v1/dia-ban/{id}/dang-lam), rời trang bằng fetch keepalive. Dữ liệu giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { TooltipProvider } from 'reka-ui'
import ui from '@nuxt/ui/vue-plugin'
import { _datMoiTruong } from '../src/api/trung-tam'
import AvatarDangLam from '../src/components/ra_soat_ocr/AvatarDangLam.vue'
import { datPhienWeb } from '../src/api/web'
import {
  chuCai, GOM_MS, gopTen, mauNguoi, NHIP_MS, nhomNguoi, roiKhiDong, taoDangLam, type NguoiDangLam,
} from '../src/components/ra_soat_ocr/dang-lam'

const n = (ten: string, phien: string, ma: string, bang = 'ra_soat.xlsx', id = 1): NguoiDangLam =>
  ({ nguoi_dung_id: id, ten, phien_ocr_id: 3, phien, bang, ma_ho_so: ma, ma_dong: `${ma}#1` })

describe('gom tên', () => {
  const ds = [n('An', 'p1', 'HS1'), n('An', 'p1', 'HS2'), n('Bình', 'p1', 'HS1', 'ra_soat.xlsx', 2), n('Cúc', 'p2', 'HS9', 'ra_soat.xlsx', 3),
    n('Dung', 'p1', 'HS1', 'phu.xlsx', 4)]
  it('theo phiên: mỗi người một mục, hai tab gộp hồ sơ', () => {
    expect(nhomNguoi(ds, x => x.phien === 'p1')).toEqual([
      { id: 1, ten: 'An', ho_so: ['HS1', 'HS2'] }, { id: 2, ten: 'Bình', ho_so: ['HS1'] }, { id: 4, ten: 'Dung', ho_so: ['HS1'] }])
    expect(nhomNguoi(ds, x => x.phien === 'p3')).toEqual([])
  })
  it('theo hồ sơ: chỉ đúng phiên + bảng đang xem', () => {
    expect(nhomNguoi(ds, x => x.phien === 'p1' && x.bang === 'ra_soat.xlsx' && x.ma_ho_so === 'HS1').map(x => x.ten)).toEqual(['An', 'Bình'])
  })
  it('nhãn, màu', () => {
    expect(gopTen(['An'])).toBe('An')
    expect(gopTen(['An', 'Bình', 'Cúc', 'Dung'])).toBe('An, Bình +2')
    expect(mauNguoi(3)).toBe(mauNguoi(11))
    expect(mauNguoi(1)).not.toBe(mauNguoi(2))
    expect([chuCai('Nguyễn Văn an'), chuCai(' Dương dz '), chuCai('bisa15'), chuCai('')]).toEqual(['A', 'D', 'B', '?'])
  })
})

describe('AvatarDangLam (hình tròn kiểu Google Docs cạnh nhãn Phiên / Hồ sơ)', () => {
  const dung = (nguoi: { id: number; ten: string; ho_so: string[] }[]) => mount(defineComponent({
    setup: () => () => h(TooltipProvider, null, () => h(AvatarDangLam, { nguoi, cau: (x: { ten: string }) => `${x.ten} đang mở` })),
  }), { global: { plugins: [ui] } })
  it('không ai → không dựng gì', () => {
    expect(dung([]).find('[aria-label]').exists()).toBe(false)
  })
  it('mỗi người một hình chữ cái đầu, tên ở aria-label; quá 3 người thì hình thứ ba là +N', () => {
    const a = dung([{ id: 1, ten: 'Dương dz', ho_so: ['HS1'] }, { id: 2, ten: 'Bình', ho_so: ['HS2'] }])
    const hinh = a.findAll('span[aria-label]')
    expect(hinh.map(x => x.text())).toEqual(['D', 'B'])
    expect(hinh[0]!.attributes('aria-label')).toBe('Dương dz đang mở')
    const b = dung([1, 2, 3, 4, 5].map(id => ({ id, ten: `N${id}`, ho_so: [] })))
    expect(b.findAll('span[aria-label]').map(x => x.text())).toEqual(['N', 'N', '+3'])
  })
})

function datBase(href: string | null) {                 // bản web: trang dưới /lam-viec/ (la-web.ts) — phiên lấy từ datPhienWeb
  document.head.querySelectorAll('base').forEach(b => b.remove())
  if (href) {
    const b = document.createElement('base')
    b.href = href
    document.head.prepend(b)
  }
}

describe('gửi lên máy chủ trung tâm', () => {
  interface Goi { duong: string; method: string; than: unknown; keepalive: boolean }
  let goi: Goi[]
  let tra: NguoiDangLam[]
  beforeEach(() => {
    vi.useFakeTimers()
    datBase('/lam-viec/')
    datPhienWeb('phien-web', 'a@gmail.com')
    goi = []
    tra = [n('Bình', 'p1', 'HS1', 'ra_soat.xlsx', 2)]
    _datMoiTruong(async (url, init) => {
      const u = new URL(String(url))
      goi.push({ duong: u.pathname + u.search, method: init?.method ?? 'GET', keepalive: !!init?.keepalive,
        than: typeof init?.body === 'string' ? JSON.parse(init.body) : undefined })
      return init?.method === 'DELETE' ? new Response(null, { status: 204 })
        : new Response(JSON.stringify({ nguoi: tra }), { status: 200, headers: { 'Content-Type': 'application/json' } })
    }, null)
  })
  afterEach(() => {
    vi.useRealTimers()
    datPhienWeb(null)
    datBase(null)
  })

  it('gửi hồ sơ đang mở, nhắc lại theo nhịp, đổi địa bàn xóa mục cũ, dừng thì xóa mục và danh sách rỗng', async () => {
    let dia: number | null = 7
    const vt = { phien_ocr_id: 3, bang: 'ra_soat.xlsx', ma_ho_so: 'HS1', ma_dong: 'HS1#1' }
    const nhan = vi.fn()
    const dl = taoDangLam({ diaBanId: () => dia, viTri: () => vt, nhan })
    dl.batDau()
    await vi.advanceTimersByTimeAsync(GOM_MS)
    expect(goi).toEqual([{ duong: '/api/v1/dia-ban/7/dang-lam', method: 'PUT', keepalive: false, than: { tab: dl.tab, ...vt } }])
    expect(nhan).toHaveBeenLastCalledWith(tra)
    await vi.advanceTimersByTimeAsync(NHIP_MS)
    expect(goi.length).toBe(2)
    // bấm qua nhiều dòng liền: gom một lần gửi
    dl.guiNgay(); dl.guiNgay(); dl.guiNgay()
    await vi.advanceTimersByTimeAsync(GOM_MS)
    expect(goi.length).toBe(3)
    dia = 8
    dl.guiNgay()
    await vi.advanceTimersByTimeAsync(GOM_MS)
    expect(goi.slice(3).map(g => `${g.method} ${g.duong}`)).toEqual([
      `DELETE /api/v1/dia-ban/7/dang-lam?tab=${dl.tab}`, 'PUT /api/v1/dia-ban/8/dang-lam'])
    dl.dung()
    await vi.advanceTimersByTimeAsync(NHIP_MS * 2)
    expect(goi.slice(5).map(g => `${g.method} ${g.duong}`)).toEqual([`DELETE /api/v1/dia-ban/8/dang-lam?tab=${dl.tab}`])
    expect(nhan).toHaveBeenLastCalledWith([])
  })

  it('không làm trên máy chủ trung tâm (địa bàn null) → không gửi gì', async () => {
    const nhan = vi.fn()
    const dl = taoDangLam({ diaBanId: () => null, viTri: () => null, nhan })
    dl.batDau()
    await vi.advanceTimersByTimeAsync(NHIP_MS * 2)
    expect(goi).toEqual([])
    expect(nhan).toHaveBeenLastCalledWith([])
    dl.dung()
  })

  it('máy chủ lỗi (chưa có tuyến) → danh sách rỗng, nhịp sau thử lại', async () => {
    _datMoiTruong(async () => new Response('{}', { status: 404 }), null)
    const nhan = vi.fn()
    const dl = taoDangLam({ diaBanId: () => 7, viTri: () => null, nhan })
    dl.batDau()
    await vi.advanceTimersByTimeAsync(GOM_MS)
    expect(nhan).toHaveBeenLastCalledWith([])
    dl.dung()
  })

  it('rời trang: DELETE keepalive kèm phiên', () => {
    const f = vi.fn(async () => new Response(null, { status: 204 }))
    expect(roiKhiDong(null, 't', { may_chu: 'https://x', phien: 'p', ban: '' }, f as unknown as typeof fetch)).toBe(false)
    expect(roiKhiDong(7, 't', null, f as unknown as typeof fetch)).toBe(false)
    expect(roiKhiDong(7, 't 1', { may_chu: 'https://x', phien: 'p', ban: '0.9' }, f as unknown as typeof fetch)).toBe(true)
    expect(f).toHaveBeenCalledWith('https://x/api/v1/dia-ban/7/dang-lam?tab=t%201',
      { method: 'DELETE', keepalive: true, headers: { Authorization: 'Bearer p', 'X-BaNin-Ban': '0.9' } })
  })
})
