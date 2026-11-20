import { beforeEach, describe, expect, it } from 'vitest'
import { LoiApi } from '../src/api/client'
import { CAU_CHUA_CO_DIA_BAN, cauChuaCapDiaBan, NHO_NOI_LAM, TRANG_CAI_DAT, themTrangCaiDat, TRUNG_TAM, useNoiLam } from '../src/api/noi-lam'
import { trangThai, type KhoiDong, type NguCanh, type Trang } from '../src/api/trang-thai'
import { _datMoiTruong } from '../src/api/trung-tam'
import type { DemSua } from '../src/components/chung/dem-sua'
import { apSuKienDong, CAU_CHUA_CO_SO, CHE_DO_TRUNG_TAM, doiMaHoSo, hoSoCuaDong, LY_DO_TRUNG, MOI_TRANG, sheetSo, taoNguonTrungTam, tepHoSo,
  type SuKienSo, type TrangSo } from '../src/components/so_theo_doi/nguon'

const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '100' }
const json = (than: unknown, status = 200) => new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
interface Goi { duong: string; method: string; than: unknown }
function datFetch(tra: (duong: string, method: string, lan: number) => Response, coApp = true) {
  const goi: Goi[] = []
  _datMoiTruong(async (url, init) => {
    const g = { duong: decodeURIComponent(String(url).replace(PHIEN.may_chu, '')), method: init?.method ?? 'GET', than: init?.body ? JSON.parse(String(init.body)) : undefined }
    goi.push(g)
    return tra(g.duong, g.method, goi.length)
  }, coApp ? async () => PHIEN : null)
  return goi
}
const SO = { cot: ['STT', 'Mã tờ-thửa', 'Thông tin chủ', 'Loại đất', 'Đã thu GCN', 'Lý do chưa thu'], cot_vang: ['Đã thu GCN', 'Lý do chưa thu'],
  lua_chon: { 'Đã thu GCN': ['Chưa thu', 'Đã thu GCN', 'Không áp dụng'] }, an_san: ['Loại đất'], loc: [],
  cac_tab: [{ ten: 'THEO DÕI', nhan: 'Thửa phân loại', tong: 1234 }, { ten: 'HỒ SƠ OCR', nhan: 'Hồ sơ OCR', tong: 5 }], tab: 'THEO DÕI' }
const dong = (khoa: string, id: number, pb: number, them: Record<string, unknown> = {}) =>
  ({ 'Mã tờ-thửa': khoa, 'Đã thu GCN': 'Chưa thu', 'Lý do chưa thu': '', id, tab: 'THEO DÕI', phien_ban: pb, ...them })
const loc = { sheet: '', gcn: '(tất cả)', don: '(tất cả)', tim: '', canhBao: false, trang: 1 }

describe('nguồn Sổ theo dõi trên máy chủ trung tâm', () => {
  it('đọc một trang: tham số lọc / phân trang gửi đúng, kết quả về đúng dạng trang đang dùng', async () => {
    const goi = datFetch(() => json({ ...SO, tong: 1234, dong: [dong('12_34', 7, 1), dong('12_35', 8, 2)] }))
    const d = await taoNguonTrungTam(() => 3).doc({ ...loc, sheet: 'THEO DÕI', tim: 'nguyễn', gcn: 'Đã nộp', trang: 3 })
    expect(goi[0]!.duong).toBe(`/api/v1/dia-ban/3/so-theo-doi?tab=THEO+DÕI&tim=nguyễn&gcn=Đã+nộp&don=(tất+cả)&bo_qua=${2 * MOI_TRANG}&gioi_han=${MOI_TRANG}`)
    expect([d.che_do, d.sheet, d.tong, d.so_khop, d.trang, d.so_trang, d.moi_trang, d.link_sheet]).toEqual([CHE_DO_TRUNG_TAM, 'THEO DÕI', 1234, 1234, 3, 3, MOI_TRANG, null])
    expect(d.sheets).toEqual([{ ma: 'THEO DÕI', nhan: 'Thửa phân loại' }, { ma: 'HỒ SƠ OCR', nhan: 'Hồ sơ OCR' }])
    expect(d.cot.find(c => c.ten === 'Đã thu GCN')).toEqual({ ten: 'Đã thu GCN', sua: true, lua_chon: ['Chưa thu', 'Đã thu GCN', 'Không áp dụng'], an_san: false, thieu: false })
    expect(d.cot.find(c => c.ten === 'Loại đất')).toEqual({ ten: 'Loại đất', sua: false, lua_chon: null, an_san: true, thieu: false })
    expect(d.cau_dong).toBe('Dòng 1.001–1.002 / 1.234')
    expect(d.dong.map(r => [r['Mã tờ-thửa'], r.id, r.phien_ban, r._mo])).toEqual([['12_34', 7, 1, null], ['12_35', 8, 2, null]])
    expect(d.cot_mo).toEqual([])                                                    // máy chủ bản cũ: không có cột Xem hồ sơ
  })

  it('cột Xem hồ sơ: ô `_mo` máy chủ trả theo từng dòng đi thẳng ra trang; danh sách file và từng file PDF gọi theo id dòng', async () => {
    const mo = { ma: 'AB 000123', phien: 'ocr_thon_a', co: true }
    const COT_MO = ['Hồ sơ GCN/GT', 'Phiên GCN/GT', 'Đơn ĐKĐĐ', 'Phiên ĐKĐĐ']
    datFetch(() => json({ ...SO, cot_mo: COT_MO, tong: 3, dong: [dong('12_34', 7, 1, { _mo: mo }), dong('12_35', 8, 2, { _mo: { ma: 'X1', phien: '', co: false } }),
      dong('12_36', 9, 1, { _mo: null })] }))
    const d = await taoNguonTrungTam(() => 3).doc(loc)
    expect(d.dong.map(r => r._mo)).toEqual([mo, { ma: 'X1', phien: '', co: false }, null])
    expect(d.cot_mo).toEqual(COT_MO)

    const HS = { ma: 'AB 000123', phien: 'ocr_thon_a', tep: [{ id: 41, ten: 'AB 000123 - GCN.pdf', so_trang: 4, co: 2048 }] }
    const goi = datFetch(duong => (duong.endsWith('/ho-so') ? json(HS) : new Response('%PDF-1.4', { headers: { 'Content-Type': 'application/pdf' } })))
    expect(await hoSoCuaDong(7)).toEqual(HS)
    const b = await tepHoSo(7, 41)
    expect([b.type, await b.text()]).toEqual(['application/pdf', '%PDF-1.4'])
    expect(goi.map(g => [g.method, g.duong])).toEqual([['GET', '/api/v1/so-theo-doi/7/ho-so'], ['GET', '/api/v1/so-theo-doi/7/ho-so/tep/41']])
  })

  it('sắp theo cột và ô Chỉ dòng có cảnh báo gửi lên máy chủ; cột đang sắp lấy theo máy chủ trả về', async () => {
    const goi = datFetch(() => json({ ...SO, tong: 2, dong: [dong('12_35', 8, 2), dong('12_34', 7, 1)], sap: 'Thông tin chủ', giam: true }))
    const d = await taoNguonTrungTam(() => 3).doc({ ...loc, canhBao: true, sap: 'Thông tin chủ', giam: true })
    expect(goi[0]!.duong).toBe(`/api/v1/dia-ban/3/so-theo-doi?gcn=(tất+cả)&don=(tất+cả)&canh_bao=true&sap=Thông+tin+chủ&giam=true&bo_qua=0&gioi_han=${MOI_TRANG}`)
    expect([d.sap, d.giam, d.dong.map(r => r['Mã tờ-thửa'])]).toEqual(['Thông tin chủ', true, ['12_35', '12_34']])
    datFetch(() => json({ ...SO, tong: 1, dong: [dong('12_34', 7, 1)] }))                      // máy chủ bản cũ không trả sap / giam
    expect([(await taoNguonTrungTam(() => 3).doc(loc)).sap, (await taoNguonTrungTam(() => 3).doc(loc)).giam]).toEqual(['', false])
  })

  it('xem theo thôn: theo / thon gửi lên máy chủ, tổng hợp từng thôn và cờ Google Sheet về trang; máy chủ bản cũ thì tắt hết', async () => {
    const NHOM = [{ ten: 'Thôn A', tong: 3, gcn: 1, don: 0, thieu: 2 }, { ten: 'Chưa gán thôn', tong: 1, gcn: 0, don: 0, thieu: 1 }]
    const goi = datFetch(() => json({ ...SO, tong: 2, dong: [dong('12_34', 7, 1)], theo: 'thon', thon: 'Thôn A', nhom_thon: NHOM,
      co_thon: true, co_thon_cu: false, google_sheet: true, duoc_sua: true }))
    const d = await taoNguonTrungTam(() => 3).doc({ ...loc, theo: 'thon', thon: 'Thôn A', gcn: 'Chưa nộp', don: 'Chưa nộp' })
    expect(goi[0]!.duong).toBe(`/api/v1/dia-ban/3/so-theo-doi?gcn=Chưa+nộp&don=Chưa+nộp&theo=thon&thon=Thôn+A&bo_qua=0&gioi_han=${MOI_TRANG}`)
    expect([d.theo, d.thon, d.nhom_thon, d.co_thon, d.co_thon_cu, d.google_sheet, d.duoc_sua]).toEqual(['thon', 'Thôn A', NHOM, true, false, true, true])
    datFetch(() => json({ ...SO, tong: 1, dong: [dong('12_34', 7, 1)] }))
    const cu = await taoNguonTrungTam(() => 3).doc(loc)
    expect([cu.theo, cu.thon, cu.nhom_thon, cu.co_thon, cu.co_thon_cu, cu.google_sheet, cu.duoc_sua]).toEqual(['', '', null, false, false, false, false])
  })

  it('Google Sheet sổ theo thôn: mở, xem / thêm / bỏ Gmail chia sẻ gọi đúng tuyến của địa bàn', async () => {
    const goi = datFetch((duong, method) => json(method === 'GET' ? { url: 'u', nguoi: [] } : duong.endsWith('google-sheet') ? { url: 'u' } : { cau: 'xong' }))
    const s = sheetSo(3)
    expect(await s.mo()).toEqual({ url: 'u' })
    expect(await s.chiaSe()).toEqual({ url: 'u', nguoi: [] })
    await s.them('a@gmail.com')
    await s.bo('a@gmail.com')
    expect(goi.map(g => [g.method, g.duong, g.than])).toEqual([
      ['POST', '/api/v1/dia-ban/3/so-theo-doi/google-sheet', undefined], ['GET', '/api/v1/dia-ban/3/so-theo-doi/chia-se', undefined],
      ['POST', '/api/v1/dia-ban/3/so-theo-doi/chia-se', { email: 'a@gmail.com' }],
      ['DELETE', '/api/v1/dia-ban/3/so-theo-doi/chia-se?email=a@gmail.com', undefined]])
  })

  it('trang vượt số trang (lọc vừa thu hẹp) → về trang cuối; không khớp dòng nào có câu riêng; chưa có sổ thì báo rõ', async () => {
    const goi = datFetch((d) => json({ ...SO, tong: 600, dong: d.includes('bo_qua=2000') ? [] : [dong('1_1', 1, 1)] }))
    const d = await taoNguonTrungTam(() => 3).doc({ ...loc, trang: 5 })
    expect(goi.map(g => /bo_qua=(\d+)/.exec(g.duong)![1])).toEqual(['2000', '500'])
    expect([d.trang, d.so_trang, d.cau_dong]).toEqual([2, 2, 'Dòng 501–501 / 600'])
    datFetch(() => json({ ...SO, tong: 0, dong: [] }))
    expect((await taoNguonTrungTam(() => 3).doc({ ...loc, tim: 'không có' })).cau_dong).toBe('Không có dòng nào khớp bộ lọc.')
    datFetch(() => json({ ...SO, cac_tab: [], tab: '', tong: 0, dong: [] }))
    const e = await taoNguonTrungTam(() => 3).doc(loc).catch(x => x) as LoiApi
    expect(e.loi).toBe(CAU_CHUA_CO_SO)
    expect(CAU_CHUA_CO_SO.startsWith('Chưa có sổ')).toBe(true)                  // trang hiện câu này ở mức cảnh báo, không phải lỗi
  })

  it('lưu theo dòng: mỗi thửa một lệnh sửa mang phien_ban của dòng; dòng không còn thì liệt kê', async () => {
    const dem: DemSua = {
      '12_34': { dong: dong('12_34', 7, 1), o: { 'Đã thu GCN': { goc: 'Chưa thu', moi: 'Đã thu GCN' }, 'Lý do chưa thu': { goc: '', moi: 'đi vắng' } } },
      '9_9': { dong: dong('9_9', 9, 4), o: { 'Lý do chưa thu': { goc: '', moi: 'x' } } },
    }
    const goi = datFetch(d => (d.endsWith('/9') ? json({ loi: 'Không có dòng này trong sổ theo dõi.', ma: 'khong_co' }, 404) : json({ khong_doi: false, dong: {} })))
    const kq = await taoNguonTrungTam(() => 3).luu('THEO DÕI', dem)
    expect(goi.map(g => [g.method, g.duong, g.than])).toEqual([
      ['PATCH', '/api/v1/so-theo-doi/7', { phien_ban: 1, thay_doi: { 'Đã thu GCN': 'Đã thu GCN', 'Lý do chưa thu': 'đi vắng' } }],
      ['PATCH', '/api/v1/so-theo-doi/9', { phien_ban: 4, thay_doi: { 'Lý do chưa thu': 'x' } }]])
    expect(kq).toEqual({ ghi_may: 0, ghi: [['12_34', 'Đã thu GCN'], ['12_34', 'Lý do chưa thu']], xung_dot: [], khong_co: ['9_9'], canh_bao: [],
      cau: 'Đã lưu 1 thửa.' })
  })

  it('người khác vừa sửa dòng đó: ô họ không đụng tới ghi tiếp lên bản mới, ô họ cũng sửa thì không đè mà báo trùng', async () => {
    const dem: DemSua = { '12_34': { dong: dong('12_34', 7, 1), o: {
      'Đã thu GCN': { goc: 'Chưa thu', moi: 'Đã thu GCN' },          // người kia KHÔNG đụng ô này
      'Lý do chưa thu': { goc: '', moi: 'đi vắng' },                  // người kia vừa ghi "đã chuyển đi"
    } } }
    const moi = dong('12_34', 7, 2, { 'Lý do chưa thu': 'đã chuyển đi' })
    const goi = datFetch((_d, _m, lan) => (lan === 1 ? json({ loi: 'Dòng này vừa được người khác sửa', ma: 'du_lieu_doi', hien_tai: moi }, 409) : json({ khong_doi: false, dong: {} })))
    const kq = await taoNguonTrungTam(() => 3).luu('THEO DÕI', dem)
    expect(goi[1]!.than).toEqual({ phien_ban: 2, thay_doi: { 'Đã thu GCN': 'Đã thu GCN' } })
    expect(kq.ghi).toEqual([['12_34', 'Đã thu GCN']])
    expect(kq.xung_dot).toEqual([{ khoa: '12_34', cot: 'Lý do chưa thu', ly_do: LY_DO_TRUNG, hien_tai: 'đã chuyển đi' }])

    // người kia ghi đúng giá trị mình định ghi → coi như đã ghi, không gửi lại; lỗi khác (không có quyền) thì dừng và báo nguyên câu
    const trung = dong('12_34', 7, 2, { 'Đã thu GCN': 'Đã thu GCN', 'Lý do chưa thu': 'đi vắng' })
    const g2 = datFetch(() => json({ loi: 'x', ma: 'du_lieu_doi', hien_tai: trung }, 409))
    const kq2 = await taoNguonTrungTam(() => 3).luu('THEO DÕI', dem)
    expect([g2.length, kq2.ghi.length, kq2.xung_dot.length]).toEqual([1, 2, 0])
    datFetch(() => json({ loi: 'Bạn không có quyền sửa địa bàn này.', ma: 'khong_du_quyen' }, 403))
    const e = await taoNguonTrungTam(() => 3).luu('THEO DÕI', dem).catch(x => x) as LoiApi
    expect([e.status, e.loi]).toEqual([403, 'Bạn không có quyền sửa địa bàn này.'])
  })
})

describe('Nơi làm dùng chung giữa các trang', () => {
  const DS = [{ id: 1, ma: 'bac_ninh/cam_ly', ten_tinh: 'Bắc Ninh', ten_xa: 'Cẩm Lý' }, { id: 4, ma: 't/p', ten_tinh: 'T', ten_xa: 'P' }]
  beforeEach(() => {
    localStorage.clear()
    trangThai.nguCanh = null
  })

  it('không có app (trình duyệt thường) → không có máy chủ trung tâm, dù lần trước đã chọn', async () => {
    localStorage.setItem(NHO_NOI_LAM, TRUNG_TAM)
    datFetch(() => json(DS), false)
    const nl = useNoiLam()
    await nl.sanSang
    expect([nl.tt.coTrungTam, nl.tt.noiLam]).toEqual([false, 'may'])
  })

  it('có app: nhớ lựa chọn lần trước (trang Cài đặt chọn, trang khác theo); địa bàn theo ô Địa bàn làm việc', async () => {
    datFetch(() => json(DS))
    let nl = useNoiLam()
    await nl.sanSang
    expect([nl.tt.coTrungTam, nl.tt.noiLam]).toEqual([true, 'may'])
    expect([nl.chon(TRUNG_TAM), nl.chon(TRUNG_TAM), localStorage.getItem(NHO_NOI_LAM)]).toEqual([true, false, TRUNG_TAM])
    trangThai.nguCanh = { dia_ban: 't/p', ten_xa: 'P' } as NguCanh
    nl = useNoiLam()
    await nl.sanSang
    expect(nl.tt.noiLam).toBe(TRUNG_TAM)                                        // trang khác mở sau: theo lựa chọn đã nhớ
    await nl.napDiaBan()
    expect(nl.tt.diaBanId).toBe(4)                                              // trùng mã với ô Địa bàn làm việc
    trangThai.nguCanh = { dia_ban: 'bac_ninh/cam_ly', ten_xa: 'Cẩm Lý' } as NguCanh
    await nl.napDiaBan()
    expect(nl.tt.diaBanId).toBe(1)                                              // đổi ô Địa bàn làm việc → địa bàn trên máy chủ theo
  })

  it('địa bàn đang chọn chưa được cấp trên máy chủ → báo rõ, không tự chọn địa bàn khác', async () => {
    datFetch(() => json(DS))
    const nl = useNoiLam()
    trangThai.nguCanh = { dia_ban: 'bac_ninh/viet_yen', ten_xa: 'Việt Yên' } as NguCanh
    const e = await nl.napDiaBan().catch(x => x) as LoiApi
    expect([e.loi, nl.tt.diaBanId]).toEqual([cauChuaCapDiaBan('Việt Yên'), null])
    expect(e.loi).toContain('Việt Yên')
    datFetch(() => json([]))
    const e2 = await useNoiLam().napDiaBan().catch(x => x) as LoiApi
    expect(e2.loi).toBe(CAU_CHUA_CO_DIA_BAN)
  })

  it('trang Cài đặt chỉ thêm vào danh sách trang khi app trao được phiên máy chủ trung tâm, một lần', async () => {
    const ds = (): Trang[] => [{ ma: 'tien_do', tieu_de: 'Tiến độ', nhom: 'Tổng quan', bieu_tuong: 'monitoring', duong_dan: '/tien_do',
      mac_dinh: false, can_dia_ban: true, can_kho: true }]
    trangThai.khoiDong = { trang: ds() } as KhoiDong
    datFetch(() => json(DS), false)
    await themTrangCaiDat()
    expect(trangThai.khoiDong.trang.map(t => t.ma)).toEqual(['tien_do'])
    datFetch(() => json(DS))
    await themTrangCaiDat()
    await themTrangCaiDat()
    expect(trangThai.khoiDong.trang.map(t => t.ma)).toEqual(['tien_do', TRANG_CAI_DAT.ma])
    trangThai.khoiDong = null
  })
})

describe('trang Sổ theo dõi tự cập nhật theo sự kiện của máy chủ trung tâm', () => {
  const trang = (): TrangSo => ({ sheet: 'THEO DÕI', dong: [{ id: 7, phien_ban: 1, STT: '501', 'Mã tờ-thửa': '12_34', 'Ghi chú': '', _mo: null },
    { id: 8, phien_ban: 3, STT: '502', 'Mã tờ-thửa': '12_35', 'Ghi chú': 'cũ', _mo: null }] }) as unknown as TrangSo

  it('dòng người khác vừa sửa thay tại chỗ; dòng ngoài trang, sheet khác, bản không mới hơn thì bỏ qua', () => {
    const t = trang()
    expect(apSuKienDong(t, { kieu: 'dong', tab: 'THEO DÕI', dong: { id: 7, phien_ban: 2, STT: '1', 'Mã tờ-thửa': '12_34', 'Ghi chú': 'người khác gõ' } })).toBe(true)
    expect(t.dong[0]).toEqual({ id: 7, phien_ban: 2, STT: '501', 'Mã tờ-thửa': '12_34', 'Ghi chú': 'người khác gõ', _mo: null })
    expect(apSuKienDong(t, { kieu: 'dong', tab: 'THEO DÕI', dong: { id: 8, phien_ban: 3, 'Ghi chú': 'bản mình vừa lưu' } })).toBe(false)
    expect(apSuKienDong(t, { kieu: 'dong', tab: 'HỒ SƠ OCR', dong: { id: 7, phien_ban: 9 } })).toBe(false)
    expect(apSuKienDong(t, { kieu: 'dong', tab: 'THEO DÕI', dong: { id: 99, phien_ban: 9 } })).toBe(false)
    expect(t.dong[1]!['Ghi chú']).toBe('cũ')
  })

  it('dòng thay tại chỗ giữ ô Xem hồ sơ của dòng cũ; mã / phiên hồ sơ của dòng đổi thì báo để trang đọc lại', () => {
    const COT_MO = ['Hồ sơ GCN/GT', 'Phiên GCN/GT', 'Đơn ĐKĐĐ', 'Phiên ĐKĐĐ']
    const mo = { ma: 'AB 000123', phien: 'ocr_thon_a', co: true }
    const t = trang()
    const cu = { ...t.dong[0]!, 'Hồ sơ GCN/GT': 'AB 000123', 'Phiên GCN/GT': 'ocr_thon_a', _mo: mo }
    t.dong = [cu, t.dong[1]!]
    const moi = { id: 7, phien_ban: 2, 'Mã tờ-thửa': '12_34', 'Ghi chú': 'người khác gõ', 'Hồ sơ GCN/GT': 'AB 000123', 'Phiên GCN/GT': 'ocr_thon_a' }
    expect(apSuKienDong(t, { kieu: 'dong', tab: 'THEO DÕI', dong: moi })).toBe(true)
    expect(t.dong[0]!._mo).toEqual(mo)
    expect(doiMaHoSo(cu, moi, COT_MO)).toBe(false)                                  // chỉ đổi Ghi chú: ô Xem hồ sơ còn đúng
    expect(doiMaHoSo(cu, { ...moi, 'Hồ sơ GCN/GT': 'AB 000124' }, COT_MO)).toBe(true)
    expect(doiMaHoSo(cu, { ...moi, 'Đơn ĐKĐĐ': 'CHUACOGIAY_1_2_3' }, COT_MO)).toBe(true)      // ô trống (undefined) thành có mã
    expect(doiMaHoSo(cu, { ...moi, 'Hồ sơ GCN/GT': 'AB 000124' })).toBe(false)     // máy chủ bản cũ không trả cot_mo: không đọc lại
  })

  it('nghe: chỉ sự kiện của địa bàn đang xem — sửa một dòng thành "dong", sổ đổi cả loạt thành "so"', async () => {
    const khoi = (id: number, loai: string, du: unknown) => `id: ${id}\nevent: ${loai}\ndata: ${JSON.stringify(du)}\n\n`
    const ma = new TextEncoder()
    const than = [
      khoi(11, 'sua', { doi_tuong: 'theo_doi_thua', doi_tuong_id: '7', dia_ban_id: 3, du_lieu: { tab: 'THEO DÕI', dong: { id: 7, phien_ban: 2 } } }),
      khoi(12, 'sua', { doi_tuong: 'theo_doi_thua', doi_tuong_id: '9', dia_ban_id: 4, du_lieu: { tab: 'THEO DÕI', dong: { id: 9, phien_ban: 2 } } }),
      khoi(13, 'sua', { doi_tuong: 'theo_doi', doi_tuong_id: '3', dia_ban_id: 3, du_lieu: { them: 2, buoc_2: 'p1' } }),
      khoi(14, 'sua', { doi_tuong: 'viec', doi_tuong_id: '5', dia_ban_id: 3, du_lieu: {} }),
      'event: het_phien\ndata: {}\n\n']
    const goi: string[] = []
    _datMoiTruong(async url => {
      goi.push(String(url))
      return new Response(new ReadableStream({ start(c) { for (const k of than) c.enqueue(ma.encode(k)); c.close() } }), { headers: { 'Content-Type': 'text/event-stream' } })
    }, async () => PHIEN)
    const nhan: SuKienSo[] = [], ketNoi: boolean[] = []
    taoNguonTrungTam(() => 3).nghe!(10, sk => nhan.push(sk), c => ketNoi.push(c))
    await new Promise<void>((xong, hong) => {
      let lan = 0
      const t = setInterval(() => { if (ketNoi.length === 2) { clearInterval(t); xong() } else if (++lan > 200) { clearInterval(t); hong(new Error('chờ quá lâu')) } }, 5)
    })
    expect(goi).toEqual(['https://may-chu.example/api/v1/su-kien?tu=10'])
    expect(nhan).toEqual([{ kieu: 'dong', tab: 'THEO DÕI', dong: { id: 7, phien_ban: 2 } }, { kieu: 'so' }])
  })
})
