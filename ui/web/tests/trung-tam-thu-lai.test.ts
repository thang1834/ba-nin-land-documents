// Lớp gọi máy chủ trung tâm (src/api/trung-tam.ts) — lệnh đọc tự thử lại khi lỗi tạm thời, câu theo mã khi trả lời lỗi không mang câu
// của máy chủ. Không chờ thật: cách chờ giữa hai lần thử được thay bằng hàm ghi lại số ms; phần chờ thật thử bằng đồng hồ giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { LoiApi } from '../src/api/client'
import { _datMoiTruong, cauTheoMa, CHO_THU_LAI_MS, choThuLai, giayDoi,
  nguHuyDuoc, TRAN_DOI_MS, trungTam } from '../src/api/trung-tam'
import { chu } from '../src/ngon-ngu'

const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '' }
const json = (than: unknown, status = 200, h: Record<string, string> = {}) =>
  new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json', ...h } })
/** Trang lỗi của Caddy lúc máy chủ khởi động lại: không phải JSON. */
const html = (status: number, h: Record<string, string> = {}) => new Response('<html><body>Bad Gateway</body></html>', { status, headers: { 'Content-Type': 'text/html', ...h } })
const MAT_MANG = () => { throw new TypeError('Failed to fetch') }

/** fetch giả trả lần lượt từng mục của `tra` (mục cuối lặp lại); ghi số lần gọi và số ms của từng lượt chờ thử lại. */
function dat(tra: Array<() => Response>, ngu?: typeof nguHuyDuoc) {
  const kq = { goi: [] as string[], cho: [] as number[] }
  _datMoiTruong(async (_url, init) => {
    kq.goi.push(init?.method ?? 'GET')
    return tra[Math.min(kq.goi.length, tra.length) - 1]!()
  }, async () => PHIEN, ngu ?? (async ms => { kq.cho.push(ms) }))
  return kq
}
const loi = (p: Promise<unknown>) => p.then(() => { throw new Error('lẽ ra phải lỗi') }, e => e as LoiApi)

beforeEach(() => { vi.spyOn(Math, 'random').mockReturnValue(0.5) })   // lệch ngẫu nhiên đứng giữa: chờ đúng CHO_THU_LAI_MS
afterEach(() => { vi.restoreAllMocks(); vi.useRealTimers() })

describe('lệnh đọc tự thử lại khi lỗi tạm thời', () => {
  it('502 / 503 / 504 và mất mạng: thử lại, được thì trả kết quả và dừng', async () => {
    for (const hong of [() => html(502), () => json({ loi: 'Máy chủ đang quá tải.', ma: 'qua_tai' }, 503), () => html(504), MAT_MANG]) {
      const kq = dat([hong, hong, () => json({ ok: 1 })])
      expect(await trungTam.get('/api/v1/toi')).toEqual({ ok: 1 })
      expect(kq.goi).toEqual(['GET', 'GET', 'GET'])
      expect(kq.cho).toEqual([CHO_THU_LAI_MS[0], CHO_THU_LAI_MS[1]])
    }
  })

  it('thử lại hết CHO_THU_LAI_MS lần vẫn lỗi → báo lỗi của lần cuối', async () => {
    const kq = dat([() => html(502)])
    const e = await loi(trungTam.get('/api/v1/toi'))
    expect([e.status, e.loi]).toEqual([502, chu('loi.may_chu_ban')])
    expect(kq.goi.length).toBe(1 + CHO_THU_LAI_MS.length)
    expect(kq.cho).toEqual(CHO_THU_LAI_MS)
    const mat = dat([MAT_MANG])
    expect((await loi(trungTam.blob('/api/v1/anh/1'))).loi).toBe(chu('loi.mat_ket_noi'))       // ảnh trang (blob) cũng là lệnh đọc
    expect(mat.goi.length).toBe(1 + CHO_THU_LAI_MS.length)
  })

  it('lệch ngẫu nhiên ±25 % quanh từng mức chờ', async () => {
    for (const [ngauNhien, heSo] of [[0, 0.75], [0.999, 1.2495]] as const) {
      vi.spyOn(Math, 'random').mockReturnValue(ngauNhien)
      const kq = dat([() => html(503)])
      await loi(trungTam.get('/api/v1/toi'))
      expect(kq.cho).toEqual(CHO_THU_LAI_MS.map(ms => Math.round(ms * heSo)))
    }
  })

  it('lệnh ghi không tự thử lại', async () => {
    for (const hong of [() => html(503), MAT_MANG]) {
      for (const ghi of [() => trungTam.post('/x', {}), () => trungTam.put('/x', {}), () => trungTam.patch('/x', {}), () => trungTam.del('/x'),
        () => trungTam.guiTep('/x', new Blob(['a'])), () => trungTam.guiForm('/x', new FormData())]) {
        const kq = dat([hong, () => json({})])
        expect(await loi(ghi())).toBeInstanceOf(LoiApi)
        expect(kq.goi.length).toBe(1)
        expect(kq.cho).toEqual([])
      }
    }
  })

  it('lỗi không tạm thời không thử lại: 4xx, 500, 503 của phần máy chủ chưa cài đặt', async () => {
    for (const hong of [() => json({ loi: 'Không có.', ma: 'khong_co' }, 404), () => json({ loi: 'Không đủ quyền.', ma: 'khong_du_quyen' }, 403),
      () => json({ loi: 'Máy chủ gặp lỗi không lường trước — mã lỗi ABC234', ma: 'loi_chuong_trinh', ma_loi: 'ABC234' }, 500),
      () => json({ loi: 'Máy chủ chưa đặt thư mục kho tệp — báo quản trị viên.', ma: 'chua_co_kho_tep' }, 503)]) {
      const kq = dat([hong, () => json({})])
      await loi(trungTam.get('/api/v1/toi'))
      expect(kq.goi.length).toBe(1)
    }
  })

  it('tùy chọn thuLai: false tắt thử lại cho một lời gọi', async () => {
    const kq = dat([() => html(503), () => json({})])
    expect((await loi(trungTam.get('/api/v1/toi', undefined, { thuLai: false }))).status).toBe(503)
    expect(kq.goi.length).toBe(1)
  })

  it('tôn trọng Retry-After: chờ thêm số giây máy chủ bảo đợi, tối đa TRAN_DOI_MS', async () => {
    const kq = dat([() => json({ loi: 'Máy chủ đang quá tải.', ma: 'qua_tai' }, 503, { 'Retry-After': '2' }), () => html(503, { 'Retry-After': '600' }), () => json({ ok: 1 })])
    expect(await trungTam.get('/api/v1/toi')).toEqual({ ok: 1 })
    expect(kq.cho).toEqual([2000 + CHO_THU_LAI_MS[0]!, TRAN_DOI_MS + CHO_THU_LAI_MS[1]!])
    dat([() => html(503, { 'Retry-After': '7' })])
    expect((await loi(trungTam.post('/x', {}))).doi).toBe(7)                                                         // nơi gọi lệnh ghi tự quyết: lỗi mang số giây phải đợi
  })

  it('trình duyệt biết chắc đang không có mạng, hoặc nơi gọi có bản đã lưu: mất mạng báo ngay', async () => {
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    const kq = dat([MAT_MANG])
    expect((await loi(trungTam.get('/api/v1/toi'))).status).toBe(0)
    expect(kq.goi.length).toBe(1)
    vi.restoreAllMocks()
    const mat = new LoiApi(0, 'mat_ket_noi_trung_tam', chu('loi.mat_ket_noi'))
    expect(choThuLai('GET', { matMangBaoNgay: true }, mat, 0)).toBeNull()
    expect(choThuLai('GET', { matMangBaoNgay: true }, new LoiApi(503, 'loi_http', chu('loi.may_chu_ban')), 0)).not.toBeNull()   // máy chủ bận thì vẫn thử
    expect(choThuLai('GET', {}, new TypeError('lỗi lạ'), 0)).toBeNull()
  })

  it('trang đang đóng / tải lại: không thử lại', async () => {
    const kq = dat([() => html(503)])
    window.dispatchEvent(new Event('pagehide'))
    await loi(trungTam.get('/api/v1/toi'))
    expect(kq.goi.length).toBe(1)
    window.dispatchEvent(new Event('pageshow'))
    await loi(trungTam.get('/api/v1/toi'))
    expect(kq.goi.length).toBe(2 + CHO_THU_LAI_MS.length)
  })

  it('hủy lúc đang chờ thử lại: dừng ngay, ném lỗi hủy, không gọi thêm', async () => {
    vi.useFakeTimers()
    const kq = dat([() => html(503)], nguHuyDuoc)
    const huy = new AbortController()
    const p = loi(trungTam.get('/api/v1/toi', undefined, { huy: huy.signal })) as Promise<Error>
    await vi.advanceTimersByTimeAsync(CHO_THU_LAI_MS[0]! - 1)
    expect(kq.goi.length).toBe(1)                                                   // còn đang chờ lần thử lại đầu
    huy.abort()
    const e = await p
    expect(e.name).toBe('AbortError')
    await vi.advanceTimersByTimeAsync(60_000)
    expect(kq.goi.length).toBe(1)
  })

  it('hủy lúc đang gọi: ném nguyên lỗi hủy của trình duyệt, không coi là mất mạng', async () => {
    const huy = new AbortController()
    const kq = dat([() => { huy.abort(); throw huy.signal.reason }])
    const e: Error = await loi(trungTam.get('/api/v1/toi', undefined, { huy: huy.signal }))
    expect(e).not.toBeInstanceOf(LoiApi)
    expect(e.name).toBe('AbortError')
    expect(kq.goi.length).toBe(1)
  })

  /** Trả lời 200 nhận xong header nhưng kết nối đứt lúc đang đọc thân. */
  const dutThan = () => new Response(new ReadableStream({ start(c) { c.enqueue(new TextEncoder().encode('{"ok":')); c.error(new TypeError('network error')) } }),
    { status: 200, headers: { 'Content-Type': 'application/json' } })

  it('đứt lúc đọc thân: lệnh đọc thử lại như mất mạng; lệnh ghi không thử lại', async () => {
    const doc = dat([dutThan, () => json({ ok: 1 })])
    expect(await trungTam.get('/api/v1/toi')).toEqual({ ok: 1 })
    expect(doc.goi).toEqual(['GET', 'GET'])
    expect(doc.cho).toEqual([CHO_THU_LAI_MS[0]])
    const ghi = dat([dutThan, () => json({ ok: 1 })])
    const e = await loi(trungTam.post('/x', {}))
    expect(e).toBeInstanceOf(LoiApi)
    expect([e.status, e.ma, e.loi]).toEqual([0, 'mat_ket_noi_trung_tam', chu('loi.mat_ket_noi')])
    expect(ghi.goi).toEqual(['POST'])
  })

  it('trả 200 mà thân không phải JSON: lỗi của máy chủ, không thử lại', async () => {
    const kq = dat([() => new Response('<html>không phải JSON</html>', { status: 200 }), () => json({ ok: 1 })])
    const e = await loi(trungTam.get('/api/v1/toi'))
    expect(e).toBeInstanceOf(SyntaxError)
    expect(kq.goi).toEqual(['GET'])
    dat([() => new Response(null, { status: 204 })])
    expect(await trungTam.del('/x')).toBeUndefined()
  })

  it('chờ thật: đủ giờ thì thử lại, hủy thì xong sớm', async () => {
    vi.useFakeTimers()
    let xong = 0
    void nguHuyDuoc(1000).then(() => { xong++ })
    await vi.advanceTimersByTimeAsync(999)
    expect(xong).toBe(0)
    await vi.advanceTimersByTimeAsync(1)
    expect(xong).toBe(1)
    const huy = new AbortController()
    void nguHuyDuoc(1000, huy.signal).then(() => { xong++ })
    huy.abort()
    await vi.advanceTimersByTimeAsync(0)
    expect(xong).toBe(2)
    expect(vi.getTimerCount()).toBe(0)                                              // hẹn giờ đã dọn
    await nguHuyDuoc(1000, huy.signal)                                              // đã hủy từ trước: không chờ
  })
})

describe('câu theo mã khi trả lời lỗi không mang câu của máy chủ', () => {
  it('có câu của máy chủ thì hiện nguyên câu đó', async () => {
    for (const [status, cau] of [[403, 'Bạn chưa được cấp quyền địa bàn Cẩm Lý.'], [413, 'Yêu cầu quá lớn (tối đa 50 MB).'],
      [429, 'Thử quá nhiều lần — đợi 12 giây rồi thử lại.'], [500, 'Máy chủ gặp lỗi không lường trước — mã lỗi ABC234']] as const) {
      dat([() => json({ loi: cau, ma: 'x' }, status, { 'Retry-After': '12' })])
      expect((await loi(trungTam.post('/x', {}))).loi).toBe(cau)
    }
  })

  it('thân không phải JSON lỗi chuẩn → câu theo mã, không lộ nội dung trang lỗi', async () => {
    const ca: Array<[number, Record<string, string>, string]> = [
      [403, {}, chu('loi.khong_du_quyen')],
      [413, {}, chu('loi.qua_lon')],
      [429, { 'Retry-After': '30' }, 'Thao tác quá nhanh — đợi 30 giây rồi thử lại.'],
      [429, {}, 'Thao tác quá nhanh — đợi một lát rồi thử lại.'],
      [502, {}, chu('loi.may_chu_ban')], [503, {}, chu('loi.may_chu_ban')], [504, {}, chu('loi.may_chu_ban')],
      [500, {}, 'Máy chủ gặp lỗi (mã lỗi 500) — thử lại, còn lỗi thì báo quản trị viên.'],
      [507, {}, 'Máy chủ gặp lỗi (mã lỗi 507) — thử lại, còn lỗi thì báo quản trị viên.'],
      [418, {}, chu('loi.trung_tam_bao_loi')],
    ]
    for (const [status, h, cau] of ca) {
      dat([() => html(status, h)])
      const e = await loi(trungTam.post('/x', {}))
      expect([e.status, e.ma, e.loi], String(status)).toEqual([status, 'loi_http', cau])
    }
    // JSON nhưng không có câu (máy chủ cũ / thân lạ): vẫn câu theo mã, kèm mã lỗi nếu có
    for (const than of [{ ma: 'loi_chuong_trinh', ma_loi: 'ABC234' }, { loi: '', ma_loi: 'ABC234' }, { loi: 5, ma_loi: 'ABC234' }]) {
      dat([() => json(than, 500)])
      expect((await loi(trungTam.post('/x', {}))).loi).toBe('Máy chủ gặp lỗi (mã lỗi ABC234) — thử lại, còn lỗi thì báo quản trị viên.')
    }
    for (const than of [null, 'chuỗi', 7, ['mảng']]) {
      dat([() => json(than, 503)])
      const e = await loi(trungTam.post('/x', {}))
      expect([e.ma, e.loi]).toEqual(['loi_http', chu('loi.may_chu_ban')])
    }
    expect(cauTheoMa(400)).toBe(chu('loi.trung_tam_bao_loi'))
  })

  it('đọc header Retry-After: số giây hoặc ngày giờ HTTP', () => {
    expect(giayDoi('5')).toBe(5)
    expect(giayDoi(' 0 ')).toBe(0)
    expect(giayDoi('Sat, 28 Nov 2026 10:00:20 GMT', Date.parse('2026-11-28T10:00:00Z'))).toBe(20)
    for (const la of [null, '', 'sớm thôi', '-3', '1.5', 'Sat, 28 Nov 2026 09:00:00 GMT']) expect(giayDoi(la, Date.parse('2026-11-28T10:00:00Z')), String(la)).toBeNull()
  })
})
