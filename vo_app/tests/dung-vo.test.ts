// Trạng thái và thao tác của cửa sổ vỏ (src/dung-vo.ts) — phần Rust / plugin Tauri thay bằng bản giả.
import { beforeEach, describe, expect, it, vi } from 'vitest'

const gia = vi.hoisted(() => ({
  docCaiDat: vi.fn(),
  ghiCaiDat: vi.fn(),
  chonThuMuc: vi.fn(),
  trangThaiMay: vi.fn(),
  khoiDongGiaoDien: vi.fn(),
  kiemDiaChiMayChu: vi.fn(),
  kiemThuMuc: vi.fn(),
  thuMucDangChay: vi.fn(),
  vaoGiaoDien: vi.fn(),
  tatGiaoDien: vi.fn(),
  dangNhap: vi.fn(),
  huyDangNhap: vi.fn(),
  toi: vi.fn(),
  dangXuat: vi.fn(),
  banApp: vi.fn(),
  kiemCapNhat: vi.fn(),
  caiCapNhat: vi.fn(),
  kiemGoiMa: vi.fn(),
  caiGoiMa: vi.fn(),
  ngheTienDo: vi.fn(),
}))
vi.mock('../src/tauri', () => gia)

import { cungThuMuc, MAY_CHU_CU, MAY_CHU_MAC_DINH, taoVo } from '../src/dung-vo'

const khongNgu = () => Promise.resolve()
const TOI = { nguoi: { email: 'a@gmail.com', ho_ten: 'A', vai: 'nhan_vien' }, quyen: [] }

beforeEach(() => {
  for (const f of Object.values(gia)) f.mockReset()
  gia.docCaiDat.mockResolvedValue({ thuMuc: 'C:\\BaNin', mayChu: 'https://banin.example.vn', thietBiId: 7 })
  gia.ghiCaiDat.mockResolvedValue(undefined)
  gia.banApp.mockResolvedValue('0.5.0')
  gia.toi.mockResolvedValue(TOI)
  gia.kiemThuMuc.mockResolvedValue(undefined)
  gia.thuMucDangChay.mockResolvedValue('C:\\BaNin')
  gia.vaoGiaoDien.mockResolvedValue(undefined)
  gia.trangThaiMay.mockResolvedValue(true)
  gia.khoiDongGiaoDien.mockResolvedValue(undefined)
  gia.kiemCapNhat.mockResolvedValue({ ban_moi: null, ghi_chu: '' })
  gia.kiemGoiMa.mockResolvedValue({ trang_thai: 'moi_nhat' })
  gia.ngheTienDo.mockResolvedValue(() => {})
})

describe('mở app', () => {
  it('còn phiên và giao diện đúng thư mục đang chạy: vào thẳng, không bật thêm', async () => {
    const vo = taoVo(khongNgu)
    expect(vo.tt.man).toBe('dang_mo')
    await vo.nap()
    expect(gia.toi).toHaveBeenCalledWith('https://banin.example.vn')
    expect(gia.khoiDongGiaoDien).not.toHaveBeenCalled()
    expect(gia.vaoGiaoDien).toHaveBeenCalledOnce()
    expect(vo.tt).toMatchObject({ man: 'da_vao', banNay: '0.5.0' })
  })

  it('chưa đăng nhập (hay phiên hết): màn đăng nhập, không bật giao diện', async () => {
    gia.toi.mockResolvedValue(null)
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(vo.tt.man).toBe('dang_nhap')
    expect(gia.kiemThuMuc).not.toHaveBeenCalled()
    expect(gia.vaoGiaoDien).not.toHaveBeenCalled()
  })

  it('máy chủ không tới được: màn đăng nhập kèm câu lỗi', async () => {
    gia.toi.mockRejectedValue('Không kết nối được máy chủ trung tâm — kiểm tra mạng rồi thử lại.')
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(vo.tt).toMatchObject({ man: 'dang_nhap', toi: null, loiTaiKhoan: 'Không kết nối được máy chủ trung tâm — kiểm tra mạng rồi thử lại.' })
  })

  it('máy chưa có cài đặt: dùng máy chủ gắn sẵn và ghi lại; máy đã lưu địa chỉ thì giữ nguyên', async () => {
    gia.docCaiDat.mockResolvedValue({ thuMuc: '', mayChu: '', thietBiId: null })
    gia.toi.mockResolvedValue(null)
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(vo.tt.mayChu).toBe(MAY_CHU_MAC_DINH)
    expect(gia.ghiCaiDat).toHaveBeenCalledWith({ thuMuc: '', mayChu: MAY_CHU_MAC_DINH, thietBiId: null })
    gia.ghiCaiDat.mockClear()
    gia.docCaiDat.mockResolvedValue({ thuMuc: '', mayChu: 'https://khac.example.vn', thietBiId: null })
    await taoVo(khongNgu).nap()
    expect(gia.ghiCaiDat).not.toHaveBeenCalled()
  })
})

describe('tên miền mới của máy chủ (16/11/2026: app.banin.id.vn)', () => {
  it('máy đang lưu địa chỉ mặc định cũ (sslip.io): tự chuyển sang địa chỉ mới, giữ mã thiết bị, vào thẳng; máy tự đặt địa chỉ khác thì giữ', async () => {
    gia.docCaiDat.mockResolvedValue({ thuMuc: 'C:\\BaNin', mayChu: MAY_CHU_CU[0], thietBiId: 7 })
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(MAY_CHU_MAC_DINH).toBe('https://app.banin.id.vn')
    expect(gia.ghiCaiDat).toHaveBeenCalledWith({ thuMuc: 'C:\\BaNin', mayChu: MAY_CHU_MAC_DINH, thietBiId: 7 })
    expect(gia.toi).toHaveBeenCalledWith(MAY_CHU_MAC_DINH)
    expect(vo.tt.man).toBe('da_vao')
    gia.ghiCaiDat.mockClear()
    gia.docCaiDat.mockResolvedValue({ thuMuc: 'C:\\BaNin', mayChu: 'https://banin.example.vn', thietBiId: 7 })
    await taoVo(khongNgu).nap()
    expect(gia.ghiCaiDat).not.toHaveBeenCalled()
  })
})

describe('vào giao diện', () => {
  it('giao diện chưa chạy: bật, chờ lên rồi vào', async () => {
    gia.thuMucDangChay.mockResolvedValue(null)
    gia.trangThaiMay.mockResolvedValueOnce(false).mockResolvedValueOnce(false).mockResolvedValue(true)
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(gia.khoiDongGiaoDien).toHaveBeenCalledWith('C:\\BaNin')
    expect(gia.trangThaiMay).toHaveBeenCalledTimes(3)
    expect(vo.tt.man).toBe('da_vao')
  })

  it('quá 90 giây không lên: màn lỗi, không vào', async () => {
    gia.thuMucDangChay.mockResolvedValue(null)
    gia.trangThaiMay.mockResolvedValue(false)
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(vo.tt.man).toBe('loi')
    expect(vo.tt.loi).toContain('90 giây')
    expect(gia.vaoGiaoDien).not.toHaveBeenCalled()
  })

  it('chưa chọn / thư mục đã xóa: màn chọn thư mục với đúng câu của lệnh; chọn xong thì vào', async () => {
    gia.kiemThuMuc.mockRejectedValueOnce('Thư mục đã chọn không phải thư mục Bá Nin (không có chay_giao_dien.bat) — chọn lại.')
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(vo.tt).toMatchObject({ man: 'thu_muc', loi: 'Thư mục đã chọn không phải thư mục Bá Nin (không có chay_giao_dien.bat) — chọn lại.' })
    expect(gia.thuMucDangChay).not.toHaveBeenCalled()
    gia.chonThuMuc.mockResolvedValue('D:\\BaNin')
    gia.thuMucDangChay.mockResolvedValue('d:/banin/')
    await vo.chonThuMuc()
    expect(gia.ghiCaiDat).toHaveBeenLastCalledWith({ thuMuc: 'D:\\BaNin', mayChu: 'https://banin.example.vn', thietBiId: 7 })
    expect(vo.tt.man).toBe('da_vao')
  })

  it('giao diện của thư mục khác đang giữ cổng (16/11: app trỏ C:\\BaNin_thu đã xóa vẫn báo Đang chạy): không vào nhầm', async () => {
    gia.thuMucDangChay.mockResolvedValue('C:\\Users\\a\\Bá Nin Land Documents')
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(vo.tt).toMatchObject({ man: 'khac_thu_muc', thuMucChay: 'C:\\Users\\a\\Bá Nin Land Documents' })
    expect(gia.vaoGiaoDien).not.toHaveBeenCalled()
    // Dùng thư mục đang chạy → lưu thư mục đó rồi vào
    gia.thuMucDangChay.mockResolvedValue('C:\\Users\\a\\Bá Nin Land Documents')
    await vo.dungThuMucDangChay()
    expect(vo.tt.thuMuc).toBe('C:\\Users\\a\\Bá Nin Land Documents')
    expect(vo.tt.man).toBe('da_vao')
  })

  it('Tắt giao diện kia: tắt rồi bật thư mục đã chọn; không tắt được thì ở lại màn và hiện câu', async () => {
    gia.thuMucDangChay.mockResolvedValue('C:\\BaNin_cu')
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.tatGiaoDien.mockRejectedValueOnce('Không tắt được giao diện của thư mục cũ — bấm Thoát ở biểu tượng Bá Nin trong khay hệ thống rồi bấm Thử lại.')
    await vo.tatThuMucKia()
    expect(vo.tt.man).toBe('khac_thu_muc')
    expect(vo.tt.loi).toContain('Không tắt được')
    gia.tatGiaoDien.mockResolvedValue(undefined)
    gia.thuMucDangChay.mockResolvedValue(null)
    await vo.tatThuMucKia()
    expect(gia.tatGiaoDien).toHaveBeenLastCalledWith('C:\\BaNin_cu')
    expect(gia.khoiDongGiaoDien).toHaveBeenCalledWith('C:\\BaNin')
    expect(vo.tt.man).toBe('da_vao')
  })

  it('giao diện bản cũ (không báo thư mục): coi như đúng thư mục, vào', async () => {
    gia.thuMucDangChay.mockResolvedValue('')
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(vo.tt.man).toBe('da_vao')
  })

  it('bật lỗi / không mở được cửa sổ: màn lỗi với đúng câu, lỗi lạ thì câu chung', async () => {
    gia.thuMucDangChay.mockResolvedValue(null)
    gia.khoiDongGiaoDien.mockRejectedValueOnce('Không khởi động được giao diện — thử chạy chay_giao_dien.bat trong thư mục Bá Nin.')
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(vo.tt).toMatchObject({ man: 'loi', loi: 'Không khởi động được giao diện — thử chạy chay_giao_dien.bat trong thư mục Bá Nin.' })
    gia.vaoGiaoDien.mockRejectedValueOnce(new Error('panic at src/vao.rs'))
    await vo.vao()
    expect(vo.tt).toMatchObject({ man: 'loi', loi: 'Có lỗi không lường trước — thử lại.' })
  })

  it('cungThuMuc bỏ qua hoa thường, dấu chéo và dấu \\ cuối', () => {
    expect(cungThuMuc('C:\\BaNin', 'c:/banin/')).toBe(true)
    expect(cungThuMuc('C:\\Users\\a\\Bá Nin', 'C:\\Users\\A\\BÁ NIN\\')).toBe(true)
    expect(cungThuMuc('C:\\BaNin', 'C:\\BaNin_thu')).toBe(false)
  })
})

describe('đăng nhập', () => {
  it('gửi lại mã thiết bị cũ, lưu mã mới, rồi vào thẳng giao diện', async () => {
    gia.toi.mockResolvedValue(null)
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.dangNhap.mockResolvedValue({ thiet_bi_id: 9, nguoi: TOI.nguoi })
    gia.toi.mockResolvedValue(TOI)
    await vo.dangNhap()
    expect(gia.dangNhap).toHaveBeenCalledWith('https://banin.example.vn', 7)
    expect(gia.ghiCaiDat).toHaveBeenLastCalledWith({ thuMuc: 'C:\\BaNin', mayChu: 'https://banin.example.vn', thietBiId: 9 })
    expect(vo.tt).toMatchObject({ man: 'da_vao', dangDangNhap: false })
  })

  it('bị từ chối / hủy: hiện đúng câu, ở lại màn đăng nhập, nút hết quay', async () => {
    gia.toi.mockResolvedValue(null)
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.dangNhap.mockRejectedValue('Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.')
    await vo.dangNhap()
    expect(vo.tt).toMatchObject({ man: 'dang_nhap', dangDangNhap: false, toi: null, loiTaiKhoan: 'Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.' })
    expect(gia.vaoGiaoDien).not.toHaveBeenCalled()
  })

  it('Về máy chủ mặc định: đổi địa chỉ, bỏ mã thiết bị của máy chủ cũ', async () => {
    gia.toi.mockResolvedValue(null)
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.kiemDiaChiMayChu.mockImplementation(async (d: string) => d)
    await vo.veMayChuMacDinh()
    expect(gia.ghiCaiDat).toHaveBeenLastCalledWith({ thuMuc: 'C:\\BaNin', mayChu: MAY_CHU_MAC_DINH, thietBiId: null })
    expect(gia.toi).toHaveBeenLastCalledWith(MAY_CHU_MAC_DINH)
    expect(vo.tt.man).toBe('dang_nhap')
  })
})

describe('việc trang giao diện xin (ve_vo → cửa sổ chuyển về trang của app kèm ?viec=…)', () => {
  it('mở trang kèm việc: làm việc đó, không tự vào giao diện trước (app 0.6.0 — một cửa sổ)', async () => {
    const vo = taoVo(khongNgu)
    await vo.nap({ viec: 'dang_xuat', du_lieu: '' })
    expect(gia.dangXuat).toHaveBeenCalledWith('https://banin.example.vn')
    expect(gia.toi).not.toHaveBeenCalled()
    expect(gia.vaoGiaoDien).not.toHaveBeenCalled()
    expect(vo.tt.man).toBe('dang_nhap')
    const vo2 = taoVo(khongNgu)
    gia.chonThuMuc.mockResolvedValue('D:\\BaNin')
    gia.thuMucDangChay.mockResolvedValue('D:\\BaNin')
    await vo2.nap({ viec: 'chon_thu_muc', du_lieu: '' })
    expect(vo2.tt).toMatchObject({ thuMuc: 'D:\\BaNin', man: 'da_vao' })
  })

  async function daVao() {
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.vaoGiaoDien.mockClear()
    return vo
  }

  it('đăng xuất: báo máy chủ, về màn đăng nhập; máy chủ không tới được vẫn về màn đăng nhập', async () => {
    const vo = await daVao()
    gia.dangXuat.mockRejectedValue('Không kết nối được máy chủ trung tâm — kiểm tra mạng rồi thử lại.')
    await vo.lamYeuCau({ viec: 'dang_xuat', du_lieu: '' })
    expect(gia.dangXuat).toHaveBeenCalledWith('https://banin.example.vn')
    expect(vo.tt).toMatchObject({ man: 'dang_nhap', toi: null })
  })

  it('đăng nhập lại (phiên hết trong giao diện): còn phiên thì vào lại, hết thì màn đăng nhập', async () => {
    const vo = await daVao()
    await vo.lamYeuCau({ viec: 'dang_nhap', du_lieu: '' })
    expect(gia.vaoGiaoDien).toHaveBeenCalledOnce()
    gia.toi.mockResolvedValue(null)
    await vo.lamYeuCau({ viec: 'dang_nhap', du_lieu: '' })
    expect(vo.tt.man).toBe('dang_nhap')
  })

  it('chọn thư mục: bấm Hủy thì vào lại như cũ', async () => {
    const vo = await daVao()
    gia.chonThuMuc.mockResolvedValue(null)
    await vo.lamYeuCau({ viec: 'chon_thu_muc', du_lieu: '' })
    expect(gia.ghiCaiDat).not.toHaveBeenCalledWith(expect.objectContaining({ thuMuc: '' }))
    expect(vo.tt).toMatchObject({ thuMuc: 'C:\\BaNin', man: 'da_vao' })
  })

  it('đổi máy chủ: địa chỉ sai → màn lỗi; đúng → lưu bản chuẩn hóa, có phiên ở máy chủ mới thì vào, không thì đăng nhập', async () => {
    const vo = await daVao()
    gia.kiemDiaChiMayChu.mockRejectedValueOnce('Địa chỉ máy chủ phải bắt đầu bằng https:// (http chỉ dùng được với 127.0.0.1 khi thử trên máy).')
    await vo.lamYeuCau({ viec: 'doi_may_chu', du_lieu: 'http://banin.example.vn' })
    expect(vo.tt.man).toBe('loi')
    expect(vo.tt.loi).toContain('https://')
    gia.kiemDiaChiMayChu.mockResolvedValue('https://moi.example.vn')
    gia.toi.mockResolvedValue(null)
    await vo.lamYeuCau({ viec: 'doi_may_chu', du_lieu: 'https://Moi.example.vn/x' })
    expect(gia.ghiCaiDat).toHaveBeenLastCalledWith({ thuMuc: 'C:\\BaNin', mayChu: 'https://moi.example.vn', thietBiId: null })
    expect(vo.tt.man).toBe('dang_nhap')
    // xóa trống ô = về máy chủ gắn sẵn
    gia.kiemDiaChiMayChu.mockResolvedValue('')
    gia.toi.mockResolvedValue(TOI)
    await vo.lamYeuCau({ viec: 'doi_may_chu', du_lieu: '' })
    expect(vo.tt).toMatchObject({ mayChu: MAY_CHU_MAC_DINH, man: 'da_vao' })
  })
})

describe('cập nhật (trang Cài đặt xin)', () => {
  async function daVao() {
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.vaoGiaoDien.mockClear()
    return vo
  }

  it('gói mã trước (báo tiến độ), rồi app (app tự đóng — lời hứa không kết thúc)', async () => {
    const vo = await daVao()
    gia.kiemCapNhat.mockResolvedValue({ ban_moi: '0.5.1', ghi_chu: '' })
    gia.kiemGoiMa.mockResolvedValue({ trang_thai: 'co_ban_moi', ban_moi: 'def5678 2026-11-17' })
    let bao: ((t: { buoc: string, da: number, tong: number }) => void) | undefined
    gia.ngheTienDo.mockImplementation(async (f: typeof bao) => { bao = f; return () => {} })
    const tienDo: string[] = []
    gia.caiGoiMa.mockImplementation(async () => {
      bao!({ buoc: 'tai', da: 5e6, tong: 12_500_000 })
      tienDo.push(vo.tt.tienDo)
      bao!({ buoc: 'chep', da: 0, tong: 0 })
      tienDo.push(vo.tt.tienDo)
      return true
    })
    gia.caiCapNhat.mockReturnValue(new Promise(() => {}))
    void vo.lamYeuCau({ viec: 'cap_nhat', du_lieu: '' })
    await vi.waitFor(() => expect(gia.caiCapNhat).toHaveBeenCalledWith('https://banin.example.vn'))
    expect(gia.caiGoiMa).toHaveBeenCalledWith('https://banin.example.vn', 'C:\\BaNin')
    expect(tienDo).toEqual(['Đang tải bản mới 5.0 MB / 13 MB…', 'Đang chép bản mới vào thư mục Bá Nin…'])
    expect(vo.tt).toMatchObject({ man: 'cap_nhat', dangCapNhat: true })
  })

  it('chỉ có gói mã mới: thay xong thì vào lại giao diện, không cài app', async () => {
    const vo = await daVao()
    gia.kiemGoiMa.mockResolvedValue({ trang_thai: 'co_ban_moi' })
    gia.caiGoiMa.mockResolvedValue(true)
    await vo.lamYeuCau({ viec: 'cap_nhat', du_lieu: '' })
    expect(gia.caiCapNhat).not.toHaveBeenCalled()
    expect(gia.vaoGiaoDien).toHaveBeenCalledOnce()
    expect(vo.tt).toMatchObject({ man: 'da_vao', dangCapNhat: false, tienDo: '' })
  })

  it('lỗi: ở lại màn cập nhật với câu lỗi, không cài app; Thử lại được', async () => {
    const vo = await daVao()
    gia.kiemCapNhat.mockResolvedValue({ ban_moi: '0.5.1', ghi_chu: '' })
    gia.kiemGoiMa.mockResolvedValue({ trang_thai: 'co_ban_moi' })
    gia.caiGoiMa.mockRejectedValueOnce('Bản tải về không đúng chữ ký của quản trị — không cài.')
    await vo.lamYeuCau({ viec: 'cap_nhat', du_lieu: '' })
    expect(vo.tt).toMatchObject({ man: 'cap_nhat', dangCapNhat: false, loiCapNhat: 'Bản tải về không đúng chữ ký của quản trị — không cài.' })
    expect(gia.caiCapNhat).not.toHaveBeenCalled()
    expect(gia.vaoGiaoDien).not.toHaveBeenCalled()
  })

  it('không có gì mới: vào lại giao diện ngay', async () => {
    const vo = await daVao()
    await vo.lamYeuCau({ viec: 'cap_nhat', du_lieu: '' })
    expect(gia.caiGoiMa).not.toHaveBeenCalled()
    expect(gia.caiCapNhat).not.toHaveBeenCalled()
    expect(vo.tt.man).toBe('da_vao')
  })
})
