// Logic phía trình duyệt của Chia phiên / Gộp bảng trả về (trang Rà soát OCR).
import { describe, expect, it } from 'vitest'
import { chiaDeu, chonCua, conThieu, datHetThem, datHetXoa, demGiao, locO, tabDau, thieuTheoTab, giaTriSau, KHONG_GIAO, layHetTheo, loiGiao, soPhanToiDa, tenPhan, thanGiao, themKhong, tomTatGhi,
  type HoSoChia, type KetQuaSo, type OGop } from '../src/components/ra_soat_ocr/chia-gop'

const hs = (ma: string, so_dong: number, chua = so_dong): HoSoChia => ({ ma, so_dong, chua })

describe('chia phiên', () => {
  it('chia đều theo thứ tự bảng, mỗi người một khúc liền nhau, cân theo số dòng', () => {
    const ds = [hs('A', 2), hs('B', 2), hs('C', 2), hs('D', 2), hs('E', 2), hs('F', 2)]
    expect(chiaDeu(ds, 2, false)).toEqual({ A: 0, B: 0, C: 0, D: 1, E: 1, F: 1 })
    expect(chiaDeu(ds, 3, false)).toEqual({ A: 0, B: 0, C: 1, D: 1, E: 2, F: 2 })
    expect(chiaDeu([hs('A', 8), hs('B', 1), hs('C', 1), hs('D', 2)], 2, false)).toEqual({ A: 0, B: 1, C: 1, D: 1 })    // hồ sơ nặng đứng riêng
    expect(chiaDeu(ds, 1, false)).toEqual({ A: 0, B: 0, C: 0, D: 0, E: 0, F: 0 })
  })

  it('chỉ giao hồ sơ còn dòng Chưa kiểm; số người nhiều hơn số hồ sơ thì có người trống', () => {
    const ds = [hs('A', 3, 0), hs('B', 2, 2), hs('C', 2, 1), hs('D', 4, 0)]
    expect(chiaDeu(ds, 2, true)).toEqual({ A: KHONG_GIAO, B: 0, C: 1, D: KHONG_GIAO })
    const gan = chiaDeu([hs('A', 1), hs('B', 1)], 3, false)
    expect(gan).toEqual({ A: 0, B: 1 })
    expect(loiGiao(3, [hs('A', 1), hs('B', 1)], gan)).toBe('Phần 3 chưa có hồ sơ nào — giao hồ sơ hoặc giảm số phần.')
    expect(chiaDeu(ds, 0, false)).toEqual({ A: KHONG_GIAO, B: KHONG_GIAO, C: KHONG_GIAO, D: KHONG_GIAO })
  })

  it('phiên đã kiểm hết: "chỉ hồ sơ còn dòng Chưa kiểm" không giao được gì, chia theo mọi dòng thì đều', () => {
    const ds = [hs('A', 11, 0), hs('B', 11, 0), hs('C', 15, 0), hs('D', 6, 0)]
    expect(Object.values(chiaDeu(ds, 2, true))).toEqual([KHONG_GIAO, KHONG_GIAO, KHONG_GIAO, KHONG_GIAO])
    expect(chiaDeu(ds, 2, false)).toEqual({ A: 0, B: 0, C: 1, D: 1 })
    expect(soPhanToiDa(ds, true)).toBe(1)
    expect(soPhanToiDa(ds, false)).toBe(4)
    expect(soPhanToiDa([hs('A', 2, 1), hs('B', 3, 0)], true)).toBe(1)
    expect(soPhanToiDa([], false)).toBe(1)
  })

  it('đếm, câu chặn nút Chia, thân gửi theo tên phần', () => {
    const ds = [hs('A', 2, 1), hs('B', 3, 3), hs('C', 1, 0)]
    const gan = { A: 0, B: 1, C: KHONG_GIAO }
    expect(demGiao(ds, gan, 2)).toEqual([{ hoSo: 1, dong: 2, chua: 1 }, { hoSo: 1, dong: 3, chua: 3 }])
    expect(loiGiao(2, ds, { A: KHONG_GIAO, B: KHONG_GIAO, C: KHONG_GIAO })).toBe('Chưa giao hồ sơ nào.')
    expect(loiGiao(2, ds, gan)).toBe('')
    expect(tenPhan(0)).toBe('Phần 1')
    expect(thanGiao(2, ds, gan)).toEqual([{ ten: 'Phần 1', ma: ['A'] }, { ten: 'Phần 2', ma: ['B'] }])
  })
})

function o(khoa: string, id: string, loai: OGop['loai'], chon: string | null, ban: Record<string, string>, goc = 'g', chinh = 'g'): OGop {
  return { khoa, id, ma: id.split('#')[0]!, cot: 'H · Họ và tên', goc, chinh, ban, loai, chon }
}
const KQ: KetQuaSo = {
  token: 't', phien: 'p', bang: 'ra_soat.xlsx', nguon: [{ ma: 'b0', nhan: 'An' }, { ma: 'b1', nhan: 'Bình' }], so_thang: false,
  o: [o('o|X#1|H', 'X#1', 'tu_gop', 'b0', { b0: 'a' }), o('o|X#2|H', 'X#2', 'xung_dot', null, { b0: 'a', b1: 'b' }),
    o('o|Y#1|H', 'Y#1', 'xung_dot', null, { b1: 'b' }, 'g', 'm'), o('o|Z#1|H', 'Z#1', 'tu_gop', 'b1', { b1: 'z' })],
  them: [{ khoa: 'them|0', nguon: 'b0', nguoi: 'An', id: 'X#tay1', ma: 'X', trang_thai: 'Đã kiểm', o: [] }],
  xoa: [{ khoa: 'xoa|Z#1', id: 'Z#1', ma: 'Z', ten: '', nguoi: ['Bình'], chinh_da_sua: false, ly_do: '', chon: 'xoa' },
    { khoa: 'xoa|Y#2', id: 'Y#2', ma: 'Y', ten: '', nguoi: ['Bình'], chinh_da_sua: true, ly_do: '', chon: null }],
  canh_bao: [], thong_ke: { tu_gop: 2, xung_dot: 2, them: 1, xoa: 2 },
}

describe('gộp bảng trả về', () => {
  it('lựa chọn có hiệu lực: người dùng chọn đè mặc định; xung đột chưa chọn thì chưa ghi được', () => {
    expect(chonCua(KQ.o[0]!, {})).toBe('b0')
    expect(chonCua(KQ.o[0]!, { 'o|X#1|H': 'chinh' })).toBe('chinh')
    expect(chonCua(KQ.o[1]!, {})).toBeNull()
    expect(conThieu(KQ, {})).toBe(3)
    expect(conThieu(KQ, { 'o|X#2|H': 'b1', 'o|Y#1|H': 'goc', 'xoa|Y#2': 'giu' })).toBe(0)
    expect(themKhong(KQ.them[0]!, {})).toBe(true)
    expect(themKhong(KQ.them[0]!, { 'them|0': false })).toBe(false)
  })

  it('"lấy hết theo": chỉ ô xung đột, chỉ ô nguồn đó có giá trị; gốc / bảng chính thì ô nào cũng lấy', () => {
    expect(layHetTheo(KQ, {}, 'b0')).toEqual({ 'o|X#2|H': 'b0' })
    expect(layHetTheo(KQ, { 'o|X#2|H': 'b0' }, 'b1')).toEqual({ 'o|X#2|H': 'b1', 'o|Y#1|H': 'b1' })
    expect(layHetTheo(KQ, {}, 'chinh')).toEqual({ 'o|X#2|H': 'chinh', 'o|Y#1|H': 'chinh' })
  })

  it('giá trị sau khi ghi và tóm tắt: giữ bảng chính không tính là sửa, ô của dòng sẽ xóa không tính', () => {
    expect(giaTriSau(KQ.o[2]!, {})).toBeNull()
    expect(giaTriSau(KQ.o[2]!, { 'o|Y#1|H': 'goc' })).toBe('g')
    expect(giaTriSau(KQ.o[2]!, { 'o|Y#1|H': 'chinh' })).toBe('m')
    expect(giaTriSau(KQ.o[2]!, { 'o|Y#1|H': 'b1' })).toBe('b')
    expect(tomTatGhi(KQ, { 'o|X#2|H': 'b1', 'o|Y#1|H': 'chinh', 'xoa|Y#2': 'giu' })).toEqual({ o: 2, them: 1, xoa: 1 })
    expect(tomTatGhi(KQ, { 'o|X#2|H': 'goc', 'o|Y#1|H': 'b1', 'xoa|Y#2': 'xoa', 'xoa|Z#1': 'giu', 'them|0': false })).toEqual({ o: 3, them: 0, xoa: 1 })
  })
  it('tab: lọc ô theo loại, số chỗ chưa chọn từng tab, tab mở đầu', () => {
    expect(locO(KQ.o, 'tat_ca')).toHaveLength(4)
    expect(locO(KQ.o, 'xung_dot').map(o => o.id)).toEqual(['X#2', 'Y#1'])
    expect(locO(KQ.o, 'tu_gop').map(o => o.id)).toEqual(['X#1', 'Z#1'])
    expect(thieuTheoTab(KQ, {})).toEqual({ o: 2, them: 0, xoa: 1 })
    expect(thieuTheoTab(KQ, { 'o|X#2|H': 'b1', 'o|Y#1|H': 'goc' })).toEqual({ o: 0, them: 0, xoa: 1 })
    expect(tabDau(KQ, {})).toBe('o')
    expect(tabDau(KQ, { 'o|X#2|H': 'b1', 'o|Y#1|H': 'goc' })).toBe('xoa')                    // ô đã chọn hết, còn dòng xóa chưa chọn
    expect(tabDau({ ...KQ, o: [], xoa: [] }, {})).toBe('them')                              // không còn chỗ phải chọn: tab đầu tiên có dòng
    expect(tabDau({ ...KQ, o: [], them: [], xoa: [] }, {})).toBe('o')
  })

  it('đặt hết: Thêm hết / Bỏ hết, Xóa hết / Giữ hết (dòng không xóa được luôn Giữ)', () => {
    expect(datHetThem(KQ, { x: 'y' }, false)).toEqual({ x: 'y', 'them|0': false })
    expect(datHetThem(KQ, { 'them|0': false }, true)).toEqual({ 'them|0': true })
    expect(datHetXoa(KQ, {}, 'giu')).toEqual({ 'xoa|Z#1': 'giu', 'xoa|Y#2': 'giu' })
    const khoa = { ...KQ, xoa: [{ ...KQ.xoa[0]!, ly_do: 'dòng cuối của hồ sơ' }, KQ.xoa[1]!] }
    expect(datHetXoa(khoa, {}, 'xoa')).toEqual({ 'xoa|Z#1': 'giu', 'xoa|Y#2': 'xoa' })
  })
})
