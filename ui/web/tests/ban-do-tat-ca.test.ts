// Lớp tất cả tờ của trang Bản đồ (13/11/2026 công tắc "Hiện tất cả tờ"; 18/11/2026 thay bằng ô Phạm vi Không / Cả xã / thôn): lớp tất cả tờ của ban-do-leaflet (một canvas tự vẽ gộp theo nhóm màu, chuột tự
// dò — tờ đang mở không vẽ lại, bấm thửa của tờ khác báo 'tat_ca', nhãn "Tờ N" / số thửa theo chỗ trống, vá thửa sau khi lưu, phóng vừa cả
// xã trừ khi đã bấm / kéo) và phần của trang (nạp theo lô qua GET /nhieu-to, tờ gần tờ đang mở trước, đếm tờ lỗi, nhớ trong phiên, bấm thửa
// của tờ khác → mở tờ đó giữ khung nhìn rồi chọn thửa). Dữ liệu giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import ui from '@nuxt/ui/vue-plugin'
import { trangThai, type KhoiDong, type NguCanh } from '../src/api/trang-thai'
import { CHO_THU_LAI_MS } from '../src/api/trung-tam'
import { khoaTo, taoBanDo, type DuLieuTo, type ToTatCa } from '../src/components/chung/ban-do/ban-do-leaflet'
import BanDoTrang from '../src/pages/ban_do.vue'
import { boMayChuGia, datMayChuGia, type HamGia } from './may-chu-gia'

// ---- tờ giả: mỗi tờ một thửa vuông 40 px, tâm cách tâm khung (400, 300) dx px theo chiều ngang, ở mức phóng 17 của bản đồ
const LAT = 21.27, LON = 106.1
const DX = 360 / 256 / 2 ** 17                       // độ kinh / px ở mức 17
const DY = DX * Math.cos(LAT * Math.PI / 180)        // độ vĩ / px (Mercator, gần tâm)
type ToGia = ToTatCa & { khung: [[number, number], [number, number]]; tam: [number, number] }
function toGia(so: string, dx: number, chu = `Chủ ${so}`): ToGia {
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
function toLuoi(so: string, dx: number, n = 5, canh = 60): ToGia {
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
const moTo = (t: ToGia, giu = true): DuLieuTo =>
  ({ ...t, phu: { type: 'FeatureCollection', features: [] }, mau_trang_thai: { 'Có chủ': '#00c853' }, ds_to: ['1', '2'], giu_khung: giu })

describe('lớp tất cả tờ (ban-do-leaflet)', () => {
  // happy-dom không vẽ canvas, không có Path2D: ngữ cảnh 2D giả ghi lại chữ và số lần tô của LẦN VẼ GẦN NHẤT (mỗi lần vẽ mở đầu bằng clearRect)
  const getContext = HTMLCanvasElement.prototype.getContext
  const ve = { chu: [] as string[], to: 0 }
  beforeEach(() => {
    localStorage.setItem('gtdd_ban_do', JSON.stringify({ nen: 'Không nền' }))      // không tải ảnh nền
    ve.chu = []; ve.to = 0
    vi.stubGlobal('Path2D', class { moveTo() {} lineTo() {} closePath() {} })
    HTMLCanvasElement.prototype.getContext = (() => new Proxy({} as Record<string | symbol, unknown>, {
      get: (t, k) => (k in t ? t[k]
        : k === 'clearRect' ? () => { ve.chu = []; ve.to = 0 }
          : k === 'fillText' ? (s: string) => { ve.chu.push(s) }
            : k === 'fill' ? () => { ve.to++ }
              : k === 'measureText' ? (s: string) => ({ width: s.length * 6 })
                : k === 'roundRect' ? undefined : () => {}),
      set: (t, k, v) => { t[k] = v; return true },
    })) as unknown as typeof getContext
  })
  afterEach(() => {
    HTMLCanvasElement.prototype.getContext = getContext
    vi.unstubAllGlobals()
    localStorage.clear()
    document.body.innerHTML = ''
  })

  const cho = () => new Promise(r => setTimeout(r, 40))                           // lần vẽ lại gom theo khung hình
  function dung(xuDong = false) {
    if (xuDong) localStorage.setItem('gtdd_ban_do', JSON.stringify({ nen: 'Không nền', xuDong: true }))
    const el = document.createElement('div')
    Object.defineProperty(el, 'clientWidth', { value: 800 })                     // khung 800 × 600: tâm (21.27, 106.1) ở (400, 300)
    Object.defineProperty(el, 'clientHeight', { value: 600 })
    document.body.appendChild(el)
    const chon = vi.fn()
    const bd = taoBanDo(el, { chonThua: chon, doiTo: () => {}, full: () => {}, timChu: async () => ({ co_buoc_1: true, loi: '', tong: 0, ds: [] }), moThua: () => {}, moIn: () => {} })
    const chuot = (kieu: string, x: number, y: number) => el.dispatchEvent(new MouseEvent(kieu, { clientX: x, clientY: y, bubbles: true }))
    const bam = (x: number, y: number) => chuot('click', x, y)
    const daBam = () => chon.mock.calls.filter(c => c[1] === 'tat_ca').map(c => c[0].ma_to_thua)
    return { el, bd, bam, chuot, daBam, chon }
  }

  it('tờ đang mở không vẽ lại ở lớp này; bấm thửa của tờ khác → báo "tat_ca"; danh sách rỗng là tắt (gỡ canvas)', async () => {
    const { el, bd, bam, daBam } = dung()
    bd.datDuLieu(moTo(toGia('1', 0)))
    expect(el.querySelector('canvas')).toBeNull()      // chưa bật: không có canvas nào
    bd.datTatCa([toGia('1', 0), toGia('2', 100)])
    await cho()
    expect(el.querySelectorAll('canvas').length).toBe(1)
    expect(ve.to).toBe(1)                              // chỉ tô nhóm thửa của tờ 2 (tờ 1 đang mở ở lớp chính)
    bam(400, 300)                                    // thửa của tờ 1 — tờ đang mở, chỉ ở lớp chính
    bam(500, 300)
    expect(daBam()).toEqual(['2_1'])
    bd.datDuLieu(moTo(toGia('2', 100)))               // mở tờ 2: bản của tờ 1 hiện lại, của tờ 2 ẩn
    bam(400, 300)
    bam(500, 300)
    bam(450, 300)                                    // khe giữa hai tờ: không thửa nào
    expect(daBam()).toEqual(['2_1', '1_1'])
    bd.datTatCa([])
    bam(400, 300)
    expect(daBam()).toEqual(['2_1', '1_1'])
    expect(el.querySelector('canvas')).toBeNull()
    bd.huy()
  })

  it('rê chuột: chú thích nổi + con trỏ tay ở thửa của tờ khác, rời thửa thì tắt', async () => {
    const { el, bd, chuot } = dung()
    bd.datDuLieu(moTo(toGia('1', 0)))
    bd.datTatCa([toGia('1', 0), toGia('2', 100, 'Chủ <b>Hai</b>')])
    chuot('mousemove', 500, 300)
    const ct = () => el.querySelector('.leaflet-tooltip')
    expect(ct()?.textContent).toContain('Thửa 1 · tờ 2')
    expect(ct()?.innerHTML).toContain('Chủ &lt;b&gt;Hai&lt;/b&gt;')        // chữ dữ liệu không dựng thẻ
    expect(el.style.cursor).toBe('pointer')
    chuot('mousemove', 450, 300)
    expect(ct()).toBeNull()
    expect(el.style.cursor).toBe('')
    bd.huy()
  })

  it('nhãn theo chỗ trống: thửa còn bé thì "Tờ N" giữa mỗi tờ (cả tờ đang mở, không số thửa); phóng gần thì số thửa mọi tờ', async () => {
    const { el, bd } = dung()
    const soThua = () => el.querySelectorAll('.nhan-thua').length              // nhãn của tờ đang mở (lớp chính, phần tử DOM)
    bd.datDuLieu(moTo(toLuoi('1', 0)))
    expect(soThua()).toBe(25)                          // chưa bật: tờ đang mở luôn có số thửa như trước
    bd.datTatCa([toLuoi('1', 0), toLuoi('2', 100)])  // mức 17: mỗi thửa 12 × 12 px — chưa đủ chỗ cho số thửa
    await cho()
    expect(ve.chu).toEqual(['Tờ 2'])                   // tờ khác: chữ trên canvas
    expect([...el.querySelectorAll('.nhan-to')].map(x => x.textContent)).toEqual(['Tờ 1'])   // tờ đang mở: phần tử trên lớp thửa của nó
    expect(soThua()).toBe(0)
    bd.datTatCa([])                                   // tắt khi đang nhìn xa: số thửa tờ đang mở hiện lại ngay
    expect(soThua()).toBe(25)
    expect(el.querySelector('.nhan-to')).toBeNull()
    bd.datTatCa([toLuoi('1', 0), toLuoi('2', 100)])
    bd.xemTatCa()                                     // vừa hai tờ: mức 19, mỗi thửa 48 × 48 px
    await cho()
    expect(soThua()).toBe(25)
    expect(el.querySelector('.nhan-to')).toBeNull()
    expect([...ve.chu].sort((a, b) => Number(a) - Number(b))).toEqual(Array.from({ length: 25 }, (_, i) => String(i + 1)))   // số thửa tờ 2
    bd.huy()
  })

  it('xứ đồng (#1079): tờ khác cũng có nhãn trên canvas khi bật, lọc chồng nhau + tránh nhãn "Tờ N"; tắt thì không', async () => {
    const { el, bd } = dung(true)
    const t1 = toGia('1', 0); t1.xu_dong = [{ ten: 'Đồng Mở', tam: [LON, LAT], ranh: null }]
    const t2 = toGia('2', 200)
    t2.xu_dong = [
      { ten: 'Đồng Cửa', tam: [LON + 200 * DX, LAT], ranh: null },
      { ten: 'Đồng Chồng', tam: [LON + 205 * DX, LAT], ranh: null },       // chồng Đồng Cửa → bỏ
      { ten: 'Đồng Xa', tam: [LON + 200 * DX, LAT + 80 * DY], ranh: null },
    ]
    bd.datDuLieu(moTo(t1))
    bd.datTatCa([t1, t2])
    await cho()
    expect(ve.chu).toContain('Đồng Cửa')
    expect(ve.chu).toContain('Đồng Xa')
    expect(ve.chu).not.toContain('Đồng Chồng')
    expect(ve.chu).not.toContain('Đồng Mở')                                  // tờ đang mở: nhãn DOM, không vẽ canvas
    expect([...el.querySelectorAll('.nhan-xu-dong')].map(x => x.textContent)).toEqual(['Đồng Mở'])
    // nhìn xa (thửa bé, nhãn "Tờ N"): xứ đồng ngay tâm tờ bị nhãn Tờ N chiếm chỗ, xứ đồng lệch ra vẫn hiện
    const g1 = toLuoi('1', 0), g2 = toLuoi('2', 200)
    g2.xu_dong = [
      { ten: 'Đồng Tâm', tam: [LON + 200 * DX, LAT], ranh: null },
      { ten: 'Đồng Lệch', tam: [LON + 290 * DX, LAT], ranh: null },
    ]
    bd.datDuLieu(moTo(g1))
    bd.datTatCa([g1, g2])
    await cho()
    expect(ve.chu).toContain('Tờ 2')
    expect(ve.chu).not.toContain('Đồng Tâm')
    expect(ve.chu).toContain('Đồng Lệch')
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
const NC: NguCanh = { dia_ban: 't/p', ten_tinh: 'T', ten_xa: 'P', tdp: '', co_o_thon: false, co_o_dia_ban: true, tieu_de_tab: 'GTDD' }
function tongQuan(n: number) {
  const ds = Array.from({ length: n }, (_, i) => String(i + 1))
  return {
    dia_ban: 't/p', che_do: 'may', doc_duoc: true, ly_do_khong_doc: '', dang_doc: null, phang: null, so_viec_xong: 0,
    bo: { chinh: 'a', ds: [{ ma: 'a', ten: 'Bộ A', mau: '#000000', so_to: n, xa_cu: 'X' }] },
    to: ds.map(t => ({ to: t, nhan: t, co_o_bo: ['a'] })), tdp: '', co_buoc_1: false, xa_cu: ['X'],
    hai_cap: { to: ds.map(t => ({ to: t, nhan: `${t} · X`, doi_thua: false, nguon: [{ bo: 'a', ten: 'Bộ A', to_cu: t, xa_cu: 'X' }] })) },
  }
}

describe('trang Bản đồ: ô Phạm vi (Không / Cả xã / thôn / bộ)', () => {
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
  let soTo = 3
  let hamGet: HamGia = () => ({})

  beforeEach(async () => {
    vi.restoreAllMocks()
    xemTatCa.mockClear()
    sessionStorage.clear()
    goi = []
    soTo = 3
    trangThai.nguCanh = NC
    trangThai.khoiDong = { trang: [] } as unknown as KhoiDong
    hamGet = (url, tham) => {
      goi.push({ url, tham })
      if (url.endsWith('/tong-quan')) return Promise.resolve(tongQuan(soTo))
      if (url.endsWith('/nhieu-to')) {                // tờ 3: JSON hỏng — thửa rỗng kèm câu lỗi
        return Promise.resolve({ loi_gd1: '', to: String(tham.so_to).split(',').map(so => (so === '3'
          ? { ...toGia(so, 300), chinh: { type: 'FeatureCollection', features: [] }, loi: ['Tờ 3 (Bộ A): không đọc được 3.json'] }
          : { ...toGia(so, Number(so) * 100), loi: [] })) })
      }
      if (url.endsWith('/to')) {
        const so = String(tham.so_to)
        return Promise.resolve({ ...toGia(so, Number(so) * 100), phu: { type: 'FeatureCollection', features: [] }, mau_trang_thai: {}, loi: [] })
      }
      return Promise.resolve({})
    }
    await datMayChuGia((url, tham) => hamGet(url, tham))
  })
  afterEach(() => { trangThai.nguCanh = null; trangThai.khoiDong = null; boMayChuGia() })

  const dung = async () => {
    const w = mount(BanDoTrang, { global: { plugins: [ui], stubs: { MapView: MapViewGia, TheThua: true, TheCanQuyChu: true, RouterLink: true } },
      attachTo: document.body })
    await flushPromises()
    return w
  }
  const ban = (w: Awaited<ReturnType<typeof dung>>) => w.findComponent(MapViewGia)
  const KHONG = '__khong_pv__', CA_XA = '__ca_xa__'
  const oPv = (w: Awaited<ReturnType<typeof dung>>) => w.findAllComponents({ name: 'Select' }).find(s => JSON.stringify(s.props('items')).includes(KHONG))!
  async function chonPv(w: Awaited<ReturnType<typeof dung>>, v: string) {
    oPv(w).vm.$emit('update:modelValue', v)
    await flushPromises()
  }
  const nhieuTo = () => goi.filter(g => g.url.endsWith('/nhieu-to'))
  const nho = () => JSON.parse(sessionStorage.getItem('gtdd_ban_do_trang')!)

  it('mặc định Không (một tờ, không công tắc); Cả xã: một lô mọi tờ 2 cấp, đếm tờ không đọc được, phóng vừa, nhớ trong phiên; Không: bỏ hết', async () => {
    const w = await dung()
    expect(ban(w).props('tatCaTo')).toEqual([])
    expect(w.find('button[role="switch"]').exists()).toBe(false)
    expect(w.text()).not.toContain('Hiện tất cả tờ')
    expect(oPv(w).props('modelValue')).toBe(KHONG)
    expect(oPv(w).props('items')).toEqual([{ value: KHONG, label: 'Không (xem lẻ từng tờ)' }, { value: CA_XA, label: 'Cả xã' }])
    expect(nhieuTo()).toEqual([])
    goi = []
    await chonPv(w, CA_XA)
    expect(nhieuTo().map(g => g.tham)).toEqual([{ so_to: '1,2,3', cach: 'hai_cap' }])
    expect(goi.some(g => g.url.endsWith('/to'))).toBe(false)                       // không còn xin từng tờ
    expect((ban(w).props('tatCaTo') as ToTatCa[]).map(t => t.to).sort()).toEqual(['1', '2'])
    expect(w.text()).toContain('2 tờ trên bản đồ — bấm thửa của tờ khác để mở tờ đó · 1 tờ không đọc được')
    expect(xemTatCa).toHaveBeenCalledTimes(1)
    expect(nho().pham_vi).toBe(CA_XA)
    await chonPv(w, KHONG)
    expect(ban(w).props('tatCaTo')).toEqual([])
    expect(w.text()).not.toContain('tờ trên bản đồ')
    expect(nho().pham_vi).toBe(KHONG)
    w.unmount()
  })

  it('nhiều tờ: chia lô 20, tờ gần tờ đang mở xin trước; lô lỗi đếm cả lô vào tờ không đọc được', async () => {
    soTo = 45
    sessionStorage.setItem('gtdd_ban_do_trang', JSON.stringify({ dia_ban: 'trung_tam:1', to: '30', cach: 'hai_cap', pham_vi: CA_XA, pham_vi_tdp: '' }))
    const goc = hamGet
    hamGet = (url, tham) => (
      url.endsWith('/nhieu-to') && String(tham.so_to).split(',').includes('45') ? (goi.push({ url, tham }), Promise.reject(new Error('mất kết nối')))
        : goc(url, tham))
    const w = await dung()
    // lô mất mạng được lớp gọi chung thử lại (trung-tam.ts CHO_THU_LAI_MS) rồi mới tính là hỏng: gộp các lần xin trùng
    expect(nhieuTo().length).toBe(3 + CHO_THU_LAI_MS.length)
    const lo = [...new Set(nhieuTo().map(g => String(g.tham.so_to)))].map(s => s.split(','))
    expect(lo.map(x => x.length)).toEqual([20, 20, 5])
    expect(lo[0]!.slice(0, 5)).toEqual(['30', '29', '31', '28', '32'])
    expect(lo.flat().map(Number).sort((a, b) => a - b)).toEqual(Array.from({ length: 45 }, (_, i) => i + 1))
    const loi = lo.find(x => x.includes('45'))!.length + (lo.find(x => x.includes('45'))!.includes('3') ? 0 : 1)   // lô hỏng + tờ 3
    expect((ban(w).props('tatCaTo') as ToTatCa[]).length).toBe(45 - loi)
    expect(w.text()).toContain(`${45 - loi} tờ trên bản đồ`)
    expect(w.text()).toContain(`${loi} tờ không đọc được`)
    w.unmount()
  })

  it('mở lại trang trong phiên: Phạm vi đã chọn nạp lại, không phóng vừa cả xã (giữ khung nhìn đã nhớ)', async () => {
    sessionStorage.setItem('gtdd_ban_do_trang', JSON.stringify({ dia_ban: 'trung_tam:1', to: '2', cach: 'hai_cap', pham_vi: CA_XA, pham_vi_tdp: '' }))
    const w = await dung()
    expect(oPv(w).props('modelValue')).toBe(CA_XA)
    expect(nhieuTo().map(g => g.tham.so_to)).toEqual(['2,1,3'])
    expect((ban(w).props('tatCaTo') as ToTatCa[]).length).toBe(2)
    expect(xemTatCa).not.toHaveBeenCalled()
    w.unmount()
  })

  it('Phạm vi theo thôn: chỉ nạp tờ của thôn; đổi phạm vi thì nạp lại + phóng vừa; theo bộ đổi qua nguồn tờ 2 cấp', async () => {
    const tq = tongQuan(3)
    const thon = [{ ten: 'Thôn A', to: ['1', '3'] }, { ten: 'Thôn B', to: ['2'] }]
    const goc = hamGet
    hamGet = (url, tham) => (url.endsWith('/tong-quan')
      ? (goi.push({ url, tham }), Promise.resolve({ ...tq, to_thon: thon })) : goc(url, tham))
    trangThai.nguCanh = { ...NC, tdp: 'thôn b' }
    const w = await dung()
    expect(nhieuTo()).toEqual([])                                    // mặc định Không
    expect(oPv(w).props('items')).toEqual([{ value: KHONG, label: 'Không (xem lẻ từng tờ)' }, { value: CA_XA, label: 'Cả xã' },
      { value: 'Thôn A', label: 'Thôn A · 2 tờ' }, { value: 'Thôn B', label: 'Thôn B · 1 tờ' }])
    goi = []
    await chonPv(w, 'Thôn B')
    expect(nhieuTo().map(g => g.tham.so_to)).toEqual(['2'])
    goi = []; xemTatCa.mockClear()
    await chonPv(w, 'Thôn A')
    expect(nhieuTo().map(g => String(g.tham.so_to).split(',').sort())).toEqual([['1', '3']])
    expect(xemTatCa).toHaveBeenCalledTimes(1)
    expect(nho()).toMatchObject({ pham_vi: 'Thôn A', pham_vi_tdp: 'thôn b' })
    goi = []
    await chonPv(w, CA_XA)
    expect(nhieuTo().map(g => String(g.tham.so_to).split(',').sort())).toEqual([['1', '2', '3']])
    w.unmount()
    sessionStorage.setItem('gtdd_ban_do_trang', JSON.stringify({ dia_ban: 'trung_tam:1', to: '1', cach: 'bo', pham_vi: 'Thôn B', pham_vi_tdp: 'thôn b' }))
    goi = []
    const w2 = await dung()                                          // theo bộ: tờ 2 cấp của thôn → tờ bộ chính
    expect(nhieuTo().map(g => g.tham)).toEqual([{ so_to: '2' }])
    w2.unmount()
  })

  it('bấm thửa của tờ khác: mở tờ đó giữ khung nhìn, chọn đúng thửa', async () => {
    const w = await dung()
    await chonPv(w, CA_XA)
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

  it('Phạm vi theo bộ (từ hai bộ có tờ): mọi tờ của bộ qua nhieu-to?bo=; bộ phụ là bản vẽ — bấm thửa → mở tờ so với bộ đó, chọn ở lớp so sánh', async () => {
    // theo bộ (không có cách xem 2 cấp): Bộ A (chính) tờ 1–3, Vũ Xá (phụ) tờ 1, 5 — số tờ riêng của bộ đó
    const tq = { ...tongQuan(3), hai_cap: null, bo: { chinh: 'a', ds: [{ ma: 'a', ten: 'Bộ A', mau: '#000000', so_to: 3, xa_cu: '' },
      { ma: 'vu_xa', ten: 'Vũ Xá', mau: '#1e88e5', so_to: 2, xa_cu: '' }] },
      to: [{ to: '1', nhan: '1', co_o_bo: ['a', 'vu_xa'] }, { to: '2', nhan: '2', co_o_bo: ['a'] }, { to: '3', nhan: '3', co_o_bo: ['a'] },
        { to: '5', nhan: '5', co_o_bo: ['vu_xa'] }] }
    const goc = hamGet
    hamGet = (url, tham) => {
      if (url.endsWith('/tong-quan')) { goi.push({ url, tham }); return Promise.resolve(tq) }
      if (url.endsWith('/to')) {
        goi.push({ url, tham })
        const so = String(tham.so_to), phu = tham.bo_phu === 'vu_xa' && ['1', '5'].includes(so)
        return Promise.resolve({ ...toGia(so, Number(so) * 100), cach: '', mau_trang_thai: {}, loi: [],
          bo: { chinh: { ma: 'a', ten: 'Bộ A', mau: '#000000' }, phu: phu ? { ma: 'vu_xa', ten: 'Vũ Xá', mau: '#1e88e5' } : null },
          phu: phu ? toGia(so, Number(so) * 100).chinh : { type: 'FeatureCollection', features: [] } })
      }
      return goc(url, tham)
    }
    const w = await dung()
    expect(oPv(w).props('items')).toEqual([{ value: KHONG, label: 'Không (xem lẻ từng tờ)' }, { value: CA_XA, label: 'Cả xã' },
      { value: '__bo__:a', label: 'Bộ A · 3 tờ' }, { value: '__bo__:vu_xa', label: 'Bộ Vũ Xá · 2 tờ' }])
    const oPhu = w.findAllComponents({ name: 'Select' }).find(s => JSON.stringify(s.props('items')).includes('Không so sánh'))!
    oPhu.vm.$emit('update:modelValue', '__khong__')                 // đang không so sánh
    await flushPromises()
    goi = []; xemTatCa.mockClear()
    await chonPv(w, '__bo__:vu_xa')
    expect(nhieuTo().map(g => g.tham)).toEqual([{ so_to: '1,5', bo: 'vu_xa' }])
    expect(xemTatCa).toHaveBeenCalledTimes(1)
    expect(nho().pham_vi).toBe('__bo__:vu_xa')
    const ds = ban(w).props('tatCaTo') as ToTatCa[]
    expect(ds.map(t => [t.to, t.cach])).toEqual([['1', 'bo_vu_xa'], ['5', 'bo_vu_xa']])   // khóa riêng: tờ 1 của Bộ A đang mở không che bản này
    const p = ds.find(t => t.to === '5')!.chinh.features[0].properties
    expect(p.ma_to_thua).toBeUndefined()                            // bản vẽ: quy chủ thửa cùng mã ở bộ chính không vá nhầm
    expect(p.ma_ban_ve).toBe('5_1')
    goi = []
    ban(w).vm.$emit('chonThua', p, 'tat_ca')
    await flushPromises()
    expect(goi.filter(g => g.url.endsWith('/to')).map(g => g.tham)).toEqual([{ so_to: '5', bo_phu: 'vu_xa' }])
    const d = ban(w).props('duLieu') as DuLieuTo
    expect(d.to).toBe('5')
    expect(d.giu_khung).toBe(true)
    const the = w.findComponent({ name: 'TheThua' })
    expect(the.props('p')).toBeNull()
    expect(the.props('phuRieng')).toMatchObject({ ma_to_thua: '5_1' })   // thửa chỉ có ở bộ so sánh
    // bộ chính: như Cả xã theo bộ, không đổi thuộc tính
    goi = []
    await chonPv(w, '__bo__:a')
    expect(nhieuTo().map(g => String(g.tham.so_to).split(',').sort())).toEqual([['1', '2', '3']])
    expect(nhieuTo()[0]!.tham.bo).toBe('a')
    expect((ban(w).props('tatCaTo') as ToTatCa[]).every(t => t.chinh.features[0].properties.ma_to_thua && t.cach === 'hai_cap')).toBe(true)
    w.unmount()
  })

  it('Phạm vi theo bộ, Tờ 2 cấp: bản vẽ của bộ nguồn sau có khóa riêng — tờ cùng số đang mở (lớp chính bộ khác) không che bản đó', async () => {
    // tờ 2 cấp 1: nguồn Bộ A (đầu) + Bộ B; tờ 2: chỉ Bộ A; tờ 4: chỉ Bộ B (tờ 3 của máy chủ giả là tờ hỏng)
    const nguon = (...bo: string[]) => bo.map(b => ({ bo: b, ten: `Bộ ${b.toUpperCase()}`, to_cu: '1', xa_cu: 'X' }))
    const tq = { ...tongQuan(3), bo: { chinh: 'a', ds: [{ ma: 'a', ten: 'Bộ A', mau: '#000000', so_to: 2, xa_cu: 'X' },
      { ma: 'b', ten: 'Bộ B', mau: '#1e88e5', so_to: 2, xa_cu: 'X' }] },
      hai_cap: { to: [['1', nguon('a', 'b')], ['2', nguon('a')], ['4', nguon('b')]].map(([t, n]) => ({ to: t, nhan: t, doi_thua: false, nguon: n })) } }
    const goc = hamGet
    hamGet = (url, tham) => (url.endsWith('/tong-quan') ? (goi.push({ url, tham }), Promise.resolve(tq)) : goc(url, tham))
    const w = await dung()
    expect(oPv(w).props('items')).toEqual([{ value: KHONG, label: 'Không (xem lẻ từng tờ)' }, { value: CA_XA, label: 'Cả xã' },
      { value: '__bo__:a', label: 'Bộ A · 2 tờ 2 cấp (theo nguồn)' }, { value: '__bo__:b', label: 'Bộ B · 2 tờ 2 cấp (theo nguồn)' }])
    expect((ban(w).props('duLieu') as DuLieuTo).to).toBe('1')
    goi = []
    await chonPv(w, '__bo__:b')
    expect(nhieuTo().map(g => g.tham)).toEqual([{ so_to: '1,4', cach: 'hai_cap', bo: 'b' }])
    const ds = ban(w).props('tatCaTo') as ToTatCa[]
    const mo = khoaTo(ban(w).props('duLieu') as DuLieuTo)
    const t1 = ds.find(t => t.to === '1')!, t4 = ds.find(t => t.to === '4')!
    expect(khoaTo(t1)).not.toBe(mo)                                 // bản Bộ B của tờ 1: không trùng khóa tờ 1 (Bộ A) đang mở
    expect(t1.chinh.features[0].properties.ma_ban_ve).toBe('1_1')
    expect(t4.cach).toBe('hai_cap')                                 // tờ 4: Bộ B là lớp chính — như Cả xã
    expect(t4.chinh.features[0].properties.ma_to_thua).toBe('4_1')
    w.unmount()
  })
})
