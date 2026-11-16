import { describe, expect, it } from 'vitest'
import { LoiApi } from '../src/api/client'
import { _datMoiTruong } from '../src/api/trung-tam'
import { cacPhien, cauDaXepOcr, cauTienDo, cauTrangThai, chuanMa, donCuaPhien, dsViec, duaDgn, duaHoSoQuet, DUOI_HO_SO, moTa, sha256Tep, taiLenExcel,
  taiLenTheoSha, taiZip, tenTheoMa, tepTrongThuMuc, thanBuoc1, thoiGian, viecDocGanNhat, xepBuoc1, xepBuoc3, xepDocBanDo, xepOcr, type TepCay, type TienDoDua,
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
    expect(moTa(viec('buoc_1', 'cho', { tham_so: { kieu: 'tach_thon_cu', dot: 'p1' } }))).toBe('Bước 1 — Tách theo thôn cũ · phiên p1')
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

  it('mã GCN và tên mới như scripts/doi_ten_gcn.py', () => {
    expect([chuanMa('ci540241'), chuanMa(' CI 540241 '), chuanMa('đ 12345678'), chuanMa('CI 5402'), chuanMa('ABC 540241')])
      .toEqual(['CI 540241', 'CI 540241', 'Đ 12345678', '', ''])
    expect([tenTheoMa('CI 540241', false), tenTheoMa('CI 540241', true)]).toEqual(['CI540241.pdf', 'CI540241-GCN.pdf'])
  })
})

describe('việc ở máy thợ — lời gọi máy chủ trung tâm', () => {
  it('danh sách việc chỉ giữ các loại cần', async () => {
    const goi = datFetch(() => json([viec('ocr', 'xong', { id: 1 }), viec('bao_cao', 'xong', { id: 2 }), viec('buoc_1', 'cho', { id: 3 })]))
    expect((await dsViec(5, ['ocr', 'buoc_1'])).map(v => v.id)).toEqual([1, 3])
    expect(goi[0]!.duong).toBe('/api/v1/dia-ban/5/viec?gioi_han=100')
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

  it('các phiên có kết quả, mới sửa nhất trước; việc đọc mã gần nhất đúng thư mục', () => {
    const tep = (duong: string, sua_luc: string): TepCay => ({ duong, sha256: '', co: 1, phien_ban: 1, sua_luc })
    expect(cacPhien([tep('dot/a/x.xlsx', '2026-11-01'), tep('dot/b/x.xlsx', '2026-11-03'), tep('dot/a/y.xlsx', '2026-11-02'), tep('dau_vao/z', '2026-12-01')]))
      .toEqual(['b', 'a'])
    const c = { may_tho: 3, goc: 'D:/Quet', thu_muc: '' }
    const ds = [viec('doi_ten_doc', 'dang_lam', { id: 9, tham_so: { ...c } }), viec('doi_ten_doc', 'xong', { id: 8, tham_so: { ...c, thu_muc: 'A' } }),
      viec('doi_ten_doc', 'xong', { id: 6, tham_so: { ...c } }), viec('doi_ten_doc', 'xong', { id: 5, tham_so: { ...c } })]
    expect(viecDocGanNhat(ds, c)?.id).toBe(6)
    expect(viecDocGanNhat(ds, { ...c, may_tho: 4 })).toBeNull()
  })
})

describe('Bước 3 trên máy chủ', () => {
  const tep = (duong: string): TepCay => ({ duong, sha256: 'x', co: 1, phien_ban: 1, sua_luc: '2026-11-16T08:00:00+07:00' })

  it('việc do máy chủ làm: mô tả theo phiên, chữ "máy chủ" thay "máy thợ"', () => {
    expect(moTa(viec('buoc_3', 'cho', { tham_so: { dot: 'p1' } }))).toBe('Bước 3 — đơn Word · phiên p1')
    expect(cauTrangThai(viec('buoc_3', 'cho'))).toBe('Chờ máy chủ nhận')
    expect(cauTrangThai(viec('buoc_3', 'dang_lam', { qua_han: true }))).toBe('Máy chủ ngừng giữa chừng')
    expect(cauTrangThai(viec('buoc_3', 'xong', { ket_qua: { don: { dat_o: 2, nn1: 1, nnN: 0 }, chua_tao: 4 } }))).toBe('Xong — 3 đơn, 4 thửa chưa tạo')
  })

  it('đếm đơn hiện hành theo thư mục, bỏ đơn cũ _cu_ và phiên khác; nhận file lý do', () => {
    const ds = [tep('dot/p1/bieu_mau/dat_o/Don_A_To1_Thua2.docx'), tep('dot/p1/bieu_mau/dat_o/Don_B_To1_Thua3.docx'),
      tep('dot/p1/bieu_mau/nong_nghiep_1chunhieuthua/Don_C_2_thua.docx'), tep('dot/p1/bieu_mau/_cu_20261116_080000/dat_o/Don_D_To1_Thua4.docx'),
      tep('dot/p1/bieu_mau/LY_DO_CHUA_TAO_p1.xlsx'), tep('dot/p2/bieu_mau/dat_o/Don_E_To1_Thua5.docx'), tep('dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx')]
    const d = donCuaPhien(ds, 'p1')
    expect(d.theoThuMuc).toEqual({ dat_o: 2, nong_nghiep_1chu1thua: 0, nong_nghiep_1chunhieuthua: 1 })
    expect([d.tong, d.lyDo?.duong]).toEqual([3, 'dot/p1/bieu_mau/LY_DO_CHUA_TAO_p1.xlsx'])
    expect(donCuaPhien(ds, 'p3')).toEqual({ theoThuMuc: { dat_o: 0, nong_nghiep_1chu1thua: 0, nong_nghiep_1chunhieuthua: 0 }, tong: 0, lyDo: null })
  })

  it('xếp Bước 3 và tải ZIP thư mục đơn', async () => {
    const goi = datFetch(d => (d.includes('/tep/zip') ? new Response('zip') : json(viec('buoc_3', 'cho'), 201)))
    expect((await xepBuoc3(5, ' p1 ')).daCo).toBe(false)
    expect(await (await taiZip(5, 'dot/p1/bieu_mau/')).text()).toBe('zip')
    expect(goi.map(g => [g.method, g.duong, g.than])).toEqual([
      ['POST', '/api/v1/dia-ban/5/buoc-3', { dot: 'p1' }], ['GET', '/api/v1/dia-ban/5/tep/zip?tien_to=dot%2Fp1%2Fbieu_mau%2F', undefined]])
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

describe('đọc DGN ở máy thợ (trang Quản trị → Bộ bản đồ)', () => {
  it('xếp đọc cả bộ hoặc các file đã chọn', async () => {
    const goi = datFetch(() => json(viec('doc_ban_do', 'cho'), 201))
    await xepDocBanDo(5, 'bo_a', false)
    await xepDocBanDo(5, 'bo_a', true, ['dau_vao/ban_do/bo_a/DC81.dgn'])
    expect(goi.map(g => g.than)).toEqual([{ bo: 'bo_a', ghi_de: false, dgn: [] },
      { bo: 'bo_a', ghi_de: true, dgn: ['dau_vao/ban_do/bo_a/DC81.dgn'] }])
  })
})
