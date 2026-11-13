// Công tắc "Hiện tất cả tờ" của trang Bản đồ (13/11/2026): lớp tất cả tờ của ban-do-leaflet (canvas — tờ đang mở không vẽ lại, bấm thửa
// của tờ khác báo 'tat_ca', nhãn "Tờ N", vá thửa sau khi lưu, phóng vừa cả xã trừ khi đã bấm / kéo) và phần của trang (nạp dần mọi tờ
// không bộ so sánh, đếm tờ lỗi, nhớ trong phiên, bấm thửa của tờ khác → mở tờ đó giữ khung nhìn rồi chọn thửa). Dữ liệu giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import ui from '@nuxt/ui/vue-plugin'
import { api } from '../src/api/client'
import { trangThai, type KhoiDong, type NguCanh } from '../src/api/trang-thai'
import { taoBanDo, type DuLieuTo, type ToTatCa } from '../src/components/chung/ban-do/ban-do-leaflet'
import BanDoTrang from '../src/pages/ban_do.vue'

vi.mock('../src/api/viec', () => ({ useViec: () => ({ tt: null }) }))

// ---- tờ giả: mỗi tờ một thửa vuông 40 px, tâm cách tâm khung (400, 300) dx px theo chiều ngang, ở mức phóng 17 của bản đồ
const LAT = 21.27, LON = 106.1
const DX = 360 / 256 / 2 ** 17                       // độ kinh / px ở mức 17
const DY = DX * Math.cos(LAT * Math.PI / 180)        // độ vĩ / px (Mercator, gần tâm)
function toGia(so: string, dx: number, chu = `Chủ ${so}`): ToTatCa & { tam: [number, number] } {
  const lon = LON + dx * DX, r = 20
  const vong = [[lon - r * DX, LAT - r * DY], [lon + r * DX, LAT - r * DY], [lon + r * DX, LAT + r * DY], [lon - r * DX, LAT + r * DY],
    [lon - r * DX, LAT - r * DY]]
  return {
    to: so, dia_ban: 't/p', cach: 'hai_cap', bo: { chinh: { ma: 'a', ten: 'Bộ A', mau: '#000000' }, phu: null },
    khung: [[LAT - r * DY, lon - r * DX], [LAT + r * DY, lon + r * DX]], tam: [LAT, lon],
    chinh: { type: 'FeatureCollection', features: [{ type: 'Feature', geometry: { type: 'Polygon', coordinates: [vong] }, properties: {
      to: so, so_thua: 1, ma_to_thua: `${so}_1`, trang_thai: 'Có chủ', mau: '#00c853', chu, tam_lat: LAT, tam_lon: lon, da_cap_nhat: false,
    } }] },
  }
}
/** Tờ n × n thửa vuông kín một ô `canh` px, tâm cách tâm khung dx px (nhìn ở mức 17: mỗi thửa (canh / n)² px²). */
function toLuoi(so: string, dx: number, n = 5, canh = 60): ToTatCa & { tam: [number, number] } {
  const t = toGia(so, dx)
  const lon0 = LON + (dx - canh / 2) * DX, lat0 = LAT - canh / 2 * DY, o = canh / n
  t.chinh.features = []
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < n; j++) {
      const x = lon0 + j * o * DX, y = lat0 + i * o * DY, lon = x + o / 2 * DX, lat = y + o / 2 * DY
      t.chinh.features.push({ type: 'Feature', geometry: { type: 'Polygon', coordinates: [[[x, y], [x + o * DX, y], [x + o * DX, y + o * DY],
        [x, y + o * DY], [x, y]]] }, properties: { to: so, so_thua: i * n + j + 1, ma_to_thua: `${so}_${i * n + j + 1}`, trang_thai: 'Có chủ',
        mau: '#00c853', chu: 'Chủ', tam_lat: lat, tam_lon: lon, da_cap_nhat: false } })
    }
  }
  t.khung = [[lat0, lon0], [lat0 + canh * DY, lon0 + canh * DX]]
  return t
}
const moTo = (t: ToTatCa & { tam: [number, number] }, giu = true): DuLieuTo =>
  ({ ...t, phu: { type: 'FeatureCollection', features: [] }, mau_trang_thai: { 'Có chủ': '#00c853' }, ds_to: ['1', '2'], giu_khung: giu })

describe('lớp tất cả tờ (ban-do-leaflet)', () => {
  // happy-dom không vẽ canvas: ngữ cảnh 2D giả (mọi lệnh vẽ không làm gì) để Leaflet dựng lớp canvas và dò thửa theo tọa độ chuột
  const getContext = HTMLCanvasElement.prototype.getContext
  beforeEach(() => {
    localStorage.setItem('gtdd_ban_do', JSON.stringify({ nen: 'Không nền' }))      // không tải ảnh nền
    HTMLCanvasElement.prototype.getContext = (() => new Proxy({} as Record<string | symbol, unknown>, {
      get: (t, k) => (k in t ? t[k] : () => {}),
      set: (t, k, v) => { t[k] = v; return true },
    })) as unknown as typeof getContext
  })
  afterEach(() => {
    HTMLCanvasElement.prototype.getContext = getContext
    localStorage.clear()
    document.body.innerHTML = ''
  })

  function dung() {
    const el = document.createElement('div')
    Object.defineProperty(el, 'clientWidth', { value: 800 })                     // khung 800 × 600: tâm (21.27, 106.1) ở (400, 300)
    Object.defineProperty(el, 'clientHeight', { value: 600 })
    document.body.appendChild(el)
    const chon = vi.fn()
    const bd = taoBanDo(el, { chonThua: chon, doiTo: () => {}, full: () => {} })
    const bam = (x: number, y: number) => el.querySelector('canvas')!.dispatchEvent(new MouseEvent('click', { clientX: x, clientY: y, bubbles: true }))
    const daBam = () => chon.mock.calls.filter(c => c[1] === 'tat_ca').map(c => c[0].ma_to_thua)
    return { el, bd, bam, daBam, chon }
  }

  it('tờ đang mở không vẽ lại ở lớp này; bấm thửa của tờ khác → báo "tat_ca"; danh sách rỗng là tắt', () => {
    const { bd, bam, daBam } = dung()
    bd.datDuLieu(moTo(toGia('1', 0)))
    bd.datTatCa([toGia('1', 0), toGia('2', 100)])
    bam(400, 300)                                    // thửa của tờ 1 — tờ đang mở, chỉ ở lớp chính
    bam(500, 300)
    expect(daBam()).toEqual(['2_1'])
    bd.datDuLieu(moTo(toGia('2', 100)))               // mở tờ 2: bản của tờ 1 hiện lại, của tờ 2 ẩn
    bam(400, 300)
    bam(500, 300)
    expect(daBam()).toEqual(['2_1', '1_1'])
    bd.datTatCa([])
    bam(400, 300)
    expect(daBam()).toEqual(['2_1', '1_1'])
    bd.huy()
  })

  it('nhãn theo chỗ trống: thửa còn bé thì "Tờ N" giữa mỗi tờ (cả tờ đang mở, không số thửa); phóng gần thì số thửa mọi tờ', async () => {
    const { el, bd } = dung()
    const cho = () => new Promise(r => setTimeout(r, 150))
    const soThua = () => el.querySelectorAll('.nhan-thua').length
    bd.datDuLieu(moTo(toLuoi('1', 0)))
    expect(soThua()).toBe(25)                          // chưa bật: tờ đang mở luôn có số thửa như trước
    bd.datTatCa([toLuoi('1', 0), toLuoi('2', 100)])  // mức 17: mỗi thửa 12 × 12 px — chưa đủ chỗ cho số thửa
    await cho()
    expect([...el.querySelectorAll('.nhan-to')].map(x => x.textContent).sort()).toEqual(['Tờ 1', 'Tờ 2'])
    expect(soThua()).toBe(0)
    bd.datTatCa([])                                   // tắt khi đang nhìn xa: số thửa tờ đang mở hiện lại ngay
    await cho()
    expect(el.querySelectorAll('.nhan-to').length).toBe(0)
    expect(soThua()).toBe(25)
    bd.datTatCa([toLuoi('1', 0), toLuoi('2', 100)])
    bd.xemTatCa()                                     // vừa hai tờ: mức 19, mỗi thửa 48 × 48 px
    await cho()
    expect(el.querySelectorAll('.nhan-to').length).toBe(0)
    expect(soThua()).toBe(50)                          // 25 thửa tờ đang mở (lớp chính) + 25 thửa tờ 2 (lớp tất cả tờ)
    bd.huy()
  })

  it('lưu quy chủ ở tờ đang mở vá cả bản của nó ở lớp tất cả tờ', () => {
    const { bd, bam, chon } = dung()
    bd.datDuLieu(moTo(toGia('1', 0)))
    bd.datTatCa([toGia('1', 0), toGia('2', 100)])
    bd.vaThua('1_1', { chu: 'Chủ Mới', da_cap_nhat: true })
    bd.datDuLieu(moTo(toGia('2', 100)))               // sang tờ 2: bản của tờ 1 ở lớp tất cả tờ hiện lại
    bam(400, 300)
    expect(chon).toHaveBeenLastCalledWith(expect.objectContaining({ ma_to_thua: '1_1', chu: 'Chủ Mới', da_cap_nhat: true }), 'tat_ca')
    bd.huy()
  })

  it('xemTatCa phóng vừa mọi tờ; đã bấm / kéo từ lúc lớp bắt đầu nạp thì đứng yên', () => {
    const { bd, bam } = dung()
    bd.datDuLieu(moTo(toGia('1', 0)))
    bd.datTatCa([toGia('1', 0), toGia('2', 100)])
    expect(bd.cai().view?.z).toBe(17)
    bd.xemTatCa()
    const z = bd.cai().view!.z
    expect(z).toBeGreaterThan(17)                     // hai thửa 40 px cách nhau 100 px: phóng gần hơn mức 17
    bd.datTatCa([])
    bd.datTatCa([toGia('1', 0), toGia('2', 300)])     // nạp lại (vừa khung ở mức khác) …
    bam(700, 50)                                      // … nhưng người dùng bấm chỗ trống trong lúc nạp
    bd.xemTatCa()
    expect(bd.cai().view!.z).toBe(z)
    bd.huy()
  })
})

// ---- trang: máy chủ giả, MapView / TheThua / TheCanQuyChu thay bằng bản giả (bản đồ thật đã thử ở trên)
const NC: NguCanh = { dia_ban: 't/p', ten_tinh: 'T', ten_xa: 'P', tdp: '', co_o_thon: false, co_o_dia_ban: true, tieu_de_tab: 'GTDD',
  dang_chay: false }
const TQ = {
  dia_ban: 't/p', che_do: 'may', doc_duoc: true, ly_do_khong_doc: '', dang_doc: null, phang: null, loi_kho: '', so_viec_xong: 0,
  bo: { chinh: 'a', ds: [{ ma: 'a', ten: 'Bộ A', mau: '#000000', so_to: 3, xa_cu: 'X' }] },
  to: ['1', '2', '3'].map(t => ({ to: t, nhan: t, co_o_bo: ['a'] })), tdp: '', co_buoc_1: false, xa_cu: ['X'],
  hai_cap: { to: ['1', '2', '3'].map(t => ({ to: t, nhan: `${t} · X`, doi_thua: false, nguon: [{ bo: 'a', ten: 'Bộ A', to_cu: t, xa_cu: 'X' }] })) },
}

describe('trang Bản đồ: công tắc Hiện tất cả tờ', () => {
  const xemTatCa = vi.fn()
  const MapViewGia = defineComponent({
    name: 'MapView',
    props: { duLieu: { type: Object, default: null }, cao: Number, dangNap: String, tatCaTo: { type: Array, default: () => [] } },
    emits: ['chonThua', 'doiTo', 'full'],
    setup(_, { expose }) {
      expose({ xemTatCa, timKhiMo: vi.fn(), vaThua: vi.fn(), datCot: vi.fn(), thoatFull: vi.fn() })
      return () => h('div', { class: 'ban-gia' })
    },
  })
  let goi: { url: string; tham: Record<string, unknown> }[] = []

  beforeEach(() => {
    vi.restoreAllMocks()
    xemTatCa.mockClear()
    sessionStorage.clear()
    goi = []
    trangThai.nguCanh = NC
    trangThai.khoiDong = { trang: [] } as unknown as KhoiDong
    vi.spyOn(api, 'get').mockImplementation(((url: string, tham: Record<string, unknown> = {}) => {
      goi.push({ url, tham })
      if (url.endsWith('/tong-quan')) return Promise.resolve(structuredClone(TQ))
      if (url.endsWith('/to')) {
        const so = String(tham.so_to)
        const t = toGia(so, Number(so) * 100)
        if (so === '3') return Promise.resolve({ ...t, chinh: { type: 'FeatureCollection', features: [] }, loi: ['Tờ 3 (Bộ A): không đọc được 3.json'] })
        return Promise.resolve({ ...t, phu: { type: 'FeatureCollection', features: [] }, mau_trang_thai: {}, loi: [] })
      }
      return Promise.resolve({})
    }) as typeof api.get)
  })
  afterEach(() => { trangThai.nguCanh = null; trangThai.khoiDong = null })

  const dung = async () => {
    const w = mount(BanDoTrang, { global: { plugins: [ui], stubs: { MapView: MapViewGia, TheThua: true, TheCanQuyChu: true, RouterLink: true } },
      attachTo: document.body })
    await flushPromises()
    return w
  }
  const ban = (w: Awaited<ReturnType<typeof dung>>) => w.findComponent(MapViewGia)
  const congTac = (w: Awaited<ReturnType<typeof dung>>) => w.get('button[role="switch"]')

  it('bật: nạp mọi tờ 2 cấp không bộ so sánh, đếm tờ không đọc được, phóng vừa cả xã, nhớ trong phiên; tắt: bỏ hết', async () => {
    const w = await dung()
    expect(ban(w).props('tatCaTo')).toEqual([])
    expect(w.text()).toContain('Hiện tất cả tờ')
    goi = []
    await congTac(w).trigger('click')
    await flushPromises()
    const to = goi.filter(g => g.url.endsWith('/to'))
    expect(to.map(g => g.tham.so_to).sort()).toEqual(['1', '2', '3'])
    expect(to.every(g => g.tham.bo_phu === '' && g.tham.cach === 'hai_cap')).toBe(true)
    expect((ban(w).props('tatCaTo') as ToTatCa[]).map(t => t.to).sort()).toEqual(['1', '2'])
    expect(w.text()).toContain('2 tờ trên bản đồ — bấm thửa của tờ khác để mở tờ đó · 1 tờ không đọc được')
    expect(xemTatCa).toHaveBeenCalledTimes(1)
    expect(JSON.parse(sessionStorage.getItem('gtdd_ban_do_trang')!).tat_ca).toBe(true)
    await congTac(w).trigger('click')
    await flushPromises()
    expect(ban(w).props('tatCaTo')).toEqual([])
    expect(w.text()).not.toContain('tờ trên bản đồ')
    expect(JSON.parse(sessionStorage.getItem('gtdd_ban_do_trang')!).tat_ca).toBe(false)
    w.unmount()
  })

  it('mở lại trang trong phiên: tự bật lại, không phóng vừa cả xã (giữ khung nhìn đã nhớ)', async () => {
    sessionStorage.setItem('gtdd_ban_do_trang', JSON.stringify({ dia_ban: 't/p', to: '2', cach: 'hai_cap', tat_ca: true }))
    const w = await dung()
    expect(w.get('button[role="switch"]').attributes('aria-checked')).toBe('true')
    expect((ban(w).props('tatCaTo') as ToTatCa[]).length).toBe(2)
    expect(xemTatCa).not.toHaveBeenCalled()
    w.unmount()
  })

  it('bấm thửa của tờ khác: mở tờ đó giữ khung nhìn, chọn đúng thửa', async () => {
    const w = await dung()
    await congTac(w).trigger('click')
    await flushPromises()
    expect((ban(w).props('duLieu') as DuLieuTo).to).toBe('1')
    const p = (ban(w).props('tatCaTo') as ToTatCa[]).find(t => t.to === '2')!.chinh.features[0].properties
    ban(w).vm.$emit('chonThua', p, 'tat_ca')
    await flushPromises()
    const d = ban(w).props('duLieu') as DuLieuTo
    expect(d.to).toBe('2')
    expect(d.giu_khung).toBe(true)
    expect(w.findComponent({ name: 'TheThua' }).props('p')).toMatchObject({ ma_to_thua: '2_1' })
    ban(w).vm.$emit('doiTo', '1')                    // đổi tờ cách thường (ô tìm "tờ_thửa"): về khung của tờ như cũ
    await flushPromises()
    expect((ban(w).props('duLieu') as DuLieuTo).giu_khung).toBeUndefined()
    w.unmount()
  })
})
