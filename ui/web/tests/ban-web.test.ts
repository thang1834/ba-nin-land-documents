// Bản web (api/web.ts, la-web.ts — docs/ban-web.md): nhận biết trang dưới /lam-viec/, phiên nhớ trên máy (localStorage), đăng nhập Google
// → phiên thiết bị loại web, client.ts không gọi máy chủ giao diện trên máy, trung-tam.ts lấy phiên của thẻ và bỏ phiên khi 401,
// Nơi làm luôn = Máy chủ trung tâm, khung trang cố định.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import ui from '@nuxt/ui/vue-plugin'
import OverlayProvider from '@nuxt/ui/components/OverlayProvider.vue'
import { TooltipProvider } from 'reka-ui'
import { _datInvoke } from '../src/api/app-ba-nin'
import { _datFetch, api, LoiApi } from '../src/api/client'
import { layHoiDap } from '../src/api/hoi-dap'
import { laWeb } from '../src/api/la-web'
import { themTrangCaiDat, useNoiLam, TRUNG_TAM } from '../src/api/noi-lam'
import { datNguCanh, trangThai } from '../src/api/trang-thai'
import { _datMoiTruong, layPhien, trungTam } from '../src/api/trung-tam'
import {
  _datFetchWeb, chonDiaBanDau, CHI_TRONG_APP, dangNhapGoogle, datPhienWeb, KHOA_DIA_BAN, KHOA_PHIEN, KHOA_THIET_BI, KHOA_THON, khoiDongWeb,
  MUC_QUAN_TRI_WEB, napNguoiWeb, nguCanhWeb, nhoThon, phienWeb, tenThietBi, thonDaNho, TRANG_WEB, trongAppWeb, web,
} from '../src/api/web'
import AppShell from '../src/components/chung/AppShell.vue'
import ChonDiaBanWeb from '../src/components/chung/ChonDiaBanWeb.vue'
import { useHoiRoiTrang } from '../src/components/chung/hoi-roi-trang'
import { apNguCanh, qt } from '../src/components/quan_tri_dia_ban/nguon'
import { MUC } from '../src/components/quan_tri_dia_ban/quan-tri'

const DB = [{ id: 5, ma: 'bac_ninh/cam_ly', ten_tinh: 'Bắc Ninh', ten_xa: 'Cẩm Lý', cap_tinh: 'Thành phố', cap_xa: 'Xã' },
  { id: 7, ma: 'bac_ninh/viet_yen', ten_tinh: 'Bắc Ninh', ten_xa: 'Việt Yên', cap_tinh: 'Thành phố', cap_xa: 'Phường' }]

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
  web.email = ''
})
afterEach(() => datBase(null))

describe('nhận biết bản web', () => {
  it('chỉ đúng khi <base href> nằm dưới /lam-viec/', () => {
    expect(laWeb()).toBe(false)
    datBase('/')
    expect(laWeb()).toBe(false)
    datBase('/lam-viec/')
    expect(laWeb()).toBe(true)
  })
})

describe('chế độ web', () => {
  beforeEach(() => datBase('/lam-viec/'))

  it('client.ts từ chối mọi lời gọi máy chủ giao diện trên máy, không gửi đi', async () => {
    let goi = 0
    _datFetch(async () => { goi++; return json({}) })
    await expect(api.get('/api/he-thong/khoi-dong')).rejects.toMatchObject({ status: 404, ma: 'chi_trong_app', loi: CHI_TRONG_APP })
    await expect(api.post('/api/ra-soat/luu', { a: 1 })).rejects.toBeInstanceOf(LoiApi)
    expect(goi).toBe(0)
  })

  it('đăng nhập Google: thiết bị loại web, nhớ phiên và thiết bị trên máy (mọi thẻ, đóng trình duyệt vẫn còn)', async () => {
    const gui: unknown[] = []
    _datFetchWeb(async (url, init) => {
      gui.push([String(url), JSON.parse(String(init?.body))])
      return json({ phien: 'p-1', thiet_bi_id: 42, het_han_luc: '', nguoi: { email: 'a@gmail.com' } })
    })
    web.canDangNhap = true
    await dangNhapGoogle('id-token')
    expect(gui[0]).toEqual(['/api/v1/dang-nhap/google', { id_token: 'id-token', thiet_bi: { ten: tenThietBi(), loai: 'web' } }])
    expect(localStorage.getItem(KHOA_PHIEN)).toBe('p-1')
    expect(sessionStorage.getItem(KHOA_PHIEN)).toBeNull()
    expect(localStorage.getItem(KHOA_THIET_BI)).toBe('42')
    expect(web).toMatchObject({ canDangNhap: false, email: 'a@gmail.com' })
    sessionStorage.clear()                                                // thẻ mới / mở lại trình duyệt: phiên vẫn còn
    web.email = ''
    napNguoiWeb()
    expect([phienWeb(), web.email]).toEqual(['p-1', 'a@gmail.com'])
    datPhienWeb(null)                                                     // Đăng xuất / hết phiên: bỏ khỏi máy
    expect([phienWeb(), localStorage.getItem(KHOA_PHIEN)]).toEqual([null, null])
    await dangNhapGoogle('id-token-2')
    expect((gui[1] as [string, { thiet_bi_id: number }])[1].thiet_bi_id).toBe(42)          // lần sau dùng lại thiết bị
  })

  it('Gmail chưa được cấp: câu của máy chủ, không ghi phiên', async () => {
    _datFetchWeb(async () => json({ ma: 'chua_duoc_cap', loi: 'Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.' }, 403))
    await expect(dangNhapGoogle('t')).rejects.toMatchObject({ status: 403, loi: 'Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.' })
    expect(phienWeb()).toBeNull()
  })

  it('trung-tam.ts: phiên nhớ trên máy, địa chỉ = nguồn gốc trang, không gửi X-BaNin-Ban; 401 → bỏ phiên, về màn đăng nhập', async () => {
    datPhienWeb('p-2', 'a@gmail.com')
    const hdr: Record<string, string>[] = []
    let tra = json(DB)
    _datMoiTruong(async (url, init) => {
      expect(String(url)).toBe(`${location.origin}/api/v1/dia-ban`)
      hdr.push(init?.headers as Record<string, string>)
      return tra
    }, null)
    expect(await layPhien()).toEqual({ may_chu: location.origin, phien: 'p-2', ban: '' })
    expect(await trungTam.get('/api/v1/dia-ban')).toEqual(DB)
    expect(hdr[0].Authorization).toBe('Bearer p-2')
    expect(hdr[0]['X-BaNin-Ban']).toBeUndefined()
    tra = json({ ma: 'chua_dang_nhap', loi: 'Phiên đã hết.' }, 401)
    await expect(trungTam.get('/api/v1/dia-ban')).rejects.toMatchObject({ status: 401 })
    expect(phienWeb()).toBeNull()
    expect(web.canDangNhap).toBe(true)
    expect(await layPhien()).toBeNull()
  })

  it('đăng nhập xong trên màn đăng nhập: vỏ tự khởi động, không treo ở "Đang mở giao diện…" tới khi F5 (18/11/2026)', async () => {
    _datFetchWeb(async () => json({ google_client_id: '' }))
    const goi: string[] = []
    _datMoiTruong(async (url) => {
      goi.push(new URL(String(url)).pathname)
      return String(url).endsWith('/api/v1/toi') ? json({ nguoi: { email: 'a@gmail.com', vai: 'thuong' } }) : json(DB)
    }, null)
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:p(.*)*', component: { render: () => h('p', 'trang') } }] })
    await router.push('/tien_do')
    // UTooltip cần TooltipProvider, UModal cần OverlayProvider (trong ứng dụng do UApp cấp)
    const w = mount(defineComponent({ render: () => h(TooltipProvider, null, () => [h(AppShell), h(OverlayProvider)]) }),
      { global: { plugins: [ui, router] } })
    await flushPromises()
    expect(web.canDangNhap).toBe(true)
    datPhienWeb('p-3', 'a@gmail.com')                          // màn đăng nhập ghi phiên rồi bị gỡ ngay — không còn ai phát `xong`
    await flushPromises()
    expect(goi).toContain('/api/v1/dia-ban')
    expect(w.text()).not.toContain('Đang mở giao diện')
    expect(w.text()).toContain('trang')
    w.unmount()
  })

  it('trang Hỏi đáp lấy nội dung từ máy chủ trung tâm, không gọi máy chủ giao diện trên máy', async () => {
    datPhienWeb('p-hd', 'a@gmail.com')
    const goi: string[] = []
    _datMoiTruong(async (url) => { goi.push(String(url)); return json({ muc: [], nhom: [] }) }, null)
    let goiMay = 0
    _datFetch(async () => { goiMay++; return json({}) })
    await layPhien(true)
    await layHoiDap('huong-dan')
    await layHoiDap('cau-hoi', { tim: 'ep chay lai' })
    expect(goi).toEqual([`${location.origin}/api/v1/hoi-dap/huong-dan`, `${location.origin}/api/v1/hoi-dap/cau-hoi?tim=ep+chay+lai`])
    expect(goiMay).toBe(0)
    datBase('/')                                             // giao diện trên máy: vẫn hỏi máy chủ giao diện
    await layHoiDap('huong-dan')
    expect(goiMay).toBe(1)
    expect(goi).toHaveLength(2)
  })

  it('Nơi làm luôn = Máy chủ trung tâm, kể cả khi máy nhớ "Trên máy này"', async () => {
    localStorage.setItem('gtdd_rs_noi_lam', 'may')
    datPhienWeb('p-3', 'a@gmail.com')
    _datMoiTruong(async () => json(DB), null)
    await layPhien(true)
    const nl = useNoiLam()
    await nl.sanSang
    expect(nl.tt.noiLam).toBe(TRUNG_TAM)
  })
})

describe('bản web trong app Bá Nin (app 0.7.0 — cửa sổ app mở thẳng /lam-viec/)', () => {
  const PHIEN_APP = { may_chu: 'https://app.banin.id.vn', phien: 'p-app', ban: '700' }
  beforeEach(() => datBase('/lam-viec/'))
  afterEach(() => _datInvoke(null))

  it('nhận biết: chỉ khi vừa là bản web vừa có lệnh của app', () => {
    expect(trongAppWeb()).toBe(false)                                    // trình duyệt thường
    _datInvoke(async () => null)
    expect(trongAppWeb()).toBe(true)
    datBase('/')
    expect(trongAppWeb()).toBe(false)                                    // trang 8501 trong app 0.6.x: không phải bản web
  })

  it('phiên lấy từ app (không sessionStorage), gọi chính máy chủ của trang kèm X-BaNin-Ban; app chưa có phiên → null', async () => {
    sessionStorage.setItem(KHOA_PHIEN, 'p-the-cu')                       // phiên thẻ cũ (nếu có) không được dùng trong app
    const lenh: string[] = []
    const hdr: Record<string, string>[] = []
    _datMoiTruong(async (url, init) => {
      expect(String(url)).toBe(`${location.origin}/api/v1/toi`)          // nguồn gốc của trang, không phải tên của app
      hdr.push(init?.headers as Record<string, string>)
      return json({ nguoi: { email: 'a@gmail.com' } })
    }, async l => { lenh.push(l); return PHIEN_APP })
    expect(await layPhien(true)).toEqual({ may_chu: location.origin, phien: 'p-app', ban: '700' })
    await trungTam.get('/api/v1/toi')
    expect(lenh).toEqual(['phien_trung_tam'])
    expect(hdr[0]).toMatchObject({ Authorization: 'Bearer p-app', 'X-BaNin-Ban': '700' })
    expect(sessionStorage.getItem(KHOA_PHIEN)).toBe('p-the-cu')          // không ghi gì vào thẻ
    _datMoiTruong(async () => json({}), async () => null)
    expect(await layPhien(true)).toBeNull()
  })

  it('trang Cài đặt (khối App Bá Nin) chỉ thêm khi bản web chạy trong app', async () => {
    trangThai.khoiDong = khoiDongWeb()
    await themTrangCaiDat()
    expect(trangThai.khoiDong.trang.map(t => t.ma)).not.toContain('cai_dat')
    _datInvoke(async () => null)
    await themTrangCaiDat()
    expect(trangThai.khoiDong.trang.map(t => t.ma)).toContain('cai_dat')
  })
})

describe('khung trang của bản web', () => {
  it('danh sách trang cố định, không có trang chỉ chạy trên máy', () => {
    const kd = khoiDongWeb()
    expect(kd.trang.map(t => t.duong_dan)).toEqual(['/tien_do', '/', '/so_theo_doi', '/ban_do', '/nhap_don', '/tiep_nhan', '/doi_ten_gcn', '/luong_ocr',
      '/ra_soat_ocr', '/huong_dan'])
    expect(kd.trang[0]).toMatchObject({ ma: 'tien_do', tieu_de: 'Tiến độ', nhom: 'Tổng quan', can_dia_ban: true })   // đứng đầu như bản trên máy
    expect(kd.trang.filter(t => t.mac_dinh).map(t => t.ma)).toEqual(['luong_excel'])
    expect(kd.trang.filter(t => !t.can_dia_ban).map(t => t.ma)).toEqual(['huong_dan'])       // Hỏi đáp mở được khi chưa được cấp địa bàn
    for (const ma of ['cai_dat', 'quan_tri']) expect(kd.trang.some(t => t.ma === ma)).toBe(false)
    expect(kd.trang).not.toBe(TRANG_WEB)
    expect(kd.che_do_kho).toBe('local')
  })

  it('trang Quản trị trên web: các mục làm được trên máy chủ trung tâm, đều là mục có thật', () => {
    const co = new Set(MUC.map(m => m.ma))
    for (const m of MUC_QUAN_TRI_WEB) expect(co.has(m)).toBe(true)
    expect([...MUC_QUAN_TRI_WEB]).toEqual(['tong_quan', 'tinh', 'xa', 'thon', 'bo_ban_do', 'to', 'tt_nguoi_dung', 'tt_thiet_bi', 'tt_nhat_ky'])
    for (const m of ['kho_thanh_vien', 'kho_viec_nen', 'kho_khoa', 'kho_che_do', 'tt_may_chu', 'dong_goi']) expect(MUC_QUAN_TRI_WEB).not.toContain(m)
  })

  it('mục địa bàn của trang Quản trị: bản web gọi máy chủ trung tâm kèm mã địa bàn đang làm; ghi xong đọc lại danh sách địa bàn', async () => {
    datBase('/lam-viec/')
    datPhienWeb('p-qt', 'a@gmail.com')
    web.dsDiaBan = DB
    datNguCanh(nguCanhWeb(DB[0]!), false)
    const goi: [string, string, unknown][] = []
    let ds = DB
    _datMoiTruong(async (url, init) => {
      goi.push([init?.method ?? 'GET', String(url).replace(location.origin, ''), init?.body ? JSON.parse(String(init.body)) : undefined])
      return json(String(url).endsWith('/api/v1/dia-ban') ? ds : { ok: true })
    }, null)
    let goiMay = 0
    _datFetch(async () => { goiMay++; return json({}) })
    await layPhien(true)
    await qt.get('/tong-quan')
    await qt.put('/to', { dong: [] })
    await qt.post('/thon/kiem', { dong: [], them: [], dia_ban: 'bac_ninh/viet_yen' })
    const q = '?dia_ban=bac_ninh%2Fcam_ly'
    expect(goi).toEqual([['GET', `/api/v1/quan-tri-dia-ban/tong-quan${q}`, undefined], ['PUT', `/api/v1/quan-tri-dia-ban/to${q}`, { dong: [] }],
      ['POST', `/api/v1/quan-tri-dia-ban/thon/kiem${q}`, { dong: [], them: [], dia_ban: 'bac_ninh/viet_yen' }]])
    expect(goiMay).toBe(0)
    // sửa tên xã đang làm: đọc lại danh sách, ô Địa bàn + tiêu đề thẻ theo tên mới, vẫn là địa bàn đó
    ds = [{ ...DB[0]!, ten_xa: 'Cẩm Lý Mới' }, DB[1]!]
    await apNguCanh(undefined, false)
    expect(trangThai.nguCanh).toMatchObject({ dia_ban: 'bac_ninh/cam_ly', ten_xa: 'Cẩm Lý Mới', tieu_de_tab: 'Bá Nin · Cẩm Lý Mới' })
    // tạo địa bàn mới: chuyển sang địa bàn đó và nhớ cho lần sau
    ds = [...ds, { id: 9, ma: 'bac_ninh/moi', ten_tinh: 'Bắc Ninh', ten_xa: 'Mới', cap_tinh: '', cap_xa: '' }]
    await apNguCanh(undefined, true, 'bac_ninh/moi')
    expect(trangThai.nguCanh?.dia_ban).toBe('bac_ninh/moi')
    expect(localStorage.getItem(KHOA_DIA_BAN)).toBe('bac_ninh/moi')
    expect(web.dsDiaBan).toHaveLength(3)
    datBase('/')                                             // giao diện trên máy: máy chủ giao diện, nhận ngữ cảnh máy chủ trả
    await qt.get('/tong-quan')
    expect(goiMay).toBe(1)
  })

  it('địa bàn: lần trước trên máy này, không còn được cấp thì địa bàn đầu', () => {
    expect(chonDiaBanDau(DB)?.ma).toBe('bac_ninh/cam_ly')
    localStorage.setItem(KHOA_DIA_BAN, 'bac_ninh/viet_yen')
    expect(chonDiaBanDau(DB)?.ma).toBe('bac_ninh/viet_yen')
    localStorage.setItem(KHOA_DIA_BAN, 'ha_noi/khac')
    expect(chonDiaBanDau(DB)?.ma).toBe('bac_ninh/cam_ly')
    expect(chonDiaBanDau([])).toBeNull()
    expect(nguCanhWeb(DB[1])).toMatchObject({ dia_ban: 'bac_ninh/viet_yen', ten_xa: 'Việt Yên', tdp: '', co_o_dia_ban: true, co_o_thon: true })
  })

  it('thôn: nhớ theo từng địa bàn trên máy này; ngữ cảnh lấy thôn đã nhớ của địa bàn, tên thẻ chỉ ghi địa bàn', () => {
    expect(thonDaNho('bac_ninh/cam_ly')).toBe('')
    nhoThon('bac_ninh/cam_ly', 'Hố Trúc')
    nhoThon('bac_ninh/viet_yen', 'TDP 1')
    expect(JSON.parse(localStorage.getItem(KHOA_THON)!)).toEqual({ 'bac_ninh/cam_ly': 'Hố Trúc', 'bac_ninh/viet_yen': 'TDP 1' })
    expect(nguCanhWeb(DB[0]!)).toMatchObject({ dia_ban: 'bac_ninh/cam_ly', tdp: 'Hố Trúc', tieu_de_tab: 'Bá Nin · Cẩm Lý' })
    expect(nguCanhWeb(DB[1]!).tdp).toBe('TDP 1')
    expect(nguCanhWeb(DB[0]!, '').tdp).toBe('')                    // truyền thẳng thì theo giá trị truyền
    expect(nguCanhWeb(null, 'Hố Trúc').tdp).toBe('')               // chưa có địa bàn: không có thôn
    nhoThon('bac_ninh/cam_ly', '')                                 // cả xã: bỏ dòng của địa bàn đó, địa bàn khác còn nguyên
    expect(JSON.parse(localStorage.getItem(KHOA_THON)!)).toEqual({ 'bac_ninh/viet_yen': 'TDP 1' })
    localStorage.setItem(KHOA_THON, 'không phải JSON')
    expect(thonDaNho('bac_ninh/viet_yen')).toBe('')
    localStorage.setItem(KHOA_THON, '["a"]')
    expect(nguCanhWeb(DB[1]!).tdp).toBe('')
  })

  it('tên thiết bị theo hệ điều hành', () => {
    expect(tenThietBi('Mozilla/5.0 (Windows NT 10.0; Win64; x64)')).toBe('Trình duyệt · Windows')
    expect(tenThietBi('Mozilla/5.0 (Linux; Android 14; SM-S901B)')).toBe('Trình duyệt · Android')
    expect(tenThietBi('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)')).toBe('Trình duyệt · iPhone')
    expect(tenThietBi('lạ')).toBe('Trình duyệt')
  })
})

// Khung Địa bàn làm việc của bản web (ChonDiaBanWeb — 17/11/2026 thêm ô Thôn / TDP; cùng ngày đổi sang bố cục của bản trên máy: nút viên
// thuốc "xã · thôn", bấm mở khung ba dòng Tỉnh / Xã / Thôn). Dựng thật bằng plugin Nuxt UI, máy chủ trung tâm giả: GET
// /api/v1/dia-ban/{id}/thon trả thôn của địa bàn (5 = Cẩm Lý, 7 = Việt Yên). Ô chọn: 0 = tỉnh, 1 = xã, 2 = thôn.
describe('ô Thôn / TDP ở đầu trang của bản web', () => {
  let thon: Record<number, string[]> = {}
  let goi: string[] = []
  let hong = false

  beforeEach(async () => {
    datBase('/lam-viec/')
    datPhienWeb('p-thon', 'a@gmail.com')
    thon = { 5: ['An Đức', 'Hố Trúc'], 7: [] }
    goi = []
    hong = false
    _datMoiTruong(async (url) => {
      const u = String(url).replace(location.origin, '')
      goi.push(u)
      const m = /^\/api\/v1\/dia-ban\/(\d+)\/thon$/.exec(u)
      if (m && hong) return json({ ma: 'loi', loi: 'Máy chủ báo lỗi.' }, 500)
      return json(m ? (thon[Number(m[1])] ?? []).map((ten, i) => ({ id: i + 1, ten, thu_tu: i })) : DB)
    }, null)
    await layPhien(true)
    web.dsDiaBan = DB
    web.dsThon = []
    trangThai.canhBaoDoi = ''
  })

  async function dung() {
    datNguCanh(nguCanhWeb(chonDiaBanDau(DB)), false)               // như AppShell lúc khởi động
    const w = mount(ChonDiaBanWeb, { global: { plugins: [ui] }, attachTo: document.body })
    await flushPromises()
    await moKhung(w, true)
    return w
  }
  type W = ReturnType<typeof mount>
  async function moKhung(w: W, mo: boolean) {
    w.findComponent({ name: 'Popover' }).vm.$emit('update:open', mo)
    await flushPromises()
  }
  const cacO = (w: W) => w.findAllComponents({ name: 'Select' })
  async function chon(w: W, o: number, gt: string) {
    cacO(w)[o]!.vm.$emit('update:modelValue', gt)
    await flushPromises()
  }

  it('đổi địa bàn khi trang đang mở còn việc dở: hỏi "Đổi địa bàn?" — Ở lại thì giữ địa bàn, Đổi địa bàn thì đổi; đổi thôn không hỏi', async () => {
    let cau = 'Còn 1 dòng đã sửa trên bảng chưa đổi tên — đổi địa bàn thì các ô này mất.'
    const Trang = defineComponent({ setup() { useHoiRoiTrang(() => '', { doiDiaBan: () => cau }); return () => null } })
    datNguCanh(nguCanhWeb(chonDiaBanDau(DB)), false)
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: Trang }] })
    void router.push('/')
    await router.isReady()
    const w = mount(defineComponent({ render: () => [h(RouterView), h(ChonDiaBanWeb), h(OverlayProvider)] }),
      { global: { plugins: [router, ui] }, attachTo: document.body })
    await flushPromises()
    await moKhung(w, true)
    const hop = () => [...document.body.querySelectorAll('[role="dialog"]')].find(x => x.textContent?.includes('Đổi địa bàn?'))
    const bam = (chu: string) => [...hop()!.querySelectorAll<HTMLButtonElement>('button')].find(b => b.textContent?.trim() === chu)!.click()
    await chon(w, 2, 'Hố Trúc')                                    // đổi thôn: trang không dựng lại → không hỏi
    expect(hop()).toBeUndefined()
    expect(trangThai.nguCanh?.tdp).toBe('Hố Trúc')
    await chon(w, 1, 'bac_ninh/viet_yen')
    await vi.waitFor(() => { if (!hop()) throw new Error('chưa') })
    expect(hop()!.textContent).toContain(cau)
    bam('Ở lại')
    await flushPromises()
    expect(trangThai.nguCanh?.dia_ban).toBe('bac_ninh/cam_ly')
    await vi.waitFor(() => { if (hop()) throw new Error('chưa đóng') })
    await chon(w, 1, 'bac_ninh/viet_yen')
    await vi.waitFor(() => { if (!hop()) throw new Error('chưa') })
    bam('Đổi địa bàn')
    await vi.waitFor(() => { if (trangThai.nguCanh?.dia_ban !== 'bac_ninh/viet_yen') throw new Error('chưa đổi') })
    cau = ''
    w.unmount()
  })

  it('chọn thôn: "(cả xã)" + thôn của địa bàn trên máy chủ; chọn → ngữ cảnh có thôn, báo cho trang, nhớ trên máy này', async () => {
    const w = await dung()
    expect(goi).toEqual(['/api/v1/dia-ban/5/thon', '/api/v1/dia-ban/5/thon'])     // lúc dựng (theo địa bàn) + lúc mở khung (như bản trên máy)
    expect(cacO(w)).toHaveLength(3)
    expect(w.find('button').attributes('aria-label')).toBe('Địa bàn làm việc: Cẩm Lý')
    expect([...document.body.querySelectorAll('.gtdd-db__cap')].map(x => x.textContent)).toEqual(['Thành phố', 'Xã', 'Thôn'])
    expect(cacO(w)[1]!.props('items')).toEqual([{ label: 'Cẩm Lý', value: 'bac_ninh/cam_ly' }, { label: 'Việt Yên', value: 'bac_ninh/viet_yen' }])
    expect(cacO(w)[2]!.props('items')).toEqual([{ label: '(cả xã)', value: '__ca_xa__' }, { label: 'An Đức', value: 'An Đức' },
      { label: 'Hố Trúc', value: 'Hố Trúc' }])
    expect(cacO(w)[2]!.props('modelValue')).toBe('__ca_xa__')
    const lan = trangThai.lanDoiNguCanh
    await chon(w, 2, 'Hố Trúc')
    expect(trangThai.nguCanh).toMatchObject({ dia_ban: 'bac_ninh/cam_ly', tdp: 'Hố Trúc', co_o_thon: true, tieu_de_tab: 'Bá Nin · Cẩm Lý' })
    expect(trangThai.lanDoiNguCanh).toBe(lan + 1)                  // trang đang mở nạp lại theo thôn mới
    expect(trangThai.canhBaoDoi).toBe('')                          // không phải "đổi ở tab khác"
    expect(cacO(w)[2]!.props('modelValue')).toBe('Hố Trúc')
    expect(JSON.parse(localStorage.getItem(KHOA_THON)!)).toEqual({ 'bac_ninh/cam_ly': 'Hố Trúc' })
    await chon(w, 2, 'Hố Trúc')                                    // chọn lại thôn đang chọn: không báo gì
    expect(trangThai.lanDoiNguCanh).toBe(lan + 1)
    await chon(w, 2, '__ca_xa__')
    expect(trangThai.nguCanh?.tdp).toBe('')
    expect(trangThai.lanDoiNguCanh).toBe(lan + 2)
    expect(JSON.parse(localStorage.getItem(KHOA_THON)!)).toEqual({})
    w.unmount()
  })

  it('đổi địa bàn: nạp lại danh sách thôn, về thôn đã nhớ của địa bàn đó hoặc cả xã; địa bàn chưa có thôn nào thì không có ô', async () => {
    const w = await dung()
    await chon(w, 2, 'Hố Trúc')
    goi = []
    await chon(w, 1, 'bac_ninh/viet_yen')
    expect(goi).toEqual(['/api/v1/dia-ban/7/thon'])
    expect(trangThai.nguCanh).toMatchObject({ dia_ban: 'bac_ninh/viet_yen', tdp: '' })
    expect(cacO(w)).toHaveLength(2)                                // Việt Yên chưa khai thôn: không có dòng Thôn
    expect(localStorage.getItem(KHOA_DIA_BAN)).toBe('bac_ninh/viet_yen')
    await chon(w, 1, 'bac_ninh/cam_ly')
    expect(trangThai.nguCanh).toMatchObject({ dia_ban: 'bac_ninh/cam_ly', tdp: 'Hố Trúc' })    // thôn đã nhớ của Cẩm Lý
    expect(cacO(w)).toHaveLength(3)
    expect(cacO(w)[2]!.props('modelValue')).toBe('Hố Trúc')
    expect(w.find('button').text()).toBe('Cẩm Lý · Hố Trúc')
    thon[5] = ['An Đức', 'Hố Trúc', 'Thôn Mới']                    // quản trị viên vừa thêm thôn: mở khung là đọc lại
    await moKhung(w, false)
    await moKhung(w, true)
    expect((cacO(w)[2]!.props('items') as { label: string }[]).map(x => x.label)).toEqual(['(cả xã)', 'An Đức', 'Hố Trúc', 'Thôn Mới'])
    w.unmount()
  })

  it('mở lại trang: thôn đã nhớ; thôn đó đã bị xóa trên máy chủ → về cả xã, bỏ nhớ, trang nạp lại; không đọc được danh sách → giữ thôn', async () => {
    nhoThon('bac_ninh/cam_ly', 'Hố Trúc')
    nhoThon('bac_ninh/viet_yen', 'TDP 1')
    hong = true
    const w0 = await dung()                                        // mất mạng lúc đọc thôn: vẫn ở thôn đã nhớ, ô còn để đổi về cả xã
    expect(trangThai.nguCanh?.tdp).toBe('Hố Trúc')
    expect((cacO(w0)[2]!.props('items') as { label: string }[]).map(x => x.label)).toEqual(['(cả xã)', 'Hố Trúc'])
    w0.unmount()
    hong = false
    thon[5] = ['An Đức']
    const lan = trangThai.lanDoiNguCanh
    const w = await dung()
    expect(trangThai.nguCanh).toMatchObject({ dia_ban: 'bac_ninh/cam_ly', tdp: '' })
    expect(trangThai.lanDoiNguCanh).toBe(lan + 1)
    expect(JSON.parse(localStorage.getItem(KHOA_THON)!)).toEqual({ 'bac_ninh/viet_yen': 'TDP 1' })
    expect(cacO(w)[2]!.props('modelValue')).toBe('__ca_xa__')
    w.unmount()
  })

  it('trang Quản trị vừa ghi (apNguCanh): thôn đang chọn còn thì giữ, vừa bị xóa / đổi tên thì về cả xã; lỗi đọc thôn không làm hỏng lệnh ghi', async () => {
    nhoThon('bac_ninh/cam_ly', 'Hố Trúc')
    datNguCanh(nguCanhWeb(DB[0]!), false)
    const lan = trangThai.lanDoiNguCanh
    await apNguCanh(undefined, false)                              // sửa thôn khác: thôn đang chọn còn nguyên
    expect(trangThai.nguCanh?.tdp).toBe('Hố Trúc')
    expect(web.dsThon).toEqual(['An Đức', 'Hố Trúc'])
    hong = true
    await apNguCanh(undefined, false)
    expect(trangThai.nguCanh?.tdp).toBe('Hố Trúc')
    hong = false
    thon[5] = ['An Đức', 'Hố Trúc 2']                              // đổi tên thôn đang chọn
    await apNguCanh(undefined, false)
    expect(trangThai.nguCanh).toMatchObject({ dia_ban: 'bac_ninh/cam_ly', tdp: '' })
    expect(web.dsThon).toEqual(['An Đức', 'Hố Trúc 2'])
    expect(thonDaNho('bac_ninh/cam_ly')).toBe('')
    expect(trangThai.lanDoiNguCanh).toBe(lan)                      // doi = false: trang Quản trị tự nạp lại, không báo trang khác
  })
})
