// Chế độ Bảng của trang Rà soát OCR (18/11/2026): nhóm thửa theo T + U, ô lệch, ⇅ Đồng bộ thửa, trạng thái khi Lưu, dòng mở sau khi lưu.
import { describe, expect, it } from 'vitest'
import { bienVung, boPhanDaGui, cauLech, chonKhiBam, laNhieuO, moRongVung, oCuaVung, danVaoLuoi, dongBoThua, ngayHien, ngayLuu, tsvDong, dongSauHoSo, khoaThua, nhomThua, oDongMoi, oLech, SO_THEM_MAX, soThem, ttKhiLuu, type DongBang,
} from '../src/components/ra_soat_ocr/bang-ho-so'
import { chuanNgay, type DongRs } from '../src/components/ra_soat_ocr/ra-soat'

const THUA = { V: '', W: '', X: '', AY: '', Z: '', AA: '', AB: '', AE: '', AF: '', AG: '', AJ: '', AK: '', AL: '' }
function b(id: string, o: Record<string, string>, tt = 'Chưa kiểm'): DongBang {
  return { id, f: { o: { H: '', T: '', U: '', ...THUA, ...o }, tt, gc: '' } }
}

describe('bảng hồ sơ: thửa', () => {
  it('khóa thửa T|U, trống cả hai → không nhận được thửa', () => {
    expect(khoaThua(b('1', { T: ' 5 ', U: '120' }).f)).toBe('5|120')
    expect(khoaThua(b('1', { T: '', U: '7' }).f)).toBe('|7')
    expect(khoaThua(b('1', {}).f)).toBeNull()
  })

  it('nhóm theo thứ tự bảng, chỉ nhóm từ 2 dòng, dòng không có tờ/thửa không ghép', () => {
    const ds = [b('1', { T: '5', U: '1' }), b('2', { T: '5', U: '2' }), b('3', { T: '5', U: '1' }), b('4', {}), b('5', {})]
    expect(nhomThua(ds).map(g => g.map(d => d.id))).toEqual([['1', '3']])
  })

  it('ô lệch so với dòng đầu cùng thửa; loại đất không phân biệt hoa thường, khoảng trắng thừa không tính', () => {
    const ds = [b('1', { T: '5', U: '1', X: 'Thôn A', Z: 'ONT', AA: '100' }), b('2', { T: '5', U: '1', X: 'Thôn A ', Z: 'ont', AA: '120' }),
      b('3', { T: '5', U: '1', X: 'Thôn B', Z: 'ONT', AA: '100', AY: 'Đất ở' })]
    expect([...oLech(ds)].sort()).toEqual(['2|AA', '3|AY', '3|X'])
    expect(cauLech(ds)).toEqual(['Tờ 5 / thửa 1: dòng 2 khác dòng đầu (1) ở AA; dòng 3 khác dòng đầu (1) ở X, AY.'])
  })

  it('cột không có trên form của dòng (dòng đơn thiếu cột) không so, không chép', () => {
    const dau = b('1', { T: '5', U: '1', X: 'Thôn A' })
    const con = b('2', { T: '5', U: '1' })
    delete con.f.o.X
    expect(oLech([dau, con]).size).toBe(0)
    expect(dongBoThua([dau, con])).toEqual([])
  })

  it('⇅ Đồng bộ thửa: chép giá trị dòng đầu vào đúng ô đang khác, không đụng cột người / khóa thửa', () => {
    const ds = [b('1', { T: '5', U: '1', H: 'A', X: 'Thôn A', AA: '100' }), b('2', { T: '5', U: '1', H: 'B', X: 'Thôn A', AA: '90' }),
      b('3', { T: '6', U: '2', AA: '50' })]
    expect(dongBoThua(ds)).toEqual([['2', 'AA', '100']])
    expect(cauLech([b('1', { U: '7', AA: '1' }), b('2', { U: '7', AA: '2' })])).toEqual(['thửa 7: dòng 2 khác dòng đầu (1) ở AA.'])
  })
})

describe('bảng hồ sơ: lưu', () => {
  it('Lưu bảng: Loại bỏ giữ, còn lại Đã kiểm', () => {
    expect(ttKhiLuu('Chưa kiểm')).toBe('Đã kiểm')
    expect(ttKhiLuu('Đã kiểm')).toBe('Đã kiểm')
    expect(ttKhiLuu('Loại bỏ')).toBe('Loại bỏ')
  })

  it('dòng mở sau khi lưu: hồ sơ kế, không có thì hồ sơ liền trước (dòng đầu của nó), chỉ một hồ sơ → null', () => {
    const r = (id: string, ma: string) => ({ _id: id, _ma_ho_so: ma }) as DongRs
    const v = [r('A1', 'A'), r('A2', 'A'), r('B1', 'B'), r('B2', 'B'), r('C1', 'C')]
    expect(dongSauHoSo(v, 'B')).toBe('C1')
    expect(dongSauHoSo(v, 'C')).toBe('B1')
    expect(dongSauHoSo([r('A1', 'A')], 'A')).toBeNull()
    expect(dongSauHoSo(v, 'X')).toBeNull()
  })

  it('nháp còn lại sau khi lưu: bỏ phần trùng bản đã gửi, giữ ô gõ thêm trong lúc chờ', () => {
    const gui = { o: { H: 'A', X: 'Thôn A' }, tt: 'Đã kiểm', gc: '' }
    expect(boPhanDaGui({ o: { H: 'A', X: 'Thôn A' }, tt: 'Chưa kiểm' }, gui)).toBeNull()
    expect(boPhanDaGui({ o: { H: 'AB', X: 'Thôn A' }, gc: 'xem lại' }, gui)).toEqual({ o: { H: 'AB' }, gc: 'xem lại' })
  })
})

describe('bảng hồ sơ: thêm dòng', () => {
  it('số dòng thêm kẹp 1–SO_THEM_MAX', () => {
    expect(soThem('3')).toBe(3)
    expect(soThem('')).toBe(1)
    expect(soThem('0')).toBe(1)
    expect(soThem('abc')).toBe(1)
    expect(soThem('2.7')).toBe(2)
    expect(soThem(String(SO_THEM_MAX + 5))).toBe(SO_THEM_MAX)
  })

  it('dòng mới chép cột người, để trống tờ / thửa và cột thửa', () => {
    const o = oDongMoi({ H: 'Vũ Văn A', I: '0240', T: '5', U: '120', X: 'Thôn 1', Z: 'ONT', AA: '200', AZ: 'x' })
    expect(o).toEqual({ H: 'Vũ Văn A', I: '0240', T: '', U: '', X: '', Z: '', AA: '', AZ: 'x' })
  })
})

describe('bảng hồ sơ: chọn nhiều dòng', () => {
  const ids = ['a', 'b', 'c', 'd', 'e']
  it('bấm một dòng → chỉ dòng đó, làm neo', () => {
    expect(chonKhiBam(ids, ['a', 'c'], 0, 3, 'mot')).toEqual({ chon: ['d'], neo: 3 })
  })
  it('Shift / kéo → đoạn từ neo, xuôi hay ngược', () => {
    expect(chonKhiBam(ids, ['b'], 1, 3, 'vung')).toEqual({ chon: ['b', 'c', 'd'], neo: 1 })
    expect(chonKhiBam(ids, ['d'], 3, 0, 'vung')).toEqual({ chon: ['a', 'b', 'c', 'd'], neo: 3 })
    expect(chonKhiBam(ids, [], null, 2, 'vung')).toEqual({ chon: ['c'], neo: 2 })
  })
  it('Ctrl → thêm / bỏ một dòng, giữ thứ tự lưới', () => {
    expect(chonKhiBam(ids, ['d'], 3, 1, 'doi')).toEqual({ chon: ['b', 'd'], neo: 1 })
    expect(chonKhiBam(ids, ['b', 'd'], 1, 3, 'doi')).toEqual({ chon: ['b'], neo: 3 })
  })
})

describe('lưới gõ như Excel', () => {
  const ids = ['a', 'b', 'c']
  const cots = ['C', 'D', 'H', 'I']
  it('dán khối trải phải / xuống, bỏ ô khóa, không thêm dòng', () => {
    const khoi = [['x1', 'y1'], ['x2', 'y2'], ['x3', 'y3'], ['x4', 'y4']]
    expect(danVaoLuoi(khoi, ids, cots, 1, 'H', (id, c) => id === 'c' && c === 'I')).toEqual([
      ['b', 'H', 'x1'], ['b', 'I', 'y1'], ['c', 'H', 'x2'],
    ])
    expect(danVaoLuoi([['1', '2', '3']], ids, cots, 0, 'H', () => false)).toEqual([['a', 'H', '1'], ['a', 'I', '2']])
    expect(danVaoLuoi(khoi, ids, cots, 0, 'ZZ', () => false)).toEqual([])
  })
  it('ô ngày D: hiện dd/mm/yyyy, gõ kiểu nào cũng lưu yyyy-mm-dd', () => {
    expect(ngayHien('2003-07-30')).toBe('30/07/2003')
    expect(ngayHien('abc')).toBe('abc')
    expect(ngayLuu('30072003', chuanNgay)).toBe('2003-07-30')
    expect(ngayLuu('30/7/2003', chuanNgay)).toBe('2003-07-30')
    expect(ngayLuu('2003-07-30', chuanNgay)).toBe('2003-07-30')
    expect(ngayLuu('  ', chuanNgay)).toBe('')
    expect(ngayLuu('31/02/2003', chuanNgay)).toBeNull()
  })
  it('chép dòng ra TSV', () => {
    expect(tsvDong([['a', 'b\tc'], ['d', 'e\nf']])).toBe('a\tb c\nd\te f')
  })
})

describe('vùng nhiều ô (19/11/2026, "có thể bôi đen nhiều dòng, cột")', () => {
  it('biên vùng theo neo + ô cuối, một ô không phải vùng, Shift + mũi tên không ra ngoài lưới', () => {
    const v = { neoD: 2, neoC: 3, d: 0, c: 1 }
    expect(bienVung(v)).toEqual({ d0: 0, d1: 2, c0: 1, c1: 3 })
    expect(laNhieuO(v)).toBe(true)
    expect(laNhieuO({ neoD: 1, neoC: 1, d: 1, c: 1 })).toBe(false)
    expect(laNhieuO(null)).toBe(false)
    expect(moRongVung({ neoD: 0, neoC: 0, d: 0, c: 0 }, -1, 1, 3, 2)).toEqual({ neoD: 0, neoC: 0, d: 0, c: 1 })
    expect(moRongVung({ neoD: 0, neoC: 0, d: 2, c: 1 }, 1, 1, 3, 2)).toEqual({ neoD: 0, neoC: 0, d: 2, c: 1 })
  })
  it('ô của vùng theo dòng rồi theo cột của lưới', () => {
    expect(oCuaVung({ d0: 1, d1: 2, c0: 0, c1: 1 }, ['a', 'b', 'c'], ['V', 'W', 'X'])).toEqual([[['b', 'V'], ['b', 'W']], [['c', 'V'], ['c', 'W']]])
  })
})
