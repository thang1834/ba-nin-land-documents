// Lưới nhiều thửa — bôi đen khối ô để sửa nhiều dòng (27/11/2026): bo-cuc.ts laNhieuO, trongVung, oCuaVung, ghiVung, chepVung, moRongVung.
import { describe, expect, it } from 'vitest'
import {
  chepVung, COT_THUA, ghiVung, laNhieuO, moRongVung, oCuaVung, tachDan, trongVung, type VungO,
} from '../src/components/nhap_don/bo-cuc'
import { dongTrong, type DongThua } from '../src/components/nhap_don/don'

const THU_TU = [...COT_THUA]                    // thua, to, pl, dia_chi, dien_tich, loai_dat, thoi_han, nguon_goc
const dong = (thua: string, to: string, them: Partial<DongThua> = {}): DongThua => ({ ...dongTrong(), thua, to, ...them })
const bang = () => [dong('1', '5', { thoi_han: 'Lâu dài' }), dong('2', '5'), dong('3', '6', { nguon_goc: 'a\tb "c"' }), dong('', '')]

describe('khối ô', () => {
  const v: VungO = { dau: { dong: 2, cot: 'to' }, cuoi: { dong: 0, cot: 'dia_chi' } }      // kéo ngược lên, qua cột PL
  it('một ô không phải khối; biên theo thứ tự cột đang bày, cả khi kéo ngược', () => {
    expect(laNhieuO(null)).toBe(false)
    expect(laNhieuO({ dau: { dong: 1, cot: 'to' }, cuoi: { dong: 1, cot: 'to' } })).toBe(false)
    expect(laNhieuO(v)).toBe(true)
    expect([trongVung(v, THU_TU, 0, 'to'), trongVung(v, THU_TU, 1, 'pl'), trongVung(v, THU_TU, 2, 'dia_chi'), trongVung(v, THU_TU, 3, 'to'),
      trongVung(v, THU_TU, 1, 'thua')]).toEqual([true, true, true, false, false])
    // cột đổi chỗ: Địa chỉ đứng trước Thửa → khối Tờ..Địa chỉ không còn gồm PL
    const khac: typeof THU_TU = ['dia_chi', 'thua', 'to', 'pl', 'dien_tich', 'loai_dat', 'thoi_han', 'nguon_goc']
    expect(trongVung(v, khac, 1, 'thua')).toBe(true)
    expect(trongVung(v, khac, 1, 'pl')).toBe(false)
  })
  it('các ô sửa được bỏ cột PL, dòng ngoài bảng', () => {
    expect(oCuaVung(v, THU_TU, 2).map(o => `${o.dong}${o.cot}`)).toEqual(['0to', '0dia_chi', '1to', '1dia_chi'])
  })
  it('ghi một giá trị cho cả khối (xóa = ghi rỗng)', () => {
    const b = bang()
    const k: VungO = { dau: { dong: 0, cot: 'thoi_han' }, cuoi: { dong: 2, cot: 'thoi_han' } }
    expect(ghiVung(b, k, THU_TU, '50 năm')).toEqual([0, 1, 2])
    expect(b.map(r => r.thoi_han)).toEqual(['50 năm', '50 năm', '50 năm', ''])
    ghiVung(b, { dau: { dong: 1, cot: 'thua' }, cuoi: { dong: 2, cot: 'pl' } }, THU_TU, '')
    expect(b.map(r => `${r.thua}/${r.to}`)).toEqual(['1/5', '/', '/', '/'])
  })
  it('chép khối dạng bảng Excel (ô có Tab / dấu " bọc ngoặc kép) — tachDan đọc lại đúng', () => {
    const b = bang()
    const k: VungO = { dau: { dong: 0, cot: 'thua' }, cuoi: { dong: 2, cot: 'nguon_goc' } }
    const chu = chepVung(b, k, THU_TU)
    expect(chu.split('\n')[0]).toBe('1\t5\t\t\t\tLâu dài\t')
    expect(chu.split('\n')[2]).toBe('3\t6\t\t\t\t\t"a\tb ""c"""')
    expect(tachDan(chu)[2]).toEqual(['3', '6', '', '', '', '', 'a b "c"'])          // tachDan gọn khoảng trắng trong ô
  })
  it('Shift + mũi tên: dời ô đối diện, bỏ qua PL, kẹp trong bảng', () => {
    const neo = { dong: 1, cot: 'to' as const }
    let k = moRongVung(null, neo, THU_TU, 4, 1, 0)
    expect(k).toEqual({ dau: neo, cuoi: { dong: 2, cot: 'to' } })
    k = moRongVung(k, neo, THU_TU, 4, 0, 1)
    expect(k.cuoi).toEqual({ dong: 2, cot: 'dia_chi' })                             // nhảy qua PL
    k = moRongVung(moRongVung(k, neo, THU_TU, 4, 1, 0), neo, THU_TU, 4, 1, 0)
    expect(k.cuoi.dong).toBe(3)                                                       // dòng cuối, không quá bảng
    expect(moRongVung({ dau: neo, cuoi: { dong: 0, cot: 'thua' } }, neo, THU_TU, 4, -1, -1).cuoi).toEqual({ dong: 0, cot: 'thua' })
  })
})
