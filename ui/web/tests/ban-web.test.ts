// Bản web (api/web.ts, la-web.ts — docs/ban-web.md): nhận biết trang dưới /lam-viec/, phiên của thẻ (sessionStorage), đăng nhập Google
// → phiên thiết bị loại web, client.ts không gọi máy chủ giao diện trên máy, trung-tam.ts lấy phiên của thẻ và bỏ phiên khi 401,
// Nơi làm luôn = Máy chủ trung tâm, khung trang cố định.
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { _datInvoke } from '../src/api/app-ba-nin'
import { _datFetch, api, LoiApi } from '../src/api/client'
import { layHoiDap } from '../src/api/hoi-dap'
import { laWeb } from '../src/api/la-web'
import { themTrangCaiDat, useNoiLam, TRUNG_TAM } from '../src/api/noi-lam'
import { datNguCanh, trangThai } from '../src/api/trang-thai'
import { _datMoiTruong, layPhien, trungTam } from '../src/api/trung-tam'
import {
  _datFetchWeb, chonDiaBanDau, CHI_TRONG_APP, dangNhapGoogle, datPhienWeb, KHOA_DIA_BAN, KHOA_PHIEN, KHOA_THIET_BI, khoiDongWeb,
  MUC_QUAN_TRI_WEB, nguCanhWeb, phienWeb, tenThietBi, TRANG_WEB, trongAppWeb, web,
} from '../src/api/web'
import { apNguCanh, qt } from '../src/components/quan_tri_dia_ban/nguon'
import { MUC } from '../src/components/quan_tri_dia_ban/quan-tri'

const DB = [{ id: 5, ma: 'bac_ninh/cam_ly', ten_tinh: 'Bắc Ninh', ten_xa: 'Cẩm Lý' }, { id: 7, ma: 'bac_ninh/viet_yen', ten_tinh: 'Bắc Ninh', ten_xa: 'Việt Yên' }]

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

  it('đăng nhập Google: thiết bị loại web, nhớ phiên của thẻ và thiết bị của máy', async () => {
    const gui: unknown[] = []
    _datFetchWeb(async (url, init) => {
      gui.push([String(url), JSON.parse(String(init?.body))])
      return json({ phien: 'p-1', thiet_bi_id: 42, het_han_luc: '', nguoi: { email: 'a@gmail.com' } })
    })
    web.canDangNhap = true
    await dangNhapGoogle('id-token')
    expect(gui[0]).toEqual(['/api/v1/dang-nhap/google', { id_token: 'id-token', thiet_bi: { ten: tenThietBi(), loai: 'web' } }])
    expect(sessionStorage.getItem(KHOA_PHIEN)).toBe('p-1')
    expect(localStorage.getItem(KHOA_THIET_BI)).toBe('42')
    expect(web).toMatchObject({ canDangNhap: false, email: 'a@gmail.com' })
    await dangNhapGoogle('id-token-2')
    expect((gui[1] as [string, { thiet_bi_id: number }])[1].thiet_bi_id).toBe(42)          // lần sau dùng lại thiết bị
  })

  it('Gmail chưa được cấp: câu của máy chủ, không ghi phiên', async () => {
    _datFetchWeb(async () => json({ ma: 'chua_duoc_cap', loi: 'Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.' }, 403))
    await expect(dangNhapGoogle('t')).rejects.toMatchObject({ status: 403, loi: 'Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.' })
    expect(phienWeb()).toBeNull()
  })

  it('trung-tam.ts: phiên của thẻ, địa chỉ = nguồn gốc trang, không gửi X-BaNin-Ban; 401 → bỏ phiên, về màn đăng nhập', async () => {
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
    ds = [...ds, { id: 9, ma: 'bac_ninh/moi', ten_tinh: 'Bắc Ninh', ten_xa: 'Mới' }]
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
    expect(nguCanhWeb(DB[1])).toMatchObject({ dia_ban: 'bac_ninh/viet_yen', ten_xa: 'Việt Yên', tdp: '', co_o_dia_ban: true, co_o_thon: false })
  })

  it('tên thiết bị theo hệ điều hành', () => {
    expect(tenThietBi('Mozilla/5.0 (Windows NT 10.0; Win64; x64)')).toBe('Trình duyệt · Windows')
    expect(tenThietBi('Mozilla/5.0 (Linux; Android 14; SM-S901B)')).toBe('Trình duyệt · Android')
    expect(tenThietBi('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)')).toBe('Trình duyệt · iPhone')
    expect(tenThietBi('lạ')).toBe('Trình duyệt')
  })
})
