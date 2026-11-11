// Logic phía trình duyệt của trang Rà soát OCR (thay phần test AppTest chỉ canh điều hướng / nhãn — 05 mục 10).
import { describe, expect, it } from 'vitest'
import { chiSoDong, chuanNgay, dongKeId, gioiTinh, loc, nhanDong, nhanHoSo, nhapTuDong, sauThaoTac, soOChuaLuu, theoHoSo, thongKe,
  type DongRs } from '../src/components/ra_soat_ocr/ra-soat'

function d(_id: string, ma: string, tt = 'Chưa kiểm', kw: Partial<DongRs> = {}): DongRs {
  return { _id, _ma_ho_so: ma, _trang_thai: tt, _ghi_chu_kiem: '', _phan_loai: 'Thiếu D', _issues: [], _yellow: [], muc: '', la_dong_don: false,
    ly_do_khong_xoa: '', H: '', ...kw }
}

const ROWS = [d('A#1', 'A', 'Chưa kiểm', { muc: 'vang', H: 'NGUYỄN VĂN A' }), d('A#2', 'A', 'Đã kiểm', { muc: 'do' }), d('B#1', 'B', 'Đã xem'),
  d('C#1', 'C', 'Loại bỏ', { _phan_loai: 'Đủ C, I, J, T, U' })]

describe('ra-soat', () => {
  it('lọc: trống = mọi trạng thái; trạng thái lạ như Chưa kiểm; thiếu C/D/I/J = không bắt đầu "Đủ" (D.80)', () => {
    expect(loc(ROWS, { tt: ['Chưa kiểm'], ma: '(tất cả)', thieu: false }).map(r => r._id)).toEqual(['A#1', 'B#1'])
    expect(loc(ROWS, { tt: [], ma: '(tất cả)', thieu: true }).map(r => r._id)).toEqual(['A#1', 'A#2', 'B#1'])
    expect(loc(ROWS, { tt: [], ma: 'A', thieu: false }).length).toBe(2)
  })

  it('điều hướng theo ID: dòng rời lọc → dòng kế trượt vào đúng chỗ; dòng cuối không có dòng kế (D.73–75)', () => {
    const v = loc(ROWS, { tt: [], ma: '(tất cả)', thieu: false })
    expect(chiSoDong(v, 'B#1', 0)).toBe(2)
    expect(chiSoDong(v.filter(r => r._id !== 'A#2'), 'A#2', 1)).toBe(1)
    expect(chiSoDong(v, 'X', 9)).toBe(3)
    expect(dongKeId(v, 0)).toBe('A#2')
    expect(dongKeId(v, 3)).toBeNull()
  })

  it('nhãn Hồ sơ / Dòng và thống kê trên mọi dòng (D.85–87)', () => {
    const g = theoHoSo(ROWS)
    expect([...g.keys()]).toEqual(['A', 'B', 'C'])
    expect(nhanHoSo('A', g.get('A')!.map(i => ROWS[i]!), true)).toBe('👉 🔴 A — 2 dòng · 1/2 đã kiểm')
    expect(nhanDong(ROWS[0]!)).toBe('🟡 A#1 — NGUYỄN VĂN A — Chưa kiểm')
    expect(nhanDong(ROWS[2]!)).toBe('⚪ B#1 — (chưa có tên) — Đã xem')
    expect(thongKe(ROWS)).toEqual({ n: 4, da: 1, loai: 1, chua: 2, xong: 2, pt: 50 })
  })

  it('dán ngày vào ô J (#133) và ô K', () => {
    expect(chuanNgay('15-3-1965')).toBe('15/03/1965')
    expect(chuanNgay('15031965')).toBe('15/03/1965')
    expect(chuanNgay('1965-03-15 00:00:00')).toBe('15/03/1965')
    expect(chuanNgay('ngày 5 tháng 3 năm 1965')).toBe('05/03/1965')
    expect(chuanNgay('31/02/1965')).toBeNull()
    expect(chuanNgay('1965')).toBeNull()
    expect([gioiTinh(' NỮ '), gioiTinh('nam'), gioiTinh('Nu'), gioiTinh('?')]).toEqual(['Nữ', 'Nam', 'Nữ', ''])
  })

  it('form nạp từ dòng; số ô chưa lưu = ô / trạng thái / ghi chú khác dòng trong bảng → hỏi trước khi rời trang (rà soát 11/11/2026)', () => {
    const dong = d('A#1', 'A', 'Đã xem', { H: 'NGUYỄN VĂN A', K: 'nữ', T: 12, U: null })
    const goc = nhapTuDong(dong, ['H', 'K', 'T', 'U'])
    expect(goc).toEqual({ o: { H: 'NGUYỄN VĂN A', K: 'Nữ', T: '12', U: '' }, tt: 'Chưa kiểm', gc: '' })
    expect(soOChuaLuu(goc, nhapTuDong(dong, ['H', 'K', 'T', 'U']))).toBe(0)                 // chưa gõ gì: rời trang không hỏi
    expect(soOChuaLuu({ ...goc, o: { ...goc.o, H: 'NGUYỄN VĂN B', U: '' } }, goc)).toBe(1)   // chỉ ô đổi thật; U rỗng = rỗng
    expect(soOChuaLuu({ o: { ...goc.o }, tt: 'Đã kiểm', gc: 'xem lại' }, goc)).toBe(2)       // trạng thái + ghi chú cũng là ô chưa lưu
    expect(soOChuaLuu({ o: { ...goc.o, H: 'X' }, tt: 'Loại bỏ', gc: '' }, goc)).toBe(2)
  })

  it('sau Lưu / ＋ / 🗑: đã tự sang dòng khác trong lúc chờ thì giữ dòng + nháp (soát PR #148)', () => {
    expect(sauThaoTac({ kieu: 'ke', idGui: 'A#1', idHien: 'B#1', keId: 'A#2' })).toEqual({ curId: undefined, napForm: false })
    expect(sauThaoTac({ kieu: 'them', idGui: 'A#1', idHien: 'B#1', keId: null, idMoi: 'A#tay1' })).toEqual({ curId: undefined, napForm: false })
    expect(sauThaoTac({ kieu: 'xoa', idGui: 'A#1', idHien: 'B#1', keId: 'A#2' })).toEqual({ curId: undefined, napForm: false })
    expect(sauThaoTac({ kieu: 'ke', idGui: 'A#1', idHien: 'A#1', keId: 'A#2' })).toEqual({ curId: 'A#2', napForm: true })
    expect(sauThaoTac({ kieu: 'ke', idGui: 'A#1', idHien: 'A#1', keId: 'A#2', coXungDot: true })).toEqual({ curId: undefined, napForm: true })
    expect(sauThaoTac({ kieu: 'them', idGui: 'A#1', idHien: 'A#1', keId: 'A#2', idMoi: 'A#tay1' })).toEqual({ curId: 'A#tay1', napForm: true })
    expect(sauThaoTac({ kieu: 'xoa', idGui: 'A#1', idHien: 'A#1', keId: null })).toEqual({ curId: null, napForm: true })
    expect(sauThaoTac({ kieu: 'luu', idGui: 'A#1', idHien: 'A#1', keId: 'A#2' })).toEqual({ curId: undefined, napForm: true })
  })
})
