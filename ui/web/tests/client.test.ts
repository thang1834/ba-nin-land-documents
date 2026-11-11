import { beforeEach, describe, expect, it } from 'vitest'
import { _datFetch, api, laCong, LoiApi } from '../src/api/client'
import { trangThai, type NguCanh } from '../src/api/trang-thai'

const NC: NguCanh = {
  dia_ban: 't/p', ten_tinh: 't', ten_xa: 'p', tdp: 'An Đức', co_o_thon: true, co_o_dia_ban: true, tieu_de_tab: 'GTDD — t/p', dang_chay: false,
}

function json(than: unknown, status = 200, header: Record<string, string> = {}) {
  return new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json', ...header } })
}

describe('ApiClient', () => {
  let goi: { url: string; init: RequestInit }[]

  beforeEach(() => {
    goi = []
    trangThai.nguCanh = { ...NC }
    trangThai.khoiDong = null
    trangThai.canhBaoDoi = ''
    trangThai.lanDoiNguCanh = 0
    trangThai.banMoi = false
  })

  it('gửi X-GTDD và ngữ cảnh đang hiển thị (thôn mã hóa phần trăm)', async () => {
    _datFetch(async (url, init) => { goi.push({ url: String(url), init: init! }); return json({ ok: 1 }) })
    await api.post('/api/x', { a: 1 })
    const h = goi[0]!.init.headers as Record<string, string>
    expect(h['X-GTDD']).toBe('1')
    expect(h['X-GTDD-Dia-Ban']).toBe('t/p')
    expect(h['X-GTDD-TDP']).toBe(encodeURIComponent('An Đức'))
    expect(h['Content-Type']).toBe('application/json')
    expect(goi[0]!.init.body).toBe('{"a":1}')
  })

  it('409 ngu_canh_doi: cập nhật ngữ cảnh, dải cảnh báo, KHÔNG tự gửi lại', async () => {
    const moi = { ...NC, dia_ban: 'bac_ninh/cam_ly', tieu_de_tab: 'GTDD — Bắc Ninh › Cẩm Lý' }
    _datFetch(async (url, init) => {
      goi.push({ url: String(url), init: init! })
      return json({ loi: 'Địa bàn vừa được đổi ở tab khác: …', ma: 'ngu_canh_doi', loai: 'dia_ban', ngu_canh: moi }, 409)
    })
    await expect(api.post('/api/xoa')).rejects.toMatchObject({ status: 409, ma: 'ngu_canh_doi' })
    expect(goi).toHaveLength(1)
    expect(trangThai.nguCanh?.dia_ban).toBe('bac_ninh/cam_ly')
    expect(trangThai.canhBaoDoi).toContain('đổi ở tab khác')
    expect(trangThai.lanDoiNguCanh).toBeGreaterThan(0)
    expect(document.title).toBe('GTDD — Bắc Ninh › Cẩm Lý')
  })

  it('chống bấm đúp: lệnh ghi giống hệt đang chờ thì lần hai bị từ chối ngay', async () => {
    let tra!: (r: Response) => void
    _datFetch(() => new Promise<Response>(r => { tra = r }))
    const lan1 = api.post('/api/chay', { a: 1 })
    await expect(api.post('/api/chay', { a: 1 })).rejects.toMatchObject({ ma: 'dang_gui' })
    tra(json({ ok: 1 }))
    await expect(lan1).resolves.toEqual({ ok: 1 })
  })

  it('lỗi thành LoiApi với câu của máy chủ; mã cổng nhận ra được', async () => {
    _datFetch(async () => json({ loi: 'Chọn địa bàn ở thanh bên…', ma: 'chua_co_dia_ban' }, 409))
    const e = (await api.get('/api/y').catch(x => x)) as LoiApi
    expect(e).toBeInstanceOf(LoiApi)
    expect(e.loi).toBe('Chọn địa bàn ở thanh bên…')
    expect(laCong(e)).toBe(true)
    expect(trangThai.canhBaoDoi).toBe('')                       // 409 khác ngu_canh_doi không đụng ngữ cảnh
  })

  it('mã bản khác lúc tải trang → nhắc tải lại', async () => {
    trangThai.khoiDong = { ma_ban: 'aaa' } as never
    _datFetch(async () => json({}, 200, { 'X-GTDD-Ma-Ban': 'bbb' }))
    await api.get('/api/z')
    expect(trangThai.banMoi).toBe(true)
  })

  it('mất kết nối → câu tiếng Việt', async () => {
    _datFetch(async () => { throw new TypeError('Failed to fetch') })
    await expect(api.get('/api/z')).rejects.toMatchObject({ ma: 'mat_ket_noi' })
  })
})
