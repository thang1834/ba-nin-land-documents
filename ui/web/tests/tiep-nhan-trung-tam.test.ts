// Trang Tiếp nhận khi Nơi làm = Máy chủ trung tâm (components/tiep_nhan/trung-tam.ts): nhãn ngày, chữ ở chỗ mã, dấu hàng theo kiểm lô,
// số trang lạ, câu khối Chuyển, mã máy chủ đọc từ bìa, câu thu hồi, điện thoại tripod. Dữ liệu giả.
import { describe, expect, it } from 'vitest'
import { nhanTripod } from '../src/components/tiep_nhan/tripod'
import {
  cauChuyen, cauThuHoi, danhSachHien, dauHoSo, demNhom, type DsTt, duongAnhTrang, goiYMa, type HoSoTt, khoaAnh, maHien, nhanPhuHoSo, nhanKetQua, nhanNgay, nhomHoSo, trangChoKhung,
  trangLa, type TrangTt, tripodTuMayChu,
} from '../src/components/tiep_nhan/trung-tam'

function hs(p: Partial<HoSoTt> = {}): HoSoTt {
  return { id: 1, ngay: '2026-11-15', thon: 'Thôn Một', ma: 'AA 00000001', can_kiem: false, ly_do_kiem: '', ma_nguon: 'dien_thoai',
    trang_thai: 'cho_chuyen', ten_trang_thai: 'Chờ chuyển', rev: 3, mo_lai: false, thieu: '', so_trang: { GCN: 2, GT: 2 }, trang: [],
    thiet_bi: { ten: 'Điện thoại A' }, gio: '08:30', chuyen: null, muc: '', ...p }
}
function ds(ho_so: HoSoTt[], p: Partial<DsTt> = {}): DsTt {
  return { hom_nay: '2026-11-15', ngay: '2026-11-15', cac_ngay: [], ho_so, kiem: { dat: 0, kiem: 0, canh_bao: 0, loi: 0 }, chuyen_ngay: 0,
    chuyen_khi_tich: 0, tong: { ho_so: ho_so.length, trang: 0, dang_chup: ho_so.filter(h => h.dang_nhan).length }, thon: [],
    su_kien_id: 0, ...p }
}

describe('tiếp nhận trên máy chủ trung tâm — phần thuần', () => {
  it('nhãn ngày dd.mm.yy và chữ ở chỗ mã', () => {
    expect(nhanNgay('2026-11-15')).toBe('15.11.26')
    expect(maHien(hs())).toBe('AA 00000001')
    expect(maHien(hs({ ma: null, trang_thai: 'dang_chup', so_trang: { GCN: 0, GT: 1 } }))).toBe('Chờ GCN')
    expect(maHien(hs({ ma: null }))).toBe('Chưa có mã')
  })

  it('dấu hàng theo trạng thái rồi mức kiểm lô', () => {
    expect(dauHoSo(hs({ trang_thai: 'dang_chup', dang_nhan: true })).bieu_tuong).toBe('photo_camera')
    expect(dauHoSo(hs({ trang_thai: 'dang_chup' })).bieu_tuong).toBe('check_circle')      // đang chụp đã yên: như chờ chuyển
    expect(dauHoSo(hs({ trang_thai: 'da_chuyen' })).chu).toBe('Đã chuyển')
    expect(dauHoSo(hs({ trang_thai: 'trung' })).chu).toBe('Trùng mã — không chuyển')       // trước đó hiện dấu xanh "chờ chuyển"
    expect(dauHoSo(hs({ muc: 'loi' })).mau).toBe('text-error')
    expect(dauHoSo(hs({ muc: 'kiem' })).chu).toBe('Cần kiểm mã')
    expect(dauHoSo(hs({ muc: 'canh_bao' })).bieu_tuong).toBe('warning')
    expect(dauHoSo(hs()).bieu_tuong).toBe('check_circle')
  })

  it('số trang lạ tô trừ hồ sơ đang nhận ảnh', () => {
    expect(trangLa(hs({ so_trang: { GCN: 1, GT: 3 } }))).toEqual({ gcn: true, gt: true })
    expect(trangLa(hs({ so_trang: { GCN: 2, GT: 0 } }))).toEqual({ gcn: false, gt: true })
    expect(trangLa(hs({ trang_thai: 'dang_chup', dang_nhan: true, so_trang: { GCN: 1, GT: 0 } }))).toEqual({ gcn: false, gt: false })
    expect(trangLa(hs({ trang_thai: 'dang_chup', so_trang: { GCN: 1, GT: 0 } }))).toEqual({ gcn: true, gt: true })
  })

  it('câu khối Chuyển: chưa có gì / còn cần kiểm mã / mọi hồ sơ lỗi / chuyển được', () => {
    expect(cauChuyen(ds([hs({ trang_thai: 'dang_chup', dang_nhan: true })]), false)).toEqual({
      duoc: 0, cau: 'Chưa có hồ sơ chờ chuyển. 1 hồ sơ đang nhận ảnh (2 phút sau ảnh cuối mới chuyển).' })
    expect(cauChuyen(ds([hs({ trang_thai: 'dang_chup' })], { chuyen_ngay: 1 }), false).cau).toBe('Chuyển 1 hồ sơ vào OCR.')
    const can = ds([hs({ muc: 'kiem' })], { kiem: { dat: 0, kiem: 1, canh_bao: 0, loi: 0 }, chuyen_khi_tich: 1 })
    expect(cauChuyen(can, false).cau).toContain('Còn 1 hồ sơ cần kiểm mã')
    expect(cauChuyen(can, true)).toEqual({ duoc: 1, cau: 'Chuyển 1 hồ sơ vào OCR.' })
    expect(cauChuyen(ds([hs({ muc: 'loi' })], { kiem: { dat: 0, kiem: 0, canh_bao: 0, loi: 1 } }), false).cau).toContain('đều có lỗi')
    expect(cauChuyen(ds([hs(), hs({ id: 2, muc: 'loi' })], { chuyen_ngay: 1 }), false).cau).toBe(
      'Chuyển 1 hồ sơ vào OCR; 1 hồ sơ để lại.')
    expect(nhanKetQua('trung')).toBe('✗ Trùng — không chuyển')
  })

  it('mã máy chủ đọc từ bìa: chỉ khi cần kiểm, không trùng, bỏ mã đang có', () => {
    expect(goiYMa(hs({ ma_goi_y: 'AB 1', ma_ung_vien: ['AB 1', 'AB 2'] }))).toEqual([])
    expect(goiYMa(hs({ can_kiem: true, ma: 'AB 1', ma_goi_y: 'AB 1', ma_ung_vien: ['AB 1', 'AB 2', 'AB 3'] }))).toEqual(['AB 2', 'AB 3'])
    expect(goiYMa(hs({ can_kiem: true, ma: null, ma_goi_y: null, ma_ung_vien: [] }))).toEqual([])
  })

  it('câu thu hồi và điện thoại tripod của máy chủ', () => {
    expect(cauThuHoi(hs())).toBe('Đã thu hồi hồ sơ về Chờ chuyển.')
    expect(cauThuHoi(hs({ chuyen: { thu_hoi: { phien: [{ phien: 'ocr_thon_mot', so_dong: 3 }] } } }))).toBe(
      'Đã thu hồi về Chờ chuyển; 3 dòng rà soát đặt Loại bỏ.')
    expect(tripodTuMayChu({ san_sang: false, thiet_bi: null, anh: {}, dang_chup: false })).toBeNull()
    const t = tripodTuMayChu({ san_sang: true, thiet_bi: { id: 7, ten: 'Điện thoại giá' }, anh: { rong: 4000, cao: 3000, kieu: 'anh' }, dang_chup: false })
    expect(nhanTripod(t)).toBe('Điện thoại giá · ảnh chụp 4000×3000')
  })

  it('trang cho khung ảnh ImageViewer: nhãn theo loại, k đổi khi ảnh về, cỡ đo được hoặc cỡ gốc đổi chiều khi xoay', () => {
    const tr = (id: number, loai: 'GCN' | 'GT', stt: number, xoay = 0): TrangTt => ({ id, loai, stt, rong: 3000, cao: 4000, xoay, canh_bao: [] })
    const ds = [tr(1, 'GCN', 1), tr(2, 'GCN', 2, 90), tr(3, 'GT', 1)]
    const chua = trangChoKhung(ds, {}, {})
    expect(chua.map(p => [p.kind, p.label, p.url, p.k])).toEqual([
      ['gcn', 'GCN 1/2', '', '1:dang-tai'], ['gcn', 'GCN 2/2', '', '2:dang-tai'], ['gt', 'GT 1/1', '', '3:dang-tai']])
    expect([chua[0]!.w, chua[0]!.h, chua[1]!.w, chua[1]!.h]).toEqual([3000, 4000, 4000, 3000])
    const k2 = khoaAnh(ds[1]!)
    const ve = trangChoKhung(ds, { [k2]: 'blob:a' }, { [k2]: [1600, 1200] })
    expect([ve[1]!.k, ve[1]!.url, ve[1]!.w, ve[1]!.h, ve[1]!.text]).toEqual([k2, 'blob:a', 1600, 1200, ''])
    expect(khoaAnh(ds[1]!)).not.toBe(khoaAnh(tr(2, 'GCN', 2, 180)))
    expect(trangChoKhung([], {}, {})).toEqual([])
  })

  it('chữ dưới mã: thêm người gửi khi quản trị viên xem mọi người', () => {
    expect(nhanPhuHoSo(hs(), false)).toBe('Thôn Một · 08:30')
    expect(nhanPhuHoSo(hs({ nguoi_lam: 'Lan' }), false)).toBe('Thôn Một · 08:30 · Lan')
    expect(nhanPhuHoSo(hs({ nguoi_lam: 'Lan' }), true)).toBe('Thôn Một · 08:30')
  })

  it('địa chỉ ảnh trang đổi theo độ xoay và góc nắn (trình duyệt nhớ ảnh theo địa chỉ)', () => {
    const t = { id: 28, loai: 'GCN' as const, stt: 1, rong: 1, cao: 1, xoay: 0, canh_bao: [] }
    const a = duongAnhTrang(10, t, 1600)
    expect(a).toBe('/api/v1/tiep-nhan/10/trang/28/anh?canh=1600&v=0')
    expect(duongAnhTrang(10, { ...t, xoay: 90 }, 1600)).not.toBe(a)
    const nan = { ...t, goc: [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]] as [number, number][] }
    expect(duongAnhTrang(10, nan, 1600)).not.toBe(a)
    expect(duongAnhTrang(10, nan, 1600, true)).toBe('/api/v1/tiep-nhan/10/trang/28/anh?canh=1600&nan=false&v=0')
  })

  it('nút lọc: nhóm theo đúng thứ tự dấu hàng, chỉ nhóm có hồ sơ, kèm số', () => {
    expect(nhomHoSo(hs({ trang_thai: 'dang_chup', dang_nhan: true, muc: 'kiem' }))).toBe('dang_nhan')
    expect(nhomHoSo(hs({ trang_thai: 'dang_chup', muc: 'kiem' }))).toBe('kiem')        // bỏ nhóm Đang chụp (20/11/2026)
    expect(nhomHoSo(hs({ trang_thai: 'da_chuyen' }))).toBe('da_chuyen')
    expect(nhomHoSo(hs({ muc: 'kiem' }))).toBe('kiem')
    expect(nhomHoSo(hs({ trang_thai: 'trung', muc: 'canh_bao' }))).toBe('trung')
    expect(nhomHoSo(hs())).toBe('cho')
    const n = demNhom([hs({ muc: 'loi' }), hs(), hs({ trang_thai: 'dang_chup', dang_nhan: true }), hs({ trang_thai: 'dang_chup' })])
    expect(n).toEqual([{ nhom: 'dang_nhan', ten: 'Đang nhận ảnh', so: 1 }, { nhom: 'loi', ten: 'Lỗi', so: 1 }, { nhom: 'cho', ten: 'Chờ chuyển', so: 2 }])
    expect(demNhom([])).toEqual([])
    expect(demNhom([hs({ trang_thai: 'da_chuyen' }), hs({ trang_thai: 'trung' }), hs()]).map(x => x.ten)).toEqual(['Chờ chuyển', 'Trùng', 'Đã chuyển'])
  })

  it('thư mục Trùng: hồ sơ trùng ra khỏi danh sách, mở thư mục thì đứng đầu; đang lọc thì không có thư mục', () => {
    const cac = [hs({ id: 1 }), hs({ id: 2, trang_thai: 'trung' }), hs({ id: 3, trang_thai: 'da_chuyen' }), hs({ id: 4, trang_thai: 'trung' })]
    const ids = (ds: HoSoTt[]) => ds.map(h => h.id)
    const dong = danhSachHien(cac, '', false), mo = danhSachHien(cac, '', true), loc = danhSachHien(cac, 'trung', false)
    expect([ids(dong.trung), ids(dong.hien)]).toEqual([[2, 4], [1, 3]])
    expect([ids(mo.trung), ids(mo.hien)]).toEqual([[2, 4], [2, 4, 1, 3]])
    expect([ids(loc.trung), ids(loc.hien)]).toEqual([[], [2, 4]])
    expect(danhSachHien([hs()], '', true)).toEqual({ trung: [], hien: [hs()] })
  })
})
