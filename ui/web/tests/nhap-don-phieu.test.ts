// Phiếu kê thửa của trang Nhập đơn (24/11/2026 — components/nhap_don/phieu-ke-thua.ts): áp các dòng đã đọc / soát vào form (đơn một thửa,
// nhiều thửa, đổi mẫu, đơn đã lưu đang sửa), ô đọc không chắc thôi tô khi người nhập sửa, số dòng theo số trang.
import { describe, expect, it } from 'vitest'
import { type DongThua, dongTrong, type MaMau } from '../src/components/nhap_don/don'
import { apDungPhieu, cauDeThua, type DongPhieu, type FormPhieu, nghiNgo, soDong } from '../src/components/nhap_don/phieu-ke-thua'

function form(mau: MaMau, bang: Partial<DongThua>[] = [], dangSua = false) {
  const f = { mau, to: '', thua: '', bang: bang.map(r => ({ ...dongTrong(), ...r })) }
  const diaChi: DongThua[] = []
  const o: FormPhieu = {
    f, dangSua,
    themDong: () => { f.bang.push({ ...dongTrong(), dia_chi: 'Thôn Một' }); return f.bang[f.bang.length - 1]! },
    dienDiaChiDong: r => { if (r.dia_chi) return false; r.dia_chi = 'Thôn Một'; diaChi.push(r); return true },
  }
  return { f, o, diaChi }
}
const d = (to: string, thua: string) => ({ to, thua })

describe('áp phiếu vào đơn (apDungPhieu)', () => {
  it('một dòng, đơn một thửa → ô Tờ / Thửa của đơn (bỏ khoảng trắng)', () => {
    const { f, o } = form('dat_o')
    expect(apDungPhieu(o, [d(' 12 ', '345')]).cau).toBe('Đã điền tờ 12, thửa 345 vào đơn.')
    expect([f.mau, f.to, f.thua]).toEqual(['dat_o', '12', '345'])
  })

  it('nhiều dòng, đơn một thửa → Nông nghiệp nhiều thửa, điền dòng trống trước rồi thêm dòng; dòng thiếu tờ / thửa không áp', () => {
    const { f, o, diaChi } = form('nn1', [{ to: '1', thua: '1' }, {}, { dia_chi: 'Thôn Hai' }])
    const r = apDungPhieu(o, [d('2', '5'), d('', '6'), d('3', '7'), d('4', '8')])
    expect(r).toEqual({ them: 3, trung: 0, doiMau: true, cau: 'Đã thêm 3 thửa vào bảng các thửa — đơn chuyển sang Nông nghiệp nhiều thửa.' })
    expect(f.mau).toBe('nnN')
    expect(f.bang.map(x => [x.to, x.thua, x.dia_chi])).toEqual([['1', '1', ''], ['2', '5', 'Thôn Một'], ['3', '7', 'Thôn Hai'], ['4', '8', 'Thôn Một']])
    expect(diaChi).toHaveLength(1)                                 // dòng đã có địa chỉ giữ nguyên; dòng thêm mới điền sẵn ở themDong
  })

  it('đơn nhiều thửa: bỏ thửa đã có trong bảng (cả trùng trong phiếu)', () => {
    const { f, o } = form('nnN', [{ to: '2', thua: '5' }])
    const r = apDungPhieu(o, [d('2', '5'), d('9', '1'), d('9', '1')])
    expect([r.them, r.trung, r.doiMau]).toEqual([1, 2, false])
    expect(r.cau).toBe('Đã thêm 1 thửa vào bảng các thửa — bỏ 2 thửa đã có trong bảng.')
    expect(f.bang.map(x => `${x.to}/${x.thua}`)).toEqual(['2/5', '9/1'])
  })

  it('đơn đã lưu đang sửa (một thửa): một dòng thì điền, nhiều dòng không đổi được mẫu; không dòng nào đủ → báo', () => {
    const { f, o } = form('nn1', [], true)
    expect(() => apDungPhieu(o, [d('1', '2'), d('3', '4')])).toThrow(/không đổi được sang đơn nhiều thửa/)
    expect(f.mau).toBe('nn1')
    apDungPhieu(o, [d('1', '2')])
    expect([f.to, f.thua]).toEqual(['1', '2'])
    expect(() => apDungPhieu(o, [d('', '2'), d('1', ' ')])).toThrow(/Chưa có dòng nào đủ/)
  })
})

describe('hỏi lại trước khi đè thửa đơn đang có (cauDeThua — kiểm chéo #713)', () => {
  it('đơn một thửa đã có tờ / thửa: phiếu một dòng khác thì hỏi, trùng thì không', () => {
    const { f, o } = form('dat_o')
    expect(cauDeThua(o, [d('5', '6')])).toBe('')                    // đơn chưa có thửa
    Object.assign(f, { to: '1', thua: '2' })
    expect(cauDeThua(o, [d('5', '6')])).toBe('Đơn đang có tờ 1, thửa 2 — áp dụng sẽ thay bằng tờ 5, thửa 6.')
    expect(cauDeThua(o, [d(' 1', '2 ')])).toBe('')
    Object.assign(f, { to: '', thua: '9' })                        // mới gõ một ô cũng hỏi
    expect(cauDeThua(o, [d('5', '6')])).toMatch(/^Đơn đang có tờ …, thửa 9/)
    expect(cauDeThua(o, [d('', '6')])).toBe('')                     // không dòng nào đủ: apDungPhieu tự báo
  })
  it('đơn một thửa đã có thửa + phiếu nhiều dòng: hỏi (chuyển nhiều thửa); đơn đã lưu đang sửa / đơn nhiều thửa: không hỏi', () => {
    const { f, o } = form('nn1')
    Object.assign(f, { to: '1', thua: '2' })
    expect(cauDeThua(o, [d('5', '6'), d('7', '8')])).toMatch(/chuyển đơn sang Nông nghiệp nhiều thửa/)
    expect(cauDeThua({ ...o, dangSua: true }, [d('5', '6'), d('7', '8')])).toBe('')
    expect(cauDeThua(form('nnN', [{ to: '1', thua: '2' }]).o, [d('5', '6')])).toBe('')
  })
})

describe('ô đọc không chắc, số dòng', () => {
  it('nghiNgo: chỉ ô máy báo không chắc và còn đúng chữ đã đọc', () => {
    const goc: DongPhieu = { trang: 1, stt: 2, to: '1?', thua: '5', nghi: ['to'] }
    expect(nghiNgo({ ...goc }, goc, 'to')).toBe(true)
    expect(nghiNgo({ ...goc }, goc, 'thua')).toBe(false)
    expect(nghiNgo({ ...goc, to: '17' }, goc, 'to')).toBe(false)
    expect(nghiNgo(goc, undefined, 'to')).toBe(false)
  })
  it('soDong theo số trang như máy chủ (15 + 18 mỗi trang sau)', () => {
    expect([soDong(1), soDong(2), soDong(0)]).toEqual([15, 33, 15])
  })
})
