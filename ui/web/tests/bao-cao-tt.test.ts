import { describe, expect, it } from 'vitest'
import { LoiApi } from '../src/api/client'
import { _datMoiTruong } from '../src/api/trung-tam'
import { banGiaoDrive, banGiaoPhien, baoCaoGom, boDanhDau, CAU_QUA_HAN, cauConChuaKiem, cauDongHoSo, cauDriveCho, cauGoiThieu, cauSuaSauBanGiao, cauUocKem, cauViec, choViec, coHien,
  dangMo, danhDau, dsBaoCao, gioMay, KHOA_VIEC_GOM, MAU_TINH_TRANG, ngayBanGiao, NHAN_TINH_TRANG, NHIP_HOI_MS, phienGom, taiVe, thonChuaXong,
  thonConChuaKiem, thonXong, tongCuaBang, tongGom, uocKem, veTaiHoSo, viecDangMo, xuat, xuatGom, type HoSoBg, type PhienGom, type ThonGom,
  type ViecTt } from '../src/components/ra_soat_ocr/bao-cao-tt'
import { gioVn, ngayVn, NHAN_PHAM_VI, PHAM_VI, XUAT_HO_SO } from '../src/components/chay_buoc/bao-cao'
import { chu } from '../src/ngon-ngu'  // nhãn bao-cao.ts là khóa rsbc.* (#1046 đợt 16), chữ tiếng Việt qua chu()

const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '100' }
const json = (than: unknown, status = 200) => new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
const viec = (trang_thai: ViecTt['trang_thai'], them: Partial<ViecTt> = {}): ViecTt =>
  ({ id: 9, loai: 'bao_cao', phien_ocr_id: 5, trang_thai, loi: null, thong_bao: null, ket_qua: null, ...them })

interface Goi { duong: string; method: string; than: unknown }
function datFetch(tra: (duong: string, method: string) => Response) {
  const goi: Goi[] = []
  _datMoiTruong(async (url, init) => {
    const g = { duong: String(url).replace(PHIEN.may_chu, ''), method: init?.method ?? 'GET', than: init?.body ? JSON.parse(String(init.body)) : undefined }
    goi.push(g)
    return tra(g.duong, g.method)
  }, async () => PHIEN)
  return goi
}

describe('báo cáo Bước 5 và bàn giao trên máy chủ trung tâm', () => {
  it('xếp việc xuất với đúng bảng / chế độ / phạm vi; phiên đang có việc xuất thì theo việc đó thay vì báo lỗi', async () => {
    const goi = datFetch(() => json(viec('cho'), 201))
    expect((await xuat(5, { bang: 'ra_soat.xlsx', tach_chua_dat: true, pham_vi: 'tat-ca' })).trang_thai).toBe('cho')
    expect(goi[0]).toEqual({ duong: '/api/v1/phien-ocr/5/bao-cao', method: 'POST', than: { bang: 'ra_soat.xlsx', tach_chua_dat: true, pham_vi: 'tat-ca' } })
    datFetch(() => json({ loi: 'Việc này đang chờ hoặc đang chạy rồi', ma: 'da_co', hien_tai: viec('dang_lam', { id: 4 }) }, 409))
    expect((await xuat(5, { bang: 'ra_soat.xlsx', tach_chua_dat: false, pham_vi: 'chua-ban-giao' })).id).toBe(4)
    datFetch(() => json({ loi: 'Bạn không có quyền sửa địa bàn này.', ma: 'khong_du_quyen' }, 403))
    const e = await xuat(5, { bang: 'x', tach_chua_dat: false, pham_vi: 'tat-ca' }).catch(x => x) as LoiApi
    expect([e.status, e.loi]).toEqual([403, 'Bạn không có quyền sửa địa bàn này.'])
  })

  it('hỏi lại việc tới khi xong / lỗi; thôi theo dõi (đóng hộp) thì dừng hỏi; quá hạn có câu riêng', async () => {
    let lan = 0
    const goi = datFetch(() => json(++lan < 3 ? viec('dang_lam') : viec('xong', { ket_qua: { ten: 'BaoCao_x.xlsx', bao_cao_id: 2 } })))
    const thay: string[] = [], ngu: number[] = []
    const cuoi = await choViec(viec('cho'), { capNhat: v => thay.push(v.trang_thai), ngu: async ms => { ngu.push(ms) } })
    expect(cuoi?.trang_thai).toBe('xong')
    expect(cuoi?.ket_qua?.ten).toBe('BaoCao_x.xlsx')
    expect(thay).toEqual(['dang_lam', 'dang_lam', 'xong'])
    expect(goi.map(g => g.duong)).toEqual(['/api/v1/viec/9', '/api/v1/viec/9', '/api/v1/viec/9'])
    expect(ngu).toEqual([NHIP_HOI_MS, NHIP_HOI_MS, NHIP_HOI_MS])

    datFetch(() => json(viec('loi', { loi: 'Bảng còn 5 dòng chưa kiểm — chọn chế độ Tách.' })))
    expect((await choViec(viec('dang_lam'), { ngu: async () => undefined }))?.loi).toContain('chưa kiểm')
    expect(await choViec(viec('xong'), {})).toEqual(viec('xong'))               // đã xong sẵn: không hỏi

    const im = datFetch(() => json(viec('dang_lam')))
    let con = true
    expect(await choViec(viec('cho'), { ngu: async () => { con = false }, conTheoDoi: () => con })).toBeNull()
    expect(im.length).toBe(0)                                                   // đã đóng hộp: không hỏi máy chủ nữa
    datFetch(() => json(viec('dang_lam')))
    const qua = await choViec(viec('cho'), { ngu: async () => undefined, han: NHIP_HOI_MS * 2 }).catch(x => x) as LoiApi
    expect([qua.ma, qua.loi]).toEqual(['qua_han', chu(CAU_QUA_HAN)])
  })

  it('tìm việc xuất đang mở của đúng phiên (người khác vừa bấm); việc khác loại, khác phiên, đã xong thì bỏ qua', async () => {
    const goi = datFetch(() => json([viec('xong', { id: 12 }), viec('dang_lam', { id: 11, phien_ocr_id: 6 }), viec('cho', { id: 10, loai: 'ocr' }),
      viec('dang_lam', { id: 8 })]))
    expect((await viecDangMo(3, 5))?.id).toBe(8)
    expect(goi[0]!.duong).toBe('/api/v1/dia-ban/3/viec?gioi_han=30')
    datFetch(() => json([viec('xong')]))
    expect(await viecDangMo(3, 5)).toBeNull()
    expect([dangMo(viec('cho')), dangMo(viec('dang_lam')), dangMo(viec('loi')), dangMo(null)]).toEqual([true, true, false, false])
    expect([cauViec(viec('cho')), cauViec(viec('dang_lam'))]).toEqual(['Đang chờ máy chủ…', 'Đang xuất báo cáo…'])
    expect(cauViec(viec('dang_lam', { thong_bao: 'lấy hồ sơ GCN/GT từ kho: 120/4.493 tệp' })))
      .toBe('Đang xuất báo cáo — lấy hồ sơ GCN/GT từ kho: 120/4.493 tệp')
  })

  it('danh sách báo cáo, tải về, đánh dấu / bỏ đánh dấu bàn giao gọi đúng tuyến', async () => {
    const goi = datFetch((d, m) => (d.endsWith('/tai') ? new Response(new Blob(['xlsx'])) : m === 'GET' ? json([{ id: 2, ten: 'BaoCao_x.xlsx' }]) : json({ so_ho_so: 3 })))
    expect((await dsBaoCao(5))[0]!.ten).toBe('BaoCao_x.xlsx')
    expect((await taiVe(2)).size).toBe(4)
    expect((await danhDau(2, '2026-11-15', 'VPĐK')).so_ho_so).toBe(3)
    expect((await boDanhDau(2)).so_ho_so).toBe(3)
    expect(goi.map(g => `${g.method} ${g.duong}`)).toEqual(['GET /api/v1/phien-ocr/5/bao-cao', 'GET /api/v1/bao-cao/2/tai',
      'POST /api/v1/bao-cao/2/ban-giao', 'DELETE /api/v1/bao-cao/2/ban-giao'])
    expect(goi[2]!.than).toEqual({ ngay: '2026-11-15', ghi_chu: 'VPĐK' })
  })

  it('hồ sơ của bảng đối chiếu sổ bàn giao: gọi đúng tuyến; câu số dòng, ngày, cảnh báo sửa sau bàn giao', async () => {
    const hs = (ma: string, them: Partial<HoSoBg> = {}): HoSoBg =>
      ({ ma, so_dong: 3, da_kiem: 1, loai_bo: 1, chua_kiem: 1, tinh_trang: 'cho_ban_giao', bao_cao: '', ngay: '', ghi_chu: '', ...them })
    const tong = { ho_so: 2, ho_so_chua_kiem_het: 1, da_ban_giao: 1, cho_ban_giao: 1, sua_sau_ban_giao: 1, ma_sua: ['HS2'] }
    const goi = datFetch(() => json({ bang: 'ra_soat.xlsx', tong, ho_so: [hs('HS1'), hs('HS2', { tinh_trang: 'sua_sau_ban_giao', ngay: '2026-11-16', bao_cao: 'Moi.xlsx' })] }))
    const b = await banGiaoPhien(5, 'ra_soat.xlsx')
    expect(goi[0]!.duong).toBe('/api/v1/phien-ocr/5/ban-giao?bang=ra_soat.xlsx')
    await banGiaoPhien(5, '')
    expect(goi[1]!.duong).toBe('/api/v1/phien-ocr/5/ban-giao')                      // chưa chọn bảng: máy chủ lấy bảng mặc định
    expect(b.ho_so.map(cauDongHoSo)).toEqual(['1 đã kiểm · 1 chưa kiểm · 1 loại bỏ', '1 đã kiểm · 1 chưa kiểm · 1 loại bỏ'])
    expect(cauDongHoSo(hs('X', { so_dong: 1200, da_kiem: 1200, chua_kiem: 0, loai_bo: 0 }))).toBe('1.200 đã kiểm')
    expect(b.ho_so.map(ngayBanGiao)).toEqual(['', '16/11/2026'])
    expect(cauSuaSauBanGiao(b.tong)).toBe('1 hồ sơ đã bàn giao bị sửa sau đó trong bảng rà soát (HS2) — chọn Phạm vi "Chỉ hồ sơ sửa sau bàn giao" để xuất bản bổ sung.')
    expect(cauSuaSauBanGiao({ ...tong, sua_sau_ban_giao: 60, ma_sua: Array.from({ length: 50 }, (_, i) => `M${i}`) })).toContain('M9…)')
    expect(Object.keys(NHAN_TINH_TRANG).sort()).toEqual(Object.keys(MAU_TINH_TRANG).sort())
    expect(PHAM_VI.some(p => chu(p.label) === 'Chỉ hồ sơ sửa sau bàn giao (bản bổ sung)')).toBe(true)      // câu cảnh báo chỉ tới đúng mục của ô Phạm vi
  })

  it('(cả xã): phiên gom theo thôn chọn + Kèm đơn ĐKĐĐ, cộng số các phiên, xếp việc gom và tìm việc gom đang mở', async () => {
    const p = (id: number, ma: string, them: Partial<PhienGom> = {}): PhienGom =>
      ({ id, ma, loi: '', canh_bao: '', tong: 4, da_kiem: 1, chua_kiem: 2, loai_bo: 1, ho_so: 2, ho_so_chua_kiem_het: 2, da_ban_giao: 1, cho_ban_giao: 1,
        sua_sau_ban_giao: 1, ma_sua: [`M${id}`], ...them })
    const thon: ThonGom[] = [{ ten: 'Thôn A', ocr: p(1, 'ocr_thon_a'), ddk: p(3, 'ddk_thon_a', { chua_kiem: 0, sua_sau_ban_giao: 0, ma_sua: [] }) },
      { ten: 'Thôn B', ocr: p(2, 'ocr_thon_b', { chua_kiem: 1200 }), ddk: null }, { ten: 'Thôn C', ocr: null, ddk: p(4, 'ddk_thon_c') }]
    expect([thonXong(thon), thonChuaXong(thon)]).toEqual([['Thôn A', 'Thôn B'], ['Thôn C']])
    // thứ tự máy chủ dựng: phiên OCR của từng thôn chọn rồi mới tới phiên đơn; thôn chưa OCR xong / thôn lạ không có phiên nào
    expect(phienGom(thon, ['Thôn B', 'Thôn A', 'Thôn C', 'Thôn Lạ'], true).map(x => [x.ma, x.thon, x.don])).toEqual([
      ['ocr_thon_b', 'Thôn B', false], ['ocr_thon_a', 'Thôn A', false], ['ddk_thon_a', 'Thôn A', true]])
    expect(phienGom(thon, ['Thôn A', 'Thôn B'], false).map(x => x.ma)).toEqual(['ocr_thon_a', 'ocr_thon_b'])
    const ds = phienGom(thon, ['Thôn A', 'Thôn B'], true)
    expect(tongGom(ds)).toEqual({ da: 3, chua: 1202, loai: 3, hs: 6, hsChua: 6, daBg: 3, choBg: 3, sua: 2, maSua: ['M1', 'M2'] })
    expect(tongGom([{ id: 9, ma: 'x', loi: 'chưa có bảng', canh_bao: '' }]).chua).toBe(0)        // phiên thiếu bảng: không có số
    expect(thonConChuaKiem(ds)).toEqual(['Thôn A 2', 'Thôn B 1.200'])
    expect(cauConChuaKiem(1202, thonConChuaKiem(ds))).toBe('Còn 1.202 dòng chưa kiểm (Thôn A 2, Thôn B 1.200) — chế độ Chỉ xuất khi mọi dòng đạt '
      + 'chuẩn sẽ dừng, không tạo file. Rà soát tiếp, hoặc chọn chế độ Tách.')
    expect(cauConChuaKiem(3)).toBe('Còn 3 dòng chưa kiểm — chế độ Chỉ xuất khi mọi dòng đạt chuẩn sẽ dừng, không tạo file. Rà soát tiếp, hoặc chọn chế độ Tách.')
    // một bảng (chế độ Phiên này): cùng các ô số, cộng từ hồ sơ của bảng
    const hs = (ma: string, da: number, chua: number, loai: number): HoSoBg =>
      ({ ma, so_dong: da + chua + loai, da_kiem: da, chua_kiem: chua, loai_bo: loai, tinh_trang: 'cho_ban_giao', bao_cao: '', ngay: '', ghi_chu: '' })
    expect(tongCuaBang({ bang: 'ra_soat.xlsx', ho_so: [hs('HS1', 1, 1, 1), hs('HS2', 2, 0, 0)],
      tong: { ho_so: 2, ho_so_chua_kiem_het: 1, da_ban_giao: 0, cho_ban_giao: 2, sua_sau_ban_giao: 0, ma_sua: [] } }))
      .toEqual({ da: 3, chua: 1, loai: 1, hs: 2, hsChua: 1, daBg: 0, choBg: 2, sua: 0, maSua: [] })

    const goi = datFetch((d, m) => (m === 'POST' ? json(viec('cho', { phien_ocr_id: null, khoa_trung: KHOA_VIEC_GOM }), 201) : d.endsWith('/viec?gioi_han=30')
      ? json([viec('dang_lam', { id: 8 }), viec('xong', { id: 7, phien_ocr_id: null, khoa_trung: KHOA_VIEC_GOM }),
        viec('cho', { id: 6, phien_ocr_id: null, khoa_trung: KHOA_VIEC_GOM })])
      : json({ thon, bao_cao: [] })))
    expect((await baoCaoGom(3)).thon.length).toBe(3)
    const ts = { thon: ['Thôn A', 'Thôn B'], kem_ddk: true, tach_chua_dat: true, pham_vi: 'chua-ban-giao' }
    expect((await xuatGom(3, ts)).khoa_trung).toBe(KHOA_VIEC_GOM)
    expect((await viecDangMo(3, null))?.id).toBe(6)                                // việc gom đang mở, không phải việc của một phiên
    expect((await viecDangMo(3, 5))?.id).toBe(8)
    expect(goi.slice(0, 2)).toEqual([{ duong: '/api/v1/dia-ban/3/bao-cao-gom', method: 'GET', than: undefined },
      { duong: '/api/v1/dia-ban/3/bao-cao-gom', method: 'POST', than: ts }])
    datFetch(() => json({ loi: 'Việc này đang chờ hoặc đang chạy rồi', ma: 'da_co', hien_tai: viec('dang_lam', { id: 4 }) }, 409))
    expect((await xuatGom(3, ts)).id).toBe(4)                                      // đang có việc gom: theo việc đó
  })

  it('giờ máy chủ hiện theo giờ của máy đang xem; nhãn dùng chung với form Bước 5 trên máy', () => {
    const d = new Date(2026, 10, 15, 13, 21)
    expect(gioMay(d.toISOString())).toBe('15/11/2026 13:21')
    expect(gioMay('không phải giờ')).toBe('')
    expect([ngayVn('2026-11-15'), gioVn('2026-11-15 13:21:05'), ngayVn('')]).toEqual(['15/11/2026', '15/11/2026 13:21', ''])
    expect(PHAM_VI.map(p => p.value)).toEqual(['chua-ban-giao', 'tat-ca', 'sua-sau-ban-giao'])
    expect(PHAM_VI.every(p => p.value in NHAN_PHAM_VI)).toBe(true)
  })

  it('xuất kèm hồ sơ GCN/GT: cùng lựa chọn với Bước 5 trên máy, cỡ ước lượng theo Phạm vi, vé tải gói hồ sơ', async () => {
    expect(XUAT_HO_SO.map(c => ({ label: chu(c.label), value: c.value }))).toEqual([{ label: 'Không xuất', value: 'khong' },
      { label: 'Mỗi hồ sơ một thư mục', value: 'theo-ho-so' }, { label: 'Chung một thư mục', value: 'chung' }])
    expect([coHien(300), coHien(700 * 1024), coHien(350 * 1024 * 1024), coHien(1.25 * 1024 * 1024 * 1024)]).toEqual(['1 KB', '700 KB', '350 MB', '1,3 GB'])
    const a = { 'chua-ban-giao': { so_tep: 2, co: 100 }, 'tat-ca': { so_tep: 5, co: 400 }, 'sua-sau-ban-giao': { so_tep: 0, co: 0 } }
    expect(uocKem([a, undefined, a], 'tat-ca')).toEqual({ so_tep: 10, co: 800 })
    expect(uocKem([a], 'sua-sau-ban-giao')).toEqual({ so_tep: 0, co: 0 })
    expect(uocKem([undefined], 'tat-ca')).toBeNull()                         // máy chủ bản cũ chưa trả số: không báo gì
    expect(cauUocKem({ so_tep: 1234, co: 350 * 1024 * 1024 })).toBe('Gói hồ sơ ước khoảng 350 MB (1.234 tệp GCN / GT).')
    expect(cauUocKem({ so_tep: 0, co: 0 })).toContain('Chưa có tệp GCN / GT nào')
    const goi = { ten: 'x_ho_so.zip', cach: 'chung', so_ho_so: 2, so_tep: 4, co: 10, thieu_tep: 0, ho_so_khong_tep: 0 }
    expect([cauGoiThieu(goi), cauGoiThieu({ ...goi, thieu_tep: 2, ho_so_khong_tep: 1 })]).toEqual(['', 'thiếu 2 tệp · 1 hồ sơ không có tệp'])
    // xếp việc mang xuat_ho_so; vé tải → liên kết đầy đủ tới máy chủ
    const g = datFetch(d => (d.endsWith('/ve-tai') ? json({ duong: '/api/v1/tai-zip-ho-so/VE9', ten: 'BaoCao_x_ho_so.zip', co: 10, het_han_giay: 120 }) : json(viec('cho'), 201)))
    await xuat(5, { bang: 'ra_soat.xlsx', tach_chua_dat: false, pham_vi: 'tat-ca', xuat_ho_so: 'chung' })
    expect(g[0]!.than).toEqual({ bang: 'ra_soat.xlsx', tach_chua_dat: false, pham_vi: 'tat-ca', xuat_ho_so: 'chung' })
    expect(await veTaiHoSo(2)).toEqual({ url: 'https://may-chu.example/api/v1/tai-zip-ho-so/VE9', ten: 'BaoCao_x_ho_so.zip', co: 10 })
    expect(`${g[1]!.method} ${g[1]!.duong}`).toBe('POST /api/v1/bao-cao/2/ho-so/ve-tai')
  })

  it('bàn giao tự động lên Drive: gọi đúng tuyến; nhãn đang chép có số tệp khi máy chủ đã đếm', async () => {
    const d = { trang_thai: 'cho' as const, url: null, so_tep: null, tong: null, so_thieu: 0, loi: '' }
    const goi = datFetch(() => json({ bat: true, bao_cao: { 7: d } }))
    expect((await banGiaoDrive(3)).bao_cao['7']).toEqual(d)
    expect(goi[0]).toEqual({ duong: '/api/v1/dia-ban/3/ban-giao-drive', method: 'GET', than: undefined })
    expect([cauDriveCho(d), cauDriveCho({ ...d, so_tep: 1200, tong: 2345 })]).toEqual(['Đang lên Drive…', 'Đang lên Drive 1.200/2.345'])
  })
})
