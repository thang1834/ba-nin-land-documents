// Báo có bản mới trên bản web (src/api/ban-web.ts): mã của trang từ thẻ meta máy chủ trung tâm chèn, so với header / GET /api/v1/web/ban,
// có bản mới thì tự tải lại ngầm khi không còn việc dở (tab vừa hiện lại / người dùng rảnh), chưa được mới báo (banWeb.bao);
// app trên máy (không có meta) không theo dõi gì.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { _datMoiTruong, trungTam } from '../src/api/trung-tam'
import { _quenGoiY, banWeb, CHO_BAO_MS, ganTheoDoiBanWeb, goiYBanWeb, HEADER_BAN, kiemBanWeb, LECH_MS, maBanTrang, META_BAN, NHIP_KIEM_MS,
  NHIP_THU_MS, RANH_MS, soBanWeb, taiLaiBanMoi, TUYEN_BAN } from '../src/api/ban-web'
import { _datMoiTruongNgoaiTuyen, boKhungTrang, KHO_API, KHO_VO } from '../src/api/ngoai-tuyen'

function trang(ma: string | null) {
  document.head.querySelectorAll(`meta[name="${META_BAN}"]`).forEach(m => m.remove())
  if (ma !== null) {
    const m = document.createElement('meta')
    m.name = META_BAN
    m.content = ma
    document.head.appendChild(m)
  }
}

/** document giả: meta qua document thật, visibilityState đặt tay, phát visibilitychange bằng `hien()`. */
function docGia(ma: string | null) {
  trang(ma)
  const nghe = new Set<() => void>()
  const d = {
    visibilityState: 'hidden',
    querySelector: (s: string) => document.querySelector(s),
    addEventListener: (_: string, f: () => void) => { nghe.add(f) },
    removeEventListener: (_: string, f: () => void) => { nghe.delete(f) },
    async hien() { d.visibilityState = 'visible'; nghe.forEach(f => f()); await Promise.resolve(); await Promise.resolve() },
    nghe,
  }
  return d
}

afterEach(() => { trang(null); banWeb.goc = ''; banWeb.moi = ''; banWeb.bao = false; _quenGoiY() })

/** Nhịp hẹn giả: giữ hàm theo số ms để test gọi tay; đồng hồ + thao tác người dùng giả. */
function moiTruongGia() {
  const nhip = new Map<number, () => void>()
  const gio = { nay: 1_000_000 }
  let thaoTac: () => void = () => {}
  return {
    nhip,
    gio,
    thaoTac: () => thaoTac(),
    mt: {
      hen: (f: () => void, ms: number) => { nhip.set(ms, f); return ms },
      bayGio: () => gio.nay,
      ngheThaoTac: (f: () => void) => { thaoTac = f; return () => { thaoTac = () => {} } },
      ngauNhien: () => 0,                                               // không lệch (ca lệch đặt riêng)
    },
  }
}

describe('mã bản của bản web', () => {
  it('đọc mã của trang từ thẻ meta; không có meta → rỗng', () => {
    trang('885618a2da81')
    expect(maBanTrang()).toBe('885618a2da81')
    trang(null)
    expect(maBanTrang()).toBe('')
  })

  it('so mã: khác mã của trang → bản mới; trùng, rỗng hay trang không có mã → bỏ qua', () => {
    expect(soBanWeb('bbb')).toBe(false)                              // trang không có mã (app trên máy 8501)
    banWeb.goc = 'aaa'
    expect(soBanWeb('aaa')).toBe(false)
    expect(soBanWeb(null)).toBe(false)
    expect(soBanWeb('')).toBe(false)
    expect(banWeb.moi).toBe('')
    expect(soBanWeb('bbb')).toBe(true)
    expect(banWeb.moi).toBe('bbb')
  })

  it('hỏi GET /api/v1/web/ban cùng nguồn gốc, không dùng bộ đệm; lỗi mạng / máy chủ lỗi → bỏ qua', async () => {
    banWeb.goc = 'aaa'
    const f = vi.fn(async (_u: RequestInfo | URL, _i?: RequestInit) => new Response(JSON.stringify({ ban_web: 'aaa' })))
    expect(await kiemBanWeb(f as typeof fetch, 'https://banin.id.vn')).toBe(false)
    expect(f.mock.calls[0]![0]).toBe('https://banin.id.vn' + TUYEN_BAN)
    expect(f.mock.calls[0]![1]!.cache).toBe('no-store')
    expect(await kiemBanWeb((async () => new Response('', { status: 503 })) as typeof fetch, '')).toBe(false)
    expect(await kiemBanWeb((async () => { throw new TypeError('mạng') }) as typeof fetch, '')).toBe(false)
    expect(banWeb.moi).toBe('')
    expect(await kiemBanWeb((async () => new Response(JSON.stringify({ ban_web: 'ccc' }))) as typeof fetch, '')).toBe(true)
    expect(banWeb.moi).toBe('ccc')
  })

  it('header X-BaNin-Ban-Web của mọi trả lời máy chủ trung tâm (cả trả lời lỗi) được so: lệch → hỏi lại máy chủ rồi mới là bản mới', async () => {
    banWeb.goc = 'aaa'
    const hoiLai = vi.fn(async (_u: RequestInfo | URL, _i?: RequestInit) => new Response(JSON.stringify({ ban_web: 'ddd' })))
    vi.stubGlobal('fetch', hoiLai)
    _datMoiTruong(async () => new Response(JSON.stringify({ ok: 1 }), { headers: { [HEADER_BAN]: 'aaa' } }),
      async () => ({ may_chu: 'https://may-chu.example', phien: 'p', ban: '' }))
    await trungTam.get('/api/v1/dia-ban')
    expect(hoiLai).not.toHaveBeenCalled()
    _datMoiTruong(async () => new Response(JSON.stringify({ loi: 'x', ma: 'y' }), { status: 409, headers: { [HEADER_BAN]: 'ddd' } }),
      async () => ({ may_chu: 'https://may-chu.example', phien: 'p', ban: '' }))
    await expect(trungTam.get('/api/v1/dia-ban')).rejects.toThrow()
    await vi.waitFor(() => expect(banWeb.moi).toBe('ddd'))
    expect(String(hoiLai.mock.calls[0]![0])).toContain(TUYEN_BAN)
    vi.unstubAllGlobals()
  })

  it('20/11/2026: ảnh lấy từ bộ đệm mang mã CŨ → hỏi lại thấy máy chủ vẫn phục vụ mã của trang → không phải bản mới, mã đó thôi hỏi', async () => {
    banWeb.goc = 'moi1'
    const kiem = vi.fn(async () => soBanWeb('moi1'))                  // GET /api/v1/web/ban trả đúng mã của trang
    goiYBanWeb('cu00', kiem)
    goiYBanWeb('cu00', kiem)                                          // đang hỏi: không hỏi chồng
    await vi.waitFor(() => expect(kiem).toHaveBeenCalledTimes(1))
    await new Promise(r => setTimeout(r, 0))
    expect(banWeb.moi).toBe('')
    goiYBanWeb('cu00', kiem)                                          // ảnh khác trong bộ đệm, cùng mã cũ: thôi hỏi
    expect(kiem).toHaveBeenCalledTimes(1)
    goiYBanWeb('moi1', kiem)                                          // trùng mã trang: không hỏi
    goiYBanWeb(null, kiem)
    expect(kiem).toHaveBeenCalledTimes(1)
    const kiem2 = vi.fn(async () => soBanWeb('moi2'))                // lần đưa bản sau: máy chủ phục vụ mã khác thật
    goiYBanWeb('moi2', kiem2)
    await vi.waitFor(() => expect(banWeb.moi).toBe('moi2'))
  })
})

describe('theo dõi bản mới', () => {
  it('app trên máy (không có meta): không nghe, không hẹn', () => {
    const d = docGia(null)
    const hen = vi.fn()
    ganTheoDoiBanWeb({ doc: d, hen, hoi: vi.fn(), taiLai: vi.fn() })
    expect(d.nghe.size).toBe(0)
    expect(hen).not.toHaveBeenCalled()
  })

  it('tab hiện lại: hỏi máy chủ; có bản mới, không còn việc dở → tự tải lại', async () => {
    const d = docGia('aaa')
    const taiLai = vi.fn()
    const hoi = vi.fn(async () => soBanWeb('bbb'))
    ganTheoDoiBanWeb({ doc: d, hen: () => 0, hoi, taiLai, conViecDo: () => false })
    expect(banWeb.goc).toBe('aaa')
    await d.hien()
    expect(hoi).toHaveBeenCalledTimes(1)
    expect(taiLai).toHaveBeenCalledTimes(1)
  })

  it('còn việc dở → chỉ ghi bản mới + báo (vỏ hiện thông báo), không tự tải; không có bản mới → không tải', async () => {
    const d = docGia('aaa')
    const taiLai = vi.fn()
    let co = false
    ganTheoDoiBanWeb({ doc: d, hen: () => 0, hoi: async () => (co ? soBanWeb('bbb') : false), taiLai, conViecDo: () => true })
    await d.hien()
    expect(banWeb.moi).toBe('')
    expect(banWeb.bao).toBe(false)
    co = true
    await d.hien()
    expect(banWeb.moi).toBe('bbb')
    expect(banWeb.bao).toBe(true)
    expect(taiLai).not.toHaveBeenCalled()
  })

  it('đã biết bản mới (từ header) → tab hiện lại thì tải luôn, không hỏi lại; thôi theo dõi → gỡ nghe + hủy hẹn', async () => {
    const d = docGia('aaa')
    const taiLai = vi.fn()
    const hoi = vi.fn(async () => false)
    const huyHen = vi.fn()
    const thoi = ganTheoDoiBanWeb({ doc: d, hen: () => 7, huyHen, hoi, taiLai })
    soBanWeb('bbb')
    await d.hien()
    expect(hoi).not.toHaveBeenCalled()
    expect(taiLai).toHaveBeenCalledTimes(1)
    thoi()
    expect(d.nghe.size).toBe(0)
    expect(huyHen).toHaveBeenCalledTimes(2)
    expect(huyHen).toHaveBeenCalledWith(7)
  })

  it('định kỳ NHIP_KIEM_MS: chỉ hỏi khi tab đang hiện và chưa biết bản mới', () => {
    const d = docGia('aaa')
    const g = moiTruongGia()
    const hoi = vi.fn(async () => false)
    ganTheoDoiBanWeb({ doc: d, ...g.mt, hoi, taiLai: vi.fn() })
    const nhip = g.nhip.get(NHIP_KIEM_MS)!
    nhip()
    expect(hoi).not.toHaveBeenCalled()                                // tab ẩn
    d.visibilityState = 'visible'
    nhip()
    expect(hoi).toHaveBeenCalledTimes(1)
    soBanWeb('bbb')
    nhip()
    expect(hoi).toHaveBeenCalledTimes(1)
  })

  it('tab đang hiện, có bản mới, không việc dở: người dùng rảnh RANH_MS thì tự tải lại ngầm, không báo', () => {
    const d = docGia('aaa')
    d.visibilityState = 'visible'
    const g = moiTruongGia()
    const taiLai = vi.fn()
    ganTheoDoiBanWeb({ doc: d, ...g.mt, hoi: vi.fn(async () => false), taiLai, conViecDo: () => false })
    const thu = g.nhip.get(NHIP_THU_MS)!
    thu()
    expect(taiLai).not.toHaveBeenCalled()                            // chưa có bản mới
    soBanWeb('bbb')                                                   // header của lời gọi vừa bấm
    g.thaoTac()
    thu()
    expect(taiLai).not.toHaveBeenCalled()                            // vừa thao tác
    g.gio.nay += RANH_MS
    thu()
    expect(taiLai).toHaveBeenCalledTimes(1)
    expect(banWeb.bao).toBe(false)
  })

  it('người dùng thao tác liên tục: chờ CHO_BAO_MS rồi mới báo, vẫn tự tải khi rảnh; tab ẩn thì không báo', () => {
    const d = docGia('aaa')
    const g = moiTruongGia()
    const taiLai = vi.fn()
    ganTheoDoiBanWeb({ doc: d, ...g.mt, hoi: vi.fn(async () => false), taiLai, conViecDo: () => false })
    const thu = g.nhip.get(NHIP_THU_MS)!
    soBanWeb('bbb')
    g.gio.nay += CHO_BAO_MS
    thu()
    expect(banWeb.bao).toBe(false)                                    // tab ẩn: chờ hiện lại
    d.visibilityState = 'visible'
    for (let t = 0; t < CHO_BAO_MS; t += NHIP_THU_MS) {
      g.thaoTac()
      thu()
      g.gio.nay += NHIP_THU_MS
    }
    expect(taiLai).not.toHaveBeenCalled()
    g.thaoTac()
    thu()
    expect(banWeb.bao).toBe(true)
    g.gio.nay += RANH_MS
    thu()
    expect(taiLai).toHaveBeenCalledTimes(1)
  })

  it('việc dở xong (đã lưu) mà người dùng rảnh → tự tải lại', () => {
    const d = docGia('aaa')
    d.visibilityState = 'visible'
    const g = moiTruongGia()
    const taiLai = vi.fn()
    let viecDo = true
    ganTheoDoiBanWeb({ doc: d, ...g.mt, hoi: vi.fn(async () => false), taiLai, conViecDo: () => viecDo })
    const thu = g.nhip.get(NHIP_THU_MS)!
    soBanWeb('bbb')
    g.gio.nay += RANH_MS
    thu()
    expect(banWeb.bao).toBe(true)
    expect(taiLai).not.toHaveBeenCalled()
    viecDo = false
    thu()
    expect(taiLai).toHaveBeenCalledTimes(1)
  })

  it('UX-8: tự tải ngầm lúc tab đang hiện chờ thêm độ lệch ngẫu nhiên của tab (nhiều tab không tải cùng lúc); tab vừa hiện lại thì tải ngay', async () => {
    const d = docGia('aaa')
    d.visibilityState = 'visible'
    const g = moiTruongGia()
    const taiLai = vi.fn()
    ganTheoDoiBanWeb({ doc: d, ...g.mt, ngauNhien: () => 0.75, hoi: vi.fn(async () => false), taiLai, conViecDo: () => false })
    const thu = g.nhip.get(NHIP_THU_MS)!
    soBanWeb('bbb')
    thu()                                                             // thấy bản mới lúc này
    g.gio.nay += RANH_MS
    thu()
    expect(taiLai).not.toHaveBeenCalled()                            // đã rảnh nhưng chưa qua 0,75 × LECH_MS
    g.gio.nay += 0.75 * LECH_MS - RANH_MS
    thu()
    expect(taiLai).toHaveBeenCalledTimes(1)

    const d2 = docGia('aaa')                                          // tab khác, lệch tối đa: vừa hiện lại thì tải ngay
    const taiLai2 = vi.fn()
    ganTheoDoiBanWeb({ doc: d2, ...moiTruongGia().mt, ngauNhien: () => 0.99, hoi: vi.fn(async () => false), taiLai: taiLai2 })
    soBanWeb('bbb')
    await d2.hien()
    expect(taiLai2).toHaveBeenCalledTimes(1)
  })

  it('UX-8: đang gõ dở (còn việc chưa lưu) thì dù đã qua độ lệch và rảnh vẫn không tự tải — chỉ báo', () => {
    const d = docGia('aaa')
    d.visibilityState = 'visible'
    const g = moiTruongGia()
    const taiLai = vi.fn()
    ganTheoDoiBanWeb({ doc: d, ...g.mt, ngauNhien: () => 0.5, hoi: vi.fn(async () => false), taiLai, conViecDo: () => true })
    const thu = g.nhip.get(NHIP_THU_MS)!
    soBanWeb('bbb')
    g.gio.nay += LECH_MS + RANH_MS
    thu()
    expect(taiLai).not.toHaveBeenCalled()
    expect(banWeb.bao).toBe(true)
  })
})

describe('UX-8: tải lại để dùng bản mới', () => {
  it('bỏ khung trang đã lưu rồi mới tải lại; bỏ không được vẫn tải lại', async () => {
    const thuTu: string[] = []
    await taiLaiBanMoi(async () => { thuTu.push('bo') }, () => { thuTu.push('tai') })
    expect(thuTu).toEqual(['bo', 'tai'])
    const taiLai = vi.fn()
    await taiLaiBanMoi(async () => { throw new Error('kho hỏng') }, taiLai)
    expect(taiLai).toHaveBeenCalledTimes(1)
  })

  it('bỏ khung trang chỉ xóa kho khung (KHO_VO), giữ dữ liệu bản đồ đã lưu (KHO_API)', async () => {
    const xoa = vi.fn(async (_ten: string) => true)
    _datMoiTruongNgoaiTuyen({ open: async () => { throw new Error('không mở') }, delete: xoa }, true)
    await boKhungTrang()
    expect(xoa.mock.calls.map(c => c[0])).toEqual([KHO_VO])
    expect(xoa).not.toHaveBeenCalledWith(KHO_API)
    _datMoiTruongNgoaiTuyen({ open: async () => { throw new Error('x') }, delete: async () => { throw new Error('hỏng') } }, true)
    await expect(boKhungTrang()).resolves.toBeUndefined()
    _datMoiTruongNgoaiTuyen(null, false)
  })
})
