// Trang Bản đồ theo thôn đang chọn ở khung Địa bàn làm việc đầu trang (17/11/2026 — bản web có ô Thôn / TDP ở đầu trang): ô Phạm vi lấy
// mặc định từ thôn đó; đổi thôn ở đầu trang khi trang đang mở thì Phạm vi theo thôn mới (lựa chọn tự đặt ở trang chỉ nhớ trong lúc còn ở
// thôn đó). Bản web lọc TDP (thửa TDP khác tô xám, Cần quy chủ) luôn theo thôn ở đầu trang — 18/11/2026 bỏ ô Thôn / TDP riêng ở khung
// phải. MapView / TheThua / TheCanQuyChu là bản giả, máy chủ giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import ui from '@nuxt/ui/vue-plugin'
import { api } from '../src/api/client'
import { datNguCanh, trangThai, type KhoiDong, type NguCanh } from '../src/api/trang-thai'
import { _datMoiTruong, layPhien } from '../src/api/trung-tam'
import { datPhienWeb, nguCanhWeb } from '../src/api/web'
import BanDoTrang from '../src/pages/ban_do.vue'

vi.mock('../src/api/viec', () => ({ useViec: () => ({ tt: null }) }))

const NC: NguCanh = { dia_ban: 't/p', ten_tinh: 'T', ten_xa: 'P', tdp: '', co_o_thon: true, co_o_dia_ban: true, tieu_de_tab: 'GTDD', dang_chay: false }
const THON = [{ ten: 'Thôn A', to: ['1', '3'] }, { ten: 'Thôn B', to: ['2'] }]
const TRONG = { type: 'FeatureCollection', features: [] }
const BO = { chinh: { ma: 'a', ten: 'Bộ A', mau: '#000000' }, phu: null }
function tongQuan(them: Record<string, unknown> = {}) {
  return {
    dia_ban: 't/p', che_do: 'may', doc_duoc: true, ly_do_khong_doc: '', dang_doc: null, phang: null, loi_kho: '', so_viec_xong: 0,
    bo: { chinh: 'a', ds: [{ ma: 'a', ten: 'Bộ A', mau: '#000000', so_to: 3, xa_cu: '' }] },
    to: ['1', '2', '3'].map(t => ({ to: t, nhan: t, co_o_bo: ['a'] })), tdp: '', co_buoc_1: false, to_thon: THON, ...them,
  }
}
const motTo = (so: string) => ({ to: so, dia_ban: 't/p', bo: BO, khung: [[0, 0], [1, 1]], tam: [0, 0], chinh: TRONG, phu: TRONG, mau_trang_thai: {}, loi: [] })

const MapViewGia = defineComponent({
  name: 'MapView',
  props: { duLieu: { type: Object, default: null }, cao: Number, dangNap: String, tatCaTo: { type: Array, default: () => [] } },
  emits: ['chonThua', 'doiTo', 'full'],
  setup(_, { expose }) {
    expose({ xemTatCa: vi.fn(), timKhiMo: vi.fn(), vaThua: vi.fn(), datCot: vi.fn(), thoatFull: vi.fn() })
    return () => h('div', { class: 'ban-gia' })
  },
})
async function dung() {
  const w = mount(BanDoTrang, { global: { plugins: [ui], stubs: { MapView: MapViewGia, TheThua: true, TheCanQuyChu: true, RouterLink: true } },
    attachTo: document.body })
  await flushPromises()
  return w
}
type W = Awaited<ReturnType<typeof dung>>
const cacO = (w: W) => w.findAllComponents({ name: 'Select' })
function datBase(href: string | null) {
  document.head.querySelectorAll('base').forEach(b => b.remove())
  if (href) {
    const b = document.createElement('base')
    b.href = href
    document.head.prepend(b)
  }
}

beforeEach(() => {
  vi.restoreAllMocks()
  sessionStorage.clear()
  localStorage.clear()
  trangThai.khoiDong = { trang: [] } as unknown as KhoiDong
})
afterEach(() => { datBase(null); trangThai.nguCanh = null; trangThai.khoiDong = null })

describe('trang Bản đồ theo thôn đang chọn ở đầu trang', () => {
  it('trên máy: Phạm vi mặc định Không; đổi thôn khi đang xem nhiều tờ → theo thôn mới, không giữ lựa chọn đặt lúc ở thôn cũ', async () => {
    let nhieuTo: string[] = []
    vi.spyOn(api, 'get').mockImplementation(((url: string, tham: Record<string, unknown> = {}) => {
      if (url.endsWith('/tong-quan')) return Promise.resolve(tongQuan())
      if (url.endsWith('/nhieu-to')) { nhieuTo.push(String(tham.so_to).split(',').sort().join(',')); return Promise.resolve({ to: [] }) }
      if (url.endsWith('/to')) return Promise.resolve(motTo(String(tham.so_to)))
      return Promise.resolve({})
    }) as typeof api.get)
    trangThai.nguCanh = { ...NC, tdp: 'Thôn B' }
    const w = await dung()
    const pv = () => cacO(w).at(-1)!
    expect(pv().props('modelValue')).toBe('__khong_pv__')        // mặc định Không: xem lẻ từng tờ (18/11/2026)
    expect(nhieuTo).toEqual([])
    pv().vm.$emit('update:modelValue', 'Thôn B')
    await flushPromises()
    expect(nhieuTo.at(-1)).toBe('2')
    pv().vm.$emit('update:modelValue', '__ca_xa__')              // tự xem cả xã trong lúc ở Thôn B
    await flushPromises()
    nhieuTo = []
    datNguCanh({ ...NC, tdp: 'Thôn A' })                         // đổi thôn ở khung Địa bàn làm việc
    await flushPromises()
    expect(pv().props('modelValue')).toBe('Thôn A')
    expect(nhieuTo.at(-1)).toBe('1,3')
    pv().vm.$emit('update:modelValue', 'Thôn B')                 // lựa chọn đặt lúc ở Thôn A: còn ở Thôn A thì mở lại trang vẫn giữ
    await flushPromises()
    w.unmount()
    const w2 = await dung()
    expect(cacO(w2).at(-1)!.props('modelValue')).toBe('Thôn B')
    cacO(w2).at(-1)!.vm.$emit('update:modelValue', '__khong_pv__')   // đang "Không" thì đổi thôn vẫn giữ "Không"
    await flushPromises()
    nhieuTo = []
    datNguCanh({ ...NC, tdp: 'Thôn B' })
    await flushPromises()
    expect(cacO(w2).at(-1)!.props('modelValue')).toBe('__khong_pv__')
    expect(nhieuTo).toEqual([])
    w2.unmount()
  })

  it('bản web: không có ô Thôn / TDP ở khung phải; lượt đọc lọc theo thôn ở đầu trang, thôn chưa có phiên Bước 1 riêng → cả xã', async () => {
    datBase('/lam-viec/')
    datPhienWeb('p-bd', 'a@gmail.com')
    const DB = { id: 3, ma: 't/p', ten_tinh: 'T', ten_xa: 'P' }
    let goi: string[] = []
    _datMoiTruong(async (url) => {
      const u = decodeURIComponent(String(url).replace(location.origin, ''))
      goi.push(u)
      const than = u.endsWith('/api/v1/dia-ban') ? [DB]
        : u.includes('/tong-quan') ? tongQuan({ che_do: 'trung_tam', co_buoc_1: true, tdp_ds: ['Thôn A', 'Thôn B'], sua_duoc: true })
          : u.includes('/can-quy-chu') ? { co_buoc_1: true, loi: '', con: 0, tong: 0, to_co_ban_do: [], to_bo_chinh: [], ten_bo_chinh: '', ds: [] }
            : motTo('1')
      return new Response(JSON.stringify(than), { status: 200, headers: { 'Content-Type': 'application/json' } })
    }, null)
    await layPhien(true)
    datNguCanh(nguCanhWeb(DB, 'thôn a'), false)                  // tên thôn khai ở Quản trị khác hoa / thường với TDP của phiên Bước 1
    const w = await dung()
    const theoTdp = () => goi.filter(u => /\/(to|can-quy-chu)\b/.test(u)).map(u => /tdp=([^&]*)/.exec(u)?.[1] ?? '')
    expect(w.text()).not.toContain('Thôn / TDP')                 // khung phải không còn ô Thôn / TDP (18/11/2026)
    expect(cacO(w).some(o => JSON.stringify(o.props('items')).includes('"label":"Thôn A"'))).toBe(false)
    expect(theoTdp().length).toBeGreaterThan(0)
    expect(new Set(theoTdp())).toEqual(new Set(['Thôn+A']))        // tờ và Cần quy chủ đọc theo TDP đó (thửa TDP khác tô xám)
    goi = []
    datNguCanh(nguCanhWeb(DB, 'Thôn B'))                         // đổi thôn ở đầu trang
    await flushPromises()
    expect(new Set(theoTdp())).toEqual(new Set(['Thôn+B']))
    goi = []
    datNguCanh(nguCanhWeb(DB, 'Thôn C'))                         // thôn chưa có phiên Bước 1 riêng trên máy chủ → cả xã
    await flushPromises()
    expect(theoTdp().length).toBeGreaterThan(0)
    expect(new Set(theoTdp())).toEqual(new Set(['']))
    goi = []
    datNguCanh(nguCanhWeb(DB, ''))                               // (cả xã) ở đầu trang
    await flushPromises()
    expect(new Set(theoTdp())).toEqual(new Set(['']))
    w.unmount()
  })
})
