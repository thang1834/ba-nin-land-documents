// Khối "Địa bàn làm việc" của thanh bên (11/11/2026, người dùng: "làm lại UI UX chỗ này cho hợp lí hơn — ví dụ Bắc Ninh giờ là thành
// phố rồi"): một khung ba dòng, chữ trước ô là cấp đơn vị THẬT máy chủ trả (cap_tinh / cap_xa), chưa biết thì chữ chung; tên truy cập
// của ba ô vẫn là tên chung; nút ＋ / ✎ chỉ có biểu tượng kèm tên truy cập. Dựng thật bằng plugin Nuxt UI, máy chủ giả.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { TooltipProvider } from 'reka-ui'
import ui from '@nuxt/ui/vue-plugin'
import { api } from '../src/api/client'
import { trangThai, type NguCanh } from '../src/api/trang-thai'
import { chuThon, chuTinh, chuXa, NHAN_THON, NHAN_TINH, NHAN_XA } from '../src/components/chung/cap-don-vi'
import DiaBanPicker from '../src/components/chung/DiaBanPicker.vue'

vi.mock('../src/api/viec', () => ({ useViec: () => ({ tt: null }) }))

const NC: NguCanh = { dia_ban: 'bac_ninh/cam_ly', ten_tinh: 'Bắc Ninh', ten_xa: 'Cẩm Lý', tdp: 'Hố Trúc', co_o_thon: true,
  co_o_dia_ban: true, tieu_de_tab: 'GTDD', dang_chay: false }
const db = (ma: string, ten_xa: string, cap_tinh: string, cap_xa: string) =>
  ({ ma, tinh: ma.split('/')[0], ten_tinh: 'Bắc Ninh', ten_xa, cap_tinh, cap_xa })

function dung(ds: ReturnType<typeof db>[], nc: NguCanh = NC, coThon = true) {
  vi.spyOn(api, 'get').mockImplementation(((url: string) => Promise.resolve(
    url.endsWith('/dia-ban/danh-sach') ? { ds, loi: '', chua_chia_se: false }
      : url.endsWith('/dia-ban/khai-bao') ? { dong: 'Mã xã: 07519 · Đã làm: chưa khai' }
        : { lua_chon: ['An Đức', 'Hố Trúc'] })) as typeof api.get)
  trangThai.nguCanh = nc
  const Vo = defineComponent({ render: () => h(TooltipProvider, null, { default: () => h(DiaBanPicker, { coThon }) }) })
  return mount(Vo, { global: { plugins: [ui] }, attachTo: document.body })
}
const chuCap = (w: ReturnType<typeof dung>) => w.findAll('.gtdd-db__cap').map(x => x.text())
const tenO = (w: ReturnType<typeof dung>) => w.findAll('.gtdd-db__o').map(x => x.attributes('aria-label'))

beforeEach(() => { vi.restoreAllMocks(); trangThai.nguCanh = null })

describe('chữ cấp đơn vị (cap-don-vi)', () => {
  it('cấp thật khi máy chủ biết, chữ chung khi chưa biết; thôn theo cấp của địa bàn', () => {
    expect([chuTinh('Thành phố'), chuTinh('Tỉnh'), chuTinh(''), chuTinh(undefined)]).toEqual(['Thành phố', 'Tỉnh', 'Tỉnh / TP', 'Tỉnh / TP'])
    expect([chuXa('Xã'), chuXa('Phường'), chuXa('Đặc khu'), chuXa('')]).toEqual(['Xã', 'Phường', 'Đặc khu', NHAN_XA])
    expect([chuThon('Xã'), chuThon('Phường'), chuThon('Đặc khu'), chuThon(''), chuThon(null)]).toEqual(['Thôn', 'TDP', NHAN_THON, NHAN_THON, NHAN_THON])
  })
})

describe('DiaBanPicker — một khung ba dòng', () => {
  it('Cẩm Lý: Thành phố · Xã · Thôn; ba ô giữ tên truy cập chung; nút ＋ / ✎ có tên; dòng phụ Mã xã dưới khung', async () => {
    const w = dung([db('bac_ninh/cam_ly', 'Cẩm Lý', 'Thành phố', 'Xã'), db('bac_ninh/viet_yen', 'Việt Yên', 'Thành phố', '')])
    await flushPromises()
    expect(w.findAll('.gtdd-db').length).toBe(1)
    expect(w.findAll('.gtdd-db > .gtdd-db__dong').length).toBe(3)
    expect(chuCap(w)).toEqual(['Thành phố', 'Xã', 'Thôn'])
    expect(tenO(w)).toEqual([NHAN_TINH, NHAN_XA, NHAN_THON])
    expect(w.find('.gtdd-db').text()).toContain('Bắc Ninh')
    expect(w.find('.gtdd-db').text()).toContain('Cẩm Lý')
    expect(w.find('.gtdd-db').text()).toContain('Hố Trúc')
    expect(w.find('button[aria-label="Thêm địa bàn"]').exists()).toBe(true)
    expect(w.find('button[aria-label="Danh sách thôn / TDP"]').exists()).toBe(true)
    expect(w.find('button[aria-label="Thêm địa bàn"]').text()).toBe('')            // chỉ biểu tượng
    expect(w.text()).toContain('Mã xã: 07519 · Đã làm: chưa khai')
    expect(w.find('.gtdd-db').text()).not.toContain('Mã xã')                       // dòng phụ nằm ngoài khung
    w.unmount()
  })

  it('địa bàn chưa cấu hình cấp: chữ chung; phường → TDP; trang không có ô thôn → hai dòng', async () => {
    const w = dung([db('t/p', 'p', '', '')], { ...NC, dia_ban: 't/p' })
    await flushPromises()
    expect(chuCap(w)).toEqual(['Tỉnh / TP', NHAN_XA, NHAN_THON])
    w.unmount()
    const w2 = dung([db('bac_ninh/viet_yen', 'Việt Yên', 'Thành phố', 'Phường')], { ...NC, dia_ban: 'bac_ninh/viet_yen', tdp: '' })
    await flushPromises()
    expect(chuCap(w2)).toEqual(['Thành phố', 'Phường', 'TDP'])
    expect(w2.find('.gtdd-db').text()).toContain('(cả xã)')
    w2.unmount()
    const w3 = dung([db('bac_ninh/cam_ly', 'Cẩm Lý', 'Thành phố', 'Xã')], NC, false)
    await flushPromises()
    expect(chuCap(w3)).toEqual(['Thành phố', 'Xã'])
    expect(w3.find('button[aria-label="Danh sách thôn / TDP"]').exists()).toBe(false)
    w3.unmount()
  })
})
