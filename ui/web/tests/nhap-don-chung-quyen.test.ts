// Trang Nhập đơn — ô "Có chung quyền" + danh sách thành viên (Mẫu số 15a, 27/11/2026): don.ts dsChungQuyen, batChungQuyen, duLieu.
import { describe, expect, it } from 'vitest'
import { dsChungQuyen, SO_THANH_VIEN_TOI_DA, taoDon, themDuocNguoi, tvCoChu, tvTrong, type MacDinh } from '../src/components/nhap_don/don'

const MD: MacDinh = {
  dia_ban: 't/a', mau: [{ ma: 'dat_o', nhan: 'Đất ở' }], hom_nay: '2026-11-27', dia_chi_thon: [], dia_chi_mac_dinh: '',
  loai_dat: { dat_o: [], nn1: [], nnN: [] }, loai_dat_mac_dinh: { dat_o: 'ONT', nn1: '', nnN: '' }, thoi_han: [], nguon_goc: [],
  giay_to_mac_dinh: ['CCCD', '', ''], dien_thoai: false, goi_y_to: '',
}

// máy chủ giả: mặc định trả ngay, xem trước không bao giờ về (test chỉ đọc thân gửi đi)
const goi = {
  get: <T,>() => Promise.resolve(MD as unknown as T),
  post: <T,>() => new Promise<T>(() => undefined),
}

describe('dsChungQuyen', () => {
  it('danh sách trống → dòng 1 là người kê khai + một dòng trống', () => {
    const ds = dsChungQuyen([], { ho_ten: 'Nguyễn Văn A', nam_sinh: '1970', cccd: '001070000001', dia_chi: 'Thôn 1, A' })
    expect(ds).toEqual([{ ...tvTrong(), ho_ten: 'Nguyễn Văn A', nam_sinh: '1970', loai_giay_to: 'CCCD', so_giay_to: '001070000001',
      dia_chi: 'Thôn 1, A' }, tvTrong()])
  })
  it('chưa có CCCD → không ghi loại giấy tờ; người kê khai chưa gõ gì → hai dòng trống', () => {
    expect(dsChungQuyen([], { ho_ten: 'A', nam_sinh: '', cccd: '', dia_chi: '' })[0]!.loai_giay_to).toBe('')
    expect(dsChungQuyen([], { ho_ten: '', nam_sinh: '', cccd: '', dia_chi: '' })).toEqual([tvTrong(), tvTrong()])
  })
  it('danh sách đã có chữ giữ nguyên', () => {
    const cu = [{ ...tvTrong(), ho_ten: 'B' }]
    expect(dsChungQuyen(cu, { ho_ten: 'A', nam_sinh: '', cccd: '', dia_chi: '' })).toBe(cu)
    expect(tvCoChu(cu[0]!)).toBe(true)
    expect(tvCoChu({ ...tvTrong(), dia_chi: '  ' })).toBe(false)
  })
})

describe('taoDon: chung quyền', () => {
  it('không tick → du_lieu không có chung_quyen (đơn như cũ); tick → gửi danh sách; bỏ tick → thôi gửi, danh sách giữ', async () => {
    const d = taoDon(goi, { kho: null })
    await d.napMacDinh(false)
    d.f.ho_ten = 'Nguyễn Văn A'
    d.f.cccd = '001070000001'
    expect(d.duLieu.value.du_lieu).not.toHaveProperty('chung_quyen')
    d.batChungQuyen(true)
    expect(d.f.chung_quyen).toBe(true)
    expect(d.f.cq.map(t => t.ho_ten)).toEqual(['Nguyễn Văn A', ''])
    d.f.cq[1]!.ho_ten = 'Trần Thị B'
    expect((d.duLieu.value.du_lieu as { chung_quyen: { ho_ten: string }[] }).chung_quyen.map(t => t.ho_ten)).toEqual(['Nguyễn Văn A', 'Trần Thị B'])
    expect(d.daGo()).toBe(true)
    d.batChungQuyen(false)
    expect(d.duLieu.value.du_lieu).not.toHaveProperty('chung_quyen')
    d.batChungQuyen(true)
    expect(d.f.cq.map(t => t.ho_ten)).toEqual(['Nguyễn Văn A', 'Trần Thị B'])
  })
  it('Đơn mới bỏ chung quyền', async () => {
    const d = taoDon(goi, { kho: null })
    await d.napMacDinh(false)
    d.batChungQuyen(true)
    d.donMoi()
    expect(d.f.chung_quyen).toBe(false)
    expect(d.f.cq).toEqual([])
  })
})

describe('trần số người', () => {
  it('nút ＋ Thêm người khóa ở trần (cùng số máy chủ nhận — nhap_don_form.SO_THANH_VIEN_TOI_DA)', () => {
    expect(SO_THANH_VIEN_TOI_DA).toBe(50)
    expect(themDuocNguoi(Array.from({ length: 49 }, tvTrong))).toBe(true)
    expect(themDuocNguoi(Array.from({ length: 50 }, tvTrong))).toBe(false)
  })
})

describe('nạp đơn quá trần', () => {
  it('nháp / đơn đã lưu có hơn 50 dòng thành viên: bỏ dòng trống, còn quá thì cắt ở trần', async () => {
    const d = taoDon(goi, { kho: null })
    await d.napMacDinh(false)
    const dong = (n: number) => Array.from({ length: n }, (_, i) => ({ ...tvTrong(), ho_ten: `N${i}` }))
    const cq = [...dong(10), ...Array.from({ length: 45 }, tvTrong)]
    d.hoanTacBo({ form: { ...d.chupForm(), chung_quyen: true, cq }, don_id: '', da_dien: '', dien_chu: { ho_ten: '', cccd: '' } })
    expect(d.f.cq.length).toBe(10)
    d.hoanTacBo({ form: { ...d.chupForm(), cq: dong(60) }, don_id: '', da_dien: '', dien_chu: { ho_ten: '', cccd: '' } })
    expect(d.f.cq.length).toBe(SO_THANH_VIEN_TOI_DA)
    expect(themDuocNguoi(d.f.cq)).toBe(false)
  })
})
