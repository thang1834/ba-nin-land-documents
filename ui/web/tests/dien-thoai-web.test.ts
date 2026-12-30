// Trang Điện thoại của bản web (components/chup — 19/11/2026): mục Hồ sơ (chụp GCN / GT cho trang Tiếp nhận), Ký bù, Tripod; mã của
// trang Tiếp nhận mở sẵn mục Hồ sơ. Mục CCCD, ký thử ở chup.test.ts.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import ui from '@nuxt/ui/vue-plugin'
import OverlayProvider from '@nuxt/ui/components/OverlayProvider.vue'
import { TooltipProvider } from 'reka-ui'
import { _datMoiTruong } from '../src/api/trung-tam'
import { _datFetchWeb, KHOA_DAU, KHOA_NGUOI, web } from '../src/api/web'
import { _datKhoCho } from '../src/components/chup/hang-doi-gui'
import {
  cauDangGui, coKhung, dongHoSo, KHOA_DIA_BAN_CHUP, KHOA_MUC_CHUP, KHOA_THON_CHUP, khoaAnh, mucTuUrl, trangNhom,
} from '../src/components/chup/chup'
import KyToanMan from '../src/components/chup/KyToanMan.vue'
import TrangChup from '../src/components/chup/TrangChup.vue'
import type { HoSoTt, TrangTt } from '../src/components/tiep_nhan/trung-tam'

const MA = 'AbCdEfGhIjKlMnOpQrStUvWxYz012345'

function json(than: unknown, status = 200) {
  return new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
}
function datBase(href: string | null) {
  document.head.querySelectorAll('base').forEach(b => b.remove())
  if (href) {
    const b = document.createElement('base')
    b.href = href
    document.head.prepend(b)
  }
}
const trang = (id: number, loai: 'GCN' | 'GT', stt: number, them: Partial<TrangTt> = {}): TrangTt =>
  ({ id, loai, stt, rong: 100, cao: 100, xoay: 0, canh_bao: [], ...them })
function hoSo(p: Partial<HoSoTt> = {}): HoSoTt {
  const t = p.trang ?? []
  return { id: 7, ngay: '2026-11-19', thon: 'Thôn Một', ma: null, can_kiem: false, ly_do_kiem: '', ma_nguon: '', trang_thai: 'dang_chup',
    ten_trang_thai: 'Đang chụp', rev: 1, mo_lai: false, thieu: '', thiet_bi: { ten: 'iPhone' }, gio: '08:00', chuyen: null, ...p, trang: t,
    so_trang: { GCN: t.filter(x => x.loai === 'GCN').length, GT: t.filter(x => x.loai === 'GT').length } }
}
function gan() {
  return mount(defineComponent({ render: () => h(TooltipProvider, null, () => [h(TrangChup), h(OverlayProvider)]) }),
    { global: { plugins: [ui] }, attachTo: document.body })
}
const nut = (w: ReturnType<typeof gan>, chu: string) => w.findAll('button').find(b => b.text().trim() === chu)

beforeEach(() => {
  sessionStorage.clear()
  localStorage.clear()
  web.canDangNhap = false
  _datKhoCho(null)
  datBase('/lam-viec/')
  URL.createObjectURL = vi.fn(() => 'blob:xem')
  URL.revokeObjectURL = vi.fn()
})
afterEach(() => {
  datBase(null)
  history.replaceState(null, '', '/')
})

describe('phần thuần', () => {
  it('mục trên địa chỉ, nhóm trang, dòng hồ sơ, khóa ảnh, câu gửi, cỡ khung', () => {
    expect(mucTuUrl(`?muc=ho_so&ghep=${MA}`)).toBe('ho_so')
    expect(mucTuUrl('?muc=tripod')).toBe('tripod')
    expect(mucTuUrl('?muc=chi_in')).toBe('chi_in')
    expect(mucTuUrl('?muc=la')).toBeNull()
    expect(mucTuUrl('')).toBeNull()
    const h = hoSo({ trang: [trang(3, 'GT', 1), trang(2, 'GCN', 2), trang(1, 'GCN', 1)], thieu: 'Thiếu GT' })
    expect(trangNhom(h, 'GCN').map(t => t.id)).toEqual([1, 2])
    expect(trangNhom(null, 'GT')).toEqual([])
    expect(dongHoSo(h)).toBe('Thôn Một · GCN 2 · GT 1 · Thiếu GT')                 // không ghi Đang chụp (bỏ bước Hoàn tất)
    expect(dongHoSo(hoSo({ trang_thai: 'da_chuyen', ten_trang_thai: 'Đã chuyển' }))).toBe('Thôn Một · GCN 0 · GT 0 · Đã chuyển')
    expect(khoaAnh(trang(1, 'GCN', 1))).not.toBe(khoaAnh(trang(1, 'GCN', 1, { xoay: 90 })))
    expect(cauDangGui(0, 1)).toBe('Đang gửi ảnh…')
    expect(cauDangGui(1, 3)).toBe('Đang gửi ảnh 2/3…')
    expect(coKhung({ videoWidth: 0, videoHeight: 0 })).toBeNull()
    expect(coKhung({ videoWidth: 3840, videoHeight: 2160 })).toEqual({ rong: 3840, cao: 2160 })
  })
})

describe('mục Hồ sơ', () => {
  it('mã của trang Tiếp nhận mở mục Hồ sơ; Hồ sơ mới → chụp GCN (gửi kèm op) → nhập mã → Hồ sơ kế tiếp (không Hoàn tất)', async () => {
    history.replaceState(null, '', `/lam-viec/chup?muc=ho_so&ghep=${MA}`)
    _datFetchWeb(async () => json({ phien: 'p-dt', thiet_bi_id: 51, nguoi: { email: 'a@gmail.com' }, dia_ban_id: 5 }))
    let h = hoSo()
    let soHoSo = 7
    const goi: { m: string; duong: string; than?: unknown; form?: Record<string, string> }[] = []
    _datMoiTruong(async (url, init) => {
      const u = new URL(String(url))
      const m = init?.method ?? 'GET'
      const duong = u.pathname + u.search
      if (init?.body instanceof FormData) {
        const f = init.body
        goi.push({ m, duong, form: { loai: String(f.get('loai')), op: String(f.get('op')) } })
        h = hoSo({ ...h, trang: [...h.trang, trang(h.trang.length + 1, f.get('loai') as 'GCN', h.trang.length + 1)] })
        return json({ trang: h.trang.at(-1), rev: 2, da_co: false })
      }
      const than = init?.body ? JSON.parse(String(init.body)) : undefined
      goi.push({ m, duong, than })
      if (u.pathname.endsWith('/anh')) return new Response(new Blob(['x']), { status: 200 })
      if (m === 'GET' && u.pathname === '/api/v1/dia-ban') return json([{ id: 5, ma: 'bac_ninh/viet_yen', ten_tinh: 'Bắc Ninh', ten_xa: 'Việt Yên', cap_xa: 'Phường' }])
      if (m === 'GET' && u.pathname === '/api/v1/dia-ban/5/tiep-nhan') {
        return json({ ho_so: [], thon: ['Thôn Một', 'Thôn Hai'], hom_nay: '2026-11-19', ngay: '2026-11-19', cac_ngay: [] })
      }
      if (m === 'POST' && u.pathname === '/api/v1/dia-ban/5/tiep-nhan') {
        h = hoSo({ id: soHoSo++, thon: than.thon })
        return json(h, 201)
      }
      if (m === 'PUT' && u.pathname.endsWith('/ma')) {
        h = hoSo({ ...h, ma: than.ma, rev: 3 })
        return json(h)
      }
      return json(h)
    }, null)
    const w = gan()
    await flushPromises()
    expect(location.search).toBe('')
    expect(sessionStorage.getItem(KHOA_MUC_CHUP)).toBe('ho_so')
    expect(w.text()).toContain('Chưa có hồ sơ nào hôm nay')
    expect(goi.filter(g => g.duong.includes('/tiep-nhan'))[0]).toMatchObject({ m: 'GET', duong: '/api/v1/dia-ban/5/tiep-nhan?cua_toi=1' })
    expect(w.findAll('label').map(l => l.text())).toContain('TDP')            // phường có tổ dân phố, không phải thôn (27/11/2026)
    expect(localStorage.getItem(KHOA_THON_CHUP)).toBe('Thôn Một')
    await nut(w, 'Hồ sơ mới')!.trigger('click')
    await flushPromises()
    expect(goi.find(g => g.m === 'POST')).toMatchObject({ duong: '/api/v1/dia-ban/5/tiep-nhan', than: { thon: 'Thôn Một' } })
    expect(w.text()).toContain('Chờ GCN')
    // Chụp GCN: input capture=environment của nhóm GCN; Ảnh: chọn nhiều (ô thứ năm là Chỉ in CCCD giữ sống bằng v-show, #1767)
    const o = w.findAll('input[type="file"]')
    expect(o).toHaveLength(5)
    expect(o[0]!.attributes('capture')).toBe('environment')
    expect(o[1]!.attributes('multiple')).toBeDefined()
    const anh = (ten: string) => new File([new Uint8Array([0xff, 0xd8, 0xff])], ten, { type: 'image/jpeg' })
    Object.defineProperty(o[1]!.element, 'files', { value: [anh('a.jpg'), anh('b.jpg')], configurable: true })
    await o[1]!.trigger('change')
    await flushPromises()
    const gui = goi.filter(g => g.form)
    expect(gui.map(g => [g.duong, g.form!.loai])).toEqual([['/api/v1/tiep-nhan/7/trang', 'GCN'], ['/api/v1/tiep-nhan/7/trang', 'GCN']])
    expect(gui[0]!.form!.op).not.toBe(gui[1]!.form!.op)
    expect(w.text()).toContain('GCN · 2 trang')
    // nhập mã rồi Hồ sơ kế tiếp → hồ sơ mới cùng thôn, không gọi Hoàn tất
    await nut(w, 'Nhập mã')!.trigger('click')
    await flushPromises()
    await w.find('form input').setValue('AA 00305474')
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(goi.find(g => g.m === 'PUT')).toMatchObject({ duong: '/api/v1/tiep-nhan/7/ma', than: { ma: 'AA 00305474', rev: 1, boi: 'dien_thoai' } })
    expect(nut(w, 'Hoàn tất')).toBeUndefined()
    await nut(w, 'Hồ sơ kế tiếp')!.trigger('click')
    await flushPromises()
    expect(goi.some(g => g.duong.endsWith('/hoan-tat'))).toBe(false)
    expect(goi.filter(g => g.m === 'POST' && g.duong === '/api/v1/dia-ban/5/tiep-nhan')).toHaveLength(2)
    expect(w.text()).toContain('Chờ GCN')
    w.unmount()
  })

  it('mất mạng → ảnh vào hàng đợi, hiện "1 ảnh đang chờ gửi"; có mạng lại → tự gửi tiếp cùng op', async () => {
    localStorage.setItem(KHOA_DAU, 'p-dt')
    localStorage.setItem(KHOA_NGUOI, 'a@gmail.com')
    sessionStorage.setItem(KHOA_DIA_BAN_CHUP, '5')
    sessionStorage.setItem(KHOA_MUC_CHUP, 'ho_so')
    sessionStorage.setItem('banin_chup_ho_so', '7')
    history.replaceState(null, '', '/lam-viec/chup')
    let mang = false
    const op: string[] = []
    let h = hoSo()
    _datMoiTruong(async (url, init) => {
      const u = new URL(String(url))
      if (init?.body instanceof FormData) {
        op.push(String(init.body.get('op')))
        if (!mang) throw new TypeError('Failed to fetch')
        h = hoSo({ trang: [trang(1, 'GCN', 1)] })
        return json({ trang: h.trang[0], rev: 2, da_co: false })
      }
      if (u.pathname === '/api/v1/dia-ban/5/tiep-nhan') return json({ ho_so: [], thon: ['Thôn Một'] })
      if (u.pathname.endsWith('/anh')) return new Response(new Blob(['x']))
      return json(h)
    }, null)
    const w = gan()
    await flushPromises()
    expect(w.text()).toContain('ảnh chưa gửi sẽ mất nếu đóng trang')     // trình duyệt thử không có IndexedDB: lùi về bộ nhớ
    const o = w.findAll('input[type="file"]')
    Object.defineProperty(o[0]!.element, 'files', { value: [new File([new Uint8Array([0xff, 0xd8, 0xff])], 'IMG_1.jpg', { type: 'image/jpeg' })], configurable: true })
    await o[0]!.trigger('change')
    await flushPromises()
    expect(op).toHaveLength(1)
    expect(w.text()).toContain('1 ảnh đang chờ gửi · mất mạng')
    expect(w.find('[aria-label="GCN: ảnh chờ gửi"]').exists()).toBe(true)
    mang = true
    window.dispatchEvent(new Event('online'))
    await flushPromises()
    expect(op).toEqual([op[0], op[0]])                                    // gửi lại đúng op cũ
    expect(w.text()).not.toContain('đang chờ gửi')
    expect(w.text()).toContain('GCN · 1 trang')
    w.unmount()
  })

  it('hồ sơ vừa đổi ở máy tính (409 du_lieu_doi) → nạp bản mới, báo làm lại', async () => {
    localStorage.setItem(KHOA_DAU, 'p-dt')
    sessionStorage.setItem(KHOA_DIA_BAN_CHUP, '5')
    sessionStorage.setItem(KHOA_MUC_CHUP, 'ho_so')
    sessionStorage.setItem('banin_chup_ho_so', '7')
    history.replaceState(null, '', '/lam-viec/chup')
    const moi = hoSo({ ma: 'AB 11111111', rev: 4, trang: [trang(1, 'GCN', 1)] })
    _datMoiTruong(async (url, init) => {
      const u = new URL(String(url))
      if (u.pathname === '/api/v1/dia-ban/5/tiep-nhan') return json({ ho_so: [], thon: ['Thôn Một'] })
      if (u.pathname.endsWith('/anh')) return new Response(new Blob(['x']))
      if (init?.method === 'PUT') return json({ ma: 'du_lieu_doi', loi: 'đổi', hien_tai: moi }, 409)
      return json(hoSo({ trang: [trang(1, 'GCN', 1)] }))
    }, null)
    const w = gan()
    await flushPromises()
    expect(w.text()).toContain('Chưa có mã')                       // F5: mở lại hồ sơ đang làm
    await nut(w, 'Nhập mã')!.trigger('click')
    await flushPromises()
    await w.find('form input').setValue('AB 22222222')
    await w.find('form').trigger('submit')
    await flushPromises()
    await nut(w, 'Hủy')!.trigger('click')
    await flushPromises()
    expect(w.text()).toContain('AB 11111111')
    w.unmount()
  })
})

describe('mục Ký bù', () => {
  it('danh sách đơn chưa ký → chạm đơn, ký → gửi chữ ký chờ, đơn rời danh sách', async () => {
    localStorage.setItem(KHOA_DAU, 'p-dt')
    sessionStorage.setItem(KHOA_DIA_BAN_CHUP, '5')
    sessionStorage.setItem(KHOA_MUC_CHUP, 'ky_bu')
    history.replaceState(null, '', '/lam-viec/chup')
    const goi: string[] = []
    _datMoiTruong(async (url, init) => {
      const u = new URL(String(url))
      goi.push(`${init?.method ?? 'GET'} ${u.pathname}`)
      if (u.pathname.endsWith('/chua-ky')) {
        return json({ ds: [{ id: 31, ho_ten: 'Nguyễn Văn A', ma: 'D-1', thon: 'Thôn Một', so_thua: '12', ngay: '18/11/2026' }] })
      }
      return json({ ma: 'D-1', cho_ghep: true })
    }, null)
    const w = gan()
    await flushPromises()
    expect(goi[0]).toBe('GET /api/v1/dia-ban/5/don/chua-ky')
    expect(w.text()).toContain('Nguyễn Văn A')
    await w.findAll('button').find(b => b.text().includes('Nguyễn Văn A'))!.trigger('click')
    await flushPromises()
    w.findComponent(KyToanMan).vm.$emit('xong', new Blob(['png'], { type: 'image/png' }))
    await flushPromises()
    expect(goi.at(-1)).toBe('POST /api/v1/don/31/chu-ky-cho')
    expect(w.text()).toContain('Không có đơn chờ ký bù')
    w.unmount()
  })
})

describe('mục Tripod', () => {
  it('Bật → báo máy chủ cỡ khung, chờ lệnh, có lệnh thì chụp gửi ảnh vào lệnh; Tắt → báo máy chủ', async () => {
    localStorage.setItem(KHOA_DAU, 'p-dt')
    sessionStorage.setItem(KHOA_DIA_BAN_CHUP, '5')
    sessionStorage.setItem(KHOA_MUC_CHUP, 'tripod')
    history.replaceState(null, '', '/lam-viec/chup')
    const dung = vi.fn()
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true,
      value: { getUserMedia: vi.fn(async () => ({ getTracks: () => [{ stop: dung }], getVideoTracks: () => [{ readyState: 'live' }] })) } })
    vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined)
    Object.defineProperty(HTMLMediaElement.prototype, 'srcObject', { configurable: true, get: () => null, set: () => {} })
    Object.defineProperty(HTMLVideoElement.prototype, 'videoWidth', { configurable: true, get: () => 1920 })
    Object.defineProperty(HTMLVideoElement.prototype, 'videoHeight', { configurable: true, get: () => 1080 })
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ drawImage: vi.fn() } as unknown as CanvasRenderingContext2D)
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (cb: BlobCallback) { cb(new Blob(['jpg'])) })
    const goi: { duong: string; than?: unknown; kieu?: string }[] = []
    let lenh = 0
    const cho: { tha: (() => void) | null } = { tha: null }
    _datMoiTruong(async (url, init) => {
      const duong = new URL(String(url)).pathname
      if (init?.body instanceof FormData) {
        goi.push({ duong, kieu: String(init.body.get('kieu')) })
        return json({ ok: true, nhan: 'AB 1 · GCN trang 1' })
      }
      goi.push({ duong, than: init?.body ? JSON.parse(String(init.body)) : undefined })
      if (duong.endsWith('/tripod/lenh')) {
        if (lenh++ === 0) return json({ lenh: { id: 'l1', kieu: 'ho_so', nhan: 'AB 1 · GCN trang 1' } })
        await new Promise<void>(r => { cho.tha = r })
        return json({ ma: 'bi_thay', loi: 'Đã tắt' }, 409)
      }
      return json({ ok: true, thay: '' })
    }, null)
    const w = gan()
    await flushPromises()
    await nut(w, 'Bật tripod')!.trigger('click')
    await flushPromises()
    expect(goi[0]).toEqual({ duong: '/api/v1/dia-ban/5/tripod/bat', than: { rong: 1920, cao: 1080, kieu: 'khung' } })
    expect(goi.find(g => g.kieu)).toEqual({ duong: '/api/v1/tripod/lenh/l1/anh', kieu: 'khung' })
    expect(w.text()).toContain('Đã chụp 1 ảnh')
    expect(w.text()).toContain('Đang chờ máy tính bấm chụp')
    await nut(w, 'Tắt tripod')!.trigger('click')
    await flushPromises()
    expect(goi.at(-1)).toEqual({ duong: '/api/v1/dia-ban/5/tripod/tat', than: {} })
    expect(dung).toHaveBeenCalled()
    cho.tha?.()
    await flushPromises()
    expect(nut(w, 'Bật tripod')).toBeTruthy()
    w.unmount()
    vi.restoreAllMocks()
  })
})
