// Tab Báo cáo ngày: phần thuần của form số nhập tay (phân khai, đã bàn giao VPĐK) — ô trống = chưa nhập (null), khác 0.
import { describe, expect, it } from 'vitest'
import { conLai, docSo, formTu, khacForm, saiForm, so, thanNhapTay, type Thon } from '../src/components/tien_do/bao-cao-ngay'

const dong = (ma: string, tong: number, giao_gcn: number | null = null, giao_don: number | null = null) =>
  ({ ma, nhan: ma, tong, thu_gcn: 0, hoan_gcn: 0, thu_don: 0, hoan_don: 0, giao_gcn, giao_don, con: tong - (giao_gcn ?? 0) - (giao_don ?? 0), ngay: '' })
const THON: Thon = { thon: 'An Đức', phan_khai_2026: 100, phan_khai_2027: null, dong: [dong('o_co', 10, 3), dong('nn_co', 5)],
  tong: { tong: 100, thu_gcn: 0, hoan_gcn: 0, thu_don: 0, hoan_don: 0, giao_gcn: 3, giao_don: 0, con: 97 } }

describe('số nhập tay của báo cáo ngày', () => {
  it('đọc ô số: trống → null, số nguyên không âm → số, còn lại → sai', () => {
    expect([docSo(''), docSo('  '), docSo(null), docSo('0'), docSo(' 12 '), docSo('1.234'), docSo(7)]).toEqual([null, null, null, 0, 12, 1234, 7])
    expect([docSo('-1'), docSo('1,5a'), docSo('abc'), docSo('12345678')]).toEqual([undefined, undefined, undefined, undefined])
    expect([so(1234567), so(0), so(null), so(undefined)]).toEqual(['1.234.567', '0', '', ''])
  })

  it('form từ số trong file, nhận ra đã sửa / gõ sai, dựng thân lưu', () => {
    const f = formTu(THON)
    expect(f).toEqual({ pk26: '100', pk27: '', giao: { o_co: ['3', ''], nn_co: ['', ''] } })
    expect(khacForm(f, THON)).toBe(false)
    expect(khacForm({ ...f, pk26: '1.00' }, THON)).toBe(false)             // cùng số, khác cách gõ
    f.giao.nn_co[1] = '2'
    f.pk27 = '50'
    expect(khacForm(f, THON)).toBe(true)
    expect(saiForm(f)).toBe(false)
    expect(thanNhapTay('An Đức', f)).toEqual({ thon: 'An Đức', phan_khai_2026: 100, phan_khai_2027: 50,
      ban_giao: { o_co: { giao_gcn: 3, giao_don: null }, nn_co: { giao_gcn: null, giao_don: 2 } } })
    expect(conLai(THON.dong[1], f)).toBe(3)
    f.giao.o_co[0] = 'ba'
    expect(saiForm(f)).toBe(true)
    expect(khacForm(f, THON)).toBe(true)
    expect(thanNhapTay('An Đức', f)).toBeNull()
    expect(conLai(THON.dong[0], f)).toBe(10)                               // ô gõ sai coi như 0
  })
})
