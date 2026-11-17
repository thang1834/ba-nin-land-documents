// Bảng Đối chiếu chủ của trang Nhập đơn (14/11/2026): thửa chọn hai tên khác nhau, dòng áp một lần, nhãn ngày, câu toast sau khi lưu.
// 17/11/2026: nguồn của hộp (doi-chieu-nguon.ts) — máy này hay máy chủ trung tâm theo id địa bàn, cùng khuôn trả lời.
import { describe, expect, it } from 'vitest'
import { _datFetch } from '../src/api/client'
import { _datMoiTruong, layPhien } from '../src/api/trung-tam'
import { cauLechChu, dongApMotLan, nhanNgay, thuaTrungTen, type DongLech } from '../src/components/nhap_don/doi-chieu'
import { CAU_GHI_MAY, CAU_GHI_TT, nguonDoiChieu } from '../src/components/nhap_don/doi-chieu-nguon'

const dong = (id: string, ma: string, ten: string, kieu: DongLech['kieu'] = 'khac_nguoi'): DongLech => ({
  id, ma_thua: ma, to: ma.split('_')[0]!, thua: ma.split('_')[1]!, sheet: 'Đất khác', tdp: 'A', chu_hien: 'X', ten_don: ten, kieu,
  nhan_kieu: '', don_id: id, ma_don: 'M', thon: 'T', ngay: '2026-11-14', ten_khac: [],
})

describe('đối chiếu chủ', () => {
  const ds = [dong('a', '9_8', 'Lê Văn Q', 'nhieu_don'), dong('b', '9_8', 'Hoàng Văn R', 'nhieu_don'), dong('c', '9_6', 'Nguyễn Văn A', 'khac_cach_viet'),
    dong('d', '9_7', 'lê văn q'), dong('e', '9_7', 'Lê Văn Q')]
  it('thửa đang chọn hai tên khác nhau', () => {
    expect(thuaTrungTen(ds, ['a', 'b', 'c'])).toEqual(['9_8'])
    expect(thuaTrungTen(ds, ['a', 'c', 'd', 'e'])).toEqual([])          // cùng tên khác hoa / thường: không tính
    expect(thuaTrungTen(ds, [])).toEqual([])
  })
  it('dòng áp một lần: mọi kiểu trừ nhiều đơn cùng thửa (Thông tin chủ = người đang sử dụng, 14/11/2026)', () => {
    expect(dongApMotLan(ds)).toEqual(['c', 'd', 'e'])
    expect(thuaTrungTen(ds, dongApMotLan(ds))).toEqual([])             // áp một lần không bao giờ chọn hai tên cho một thửa
  })
  it('nhãn ngày và câu toast', () => {
    expect(nhanNgay('2026-11-09')).toBe('09.11.26')
    expect(nhanNgay('')).toBe('')
    expect(cauLechChu(2)).toBe('2 thửa khác tên với danh sách phân loại — xem bảng Đối chiếu chủ (nút ở cột Theo ngày)')
    expect(cauLechChu(0)).toBe('')
  })
})

function json(than: unknown) {
  return new Response(JSON.stringify(than), { status: 200, headers: { 'Content-Type': 'application/json' } })
}

describe('nguồn của hộp Đối chiếu chủ', () => {
  it('máy này: máy chủ giao diện; có id địa bàn: máy chủ trung tâm, ghi kèm Idempotency-Key', async () => {
    const may: string[] = []
    _datFetch(async (url, tc) => { may.push(`${tc?.method ?? 'GET'} ${String(url).replace(location.origin, '')}`); return json({}) })
    const m = nguonDoiChieu(null)
    await m.bang()
    await m.dungTenDon(['a'])
    await m.giuNguyen(['b'])
    expect(may).toEqual(['GET /api/nhap-don/doi-chieu-chu', 'POST /api/nhap-don/doi-chieu-chu/dung-ten-don', 'POST /api/nhap-don/doi-chieu-chu/giu-nguyen'])
    expect(m.cauGhi).toBe(CAU_GHI_MAY)

    const tt: { goi: string; than: string; khoa: boolean }[] = []
    _datMoiTruong(async (url, tc) => {
      const h = new Headers(tc?.headers)
      tt.push({ goi: `${tc?.method ?? 'GET'} ${String(url).replace('https://tt.test', '')}`, than: String(tc?.body ?? ''), khoa: h.has('Idempotency-Key') })
      return json({ dong: [], dem: {}, da_giu: 0, kieu: {} })
    }, async () => ({ may_chu: 'https://tt.test', phien: 'p-dc', ban: '' }))
    await layPhien(true)
    const t = nguonDoiChieu(7)
    await t.bang()
    await t.dungTenDon(['x|1', 'y|2'])
    await t.giuNguyen(['z|3'])
    expect(tt.map(g => g.goi)).toEqual(['GET /api/v1/dia-ban/7/nhap-don/doi-chieu-chu', 'POST /api/v1/dia-ban/7/nhap-don/doi-chieu-chu/dung-ten-don',
      'POST /api/v1/dia-ban/7/nhap-don/doi-chieu-chu/giu-nguyen'])
    expect(JSON.parse(tt[1]!.than)).toEqual({ ids: ['x|1', 'y|2'] })
    expect(tt.map(g => g.khoa)).toEqual([false, true, true])
    expect(t.cauGhi).toBe(CAU_GHI_TT)
  })
})
