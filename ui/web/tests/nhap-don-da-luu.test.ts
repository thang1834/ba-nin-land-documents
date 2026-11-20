// Đơn đã lưu của trang Nhập đơn (11/11/2026): nạp một đơn đã lưu vào form để sửa (don.moDaLuu), trạng thái form gửi kèm lúc lưu
// (chupForm), nhãn của cột Theo ngày (da-luu.nhanThua, nhanKhop).
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { LoiApi } from '../src/api/client'
import {
  cauReChuot, conThieu, docRongCot, ghiRongCot, kepRongCot, KHOA_RONG_COT, nhanKhop, nhanLoaiDon, nhanThua, RONG_COT_MAC_DINH, RONG_COT_MAX, RONG_COT_MIN,
} from '../src/components/nhap_don/da-luu'
import {
  boDongTrongCuoi, CAU_KHONG_FORM, dongCoChu, dongTrong, KHAC_CU, mucMau, NGUON_GOC_DAT_O, NGUON_GOC_NONG_NGHIEP, quenDonNho, taoDon, type MacDinh, type MoDaLuu,
  type PhienDon,
} from '../src/components/nhap_don/don'

const MD: MacDinh = { dia_ban: 't/p', mau: [{ ma: 'dat_o', nhan: 'Đất ở' }], hom_nay: '2026-11-11', dia_chi_thon: ['Thôn A, p, t'], dia_chi_mac_dinh: '',
  loai_dat: { dat_o: [['ONT', 'Đất ở nông thôn']], nn1: [], nnN: [] }, loai_dat_mac_dinh: { dat_o: 'ONT', nn1: '', nnN: '' }, thoi_han: [],
  nguon_goc: [], giay_to_mac_dinh: ['CCCD', '', ''], dien_thoai: true, goi_y_to: '' }
const phien = (id: string, cccd = { so: '', ho_ten: '', nguon: '' }): PhienDon =>
  ({ id, rev: 1, anh: { chu_ky: { cat: false }, truoc: { cat: true } }, cccd, dang_mo: true, du: false, co_cccd: true, chua_doc: false })

/** Máy chủ giả: mặc định + phiên trả ngay; /da-luu/mo trả theo `mo` (hàm) — test điều khiển lúc trả. */
function gia(mo: (id: string) => Promise<MoDaLuu>) {
  const goi: string[] = []
  return {
    goi,
    api: {
      get: <T,>(url: string) => Promise.resolve((url.includes('mac-dinh') ? MD : phien('phienmoi')) as unknown as T),
      post: <T,>(url: string, than?: unknown) => {
        goi.push(url)
        if (url.endsWith('/da-luu/mo')) return mo((than as { id: string }).id) as unknown as Promise<T>
        if (url.includes('dien-thoai/phien')) return Promise.resolve(phien('phienmoi') as unknown as T)
        if (url.endsWith('/thua')) return Promise.resolve({ co_buoc1: true, loi: '', thua: [] } as unknown as T)
        return Promise.resolve({ html: '<p>x</p>', ten_file: 'a.docx' } as unknown as T)
      },
    },
  }
}
const xa = async () => { for (let i = 0; i < 6; i++) await Promise.resolve(); await nextTick() }

beforeEach(() => { quenDonNho(); vi.useRealTimers() })

describe('Nhập đơn — đơn đã lưu (11/11/2026)', () => {
  it('moDaLuu: form về đúng trạng thái đã lưu, phiên đơn mới có ảnh cũ, họ tên đã sửa tay không bị thẻ điền đè; chupForm gửi lại được', async () => {
    const bao = vi.fn()
    const luu = { mau: 'nnN', ho_ten: 'Nguyễn Văn Sửa Tay', cccd: '001', dia_chi: KHAC_CU, dia_chi_go: 'Số 1', gt: ['CCCD', 'Sổ hộ khẩu'],
      bang: [{ thua: '5', to: '9' }], loai: { dat_o: ['ONT'], nn1: [], nnN: [] }, khoa_la: 'bỏ qua', email: 42 }
    const g = gia(id => Promise.resolve({ id, ma: 'CHUACOGIAY_1_9_5', thon: 'A', mau: 'nnN', form: luu, luu_luc: '2026-11-11 09:00',
      co_chu_ky: false, ngay_don: '11/11/2026', phien: phien('phiencu', { so: '001', ho_ten: 'NGUYEN VAN THE', nguon: 'qr' }) }))
    const t = taoDon(g.api, { baoDien: bao })
    await t.napMacDinh(false)
    await xa()
    t.f.ho_ten = 'đang gõ dở'
    expect(await t.moDaLuu('20261111_090000_abcd')).toBe(true)
    expect(t.sua.value).toEqual({ id: '20261111_090000_abcd', ma: 'CHUACOGIAY_1_9_5', thon: 'A', luu_luc: '2026-11-11 09:00', co_chu_ky: false, ngay_don: '11/11/2026' })
    expect(t.f.mau).toBe('nnN')
    expect(t.f.ho_ten).toBe('Nguyễn Văn Sửa Tay')
    expect(t.f.dia_chi).toBe('Số 1')                                         // đơn lưu bằng bản cũ: mục Khác → chữ gõ tay kèm (doiFormCu)
    expect(t.f.gt).toEqual(['CCCD', 'Sổ hộ khẩu', ''])                       // bù đủ ba ô giấy tờ
    // bù ô thiếu; thời hạn / nguồn gốc còn trống của thửa đã có tờ + thửa nhận mặc định (20/11/2026)
    expect(t.f.bang[0]).toEqual({ thua: '5', to: '9', dia_chi: '', dien_tich: '', loai_dat: '', thoi_han: 'Lâu dài', nguon_goc: NGUON_GOC_NONG_NGHIEP })
    expect(t.f.bang).toHaveLength(1)                                         // 12/11/2026: đơn đã lưu không bù dòng trống — thêm thửa thì ＋ Thêm dòng
    t.themDong()
    expect(t.f.bang).toHaveLength(2)
    t.f.bang.pop()
    expect(t.f.email).toBe('')                                               // sai kiểu → giữ giá trị form
    expect('khoa_la' in t.f).toBe(false)
    expect(t.don.id).toBe('phiencu')
    expect(t.duLieu.value.don_id).toBe('phiencu')
    await t.hoiPhien()                                                       // phiên trả thẻ đã đọc từ trước: không điền đè
    expect(bao).not.toHaveBeenCalled()
    expect(t.chupForm().ho_ten).toBe('Nguyễn Văn Sửa Tay')
    expect(t.chupForm()).not.toBe(t.f)
    t.donMoi()
    expect(t.sua.value).toBeNull()
    expect(t.f.ho_ten).toBe('')
  })

  it('đơn lưu không kèm form → báo lỗi, form giữ nguyên; phản hồi về sau Đơn mới bị bỏ', async () => {
    let tra!: (v: MoDaLuu) => void
    const cho = new Promise<MoDaLuu>(a => { tra = a })
    let lan = 0
    const g = gia(id => (++lan === 1 ? Promise.resolve({ id, ma: 'M', thon: 'A', mau: 'dat_o', form: null, luu_luc: '', phien: phien('p1') }) : cho))
    const t = taoDon(g.api)
    await t.napMacDinh(false)
    await xa()
    t.f.ho_ten = 'đang gõ'
    await expect(t.moDaLuu('x')).rejects.toMatchObject({ loi: CAU_KHONG_FORM })
    expect(t.f.ho_ten).toBe('đang gõ')
    expect(t.sua.value).toBeNull()
    const p = t.moDaLuu('y')
    t.donMoi()                                                               // người dùng bấm Đơn mới trong lúc chờ
    tra({ id: 'y', ma: 'M2', thon: 'A', mau: 'dat_o', form: { ho_ten: 'người cũ' }, luu_luc: '', phien: phien('p2') })
    expect(await p).toBe(false)
    expect(t.f.ho_ten).toBe('')
    expect(t.sua.value).toBeNull()
    expect(new LoiApi(422, 'x', 'y')).toBeInstanceOf(LoiApi)
  })

  it('nhanThua: một thửa → tờ · thửa; nhiều thửa → không ghi gì; thiếu tờ / thửa → mã hồ sơ', () => {
    expect(nhanThua({ ma: 'M', to: '23', thua: '67', so_thua: 1 })).toBe('Tờ 23 · thửa 67')
    expect(nhanThua({ ma: 'M', to: '9', thua: '5', so_thua: 3 })).toBe('')
    expect(nhanThua({ ma: 'M', to: '', thua: '', so_thua: 15 })).toBe('')
    expect(nhanThua({ ma: 'CHUACOGIAY_1_9_5', to: '', thua: '', so_thua: 0 })).toBe('CHUACOGIAY_1_9_5')
  })

  it('daGo: form trống → chưa gõ; có chữ, có thửa hay có ảnh → đã gõ; đơn đã lưu vừa nạp → chưa đổi, tra phân loại không điền đè ô đã lưu', async () => {
    const luu = { mau: 'nnN', ho_ten: 'A', bang: [{ thua: '5', to: '9', dien_tich: '80', thoi_han: 'Lâu dài', nguon_goc: 'Nhà nước giao đất' }],
      loai: { dat_o: [], nn1: [], nnN: [] } }
    const p0 = { ...phien('p0'), rev: 0, anh: {} }                            // phiên đơn mới của máy chủ: chưa có ảnh nào
    const coThua = { co_buoc1: true, loi: '', thua: [{ to: '9', thua: '5', co: true, tdp: '', sheet: '', chu: '', dien_tich: '120,5', loai_dat: 'LUC' }] }
    const api = {
      get: <T,>(url: string) => Promise.resolve((url.includes('mac-dinh') ? MD : p0) as unknown as T),
      post: <T,>(url: string, than?: unknown) => Promise.resolve((url.endsWith('/da-luu/mo')
        ? { id: (than as { id: string }).id, ma: 'M', thon: 'A', mau: 'nnN', form: luu, luu_luc: '', phien: { ...phien('pcu'), rev: 3 } }
        : url.endsWith('/thua') ? coThua : url.includes('dien-thoai/phien') ? p0 : { html: '<p>x</p>', ten_file: 'a.docx' }) as unknown as T),
    }
    const t = taoDon(api, {})
    await t.napMacDinh(false)
    await xa()
    expect(t.daGo()).toBe(false)
    t.f.ho_ten = 'x'
    expect(t.daGo()).toBe(true)
    t.donMoi()
    await xa()
    expect(t.daGo()).toBe(false)
    t.f.bang[0]!.dia_chi = 'Thôn A, p, t'                                    // địa chỉ điền sẵn không tính là đã gõ
    expect(t.daGo()).toBe(false)
    t.f.bang[0]!.thua = '5'
    expect(t.daGo()).toBe(true)
    t.donMoi()
    await xa()
    t.don.rev = 2                                                            // phiên chỉ đổi rev, chưa có ảnh (bản web: rev bắt đầu từ 1) → chưa gõ
    expect(t.daGo()).toBe(false)
    t.don.tt = { ...p0, rev: 2, anh: { truoc: { cat: true } } }              // điện thoại đã gửi ảnh CCCD / chữ ký vào phiên
    expect(t.daGo()).toBe(true)
    t.donMoi()
    await xa()
    expect(await t.moDaLuu('20261111_090000_abcd')).toBe(true)
    expect(t.daGo()).toBe(false)                                             // vừa nạp: chưa đổi gì
    await t.traThua()                                                        // thửa 9/5 có trong phân loại (DT 120,5, LUC): ô đã lưu giữ nguyên, Mục đích để trống giữ trống
    expect([t.f.bang[0]!.dien_tich, t.f.bang[0]!.loai_dat]).toEqual(['80', ''])
    t.themDong()                                                             // dòng trống cuối bảng không tính
    expect(t.daGo()).toBe(false)
    t.f.ho_ten = 'B'
    expect(t.daGo()).toBe(true)
    t.f.ho_ten = 'A'
    expect(t.daGo()).toBe(false)
    t.don.rev = 4                                                            // chụp lại CCCD / ký lại
    expect(t.daGo()).toBe(true)
    t.f.bang[0]!.thua = '6'                                                  // đổi thửa của dòng đã lưu: lại tự điền như đơn mới
    coThua.thua[0]!.thua = '6'
    await t.traThua()
    expect([t.f.bang[0]!.dien_tich, t.f.bang[0]!.loai_dat]).toEqual(['80', 'LUC'])          // diện tích đã gõ giữ nguyên
  })

  it('20/11/2026: đơn đã lưu / đơn điện thoại còn ô trống → Diện tích theo danh sách phân loại, Thời hạn Lâu dài, Nguồn gốc theo loại đơn; đơn mới một thửa: điền sẵn ngay (không tính là đã gõ), đổi loại đơn đổi nguồn gốc, ô đã gõ giữ', async () => {
    const luu = { mau: 'nnN', ho_ten: 'A', bang: [{ thua: '5', to: '9' }, { thua: '6', to: '9', thoi_han: '-/-', nguon_goc: 'Nhận thừa kế' }],
      loai: { dat_o: [], nn1: [], nnN: [] } }
    const coThua = { co_buoc1: true, loi: '', thua: [{ to: '9', thua: '5', co: true, tdp: '', sheet: '', chu: '', dien_tich: '120,5', loai_dat: 'LUC' },
      { to: '9', thua: '6', co: true, tdp: '', sheet: '', chu: '', dien_tich: '75', loai_dat: 'LUC' }] }
    const api = {
      get: <T,>(url: string) => Promise.resolve((url.includes('mac-dinh') ? MD : { ...phien('p0'), rev: 0, anh: {} }) as unknown as T),
      post: <T,>(url: string, than?: unknown) => Promise.resolve((url.endsWith('/da-luu/mo')
        ? { id: (than as { id: string }).id, ma: 'M', thon: 'A', mau: 'nnN', form: luu, luu_luc: '', phien: { ...phien('pcu'), rev: 3 } }
        : url.endsWith('/thua') ? coThua : { html: '<p>x</p>', ten_file: 'a.docx' }) as unknown as T),
    }
    const t = taoDon(api, {})
    await t.napMacDinh(false)
    await xa()
    // form trống đơn đất ở: điền sẵn có thu tiền + Lâu dài, vẫn là chưa gõ (người dùng: "phần nguồn gốc sử dụng sao chưa thấy điền sẵn")
    expect([t.f.thoi_han, t.f.nguon_goc, t.daGo()]).toEqual(['Lâu dài', NGUON_GOC_DAT_O, false])
    t.f.mau = 'nnN'
    await nextTick()
    // bảng nhiều thửa: mọi dòng điền sẵn (20/11/2026, người dùng: "bên nhiều thửa chưa điền sẵn thời hạn…"), vẫn là chưa gõ, chưa là thửa
    expect(t.f.bang.every(r => r.thoi_han === 'Lâu dài' && r.nguon_goc === NGUON_GOC_NONG_NGHIEP)).toBe(true)
    expect([t.f.bang.some(dongCoChu), t.daGo()]).toEqual([false, false])
    t.f.mau = 'nn1'
    await nextTick()
    expect(t.f.nguon_goc).toBe(NGUON_GOC_NONG_NGHIEP)                                  // đổi sang nông nghiệp: không thu tiền
    t.f.nguon_goc = 'Nhận chuyển nhượng'
    t.f.mau = 'dat_o'
    await nextTick()
    expect(t.f.nguon_goc).toBe('Nhận chuyển nhượng')                                    // người đã gõ: giữ
    expect(t.daGo()).toBe(true)
    t.donMoi()
    expect([t.f.thoi_han, t.f.nguon_goc, t.daGo()]).toEqual(['Lâu dài', NGUON_GOC_DAT_O, false])   // Đơn mới: điền sẵn lại
    await xa()
    expect(await t.moDaLuu('dl')).toBe(true)
    await t.traThua()
    const r = t.f.bang.map(x => [x.dien_tich, x.loai_dat, x.thoi_han, x.nguon_goc])
    expect(r).toEqual([['120,5', '', 'Lâu dài', NGUON_GOC_NONG_NGHIEP], ['75', '', '-/-', 'Nhận thừa kế']])   // Mục đích để trống lúc lưu giữ trống
    expect(t.daGo()).toBe(false)                                                        // chỉ máy điền, chưa sửa gì: rời đơn không hỏi (20/11/2026)
    t.f.bang[0]!.dien_tich = '121'
    expect(t.daGo()).toBe(true)                                                         // người sửa một ô: hỏi lại
  })

  it('boDongTrongCuoi:bỏ dòng chưa nhập ở cuối bảng (chỉ có địa chỉ điền sẵn), giữ dòng trống ở giữa; không còn dòng nào → một dòng trống', () => {
    const d = (thua: string, dia_chi = 'Thôn A') => ({ ...dongTrong(), thua, dia_chi })
    expect(boDongTrongCuoi([d('5'), d(''), d('7'), d(''), d('', '')]).map(r => r.thua)).toEqual(['5', '', '7'])
    expect(boDongTrongCuoi([{ ...dongTrong(), dien_tich: '12,5' }, d('')])).toHaveLength(1)      // ô nào ngoài địa chỉ có chữ là dòng đã nhập
    expect(boDongTrongCuoi([d(''), d('  ')])).toEqual([dongTrong()])
    expect(boDongTrongCuoi([])).toEqual([dongTrong()])
  })

  it('mucMau: đang sửa đơn đã lưu thì tab của loại đơn khác khóa; đơn mới không khóa tab nào', () => {
    const ds = [{ ma: 'dat_o' as const, nhan: 'Đất ở' }, { ma: 'nn1' as const, nhan: 'Nông nghiệp 1 thửa' }, { ma: 'nnN' as const, nhan: 'Nông nghiệp nhiều thửa' }]
    expect(mucMau(ds, 'nnN', true).map(m => [m.value, m.disabled])).toEqual([['dat_o', true], ['nn1', true], ['nnN', false]])
    expect(mucMau(ds, 'nnN', false).every(m => !m.disabled)).toBe(true)
    expect(mucMau(ds, 'dat_o', true)[0]).toEqual({ label: 'Đất ở', value: 'dat_o', disabled: false })
  })

  it('nhanLoaiDon: loại đơn viết tắt ở hàng đơn — Đất ở / NN / NNNT; bản ghi không ghi mẫu → không hiện', () => {
    expect(['dat_o', 'nn1', 'nnN'].map(m => nhanLoaiDon(m)!.ngan)).toEqual(['Đất ở', 'NN', 'NNNT'])
    expect(nhanLoaiDon('nnN')!.day_du).toBe('Nông nghiệp nhiều thửa')
    expect(nhanLoaiDon('')).toBeNull()
  })

  it('conThieu / cauReChuot: đơn chưa ký, thiếu CCCD đổi màu; rê chuột ra giờ lưu + điều còn thiếu, không có câu nạp form', () => {
    expect(conThieu({ co_chu_ky: true, co_gt: true })).toEqual([])
    expect(conThieu({ co_chu_ky: false, co_gt: false })).toEqual(['chưa ký', 'thiếu CCCD'])
    expect(cauReChuot({ ho_ten: '', gio: '09:05', co_chu_ky: true, co_gt: true })).toBe('Lưu lúc 09:05')
    expect(cauReChuot({ ho_ten: '', gio: '09:05', co_chu_ky: false, co_gt: true })).toBe('Lưu lúc 09:05 — chưa ký')
    expect(cauReChuot({ ho_ten: '', gio: '09:05', co_chu_ky: false, co_gt: false })).toBe('Lưu lúc 09:05 — chưa ký, thiếu CCCD')
    expect(cauReChuot({ ho_ten: '', gio: '', co_chu_ky: true, co_gt: false })).toBe('Thiếu CCCD')
    expect(cauReChuot({ ho_ten: '', gio: '', co_chu_ky: true, co_gt: true })).toBe('')
    // 12/11/2026: họ tên đầy đủ ở dòng đầu (cột hẹp cắt họ tên dài)
    expect(cauReChuot({ ho_ten: ' Nguyễn Thị Người Thử Họ Tên Rất Dài ', gio: '09:05', co_chu_ky: false, co_gt: true }))
      .toBe('Nguyễn Thị Người Thử Họ Tên Rất Dài\nLưu lúc 09:05 — chưa ký')
    expect(cauReChuot({ ho_ten: 'Người Thử', gio: '', co_chu_ky: true, co_gt: true })).toBe('Người Thử')
  })

  it('độ rộng cột Theo ngày (12/11/2026): kẹp 200–480 px, nhớ / đọc lại theo trình duyệt; chưa có / hỏng / chặn lưu → 250', () => {
    localStorage.clear()
    expect([RONG_COT_MIN, RONG_COT_MAC_DINH, RONG_COT_MAX]).toEqual([200, 250, 480])
    expect([kepRongCot(120), kepRongCot(333.4), kepRongCot(9999), kepRongCot(Number.NaN), kepRongCot(0)]).toEqual([200, 333, 480, 250, 250])
    expect(docRongCot()).toBe(250)
    expect(ghiRongCot(1000)).toBe(480)
    expect(localStorage.getItem(KHOA_RONG_COT)).toBe('480')
    expect(docRongCot()).toBe(480)
    localStorage.setItem(KHOA_RONG_COT, '50')                               // giá trị ngoài giới hạn: đọc lại vẫn kẹp
    expect(docRongCot()).toBe(200)
    localStorage.setItem(KHOA_RONG_COT, 'hỏng')
    expect(docRongCot()).toBe(250)
    expect(ghiRongCot(RONG_COT_MAC_DINH)).toBe(250)                         // nhấp đúp khe: về mặc định
    expect(docRongCot()).toBe(250)
    const hong = { getItem: () => { throw new Error('chặn') }, setItem: () => { throw new Error('chặn') } }
    expect(docRongCot(hong)).toBe(250)
    expect(ghiRongCot(300, hong)).toBe(300)
    expect(docRongCot(null)).toBe(250)
    // cột của trang khác (Tiếp nhận — CotTheoNgay.vue): khóa nhớ riêng, mặc định riêng
    localStorage.removeItem('gtdd_tn_tt_rong')
    expect(docRongCot(undefined, 'gtdd_tn_tt_rong', 300)).toBe(300)
    expect(ghiRongCot(360, undefined, 'gtdd_tn_tt_rong', 300)).toBe(360)
    expect(localStorage.getItem('gtdd_tn_tt_rong')).toBe('360')
    expect(docRongCot()).not.toBe(360)
  })

  it('nhanKhop: nhiều thửa → số khớp / không khớp, khớp hết thì không ghi "0 không khớp"; một thửa → một câu; chưa có Bước 1 → không hiện', () => {
    expect(nhanKhop({ so_thua: 15, khop: 12, khong_khop: 3 })).toMatchObject({ co: '12 khớp', khong: '3 không khớp' })
    expect(nhanKhop({ so_thua: 11, khop: 11, khong_khop: 0 })).toMatchObject({ co: '11 khớp', khong: '' })
    expect(nhanKhop({ so_thua: 4, khop: 0, khong_khop: 4 })).toMatchObject({ co: '0 khớp', khong: '4 không khớp' })
    expect(nhanKhop({ so_thua: 15, khop: 12, khong_khop: 3 })!.cau).toBe('So với danh sách phân loại (Bước 1): 12 thửa có trong danh sách, 3 thửa không có — còn phải xử lý')
    expect(nhanKhop({ so_thua: 1, khop: 1, khong_khop: 0 })).toMatchObject({ co: 'Khớp phân loại', khong: '' })
    expect(nhanKhop({ so_thua: 1, khop: 0, khong_khop: 1 })).toMatchObject({ co: '', khong: 'Không khớp phân loại' })
    expect(nhanKhop({ so_thua: 3, khop: null, khong_khop: null })).toBeNull()
    expect(nhanKhop({ so_thua: 0, khop: 0, khong_khop: 0 })).toBeNull()
  })
})
