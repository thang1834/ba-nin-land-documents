// Logic thuần của giao diện quản trị địa bàn (13/11/2026): mục theo tham số đường dẫn, gom địa bàn theo tỉnh, việc khai báo còn thiếu,
// và bảng Tờ bản đồ (đếm, lọc, thêm tờ, thân gửi) — máy chủ kiểm và ghi (tests/api/test_api_quan_tri_dia_ban.py).
import { describe, expect, it } from 'vitest'
import { duongMuc, MUC, mucTu, nhomTinh, soThieu, tenTinh, tong, viecKhai, type DiaBan } from '../src/components/quan_tri_dia_ban/quan-tri'
import { trangCuaDuong, type Trang } from '../src/api/trang-thai'
import { chuoiDayTo, demTo, docDayTo, ganThon, locTo, thanGuiTo, type DongTo } from '../src/components/quan_tri_dia_ban/to-ban-do'
import { nhanDocChon, soToTay } from '../src/components/quan_tri_ban_do/bo-ban-do'
import { BIEU_TUONG } from '../src/bieu-tuong'
import { chu } from '../src/ngon-ngu'

const db = (ma: string, them: Partial<DiaBan> = {}): DiaBan => ({
  ma, tinh: ma.split('/')[0]!, ten_tinh: 'Bắc Ninh', ten_xa: ma.split('/')[1]!, cap_tinh: '', cap_xa: '', so_thon: 0, so_to: 0, so_ho_so: 0,
  so_phien: 0, ma_xa: '', da_lam: '', quy_doi_to: false, dia_chi_2_cap: false, xa_cu: [], tren_may: true, ...them })

describe('mục của thanh bên quản trị', () => {
  it('tham số muc lạ / thiếu → Tổng quan; mọi mục có biểu tượng đã đóng gói', () => {
    expect(mucTu('to')).toBe('to')
    expect(mucTu(undefined)).toBe('tong_quan')
    expect(mucTu(['xa'])).toBe('tong_quan')
    expect(mucTu('khong_co')).toBe('tong_quan')
    expect(MUC.slice(0, 6).map(m => m.ma)).toEqual(['tong_quan', 'tinh', 'xa', 'thon', 'bo_ban_do', 'to'])
    expect(mucTu('bo_ban_do')).toBe('bo_ban_do')                             // quản lý bản đồ là một mục của trang Quản trị (13/11/2026)
    expect(MUC.filter(m => m.nhom === 'qtb.nhom_ban_do').map(m => chu(m.nhan))).toEqual(['Bộ bản đồ', 'Tờ bản đồ'])   // nhãn menu qua khóa qtb.* (#1046 đợt 21)
    expect(MUC.every(m => m.bieu_tuong in BIEU_TUONG)).toBe(true)
  })

  it('nhóm Máy chủ trung tâm cuối, sau nhóm Bản đồ; không còn nhóm Kho Drive, Địa chỉ máy chủ, Đóng gói — đường dẫn cũ về Tổng quan', () => {
    // nhóm Máy chủ trung tâm (16/11/2026 — trước là thẻ Quản trị của cửa sổ app)
    expect(MUC.slice(6).map(m => [m.ma, m.nhom])).toEqual([['tt_nguoi_dung', 'qtb.nhom_may_chu'], ['tt_thiet_bi', 'qtb.nhom_may_chu'],
      ['tt_nhat_ky', 'qtb.nhom_may_chu'], ['tt_han_luu', 'qtb.nhom_may_chu']])
    expect(['tt_may_chu', 'dong_goi'].map(mucTu)).toEqual(['tong_quan', 'tong_quan'])                 // gỡ cùng giao diện 8501 (24/11/2026)
    expect(['kho', 'kho_thanh_vien', 'kho_khoa'].map(mucTu)).toEqual(['tong_quan', 'tong_quan', 'tong_quan'])   // gỡ 22/11/2026
  })

  it('mục là đường con /quan_tri/<mục>, Tổng quan ở /quan_tri; đường con thuộc trang /quan_tri, trang mặc định chỉ nhận /', () => {
    expect(duongMuc('tong_quan')).toBe('/quan_tri')
    expect(duongMuc('tinh')).toBe('/quan_tri/tinh')
    expect(MUC.map(m => duongMuc(m.ma)).filter(d => d !== '/quan_tri').every(d => /^\/quan_tri\/[a-z_]+$/.test(d))).toBe(true)
    const trang = (ma: string, duong: string): Trang => ({ ma, tieu_de: ma, nhom: '', bieu_tuong: '', duong_dan: duong, mac_dinh: duong === '/',
      can_dia_ban: false })
    const ds = [trang('luong_excel', '/'), trang('quan_tri', '/quan_tri')]
    expect(trangCuaDuong(ds, '/quan_tri/tinh')?.ma).toBe('quan_tri')
    expect(trangCuaDuong(ds, '/quan_tri')?.ma).toBe('quan_tri')
    expect(trangCuaDuong(ds, '/')?.ma).toBe('luong_excel')
    expect(trangCuaDuong(ds, '/khong_co')).toBeUndefined()
    expect(trangCuaDuong(ds.slice(0, 1), '/quan_tri/tinh')).toBeUndefined()      // bản đóng gói: không có trang Quản trị → 404
  })
})

describe('mục Bộ bản đồ: số tờ gõ tay của lần Đọc lại file đã chọn', () => {
  const file = [{ ten: 'DC85-4.dgn', so_to: 1 }, { ten: 'tong.dgn', so_to: 12 }, { ten: 'moi.dgn', so_to: 0 }]

  it('chỉ áp khi chọn đúng một file chưa đọc ra nhiều tờ; nhãn nút theo đó', () => {
    expect(soToTay(' 85 ', ['DC85-4.dgn'], file)).toBe('85')
    expect(soToTay('7', ['moi.dgn'], file)).toBe('7')                        // file chưa đọc
    expect(soToTay('85', ['tong.dgn'], file)).toBe('')                       // file tổng nhiều tờ
    expect(soToTay('85', ['DC85-4.dgn', 'moi.dgn'], file)).toBe('')          // chọn nhiều file
    expect(soToTay('', ['DC85-4.dgn'], file)).toBe('')
    expect(soToTay('85', ['khong_co.dgn'], file)).toBe('')
    expect(nhanDocChon(1, '85')).toBe('Đọc lại 1 file đã chọn thành tờ 85')
    expect(nhanDocChon(3, '')).toBe('Đọc lại 3 file đã chọn')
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

  it('theo danh sách tỉnh của máy chủ: tỉnh chưa có xã vẫn có dòng, tên / cấp của máy chủ, xã ghi tên khác thì nhắc', () => {
    const dsTinh = [{ ma: 'bac_ninh', ten: 'Bắc Ninh', cap: 'Tỉnh', rieng: true }, { ma: 'ha_noi', ten: 'Hà Nội', cap: '', rieng: false },
      { ma: 'lang_son', ten: 'Lạng Sơn', cap: 'Tỉnh', rieng: true }]
    const t = nhomTinh(ds, dsTinh)
    expect(t.map(x => [x.ma, x.ten, x.cap, x.xa.length])).toEqual([['bac_ninh', 'Bắc Ninh', 'Tỉnh', 2], ['ha_noi', 'Hà Nội', '', 1],
      ['lang_son', 'Lạng Sơn', 'Tỉnh', 0]])
    expect(t[0]!.ten_khac).toEqual(['Bac Ninh'])
    expect(t[2]).toMatchObject({ so_thon: 0, so_to: 0, ten_khac: [] })
    expect(tong(ds, dsTinh).tinh).toBe(3)
    expect(tenTinh({ cap: 'Thành phố', ten: 'Bắc Ninh' })).toBe('Thành phố Bắc Ninh')
    expect(tenTinh({ cap: '', ten: 'Hà Nội' })).toBe('Hà Nội')
  })

  it('việc khai báo: danh sách đã làm là tùy chọn, không tính là thiếu', () => {
    expect(soThieu(db('a/x'))).toBe(5)
    const du = db('a/y', { cap_xa: 'Xã', ma_xa: '07519', dia_chi_2_cap: true, so_thon: 9, so_to: 250, quy_doi_to: true })
    expect(soThieu(du)).toBe(0)
    expect(viecKhai(du).filter(v => !v.co).map(v => v.nhan)).toEqual(['Danh sách đã làm'])
    expect(viecKhai(du).find(v => v.nhan === 'Tờ bản đồ của thôn')).toMatchObject({ muc: 'to', goi_y: '250 tờ đã gán thôn' })
    expect(viecKhai(du).find(v => v.nhan === 'Danh sách đã làm')).toMatchObject({ duong: '/', tuy_chon: true })     // ô của Bước 1 (13/11/2026)
    // phường có tổ dân phố, không có thôn (27/11/2026); chưa biết cấp → chữ chung
    const phuong = viecKhai(db('a/p', { cap_xa: 'Phường', so_thon: 4 }))
    expect(phuong.filter(v => v.muc === 'thon' || v.nhan.startsWith('Tờ bản đồ')).map(v => [v.nhan, v.ngan, v.goi_y]))
      .toEqual([['Danh sách TDP', 'TDP', '4 TDP'], ['Tờ bản đồ của TDP', 'Tờ', 'Chưa gán tờ cho TDP']])
    expect(viecKhai(db('a/x')).find(v => v.muc === 'thon')).toMatchObject({ nhan: 'Danh sách thôn / TDP', goi_y: 'Chưa có thôn / TDP nào' })
  })
})

describe('bảng Tờ bản đồ', () => {
  const to = (so: string, thon: string[] = [], bo: string[] = ['Cẩm Lý'], tu: string[] = []): DongTo => ({ to: so, thon, bo, tu })
  const ds = [to('1', ['An Đức']), to('2', ['An Đức', 'Chợ Sa']), to('7', ['Chợ Sa'], []), to('130', [], ['Cẩm Lý'], ['Vũ Xá 1'])]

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

  it('đọc dãy tờ gõ ở hộp Thêm tờ; phần gõ sai trả ở loi; rút gọn danh sách tờ thành dãy để hiện', () => {
    expect(docDayTo('251, 260-262; 007 12a')).toEqual({ to: ['251', '260', '261', '262', '7', '12a'], loi: [] })
    expect(docDayTo('5-3, x-y, 1-900')).toEqual({ to: [], loi: ['5-3', 'x-y', '1-900'] })
    expect(chuoiDayTo(['236', '232', '234', '235', '240', '12a', '232'])).toBe('232, 234-236, 240, 12a')
    expect(chuoiDayTo([])).toBe('')
  })

  it('gán thôn: tờ có sẵn thay danh sách thôn (bỏ hết = chưa gán), tờ mới thêm dòng đúng thứ tự số; bảng gốc không đổi', () => {
    const r = ganThon(ds, ['2'], ['Chợ Sa'])
    expect(r.find(d => d.to === '2')!.thon).toEqual(['Chợ Sa'])
    expect(ds[1]!.thon).toEqual(['An Đức', 'Chợ Sa'])
    expect(ganThon(ds, ['1'], []).find(d => d.to === '1')!.thon).toEqual([])
    const them = ganThon(ds, ['3', '200', '7'], ['An Đức'])
    expect(them.map(d => d.to)).toEqual(['1', '2', '3', '7', '130', '200'])
    expect(them[2]).toEqual({ to: '3', thon: ['An Đức'], bo: [], tu: [] })
    expect(them.find(d => d.to === '7')).toMatchObject({ thon: ['An Đức'], bo: [] })
  })

  it('thân gửi chỉ gồm tờ có thôn', () => {
    expect(thanGuiTo(ds)).toEqual({ dong: [{ to: '1', thon: ['An Đức'] }, { to: '2', thon: ['An Đức', 'Chợ Sa'] }, { to: '7', thon: ['Chợ Sa'] }] })
  })
})
