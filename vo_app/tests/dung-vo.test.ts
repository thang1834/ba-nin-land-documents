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
}))
vi.mock('../src/tauri', () => gia)

import { taoVo } from '../src/dung-vo'

const khongNgu = () => Promise.resolve()

beforeEach(() => {
  for (const f of Object.values(gia)) f.mockReset()
  gia.docCaiDat.mockResolvedValue({ thuMuc: 'C:\\BaNin', mayChu: 'https://banin.example.vn' })
  gia.ghiCaiDat.mockResolvedValue(undefined)
  gia.trangThaiMay.mockResolvedValue(false)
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
    gia.docCaiDat.mockResolvedValue({ thuMuc: '', mayChu: '' })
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
    expect(gia.ghiCaiDat).toHaveBeenCalledWith({ thuMuc: 'D:\\Moi', mayChu: 'https://banin.example.vn' })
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
    expect(gia.ghiCaiDat).toHaveBeenCalledWith({ thuMuc: 'C:\\BaNin', mayChu: 'https://moi.example.vn' })
  })
})
