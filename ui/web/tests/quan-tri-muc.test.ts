// Logic thuần của giao diện quản trị địa bàn (13/11/2026): mục theo tham số đường dẫn, gom địa bàn theo tỉnh, việc khai báo còn thiếu,
// và bảng Tờ bản đồ (đếm, lọc, thêm tờ, thân gửi) — máy chủ kiểm và ghi (tests/api/test_api_quan_tri_dia_ban.py).
import { describe, expect, it } from 'vitest'
import { MUC, mucTu, nhomTinh, soThieu, tong, viecKhai, type DiaBan } from '../src/components/quan_tri_dia_ban/quan-tri'
import { demTo, docDayTo, locTo, thanGuiTo, themTo, type DongTo } from '../src/components/quan_tri_dia_ban/to-ban-do'
import { BIEU_TUONG } from '../src/bieu-tuong'

const db = (ma: string, them: Partial<DiaBan> = {}): DiaBan => ({
  ma, tinh: ma.split('/')[0]!, ten_tinh: 'Bắc Ninh', ten_xa: ma.split('/')[1]!, cap_tinh: '', cap_xa: '', so_thon: 0, so_to: 0, so_ho_so: 0,
  so_phien: 0, ma_xa: '', da_lam: '', quy_doi_to: false, dia_chi_2_cap: false, tren_may: true, ...them })

describe('mục của thanh bên quản trị', () => {
  it('tham số muc lạ / thiếu → Tổng quan; mọi mục có biểu tượng đã đóng gói', () => {
    expect(mucTu('to')).toBe('to')
    expect(mucTu(undefined)).toBe('tong_quan')
    expect(mucTu(['xa'])).toBe('tong_quan')
    expect(mucTu('khong_co')).toBe('tong_quan')
    expect(MUC.map(m => m.ma)).toEqual(['tong_quan', 'tinh', 'xa', 'thon', 'to'])
    expect(MUC.every(m => m.bieu_tuong in BIEU_TUONG)).toBe(true)
  })
})

describe('gom theo tỉnh / thành phố', () => {
  const ds = [
    db('bac_ninh/cam_ly', { cap_tinh: 'Thành phố', so_thon: 9, so_to: 250, so_ho_so: 2460, so_phien: 10 }),
    db('ha_noi/dong_anh', { ten_tinh: 'Hà Nội', so_thon: 2 }),
    db('bac_ninh/viet_yen', { ten_tinh: 'Bac Ninh', cap_tinh: 'Thành phố', so_thon: 3, so_to: 5, so_ho_so: 40, so_phien: 1 }),
  ]

  it('giữ thứ tự gặp, cộng số liệu các xã, báo tên tỉnh ghi lệch giữa các xã', () => {
    const t = nhomTinh(ds)
    expect(t.map(x => [x.ma, x.ten, x.cap, x.xa.length])).toEqual([['bac_ninh', 'Bắc Ninh', 'Thành phố', 2], ['ha_noi', 'Hà Nội', '', 1]])
    expect(t[0]).toMatchObject({ so_thon: 12, so_to: 255, so_ho_so: 2500, so_phien: 11, ten_khac: ['Bac Ninh'] })
    expect(t[1]!.ten_khac).toEqual([])
    expect(nhomTinh([db('a/x'), db('a/y', { cap_tinh: 'Tỉnh' })])[0]!.cap).toBe('Tỉnh')      // cấp theo xã đầu tiên có giá trị
    expect(tong(ds)).toEqual({ tinh: 2, xa: 3, thon: 14, to: 255, ho_so: 2500, phien: 11 })
    expect(tong([])).toEqual({ tinh: 0, xa: 0, thon: 0, to: 0, ho_so: 0, phien: 0 })
  })

  it('việc khai báo: danh sách đã làm là tùy chọn, không tính là thiếu', () => {
    expect(soThieu(db('a/x'))).toBe(5)
    const du = db('a/y', { ma_xa: '07519', dia_chi_2_cap: true, so_thon: 9, so_to: 250, quy_doi_to: true })
    expect(soThieu(du)).toBe(0)
    expect(viecKhai(du).filter(v => !v.co).map(v => v.nhan)).toEqual(['Danh sách đã làm'])
    expect(viecKhai(du).find(v => v.nhan === 'Tờ bản đồ của thôn')).toMatchObject({ muc: 'to', goi_y: '250 tờ đã gán thôn' })
  })
})

describe('bảng Tờ bản đồ', () => {
  const to = (so: string, thon: string[] = [], bo: string[] = ['Trước quy hoạch'], tu: string[] = []): DongTo => ({ to: so, thon, bo, tu })
  const ds = [to('1', ['An Đức']), to('2', ['An Đức', 'Chợ Sa']), to('7', ['Chợ Sa'], []), to('130', [], ['Trước quy hoạch'], ['Vũ Xá 1'])]

  it('đếm và lọc: chưa gán, tờ chung, chưa đọc; tìm theo số tờ, tên thôn, tờ cũ', () => {
    expect(demTo(ds)).toEqual({ tat_ca: 4, chua_gan: 1, chung: 1, chua_doc: 1, da_gan: 3 })
    expect(locTo(ds, 'chua_gan', '')).toEqual(['130'])
    expect(locTo(ds, 'chung', '')).toEqual(['2'])
    expect(locTo(ds, 'chua_doc', '')).toEqual(['7'])
    expect(locTo(ds, 'tat_ca', ' chợ sa ')).toEqual(['2', '7'])
    expect(locTo(ds, 'tat_ca', 'vũ xá')).toEqual(['130'])
    expect(locTo(ds, 'tat_ca', '13')).toEqual(['130'])
    expect(locTo(ds, 'chung', '7')).toEqual([])
  })

  it('thêm tờ: đọc dãy, bỏ tờ đã có, giữ thứ tự theo số; phần gõ sai trả ở loi', () => {
    expect(docDayTo('251, 260-262; 007 12a')).toEqual({ to: ['251', '260', '261', '262', '7', '12a'], loi: [] })
    expect(docDayTo('5-3, x-y, 1-900')).toEqual({ to: [], loi: ['5-3', 'x-y', '1-900'] })
    const r = themTo(ds, ['7', '3', '200'])
    expect(r.moi).toEqual(['3', '200'])
    expect(r.ds.map(d => d.to)).toEqual(['1', '2', '3', '7', '130', '200'])
    expect(r.ds[2]).toEqual({ to: '3', thon: [], bo: [], tu: [] })
  })

  it('thân gửi chỉ gồm tờ có thôn', () => {
    expect(thanGuiTo(ds)).toEqual({ dong: [{ to: '1', thon: ['An Đức'] }, { to: '2', thon: ['An Đức', 'Chợ Sa'] }, { to: '7', thon: ['Chợ Sa'] }] })
  })
})
