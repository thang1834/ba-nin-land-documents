// Trang Tiếp nhận khi Nơi làm = Máy chủ trung tâm (components/tiep_nhan/trung-tam.ts): nhãn ngày, chữ ở chỗ mã, dấu hàng theo kiểm lô,
// số trang lạ, câu khối Chuyển. Dữ liệu giả.
import { describe, expect, it } from 'vitest'
import { cauChuyen, dauHoSo, type DsTt, type HoSoTt, maHien, nhanKetQua, nhanNgay, trangLa } from '../src/components/tiep_nhan/trung-tam'

function hs(p: Partial<HoSoTt> = {}): HoSoTt {
  return { id: 1, ngay: '2026-11-15', thon: 'Thôn Một', ma: 'AA 00000001', can_kiem: false, ly_do_kiem: '', ma_nguon: 'dien_thoai',
    trang_thai: 'cho_chuyen', ten_trang_thai: 'Chờ chuyển', rev: 3, mo_lai: false, thieu: '', so_trang: { GCN: 2, GT: 2 }, trang: [],
    thiet_bi: { ten: 'Điện thoại A' }, gio: '08:30', chuyen: null, muc: '', ...p }
}
function ds(ho_so: HoSoTt[], p: Partial<DsTt> = {}): DsTt {
  return { hom_nay: '2026-11-15', ngay: '2026-11-15', cac_ngay: [], ho_so, kiem: { dat: 0, kiem: 0, canh_bao: 0, loi: 0 }, chuyen_ngay: 0,
    chuyen_khi_tich: 0, tong: { ho_so: ho_so.length, trang: 0, dang_chup: ho_so.filter(h => h.trang_thai === 'dang_chup').length }, thon: [],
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
    expect(dauHoSo(hs({ trang_thai: 'dang_chup' })).bieu_tuong).toBe('photo_camera')
    expect(dauHoSo(hs({ trang_thai: 'da_chuyen' })).chu).toBe('Đã chuyển')
    expect(dauHoSo(hs({ muc: 'loi' })).mau).toBe('text-error')
    expect(dauHoSo(hs({ muc: 'kiem' })).chu).toBe('Cần kiểm mã')
    expect(dauHoSo(hs({ muc: 'canh_bao' })).bieu_tuong).toBe('warning')
    expect(dauHoSo(hs()).bieu_tuong).toBe('check_circle')
  })

  it('số trang lạ chỉ tô khi đã Hoàn tất', () => {
    expect(trangLa(hs({ so_trang: { GCN: 1, GT: 3 } }))).toEqual({ gcn: true, gt: true })
    expect(trangLa(hs({ so_trang: { GCN: 2, GT: 0 } }))).toEqual({ gcn: false, gt: true })
    expect(trangLa(hs({ trang_thai: 'dang_chup', so_trang: { GCN: 1, GT: 0 } }))).toEqual({ gcn: false, gt: false })
  })

  it('câu khối Chuyển: chưa có gì / còn cần kiểm mã / mọi hồ sơ lỗi / chuyển được', () => {
    expect(cauChuyen(ds([hs({ trang_thai: 'dang_chup' })]), false)).toEqual({
      duoc: 0, cau: 'Chưa có hồ sơ chờ chuyển (điện thoại phải bấm Hoàn tất). 1 hồ sơ đang chụp trên điện thoại (chưa Hoàn tất) không chuyển.' })
    const can = ds([hs({ muc: 'kiem' })], { kiem: { dat: 0, kiem: 1, canh_bao: 0, loi: 0 }, chuyen_khi_tich: 1 })
    expect(cauChuyen(can, false).cau).toContain('Còn 1 hồ sơ cần kiểm mã')
    expect(cauChuyen(can, true)).toEqual({ duoc: 1, cau: 'Chuyển 1 hồ sơ vào OCR (máy thợ chạy Bước 4 cho từng thôn).' })
    expect(cauChuyen(ds([hs({ muc: 'loi' })], { kiem: { dat: 0, kiem: 0, canh_bao: 0, loi: 1 } }), false).cau).toContain('đều có lỗi')
    expect(cauChuyen(ds([hs(), hs({ id: 2, muc: 'loi' })], { chuyen_ngay: 1 }), false).cau).toBe(
      'Chuyển 1 hồ sơ vào OCR (máy thợ chạy Bước 4 cho từng thôn); 1 hồ sơ để lại.')
    expect(nhanKetQua('trung')).toBe('✗ Trùng — không chuyển')
  })
})
