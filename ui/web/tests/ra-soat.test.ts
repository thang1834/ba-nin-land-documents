// Logic phía trình duyệt của trang Rà soát OCR (thay phần test AppTest chỉ canh điều hướng / nhãn — 05 mục 10).
import { describe, expect, it } from 'vitest'
import { datNgonNgu } from '../src/ngon-ngu'
import { capNguonGoc, catNhap, vwTheoTu, cauRoiTrang, cDongDon, chiSoDong, chuanNgay, dongConNhap, dongKeId, gioiTinh, layNhap, loc, nhanDong, nhanHoSo, nhapTuDong, phanSua,
  mucGoiYRs, raSoatXong, sauThaoTac, soLocKhac, soOChuaLuu, theoHoSo, thongKe, toThua, ttTuPhim, type DongRs, type KhoNhap,
} from '../src/components/ra_soat_ocr/ra-soat'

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


  it('#1046 đợt 141: nhãn gợi ý cố định theo ngôn ngữ, giá trị giữ nguyên; giá trị lạ nguyên văn', () => {
    expect(mucGoiYRs('Chết')).toEqual({ value: 'Chết', label: 'Chết' })
    datNgonNgu('en')
    expect(mucGoiYRs('Chết')).toEqual({ value: 'Chết', label: 'Deceased' })
    expect(mucGoiYRs('Hộ gia đình')).toEqual({ value: 'Hộ gia đình', label: 'Household' })
    expect(mucGoiYRs('Chưa kiểm')).toEqual({ value: 'Chưa kiểm', label: 'Not checked' })
    expect(mucGoiYRs('Nam')).toEqual({ value: 'Nam', label: 'Male' })
    expect(mucGoiYRs('ONT')).toEqual({ value: 'ONT', label: 'ONT' })
    datNgonNgu('vi')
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
    expect(thongKe(ROWS)).toEqual({ n: 4, da: 1, loai: 1, chua: 2, xong: 2 })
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

  it('đổi loại đất → nguồn gốc cùng cặp: GCN theo ngày cấp D, dòng đơn luôn sổ hồng (21/11/2026)', () => {
    const [DO_CO, DO_KHONG] = ['Công nhận QSDĐ như giao đất có thu tiền sử dụng đất', 'Công nhận QSDĐ như giao đất không thu tiền sử dụng đất']
    const HONG_CO = 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất'
    const HONG_KHONG = 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất'
    const don: Record<string, string> = { Z: 'ont', AB: '', AE: 'CLN', AG: 'x', AJ: 'ODT', AL: '' }
    for (const c of ['Z', 'AE', 'AJ']) capNguonGoc(don, c, true)
    expect([don.AB, don.AG, don.AL]).toEqual([HONG_CO, HONG_KHONG, HONG_CO])          // đơn: sổ hồng, ONT / ODT như nhau
    const g: Record<string, string> = { D: '2005-03-01', Z: 'ONT', AB: '', AE: 'LUC', AG: '' }
    capNguonGoc(g, 'Z', false); capNguonGoc(g, 'AE', false)
    expect([g.AB, g.AG]).toEqual([DO_CO, DO_KHONG])                                      // GCN cấp trước 10/12/2009: sổ đỏ
    const h: Record<string, string> = { ...g, D: '2009-12-10' }
    capNguonGoc(h, 'Z', false); capNguonGoc(h, 'AE', false)
    expect([h.AB, h.AG]).toEqual([HONG_CO, HONG_KHONG])                                  // từ 10/12/2009: sổ hồng
    const k: Record<string, string> = { D: '', Z: 'ONT', AB: 'cũ' }
    capNguonGoc(k, 'Z', false)
    expect(k.AB).toBe('cũ')                                                              // GCN thiếu ngày cấp: để nguyên
    const m: Record<string, string> = { Z: 'ONT' }; capNguonGoc(m, 'Z', true); expect(m).toEqual({ Z: 'ONT' })   // form không có ô AB
    // dòng đơn chưa kiểm: ô nguồn gốc trống hiện sẵn khi nạp; dòng GCN / đã kiểm không đổi
    const c = ['Z', 'AB', 'AE', 'AG']
    expect(nhapTuDong(d('D#1', 'D', 'Chưa kiểm', { la_dong_don: true, Z: 'LUC', AB: '', AE: 'ONT', AG: 'Cha mẹ cho' }), c).o)
      .toEqual({ Z: 'LUC', AB: HONG_KHONG, AE: 'ONT', AG: 'Cha mẹ cho' })
    expect(nhapTuDong(d('D#1', 'D', 'Đã kiểm', { la_dong_don: true, Z: 'LUC', AB: '' }), c).o.AB).toBe('')
    expect(nhapTuDong(d('G#1', 'G', 'Chưa kiểm', { Z: 'LUC', AB: '' }), c).o.AB).toBe('')
  })

  it('dòng đơn: V / W = tờ / thửa trên đơn (T / U), sửa T / U thì V / W đang chép theo đổi cùng (21/11/2026)', () => {
    const c = ['T', 'U', 'V', 'W']
    expect(nhapTuDong(d('D#1', 'D', 'Chưa kiểm', { la_dong_don: true, T: '232', U: '287', V: '', W: '' }), c).o)
      .toEqual({ T: '232', U: '287', V: '232', W: '287' })
    expect(nhapTuDong(d('D#1', 'D', 'Chưa kiểm', { la_dong_don: true, T: '232', U: '287', V: '9', W: '' }), c).o.V).toBe('9')   // đã điền: giữ
    expect(nhapTuDong(d('G#1', 'G', 'Chưa kiểm', { T: '232', U: '287', V: '', W: '' }), c).o.V).toBe('')                        // dòng GCN: không
    const o: Record<string, string> = { T: '233', U: '287', V: '232', W: '287' }
    vwTheoTu(o, 'T', '232')
    expect(o.V).toBe('233')                                                // V đang chép T cũ → theo
    const k: Record<string, string> = { T: '233', U: '1', V: '9', W: '' }
    vwTheoTu(k, 'T', '232'); vwTheoTu(k, 'U', '')
    expect([k.V, k.W]).toEqual(['9', '1'])                                 // V người kiểm tự điền: giữ; W trống: theo
  })

  it('ô X mặc định thôn của phiên: dòng Chưa kiểm mà X không đúng thôn nào trong danh sách (21/11/2026)', () => {
    const x = { ds: ['Thôn An Đức, Xã Cẩm Lý, Thành phố Bắc Ninh', 'Thôn Chợ Sa, Xã Cẩm Lý, Thành phố Bắc Ninh'], phien: 'Thôn An Đức, Xã Cẩm Lý, Thành phố Bắc Ninh' }
    const X = (tt: string, v: string | null, mac = x) => nhapTuDong(d('A#1', 'A', tt, { X: v }), ['H', 'X'], mac).o.X
    expect(X('Chưa kiểm', 'Thôn An Đức, Xã Cẩm Lý, TP Bắc Ninh')).toBe(x.phien)          // chữ máy đọc → thôn của phiên
    expect(X('Chưa kiểm', null)).toBe(x.phien)
    expect(X('Chưa kiểm', x.ds[1])).toBe(x.ds[1])                                          // đã chọn thôn khác: giữ
    expect(X('Đã kiểm', 'An Đức, Cẩm Lý')).toBe('An Đức, Cẩm Lý')                            // dòng đã kiểm: không đổi
    expect(X('Chưa kiểm', 'An Đức, Cẩm Lý', { ...x, phien: '' })).toBe('An Đức, Cẩm Lý')    // phiên không thuộc thôn nào
    expect(nhapTuDong(d('A#1', 'A', 'Chưa kiểm'), ['H'], x).o).toEqual({ H: '' })            // form không có X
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

  it('nhãn Dòng có tờ / thửa (T, U; cả hai trống thì V / W) + "✎ chưa lưu"; nhãn Hồ sơ có "· đã làm" (12/11/2026)', () => {
    expect(toThua(d('A#1', 'A', 'Chưa kiểm', { T: 12, U: '345', V: '75', W: '9' }))).toBe('tờ 12 / thửa 345')
    expect(toThua(d('A#1', 'A', 'Chưa kiểm', { T: '', U: ' ', V: '75', W: 9 }))).toBe('tờ 75 / thửa 9')        // T, U trống → V / W
    expect(toThua(d('A#1', 'A', 'Chưa kiểm', { T: '12', U: '', V: '75', W: '9' }))).toBe('tờ 12')              // không trộn T với W
    expect(toThua(d('A#1', 'A', 'Chưa kiểm', { T: null, U: '', V: '', W: '4' }))).toBe('thửa 4')
    expect(toThua(d('A#1', 'A'))).toBe('')
    // một người nhiều thửa: hai mục hết trùng nhau
    const a = d('A#1', 'A', 'Chưa kiểm', { muc: 'vang', H: 'NGUYỄN VĂN A', T: '12', U: '345' })
    expect(nhanDong(a)).toBe('🟡 A#1 — NGUYỄN VĂN A — tờ 12 / thửa 345 — Chưa kiểm')
    expect(nhanDong({ ...a, _id: 'A#2', U: '346' })).toBe('🟡 A#2 — NGUYỄN VĂN A — tờ 12 / thửa 346 — Chưa kiểm')
    expect(nhanDong(a, true)).toBe('🟡 A#1 — NGUYỄN VĂN A — tờ 12 / thửa 345 — Chưa kiểm ✎ chưa lưu')
    expect(nhanDong(ROWS[2]!, true)).toBe('⚪ B#1 — (chưa có tên) — Đã xem ✎ chưa lưu')
    expect(nhanHoSo('A', [ROWS[0]!, ROWS[1]!], false, true)).toBe('🔴 A — 2 dòng · 1/2 đã kiểm · đã làm')
    expect(nhanHoSo('A', [ROWS[0]!, ROWS[1]!], false)).toBe('🔴 A — 2 dòng · 1/2 đã kiểm')
  })

  it('kho nháp theo dòng: đổi dòng cất ô đã gõ, quay lại còn nguyên; chỉ giữ ô khác bảng; lưu / xóa / trùng bảng thì hết (12/11/2026)', () => {
    const COT = ['H', 'T', 'U']
    const goc = (r: DongRs) => nhapTuDong(r, COT)
    const khoa = (r: DongRs) => `p|b|${r._id}`
    const a = d('A#1', 'A', 'Chưa kiểm', { H: 'NGUYỄN VĂN A', T: '12', U: '345' }), b = d('A#2', 'A', 'Chưa kiểm', { H: 'TRẦN THỊ B', T: '12', U: '7' })
    const kho: KhoNhap = new Map()

    // chưa gõ gì mà đổi dòng: không cất, không đánh dấu
    catNhap(kho, khoa(a), goc(a), goc(a))
    expect(kho.size).toBe(0)
    expect(phanSua(goc(a), goc(a))).toBeNull()

    // gõ dở dòng A (một ô + trạng thái) rồi sang dòng B: cất đúng phần đã gõ
    const dangGo = { o: { ...goc(a).o, U: '346' }, tt: 'Đã kiểm', gc: '' }
    catNhap(kho, khoa(a), dangGo, goc(a))
    expect(kho.get(khoa(a))).toEqual({ o: { U: '346' }, tt: 'Đã kiểm' })
    expect([...dongConNhap(kho, [a, b], khoa, goc)]).toEqual([['A#1', 2]])                // nhãn Dòng + cảnh báo rời trang: A còn 2 ô
    expect(layNhap(kho, khoa(b), goc(b))).toEqual(goc(b))                                 // B không có nháp: form theo bảng

    // trong lúc đó bảng nạp lại, người khác đã sửa ô H của A: quay lại A — ô đã gõ còn nguyên, ô không đụng theo bảng mới
    const aMoi = { ...a, H: 'NGUYỄN VĂN AN' }
    expect([...dongConNhap(kho, [aMoi, b], khoa, goc)]).toEqual([['A#1', 2]])
    expect(layNhap(kho, khoa(a), goc(aMoi))).toEqual({ o: { H: 'NGUYỄN VĂN AN', T: '12', U: '346' }, tt: 'Đã kiểm', gc: '' })
    expect(kho.size).toBe(0)                                                              // mở dòng: nháp về form, rời kho

    // nháp đã trùng bảng (người khác lưu đúng giá trị đó) hoặc dòng không còn trong bảng: không tính là chưa lưu
    catNhap(kho, khoa(a), dangGo, goc(a))
    expect(dongConNhap(kho, [{ ...a, U: '346', _trang_thai: 'Đã kiểm' }, b], khoa, goc).size).toBe(0)
    expect(dongConNhap(kho, [b], khoa, goc).size).toBe(0)

    // quay lại A, gõ về đúng giá trị bảng rồi đi tiếp → bỏ mục; dòng đã xóa khỏi bảng (goc null) → bỏ mục
    catNhap(kho, khoa(a), goc(a), goc(a))
    expect(kho.has(khoa(a))).toBe(false)
    catNhap(kho, khoa(b), { o: { ...goc(b).o, H: 'X' }, tt: 'Chưa kiểm', gc: 'xem lại' }, goc(b))
    expect(kho.get(khoa(b))).toEqual({ o: { H: 'X' }, gc: 'xem lại' })
    catNhap(kho, khoa(b), { o: { ...goc(b).o, H: 'X' }, tt: 'Chưa kiểm', gc: '' }, null)
    expect(kho.size).toBe(0)
  })

  it('câu hỏi rời trang tính mọi dòng còn nháp chưa lưu (12/11/2026)', () => {
    expect(cauRoiTrang([])).toBe('')
    expect(cauRoiTrang([['A#1', 2]])).toBe('Còn 2 ô chưa lưu ở dòng A#1 — rời trang thì các ô này mất.')
    expect(cauRoiTrang([['A#1', 2], ['B#1', 1]])).toBe('Còn 3 ô chưa lưu ở 2 dòng (A#1, B#1) — rời trang thì các ô này mất.')
    expect(cauRoiTrang(['a', 'b', 'c', 'd', 'e', 'f'].map(x => [x, 1] as [string, number])))
      .toBe('Còn 6 ô chưa lưu ở 6 dòng (a, b, c, d, e, …) — rời trang thì các ô này mất.')
  })

  it('rà soát xong: lọc trạng thái mặc định + hết dòng chưa kiểm; số điều kiện lọc khác mặc định (12/11/2026)', () => {
    const macDinh = { tt: ['Chưa kiểm'], ma: '(tất cả)', thieu: false }
    expect(soLocKhac(macDinh)).toBe(0)
    expect(soLocKhac({ ...macDinh, tt: [] })).toBe(1)
    expect(soLocKhac({ tt: ['Chưa kiểm', 'Đã kiểm'], ma: 'A', thieu: true })).toBe(3)
    const xong = thongKe([ROWS[1]!, ROWS[3]!])
    expect(raSoatXong(macDinh, xong)).toBe(true)
    expect(raSoatXong({ ...macDinh, ma: 'A' }, xong)).toBe(true)                 // lọc thêm mã hồ sơ: cả bảng vẫn đã xong
    expect(raSoatXong({ ...macDinh, tt: ['Đã kiểm'] }, xong)).toBe(false)        // lọc khác mặc định mà không khớp → câu cũ
    expect(raSoatXong({ ...macDinh, tt: [] }, xong)).toBe(false)
    expect(raSoatXong(macDinh, thongKe(ROWS))).toBe(false)                       // còn dòng chưa kiểm (kể cả trạng thái lạ)
    expect(raSoatXong(macDinh, thongKe([]))).toBe(false)                         // bảng không có dòng
  })

  it('phím Alt+1 / 2 / 3 = Chưa kiểm / Đã kiểm / Loại bỏ theo thứ tự ba nút; kèm phím khác hoặc đang gõ dấu thì bỏ qua (12/11/2026)', () => {
    const p = (code: string, kw: Partial<Record<'altKey' | 'ctrlKey' | 'metaKey' | 'shiftKey' | 'isComposing', boolean>> = {}) =>
      ttTuPhim({ altKey: true, ctrlKey: false, metaKey: false, shiftKey: false, isComposing: false, code, ...kw })
    expect([p('Digit1'), p('Digit2'), p('Digit3')]).toEqual(['Chưa kiểm', 'Đã kiểm', 'Loại bỏ'])
    expect([p('Digit4'), p('Digit0'), p('Numpad1'), p('KeyA'), p('Enter')]).toEqual([null, null, null, null, null])
    expect(p('Digit1', { altKey: false })).toBeNull()
    expect(p('Digit2', { ctrlKey: true })).toBeNull()                            // AltGr trên Windows = Ctrl+Alt
    expect(p('Digit2', { metaKey: true })).toBeNull()
    expect(p('Digit3', { shiftKey: true })).toBeNull()
    expect(p('Digit1', { isComposing: true })).toBeNull()
  })
})

describe('cDongDon — C của dòng đơn ĐKĐĐ (19/11/2026: CHUACOGIAY_<mã xã>_<V>_<W>, thiếu V / W thì T / U, như don_dkdd.c_dong)', () => {
  it('V, W đủ → theo V/W; thiếu một → T/U; thiếu cả hai cặp hoặc mã xã → trống', () => {
    expect(cDongDon('07519', { T: '5', U: '6', V: '135', W: '23' })).toBe('CHUACOGIAY_07519_135_23')
    expect(cDongDon('07519', { T: '5', U: '6', V: '135', W: '' })).toBe('CHUACOGIAY_07519_5_6')
    expect(cDongDon('07519', { T: '5', U: '6', V: '0', W: '23' })).toBe('CHUACOGIAY_07519_5_6')       // tờ 0 không phải số tờ
    expect(cDongDon('07519', { T: ' 5 ', U: '152a' })).toBe('CHUACOGIAY_07519_5_152a')
    expect(cDongDon('07519', { T: '', U: '6' })).toBe('')
    expect(cDongDon('', { V: '135', W: '23' })).toBe('')
  })
})
