// Bản đồ không cần mạng trong cửa sổ app (src/api/ngoai-tuyen.ts, tai-san-ban-do.ts, trung-tam.ts goiCoLuu) — Cache Storage giả.
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { _datMoiTruong, trungTam } from '../src/api/trung-tam'
import {
  _datMoiTruongNgoaiTuyen, docBanLuu, duongLuu, HAN_NGOAI_TUYEN_NGAY, HEADER_LUC, KHO_API, KHO_VO, KHOA_MO_LUU, KHOA_NGUOI_LUU, khoaLuu,
  luuLoiDap, ngoaiTuyen, xoaNgoaiTuyen,
} from '../src/api/ngoai-tuyen'
import { taiSanBanDo } from '../src/api/tai-san-ban-do'
import { LoiApi } from '../src/api/client'

const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '100' }
const BD = '/api/v1/dia-ban/3/ban-do'

/** Cache Storage giả: tên kho → (khóa → [thân, header]). */
function khoGia() {
  const cac = new Map<string, Map<string, { than: string; h: [string, string][] }>>()
  const khoa = (k: RequestInfo | URL) => (typeof k === 'string' ? k : k instanceof URL ? k.href : k.url)
  const mo = (ten: string) => {
    if (!cac.has(ten)) cac.set(ten, new Map())
    const m = cac.get(ten)!
    return {
      async match(k: RequestInfo | URL) {
        const v = m.get(khoa(k))
        return v ? new Response(v.than, { headers: v.h }) : undefined
      },
      async put(k: RequestInfo | URL, r: Response) { m.set(khoa(k), { than: await r.text(), h: [...r.headers.entries()] }) },
      async delete(k: RequestInfo | URL) { return m.delete(khoa(k)) },
      async keys() { return [] },
    }
  }
  return {
    cac,
    kho: { open: async (ten: string) => mo(ten) as unknown as Cache, delete: async (ten: string) => cac.delete(ten) },
  }
}

let gia: ReturnType<typeof khoGia>
beforeEach(() => {
  gia = khoGia()
  _datMoiTruongNgoaiTuyen(gia.kho, true)
  ngoaiTuyen.luc = ''
  localStorage.clear()
  localStorage.setItem(KHOA_NGUOI_LUU, 'a@gmail.com')                  // bản lưu chưa có chủ thì không lưu gì (rà soát PR #802)
})
afterEach(() => _datMoiTruongNgoaiTuyen(null, false))

describe('lưu / đọc bản lưu', () => {
  it('chỉ lưu đường của trang Bản đồ + khung trang; ngoài cửa sổ app không lưu gì', () => {
    for (const d of ['/api/v1/toi', '/api/v1/dia-ban', '/api/v1/dia-ban/3/thon', `${BD}/to`, `${BD}/nhieu-to`, `${BD}/tong-quan`,
      `${BD}/can-quy-chu`, `${BD}/thua`]) expect(duongLuu(d), d).toBe(true)
    for (const d of ['/api/v1/dia-ban/3/viec', `${BD}/tim-chu`, `${BD}/dien-thoai`, '/api/v1/dia-ban/3/tiep-nhan']) expect(duongLuu(d), d).toBe(false)
    _datMoiTruongNgoaiTuyen(gia.kho, false)
    expect(duongLuu(`${BD}/to`)).toBe(false)
  })

  it('khóa: tham số xếp theo tên, bỏ tham số rỗng', () => {
    expect(khoaLuu(`${BD}/to`, { so_to: '7', cach: 'hai_cap', bo_phu: '' })).toBe(khoaLuu(`${BD}/to`, { cach: 'hai_cap', so_to: '7' }))
  })

  it('không có đúng khóa (bộ so sánh / TDP khác) thì trả bản lưu không so sánh, cả xã', async () => {
    await luuLoiDap(`${BD}/to`, { so_to: '7', cach: 'hai_cap' }, '{"to":"7","x":1}', '2026-11-19T01:00:00.000Z')
    expect(await docBanLuu(`${BD}/to`, { so_to: '7', cach: 'hai_cap', bo_phu: 'nam_gia', tdp: 'Thôn A' }))
      .toEqual({ du_lieu: { to: '7', x: 1 }, luc: '2026-11-19T01:00:00.000Z' })
    expect(await docBanLuu(`${BD}/to`, { so_to: '8', cach: 'hai_cap' })).toBeNull()
  })

  it('nhiều tờ: lưu từng tờ, mất mạng ghép lại theo lô bất kỳ (tờ chưa lưu bỏ qua, lúc = bản cũ nhất)', async () => {
    await luuLoiDap(`${BD}/nhieu-to`, { so_to: '1,2', cach: 'hai_cap' }, JSON.stringify({ to: [{ to: '1' }, { to: '2' }] }), '2026-11-19T02:00:00.000Z')
    await luuLoiDap(`${BD}/nhieu-to`, { so_to: '3', cach: 'hai_cap' }, JSON.stringify({ to: [{ to: '3' }] }), '2026-11-19T01:00:00.000Z')
    expect(await docBanLuu(`${BD}/nhieu-to`, { so_to: '3,9,2', cach: 'hai_cap' }))
      .toEqual({ du_lieu: { to: [{ to: '3' }, { to: '2' }] }, luc: '2026-11-19T01:00:00.000Z' })
    expect(await docBanLuu(`${BD}/nhieu-to`, { so_to: '9', cach: 'hai_cap' })).toBeNull()
  })

  it('đăng xuất: bỏ dữ liệu lưu, khung trang, phiên bản tờ', async () => {
    await luuLoiDap(`${BD}/to`, { so_to: '7' }, '{}')
    await (await gia.kho.open(KHO_VO)).put('https://x/lam-viec/', new Response('<html>'))
    localStorage.setItem('banin_ngoai_tuyen_to_3_hai_cap', '{}')
    localStorage.setItem('khac', '1')
    ngoaiTuyen.luc = 'x'
    await xoaNgoaiTuyen()
    expect(gia.cac.has(KHO_API) || gia.cac.has(KHO_VO)).toBe(false)
    expect(localStorage.getItem('banin_ngoai_tuyen_to_3_hai_cap')).toBeNull()
    expect(localStorage.getItem('khac')).toBe('1')
    expect(ngoaiTuyen.luc).toBe('')
  })
})

describe('lời gọi máy chủ trung tâm (trung-tam.ts)', () => {
  let mang = true
  let lan = 0
  beforeEach(() => {
    mang = true
    lan = 0
    _datMoiTruong(async () => {
      lan++
      if (!mang) throw new TypeError('Failed to fetch')
      return new Response(JSON.stringify({ so: lan }), { headers: { 'Content-Type': 'application/json' } })
    }, async () => PHIEN)
  })
  const cho = () => new Promise(r => setTimeout(r, 0))

  it('có mạng: trả của máy chủ và lưu; mất mạng: trả bản lưu, ghi lúc lưu', async () => {
    expect(await trungTam.get(`${BD}/tong-quan`)).toEqual({ so: 1 })
    await cho()
    expect(ngoaiTuyen.luc).toBe('')
    mang = false
    expect(await trungTam.get(`${BD}/tong-quan`)).toEqual({ so: 1 })
    expect(ngoaiTuyen.luc).not.toBe('')
    mang = true
    expect(await trungTam.get(`${BD}/tong-quan`)).toEqual({ so: 3 })
    expect(ngoaiTuyen.luc).toBe('')                                    // có mạng lại: bỏ dòng "Không có mạng"
  })

  it('mất mạng, chưa có bản lưu / đường không lưu / tải sẵn (getMoi): lỗi mất kết nối như thường', async () => {
    mang = false
    await expect(trungTam.get(`${BD}/to`, { so_to: '1' })).rejects.toMatchObject({ status: 0 })
    mang = true
    await trungTam.get(`${BD}/to`, { so_to: '1' })
    await cho()
    mang = false
    const loi = await trungTam.getMoi(`${BD}/to`, { so_to: '1' }).catch(e => e)
    expect(loi).toBeInstanceOf(LoiApi)
    await expect(trungTam.get('/api/v1/dia-ban/3/viec')).rejects.toMatchObject({ status: 0 })
  })

  it('nhận xong header mà đứt lúc đọc thân: coi như mất mạng → trả bản lưu, không thử lại', async () => {
    expect(await trungTam.get(`${BD}/tong-quan`)).toEqual({ so: 1 })
    await cho()
    _datMoiTruong(async () => {
      lan++
      return new Response(new ReadableStream({ start(c) { c.enqueue(new TextEncoder().encode('{"so":')); c.error(new TypeError('network error')) } }))
    }, async () => PHIEN)
    expect(await trungTam.get(`${BD}/tong-quan`)).toEqual({ so: 1 })
    expect(ngoaiTuyen.luc).not.toBe('')
    expect(lan).toBe(2)
    expect(await trungTam.getMoi(`${BD}/tong-quan`).catch(e => e)).toMatchObject({ status: 0 })    // tải sẵn: không lấy bản lưu
  })
})

// 28/11/2026 — kế hoạch cải thiện BM-12: dữ liệu đã lưu là của một người; bỏ khi hết phiên (401), khi người đăng nhập khác người đã lưu,
// khi quá hạn không mở; đúng người đó thì mất mạng vẫn xem được.
describe('bản lưu theo người đăng nhập, hết phiên, hạn (BM-12)', () => {
  const NGAY = 86_400_000
  let mang = true
  let nguoi = 'a@gmail.com'
  let hetPhien = false
  const mayChu = () => _datMoiTruong(async url => {
    if (!mang) throw new TypeError('Failed to fetch')
    if (hetPhien) return new Response(JSON.stringify({ loi: 'Hết phiên', ma: 'het_phien' }), { status: 401 })
    const duong = new URL(String(url)).pathname
    return new Response(JSON.stringify(duong === '/api/v1/toi' ? { nguoi: { email: nguoi } } : { cua: nguoi, duong }),
      { headers: { 'Content-Type': 'application/json' } })
  }, async () => PHIEN)
  beforeEach(() => {
    mang = true
    nguoi = 'a@gmail.com'
    hetPhien = false
    mayChu()
  })
  const cho = () => new Promise(r => setTimeout(r, 0))
  /** Một lần mở app có mạng: hỏi /toi rồi đọc tổng quan + một tờ (trung-tam.ts lưu từng lời đáp). */
  async function moCoMang() {
    await trungTam.get('/api/v1/toi')
    await trungTam.get(`${BD}/tong-quan`)
    await trungTam.get(`${BD}/to`, { so_to: '7' })
    await cho()
  }
  const coLuu = async () => !!(await docBanLuu(`${BD}/to`, { so_to: '7' }))

  it('đúng người đó: mất mạng vẫn trả bản lưu (cả /toi), mở lại nhiều lần trong hạn vẫn còn', async () => {
    await moCoMang()
    expect(localStorage.getItem(KHOA_NGUOI_LUU)).toBe('a@gmail.com')
    mang = false
    expect(await trungTam.get('/api/v1/toi')).toEqual({ nguoi: { email: 'a@gmail.com' } })
    expect(await trungTam.get(`${BD}/to`, { so_to: '7' })).toMatchObject({ cua: 'a@gmail.com' })
    expect(ngoaiTuyen.luc).not.toBe('')
    mang = true
    await moCoMang()                                                    // lần mở sau, vẫn người đó: không xóa gì
    mang = false
    expect(await trungTam.get(`${BD}/tong-quan`)).toMatchObject({ cua: 'a@gmail.com' })
  })

  it('người khác đăng nhập trên cùng máy: /toi vừa đọc từ máy chủ khác người đã lưu → bỏ dữ liệu + phiên bản tờ của người trước, giữ khung trang', async () => {
    await moCoMang()
    await (await gia.kho.open(KHO_VO)).put('https://x/lam-viec/', new Response('<html>'))
    localStorage.setItem('banin_ngoai_tuyen_to_3_hai_cap', '{"7":"v1"}')
    localStorage.setItem('banin_ngoai_tuyen_ban', 'ban-1')
    nguoi = 'b@gmail.com'
    await trungTam.get('/api/v1/toi')
    await cho()
    expect(localStorage.getItem(KHOA_NGUOI_LUU)).toBe('b@gmail.com')
    expect(localStorage.getItem('banin_ngoai_tuyen_to_3_hai_cap')).toBeNull()
    expect(localStorage.getItem('banin_ngoai_tuyen_ban')).toBe('ban-1')
    expect(gia.cac.has(KHO_VO)).toBe(true)
    mang = false
    await expect(trungTam.get(`${BD}/to`, { so_to: '7' })).rejects.toMatchObject({ status: 0 })     // bản của người A không còn
    expect(await trungTam.get('/api/v1/toi')).toEqual({ nguoi: { email: 'b@gmail.com' } })
  })

  it('bản lưu chưa ghi của ai (mục khuôn trước 28/11/2026 không mang Gmail người lưu): không đọc được; chưa có dấu người thì không lưu gì', async () => {
    await (await gia.kho.open(KHO_API)).put(khoaLuu(`${BD}/to`, { so_to: '7' }),
      new Response('{"cu":1}', { headers: { 'Content-Type': 'application/json', [HEADER_LUC]: '2026-11-01T00:00:00.000Z' } }))
    expect(await coLuu()).toBe(false)                                   // có dấu người a, mục không mang người
    localStorage.removeItem(KHOA_NGUOI_LUU)
    await luuLoiDap(`${BD}/to`, { so_to: '8' }, '{}')
    expect(await (await gia.kho.open(KHO_API)).match(khoaLuu(`${BD}/to`, { so_to: '8' }))).toBeUndefined()
    await trungTam.get('/api/v1/toi')
    await cho()
    expect(localStorage.getItem(KHOA_NGUOI_LUU)).toBe('a@gmail.com')
    expect(await coLuu()).toBe(false)
  })

  it('lời đáp GET gửi trước lúc dọn (đăng xuất / 401 / đổi người) mà về sau: không ghi lại vào bộ đệm', async () => {
    const khoa = khoaLuu(`${BD}/to`, { so_to: '7' })
    const conMuc = async () => !!(await (await gia.kho.open(KHO_API)).match(khoa))
    for (const don of ['dang_xuat', '401', 'doi_nguoi'] as const) {
      localStorage.setItem(KHOA_NGUOI_LUU, 'a@gmail.com')
      nguoi = 'a@gmail.com'
      let tha!: () => void
      const cong = new Promise<void>(r => { tha = r })
      _datMoiTruong(async url => {
        const duong = new URL(String(url)).pathname
        if (duong === `${BD}/to`) await cong                            // lời đáp tờ 7 còn đang bay
        if (hetPhien && duong !== `${BD}/to`) return new Response(JSON.stringify({ loi: 'Hết phiên', ma: 'het_phien' }), { status: 401 })
        return new Response(JSON.stringify(duong === '/api/v1/toi' ? { nguoi: { email: nguoi } } : { cua: 'a@gmail.com', duong }),
          { headers: { 'Content-Type': 'application/json' } })
      }, async () => PHIEN)
      const bay = trungTam.get(`${BD}/to`, { so_to: '7' })
      await cho()
      if (don === 'dang_xuat') await xoaNgoaiTuyen()
      if (don === '401') {
        hetPhien = true
        await expect(trungTam.get(`${BD}/tong-quan`)).rejects.toMatchObject({ status: 401 })
        hetPhien = false
      }
      if (don === 'doi_nguoi') {
        nguoi = 'b@gmail.com'
        await trungTam.get('/api/v1/toi')
      }
      tha()
      expect(await bay).toMatchObject({ cua: 'a@gmail.com' })
      await cho()
      expect(await conMuc(), don).toBe(false)
    }
    expect(localStorage.getItem(KHOA_NGUOI_LUU)).toBe('b@gmail.com')
    expect(await coLuu()).toBe(false)
  })

  it('hết phiên / thiết bị bị thu hồi (401): bỏ dữ liệu đã lưu, giữ khung trang; lời đáp đang chờ lưu không viết lại', async () => {
    await moCoMang()
    await (await gia.kho.open(KHO_VO)).put('https://x/lam-viec/', new Response('<html>'))
    localStorage.setItem('banin_ngoai_tuyen_to_3_hai_cap', '{"7":"v1"}')
    hetPhien = true
    await expect(trungTam.get(`${BD}/tong-quan`)).rejects.toMatchObject({ status: 401 })
    await cho()
    expect(gia.cac.has(KHO_API)).toBe(false)
    expect(gia.cac.has(KHO_VO)).toBe(true)
    expect([localStorage.getItem(KHOA_NGUOI_LUU), localStorage.getItem('banin_ngoai_tuyen_to_3_hai_cap')]).toEqual([null, null])

    hetPhien = false                                                    // xếp hàng: lưu → xóa (401) theo đúng thứ tự gọi
    await moCoMang()
    void luuLoiDap(`${BD}/to`, { so_to: '8' }, '{}')
    hetPhien = true
    await expect(trungTam.get(`${BD}/tong-quan`)).rejects.toMatchObject({ status: 401 })
    await cho()
    expect(gia.cac.has(KHO_API)).toBe(false)
  })

  it('quá hạn không mở (HAN_NGOAI_TUYEN_NGAY ngày) thì bỏ ở lần mở kế; còn trong hạn thì giữ và tính lại từ lần mở đó', async () => {
    const T0 = Date.UTC(2026, 10, 1)
    let bay = T0
    const moLai = (luc: number) => { bay = luc; _datMoiTruongNgoaiTuyen(gia.kho, true, () => bay); mayChu() }
    moLai(T0)
    await moCoMang()
    expect(localStorage.getItem(KHOA_MO_LUU)).toBe(String(T0))

    moLai(T0 + HAN_NGOAI_TUYEN_NGAY * NGAY)                              // đúng hạn: còn, mốc mở tính lại từ đây
    mang = false
    expect(await coLuu()).toBe(true)
    moLai(T0 + (2 * HAN_NGOAI_TUYEN_NGAY - 1) * NGAY)
    expect(await coLuu()).toBe(true)

    moLai(bay + HAN_NGOAI_TUYEN_NGAY * NGAY + 1)                         // quá hạn: bỏ dữ liệu + dấu người, cả khi đang mất mạng
    expect(await coLuu()).toBe(false)
    expect(localStorage.getItem(KHOA_NGUOI_LUU)).toBeNull()
    await expect(trungTam.get('/api/v1/toi')).rejects.toMatchObject({ status: 0 })
  })
})

describe('tải sẵn bản đồ (tai-san-ban-do.ts)', () => {
  function mayChu(phienBan: Record<string, string>, coBuoc1 = true) {
    const goi: string[] = []
    const get = async <T,>(duong: string, tham: Record<string, string> = {}): Promise<T> => {
      goi.push(duong.replace(BD, '') + (tham.so_to ? `?${tham.so_to}` : '') + (tham.cach ? `&${tham.cach}` : ''))
      if (duong.endsWith('/dien-thoai')) return { xem: { cach: 'hai_cap' }, to: Object.entries(phienBan).map(([to, phien_ban]) => ({ to, phien_ban })) } as T
      if (duong.endsWith('/tong-quan')) return { co_buoc_1: coBuoc1 } as T
      return {} as T
    }
    return { goi, get }
  }

  it('lần đầu tải mọi tờ (lớp tất cả tờ theo lô + từng tờ) theo cách xem mặc định; lần sau chỉ tờ đổi phiên bản', async () => {
    const ds = Object.fromEntries(Array.from({ length: 25 }, (_, i) => [String(i + 1), 'v1']))
    const a = mayChu(ds)
    expect(await taiSanBanDo(3, a.get, async () => true)).toBe(25)
    expect(a.goi.slice(0, 3)).toEqual(['/dien-thoai', '/tong-quan', '/can-quy-chu&hai_cap'])
    expect(a.goi.filter(g => g.startsWith('/nhieu-to')).length).toBe(2)                    // lô 20 + 5
    expect(a.goi.filter(g => g.startsWith('/to?')).length).toBe(25)
    expect(a.goi).toContain('/to?7&hai_cap')

    const b = mayChu({ ...ds, 7: 'v2' }, false)
    expect(await taiSanBanDo(3, b.get, async () => true)).toBe(1)
    expect(b.goi).toEqual(['/dien-thoai', '/tong-quan', '/nhieu-to?7&hai_cap', '/to?7&hai_cap'])

    const c = mayChu(ds)                                                                // bản lưu của tờ 9 mất (xóa dữ liệu trang)
    expect(await taiSanBanDo(3, c.get, async (_d, t) => t.so_to !== '9')).toBe(2)          // 7 (đổi lại v1) + 9
  })

  it('mất mạng giữa chừng: tờ chưa tải không ghi phiên bản, lần sau tải tiếp', async () => {
    const a = mayChu({ 1: 'v1', 2: 'v1' })
    const hong = async <T,>(duong: string, tham: Record<string, string> = {}): Promise<T> => {
      if (duong.endsWith('/to') && tham.so_to === '2') throw new LoiApi(0, 'mat_ket_noi_trung_tam', 'mất mạng')
      return a.get<T>(duong, tham)
    }
    await expect(taiSanBanDo(3, hong, async () => true)).rejects.toBeInstanceOf(LoiApi)
    const b = mayChu({ 1: 'v1', 2: 'v1' })
    expect(await taiSanBanDo(3, b.get, async () => true)).toBe(1)
    expect(b.goi).toContain('/to?2&hai_cap')
  })

  it('bản lưu bị dọn giữa chừng (đăng xuất sau lô tất cả tờ đầu): dừng, không gửi tiếp, không ghi phiên bản tờ', async () => {
    const ds = Object.fromEntries(Array.from({ length: 25 }, (_, i) => [String(i + 1), 'v1']))
    const a = mayChu(ds)
    const don = async <T,>(duong: string, tham: Record<string, string> = {}): Promise<T> => {
      const r = await a.get<T>(duong, tham)
      if (duong.endsWith('/nhieu-to')) await xoaNgoaiTuyen()
      return r
    }
    await expect(taiSanBanDo(3, don, async () => false)).rejects.toThrow()
    expect(a.goi.filter(g => g.startsWith('/nhieu-to')).length).toBe(1)
    expect(a.goi.filter(g => g.startsWith('/to?')).length).toBe(0)
    expect(Object.keys(localStorage).filter(k => k.startsWith('banin_ngoai_tuyen_to_'))).toEqual([])
  })

  it('ngoài cửa sổ app: không tải gì', async () => {
    _datMoiTruongNgoaiTuyen(gia.kho, false)
    const a = mayChu({ 1: 'v1' })
    expect(await taiSanBanDo(3, a.get)).toBe(0)
    expect(a.goi).toEqual([])
  })
})
