// Mục Hạn lưu của trang Quản trị (components/quan_tri_trung_tam/han-luu.ts, BM-13): xem trước luôn gửi thu: true, chỉ xóa thật
// (thu: false) với đúng mã đã xem trước; bước hai phải gõ lại đúng mã. fetch giả qua _datMoiTruong của trung-tam.ts.
import { beforeEach, describe, expect, it } from 'vitest'
import { _datMoiTruong } from '../src/api/trung-tam'
import { cauBoQua, coGi, goDungMa, taoHanLuu, type DemHoSo } from '../src/components/quan_tri_trung_tam/han-luu'

const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '400' }
const DEM: DemHoSo = { ho_so_tiep_nhan: 1, trang_tiep_nhan: 2, ho_so_ocr: 1, ban_quet: 0, tep_cay: 0, don: 1, dong_ra_soat: 1,
  dong_so_theo_doi: 0, dong_da_lam: 0, tep: 3 }
let goi: [string, unknown][]

function json(than: unknown, status = 200) {
  return new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
}

beforeEach(() => {
  goi = []
  _datMoiTruong(async (url, init) => {
    const duong = String(url).replace(PHIEN.may_chu, '')
    const than = init?.body ? JSON.parse(String(init.body)) as { thu: boolean; ma?: string } : { thu: true }
    goi.push([duong, than])
    if (duong === '/api/v1/quan-tri/dia-ban/5/xoa-ho-so') {
      if (than.ma === 'KHONG') return json({ ma: 'khong_co', loi: 'Không thấy gì của hồ sơ "KHONG" ở địa bàn này.' }, 404)
      return json(than.thu ? { ma: than.ma, dem: DEM } : { ma: than.ma, dem: DEM, cau: 'Đã xóa dữ liệu cá nhân. Bản trên Drive …' })
    }
    if (duong === '/api/v1/quan-tri/dia-ban/5/xoa-anh-ban-giao') {
      return json(than.thu ? { thang: 12, ho_so: [{ ma: 'AB 1', tep: 4 }], bo_qua: { chua_len_drive: 1 } }
        : { ho_so: 1, tep_xoa: 4, bo_qua: {}, cau: 'Đã xóa 4 tệp của 1 hồ sơ.' })
    }
    return json({ ma: 'loi', loi: `chưa giả: ${duong}` }, 404)
  }, async () => PHIEN)
})

describe('hàm thuần', () => {
  it('coGi: null hay toàn 0 là không có gì', () => {
    expect(coGi(null)).toBe(false)
    expect(coGi({ ...DEM, ho_so_tiep_nhan: 0, trang_tiep_nhan: 0, ho_so_ocr: 0, don: 0, dong_ra_soat: 0, tep: 0 })).toBe(false)
    expect(coGi(DEM)).toBe(true)
  })
  it('cauBoQua: không Drive nói rõ không xóa gì; lý do khác gộp một câu; không bỏ qua → rỗng', () => {
    expect(cauBoQua({})).toBe('')
    expect(cauBoQua({ khong_drive: 3 })).toContain('không xóa ảnh nào')
    expect(cauBoQua({ chua_len_drive: 2, dang_ocr: 1 })).toBe('Bỏ qua: 2 hồ sơ có tệp chưa lên Drive, 1 hồ sơ đang có việc OCR.')
  })
  it('goDungMa: gõ lại đúng mã (bỏ khoảng trắng hai đầu), mã rỗng không bao giờ đúng', () => {
    expect(goDungMa(' AB 123 ', 'AB 123')).toBe(true)
    expect(goDungMa('AB 12', 'AB 123')).toBe(false)
    expect(goDungMa('', '')).toBe(false)
  })
})

describe('Xóa theo hồ sơ', () => {
  it('xem trước gửi thu: true; xóa gửi thu: false với đúng mã đã xem, kể cả khi ô mã đã sửa sau đó', async () => {
    const h = taoHanLuu()
    h.tt.ma = '  AB 123 '
    h.tt.lyDo = 'Dân yêu cầu'
    await h.xemHoSo(5)
    expect(goi[0]).toEqual(['/api/v1/quan-tri/dia-ban/5/xoa-ho-so', { ma: 'AB 123', ly_do: 'Dân yêu cầu', thu: true }])
    expect(h.tt.dem).toEqual(DEM)
    expect(h.tt.maDaXem).toBe('AB 123')
    h.tt.ma = 'XY 999'
    expect(await h.xoaHoSo(5)).toBe(true)
    expect(goi[1]).toEqual(['/api/v1/quan-tri/dia-ban/5/xoa-ho-so', { ma: 'AB 123', ly_do: 'Dân yêu cầu', thu: false }])
    expect(h.tt.xong).toContain('Drive')
    expect([h.tt.dem, h.tt.maDaXem]).toEqual([null, ''])
  })
  it('máy chủ báo lỗi: hiện câu của máy chủ, không coi là xong', async () => {
    const h = taoHanLuu()
    h.tt.maDaXem = 'KHONG'
    h.tt.lyDo = 'nhập nhầm'
    expect(await h.xoaHoSo(5)).toBe(false)
    expect(h.tt.loi).toContain('Không thấy gì')
    expect(h.tt.xong).toBe('')
  })
})

describe('Xóa ảnh hồ sơ đã bàn giao', () => {
  it('xem trước lấy danh sách + số tháng; xóa gửi thu: false rồi bỏ danh sách', async () => {
    const h = taoHanLuu()
    await h.xemBanGiao(5)
    expect(goi[0]).toEqual(['/api/v1/quan-tri/dia-ban/5/xoa-anh-ban-giao', { thu: true }])
    expect([h.tt.banGiao, h.tt.thang]).toEqual([[{ ma: 'AB 1', tep: 4 }], 12])
    expect(h.tt.boQua).toContain('1 hồ sơ có tệp chưa lên Drive')
    expect(await h.xoaBanGiao(5)).toBe(true)
    expect(goi[1]).toEqual(['/api/v1/quan-tri/dia-ban/5/xoa-anh-ban-giao', { thu: false }])
    expect([h.tt.banGiao, h.tt.boQua]).toEqual([null, ''])
    expect(h.tt.xong).toContain('4 tệp')
  })
})
