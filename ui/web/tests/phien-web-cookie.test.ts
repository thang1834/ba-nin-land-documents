// Phiên bản web giữ bằng cookie HttpOnly (BM-8 bước hai, 01/12/2026 — trung_tam/xac_thuc.py): trình duyệt không gửi header Authorization,
// trang chỉ nhớ dấu đăng nhập + Gmail; đăng nhập xin `cookie: true`, thân trả lời không mang chuỗi; chuỗi phiên giao diện cũ trong
// localStorage / sessionStorage đổi sang cookie một lần (chuyenPhienCu); 401 khi dấu đã đổi (thẻ khác vừa đăng nhập lại) → gọi lại một
// lần; luồng sự kiện `het_phien` sau lần đổi chuỗi → nối lại (cookie mới), 401 khi nối thì dừng. Trong app vẫn header Authorization.
import { beforeEach, describe, expect, it } from 'vitest'
import type { LoiApi } from '../src/api/client'
import { _datMoiTruong, dangXuatWeb, ngheSuKien, trungTam } from '../src/api/trung-tam'
import { chu } from '../src/ngon-ngu'
import {
  _datFetchWeb, chuyenPhienCu, dangNhapGoogle, dangNhapMaGhep, datPhienWeb, KHOA_DAU, KHOA_NGUOI, KHOA_PHIEN_CU, phienWeb, web,
} from '../src/api/web'
import { dongDonKhiRoi } from '../src/components/nhap_don/don'
import { roiKhiDong } from '../src/components/ra_soat_ocr/dang-lam'

const json = (than: unknown, status = 200) => new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
const cho = (dieuKien: () => boolean) => new Promise<void>((xong, hong) => {
  let lan = 0
  const t = setInterval(() => { if (dieuKien()) { clearInterval(t); xong() } else if (++lan > 200) { clearInterval(t); hong(new Error('chờ quá lâu')) } }, 5)
})
type Goi = { url: string; method: string; h: Record<string, string>; than: unknown }
const ghiGoi = (goi: Goi[], url: unknown, init?: RequestInit) => goi.push({ url: String(url), method: init?.method ?? 'GET',
  h: (init?.headers ?? {}) as Record<string, string>, than: typeof init?.body === 'string' ? JSON.parse(init.body) : undefined })

beforeEach(() => {
  sessionStorage.clear()
  localStorage.clear()
})

describe('phiên bản web bằng cookie', () => {
  it('đăng nhập Google / mã ghép xin cookie, chỉ nhớ dấu đăng nhập + Gmail — không chuỗi phiên nào trong bộ nhớ trình duyệt', async () => {
    const goi: Goi[] = []
    _datFetchWeb(async (url, init) => {
      ghiGoi(goi, url, init)
      return json({ thiet_bi_id: 7, nguoi: { email: 'a@gmail.com' }, ...(String(url).includes('ma-ghep') ? { dia_ban_id: 3 } : {}) })
    })
    await dangNhapGoogle('id-token-gia')
    expect(goi[0]!.than).toMatchObject({ id_token: 'id-token-gia', thiet_bi: { loai: 'web' }, cookie: true })
    const dau = phienWeb()
    expect(dau).toBeTruthy()
    expect([localStorage.getItem(KHOA_NGUOI), web.email, web.canDangNhap]).toEqual(['a@gmail.com', 'a@gmail.com', false])
    expect(await dangNhapMaGhep('ma-ghep-gia-du-dai-0123')).toBe(3)
    expect(goi[1]!.than).toMatchObject({ ma: 'ma-ghep-gia-du-dai-0123', thiet_bi: { loai: 'web' }, cookie: true })
    expect(phienWeb()).not.toBe(dau)                                         // mỗi lần đăng nhập một dấu mới
    const bo = { ...localStorage, ...sessionStorage }
    expect(Object.keys(bo).filter(k => k === KHOA_PHIEN_CU)).toEqual([])
    expect(JSON.stringify(bo)).not.toContain('Bearer')
    datPhienWeb(null)
    expect([phienWeb(), localStorage.getItem(KHOA_NGUOI), web.canDangNhap]).toEqual([null, null, true])
  })

  it('lời gọi của trình duyệt không gắn header Authorization; mỗi lời gọi đọc lại dấu đăng nhập', async () => {
    const goi: Goi[] = []
    _datMoiTruong(async (url, init) => { ghiGoi(goi, url, init); return json({ ok: 1 }) }, null)
    expect((await trungTam.get('/api/v1/toi').catch(e => e) as LoiApi).status).toBe(401)    // chưa đăng nhập: không gửi gì
    expect(goi).toEqual([])
    datPhienWeb('dau-1', 'a@gmail.com')
    await trungTam.get('/api/v1/toi')
    await trungTam.post('/api/v1/viec', { a: 1 })
    expect(goi.map(g => [g.method, 'Authorization' in g.h])).toEqual([['GET', false], ['POST', false]])
    expect(goi[1]!.h['Idempotency-Key']).toBeTruthy()
  })

  it('401 khi dấu đăng nhập đã đổi lúc lời gọi đang bay (thẻ khác vừa đăng nhập lại): gọi lại một lần, không về màn đăng nhập; 401 thật thì bỏ', async () => {
    datPhienWeb('dau-cu', 'a@gmail.com')
    let lan = 0
    _datMoiTruong(async () => {
      if (lan++ === 0) {
        localStorage.setItem(KHOA_DAU, 'dau-moi')                         // thẻ khác đăng nhập lại — cookie mới
        return json({ loi: 'x', ma: 'chua_dang_nhap' }, 401)
      }
      return json({ ok: 1 })
    }, null)
    expect(await trungTam.post('/api/v1/viec', { a: 1 })).toEqual({ ok: 1 })
    expect([lan, phienWeb()]).toEqual([2, 'dau-moi'])
    _datMoiTruong(async () => json({ loi: 'x', ma: 'chua_dang_nhap' }, 401), null)
    expect((await trungTam.get('/api/v1/toi').catch(e => e) as LoiApi).status).toBe(401)
    expect([phienWeb(), web.canDangNhap]).toEqual([null, true])
  })

  it('chuỗi phiên giao diện cũ: đổi sang cookie bằng header một lần rồi bỏ khỏi trình duyệt; phiên của thẻ (mã ghép) đứng trước', async () => {
    localStorage.setItem(KHOA_PHIEN_CU, 'cu-may')
    localStorage.setItem(KHOA_NGUOI, 'a@gmail.com')
    sessionStorage.setItem(KHOA_PHIEN_CU, 'cu-the')
    sessionStorage.setItem(KHOA_NGUOI, 'b@gmail.com')
    const goi: Goi[] = []
    _datFetchWeb(async (url, init) => { ghiGoi(goi, url, init); return json({ ok: true, nguoi: { email: 'b@gmail.com' } }) })
    await chuyenPhienCu()
    expect(goi.map(g => [g.method, g.url, g.h.Authorization])).toEqual([['POST', '/api/v1/phien-web/cookie', 'Bearer cu-the']])
    expect([localStorage.getItem(KHOA_PHIEN_CU), sessionStorage.getItem(KHOA_PHIEN_CU), sessionStorage.getItem(KHOA_NGUOI)])
      .toEqual([null, null, null])
    expect([!!phienWeb(), localStorage.getItem(KHOA_NGUOI), web.email]).toEqual([true, 'b@gmail.com', 'b@gmail.com'])
    await chuyenPhienCu()                                                    // không còn chuỗi cũ: không gọi gì
    expect(goi.length).toBe(1)
  })

  it('chuỗi cũ đã hết (401) → bỏ, về màn đăng nhập; mất mạng → báo lỗi, giữ chuỗi cho lần mở sau', async () => {
    localStorage.setItem(KHOA_PHIEN_CU, 'cu')
    _datFetchWeb(async () => { throw new TypeError('Failed to fetch') })
    expect((await chuyenPhienCu().catch(e => e) as LoiApi).status).toBe(0)
    expect(localStorage.getItem(KHOA_PHIEN_CU)).toBe('cu')
    _datFetchWeb(async () => json({ loi: 'hết', ma: 'chua_dang_nhap' }, 401))
    await chuyenPhienCu()
    expect([localStorage.getItem(KHOA_PHIEN_CU), phienWeb(), web.canDangNhap]).toEqual([null, null, true])
  })

  it('luồng sự kiện: không header Authorization; het_phien sau lần đổi chuỗi → nối lại bằng cookie mới, không bỏ đăng nhập; nối lại 401 thì dừng', async () => {
    datPhienWeb('dau', 'a@gmail.com')
    const ma = new TextEncoder()
    const luong = (khuc: string) => new Response(new ReadableStream({
      start(c) { c.enqueue(ma.encode(khuc)); if (!khuc.startsWith('id: 9')) c.close() } }), { status: 200 })
    const goi: Goi[] = []
    const tra = [() => luong('event: het_phien\ndata: {}\n\n'),
      () => luong('id: 9\nevent: sua\ndata: {"doi_tuong":"x","doi_tuong_id":"1","dia_ban_id":null,"du_lieu":{}}\n\n')]
    _datMoiTruong(async (url, init) => { ghiGoi(goi, url, init); return tra[goi.length - 1]!() }, null)
    const nhan: number[] = []
    let het = false
    const dung = ngheSuKien(0, sk => nhan.push(sk.id), { het: () => { het = true }, ngu: async () => undefined })
    await cho(() => nhan.length === 1)
    dung()
    expect([goi.length, goi.every(g => !('Authorization' in g.h)), nhan, het, phienWeb()]).toEqual([2, true, [9], false, 'dau'])

    const lan: string[] = []
    _datMoiTruong(async () => { lan.push('x'); return lan.length === 1 ? luong('event: het_phien\ndata: {}\n\n') : json({}, 401) }, null)
    let het2 = false
    ngheSuKien(0, () => undefined, { het: () => { het2 = true }, ngu: async () => undefined })
    await cho(() => het2)
    expect([lan.length, phienWeb()]).toEqual([2, 'dau'])                     // luồng dừng; lời gọi thường sau đó 401 mới bỏ đăng nhập
  })

  it('hai thẻ cùng đổi chuỗi cũ: thẻ nhận 409 da_chuyen_cookie (về trước thẻ kia) giữ đăng nhập, không xóa bản nháp dùng chung', async () => {
    localStorage.setItem(KHOA_PHIEN_CU, 'cu')
    localStorage.setItem(KHOA_NGUOI, 'a@gmail.com')
    localStorage.setItem('gtdd_nd_nhap', '{"nguoi":"a@gmail.com"}')                 // đơn đang nhập dở (chung/nho-nguoi.ts)
    let traThe1: ((r: Response) => void) | undefined
    let lan = 0
    _datFetchWeb(() => (lan++ === 0 ? new Promise<Response>(xong => { traThe1 = xong })
      : Promise.resolve(json({ loi: 'Phiên đã chuyển sang cookie ở thẻ khác.', ma: 'da_chuyen_cookie' }, 409))))
    const the1 = chuyenPhienCu()
    await chuyenPhienCu()                                                     // thẻ 2 gửi cùng chuỗi cũ, trả lời về trước
    expect([!!phienWeb(), web.canDangNhap, web.email, localStorage.getItem('gtdd_nd_nhap'), localStorage.getItem(KHOA_PHIEN_CU)])
      .toEqual([true, false, 'a@gmail.com', '{"nguoi":"a@gmail.com"}', null])
    traThe1!(json({ ok: true, nguoi: { email: 'a@gmail.com' } }))
    await the1
    expect([!!phienWeb(), web.canDangNhap, localStorage.getItem('gtdd_nd_nhap')]).toEqual([true, false, '{"nguoi":"a@gmail.com"}'])
  })

  it('đăng xuất: máy chủ không xác nhận (mất mạng, 5xx) → báo lỗi, vẫn đăng nhập; 200 hay 401 (phiên đã hết, cookie đã bị xóa) → bỏ dấu', async () => {
    datPhienWeb('dau', 'a@gmail.com')
    for (const loi of [async () => { throw new TypeError('Failed to fetch') }, async () => json({ loi: 'bận', ma: 'qua_tai' }, 503)]) {
      _datMoiTruong(loi, null)
      expect((await dangXuatWeb().catch(e => e) as LoiApi).loi).toBe(chu('loi.chua_dang_xuat'))
      expect([phienWeb(), web.canDangNhap]).toEqual(['dau', false])
    }
    const goi: Goi[] = []
    _datMoiTruong(async (url, init) => { ghiGoi(goi, url, init); return json({ ok: true }) }, null)
    await dangXuatWeb()
    expect([goi.map(g => [g.method, new URL(g.url).pathname]), phienWeb(), web.canDangNhap]).toEqual([[['POST', '/api/v1/dang-xuat']], null, true])
    datPhienWeb('dau-2', 'a@gmail.com')
    _datMoiTruong(async () => json({ loi: 'hết', ma: 'chua_dang_nhap' }, 401), null)
    await dangXuatWeb()
    expect(phienWeb()).toBeNull()
  })

  it('rời trang (fetch keepalive) trong trình duyệt không gắn Authorization; trong app vẫn gắn', () => {
    const goi: Goi[] = []
    const f = (async (url: unknown, init?: RequestInit) => { ghiGoi(goi, url, init); return json({}) }) as typeof fetch
    const web_ = { may_chu: 'https://banin.id.vn', phien: '', ban: '', dau: 'd' }
    const app = { may_chu: 'https://banin.id.vn', phien: 'chuoi-app', ban: '700' }
    dongDonKhiRoi({ id: 'd1', persisted: false, giu: false, phien: web_ }, f)
    roiKhiDong(3, 'tab', web_, f)
    dongDonKhiRoi({ id: 'd1', persisted: false, giu: false, phien: app }, f)
    roiKhiDong(3, 'tab', app, f)
    expect(goi.map(g => g.h.Authorization ?? '')).toEqual(['', '', 'Bearer chuoi-app', 'Bearer chuoi-app'])
  })
})
