// Ô "Địa bàn làm việc" ở hàng đầu trang (ChonDiaBan — 12/11/2026, thay khối ở thanh bên): nút ghi xã · thôn đang làm; bấm mở khung ba
// dòng chỉ để CHỌN, chữ trước ô là cấp đơn vị THẬT máy chủ trả (cap_tinh / cap_xa), chưa biết thì chữ chung; tên truy cập của ba ô là
// tên chung; không có nút khai báo nào, cũng không có liên kết sang trang Quản trị địa bàn (kể cả bản quản trị). Dựng thật bằng plugin Nuxt UI,
// máy chủ giả.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ui from '@nuxt/ui/vue-plugin'
import { api } from '../src/api/client'
import { trangThai, type KhoiDong, type NguCanh, type Trang } from '../src/api/trang-thai'
import { chuThon, chuTinh, chuXa, NHAN_THON, NHAN_TINH, NHAN_XA } from '../src/components/chung/cap-don-vi'
import ChonDiaBan from '../src/components/chung/ChonDiaBan.vue'

vi.mock('../src/api/viec', () => ({ useViec: () => ({ tt: null }) }))

const NC: NguCanh = { dia_ban: 'bac_ninh/cam_ly', ten_tinh: 'Bắc Ninh', ten_xa: 'Cẩm Lý', tdp: 'Hố Trúc', co_o_thon: true,
  co_o_dia_ban: true, tieu_de_tab: 'GTDD', dang_chay: false }
const db = (ma: string, ten_xa: string, cap_tinh: string, cap_xa: string) =>
  ({ ma, tinh: ma.split('/')[0], ten_tinh: 'Bắc Ninh', ten_xa, cap_tinh, cap_xa })
const trang = (ma: string): Trang =>
  ({ ma, tieu_de: ma, nhom: '', bieu_tuong: 'help', duong_dan: `/${ma}`, mac_dinh: false, can_dia_ban: true, can_kho: true })

async function dung(ds: ReturnType<typeof db>[], nc: NguCanh = NC, quanTri = false) {
  vi.spyOn(api, 'get').mockImplementation(((url: string) => Promise.resolve(
    url.endsWith('/dia-ban/danh-sach') ? { ds, loi: '', chua_chia_se: false } : { lua_chon: ['An Đức', 'Hố Trúc'] })) as typeof api.get)
  trangThai.nguCanh = nc
  trangThai.khoiDong = { che_do_kho: 'local', trang: [trang('tien_do'), ...(quanTri ? [trang('quan_tri_dia_ban')] : [])] } as KhoiDong
  const w = mount(ChonDiaBan, { global: { plugins: [ui], stubs: { RouterLink: true } }, attachTo: document.body })
  await flushPromises()
  return w
}
async function mo(w: Awaited<ReturnType<typeof dung>>) {
  await w.find('button').trigger('click')
  await flushPromises()
  return [...document.body.querySelectorAll<HTMLElement>('.gtdd-cdb')].at(-1)!
}
const chuCap = (khung: HTMLElement) => [...khung.querySelectorAll('.gtdd-db__cap')].map(x => x.textContent?.trim())
const tenO = (khung: HTMLElement) => [...khung.querySelectorAll('.gtdd-db__o')].map(x => x.getAttribute('aria-label'))

beforeEach(() => { vi.restoreAllMocks(); trangThai.nguCanh = null; trangThai.khoiDong = null })

describe('chữ cấp đơn vị (cap-don-vi)', () => {
  it('cấp thật khi máy chủ biết, chữ chung khi chưa biết; thôn theo cấp của địa bàn', () => {
    expect([chuTinh('Thành phố'), chuTinh('Tỉnh'), chuTinh(''), chuTinh(undefined)]).toEqual(['Thành phố', 'Tỉnh', 'Tỉnh / TP', 'Tỉnh / TP'])
    expect([chuXa('Xã'), chuXa('Phường'), chuXa('Đặc khu'), chuXa('')]).toEqual(['Xã', 'Phường', 'Đặc khu', NHAN_XA])
    expect([chuThon('Xã'), chuThon('Phường'), chuThon('Đặc khu'), chuThon(''), chuThon(null)]).toEqual(['Thôn', 'TDP', NHAN_THON, NHAN_THON, NHAN_THON])
  })
})

describe('ChonDiaBan — ô ở hàng đầu trang', () => {
  it('nút ghi xã · thôn; khung ba dòng Thành phố · Xã · Thôn, chỉ chọn — không nút khai báo, bản người dùng không có liên kết quản trị', async () => {
    const w = await dung([db('bac_ninh/cam_ly', 'Cẩm Lý', 'Thành phố', 'Xã'), db('bac_ninh/viet_yen', 'Việt Yên', 'Thành phố', '')])
    expect(w.find('button').text()).toBe('Cẩm Lý · Hố Trúc')
    expect(w.find('button').attributes('aria-label')).toBe('Địa bàn làm việc: Cẩm Lý · Hố Trúc — bấm để đổi')
    const khung = await mo(w)
    expect(khung.querySelectorAll('.gtdd-db > .gtdd-db__dong').length).toBe(3)
    expect(chuCap(khung)).toEqual(['Thành phố', 'Xã', 'Thôn'])
    expect(tenO(khung)).toEqual([NHAN_TINH, NHAN_XA, NHAN_THON])
    for (const chu of ['Bắc Ninh', 'Cẩm Lý', 'Hố Trúc']) expect(khung.textContent).toContain(chu)
    for (const nut of ['Thêm địa bàn', 'Danh sách thôn / TDP', 'Khai báo địa bàn']) {
      expect(khung.querySelector(`[aria-label="${nut}"]`)).toBeNull()
    }
    expect(khung.textContent).not.toContain('Mã xã')
    expect(khung.innerHTML).not.toContain('quan_tri_dia_ban')                     // RouterLink là bản giả: xét đường dẫn của liên kết
    w.unmount()
  })

  it('địa bàn chưa cấu hình cấp: chữ chung; phường → TDP; bản không có ô thôn → hai dòng; bản quản trị cũng không có liên kết sang trang', async () => {
    const w = await dung([db('t/p', 'p', '', '')], { ...NC, dia_ban: 't/p', ten_xa: 'p' })
    expect(chuCap(await mo(w))).toEqual(['Tỉnh / TP', NHAN_XA, NHAN_THON])
    w.unmount()
    const w2 = await dung([db('bac_ninh/viet_yen', 'Việt Yên', 'Thành phố', 'Phường')], { ...NC, dia_ban: 'bac_ninh/viet_yen', ten_xa: 'Việt Yên', tdp: '' })
    expect(w2.find('button').text()).toBe('Việt Yên')
    const khung2 = await mo(w2)
    expect(chuCap(khung2)).toEqual(['Thành phố', 'Phường', 'TDP'])
    expect(khung2.textContent).toContain('(cả xã)')
    w2.unmount()
    const w3 = await dung([db('bac_ninh/cam_ly', 'Cẩm Lý', 'Thành phố', 'Xã')], { ...NC, co_o_thon: false }, true)
    const khung3 = await mo(w3)
    expect(chuCap(khung3)).toEqual(['Thành phố', 'Xã'])
    expect(khung3.innerHTML).not.toContain('quan_tri_dia_ban')                    // 13/11/2026: bản quản trị cũng không có liên kết ở khung
    w3.unmount()
  })

  it('chưa có địa bàn nào: nút ghi "Chưa có địa bàn", câu theo bản; bản không có ô địa bàn thì không vẽ gì', async () => {
    const w = await dung([], { ...NC, dia_ban: null, tdp: '' })
    expect(w.find('button').text()).toBe('Chưa có địa bàn')
    const khung = await mo(w)
    expect(khung.querySelector('.gtdd-db')).toBeNull()
    expect(khung.textContent).toContain('Chưa có địa bàn nào — nhờ quản trị gửi bản cài có kèm địa bàn.')
    w.unmount()
    const w2 = await dung([], { ...NC, dia_ban: null, tdp: '' }, true)
    expect((await mo(w2)).textContent).toContain('Chưa có địa bàn nào — tạo địa bàn đầu tiên ở trang Quản trị địa bàn.')
    w2.unmount()
    const w3 = await dung([], { ...NC, co_o_dia_ban: false })
    expect(w3.find('button').exists()).toBe(false)
    w3.unmount()
  })
})
