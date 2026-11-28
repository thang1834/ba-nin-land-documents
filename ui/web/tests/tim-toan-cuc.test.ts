// Tìm toàn cục trong bảng lệnh Ctrl K (components/chung/tim-toan-cuc.ts, 28/11/2026 — kế hoạch cải thiện CN-2): giãn gõ, lượt mới hủy
// lượt cũ, không gọi khi chưa có địa bàn / chưa đủ 2 ký tự, nhóm kết quả theo trang có trong bản này, tham số mở thẳng đúng mục, 0 kết quả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { LoiApi } from '../src/api/client'
import type { Trang } from '../src/api/trang-thai'
import { bieuTuong } from '../src/bieu-tuong'
import { GIAN_GO_MS, type KetQuaTim, nhomKetQua, queryMo, taoBoTim } from '../src/components/chung/tim-toan-cuc'

const trang = (ma: string, tieu_de: string, duong_dan: string, bieu_tuong: string): Trang =>
  ({ ma, tieu_de, nhom: 'x', bieu_tuong, duong_dan, mac_dinh: false, can_dia_ban: true })
const DS_TRANG = [trang('tiep_nhan', 'Tiếp nhận hồ sơ', '/tiep_nhan', 'photo_camera'), trang('nhap_don', 'Nhập đơn đăng ký', '/nhap_don', 'edit_document'),
  trang('ra_soat_ocr', 'Rà soát OCR', '/ra_soat_ocr', 'fact_check'), trang('so_theo_doi', 'Sổ theo dõi', '/so_theo_doi', 'menu_book')]
const KQ: KetQuaTim = { kieu: 'ma', nhom: [
  { ma: 'tiep_nhan', ds: [{ id: 7, ngay: '2026-11-20', nhan: 'CS 300012', phu: '20/11/2026 · Thôn Một · Chờ chuyển' }], con_nua: true },
  { ma: 'nhap_don', ds: [{ id: 9, nhan: 'Nguyễn Văn Đức', phu: 'CS 300012 · Thôn Một' }], con_nua: false },
  { ma: 'ra_soat_ocr', ds: [{ phien: 'ocr_thon_mot', bang: 'ra_soat.xlsx', dong: 'CS 300012#1', nhan: 'Nguyễn Văn Đức', phu: 'CS 300012' }], con_nua: false },
  { ma: 'so_theo_doi', ds: [{ tab: 'THEO DÕI', ma_to_thua: '12_45', nhan: 'Tờ 12 thửa 45', phu: 'Nguyễn Văn Đức · Thửa phân loại' }], con_nua: false },
] }
const RONG: KetQuaTim = { kieu: 'ten', nhom: ['tiep_nhan', 'nhap_don', 'ra_soat_ocr', 'so_theo_doi'].map(ma => ({ ma, ds: [], con_nua: false })) }

describe('nhomKetQua / queryMo — nhóm của bảng lệnh và chỗ mở', () => {
  it('mỗi trang một nhóm, đúng thứ tự; mỗi dòng mở đúng trang kèm tham số của mục; nhóm còn nữa ghi rõ; không lọc lại bằng fuse', () => {
    const g = nhomKetQua(KQ, DS_TRANG)
    expect(g.map(x => [x.id, x.label, x.ignoreFilter])).toEqual([['_tim_tiep_nhan', 'Tiếp nhận hồ sơ — còn nữa, gõ thêm', true],
      ['_tim_nhap_don', 'Nhập đơn đăng ký', true], ['_tim_ra_soat_ocr', 'Rà soát OCR', true], ['_tim_so_theo_doi', 'Sổ theo dõi', true]])
    expect(g.map(x => x.items[0]!.to)).toEqual([
      { path: '/tiep_nhan', query: { ngay: '2026-11-20', mo: '7' } },
      { path: '/nhap_don', query: { mo: '9' } },
      { path: '/ra_soat_ocr', query: { phien: 'ocr_thon_mot', bang: 'ra_soat.xlsx', dong: 'CS 300012#1' } },
      { path: '/so_theo_doi', query: { sheet: 'THEO DÕI', tim: '12_45' } }])
    expect(g[0]!.items[0]).toMatchObject({ label: 'CS 300012', suffix: '20/11/2026 · Thôn Một · Chờ chuyển', icon: bieuTuong('photo_camera') })
  })
  it('0 kết quả, chưa có kết quả: không thêm nhóm nào (bảng lệnh như cũ); trang không có trong bản này: bỏ nhóm của nó', () => {
    expect(nhomKetQua(RONG, DS_TRANG)).toEqual([])
    expect(nhomKetQua(null, DS_TRANG)).toEqual([])
    expect(nhomKetQua(KQ, DS_TRANG.filter(t => t.ma !== 'ra_soat_ocr')).map(x => x.id)).not.toContain('_tim_ra_soat_ocr')
  })
  it('lỗi: một dòng câu lỗi không bấm được', () => {
    expect(nhomKetQua(KQ, DS_TRANG, 'Mất kết nối')).toEqual([{ id: '_tim_loi', label: 'Hồ sơ', items: [{ label: 'Mất kết nối', disabled: true }], ignoreFilter: true }])
  })
  it('thiếu khóa để mở: bỏ dòng', () => {
    expect(queryMo('tiep_nhan', { nhan: 'x', phu: '', id: 1 })).toBeNull()
    expect(queryMo('trang_la', { nhan: 'x', phu: '', id: 1 })).toBeNull()
  })
})

describe('taoBoTim — giãn gõ, hủy lượt cũ', () => {
  beforeEach(() => { vi.useFakeTimers() })
  afterEach(() => { vi.useRealTimers() })

  it('gõ liền nhiều chữ: chỉ gọi một lần sau GIAN_GO_MS với chữ cuối (gộp khoảng trắng)', async () => {
    const goi = vi.fn(async () => KQ)
    const bo = taoBoTim(goi)
    bo.dat(3, 'cs')
    bo.dat(3, 'cs 3')
    bo.dat(3, ' cs   300 ')
    expect(bo.tt.dang).toBe(true)
    await vi.advanceTimersByTimeAsync(GIAN_GO_MS - 1)
    expect(goi).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)
    expect(goi).toHaveBeenCalledTimes(1)
    expect(goi.mock.calls[0]!.slice(0, 2)).toEqual([3, 'cs 300'])
    await vi.runAllTimersAsync()
    expect([bo.tt.dang, bo.tt.ketQua, bo.tt.chu]).toEqual([false, KQ, 'cs 300'])
  })
  it('lượt mới hủy lượt đang bay: kết quả về muộn của lượt cũ bị bỏ', async () => {
    let tra: ((k: KetQuaTim) => void) | undefined
    const tin: AbortSignal[] = []
    const goi = vi.fn((_id: number, q: string, huy: AbortSignal) => {
      tin.push(huy)
      return q === 'cu' ? new Promise<KetQuaTim>(ok => { tra = ok }) : Promise.resolve(RONG)
    })
    const bo = taoBoTim(goi)
    bo.dat(3, 'cu')
    await vi.advanceTimersByTimeAsync(GIAN_GO_MS)
    bo.dat(3, 'moi')
    expect(tin[0]!.aborted).toBe(true)
    await vi.advanceTimersByTimeAsync(GIAN_GO_MS)
    tra!(KQ)                                                           // lượt cũ về sau lượt mới
    await vi.runAllTimersAsync()
    expect([bo.tt.ketQua, bo.tt.chu, bo.tt.dang]).toEqual([RONG, 'moi', false])
  })
  it('chưa chọn địa bàn, dưới 2 ký tự, đóng bảng: không gọi máy chủ; kết quả cũ bị bỏ', async () => {
    const goi = vi.fn(async () => KQ)
    const bo = taoBoTim(goi)
    bo.dat(null, 'cs 300012')
    bo.dat(3, 'c')
    bo.dat(3, '   ')
    await vi.runAllTimersAsync()
    expect(goi).not.toHaveBeenCalled()
    expect(bo.tt.dang).toBe(false)
    bo.dat(3, 'cs')
    await vi.runAllTimersAsync()
    expect(bo.tt.ketQua).toEqual(KQ)
    bo.dat(3, 'c')                                                     // xóa bớt còn 1 ký tự
    expect([bo.tt.ketQua, bo.tt.dang]).toEqual([null, false])
    bo.dat(3, 'cs 3')
    bo.dung()                                                          // đóng bảng giữa lúc giãn gõ
    await vi.runAllTimersAsync()
    expect(goi).toHaveBeenCalledTimes(1)
  })
  it('máy chủ báo lỗi: câu của máy chủ, hết đang tìm', async () => {
    const bo = taoBoTim(async () => { throw new LoiApi(403, 'khong_du_quyen', 'Bạn không có quyền xem ở địa bàn này.') })
    bo.dat(3, 'ab')
    await vi.runAllTimersAsync()
    expect([bo.tt.loi, bo.tt.dang, bo.tt.ketQua]).toEqual(['Bạn không có quyền xem ở địa bàn này.', false, null])
  })
})
