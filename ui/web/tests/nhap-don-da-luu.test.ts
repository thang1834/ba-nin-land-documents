// Đơn đã lưu của trang Nhập đơn (11/11/2026): nạp một đơn đã lưu vào form để sửa (don.moDaLuu), trạng thái form gửi kèm lúc lưu
// (chupForm), nhãn của cột Theo ngày (da-luu.nhanThua, nhanKhop).
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { LoiApi } from '../src/api/client'
import { nhanKhop, nhanThua } from '../src/components/nhap_don/da-luu'
import { CAU_KHONG_FORM, KHAC_CU, quenDonNho, taoDon, type MacDinh, type MoDaLuu, type PhienDon, SO_DONG_SAN } from '../src/components/nhap_don/don'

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
    expect(t.f.bang[0]).toEqual({ thua: '5', to: '9', dia_chi: '', dien_tich: '', loai_dat: '', thoi_han: '', nguon_goc: '' })   // bù ô thiếu
    expect(t.f.bang).toHaveLength(SO_DONG_SAN)                               // đơn một thửa vẫn đủ 10 dòng để gõ thêm (dòng trống không vào đơn)
    expect(t.f.bang.slice(1).every(r => Object.values(r).every(v => v === ''))).toBe(true)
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
