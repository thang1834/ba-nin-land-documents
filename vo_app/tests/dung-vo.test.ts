// Trạng thái và thao tác của cửa sổ vỏ (src/dung-vo.ts) — phần Rust / plugin Tauri thay bằng bản giả.
import { beforeEach, describe, expect, it, vi } from 'vitest'

const gia = vi.hoisted(() => ({
  docCaiDat: vi.fn(),
  ghiCaiDat: vi.fn(),
  chonThuMuc: vi.fn(),
  trangThaiMay: vi.fn(),
  khoiDongGiaoDien: vi.fn(),
  moGiaoDien: vi.fn(),
  kiemDiaChiMayChu: vi.fn(),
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

import { MAY_CHU_MAC_DINH, taoVo } from '../src/dung-vo'

const khongNgu = () => Promise.resolve()

beforeEach(() => {
  for (const f of Object.values(gia)) f.mockReset()
  gia.docCaiDat.mockResolvedValue({ thuMuc: 'C:\\BaNin', mayChu: 'https://banin.example.vn', thietBiId: 7 })
  gia.ghiCaiDat.mockResolvedValue(undefined)
  gia.trangThaiMay.mockResolvedValue(false)
  gia.toi.mockResolvedValue(null)
  gia.banApp.mockResolvedValue('0.1.0')
  gia.kiemCapNhat.mockResolvedValue({ ban_moi: null, ghi_chu: '' })
  gia.kiemGoiMa.mockResolvedValue({ trang_thai: 'moi_nhat', dang_co: 'abc1234 2026-11-15' })
})

describe('nạp và kiểm trạng thái', () => {
  it('nạp cài đặt đã lưu rồi hỏi trạng thái', async () => {
    gia.trangThaiMay.mockResolvedValue(true)
    const vo = taoVo(khongNgu)
    expect(vo.tt.trangThai).toBe('dang_kiem')
    await vo.nap()
    expect(vo.tt).toMatchObject({ thuMuc: 'C:\\BaNin', mayChu: 'https://banin.example.vn', mayChuNhap: 'https://banin.example.vn', trangThai: 'chay' })
  })

  it('lệnh kiểm lỗi thì coi như chưa chạy', async () => {
    gia.trangThaiMay.mockRejectedValue('hỏng')
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(vo.tt.trangThai).toBe('tat')
  })
})

describe('Khởi động', () => {
  it('chưa chọn thư mục thì báo, không gọi lệnh', async () => {
    gia.docCaiDat.mockResolvedValue({ thuMuc: '', mayChu: '', thietBiId: null })
    const vo = taoVo(khongNgu)
    await vo.nap()
    await vo.khoiDong()
    expect(vo.tt.loi).toContain('Chưa chọn thư mục')
    expect(gia.khoiDongGiaoDien).not.toHaveBeenCalled()
  })

  it('chờ tới khi máy chủ lên rồi thành Đang chạy', async () => {
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.khoiDongGiaoDien.mockResolvedValue(undefined)
    gia.trangThaiMay.mockResolvedValueOnce(false).mockResolvedValueOnce(false).mockResolvedValue(true)
    await vo.khoiDong()
    expect(gia.khoiDongGiaoDien).toHaveBeenCalledWith('C:\\BaNin')
    expect(vo.tt.trangThai).toBe('chay')
    expect(vo.tt.loi).toBe('')
  })

  it('lệnh từ chối (thư mục sai) thì hiện đúng câu của lệnh', async () => {
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.khoiDongGiaoDien.mockRejectedValue('Thư mục đã chọn không phải thư mục Bá Nin — chọn lại.')
    await vo.khoiDong()
    expect(vo.tt).toMatchObject({ trangThai: 'tat', loi: 'Thư mục đã chọn không phải thư mục Bá Nin — chọn lại.' })
  })

  it('quá 90 giây không lên thì báo và về Chưa chạy', async () => {
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.khoiDongGiaoDien.mockResolvedValue(undefined)
    await vo.khoiDong()
    expect(vo.tt.trangThai).toBe('tat')
    expect(vo.tt.loi).toContain('90 giây')
    expect(gia.trangThaiMay.mock.calls.length).toBe(1 + 30)          // 1 lần lúc nạp + 90 s / 3 s
  })

  it('lỗi không phải chuỗi thì hiện câu chung, không lộ chữ kỹ thuật', async () => {
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.khoiDongGiaoDien.mockRejectedValue(new Error('os error 5'))
    await vo.khoiDong()
    expect(vo.tt.loi).toBe('Có lỗi không lường trước — thử lại.')
  })
})

describe('Mở giao diện, chọn thư mục, lưu máy chủ', () => {
  it('mở lỗi thì hiện câu và kiểm lại trạng thái', async () => {
    gia.trangThaiMay.mockResolvedValue(true)
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.moGiaoDien.mockRejectedValue('Giao diện trên máy chưa chạy — bấm Khởi động trước.')
    gia.trangThaiMay.mockResolvedValue(false)
    await vo.mo()
    expect(vo.tt).toMatchObject({ loi: 'Giao diện trên máy chưa chạy — bấm Khởi động trước.', trangThai: 'tat' })
  })

  it('chọn thư mục thì lưu ngay; bấm Hủy thì không đổi', async () => {
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.chonThuMuc.mockResolvedValueOnce(null)
    await vo.chonThuMuc()
    expect(gia.ghiCaiDat).not.toHaveBeenCalled()
    gia.chonThuMuc.mockResolvedValueOnce('D:\\Moi')
    await vo.chonThuMuc()
    expect(gia.ghiCaiDat).toHaveBeenCalledWith({ thuMuc: 'D:\\Moi', mayChu: 'https://banin.example.vn', thietBiId: 7 })
  })

  it('địa chỉ máy chủ sai thì báo, không lưu; đúng thì lưu bản đã chuẩn hóa', async () => {
    const vo = taoVo(khongNgu)
    await vo.nap()
    vo.tt.mayChuNhap = 'http://banin.example.vn'
    gia.kiemDiaChiMayChu.mockRejectedValueOnce('Địa chỉ máy chủ phải bắt đầu bằng https://')
    await vo.luuMayChu()
    expect(vo.tt).toMatchObject({ loiCaiDat: 'Địa chỉ máy chủ phải bắt đầu bằng https://', mayChu: 'https://banin.example.vn', daLuu: false })
    expect(gia.ghiCaiDat).not.toHaveBeenCalled()
    vo.tt.mayChuNhap = 'https://Moi.Example.vn/abc'
    gia.kiemDiaChiMayChu.mockResolvedValueOnce('https://moi.example.vn')
    await vo.luuMayChu()
    expect(vo.tt).toMatchObject({ loiCaiDat: '', mayChu: 'https://moi.example.vn', mayChuNhap: 'https://moi.example.vn', daLuu: true })
    // đổi máy chủ: mã thiết bị của máy chủ cũ bỏ đi, hỏi lại "tôi là ai" ở máy chủ mới
    expect(gia.ghiCaiDat).toHaveBeenCalledWith({ thuMuc: 'C:\\BaNin', mayChu: 'https://moi.example.vn', thietBiId: null })
    expect(gia.toi).toHaveBeenLastCalledWith('https://moi.example.vn')
  })
})

const TOI = { nguoi: { email: 'a@example.com', ho_ten: 'Người A', vai: 'nhan_vien' }, quyen: [{ dia_ban: 'bac_ninh/cam_ly', ten_xa: 'Cẩm Lý', vai: 'sua' }] }

describe('Tài khoản', () => {
  it('mở app: có phiên còn hiệu lực thì hiện người; chưa nhập máy chủ thì không hỏi', async () => {
    gia.toi.mockResolvedValue(TOI)
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(gia.toi).toHaveBeenCalledWith('https://banin.example.vn')
    expect(vo.tt.toi).toEqual(TOI)

    // máy chưa có cài đặt: dùng máy chủ gắn sẵn trong app, ghi lại để phần Rust cũng thấy
    gia.toi.mockClear()
    gia.toi.mockResolvedValue(null)
    gia.docCaiDat.mockResolvedValue({ thuMuc: '', mayChu: '', thietBiId: null })
    const moi = taoVo(khongNgu)
    await moi.nap()
    expect(gia.toi).toHaveBeenCalledWith(MAY_CHU_MAC_DINH)
    expect(gia.ghiCaiDat).toHaveBeenCalledWith({ thuMuc: '', mayChu: MAY_CHU_MAC_DINH, thietBiId: null })
    expect(moi.tt).toMatchObject({ mayChu: MAY_CHU_MAC_DINH, toi: null })
  })

  it('Gmail chưa được cấp quyền: hiện nguyên câu của máy chủ, vẫn bấm đăng nhập lại được', async () => {
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.dangNhap.mockRejectedValue('Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.')
    await vo.dangNhap()
    expect(vo.tt).toMatchObject({ toi: null, dangDangNhap: false, loiTaiKhoan: 'Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.' })
  })

  it('đăng nhập: gửi lại mã thiết bị cũ, lưu mã mới, rồi hiện người', async () => {
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.dangNhap.mockResolvedValue({ thiet_bi_id: 12, nguoi: TOI.nguoi })
    gia.toi.mockResolvedValue(TOI)
    await vo.dangNhap()
    expect(gia.dangNhap).toHaveBeenCalledWith('https://banin.example.vn', 7)
    expect(gia.ghiCaiDat).toHaveBeenCalledWith({ thuMuc: 'C:\\BaNin', mayChu: 'https://banin.example.vn', thietBiId: 12 })
    expect(vo.tt).toMatchObject({ toi: TOI, dangDangNhap: false, loiTaiKhoan: '' })
  })

  it('đăng nhập bị từ chối / hủy: hiện đúng câu, vẫn chưa đăng nhập, nút hết quay', async () => {
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.dangNhap.mockRejectedValue('Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.')
    await vo.dangNhap()
    expect(vo.tt).toMatchObject({ toi: null, dangDangNhap: false, loiTaiKhoan: 'Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.' })
    expect(gia.ghiCaiDat).not.toHaveBeenCalled()
    await vo.huyDangNhap()
    expect(gia.huyDangNhap).toHaveBeenCalled()
  })

  it('máy chủ không tới được lúc mở app: báo câu lỗi, coi như chưa đăng nhập', async () => {
    gia.toi.mockRejectedValue('Không kết nối được máy chủ trung tâm — kiểm tra mạng và địa chỉ ở thẻ Cài đặt.')
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(vo.tt.toi).toBeNull()
    expect(vo.tt.loiTaiKhoan).toContain('Không kết nối được')
  })

  it('đăng xuất thì về chưa đăng nhập', async () => {
    gia.toi.mockResolvedValue(TOI)
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.dangXuat.mockResolvedValue(undefined)
    await vo.dangXuat()
    expect(gia.dangXuat).toHaveBeenCalledWith('https://banin.example.vn')
    expect(vo.tt.toi).toBeNull()
  })
})

describe('Cập nhật app', () => {
  it('mở app: hỏi máy chủ, có bản mới thì hiện số bản và ghi chú; máy chưa có cài đặt thì hỏi máy chủ mặc định', async () => {
    gia.kiemCapNhat.mockResolvedValue({ ban_moi: '0.2.0', ghi_chu: 'Sửa lỗi đăng nhập' })
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(gia.kiemCapNhat).toHaveBeenCalledWith('https://banin.example.vn')
    expect(vo.tt).toMatchObject({ banNay: '0.1.0', banMoi: '0.2.0', ghiChuBan: 'Sửa lỗi đăng nhập', daKiemBan: false })

    gia.kiemCapNhat.mockClear()
    gia.docCaiDat.mockResolvedValue({ thuMuc: '', mayChu: '', thietBiId: null })
    const moi = taoVo(khongNgu)
    await moi.nap()
    expect(gia.kiemCapNhat).toHaveBeenCalledWith(MAY_CHU_MAC_DINH)
  })

  it('mất mạng lúc mở app thì lặng lẽ; tự bấm Kiểm tra bản mới thì hiện câu lỗi, hoặc báo đang dùng bản mới nhất', async () => {
    gia.kiemCapNhat.mockRejectedValue('Không hỏi được máy chủ về bản mới — kiểm tra mạng rồi thử lại.')
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(vo.tt).toMatchObject({ loiCapNhat: '', banMoi: null, dangKiemBan: false })
    await vo.kiemBan(true)
    expect(vo.tt.loiCapNhat).toContain('Không hỏi được máy chủ')
    gia.kiemCapNhat.mockResolvedValue({ ban_moi: null, ghi_chu: '' })
    await vo.kiemBan(true)
    expect(vo.tt).toMatchObject({ loiCapNhat: '', banMoi: null, daKiemBan: true })
  })

  it('bấm Cập nhật: đang cài thì nút quay tới khi app tự đóng; cài lỗi thì hiện câu và bấm lại được', async () => {
    gia.kiemCapNhat.mockResolvedValue({ ban_moi: '0.2.0', ghi_chu: '' })
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.caiCapNhat.mockReturnValue(new Promise(() => {}))          // thành công: app thoát, lời hứa không bao giờ xong
    void vo.capNhat()
    await Promise.resolve()
    expect(gia.caiCapNhat).toHaveBeenCalledWith('https://banin.example.vn')
    expect(vo.tt.dangCapNhat).toBe(true)

    gia.caiCapNhat.mockRejectedValue('Không tải hoặc không cài được bản mới — thử lại; vẫn lỗi thì báo quản trị.')
    await vo.capNhat()
    expect(vo.tt).toMatchObject({ dangCapNhat: false, banMoi: '0.2.0' })
    expect(vo.tt.loiCapNhat).toContain('Không tải hoặc không cài được')
  })

  it('đổi địa chỉ máy chủ thì hỏi bản mới ở máy chủ mới', async () => {
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.kiemCapNhat.mockClear()
    gia.kiemDiaChiMayChu.mockResolvedValue('https://moi.example.vn')
    vo.tt.mayChuNhap = 'https://moi.example.vn/'
    await vo.luuMayChu()
    expect(gia.kiemCapNhat).toHaveBeenCalledWith('https://moi.example.vn')
  })
})

describe('Cập nhật thư mục Bá Nin (gói mã)', () => {
  const GOI_MOI = { trang_thai: 'co_ban_moi', dang_co: 'abc1234 2026-11-15', ban_moi: 'def5678 2026-11-16', ghi_chu: 'Sửa trang Rà soát', co_tai: 4e7 }

  it('mở app hỏi gói mã của đúng thư mục; có bản mới thì dải Có bản mới hiện kể cả khi app không có bản mới', async () => {
    gia.kiemGoiMa.mockResolvedValue(GOI_MOI)
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(gia.kiemGoiMa).toHaveBeenCalledWith('https://banin.example.vn', 'C:\\BaNin')
    expect(vo.tt.banMoi).toBeNull()
    expect(vo.coGoiMoi()).toBe(true)
  })

  it('một lần bấm: thay thư mục trước, báo tiến độ, rồi mới cài app (app tự đóng)', async () => {
    gia.kiemGoiMa.mockResolvedValue(GOI_MOI)
    gia.kiemCapNhat.mockResolvedValue({ ban_moi: '0.3.0', ghi_chu: '' })
    const vo = taoVo(khongNgu)
    await vo.nap()
    const thu: string[] = []
    const huy = vi.fn()
    let bao: (t: { buoc: string, da: number, tong: number }) => void = () => {}
    gia.ngheTienDo.mockImplementation(async (f: typeof bao) => { bao = f; return huy })
    gia.caiGoiMa.mockImplementation(async () => {
      thu.push('goi')
      bao({ buoc: 'tai', da: 2e7, tong: 4e7 })
      expect(vo.tt.tienDo).toBe('Đang tải bản mới 20 MB / 40 MB…')
      bao({ buoc: 'chep', da: 4e7, tong: 4e7 })
      expect(vo.tt.tienDo).toContain('Đang chép')
      return true
    })
    gia.caiCapNhat.mockImplementation(() => { thu.push('app'); return new Promise(() => {}) })
    gia.kiemGoiMa.mockResolvedValue({ trang_thai: 'moi_nhat' })
    void vo.capNhat()
    await new Promise(r => setTimeout(r, 0))
    expect(thu).toEqual(['goi', 'app'])
    expect(gia.caiGoiMa).toHaveBeenCalledWith('https://banin.example.vn', 'C:\\BaNin')
    expect(huy).toHaveBeenCalled()
    expect(vo.tt.dangCapNhat).toBe(true)
  })

  it('chỉ có gói mã mới: thay xong thì hết dải, không cài app', async () => {
    gia.kiemGoiMa.mockResolvedValue(GOI_MOI)
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.ngheTienDo.mockResolvedValue(() => {})
    gia.caiGoiMa.mockResolvedValue(true)
    gia.kiemGoiMa.mockResolvedValue({ trang_thai: 'moi_nhat', dang_co: 'def5678 2026-11-16' })
    await vo.capNhat()
    expect(gia.caiCapNhat).not.toHaveBeenCalled()
    expect(vo.tt).toMatchObject({ dangCapNhat: false, loiCapNhat: '', tienDo: '' })
    expect(vo.coGoiMoi()).toBe(false)
  })

  it('thay thư mục lỗi thì hiện câu, không cài app, bấm lại được', async () => {
    gia.kiemGoiMa.mockResolvedValue(GOI_MOI)
    gia.kiemCapNhat.mockResolvedValue({ ban_moi: '0.3.0', ghi_chu: '' })
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.ngheTienDo.mockResolvedValue(() => {})
    gia.caiGoiMa.mockRejectedValue('Gói mã tải về không đúng chữ ký của quản trị — không cài. Báo quản trị.')
    await vo.capNhat()
    expect(gia.caiCapNhat).not.toHaveBeenCalled()
    expect(vo.tt).toMatchObject({ dangCapNhat: false, tienDo: '' })
    expect(vo.tt.loiCapNhat).toContain('không đúng chữ ký')
    expect(vo.coGoiMoi()).toBe(true)
  })

  it('chọn thư mục khác hay vừa đăng nhập thì hỏi lại gói mã', async () => {
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.kiemGoiMa.mockClear()
    gia.chonThuMuc.mockResolvedValue('D:\\BaNin_RaSoat')
    await vo.chonThuMuc()
    expect(gia.kiemGoiMa).toHaveBeenCalledWith('https://banin.example.vn', 'D:\\BaNin_RaSoat')
    gia.kiemGoiMa.mockClear()
    gia.dangNhap.mockResolvedValue({ thiet_bi_id: 8, nguoi: {} })
    await vo.dangNhap()
    expect(gia.kiemGoiMa).toHaveBeenCalled()
  })
})

describe('Máy chủ gắn sẵn trong app', () => {
  it('xóa trống ô địa chỉ rồi Lưu, hay bấm Về máy chủ mặc định: về địa chỉ gắn sẵn, bỏ mã thiết bị của máy chủ cũ', async () => {
    const vo = taoVo(khongNgu)
    await vo.nap()
    gia.kiemDiaChiMayChu.mockResolvedValue('')
    vo.tt.mayChuNhap = ''
    await vo.luuMayChu()
    expect(vo.tt).toMatchObject({ mayChu: MAY_CHU_MAC_DINH, mayChuNhap: MAY_CHU_MAC_DINH, thietBiId: null, daLuu: true })

    gia.docCaiDat.mockResolvedValue({ thuMuc: 'C:\\BaNin', mayChu: 'https://khac.example.vn', thietBiId: 3 })
    const khac = taoVo(khongNgu)
    await khac.nap()
    gia.kiemDiaChiMayChu.mockImplementation(async (d: string) => d)
    await khac.veMayChuMacDinh()
    expect(gia.kiemDiaChiMayChu).toHaveBeenLastCalledWith(MAY_CHU_MAC_DINH)
    expect(gia.ghiCaiDat).toHaveBeenLastCalledWith({ thuMuc: 'C:\\BaNin', mayChu: MAY_CHU_MAC_DINH, thietBiId: null })
  })

  it('máy đã lưu địa chỉ thì giữ nguyên, không ghi đè', async () => {
    const vo = taoVo(khongNgu)
    await vo.nap()
    expect(vo.tt.mayChu).toBe('https://banin.example.vn')
    expect(gia.ghiCaiDat).not.toHaveBeenCalled()
  })
})
