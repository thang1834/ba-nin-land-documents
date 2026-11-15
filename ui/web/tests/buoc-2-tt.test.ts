import { describe, expect, it } from 'vitest'
import { LoiApi } from '../src/api/client'
import { _datMoiTruong } from '../src/api/trung-tam'
import type { ViecTt } from '../src/components/ra_soat_ocr/bao-cao-tt'
import { cauKetQua, cauViecBuoc2, cauXungDot, dongXungDot, ketQuaBuoc2, phienCuaViec, xemBuoc2, xepBuoc2,
  type KetQuaBuoc2 } from '../src/components/so_theo_doi/buoc-2-tt'
import { apSuKienDong, taoNguonTrungTam, type SuKienSo, type TrangSo } from '../src/components/so_theo_doi/nguon'

const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '100' }
const json = (than: unknown, status = 200) => new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
const viec = (trang_thai: ViecTt['trang_thai'], them: Record<string, unknown> = {}) =>
  ({ id: 9, loai: 'buoc_2', phien_ocr_id: null, trang_thai, loi: null, thong_bao: null, ket_qua: null, tham_so: { dot: 'p1' }, ...them }) as ViecTt
const kq = (so: Partial<KetQuaBuoc2['so_theo_doi']> = {}, xd: Partial<KetQuaBuoc2['xung_dot']> = {}): KetQuaBuoc2 => ({
  so_theo_doi: { sua: 0, them: 0, giu_cua_nguoi_khac: 0, so_moi: false, ...so },
  xung_dot: { tong: 0, khong_con_trong_nguon: 0, cot: ['Mã tờ-thửa', 'Cột', 'Giá trị đang theo dõi', 'Giá trị nguồn mới', 'Ghi chú'], dong: [], ...xd },
})

interface Goi { duong: string; method: string; than: unknown }
function datFetch(tra: (duong: string, method: string) => Response) {
  const goi: Goi[] = []
  _datMoiTruong(async (url, init) => {
    const g = { duong: String(url).replace(PHIEN.may_chu, ''), method: init?.method ?? 'GET', than: init?.body ? JSON.parse(String(init.body)) : undefined }
    goi.push(g)
    return tra(g.duong, g.method)
  }, async () => PHIEN)
  return goi
}

describe('Bước 2 trên máy chủ trung tâm', () => {
  it('đọc phiên + việc gần nhất; xếp việc cho một phiên; địa bàn đang có việc Bước 2 thì theo việc đó thay vì báo lỗi', async () => {
    let goi = datFetch(() => json({ phien: [{ ma: 'p1', sua_luc: '2026-11-16T01:00:00+00:00' }], viec: null }))
    expect((await xemBuoc2(3)).phien[0]!.ma).toBe('p1')
    expect(goi[0]).toEqual({ duong: '/api/v1/dia-ban/3/buoc-2', method: 'GET', than: undefined })
    goi = datFetch(() => json(viec('cho'), 201))
    expect((await xepBuoc2(3, 'p1')).trang_thai).toBe('cho')
    expect(goi[0]).toEqual({ duong: '/api/v1/dia-ban/3/buoc-2', method: 'POST', than: { dot: 'p1' } })
    datFetch(() => json({ loi: 'Việc này đang chờ hoặc đang chạy rồi', ma: 'da_co', hien_tai: viec('dang_lam', { id: 4 }) }, 409))
    expect((await xepBuoc2(3, 'p2')).id).toBe(4)
    datFetch(() => json({ loi: 'Phiên p9 chưa có danh sách phân loại trên máy chủ — chạy Bước 1 phân loại trước.', ma: 'chua_co_tep' }, 422))
    const e = await xepBuoc2(3, 'p9').catch(x => x) as LoiApi
    expect([e.status, e.ma]).toEqual([422, 'chua_co_tep'])
  })

  it('câu trạng thái và câu kết quả: thêm thửa, tạo sổ mới, chỉ điền ô, không thêm gì', () => {
    expect([cauViecBuoc2(viec('cho')), cauViecBuoc2(viec('dang_lam')), phienCuaViec(viec('cho'))]).toEqual([
      'Đang chờ máy chủ nhận việc…', 'Máy chủ đang chạy Bước 2…', 'p1'])
    expect(cauKetQua(kq({ them: 1739, sua: 12 }))).toBe('Đã thêm 1.739 thửa mới vào sổ; điền ô xã / tờ-thửa 3 cấp còn trống ở 12 dòng.')
    expect(cauKetQua(kq({ them: 2, so_moi: true }))).toBe('Đã tạo sổ với 2 thửa.')
    expect(cauKetQua(kq({ sua: 3 }))).toBe('Đã điền ô xã / tờ-thửa 3 cấp còn trống ở 3 dòng.')
    expect(cauKetQua(kq())).toBe('Sổ đã có đủ thửa của phiên này — không thêm gì.')
  })

  it('kết quả chỉ lấy từ việc đã xong; "Xung đột nguồn" thành câu + dòng cho bảng', () => {
    const k = kq({ them: 1 }, { tong: 315, khong_con_trong_nguon: 15, dong: [['47_5', 'Diện tích', '100', '120', 'Nguồn thay đổi; không tự ghi đè']] })
    expect(ketQuaBuoc2(viec('xong', { ket_qua: k }))).toEqual(k)
    expect([ketQuaBuoc2(viec('loi', { ket_qua: { nhat_ky: 'x' } })), ketQuaBuoc2(viec('dang_lam')), ketQuaBuoc2(null)]).toEqual([null, null, null])
    expect(cauXungDot(k)).toBe('Xung đột nguồn: 300 ô nguồn khác sổ (sổ không tự ghi đè); 15 thửa của sổ không có trong phiên này. Bảng dưới hiện 1 dòng đầu.')
    expect(cauXungDot(kq({}, { tong: 1, khong_con_trong_nguon: 1, dong: [['7_8', '(dòng)', '', '', 'x']] }))).toBe('Xung đột nguồn: 1 thửa của sổ không có trong phiên này.')
    expect(cauXungDot(kq())).toBe('')
    expect(dongXungDot(k)).toEqual([{ id: 0, c0: '47_5', c1: 'Diện tích', c2: '100', c3: '120', c4: 'Nguồn thay đổi; không tự ghi đè' }])
  })
})

describe('trang Sổ theo dõi tự cập nhật theo sự kiện của máy chủ trung tâm', () => {
  const trang = (): TrangSo => ({ sheet: 'THEO DÕI', dong: [{ id: 7, phien_ban: 1, STT: '501', 'Mã tờ-thửa': '12_34', 'Ghi chú': '', _mo: null },
    { id: 8, phien_ban: 3, STT: '502', 'Mã tờ-thửa': '12_35', 'Ghi chú': 'cũ', _mo: null }] }) as unknown as TrangSo

  it('dòng người khác vừa sửa thay tại chỗ; dòng ngoài trang, sheet khác, bản không mới hơn thì bỏ qua', () => {
    const t = trang()
    expect(apSuKienDong(t, { kieu: 'dong', tab: 'THEO DÕI', dong: { id: 7, phien_ban: 2, STT: '1', 'Mã tờ-thửa': '12_34', 'Ghi chú': 'người khác gõ' } })).toBe(true)
    expect(t.dong[0]).toEqual({ id: 7, phien_ban: 2, STT: '501', 'Mã tờ-thửa': '12_34', 'Ghi chú': 'người khác gõ', _mo: null })
    expect(apSuKienDong(t, { kieu: 'dong', tab: 'THEO DÕI', dong: { id: 8, phien_ban: 3, 'Ghi chú': 'bản mình vừa lưu' } })).toBe(false)
    expect(apSuKienDong(t, { kieu: 'dong', tab: 'HỒ SƠ OCR', dong: { id: 7, phien_ban: 9 } })).toBe(false)
    expect(apSuKienDong(t, { kieu: 'dong', tab: 'THEO DÕI', dong: { id: 99, phien_ban: 9 } })).toBe(false)
    expect(t.dong[1]!['Ghi chú']).toBe('cũ')
  })

  it('nghe: chỉ sự kiện của địa bàn đang xem — sửa một dòng thành "dong", sổ đổi cả loạt thành "so"', async () => {
    const khoi = (id: number, loai: string, du: unknown) => `id: ${id}\nevent: ${loai}\ndata: ${JSON.stringify(du)}\n\n`
    const ma = new TextEncoder()
    const than = [
      khoi(11, 'sua', { doi_tuong: 'theo_doi_thua', doi_tuong_id: '7', dia_ban_id: 3, du_lieu: { tab: 'THEO DÕI', dong: { id: 7, phien_ban: 2 } } }),
      khoi(12, 'sua', { doi_tuong: 'theo_doi_thua', doi_tuong_id: '9', dia_ban_id: 4, du_lieu: { tab: 'THEO DÕI', dong: { id: 9, phien_ban: 2 } } }),
      khoi(13, 'sua', { doi_tuong: 'theo_doi', doi_tuong_id: '3', dia_ban_id: 3, du_lieu: { them: 2, buoc_2: 'p1' } }),
      khoi(14, 'sua', { doi_tuong: 'viec', doi_tuong_id: '5', dia_ban_id: 3, du_lieu: {} }),
      'event: het_phien\ndata: {}\n\n']
    const goi: string[] = []
    _datMoiTruong(async url => {
      goi.push(String(url))
      return new Response(new ReadableStream({ start(c) { for (const k of than) c.enqueue(ma.encode(k)); c.close() } }), { headers: { 'Content-Type': 'text/event-stream' } })
    }, async () => PHIEN)
    const nhan: SuKienSo[] = [], ketNoi: boolean[] = []
    taoNguonTrungTam(() => 3).nghe!(10, sk => nhan.push(sk), c => ketNoi.push(c))
    await new Promise<void>((xong, hong) => {
      let lan = 0
      const t = setInterval(() => { if (ketNoi.length === 2) { clearInterval(t); xong() } else if (++lan > 200) { clearInterval(t); hong(new Error('chờ quá lâu')) } }, 5)
    })
    expect(goi).toEqual(['https://may-chu.example/api/v1/su-kien?tu=10'])
    expect(nhan).toEqual([{ kieu: 'dong', tab: 'THEO DÕI', dong: { id: 7, phien_ban: 2 } }, { kieu: 'so' }])
  })
})
