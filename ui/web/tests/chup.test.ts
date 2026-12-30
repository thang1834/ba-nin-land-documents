// Trang Chụp CCCD + ký của bản web (components/chup — 18/11/2026): phần thuần, đổi mã ghép lấy phiên, trang đọc đơn đang mở và gửi ảnh.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h, ref } from 'vue'
import ui from '@nuxt/ui/vue-plugin'
import OverlayProvider from '@nuxt/ui/components/OverlayProvider.vue'
import { TooltipProvider } from 'reka-ui'
import { _datMoiTruong } from '../src/api/trung-tam'
import { _datFetchWeb, dangNhapMaGhep, KHOA_DAU, KHOA_THIET_BI, phienWeb, tenThietBi, web } from '../src/api/web'
import {
  cauDaGui, chuanDon, coGianNet, diemKy, KHOA_DIA_BAN_CHUP, laTrangChup, maGhepTuUrl, trangThaiMuc,
} from '../src/components/chup/chup'
import KyToanMan from '../src/components/chup/KyToanMan.vue'
import { matKeTiep, taoHangDoiNen } from '../src/components/chup/chup-cccd'
import TrangChup from '../src/components/chup/TrangChup.vue'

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

beforeEach(() => {
  sessionStorage.clear()
  localStorage.clear()
  web.canDangNhap = false
})
afterEach(() => {
  datBase(null)
  history.replaceState(null, '', '/')
})

describe('phần thuần', () => {
  it('nhận trang chụp và mã trên địa chỉ', () => {
    expect(laTrangChup('/lam-viec/chup')).toBe(true)
    expect(laTrangChup('/lam-viec/chup/')).toBe(true)
    expect(laTrangChup('/lam-viec/nhap_don')).toBe(false)
    expect(laTrangChup('/chup')).toBe(false)
    expect(maGhepTuUrl(`?ghep=${MA}`)).toBe(MA)
    expect(maGhepTuUrl('?ghep=ngan')).toBeNull()
    expect(maGhepTuUrl('?ghep=<script>aaaaaaaaaaaaaaaaaaaa')).toBeNull()
    expect(maGhepTuUrl('')).toBeNull()
  })

  it('nhãn từng ảnh và câu sau khi gửi', () => {
    const don = chuanDon({ id: '9', anh: { truoc: { cat: true }, sau: { cat: false, canh_bao: ['Chụp lại cho rõ'] }, chu_ky: { cat: false } } })
    expect(don.id).toBe(9)
    expect(trangThaiMuc(don, 'truoc')).toMatchObject({ co: true, mau: 'success', nhan: 'Đã cắt thẻ' })
    expect(trangThaiMuc(don, 'sau')).toMatchObject({ mau: 'warning', nhan: 'Chưa cắt được thẻ', canhBao: ['Chụp lại cho rõ'] })
    expect(trangThaiMuc(don, 'chu_ky')).toMatchObject({ mau: 'success', nhan: 'Đã ký' })
    expect(trangThaiMuc(null, 'truoc')).toMatchObject({ co: false, nhan: 'Chưa có' })
    expect(cauDaGui(don, 'truoc')).toEqual({ cau: 'Mặt trước: đã cắt thẻ', muc: 'success' })
    expect(cauDaGui(don, 'sau')).toEqual({ cau: 'Chụp lại cho rõ', muc: 'warning' })
    expect(cauDaGui(don, 'chu_ky')).toEqual({ cau: 'Đã gửi chữ ký', muc: 'success' })
  })

  it('toạ độ ký: khung thường và khung quay 90° (cầm dọc)', () => {
    const hop = { left: 10, top: 20, right: 210, width: 200, height: 100 }
    expect(diemKy(110, 70, hop, false, 400, 200)).toEqual([200, 100])
    // quay: chiều ngang canvas chạy dọc màn hình; hộp bao trên màn hình rộng 100 (cao canvas), cao 400 (rộng canvas)
    const quay = { left: 0, top: 0, right: 100, width: 100, height: 400 }
    expect(diemKy(100, 0, quay, true, 400, 100)).toEqual([0, 0])            // góc trên phải màn hình = gốc canvas
    expect(diemKy(0, 400, quay, true, 400, 100)).toEqual([400, 100])
  })

  it('một nút Chụp CCCD: mặt kế tiếp còn thiếu, đủ hai mặt thì null', () => {
    expect(matKeTiep({ truoc: false, sau: false })).toBe('truoc')
    expect(matKeTiep({ truoc: true, sau: false })).toBe('sau')       // mặt trước vừa chụp đang xử lý nền cũng tính là có
    expect(matKeTiep({ truoc: false, sau: true })).toBe('truoc')
    expect(matKeTiep({ truoc: true, sau: true })).toBeNull()
  })

  it('hàng đợi nền: xếp việc trả lời ngay, chạy tuần tự, việc hỏng không chặn việc sau', async () => {
    const hang = taoHangDoiNen()
    const thuTu: string[] = []
    let moKhoa!: () => void
    const cho = new Promise<void>(r => { moKhoa = r })
    const v1 = hang.them(async () => { thuTu.push('truoc-dau'); await cho; thuTu.push('truoc-xong') })
    const v2 = hang.them(async () => { thuTu.push('sau') })
    const v3 = hang.them(async () => { throw new Error('hỏng') })
    const v4 = hang.them(async () => { thuTu.push('ky') })
    await flushPromises()
    expect(thuTu).toEqual(['truoc-dau'])                              // mặt sau đã xếp nhưng chưa chạy chồng lên mặt trước
    moKhoa()
    await v1; await v2
    await expect(v3).rejects.toThrow('hỏng')
    await v4
    expect(thuTu).toEqual(['truoc-dau', 'truoc-xong', 'sau', 'ky'])
  })

  it('đổi cỡ khung: nét co giãn đều, ở giữa', () => {
    const [n] = coGianNet([{ r: 4, d: [[0, 0], [100, 50]] }], [100, 50], [400, 100])
    expect(n).toEqual({ r: 8, d: [[100, 0], [300, 100]] })
    expect(coGianNet([{ r: 4, d: [[1, 1]] }], [0, 0], [10, 10])[0]!.d).toEqual([[1, 1]])
  })
})

describe('khung ký toàn màn hình (KyToanMan — UModal fullscreen)', () => {
  const coMan = { w: window.innerWidth, h: window.innerHeight }
  function datMan(w: number, h: number) {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: w })
    Object.defineProperty(window, 'innerHeight', { configurable: true, value: h })
  }
  afterEach(() => {
    datMan(coMan.w, coMan.h)
    vi.restoreAllMocks()
  })
  function gan(mo = true) {
    return mount(defineComponent({
      setup() {
        const m = ref(mo)
        return () => h(TooltipProvider, null, () => h(KyToanMan, { open: m.value, 'onUpdate:open': (v: boolean) => { m.value = v } }))
      },
    }), { global: { plugins: [ui] }, attachTo: document.body })
  }
  const hop = () => document.querySelector<HTMLElement>('[role="dialog"]')
  const nutKy = (chu: string) => [...hop()!.querySelectorAll('button')].find(b => b.textContent!.trim() === chu || b.getAttribute('aria-label') === chu)!
  const cham = (c: Element, loai: string, x: number, y: number, id = 1) =>
    c.dispatchEvent(new PointerEvent(loai, { pointerId: id, clientX: x, clientY: y, bubbles: true, cancelable: true, pointerType: 'touch' }))

  it('hộp thoại tên "Ký toàn màn hình", khóa cuộn nền; ký bằng chạm → Hoàn tác / Xóa hết / Gửi chữ ký trả PNG; Esc đóng', async () => {
    datMan(812, 375)                                                     // cầm ngang: không quay
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (cb: BlobCallback) { cb(new Blob(['png'], { type: 'image/png' })) })
    const w = gan()
    await flushPromises()
    const d = hop()!
    expect(d).not.toBeNull()
    expect(document.getElementById(d.getAttribute('aria-labelledby')!)!.textContent).toBe('Ký toàn màn hình')
    expect(document.body.style.overflow).toBe('hidden')
    expect(d.querySelector('.ky-tm--xoay')).toBeNull()
    expect(d.textContent).toContain('Ký vào đây')
    expect(nutKy('Gửi chữ ký').disabled).toBe(true)
    expect(nutKy('Hoàn tác').disabled).toBe(true)
    const c = d.querySelector('canvas[aria-label="Khung ký"]')!
    cham(c, 'pointerdown', 10, 10)
    cham(c, 'pointerdown', 50, 50, 2)                                    // ngón thứ hai lúc đang ký: bỏ qua
    cham(c, 'pointermove', 20, 20)
    cham(c, 'pointerup', 20, 20)
    await flushPromises()
    expect(d.textContent).not.toContain('Ký vào đây')
    expect(nutKy('Gửi chữ ký').disabled).toBe(false)
    nutKy('Hoàn tác').click()
    await flushPromises()
    expect(nutKy('Gửi chữ ký').disabled).toBe(true)
    cham(c, 'pointerdown', 10, 10)
    cham(c, 'pointerup', 10, 10)
    cham(c, 'pointerdown', 30, 30)
    cham(c, 'pointerup', 30, 30)
    await flushPromises()
    nutKy('Xóa hết').click()
    await flushPromises()
    expect(nutKy('Gửi chữ ký').disabled).toBe(true)
    cham(c, 'pointerdown', 10, 10)
    cham(c, 'pointerup', 10, 10)
    await flushPromises()
    nutKy('Gửi chữ ký').click()
    await flushPromises()
    const ky = w.findComponent(KyToanMan)
    expect(ky.emitted('xong')).toHaveLength(1)
    expect((ky.emitted('xong')![0]![0] as Blob).type).toBe('image/png')
    d.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await flushPromises()
    expect(ky.emitted('update:open')!.at(-1)).toEqual([false])
    expect(hop()).toBeNull()
    w.unmount()
  })

  it('cầm dọc → khối quay 90°; Hủy đóng; mở lại thì khung trống', async () => {
    datMan(375, 812)
    const w = gan()
    await flushPromises()
    expect(hop()!.querySelector('.ky-tm--xoay')).not.toBeNull()
    const c = hop()!.querySelector('canvas')!
    cham(c, 'pointerdown', 10, 10)
    cham(c, 'pointerup', 10, 10)
    await flushPromises()
    expect(nutKy('Gửi chữ ký').disabled).toBe(false)
    nutKy('Hủy').click()
    await flushPromises()
    expect(hop()).toBeNull()
    await w.findComponent(KyToanMan).setValue(true, 'open')
    await flushPromises()
    expect(nutKy('Gửi chữ ký').disabled).toBe(true)
    w.unmount()
  })
})

describe('đổi mã ghép', () => {
  beforeEach(() => datBase('/lam-viec/'))

  it('thiết bị loại web, xin cookie (máy chủ đặt cookie của phiên trình duyệt), trang chỉ nhớ dấu đăng nhập; trả địa bàn của mã', async () => {
    const gui: unknown[] = []
    _datFetchWeb(async (url, init) => {
      gui.push([String(url), JSON.parse(String(init?.body))])
      return json({ phien: 'p-dt', thiet_bi_id: 51, het_han_luc: '', nguoi: { email: 'a@gmail.com' }, dia_ban_id: 5 })
    })
    expect(await dangNhapMaGhep(MA)).toBe(5)
    expect(gui[0]).toEqual(['/api/v1/dang-nhap/ma-ghep', { ma: MA, thiet_bi: { ten: tenThietBi(), loai: 'web' }, cookie: true }])
    expect(localStorage.getItem(KHOA_DAU)).toBeTruthy()
    expect(localStorage.getItem(KHOA_THIET_BI)).toBe('51')
    expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toContain('p-dt')
  })
})

describe('trang Chụp CCCD, ký', () => {
  beforeEach(() => datBase('/lam-viec/'))

  function gan() {
    return mount(defineComponent({ render: () => h(TooltipProvider, null, () => [h(TrangChup), h(OverlayProvider)]) }),
      { global: { plugins: [ui] }, attachTo: document.body })
  }

  it('quét mã → bỏ mã khỏi địa chỉ, hiện đơn đang mở, gửi ảnh vào đơn đó; máy tính mở đơn mới → trang theo', async () => {
    history.replaceState(null, '', `/lam-viec/chup?ghep=${MA}`)
    _datFetchWeb(async () => json({ phien: 'p-dt', thiet_bi_id: 51, nguoi: { email: 'a@gmail.com' }, dia_ban_id: 5 }))
    const goi: { duong: string; form?: Record<string, string> }[] = []
    let donId = 9
    _datMoiTruong(async (url, init) => {
      const duong = new URL(String(url)).pathname
      if (init?.body instanceof FormData) {
        goi.push({ duong, form: { don_id: String(init.body.get('don_id')), loai: String(init.body.get('loai')) } })
        return json({ id: '9', rev: 3, anh: { truoc: { cat: true }, sau: { cat: true } }, cccd: { ho_ten: 'Người Thử' } })
      }
      goi.push({ duong })
      return json(donId === 9 ? { id: 9, rev: 2, anh: { truoc: { cat: true } }, cccd: { so: '', ho_ten: 'Người Thử', nguon: 'qr' } }
        : { id: donId, rev: 1, anh: {}, cccd: { so: '', ho_ten: '', nguon: '' } })
    }, null)
    URL.createObjectURL = vi.fn(() => 'blob:xem')
    URL.revokeObjectURL = vi.fn()
    const w = gan()
    await flushPromises()
    expect(location.search).toBe('')
    expect(phienWeb()).toBeTruthy()
    expect(sessionStorage.getItem(KHOA_DIA_BAN_CHUP)).toBe('5')
    expect(goi[0]).toEqual({ duong: '/api/v1/dia-ban/5/don-mo' })
    expect(w.text()).toContain('Người Thử')
    expect(w.text()).toContain('Đã cắt thẻ')
    expect(w.text()).toContain('Chụp CCCD · mặt sau')
    // chụp mặt sau: input file capture=environment (ô thứ ba là Chỉ in CCCD giữ sống bằng v-show, #1767)
    const o = w.findAll('input[type="file"]')
    expect(o).toHaveLength(3)
    expect(o[1]!.attributes('capture')).toBe('environment')
    Object.defineProperty(o[1]!.element, 'files', { value: [new File([new Uint8Array([0xff, 0xd8, 0xff])], 's.jpg', { type: 'image/jpeg' })],
      configurable: true })
    await o[1]!.trigger('change')
    await flushPromises()
    expect(goi.at(-1)).toEqual({ duong: '/api/v1/dia-ban/5/nhap-don/anh', form: { don_id: '9', loai: 'sau' } })
    expect(w.text()).toContain('Chụp CCCD · đủ 2 mặt')
    expect(w.find('[aria-label="Chụp lại mặt trước"]').exists()).toBe(true)
    expect(w.find('[aria-label="Chụp lại mặt sau"]').exists()).toBe(true)
    // máy tính bấm Đơn mới → trang hiện lại thì đọc đơn đang mở mới
    donId = 10
    document.dispatchEvent(new Event('visibilitychange'))
    await flushPromises()
    expect(w.text()).not.toContain('Người Thử')
    expect(w.text()).toContain('Chụp CCCD · mặt trước')
    w.unmount()
  })

  it('chụp mặt trước đang gửi nền: nút chính đã sang mặt sau, không khóa; chụp tiếp được, gửi tuần tự sau mặt trước', async () => {
    localStorage.setItem(KHOA_DAU, 'p-dt')
    sessionStorage.setItem(KHOA_DIA_BAN_CHUP, '5')
    history.replaceState(null, '', '/lam-viec/chup')
    const goi: string[] = []
    let moTruoc!: (r: Response) => void
    _datMoiTruong(async (_url, init) => {
      if (init?.body instanceof FormData) {
        const loai = String(init.body.get('loai'))
        goi.push(loai)
        if (loai === 'truoc') return new Promise<Response>(r => { moTruoc = r })   // máy chủ đang cắt/đọc mặt trước
        return json({ id: '9', rev: 3, anh: { truoc: { cat: true }, sau: { cat: true } }, cccd: { ho_ten: 'Người Thử' } })
      }
      return json({ id: 9, rev: 1, anh: {}, cccd: { so: '', ho_ten: '', nguon: '' } })
    }, null)
    URL.createObjectURL = vi.fn(() => 'blob:xem')
    URL.revokeObjectURL = vi.fn()
    const w = gan()
    await flushPromises()
    const nutChinh = () => w.findAll('button').find(b => b.text().includes('Chụp CCCD'))!
    expect(nutChinh().text()).toContain('Chụp CCCD · mặt trước')
    const o = w.findAll('input[type="file"]')
    const chon = async (i: number, ten: string) => {
      Object.defineProperty(o[i]!.element, 'files', { value: [new File([new Uint8Array([0xff, 0xd8, 0xff])], ten, { type: 'image/jpeg' })], configurable: true })
      await o[i]!.trigger('change')
      await flushPromises()
    }
    await chon(0, 't.jpg')
    expect(goi).toEqual(['truoc'])
    expect(w.text()).toContain('Đang xử lý…')                          // trạng thái ở thẻ mặt trước
    expect(nutChinh().text()).toContain('Chụp CCCD · mặt sau')         // không chờ mặt trước xong
    expect((nutChinh().element as HTMLButtonElement).disabled).toBe(false)
    await chon(1, 's.jpg')                                             // chụp mặt sau ngay, xem trước hiện ngay
    expect(w.findAll('img.chup__xem')).toHaveLength(2)
    expect(goi).toEqual(['truoc'])                                     // gửi mặt sau xếp sau mặt trước trong hàng đợi nền
    moTruoc(json({ id: '9', rev: 2, anh: { truoc: { cat: true } }, cccd: { ho_ten: 'Người Thử' } }))
    await flushPromises()
    expect(goi).toEqual(['truoc', 'sau'])
    expect(nutChinh().text()).toContain('Chụp CCCD · đủ 2 mặt')
    w.unmount()
  })

  it('không mã, chưa có phiên → nhắc quét mã; mã đã dùng → câu rõ', async () => {
    history.replaceState(null, '', '/lam-viec/chup')
    let w = gan()
    await flushPromises()
    expect(w.text()).toContain('Quét mã trên máy tính')
    w.unmount()
    history.replaceState(null, '', `/lam-viec/chup?ghep=${MA}`)
    _datFetchWeb(async () => json({ ma: 'token_sai', loi: 'Mã ghép sai' }, 401))
    w = gan()
    await flushPromises()
    expect(w.text()).toContain('Mã đã dùng hoặc hết hạn')
    expect(phienWeb()).toBeNull()
    w.unmount()
  })

  it('chưa có đơn đang mở → nhắc mở Nhập đơn trên máy tính', async () => {
    localStorage.setItem(KHOA_DAU, 'p-dt')
    sessionStorage.setItem(KHOA_DIA_BAN_CHUP, '5')
    history.replaceState(null, '', '/lam-viec/chup')
    _datMoiTruong(async () => json({ id: null }), null)
    const w = gan()
    await flushPromises()
    expect(w.text()).toContain('Chưa có đơn đang mở')
    w.unmount()
  })
})
