import { describe, expect, it } from 'vitest'
import { LoiApi } from '../src/api/client'
import { _datMoiTruong } from '../src/api/trung-tam'
import { banGiaoPhien, boDanhDau, CAU_QUA_HAN, cauDongHoSo, cauSuaSauBanGiao, cauViec, choViec, dangMo, danhDau, dsBaoCao, gioMay, MAU_TINH_TRANG,
  ngayBanGiao, NHAN_TINH_TRANG, NHIP_HOI_MS, taiVe, viecDangMo, xuat, type HoSoBg, type ViecTt } from '../src/components/ra_soat_ocr/bao-cao-tt'
import { gioVn, ngayVn, NHAN_PHAM_VI, PHAM_VI } from '../src/components/chay_buoc/bao-cao'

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
    expect([qua.ma, qua.loi]).toEqual(['qua_han', CAU_QUA_HAN])
  })

  it('tìm việc xuất đang mở của đúng phiên (người khác vừa bấm); việc khác loại, khác phiên, đã xong thì bỏ qua', async () => {
    const goi = datFetch(() => json([viec('xong', { id: 12 }), viec('dang_lam', { id: 11, phien_ocr_id: 6 }), viec('cho', { id: 10, loai: 'ocr' }),
      viec('dang_lam', { id: 8 })]))
    expect((await viecDangMo(3, 5))?.id).toBe(8)
    expect(goi[0]!.duong).toBe('/api/v1/dia-ban/3/viec?gioi_han=30')
    datFetch(() => json([viec('xong')]))
    expect(await viecDangMo(3, 5)).toBeNull()
    expect([dangMo(viec('cho')), dangMo(viec('dang_lam')), dangMo(viec('loi')), dangMo(null)]).toEqual([true, true, false, false])
    expect([cauViec(viec('cho')), cauViec(viec('dang_lam'))]).toEqual(['Đang chờ máy chủ nhận việc…', 'Máy chủ đang xuất báo cáo…'])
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
    expect(PHAM_VI.some(p => p.label === 'Chỉ hồ sơ sửa sau bàn giao (bản bổ sung)')).toBe(true)      // câu cảnh báo chỉ tới đúng mục của ô Phạm vi
  })

  it('giờ máy chủ hiện theo giờ của máy đang xem; nhãn dùng chung với form Bước 5 trên máy', () => {
    const d = new Date(2026, 10, 15, 13, 21)
    expect(gioMay(d.toISOString())).toBe('15/11/2026 13:21')
    expect(gioMay('không phải giờ')).toBe('')
    expect([ngayVn('2026-11-15'), gioVn('2026-11-15 13:21:05'), ngayVn('')]).toEqual(['15/11/2026', '15/11/2026 13:21', ''])
    expect(PHAM_VI.map(p => p.value)).toEqual(['chua-ban-giao', 'tat-ca', 'sua-sau-ban-giao'])
    expect(PHAM_VI.every(p => p.value in NHAN_PHAM_VI)).toBe(true)
  })
})
