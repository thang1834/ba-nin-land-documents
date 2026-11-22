import { describe, expect, it, vi } from 'vitest'
import { _datMoiTruong, CHO_NOI_LAI_MS, docKhoi, IM_TOI_DA_MS, layPhien, ngheSuKien, type SuKien } from '../src/api/trung-tam'
import { apSuKienDong, taoGiuSuKien, taoNguonTrungTam, type SuKienDong } from '../src/components/ra_soat_ocr/nguon'
import type { DongRs } from '../src/components/ra_soat_ocr/ra-soat'

const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '100' }
const khoi = (id: number, loai: string, du: unknown) => `id: ${id}\nevent: ${loai}\ndata: ${JSON.stringify(du)}\n\n`
const SUA = { doi_tuong: 'ra_soat_dong', doi_tuong_id: '7', dia_ban_id: 3, du_lieu: { phien_ocr_id: 5, bang: 'ra_soat.xlsx', id: 7, ma_dong: 'AB 1#1', dong: { id: 7, phien_ban: 2 } } }

/** Trả lời SSE: thân là luồng phát lần lượt các khúc chữ rồi đóng. */
function luong(cac_khuc: string[], status = 200) {
  const ma = new TextEncoder()
  return new Response(new ReadableStream({ start(c) { for (const k of cac_khuc) c.enqueue(ma.encode(k)); c.close() } }),
    { status, headers: { 'Content-Type': 'text/event-stream' } })
}
const cho = (dieuKien: () => boolean) => new Promise<void>((xong, hong) => {
  let lan = 0
  const t = setInterval(() => { if (dieuKien()) { clearInterval(t); xong() } else if (++lan > 200) { clearInterval(t); hong(new Error('chờ quá lâu')) } }, 5)
})

describe('luồng sự kiện của máy chủ trung tâm', () => {
  it('đọc một khối SSE: sự kiện, hết phiên, chú thích giữ kết nối, khối hỏng', () => {
    expect(docKhoi(khoi(12, 'sua', SUA).trim())).toEqual({ id: 12, loai: 'sua', ...SUA })
    expect(docKhoi('event: het_phien\ndata: {}')).toBe('het_phien')
    expect(docKhoi(': ping')).toBeNull()
    expect(docKhoi('id: 3\nevent: sua\ndata: {cụt')).toBeNull()
    expect(docKhoi('event: sua\ndata: {}')).toBeNull()                          // thiếu id: không dùng làm con trỏ được
  })

  it('nhận sự kiện bị cắt giữa hai khúc; đứt thì nối lại TỪ sự kiện cuối đã nhận; hết phiên thì báo mất kết nối và dừng', async () => {
    const goi: { url: string; h: Record<string, string> }[] = []
    const k1 = khoi(11, 'sua', SUA), k2 = khoi(12, 'them', { ...SUA, doi_tuong_id: '8' })
    const tra = [() => luong([': ping\n\n' + k1.slice(0, 20), k1.slice(20) + k2]), () => luong(['event: het_phien\ndata: {}\n\n'])]
    _datMoiTruong(async (url, init) => { goi.push({ url: String(url), h: init!.headers as Record<string, string> }); return tra[goi.length - 1]!() }, async () => PHIEN)
    const nhan: SuKien[] = [], ketNoi: boolean[] = [], ngu: number[] = []
    ngheSuKien(10, sk => nhan.push(sk), { ketNoi: c => ketNoi.push(c), ngu: async ms => { ngu.push(ms) } })
    await cho(() => ketNoi.length === 4)
    expect(nhan.map(s => [s.id, s.loai, s.doi_tuong_id])).toEqual([[11, 'sua', '7'], [12, 'them', '8']])
    expect(goi.map(g => g.url)).toEqual(['https://may-chu.example/api/v1/su-kien?tu=10', 'https://may-chu.example/api/v1/su-kien?tu=12'])
    expect(goi[0]!.h.Authorization).toBe('Bearer chuoi-phien')
    expect(ketNoi).toEqual([true, false, true, false])                          // nối · đứt · nối lại · hết phiên
    expect(ngu).toEqual([CHO_NOI_LAI_MS[0]])
    await new Promise(r => setTimeout(r, 30))
    expect(goi.length).toBe(2)                                                  // hết phiên: không nối lại nữa
  })

  it('không mở được luồng thì thử lại thưa dần; 401 thì bỏ phiên đang nhớ và dừng; bấm dừng thì thôi hẳn', async () => {
    let lan = 0, hoiApp = 0
    const ngu: number[] = []
    _datMoiTruong(async () => { lan++; if (lan <= 5) throw new TypeError('Failed to fetch'); return new Response('{}', { status: 401 }) },
      async () => { hoiApp++; return PHIEN })
    const ketNoi: boolean[] = []
    ngheSuKien(0, () => { throw new Error('không có sự kiện nào') }, { ketNoi: c => ketNoi.push(c), ngu: async ms => { ngu.push(ms) } })
    await cho(() => lan === 6 && ketNoi.length === 6)
    expect(ngu).toEqual([1000, 3000, 10_000, 30_000, 30_000])
    expect(ketNoi.every(c => !c)).toBe(true)
    await layPhien()
    expect(hoiApp).toBe(2)                                                      // 401 đã bỏ phiên đang nhớ: lần sau hỏi lại app

    let mo = 0
    _datMoiTruong(async (_u, init) => {
      mo++
      return new Response(new ReadableStream({ start(c) { init!.signal!.addEventListener('abort', () => c.error(new DOMException('dừng', 'AbortError'))) } }))
    }, async () => PHIEN)
    const dung = ngheSuKien(0, () => undefined, { ngu: async () => undefined })
    await cho(() => mo === 1)
    dung()
    await new Promise(r => setTimeout(r, 30))
    expect(mo).toBe(1)
  })
})

describe('một luồng sự kiện cho mọi nơi nghe của trang (22/11/2026)', () => {
  /** Máy chủ giả: mỗi lần mở luồng giữ lại để đẩy dần; `signal` dừng thì đọc hỏng như fetch thật. */
  function mayChu() {
    const mo: { url: string; day: (chu: string) => void; dut: () => void; dung: () => boolean }[] = []
    _datMoiTruong(async (url, init) => {
      let c!: ReadableStreamDefaultController<Uint8Array>
      const than = new ReadableStream<Uint8Array>({ start(x) { c = x } })
      const tin = init!.signal!
      tin.addEventListener('abort', () => { try { c.error(new DOMException('dừng', 'AbortError')) } catch { /* đã đóng */ } })
      mo.push({ url: String(url).split('/su-kien')[1]!, day: chu => c.enqueue(new TextEncoder().encode(chu)), dut: () => c.close(), dung: () => tin.aborted })
      return new Response(than)
    }, async () => PHIEN)
    return mo
  }
  const sk = (id: number) => khoi(id, 'sua', SUA)

  it('nơi đến sau vào chung luồng và biết luồng đang nối; nơi cuối thôi nghe thì đóng luồng', async () => {
    const mo = mayChu()
    const a: number[] = [], b: number[] = [], noiB: boolean[] = []
    const dungA = ngheSuKien(10, x => a.push(x.id))
    await cho(() => mo.length === 1)
    mo[0]!.day(sk(11))
    await cho(() => a.length === 1)
    const dungB = ngheSuKien(12, x => b.push(x.id), { ketNoi: c => noiB.push(c) })       // dữ liệu của B đã gồm sự kiện 12
    await cho(() => noiB.length === 1)
    mo[0]!.day(sk(12) + sk(13))
    await cho(() => b.length === 1)
    expect([a, b, noiB, mo.length]).toEqual([[11, 12, 13], [13], [true], 1])
    dungA()
    expect(mo[0]!.dung()).toBe(false)
    dungB()
    expect(mo[0]!.dung()).toBe(true)
  })

  it('cần từ trước con trỏ của luồng → mở lại luồng từ đó, nơi cũ không nhận lặp; nơi nghe từ lúc nối (tu null) không gửi ?tu', async () => {
    const mo = mayChu()
    const a: number[] = [], b: number[] = [], noiA: boolean[] = []
    const dungA = ngheSuKien(null, x => a.push(x.id), { ketNoi: c => noiA.push(c) })
    await cho(() => noiA.length === 1)
    mo[0]!.day(sk(20))
    await cho(() => a.length === 1)
    const dungB = ngheSuKien(18, x => b.push(x.id))
    await cho(() => mo.length === 2 && noiA.length === 2)
    expect(mo[0]!.dung()).toBe(true)
    mo[1]!.day(sk(19) + sk(20) + sk(21))
    await cho(() => b.length === 3)
    expect([mo.map(m => m.url), a, b, noiA]).toEqual([['', '?tu=18'], [20, 21], [19, 20, 21], [true, true]])
    mo[1]!.dut()                                                                // đứt: nối lại từ sự kiện cuối
    await cho(() => noiA.length === 3)
    expect(noiA.at(-1)).toBe(false)
    const c: boolean[] = []
    const dungC = ngheSuKien(21, () => undefined, { ketNoi: x => c.push(x) })   // đang chờ nối lại: nơi mới mở ngay, không chờ theo
    await cho(() => mo.length === 3 && c.length === 1)
    expect([mo[2]!.url, c]).toEqual(['?tu=21', [true]])
    for (const d of [dungA, dungB, dungC]) d()
  })

  it('một nơi nghe ném lỗi không làm đứt luồng hay mất sự kiện của nơi khác; hết phiên báo `het` cho mọi nơi', async () => {
    const mo = mayChu()
    const loi = vi.spyOn(console, 'error').mockImplementation(() => undefined)
    const b: number[] = []
    let het = 0
    ngheSuKien(1, () => { throw new Error('hỏng') }, { het: () => { het++ } })
    ngheSuKien(1, x => b.push(x.id), { het: () => { het++ } })
    await cho(() => mo.length === 1)
    mo[0]!.day(sk(2) + sk(3) + 'event: het_phien\ndata: {}\n\n')
    await cho(() => het === 2)
    expect([b, mo.length]).toEqual([[2, 3], 1])
    loi.mockRestore()
  })

  it('luồng im quá 45 giây (không có cả `: ping`) coi như đứt và nối lại từ chỗ cũ; có ping thì giữ', async () => {
    vi.useFakeTimers()
    try {
      const mo = mayChu()
      const noi: boolean[] = []
      const dung = ngheSuKien(5, () => undefined, { ketNoi: c => noi.push(c), ngu: async () => undefined })
      await vi.advanceTimersByTimeAsync(0)
      for (let i = 0; i < 6; i++) {
        await vi.advanceTimersByTimeAsync(15_000)
        mo[0]!.day(': ping\n\n')
      }
      await vi.advanceTimersByTimeAsync(IM_TOI_DA_MS - 1000)
      expect([mo.length, noi]).toEqual([1, [true]])
      await vi.advanceTimersByTimeAsync(2000)
      expect([mo.map(m => m.url), noi]).toEqual([['?tu=5', '?tu=5'], [true, false, true]])
      dung()
    } finally { vi.useRealTimers() }
  })
})

describe('áp sự kiện vào bảng rà soát đang hiện', () => {
  const dong = (id: number, pb: number, ten = ''): DongRs => ({ _id: `AB ${id}#1`, _ma_ho_so: `AB ${id}`, _trang_thai: 'Chưa kiểm', _ghi_chu_kiem: '',
    _phan_loai: 'Đủ', _issues: [], _yellow: [], muc: '', la_dong_don: false, ly_do_khong_xoa: '', id, phien_ban: pb, H: ten })
  const sk = (loai: string, id: number, d?: DongRs): SuKienDong => ({ loai, phien_id: 5, bang: 'ra_soat.xlsx', id, dong: d })

  it('sửa: thay tại chỗ khi bản mới hơn; bản bằng / cũ hơn (lần lưu của chính mình đã đọc lại, sự kiện đến trễ) thì bỏ qua', () => {
    const rows = [dong(1, 1), dong(2, 3, 'cũ')]
    expect(apSuKienDong(rows, sk('sua', 2, dong(2, 4, 'mới')))).toBe('thay')
    expect([rows[1]!.H, rows[1]!.phien_ban]).toEqual(['mới', 4])
    expect(apSuKienDong(rows, sk('sua', 2, dong(2, 4, 'lặp')))).toBeNull()
    expect(apSuKienDong(rows, sk('sua', 2, dong(2, 2, 'trễ')))).toBeNull()
    expect(rows[1]!.H).toBe('mới')
    expect(apSuKienDong(rows, sk('sua', 9, dong(9, 1)))).toBe('doc_lai')        // dòng chưa có trong bảng đang hiện
    expect(apSuKienDong(rows, sk('sua', 1))).toBe('doc_lai')                    // sự kiện không kèm bản mới
  })

  it('thêm / xóa: đọc lại bảng, trừ khi bảng đang hiện đã đúng (chính mình vừa thêm / xóa rồi đọc lại)', () => {
    const rows = [dong(1, 1), dong(2, 1)]
    expect(apSuKienDong(rows, sk('them', 3, dong(3, 1)))).toBe('doc_lai')
    expect(apSuKienDong(rows, sk('them', 2, dong(2, 1)))).toBeNull()
    expect(apSuKienDong(rows, sk('xoa', 2))).toBe('doc_lai')
    expect(apSuKienDong(rows, sk('xoa', 7))).toBeNull()
    expect(apSuKienDong(rows, sk('khac', 1))).toBeNull()
    expect(rows.length).toBe(2)
  })

  it('nguồn máy chủ trung tâm chỉ chuyển sự kiện của dòng rà soát, kèm id phiên và tên bảng', async () => {
    const khac = { doi_tuong: 'viec', doi_tuong_id: '4', dia_ban_id: 3, du_lieu: { id: 4 } }
    _datMoiTruong(async () => luong([khoi(20, 'them', khac) + khoi(21, 'sua', SUA) + 'event: het_phien\ndata: {}\n\n']), async () => PHIEN)
    const nhan: SuKienDong[] = []
    let het = false
    taoNguonTrungTam(() => 3).nghe!(19, s => nhan.push(s), c => { het = het || !c })
    await cho(() => het)
    expect(nhan).toEqual([{ loai: 'sua', phien_id: 5, bang: 'ra_soat.xlsx', id: 7, dong: { id: 7, phien_ban: 2 } }])
  })

  it('việc ghi sổ theo dõi nền của một phiên đổi trạng thái → báo id phiên để trang hỏi lại câu; việc loại khác thì không', async () => {
    const viec = (id: number, loai: string, phien: number) => ({ doi_tuong: 'viec', doi_tuong_id: String(id), dia_ban_id: 3, du_lieu: { id, loai, phien_ocr_id: phien } })
    const goi: string[] = []
    _datMoiTruong(async url => {
      goi.push(String(url))
      return String(url).includes('/so-nen') ? new Response(JSON.stringify({ cau: 'Sổ theo dõi: đang ghi…' }), { headers: { 'Content-Type': 'application/json' } })
        : luong([khoi(30, 'them', viec(4, 'bao_cao', 5)) + khoi(31, 'sua', viec(6, 'cap_nhat_so', 5)) + 'event: het_phien\ndata: {}\n\n'])
    }, async () => PHIEN)
    const doi: number[] = []
    let het = false
    const nguon = taoNguonTrungTam(() => 3)
    nguon.nghe!(29, () => undefined, c => { het = het || !c }, id => doi.push(id))
    await cho(() => het)
    expect(doi).toEqual([5])
    expect(await nguon.soNen!({ phien_id: 5, bang: 'ra_soat.xlsx' } as never)).toBe('Sổ theo dõi: đang ghi…')
    expect(goi.at(-1)).toBe('https://may-chu.example/api/v1/phien-ocr/5/so-nen?bang=ra_soat.xlsx')
  })
})

describe('giữ sự kiện của dòng chính mình đang ghi (taoGiuSuKien)', () => {
  const sk = (id: number): SuKienDong => ({ loai: 'sua', phien_id: 5, bang: 'ra_soat.xlsx', id })

  it('Lưu cả hồ sơ: sự kiện dòng #1 về trễ lúc đang gửi #2 vẫn giữ tới khi cả lô xong (21/11/2026: trước bị báo "người khác sửa")', async () => {
    const da: number[] = []
    const giu = taoGiuSuKien(s => da.push(s.id))
    await giu.trong([1, 2], async () => {
      await giu.trong([1], async () => { /* gửi dòng 1 */ })
      await giu.trong([2], async () => {
        giu.nhan(sk(1))                                      // sự kiện của chính lần lưu dòng 1, về trễ
        giu.nhan(sk(9))                                      // dòng khác: qua thẳng
      })
      giu.nhan(sk(2))
      expect(da).toEqual([9])                                // chưa đọc lại bảng xong → chưa xét sự kiện của mình
    })
    expect(da).toEqual([9, 1, 2])
    giu.nhan(sk(1))                                          // hết lô: qua thẳng
    expect(da).toEqual([9, 1, 2, 1])
  })

  it('việc ghi lỗi vẫn thả sự kiện đã giữ; bo() bỏ sự kiện đang giữ', async () => {
    const da: number[] = []
    const giu = taoGiuSuKien(s => da.push(s.id))
    await expect(giu.trong([3], async () => { giu.nhan(sk(3)); throw new Error('409') })).rejects.toThrow('409')
    expect(da).toEqual([3])
    await giu.trong([4], async () => { giu.nhan(sk(4)); giu.bo() })
    expect(da).toEqual([3])
  })
})
