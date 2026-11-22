// Hàng việc của địa bàn, một bản cho cả trang (api/hang-viec.ts — 22/11/2026): đồng hồ giả đếm số lượt GET …/viec trong 10 phút — không có
// việc, có việc đang chạy, thẻ ẩn, nhiều thành phần, luồng sự kiện rớt; áp sự kiện `viec` mà không hỏi lại.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DO_CO_VIEC, DO_RANH, gopViec, NHIP_AN, NHIP_CO_VIEC, NHIP_RANH, theoDoiHangViec, type ViecWeb } from '../src/api/hang-viec'
import { dsViec } from '../src/components/may_tho/may-tho'
import { ngheSuKien, type SuKien, type TuyChonNghe } from '../src/api/trung-tam'

vi.mock('../src/components/may_tho/may-tho', async goc => ({ ...(await goc<object>()), dsViec: vi.fn() }))
vi.mock('../src/api/trung-tam', async goc => ({ ...(await goc<object>()), ngheSuKien: vi.fn() }))
const doc = vi.mocked(dsViec)
const nghe = vi.mocked(ngheSuKien)

const PHUT = 60_000
function viec(id: number, them: Partial<ViecWeb> = {}): ViecWeb {
  return { id, loai: 'ocr', tham_so: {}, trang_thai: 'dang_lam', tien_do: 0, thong_bao: null, ket_qua: null, loi: null, qua_han: false,
    tao_luc: null, xong_luc: null, bat_dau_luc: null, nguoi_tao_id: 3, lan_nhan: 1, ...them }
}

let may: ViecWeb[] = []                                  // danh sách trên máy chủ
let luong: { nhan: (sk: SuKien) => void; tc: TuyChonNghe; dung: boolean }[] = []
let dangTheo: { dung: () => void }[] = []
const suKien = (v: ViecWeb, dia_ban_id = 5) =>
  luong.at(-1)!.nhan({ id: 1, loai: 'sua', doi_tuong: 'viec', doi_tuong_id: String(v.id), dia_ban_id, du_lieu: { ...v } })
const ketNoi = (co: boolean) => luong.at(-1)!.tc.ketNoi!(co)
const troi = (ms: number) => vi.advanceTimersByTimeAsync(ms)
function an(co: boolean) {
  vi.spyOn(document, 'hidden', 'get').mockReturnValue(co)
  document.dispatchEvent(new Event('visibilitychange'))
}
function theo(gioiHan = 30, diaBan = 5) {
  const ra = { ds: [] as ViecWeb[][], loi: 0, ...theoDoiHangViec(diaBan, { gioiHan, nhan: d => ra.ds.push(d), loi: () => { ra.loi++ } }) }
  dangTheo.push(ra)
  return ra
}
/** Số lượt đọc danh sách trong `ms`. */
async function dem(ms: number) {
  const truoc = doc.mock.calls.length
  await troi(ms)
  return doc.mock.calls.length - truoc
}

beforeEach(() => {
  vi.useFakeTimers()
  may = []
  luong = []
  doc.mockReset()
  doc.mockImplementation(async () => [...may])
  nghe.mockReset()
  nghe.mockImplementation((_tu, nhan, tc = {}) => {
    const l = { nhan, tc, dung: false }
    luong.push(l)
    return () => { l.dung = true }
  })
})
afterEach(() => {
  for (const t of dangTheo) t.dung()
  dangTheo = []
  vi.restoreAllMocks()
  vi.useRealTimers()
})

/** Mở, đọc lần đầu, luồng nối xong (đọc bù). */
async function mo(...gioiHan: number[]) {
  const ds = (gioiHan.length ? gioiHan : [30]).map(g => theo(g))
  await troi(0)
  ketNoi(true)
  await troi(10)
  return ds
}

describe('số lượt hỏi danh sách việc trong 10 phút', () => {
  it('không có việc, luồng sự kiện đang nối: chỉ lưới đỡ (trước đây 100 lượt)', async () => {
    const [a] = await mo()
    expect(doc).toHaveBeenCalledTimes(2)                                       // lúc mở + bù lúc luồng vừa nối
    expect(await dem(10 * PHUT)).toBe(10 * PHUT / DO_RANH)
    expect(doc.mock.calls.length).toBeLessThanOrEqual(0.2 * 10 * PHUT / NHIP_RANH)
    expect(a!.ds.at(-1)).toEqual([])
  })

  it('việc đang chạy: % về theo sự kiện ngay (không hỏi), lưới đỡ 30 giây một lượt (trước đây 200 lượt)', async () => {
    may = [viec(9)]
    const [a] = await mo()
    const truoc = doc.mock.calls.length
    for (let i = 1; i <= 600; i++) {
      may = [viec(9, { tien_do: i / 6 })]
      suKien(may[0]!)
      expect(a!.ds.at(-1)![0]!.tien_do).toBe(i / 6)
      await troi(1000)
    }
    expect(doc.mock.calls.length - truoc).toBe(10 * PHUT / DO_CO_VIEC)         // sự kiện dồn dập không hoãn lưới đỡ
    expect(doc.mock.calls.length - truoc).toBeLessThanOrEqual(0.2 * 10 * PHUT / NHIP_CO_VIEC)
  })

  it('thẻ ẩn: không hỏi lượt nào, sự kiện vẫn áp; hiện lại thì đọc ngay', async () => {
    may = [viec(9)]
    const [a] = await mo()
    an(true)
    expect(await dem(10 * PHUT)).toBe(0)
    suKien(viec(9, { trang_thai: 'xong' }))
    expect(a!.ds.at(-1)![0]!.trang_thai).toBe('xong')
    doc.mockClear()
    an(false)
    expect(doc).toHaveBeenCalledTimes(1)
    await troi(0)
    an(true)
    an(false)
    expect(doc).toHaveBeenCalledTimes(1)                                       // vừa đọc xong: không đọc lại ngay
  })

  it('nhiều thành phần: chung lượt đọc đang bay, chung luồng, chung lưới đỡ', async () => {
    const [a, b, c] = await mo(30, 100, 100)
    expect(nghe).toHaveBeenCalledTimes(1)
    expect(await dem(10 * PHUT)).toBe(10 * PHUT / DO_RANH)
    expect(doc.mock.lastCall).toEqual([5, null, 100])
    may = [viec(1)]
    suKien(may[0]!)
    for (const x of [a, b, c]) expect(x!.ds.at(-1)).toEqual(may)
    // hai nơi cần cùng lúc, cùng số việc → một lượt; nơi cần nhiều hơn lượt đang bay → thêm một lượt, không nhận bản ngắn
    for (const t of dangTheo.splice(0)) t.dung()
    expect(luong[0]!.dung).toBe(true)
    doc.mockClear()
    theo(100)
    theo(30)
    await troi(0)
    expect(doc).toHaveBeenCalledTimes(1)
    for (const t of dangTheo.splice(0)) t.dung()
    doc.mockClear()
    theo(30)
    const dai = theo(100)
    await troi(0)
    expect(doc.mock.calls.map(g => g[2])).toEqual([30, 100])
    expect(dai.ds).toHaveLength(1)
  })

  it('luồng rớt (hay chưa nối được): hỏi như cũ — rảnh 6 giây, có việc 3 giây, thẻ ẩn 15 giây; nối lại thì đọc ngay rồi thưa lại', async () => {
    await mo()
    ketNoi(false)
    expect(await dem(10 * PHUT)).toBe(10 * PHUT / NHIP_RANH)
    may = [viec(9)]
    await troi(NHIP_RANH)
    expect(await dem(10 * PHUT)).toBe(10 * PHUT / NHIP_CO_VIEC)
    an(true)
    expect(await dem(10 * PHUT)).toBe(10 * PHUT / NHIP_AN)
    an(false)
    may = []
    doc.mockClear()
    ketNoi(true)
    expect(doc).toHaveBeenCalledTimes(1)
    await troi(10)
    expect(await dem(10 * PHUT)).toBe(10 * PHUT / DO_RANH)
    for (const t of dangTheo.splice(0)) t.dung()
    theo()                                                                     // luồng không bao giờ nối: như cũ
    await troi(0)
    expect(await dem(10 * PHUT)).toBe(10 * PHUT / NHIP_RANH)
  })

  it('việc nền cap_nhat_so (xếp sau mỗi lần lưu) không đổi nhịp', async () => {
    await mo()
    may = [viec(9, { loai: 'cap_nhat_so', trang_thai: 'cho' })]
    suKien(may[0]!)
    expect(await dem(10 * PHUT)).toBe(10 * PHUT / DO_RANH)
  })

  it('thôi dùng: dừng luồng, không hỏi nữa', async () => {
    const [a, b] = await mo(30, 30)
    a!.dung()
    a!.dung()
    expect(luong[0]!.dung).toBe(false)
    b!.dung()
    expect(luong[0]!.dung).toBe(true)
    expect(await dem(10 * PHUT)).toBe(0)
  })
})

describe('áp sự kiện và đọc lại', () => {
  it('việc mới xếp hiện ngay; sự kiện địa bàn khác / không phải việc bỏ qua', async () => {
    may = [viec(9, { trang_thai: 'xong' })]
    const [a] = await mo()
    const truoc = doc.mock.calls.length
    suKien(viec(10, { trang_thai: 'cho', lan_nhan: 0 }))
    expect(a!.ds.at(-1)!.map(v => [v.id, v.trang_thai])).toEqual([[10, 'cho'], [9, 'xong']])
    const lan = a!.ds.length
    suKien(viec(11), 7)
    luong[0]!.nhan({ id: 2, loai: 'sua', doi_tuong: 'tep_dia_ban', doi_tuong_id: '5', dia_ban_id: 5, du_lieu: { viec_id: 9 } })
    expect(a!.ds).toHaveLength(lan)
    expect(doc.mock.calls.length).toBe(truoc)
  })

  it('sự kiện cũ phát lại: việc đã đóng không mở lại, lần nhận cũ không đè, việc lạ cũ hơn không thêm', () => {
    const ds = [viec(9, { trang_thai: 'xong' }), viec(8, { lan_nhan: 2, tien_do: 40 })]
    expect(gopViec(ds, viec(9, { tien_do: 20 }), 30)).toBe(ds)
    expect(gopViec(ds, viec(8, { tien_do: 90 }), 30)).toBe(ds)
    expect(gopViec(ds, viec(3), 30)).toBe(ds)
    expect(gopViec(ds, viec(8, { lan_nhan: 2, tien_do: 41 }), 30)[1]!.tien_do).toBe(41)
    expect(gopViec(ds, viec(8, { lan_nhan: 2, trang_thai: 'cho' }), 30)[1]!.trang_thai).toBe('cho')     // máy thợ xin thử lại
    expect(gopViec(ds, viec(10), 2).map(v => v.id)).toEqual([10, 9])
  })

  it('sự kiện về giữa lúc đọc không bị kết quả đọc trước nó đè', async () => {
    may = [viec(9, { tien_do: 10 })]
    const [a] = await mo()
    let tra!: (d: ViecWeb[]) => void
    doc.mockImplementationOnce(() => new Promise(r => { tra = r }))
    void a!.docLai()
    suKien(viec(9, { trang_thai: 'xong' }))
    tra([viec(9, { tien_do: 11 })])
    await troi(0)
    expect(a!.ds.at(-1)![0]!.trang_thai).toBe('xong')
  })

  it('vừa xếp / hủy việc: đọc lại SAU lượt đang bay, gom nhiều lần bấm vào một lượt', async () => {
    const [a] = await mo()
    doc.mockClear()
    const ba = [a!.docLai(), a!.docLai(), a!.docLai()]
    await troi(0)
    await Promise.all(ba)
    expect(doc).toHaveBeenCalledTimes(2)
  })

  it('đọc hỏng: báo lỗi, hỏi lại theo nhịp cũ tới khi đọc được; hết phiên rồi đọc được lại thì nghe lại luồng', async () => {
    const [a] = await mo()
    doc.mockRejectedValue(new Error('mất mạng'))
    void a!.docLai()
    await troi(0)
    expect(a!.loi).toBe(1)
    expect(await dem(PHUT)).toBe(PHUT / NHIP_RANH)
    luong[0]!.tc.ketNoi!(false)
    luong[0]!.tc.het!()
    expect(nghe).toHaveBeenCalledTimes(1)
    doc.mockImplementation(async () => [])
    await troi(NHIP_RANH)
    expect(nghe).toHaveBeenCalledTimes(2)
    ketNoi(true)
    await troi(10)
    expect(await dem(10 * PHUT)).toBe(10 * PHUT / DO_RANH)
  })
})
