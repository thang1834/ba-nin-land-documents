// Nhớ trạng thái trang qua F5 (18/11/2026): bộ lọc ↔ địa chỉ, sessionStorage; đệm ô chưa lưu của Sổ theo dõi; dán khối ô vào lưới Sổ;
// tìm / lọc / trang của bảng dùng chung; lựa chọn Chạy bước (không nhớ các ô làm lại / ghi đè).
import { describe, expect, it } from 'vitest'
import { docNhoLoc } from '../src/components/chung/bang/bang-du-lieu'
import { banDem, boDoiGoc, docDem, soO } from '../src/components/chung/dem-nho'
import { datO, type DemSua } from '../src/components/chung/dem-sua'
import { cauDan, khopDanhMuc, traiKhoi, type CotDan } from '../src/components/chung/luoi-dan'
import { cungQuery, docPhien, ghepQuery, ghiPhien, locSangQuery, locTuQuery, type KhoPhien } from '../src/components/chung/nho-phien'
import { apNhoLuong, banNhoLuong, chonDanhSach, dotGoiY, loiTdpMoi, trangThaiLuong, type TrangThaiLuong } from '../src/components/chay_buoc/trang-thai'
import { tachDan } from '../src/components/nhap_don/bo-cuc'

function khoGia(): KhoPhien & { m: Map<string, string> } {
  const m = new Map<string, string>()
  return { m, getItem: k => m.get(k) ?? null, setItem: (k, v) => { m.set(k, v) }, removeItem: k => { m.delete(k) } }
}

describe('nho-phien: sessionStorage', () => {
  it('ghi / đọc JSON, null là xóa khóa; kho hỏng / bị chặn không ném lỗi', () => {
    const kho = khoGia()
    expect(ghiPhien('a', { x: 1 }, kho)).toBe(true)
    expect(docPhien('a', kho)).toEqual({ x: 1 })
    expect(ghiPhien('a', null, kho)).toBe(true)
    expect(kho.m.has('a')).toBe(false)
    kho.m.set('b', '{hỏng')
    expect(docPhien('b', kho)).toBeNull()
    const chan: KhoPhien = { getItem: () => { throw new Error('x') }, setItem: () => { throw new Error('đầy') }, removeItem: () => {} }
    expect(docPhien('a', chan)).toBeNull()
    expect(ghiPhien('a', 1, chan)).toBe(false)
    expect(ghiPhien('a', 1, null)).toBe(false)
  })
})

describe('nho-phien: bộ lọc ↔ địa chỉ', () => {
  const MD = { sheet: '', gcn: '(tất cả)', tim: '', canh_bao: false, trang: 1, sap: '', giam: false }

  it('chỉ ghi khóa khác mặc định; đọc lại đúng kiểu', () => {
    const gt = { ...MD, gcn: 'Đã nộp', tim: 'nguyễn', canh_bao: true, trang: 3, sap: 'Chủ sử dụng', giam: true }
    const q = locSangQuery(gt, MD)
    expect(q).toEqual({ gcn: 'Đã nộp', tim: 'nguyễn', canh_bao: '1', trang: '3', sap: 'Chủ sử dụng', giam: '1' })
    expect(locTuQuery(q, MD)).toEqual({ gcn: 'Đã nộp', tim: 'nguyễn', canh_bao: true, trang: 3, sap: 'Chủ sử dụng', giam: true })
    expect(locSangQuery(MD, MD)).toEqual({})
  })

  it('không có khóa nào → null; số trang hỏng bỏ; mảng lấy phần tử đầu; khóa lạ bỏ qua', () => {
    expect(locTuQuery({ tab: 'x' }, MD)).toBeNull()
    expect(locTuQuery(null, MD)).toBeNull()
    expect(locTuQuery({ trang: '0' }, MD)).toBeNull()
    expect(locTuQuery({ trang: 'abc', tim: ['a', 'b'] }, MD)).toEqual({ tim: 'a' })
  })

  it('ghép query: giữ khóa của trang khác, thay khóa bộ lọc; so query không theo thứ tự khóa', () => {
    const moi = ghepQuery({ tab: 'x', tim: 'cũ', trang: '4' }, { tim: 'mới' }, MD)
    expect(moi).toEqual({ tab: 'x', tim: 'mới' })
    expect(cungQuery({ a: '1', b: '2' }, { b: '2', a: '1' })).toBe(true)
    expect(cungQuery({ a: '1' }, { a: '1', b: '2' })).toBe(false)
  })
})

describe('dem-nho: đệm ô chưa lưu của Sổ theo dõi qua F5', () => {
  const K = 'Mã tờ-thửa'
  const dong = (ma: string, ghiChu: string) => ({ [K]: ma, 'Ghi chú': ghiChu, 'Xác minh chủ': '' })

  it('ghi bản nhớ bỏ sheet rỗng, đọc lại đúng đệm; bản hỏng / lạ bị bỏ', () => {
    const dem: DemSua = {}
    datO(dem, '1_1', dong('1_1', 'cũ'), 'Ghi chú', 'mới')
    const ban = banDem({ 'PHÂN LOẠI': dem, 'HỒ SƠ OCR': {} })
    expect(Object.keys(ban!)).toEqual(['PHÂN LOẠI'])
    expect(docDem(JSON.parse(JSON.stringify(ban)))).toEqual({ 'PHÂN LOẠI': dem })
    expect(banDem({ a: {} })).toBeNull()
    expect(docDem('hỏng')).toEqual({})
    expect(docDem({ s: { '1_1': { dong: {}, o: { c: { goc: 1, moi: 'x' } } }, '': { dong: {}, o: {} }, '2_2': 'x' } })).toEqual({})
    expect(soO({ a: dem, b: { ...dem } })).toBe(2)
  })

  it('đọc lại: ô của dòng đang hiện mà sổ đã đổi khác gốc thì bỏ (đếm); sổ đã mang giá trị mới thì rời đệm; dòng không hiện giữ', () => {
    const dem: DemSua = {}
    datO(dem, '1_1', dong('1_1', 'cũ'), 'Ghi chú', 'tôi gõ')
    datO(dem, '2_2', dong('2_2', 'cũ'), 'Ghi chú', 'đã ghi')
    datO(dem, '3_3', dong('3_3', 'cũ'), 'Ghi chú', 'trang khác')
    const bo = boDoiGoc(dem, [dong('1_1', 'người khác sửa'), dong('2_2', 'đã ghi')], K)
    expect(bo).toBe(1)
    expect(Object.keys(dem)).toEqual(['3_3'])
  })
})

describe('luoi-dan: dán khối ô vào lưới Sổ theo dõi', () => {
  const COT: CotDan[] = [{ khoa: 'A' }, { khoa: 'B', luaChon: ['Đã thu', 'Chưa thu'] }, { khoa: 'C' }]

  it('trải sang các cột sửa được (bỏ cột chỉ đọc giữa chừng), xuống các dòng đang có; thừa thì đếm', () => {
    const khoi = tachDan('a1\tđã thu\tc1\tthừa\na2\tchưa thu\tc2\n')
    const kq = traiKhoi(khoi, 4, 6, 'A', COT)
    expect(kq.o).toEqual([
      { dong: 4, cot: 'A', moi: 'a1' }, { dong: 4, cot: 'B', moi: 'Đã thu' }, { dong: 4, cot: 'C', moi: 'c1' },
      { dong: 5, cot: 'A', moi: 'a2' }, { dong: 5, cot: 'B', moi: 'Chưa thu' }, { dong: 5, cot: 'C', moi: 'c2' },
    ])
    expect(kq.ngoaiBang).toBe(1)
    const het = traiKhoi(khoi, 5, 6, 'B', COT)                  // từ cột B: cột C nhận cột thứ hai, dòng 6 không có
    expect(het.o.map(o => `${o.dong}${o.cot}=${o.moi}`)).toEqual(['5C=đã thu'])
    expect(het.boDanhMuc).toBe(1)                               // "a1" không có trong danh mục cột B
    expect(het.ngoaiBang).toBe(2 + 3)
  })

  it('dòng chỉ đọc (không có Mã tờ-thửa) bỏ qua; cột đầu không sửa được → không dán', () => {
    const kq = traiKhoi([['x', ''], ['y', '']], 0, 5, 'A', COT, i => i === 0)
    expect(kq.o.map(o => o.dong)).toEqual([1, 1])
    expect(traiKhoi([['x', 'y']], 0, 5, 'Z', COT).o).toEqual([])
  })

  it('ô chọn khớp danh mục không phân biệt hoa / thường; trống là xóa; câu báo', () => {
    expect(khopDanhMuc(' đã THU ', ['Đã thu'])).toBe('Đã thu')
    expect(khopDanhMuc('', ['Đã thu'])).toBe('')
    expect(khopDanhMuc('khác', ['Đã thu'])).toBeNull()
    expect(cauDan({ o: [{ dong: 0, cot: 'A', moi: '' }], boDanhMuc: 0, ngoaiBang: 0 })).toBe('Đã dán 1 ô')
    expect(cauDan({ o: [], boDanhMuc: 2, ngoaiBang: 1 })).toContain('bỏ 2 ô không có trong danh mục')
  })
})

describe('bang-du-lieu: nhớ tìm / lọc / trang (nhoLoc)', () => {
  it('chỉ giữ lọc của cột có lọc, trang ≥ 0, cỡ trang hợp lệ', () => {
    expect(docNhoLoc({ tim: 'x', loc: [{ id: 'thon', value: ['A'] }, { id: 'la', value: 'y' }, { id: 'thon2', value: 3 }], trang: 2, co_trang: 20 },
      ['thon', 'thon2'])).toEqual({ tim: 'x', loc: [{ id: 'thon', value: ['A'] }], trang: 2, coTrang: 20 })
    expect(docNhoLoc({ trang: -1, co_trang: 7 }, [])).toEqual({ tim: '', loc: [], trang: 0 })
    expect(docNhoLoc('hỏng', [])).toBeNull()
  })
})

describe('chay_buoc: lựa chọn nhớ qua F5', () => {
  const sach = (): TrangThaiLuong => JSON.parse(JSON.stringify(trangThaiLuong('ocr'))) as TrangThaiLuong

  it('không nhớ Ép chạy lại, Kể cả đã làm, OCR lại, Chỉ tạo lại bảng, số / ngày Thông báo', () => {
    const t = sach()
    Object.assign(t.ts, { ghi_de: true, ke_ca_da_lam: true, ocr_lai: ['GCN1'], che_do4: 'tao_lai', tb_so5: 12, tb_ngay5: '2026-11-18',
      workers: 4, engine: 'tesseract', thon5: ['Chợ Sa'] })
    t.buoc = 5
    const ban = banNhoLuong(t)
    const ts = ban.ts as Record<string, unknown>
    for (const k of ['ghi_de', 'ke_ca_da_lam', 'ocr_lai', 'che_do4', 'tb_so5', 'tb_ngay5']) expect(k in ts).toBe(false)
    const lai = apNhoLuong(sach(), JSON.parse(JSON.stringify({ ...ban, ts: { ...ts, ghi_de: true, ocr_lai: ['X'] } })))
    expect(lai.buoc).toBe(5)
    expect(lai.ts.workers).toBe(4)
    expect(lai.ts.engine).toBe('tesseract')
    expect(lai.ts.thon5).toEqual(['Chợ Sa'])
    expect(lai.ts.ghi_de).toBe(false)
    expect(lai.ts.ocr_lai).toEqual([])
    expect(lai.ts.che_do4).toBe('moi')
  })

  it('bản nhớ sai kiểu / hỏng: giữ mặc định', () => {
    const t = apNhoLuong(sach(), { buoc: 'năm', ts: { workers: 'nhiều', sap_xep: 1, thon5: [1, 2], phien5: 'ocr_a', lạ: 1 } })
    expect(t.buoc).toBe(4)
    expect(t.ts.workers).toBeNull()
    expect(t.ts.sap_xep).toBe(true)
    expect(t.ts.thon5).toBeNull()
    expect(t.ts.phien5).toBe('ocr_a')
    expect(apNhoLuong(sach(), 'hỏng').buoc).toBe(4)
  })

  it('bản nhớ cũ còn các ô đã bỏ (phiên, Khác…): bỏ qua, không hỏng', () => {
    const t = apNhoLuong(sach(), { chonPhien: 'p1', maMoi: 'x', chonSau: 'y', tdpGo: 'z', tdpChon: 'Khác…' })
    expect(t).not.toHaveProperty('chonPhien')
    expect(chonDanhSach([{ tdp: 'A' }, { tdp: 'B' }], t.tdpChon)).toBeNull()
  })
})

describe('trang Excel: danh sách phân loại để làm việc (22/11/2026)', () => {
  const [a, b] = [{ tdp: 'Bích Động', phien: 'p1' }, { tdp: 'Dục Quang', phien: 'p2' }]

  it('một danh sách thì dùng luôn; nhiều tổ thì theo ô Tổ dân phố, chưa chọn thì không tự chọn; chưa đọc xong thì chưa có', () => {
    expect(chonDanhSach([a], '')).toBe(a)
    expect(chonDanhSach([a], 'tổ cũ')).toBe(a)
    expect(chonDanhSach([a, b], '')).toBeNull()
    expect(chonDanhSach([a, b], 'Dục Quang')).toBe(b)
    expect(chonDanhSach([], '')).toBeNull()
    expect(chonDanhSach(undefined, 'Bích Động')).toBeNull()
  })

  it('28/11/2026: tổ dân phố mới — mã phiên gợi ý theo tên, lý do chưa chạy được (thiếu, trùng tên tổ, trùng mã của tổ khác)', () => {
    expect(dotGoiY('Bích Động')).toBe('buoc_1_bich_dong')
    expect(dotGoiY('  TDP số 5 / Đông ')).toBe('buoc_1_tdp_so_5_dong')
    expect(dotGoiY('—')).toBe('')
    const ds = [{ ...a, co: true }, { ...b, co: true }]
    expect(loiTdpMoi({ ten: ' ', dot: 'x' }, ds)).toBe('Gõ tên tổ dân phố mới.')
    expect(loiTdpMoi({ ten: 'Thôn C', dot: '' }, ds)).toBe('Gõ mã phiên của danh sách mới.')
    expect(loiTdpMoi({ ten: 'bích  động', dot: 'p9' }, ds)).toContain('Tổ "Bích Động" đã có danh sách phân loại')
    expect(loiTdpMoi({ ten: 'Thôn C', dot: 'p2' }, ds)).toBe('Mã phiên "p2" là danh sách của Dục Quang — đặt mã khác.')
    expect(loiTdpMoi({ ten: 'Thôn C', dot: 'buoc_1_thon_c' }, ds)).toBe('')
    // xã chưa có Bước 1 nào: mục mặc định (co false) không chặn tên / mã
    expect(loiTdpMoi({ ten: 'P', dot: 'buoc_1' }, [{ phien: 'buoc_1', tdp: 'P', co: false }])).toBe('')
  })
})
