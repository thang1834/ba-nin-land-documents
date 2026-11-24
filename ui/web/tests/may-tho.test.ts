import { describe, expect, it } from 'vitest'
import { LoiApi } from '../src/api/client'
import { _datMoiTruong } from '../src/api/trung-tam'
import { cau9Router, cauMayDich, duaZipHoSoQuet, tinhTrangMayTho } from '../src/components/may_tho/may-tho'
import { cauDaXepOcr, cauLuuDaLam, cauMayDoc, cauTienDo, cauTrangThai, coKetQua, coNhatKy, dsPhienTaoLai, dsViec, duaDgn, duaHoSoQuet, DUOI_HO_SO,
  duongPhanLoai, excelTrungTen, keHoachDoiTen, khungKetQuaBuoc0, khungKetQuaBuoc1, kiemBuoc1, kiemTraBuoc0, locOcrLai, luuDaLam, moTa, motViec, nguCanhBuoc1,
  nhatKyViec, noiNhatKy, pdfMoiOcrLai, sauNhatKy, sha256Tep, sheetPhanLoai, soLuongDoc, taiLenExcel, taiLenTheoSha, tepTrongThuMuc, thanBuoc0, thanBuoc1,
  thoiGian, type NhatKyViec,
  tinhTrangOcr, viecBuoc1DangChay, viecBuoc1GanNhat, viecCoKeHoach, xepBuoc1, xepDocMa, xepOcr, xepTaoLai, type TepCay, type TienDoDua,
  type ViecTho } from '../src/components/may_tho/may-tho'

const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '100' }
const json = (than: unknown, status = 200) => new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
const viec = (loai: string, trang_thai: ViecTho['trang_thai'], them: Partial<ViecTho> = {}): ViecTho =>
  ({ id: 7, loai, tham_so: {}, trang_thai, tien_do: 0, thong_bao: null, ket_qua: null, loi: null, qua_han: false, tao_luc: null, xong_luc: null, ...them })

interface Goi { duong: string; method: string; than: unknown; kieu: string | null }
function datFetch(tra: (duong: string, method: string) => Response) {
  const goi: Goi[] = []
  _datMoiTruong(async (url, init) => {
    const h = (init?.headers ?? {}) as Record<string, string>
    const body = init?.body
    const g = { duong: String(url).replace(PHIEN.may_chu, ''), method: init?.method ?? 'GET', kieu: h['Content-Type'] ?? null,
      than: body instanceof Blob ? await body.text() : body ? JSON.parse(String(body)) : undefined }
    goi.push(g)
    return tra(g.duong, g.method)
  }, async () => PHIEN)
  return goi
}

describe('việc ở máy thợ — chữ hiển thị', () => {
  it('mô tả theo loại việc và tham số', () => {
    expect(moTa(viec('ocr', 'cho', { tham_so: { don_vi: 'Thôn A', loai: 'ddk' } }))).toBe('OCR Bước 4 — Thôn A (đơn ĐKĐĐ)')
    expect(moTa(viec('ocr', 'cho', { tham_so: { nguon: 'tiep_nhan', thon: 'Thôn B', loai_ho_so: 'gcn' } }))).toBe('OCR Bước 4 — Thôn B')
    expect(moTa(viec('buoc_1', 'cho', { tham_so: { kieu: 'tach_thon_cu', dot: 'p1' } }))).toBe('Bước 1 — Tách theo thôn cũ')
    expect(moTa(viec('doc_ban_do', 'cho', { tham_so: { bo: 'cam_ly', dgn: ['a.dgn'] } }))).toBe('Đọc bản đồ DGN — bộ cam_ly · 1 tờ')
    expect(moTa(viec('doi_ten_doi', 'cho', { tham_so: { goc: 'D:/Quet', thu_muc: 'Thôn A' } }))).toBe('Đổi tên theo mã GCN — D:/Quet/Thôn A')
  })

  it('trạng thái: chờ / đang làm (tiến độ, mất liên lạc) / xong (thời gian, máy, cảnh báo) / lỗi / hủy', () => {
    expect(cauTrangThai(viec('ocr', 'cho'))).toBe('Chờ máy thợ nhận')
    expect(cauTrangThai(viec('ocr', 'dang_lam', { tien_do: 42.4, thong_bao: '[3/7] hồ sơ X' }))).toBe('Đang làm 42% — [3/7] hồ sơ X')
    expect(cauTrangThai(viec('ocr', 'dang_lam', { qua_han: true }))).toBe('Máy thợ mất liên lạc')
    expect(cauTrangThai(viec('ocr', 'xong', { ket_qua: { giay: 66, may: 'THO1' } }))).toBe('Xong trong 1 phút 6 giây trên máy THO1')
    expect(cauTrangThai(viec('ocr', 'xong', { ket_qua: { canh_bao: 'x' } }))).toBe('Xong (có cảnh báo)')
    expect(cauTrangThai(viec('ocr', 'loi', { loi: 'Hết hạn' }))).toBe('Lỗi: Hết hạn')
    expect(cauTrangThai(viec('ocr', 'huy'))).toBe('Đã hủy')
    expect([thoiGian(5), thoiGian(120), thoiGian(3725)]).toEqual(['5 giây', '2 phút', '1 giờ 2 phút'])
  })
})

describe('việc ở máy thợ — lời gọi máy chủ trung tâm', () => {
  it('danh sách việc (bản gọn) chỉ giữ các loại cần; đọc một việc thì đủ', async () => {
    const goi = datFetch(() => json([viec('ocr', 'xong', { id: 1 }), viec('bao_cao', 'xong', { id: 2 }), viec('buoc_1', 'cho', { id: 3 })]))
    expect((await dsViec(5, ['ocr', 'buoc_1'])).map(v => v.id)).toEqual([1, 3])
    expect(goi[0]!.duong).toBe('/api/v1/dia-ban/5/viec?gioi_han=100&gon=true')
    const goi1 = datFetch(() => json(viec('doi_ten_doc', 'xong', { id: 6 })))
    expect((await motViec(6)).id).toBe(6)
    expect(goi1[0]!.duong).toBe('/api/v1/viec/6')
  })

  it('khóa của kết quả: có thật, hoặc danh sách gọn đã bỏ (rut_gon)', () => {
    expect(coKetQua(viec('doi_ten_doc', 'xong', { ket_qua: { ke_hoach: [] } }), 'ke_hoach')).toBe(true)
    expect(coKetQua(viec('doi_ten_doc', 'xong', { ket_qua: { so_luong: {}, rut_gon: ['ke_hoach', 'nhat_ky_doc'] } }), 'ke_hoach')).toBe(true)
    expect(coKetQua(viec('doi_ten_doi', 'xong', { ket_qua: { rut_gon: ['ket_qua'] } }), 'ke_hoach')).toBe(false)
    expect(coKetQua(viec('doi_ten_doc', 'loi'), 'ke_hoach')).toBe(false)
  })

  it('xếp OCR; việc cùng đơn vị đang mở (409 da_co) thì trả việc đó kèm cờ, lỗi khác ném ra', async () => {
    const goi = datFetch(() => json(viec('ocr', 'cho'), 201))
    const ts = { don_vi: 'Thôn A', loai: 'gcn', ghi_de: false, ke_ca_da_lam: true }
    expect((await xepOcr(5, ts)).daCo).toBe(false)
    expect(goi[0]).toMatchObject({ duong: '/api/v1/dia-ban/5/ocr', method: 'POST', than: ts })
    datFetch(() => json({ loi: 'đang chạy', ma: 'da_co', hien_tai: viec('ocr', 'dang_lam', { id: 4 }) }, 409))
    const r = await xepOcr(5, ts)
    expect([r.daCo, r.viec.id]).toEqual([true, 4])
    datFetch(() => json({ loi: 'Đơn vị chưa có hồ sơ quét.', ma: 'du_lieu_sai' }, 422))
    expect(((await xepOcr(5, ts).catch(e => e)) as LoiApi).loi).toBe('Đơn vị chưa có hồ sơ quét.')
  })

  it('OCR qua 9router: tên máy / số hồ sơ song song / tự xếp đi kèm việc; dòng máy thợ + 9router của quản trị viên', async () => {
    const goi = datFetch(duong => (duong.startsWith('/api/v1/may-tho/cua-toi') ? json({ quan_tri: true, may: [], dich: null, cau: 'x' })
      : json(viec('ocr', 'cho'), 201)))
    await xepOcr(5, { don_vi: 'Thôn A', loai: 'gcn', ghi_de: false, ke_ca_da_lam: false, ten_may: 'MAY-A', workers: 6, sap_xep: false })
    expect(goi[0]!.than).toMatchObject({ ten_may: 'MAY-A', workers: 6, sap_xep: false })
    await tinhTrangMayTho('MAY-A')
    await tinhTrangMayTho('')
    expect(goi.slice(1).map(g => g.duong)).toEqual(['/api/v1/may-tho/cua-toi?ten_may=MAY-A', '/api/v1/may-tho/cua-toi'])
    const m = { id: 2, ten: 'Máy thợ MAY-A', ten_may: 'MAY-A', hoat_dong: true, dung_cuoi_luc: '', may_nay: true, llm: { ok: true, ly_do: '' } }
    expect(cau9Router(m)).toBe('9router trên máy này: sẵn sàng')
    expect(cau9Router({ ...m, may_nay: false, llm: { ok: false, ly_do: 'không kết nối được 127.0.0.1:20128' } }))
      .toBe('9router trên máy thợ Máy thợ MAY-A: không kết nối được (không kết nối được 127.0.0.1:20128)')
    expect(cau9Router({ ...m, llm: null })).toMatch(/^9router trên máy này: máy thợ chưa báo/)
    expect(cau9Router(null)).toBe('')
    const t = { quan_tri: true, may: [m], dich: m, cau: '' }
    expect(cauMayDich(t, 'MAY-A')).toBe('Máy thợ nhận việc: Máy thợ MAY-A (MAY-A) — máy này')
    expect(cauMayDich({ ...t, dich: { ...m, may_nay: false } }, '')).toBe('Máy thợ nhận việc: Máy thợ MAY-A (MAY-A) — mở trong app Bá Nin để chọn đúng máy này')
    expect(cauMayDich({ ...t, dich: null }, '')).toBe('')
  })

  it('đưa file ZIP hồ sơ quét: gửi nguyên file, đơn vị / loại / tên file qua tham số', async () => {
    const goi = datFetch(() => json({ don_vi: 'Thôn A', so_tep: 2, them: 2, thay: 0, giu: 0, bo_qua: [], so_bo_qua: 0 }))
    const f = new File(['PK zip'], 'Thôn A.zip', { type: 'application/zip' })
    expect((await duaZipHoSoQuet(5, 'gcn', ' Thôn A ', f)).so_tep).toBe(2)
    expect(goi[0]).toMatchObject({ method: 'PUT', than: 'PK zip' })
    const u = new URL(goi[0]!.duong, PHIEN.may_chu)
    expect([u.pathname, u.searchParams.get('don_vi'), u.searchParams.get('loai'), u.searchParams.get('ten')])
      .toEqual(['/api/v1/dia-ban/5/ho-so-quet/zip', 'Thôn A', 'gcn', 'Thôn A.zip'])
  })

  it('Bước 4 như trang trên máy: tình trạng đơn vị, OCR lại hồ sơ chọn, Chỉ tạo lại bảng rà soát', async () => {
    const tt = { loai: 'gcn' as const, don_vi: 'Thôn A', phien: 'ocr_thon_a', co_ho_so: true, co_the_ep: true, ma_ocr_lai: ['HS1', 'HS2'],
      ma_pdf_moi: ['HS2', 'HS9'] }
    const goi = datFetch(() => json(tt))
    await tinhTrangOcr(5, { don_vi: 'Thôn A', loai: 'gcn', ghi_de: false, ke_ca_da_lam: true, ocr_lai: ['HS1', 'HS2'] })
    expect(goi[0]!.duong).toBe('/api/v1/dia-ban/5/ocr/tinh-trang?don_vi=Th%C3%B4n+A&loai=gcn&ghi_de=false&ke_ca_da_lam=true&ocr_lai=HS1%2CHS2')
    await tinhTrangOcr(5, { don_vi: 'X', loai: 'ddk', ghi_de: true, ke_ca_da_lam: false, ocr_lai: [] })
    expect(goi[1]!.duong).not.toContain('ocr_lai')
    expect(pdfMoiOcrLai(tt)).toEqual(['HS2'])                              // HS9 có PDF mới nhưng không OCR lại được
    expect([pdfMoiOcrLai(null), locOcrLai(['HS2', 'HS7'], tt), locOcrLai(['HS1'], null)]).toEqual([[], ['HS2'], []])
    datFetch(() => json([{ id: 3, ma: 'ocr_thon_b' }, { id: 2, ma: 'ocr_thon_a' }, { id: 1, ma: 'ddk_thon_a' }]))
    expect(await dsPhienTaoLai(5, ['ocr_thon_a', 'ocr_khong_co'])).toEqual(['ocr_thon_a', 'ocr_thon_b', 'ddk_thon_a'])
    const goi2 = datFetch(() => json(viec('ocr', 'cho', { tham_so: { chi_tao_ra_soat: true, ma_phien: 'ocr_thon_a', don_vi: 'Thôn A' } }), 201))
    const r = await xepTaoLai(5, 'ocr_thon_a')
    expect(goi2[0]).toMatchObject({ duong: '/api/v1/dia-ban/5/ocr/tao-lai', method: 'POST', than: { phien: 'ocr_thon_a' } })
    expect(moTa(r.viec)).toBe('Tạo lại bảng rà soát — phiên ocr_thon_a')
  })

  it('Bước 1: phân loại gửi file, tách gửi lọc theo chủ; tải Excel lên là PUT nhị phân kèm tên file', async () => {
    const ts = { kieu: 'phan_loai', dot: ' p1 ', moi: 'dau_vao/excel/A.xlsx', cu: '', da_xu_ly: '', da_xu_ly_sheet: 'BIEU 01', tdp: ' Thôn A ', loc_chu: 'co_chu' }
    expect(thanBuoc1(ts)).toEqual({ kieu: 'phan_loai', dot: 'p1', moi: 'dau_vao/excel/A.xlsx', cu: '', da_xu_ly: '', da_xu_ly_sheet: 'BIEU 01', tdp: 'Thôn A' })
    expect(thanBuoc1({ ...ts, kieu: 'tach_thon' })).toEqual({ kieu: 'tach_thon', dot: 'p1', loc_chu: 'co_chu' })
    const goi = datFetch(() => json(viec('buoc_1', 'cho'), 201))
    await xepBuoc1(5, { ...ts, kieu: 'tach_thon_cu' })
    expect(goi[0]).toMatchObject({ duong: '/api/v1/dia-ban/5/buoc-1', than: { kieu: 'tach_thon_cu', dot: 'p1', loc_chu: 'co_chu' } })
    const goi2 = datFetch(() => json({ duong: 'dau_vao/excel/TDP Á.xlsx' }))
    await taiLenExcel(5, new File(['noi dung'], 'TDP Á.xlsx'))
    expect(goi2[0]).toEqual({ duong: `/api/v1/dia-ban/5/tep-excel?ten=${encodeURIComponent('TDP Á.xlsx').replace(/%20/g, '+')}`, method: 'PUT',
      kieu: 'application/octet-stream', than: 'noi dung' })
  })

  it('Bước 1: danh sách đã làm của địa bàn thay file Biểu 1; cờ đã thấy cảnh báo ghi đè; ngữ cảnh và kiểm lựa chọn', async () => {
    const ts = { kieu: 'phan_loai', dot: 'p1', moi: 'dau_vao/excel/A.xlsx', cu: '', da_xu_ly: 'dau_vao/excel/B1.xlsx', da_xu_ly_sheet: 'BIEU 01', tdp: 'Thôn A',
      loc_chu: 'tat_ca', da_lam_dia_ban: true }
    expect(thanBuoc1(ts)).toMatchObject({ da_xu_ly: '', da_lam_dia_ban: true })
    expect(thanBuoc1({ ...ts, da_lam_dia_ban: false })).not.toHaveProperty('da_lam_dia_ban')
    const goi = datFetch(() => json(viec('buoc_1', 'cho'), 201))
    await xepBuoc1(5, ts, '')
    await xepBuoc1(5, ts, 'p1')
    await xepBuoc1(5, ts)
    expect(goi.map(g => (g.than as { da_thay_ghi_de?: string }).da_thay_ghi_de)).toEqual(['', 'p1', undefined])
    // phiên vừa có kết quả mà trang chưa cho thấy cảnh báo: lỗi 409 ném ra cho trang hiện câu (không phải da_co)
    datFetch(() => json({ loi: 'sẽ bị ghi đè', ma: 'ghi_de_buoc1', canh_bao: ['c'], phien: 'p1' }, 409))
    const e = (await xepBuoc1(5, ts, '').catch(x => x)) as LoiApi
    expect([e.ma, e.than.canh_bao]).toEqual(['ghi_de_buoc1', ['c']])
    const goi2 = datFetch(d => json(d.includes('ngu-canh') ? { danh_sach: [] } : { loi: '', truong: '', canh_bao: [], ghi_de: false }))
    await nguCanhBuoc1(5, 'dau_vao/excel/TDP Á.xlsx')
    await kiemBuoc1(5, { ...ts, kieu: 'tach_thon' })
    expect(goi2[0]!.duong).toBe(`/api/v1/dia-ban/5/buoc-1/ngu-canh?moi=${encodeURIComponent('dau_vao/excel/TDP Á.xlsx').replace(/%20/g, '+')}`)
    expect(goi2[1]).toMatchObject({ duong: '/api/v1/dia-ban/5/buoc-1/kiem', method: 'POST', than: { kieu: 'tach_thon', dot: 'p1', loc_chu: 'tat_ca' } })
  })

  it('Bước 1: lưu file đang chọn làm danh sách đã làm của địa bàn — PUT đường dẫn file + sheet; câu xác nhận nói thay danh sách nào', async () => {
    const goi = datFetch(() => json({ ten: 'Bieu 1.xlsx', sheet: 'BIEU 01', so_dong: 4, so_ma: 3, so_thua: 4 }))
    expect((await luuDaLam(5, 'dau_vao/excel/Bieu 1.xlsx', ' BIEU 01 ')).so_ma).toBe(3)
    expect(goi[0]).toMatchObject({ duong: '/api/v1/dia-ban/5/da-lam', method: 'PUT', than: { tep: 'dau_vao/excel/Bieu 1.xlsx', sheet: 'BIEU 01' } })
    datFetch(() => json({ loi: 'Bieu 1.xlsx không có sheet "X"', ma: 'du_lieu_sai', truong: 'tep' }, 422))
    expect(((await luuDaLam(5, 'dau_vao/excel/Bieu 1.xlsx', 'X').catch(x => x)) as LoiApi).loi).toContain('không có sheet')
    expect(cauLuuDaLam('Bieu 1.xlsx', '')).toMatch(/^Lưu Bieu 1\.xlsx làm danh sách đã làm của địa bàn trên máy chủ\. Danh sách dùng chung/)
    expect(cauLuuDaLam('Moi.xlsx', 'Bieu 1.xlsx')).toContain('— thay danh sách đang có (Bieu 1.xlsx).')
  })

  it('Bước 1: Mở danh sách phân loại — POST mã phiên, nhận link Google Sheet; đường dẫn file khớp cây tệp máy chủ', async () => {
    const goi = datFetch(() => json({ url: 'https://docs.google.com/spreadsheets/d/abc/edit' }))
    expect((await sheetPhanLoai(5, 'phien_a')).url).toBe('https://docs.google.com/spreadsheets/d/abc/edit')
    expect(goi[0]).toMatchObject({ duong: '/api/v1/dia-ban/5/buoc-1/google-sheet', method: 'POST', than: { dot: 'phien_a' } })
    expect(duongPhanLoai('phien_a')).toBe('dot/phien_a/phan_loai/PHAN_LOAI_DAT.xlsx')
  })

  it('tải Excel trùng tên file đã có trên máy chủ (so NFC) → tên các file sẽ bị thay', () => {
    const tep = (duong: string): TepCay => ({ duong, sha256: '', co: 1, phien_ban: 1, sua_luc: '' })
    const daCo = [tep('dau_vao/excel/TDP Á.xlsx'), tep('dau_vao/excel/B.xlsx')]
    expect(excelTrungTen([{ name: 'TDP Á.xlsx'.normalize('NFD') }, { name: 'C.xlsx' }, { name: ' B.xlsx ' }], daCo)).toEqual(['TDP Á.xlsx'.normalize('NFD'), 'B.xlsx'])
    expect(excelTrungTen([{ name: 'b.xlsx' }], daCo)).toEqual([])
  })

  it('khung kết quả Bước 1: việc gần nhất đã kết thúc; câu xong / cảnh báo / lỗi, dòng thống kê, số Bước 1 của máy chủ', () => {
    const b1 = (trang_thai: ViecTho['trang_thai'], id: number, them: Partial<ViecTho> = {}) =>
      viec('buoc_1', trang_thai, { id, tham_so: { kieu: 'phan_loai', dot: 'p1' }, ...them })
    expect(viecBuoc1GanNhat([viec('buoc_2', 'xong', { id: 9 }), b1('huy', 8), b1('xong', 7), b1('loi', 6)])?.id).toBe(7)
    expect(viecBuoc1GanNhat([b1('dang_lam', 8), b1('xong', 7)])).toBeNull()                 // lần chạy mới đang làm: chưa có khung
    expect(viecBuoc1GanNhat([])).toBeNull()
    const xong = khungKetQuaBuoc1(b1('xong', 7, { ket_qua: { giay: 41, may: 'THO1', dong_thong_ke: ['📊 TỔNG HỢP 110 dòng'], dong_loi: [],
      phan_loai: { so_thua: 1100, tdp: 'Thôn A', phien: 'p1' }, buoc_2: { viec_id: 9, moi: true }, xung_dot: [] } }))
    expect(xong).toMatchObject({ muc: 'success', cau: 'Bước 1 — Phân loại — xong sau 41 giây trên máy THO1.', dong: ['📊 TỔNG HỢP 110 dòng'],
      phanLoaiLoi: false, tiepTheo: 'so_theo_doi' })
    expect(xong.phanLoai).toBe('Số Bước 1 trên máy chủ đã theo lần chạy này: 1.100 thửa của TDP Thôn A — trang Tiến độ và Bản đồ tính theo đó.')
    const hong = khungKetQuaBuoc1(b1('xong', 7, { ket_qua: { phan_loai: { loi: 'Không đọc được danh sách phân loại' }, xung_dot: ['dot/p1/x (xung đột).xlsx'] } }))
    expect([hong.phanLoaiLoi, hong.phanLoai, hong.xungDot, hong.tiepTheo]).toEqual([true, 'Không đọc được danh sách phân loại', ['dot/p1/x (xung đột).xlsx'], ''])
    const canhBao = khungKetQuaBuoc1(b1('xong', 7, { ket_qua: { ma_thoat: 1, canh_bao: 'Lỗi giữa chừng', dong_loi: ['✗ Lỗi giữa chừng'] } }))
    expect(canhBao).toMatchObject({ muc: 'warning', cau: 'Bước 1 — Phân loại — có kết quả nhưng script báo lỗi: Lỗi giữa chừng', tiepTheo: '' })
    const loi = khungKetQuaBuoc1(b1('loi', 6, { loi: 'Không suy được tên tổ dân phố', ket_qua: { nhat_ky: 'x' } }))
    expect(loi).toMatchObject({ muc: 'error', dongLoi: ['Không suy được tên tổ dân phố'], dong: [] })
    expect(khungKetQuaBuoc1(viec('buoc_1', 'xong', { tham_so: { kieu: 'tach_thon', dot: 'p1' }, ket_qua: {} })).tiepTheo).toBe('tach')
  })

  it('Bước 0 — Kiểm tra chạy ngay trên máy chủ: gửi ô Excel + mã phiên (không TDP / chế độ); khung kết quả xong / dừng vì lỗi', async () => {
    const ts = { kieu: 'phan_loai', dot: ' p1 ', moi: 'dau_vao/excel/A.xlsx', cu: '', da_xu_ly: 'dau_vao/excel/B1.xlsx', da_xu_ly_sheet: 'BIEU 01',
      tdp: 'Thôn A', loc_chu: 'tat_ca' }
    expect(thanBuoc0(ts)).toEqual({ dot: 'p1', moi: 'dau_vao/excel/A.xlsx', cu: '', da_xu_ly: 'dau_vao/excel/B1.xlsx', da_xu_ly_sheet: 'BIEU 01' })
    expect(thanBuoc0({ ...ts, da_lam_dia_ban: true })).toMatchObject({ da_xu_ly: '', da_lam_dia_ban: true })
    const kq = { nhan: 'Bước 0 — Kiểm tra · Luồng Excel đất đai', ma_thoat: 0, giay: 4, nhat_ky: [{ so: 1, chu: '   ✓ x', lop: 'ok' }], dong_loi: [],
      dong_ket_qua: ['✅ Không có lỗi chặn. Xem các cảnh báo (⚠) nếu có.'], so_loi: 0, so_canh_bao: 1 }
    const goi = datFetch(() => json(kq))
    expect(await kiemTraBuoc0(5, ts)).toEqual(kq)
    expect(goi[0]).toMatchObject({ duong: '/api/v1/dia-ban/5/buoc-0', method: 'POST', than: thanBuoc0(ts) })
    expect(khungKetQuaBuoc0(kq)).toEqual({ muc: 'success', dongLoi: [],
      cau: 'Bước 0 — Kiểm tra · Luồng Excel đất đai — xong sau 4 giây. Không có lỗi chặn. Xem các cảnh báo (⚠) nếu có.' })
    const loi = khungKetQuaBuoc0({ ...kq, ma_thoat: 1, giay: 75, dong_loi: ['--moi: không mở được'], dong_ket_qua: [] })
    expect(loi).toMatchObject({ muc: 'error', dongLoi: ['--moi: không mở được'] })
    expect(loi.cau).toMatch(/^Bước 0 — Kiểm tra · Luồng Excel đất đai — dừng vì lỗi sau 1 phút 15 giây\./)
    expect(khungKetQuaBuoc0({ ...kq, ma_thoat: 124, dong_loi: [] }).dongLoi).toHaveLength(1)
  })
})

describe('Đổi tên theo mã GCN ở máy thợ', () => {
  const c = { may_tho: 3, goc: 'D:/Quet', thu_muc: '' }
  const kq = { ke_hoach: [] }

  it('kế hoạch lấy từ việc gần nhất đúng thư mục có mang kế hoạch — việc đọc mã, hoặc việc đổi tên (bảng tự nạp lại sau khi đổi)', () => {
    const ds = [viec('doi_ten_doc', 'dang_lam', { id: 9, tham_so: { ...c } }), viec('doi_ten_doc', 'xong', { id: 8, tham_so: { ...c, thu_muc: 'A' }, ket_qua: kq }),
      viec('doi_ten_doc', 'xong', { id: 6, tham_so: { ...c }, ket_qua: kq }), viec('doi_ten_doc', 'xong', { id: 5, tham_so: { ...c }, ket_qua: kq })]
    expect(viecCoKeHoach(ds, c)?.id).toBe(6)
    expect(viecCoKeHoach(ds, { ...c, may_tho: 4 })).toBeNull()
    // việc đổi tên của máy thợ bản cũ không trả kế hoạch: vẫn lấy lần đọc mã trước đó
    const cu = viec('doi_ten_doi', 'xong', { id: 10, tham_so: { ...c }, ket_qua: { ket_qua: [] } })
    expect(viecCoKeHoach([cu, ...ds], c)?.id).toBe(6)
    const moi = viec('doi_ten_doi', 'xong', { id: 11, tham_so: { ...c }, ket_qua: { ket_qua: [], ...kq } })
    expect(viecCoKeHoach([moi, cu, ...ds], c)?.id).toBe(11)
    expect(viecCoKeHoach([viec('doi_ten_doi', 'loi', { id: 12, tham_so: { ...c }, ket_qua: kq }), ...ds], c)?.id).toBe(6)
    // danh sách gọn: kế hoạch đã bỏ, chỉ còn tên khóa trong rut_gon
    const gon = viec('doi_ten_doi', 'xong', { id: 13, tham_so: { ...c }, ket_qua: { rut_gon: ['ke_hoach', 'ket_qua'] } })
    expect(viecCoKeHoach([gon, moi, ...ds], c)?.id).toBe(13)
    expect(viecCoKeHoach([viec('doi_ten_doi', 'xong', { id: 14, tham_so: { ...c }, ket_qua: { rut_gon: ['ket_qua'] } }), ...ds], c)?.id).toBe(6)
    // thư mục bất kỳ trên máy quản trị viên (duong_dan): không lẫn với thư mục đã khai cùng máy thợ
    const dd = { may_tho: 3, goc: '', thu_muc: '', duong_dan: 'E:\\Quét\\Thôn B' }
    const vdd = viec('doi_ten_doc', 'xong', { id: 15, tham_so: { ...dd }, ket_qua: kq })
    expect(viecCoKeHoach([vdd, ...ds], dd)?.id).toBe(15)
    expect(viecCoKeHoach([vdd, ...ds], c)?.id).toBe(6)
    expect(viecCoKeHoach([vdd], { ...dd, duong_dan: 'E:\\Khác' })).toBeNull()
    expect(moTa(vdd)).toBe('Đọc mã GCN — E:\\Quét\\Thôn B')
  })

  it('bảng kế hoạch do máy chủ tính lại theo ô sửa — trình duyệt chỉ gửi ô đã sửa và kiểu tên', async () => {
    const goi = datFetch(() => json({ bang: [], tom_tat: 'Sẽ đổi tên **0** file · 2 trùng tên mới', chu_thich: [], se_doi: 0, so_tach: 0, xem_truoc: [] }))
    const sua = { '1.pdf': { ma: 'CI 540229' }, '2.pdf': { doi: false } }
    expect((await keHoachDoiTen(6, true, sua)).tom_tat).toContain('trùng tên mới')
    expect(goi[0]).toMatchObject({ duong: '/api/v1/viec/6/doi-ten/ke-hoach', method: 'POST', than: { gcn: true, sua } })
  })

  it('Đọc mã gửi số luồng đọc song song; Đọc lại từ đầu gửi doc_lai', async () => {
    const goi = datFetch(() => json(viec('doi_ten_doc', 'cho'), 201))
    await xepDocMa(5, c, { llm: true, gcn: false, song_song: 4 })
    await xepDocMa(5, c, { llm: false, gcn: false, song_song: 1, doc_lai: true })
    expect(goi[0]).toMatchObject({ duong: '/api/v1/dia-ban/5/doi-ten/doc', than: { ...c, llm: true, gcn: false, song_song: 4 } })
    expect((goi[0]!.than as Record<string, unknown>).doc_lai).toBeUndefined()
    expect(goi[1]!.than).toMatchObject({ song_song: 1, doc_lai: true })
  })

  it('số luồng cho thanh kéo: theo máy thợ báo ở lần đọc mã gần nhất của máy đó; chưa đọc → gợi ý 2, tối đa 8', () => {
    expect(soLuongDoc([], 3)).toEqual({ goiY: 2, toiDa: 8 })
    const ds = [viec('doi_ten_doi', 'xong', { tham_so: { ...c }, ket_qua: kq }),
      viec('doi_ten_doc', 'xong', { tham_so: { ...c, may_tho: 4 }, ket_qua: { so_luong: { goi_y: 6, toi_da: 6 } } }),
      viec('doi_ten_doc', 'xong', { tham_so: { ...c, thu_muc: 'A' }, ket_qua: { so_luong: { goi_y: 4, toi_da: 5 } } }),
      viec('doi_ten_doc', 'xong', { tham_so: { ...c }, ket_qua: { so_luong: { goi_y: 1, toi_da: 1 } } })]
    expect(soLuongDoc(ds, 3)).toEqual({ goiY: 4, toiDa: 5 })
    expect(soLuongDoc(ds, 4)).toEqual({ goiY: 6, toiDa: 6 })
    // máy thợ nhiều nhân: máy chủ chỉ nhận tới 8
    expect(soLuongDoc([viec('doi_ten_doc', 'xong', { tham_so: { ...c }, ket_qua: { so_luong: { goi_y: 12, toi_da: 16 } } })], 3)).toEqual({ goiY: 8, toiDa: 8 })
  })

  it('dòng cấu hình máy thợ: lần đọc mã gần nhất của máy đó có câu; chưa có → rỗng', () => {
    const ds = [viec('doi_ten_doc', 'xong', { tham_so: { ...c, may_tho: 4 }, ket_qua: { cau_may: 'Máy thợ: B' } }),
      viec('doi_ten_doc', 'xong', { tham_so: { ...c }, ket_qua: { so_luong: {} } }),
      viec('doi_ten_doc', 'xong', { tham_so: { ...c }, ket_qua: { cau_may: 'Máy thợ: A' } })]
    expect([cauMayDoc(ds, 3), cauMayDoc(ds, 4), cauMayDoc(ds, 5)]).toEqual(['Máy thợ: A', 'Máy thợ: B', ''])
  })
})

describe('nhật ký chạy trực tiếp từ máy thợ', () => {
  const d = (so: number, chu = `d${so}`) => ({ so, chu, lop: '' })
  const tra = (them: Partial<NhatKyViec>): NhatKyViec =>
    ({ nguon: 'truc_tiep', tong: 0, dau: 1, dong: [], trang_thai: 'dang_lam', tien_do: 0, thong_bao: '', ...them })

  it('nút Nhật ký: việc máy thợ đang làm, hoặc việc đã có nhật ký cuối; việc của máy chủ đang làm thì không', () => {
    expect(coNhatKy(viec('ocr', 'dang_lam'))).toBe(true)
    expect(coNhatKy(viec('buoc_2', 'dang_lam'))).toBe(false)
    expect(coNhatKy(viec('buoc_1', 'dang_lam'))).toBe(true)                                // Bước 1 trên máy chủ gửi dần nhật ký
    expect(coNhatKy(viec('ocr', 'cho'))).toBe(false)
    expect(coNhatKy(viec('buoc_1', 'xong', { ket_qua: { nhat_ky: 'x' } }))).toBe(true)
    expect(coNhatKy(viec('buoc_1', 'xong', { ket_qua: {} }))).toBe(false)
  })

  it('hỏi phần mới sau dòng cuối đang xem; nối khi liền số, thay cả khi đổi nguồn hoặc máy chủ đã bỏ phần đầu', async () => {
    const goi = datFetch(() => json(tra({})))
    await nhatKyViec(7, 12)
    expect(goi[0]!.duong).toBe('/api/v1/viec/7/nhat-ky-truc-tiep?sau=12')
    let x = noiNhatKy({ nguon: '', dong: [] }, tra({ tong: 2, dong: [d(1), d(2)] }))
    expect([sauNhatKy(x), x.nguon]).toEqual([2, 'truc_tiep'])
    x = noiNhatKy(x, tra({ tong: 4, dong: [d(2), d(3), d(4)] }))                        // trùng dòng 2 → bỏ
    expect(x.dong.map(y => y.so)).toEqual([1, 2, 3, 4])
    expect(noiNhatKy(x, tra({ tong: 900, dau: 100, dong: [d(899), d(900)] })).dong.map(y => y.so)).toEqual([899, 900])
    expect(noiNhatKy(x, tra({ nguon: 'ket_qua', tong: 1, dong: [d(1, '✅ xong')] })).dong).toEqual([d(1, '✅ xong')])
    expect(noiNhatKy({ nguon: 'truc_tiep', dong: [] }, tra({ dong: [] })).dong).toEqual([])
    const dai = noiNhatKy({ nguon: 'truc_tiep', dong: Array.from({ length: 1999 }, (_, i) => d(i + 1)) }, tra({ dau: 1, dong: [d(2000), d(2001)] }))
    expect([dai.dong.length, dai.dong[0]!.so]).toEqual([2000, 2])
  })
})

describe('Bước 1 chạy ngay trên máy chủ (18/11/2026 — không qua máy thợ)', () => {
  it('chữ "máy chủ"; khung đang chạy lấy việc Bước 1 còn mở cũ nhất, khung kết quả chỉ khi việc gần nhất đã kết thúc', () => {
    expect(cauTrangThai(viec('buoc_1', 'cho'))).toBe('Chờ máy chủ nhận')
    expect(cauTrangThai(viec('buoc_1', 'dang_lam', { thong_bao: 'Máy chủ đang chạy Bước 1' }))).toBe('Đang làm — Máy chủ đang chạy Bước 1')
    expect(cauTrangThai(viec('buoc_1', 'dang_lam', { qua_han: true }))).toBe('Máy chủ ngừng giữa chừng')
    expect(cauTrangThai(viec('buoc_1', 'xong', { ket_qua: { giay: 41, buoc_2: { viec_id: 9 } } }))).toBe('Xong trong 41 giây — đã xếp Bước 2 vào sổ theo dõi')
    const b1 = (trang_thai: ViecTho['trang_thai'], id: number) => viec('buoc_1', trang_thai, { id })
    expect(viecBuoc1DangChay([b1('cho', 9), b1('dang_lam', 8), b1('xong', 7)])?.id).toBe(8)
    expect(viecBuoc1DangChay([viec('buoc_2', 'dang_lam', { id: 9 }), b1('xong', 7)])).toBeNull()
    expect(viecBuoc1GanNhat([b1('cho', 9), b1('xong', 7)])).toBeNull()
    const loi = khungKetQuaBuoc1(viec('buoc_1', 'loi', { tham_so: { kieu: 'phan_loai', dot: 'p1' }, loi: 'x' }))
    expect(loi.cau).toBe('Bước 1 — Phân loại — dừng vì lỗi. Dòng lỗi dưới đây và Nhật ký ở bảng việc nói nguyên nhân — sửa rồi bấm ▶ Chạy Bước 1 lại.')
  })
})

describe('Bước 2 tự chạy trên máy chủ sau Bước 1 phân loại', () => {
  it('việc do máy chủ làm: mô tả theo phiên, chữ "máy chủ" thay "máy thợ"', () => {
    expect(moTa(viec('buoc_2', 'cho', { tham_so: { dot: 'p1' } }))).toBe('Bước 2 — Sổ theo dõi (tự chạy sau Bước 1)')
    expect(cauTrangThai(viec('buoc_2', 'cho'))).toBe('Chờ máy chủ nhận')
    expect(cauTrangThai(viec('buoc_2', 'dang_lam', { qua_han: true }))).toBe('Máy chủ ngừng giữa chừng')
  })

  it('câu xong: thêm thửa / tạo sổ / điền ô / xung đột nguồn; Bước 1 phân loại báo đã xếp Bước 2', () => {
    const xong = (so: Record<string, unknown>, tong = 0) => viec('buoc_2', 'xong', { ket_qua: { so_theo_doi: { them: 0, sua: 0, so_moi: false, ...so }, xung_dot: { tong } } })
    expect(cauTrangThai(xong({ them: 1739, sua: 12 }, 3))).toBe('Xong — thêm 1.739 thửa vào sổ, điền ô xã / tờ-thửa 3 cấp ở 12 dòng, 3 dòng xung đột nguồn')
    expect(cauTrangThai(xong({ them: 2, so_moi: true }))).toBe('Xong — tạo sổ với 2 thửa')
    expect(cauTrangThai(xong({}))).toBe('Xong — sổ đã đủ thửa')
    expect(cauTrangThai(viec('buoc_1', 'xong', { ket_qua: { giay: 75, buoc_2: { viec_id: 9, moi: true } } }))).toBe('Xong trong 1 phút 15 giây — đã xếp Bước 2 vào sổ theo dõi')
    expect(cauTrangThai(viec('buoc_1', 'xong', { ket_qua: { buoc_2: null } }))).toBe('Xong')
  })
})

describe('Bước 5 và ghi sổ nền cũng do máy chủ làm (24/11/2026)', () => {
  it('quá hạn thuê là "Máy chủ ngừng giữa chừng", không phải máy thợ; câu tiến độ máy chủ báo hiện sau "Đang làm"; không có nhật ký trực tiếp', () => {
    expect(cauTrangThai(viec('bao_cao', 'cho'))).toBe('Chờ máy chủ nhận')
    expect(cauTrangThai(viec('bao_cao', 'dang_lam', { thong_bao: 'lấy hồ sơ GCN/GT từ kho: 1.200/4.493 tệp' })))
      .toBe('Đang làm — lấy hồ sơ GCN/GT từ kho: 1.200/4.493 tệp')
    expect(cauTrangThai(viec('bao_cao', 'dang_lam', { qua_han: true }))).toBe('Máy chủ ngừng giữa chừng')
    expect(cauTrangThai(viec('cap_nhat_so', 'dang_lam', { qua_han: true }))).toBe('Máy chủ ngừng giữa chừng')
    expect(coNhatKy(viec('bao_cao', 'dang_lam'))).toBe(false)
    expect(coNhatKy(viec('bao_cao', 'loi', { ket_qua: { nhat_ky: '✗ Bước 5 dừng' } }))).toBe(true)
  })
})

describe('đưa hồ sơ quét / file .dgn lên máy chủ', () => {
  const tepTm = (duong: string, noiDung = 'x') => {
    const f = new File([noiDung], duong.split('/').pop()!)
    Object.defineProperty(f, 'webkitRelativePath', { value: duong })
    return f
  }

  it('thư mục chọn → đường dẫn tính từ thư mục đó; bỏ file ẩn, đếm file không đúng loại', () => {
    const kq = tepTrongThuMuc([tepTm('Thôn A/HS1/HS1 - GCN.pdf'), tepTm('Thôn A/HS2.JPG'), tepTm('Thôn A/.an/x.pdf'), tepTm('Thôn A/Thumbs.db')], DUOI_HO_SO)
    expect([kq.thuMuc, kq.tep.map(t => t.duong), kq.boQua]).toEqual(['Thôn A', ['HS1/HS1 - GCN.pdf', 'HS2.JPG'], 1])
    const le = tepTrongThuMuc([new File(['a'], 'DC81.dgn'), new File(['b'], 'ghi chu.txt')], ['.dgn'])
    expect([le.thuMuc, le.tep.map(t => t.duong), le.boQua]).toEqual(['', ['DC81.dgn'], 1])
  })

  it('chỉ tải file máy chủ chưa có rồi ghi danh sách hồ sơ quét / .dgn', async () => {
    const [a, b] = [await sha256Tep(new Blob(['mot'])), await sha256Tep(new Blob(['hai']))]
    expect(a).toMatch(/^[0-9a-f]{64}$/)
    const goi = datFetch((d, m) => (d.endsWith('/tep/thieu') ? json({ thieu: [b] }) : m === 'PUT' && d.includes('/tep/') ? json({})
      : d.endsWith('/ban-do/dgn') ? json({ bo: 'bo_a', them: 1, thay: 0, giu: 0 }) : json({ don_vi: 'Thôn A', them: 2, thay: 0, giu: 0, bo: 0 })))
    const tien: TienDoDua[] = []
    const kq = await taiLenTheoSha(5, [{ duong: 'HS1/a.pdf', tep: new Blob(['mot']) }, { duong: 'b.pdf', tep: new Blob(['hai']) }], t => tien.push({ ...t }))
    expect(kq).toEqual({ sha: { 'HS1/a.pdf': a, 'b.pdf': b }, daTai: 1, byteTai: 3 })
    expect(tien.map(t => t.buoc)).toEqual(['bam', 'bam', 'tai', 'tai', 'ghi'])
    await duaHoSoQuet(5, 'gcn', ' Thôn A ', kq.sha)
    await duaDgn(5, 'bo_a', { 'DC81.dgn': a })
    expect(goi.map(g => [g.method, g.duong, g.than])).toEqual([
      ['POST', '/api/v1/dia-ban/5/tep/thieu', { sha256: [a, b] }],
      ['PUT', `/api/v1/dia-ban/5/tep/${b}`, 'hai'],
      ['PUT', '/api/v1/dia-ban/5/ho-so-quet', { loai: 'gcn', don_vi: 'Thôn A', tep: [{ duong: 'HS1/a.pdf', sha256: a }, { duong: 'b.pdf', sha256: b }] }],
      ['PUT', '/api/v1/dia-ban/5/ban-do/dgn', { bo: 'bo_a', tep: [{ ten: 'DC81.dgn', sha256: a }] }]])
    expect(goi[1]!.kieu).toBe('application/octet-stream')
  })

  it('câu tiến độ', () => {
    expect(cauTienDo({ buoc: 'bam', xong: 0, tong: 3 })).toBe('Đang đọc file 1/3…')
    expect(cauTienDo({ buoc: 'tai', xong: 2, tong: 5 })).toBe('Đang tải lên 2/5 file máy chủ chưa có…')
    expect(cauTienDo({ buoc: 'tai', xong: 0, tong: 0 })).toBe('Máy chủ đã có đủ file, không phải tải lại.')
    expect(cauTienDo(null)).toBe('')
  })
})

describe('OCR chia cho nhiều máy thợ', () => {
  it('mô tả có lô, câu báo khi chia lô / một việc / đã có', () => {
    const lo = (i: number) => viec('ocr', 'cho', { id: i, tham_so: { don_vi: 'Thôn A', loai: 'gcn', lo: i, so_lo: 3 } })
    expect(moTa(lo(2))).toBe('OCR Bước 4 — Thôn A · lô 2/3')
    expect(cauDaXepOcr({ viec: { ...lo(1), cac_viec: [lo(1), lo(2), lo(3)] }, daCo: false }))
      .toBe('Đã chia OCR Thôn A thành 3 lô — mỗi máy thợ đang chạy nhận một lô')
    expect(cauDaXepOcr({ viec: viec('ocr', 'cho', { tham_so: { don_vi: 'Thôn A' } }), daCo: false })).toBe('Đã xếp OCR Bước 4 — Thôn A cho máy thợ')
    expect(cauDaXepOcr({ viec: lo(2), daCo: true })).toBe('OCR Bước 4 — Thôn A · lô 2/3 đang chờ / đang chạy rồi — theo dõi ở bảng dưới')
  })

  it('gửi số máy thợ khi xếp', async () => {
    const goi = datFetch(() => json(viec('ocr', 'cho'), 201))
    await xepOcr(5, { don_vi: 'Thôn A', loai: 'gcn', ghi_de: false, ke_ca_da_lam: false, so_may: 3 })
    expect(goi[0]!.than).toEqual({ don_vi: 'Thôn A', loai: 'gcn', ghi_de: false, ke_ca_da_lam: false, so_may: 3 })
  })
})
