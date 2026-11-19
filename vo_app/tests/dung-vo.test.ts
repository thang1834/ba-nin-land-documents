// Trạng thái và thao tác của trang gói trong app (src/dung-vo.ts) — phần Rust / plugin Tauri thay bằng bản giả.
// App 0.7.0: cửa sổ của bản web — không còn Thư mục Bá Nin, máy chủ giao diện 8501, gói mã.
import { beforeEach, describe, expect, it, vi } from 'vitest'

const gia = vi.hoisted(() => ({
  docCaiDat: vi.fn(),
  ghiCaiDat: vi.fn(),
  kiemDiaChiMayChu: vi.fn(),
  vaoGiaoDien: vi.fn(),
  dangNhap: vi.fn(),
  huyDangNhap: vi.fn(),
  toi: vi.fn(),
  dangXuat: vi.fn(),
  banApp: vi.fn(),
  kiemCapNhat: vi.fn(),
  caiCapNhat: vi.fn(),
  xoaBanDoNgoaiTuyen: vi.fn(),
  MAT_KET_NOI: 'Không kết nối được máy chủ trung tâm — kiểm tra mạng và địa chỉ ở thẻ Cài đặt.',
}))
vi.mock('../src/tauri', () => gia)

import { MAY_CHU_CU, MAY_CHU_MAC_DINH, taoVo } from '../src/dung-vo'

const TOI = { nguoi: { email: 'a@gmail.com', ho_ten: 'A', vai: 'nhan_vien' }, quyen: [] }

beforeEach(() => {
  for (const f of Object.values(gia)) if (typeof f === 'function') f.mockReset()
  gia.docCaiDat.mockResolvedValue({ mayChu: 'https://banin.example.vn', thietBiId: 7 })
  gia.ghiCaiDat.mockResolvedValue(undefined)
  gia.banApp.mockResolvedValue('0.7.0')
  gia.toi.mockResolvedValue(TOI)
  gia.vaoGiaoDien.mockResolvedValue(undefined)
  gia.kiemCapNhat.mockResolvedValue({ ban_moi: null, ghi_chu: '' })
  gia.xoaBanDoNgoaiTuyen.mockResolvedValue(undefined)
})

describe('mở app', () => {
  it('còn phiên: chuyển thẳng sang bản web', async () => {
    const vo = taoVo()
    expect(vo.tt.man).toBe('dang_mo')
    await vo.nap()
    expect(gia.toi).toHaveBeenCalledWith('https://banin.example.vn')
    expect(gia.vaoGiaoDien).toHaveBeenCalledOnce()
    expect(vo.tt).toMatchObject({ man: 'da_vao', banNay: '0.7.0' })
  })

  it('chưa đăng nhập (hay phiên hết): màn đăng nhập, không mở bản web', async () => {
    gia.toi.mockResolvedValue(null)
    const vo = taoVo()
    await vo.nap()
    expect(vo.tt.man).toBe('dang_nhap')
    expect(gia.vaoGiaoDien).not.toHaveBeenCalled()
  })

  it('máy chủ không tới được: màn đăng nhập kèm câu lỗi', async () => {
    gia.toi.mockRejectedValue('Không kết nối được máy chủ trung tâm — kiểm tra mạng rồi thử lại.')
    const vo = taoVo()
    await vo.nap()
    expect(vo.tt).toMatchObject({ man: 'dang_nhap', toi: null, loiTaiKhoan: 'Không kết nối được máy chủ trung tâm — kiểm tra mạng rồi thử lại.' })
  })

  it('mất mạng mà bản web đã tải sẵn bản đồ: mở thẳng trang Bản đồ đã lưu', async () => {
    gia.docCaiDat.mockResolvedValue({ mayChu: 'https://banin.example.vn', thietBiId: 7, banDoNgoaiTuyen: '2026-11-19T08:00:00.000Z' })
    gia.toi.mockRejectedValue(gia.MAT_KET_NOI)
    const vo = taoVo()
    await vo.nap()
    expect(gia.vaoGiaoDien).toHaveBeenCalledWith('ban_do')
    expect(vo.tt.man).toBe('da_vao')
  })

  it('mất mạng, chưa tải sẵn bản đồ lần nào / lỗi khác: màn đăng nhập như cũ', async () => {
    gia.toi.mockRejectedValue(gia.MAT_KET_NOI)
    const vo = taoVo()
    await vo.nap()
    expect(vo.tt.man).toBe('dang_nhap')
    gia.docCaiDat.mockResolvedValue({ mayChu: 'https://banin.example.vn', thietBiId: 7, banDoNgoaiTuyen: '2026-11-19T08:00:00.000Z' })
    gia.toi.mockRejectedValue('App đã cũ — cập nhật bản mới rồi mở lại.')
    const vo2 = taoVo()
    await vo2.nap()
    expect(vo2.tt.man).toBe('dang_nhap')
    expect(gia.vaoGiaoDien).not.toHaveBeenCalled()
  })

  it('nút Thử lại (sự kiện chuột làm tham số) mở gốc bản web, không phải trang Bản đồ', async () => {
    const vo = taoVo()
    await (vo.vao as (e: unknown) => Promise<void>)(new MouseEvent('click'))
    expect(gia.vaoGiaoDien).toHaveBeenCalledWith()
  })

  it('máy chưa có cài đặt: dùng máy chủ gắn sẵn và ghi lại; máy đã lưu địa chỉ thì giữ nguyên', async () => {
    gia.docCaiDat.mockResolvedValue({ mayChu: '', thietBiId: null })
    gia.toi.mockResolvedValue(null)
    const vo = taoVo()
    await vo.nap()
    expect(vo.tt.mayChu).toBe(MAY_CHU_MAC_DINH)
    expect(gia.ghiCaiDat).toHaveBeenCalledWith({ mayChu: MAY_CHU_MAC_DINH, thietBiId: null })
    gia.ghiCaiDat.mockClear()
    gia.docCaiDat.mockResolvedValue({ mayChu: 'https://khac.example.vn', thietBiId: null })
    await taoVo().nap()
    expect(gia.ghiCaiDat).not.toHaveBeenCalled()
  })

  it('không mở được bản web: màn lỗi với đúng câu, lỗi lạ thì câu chung', async () => {
    gia.vaoGiaoDien.mockRejectedValueOnce('Không mở được bản web — thử lại.')
    const vo = taoVo()
    await vo.nap()
    expect(vo.tt).toMatchObject({ man: 'loi', loi: 'Không mở được bản web — thử lại.' })
    gia.vaoGiaoDien.mockRejectedValueOnce(new Error('panic at src/vao.rs'))
    await vo.vao()
    expect(vo.tt).toMatchObject({ man: 'loi', loi: 'Có lỗi không lường trước — thử lại.' })
    await vo.vao()
    expect(vo.tt.man).toBe('da_vao')
  })
})

describe('lên 0.7.0 từ app 0.6.x', () => {
  it('máy đang lưu địa chỉ mặc định cũ (sslip.io): tự chuyển sang địa chỉ mới, giữ mã thiết bị, vào thẳng; máy tự đặt địa chỉ khác thì giữ', async () => {
    gia.docCaiDat.mockResolvedValue({ mayChu: MAY_CHU_CU[0], thietBiId: 7 })
    const vo = taoVo()
    await vo.nap()
    expect(MAY_CHU_MAC_DINH).toBe('https://app.banin.id.vn')
    expect(gia.ghiCaiDat).toHaveBeenCalledWith({ mayChu: MAY_CHU_MAC_DINH, thietBiId: 7 })
    expect(gia.toi).toHaveBeenCalledWith(MAY_CHU_MAC_DINH)
    expect(vo.tt.man).toBe('da_vao')
    gia.ghiCaiDat.mockClear()
    gia.docCaiDat.mockResolvedValue({ mayChu: 'https://banin.example.vn', thietBiId: 7 })
    await taoVo().nap()
    expect(gia.ghiCaiDat).not.toHaveBeenCalled()
  })

  it('cài đặt chỉ đọc / ghi máy chủ + mã thiết bị: khóa thuMuc (Thư mục Bá Nin của 0.6.x) không bị ghi đè', async () => {
    gia.docCaiDat.mockResolvedValue({ mayChu: '', thietBiId: 3 })
    gia.toi.mockResolvedValue(null)
    await taoVo().nap()
    for (const [c] of gia.ghiCaiDat.mock.calls) expect(Object.keys(c).sort()).toEqual(['mayChu', 'thietBiId'])
  })
})

describe('đăng nhập', () => {
  it('gửi lại mã thiết bị cũ, lưu mã mới, rồi vào thẳng bản web', async () => {
    gia.toi.mockResolvedValue(null)
    const vo = taoVo()
    await vo.nap()
    gia.dangNhap.mockResolvedValue({ thiet_bi_id: 9, nguoi: TOI.nguoi })
    gia.toi.mockResolvedValue(TOI)
    await vo.dangNhap()
    expect(gia.dangNhap).toHaveBeenCalledWith('https://banin.example.vn', 7)
    expect(gia.ghiCaiDat).toHaveBeenLastCalledWith({ mayChu: 'https://banin.example.vn', thietBiId: 9 })
    expect(vo.tt).toMatchObject({ man: 'da_vao', dangDangNhap: false })
  })

  it('bị từ chối / hủy: hiện đúng câu, ở lại màn đăng nhập, nút hết quay', async () => {
    gia.toi.mockResolvedValue(null)
    const vo = taoVo()
    await vo.nap()
    gia.dangNhap.mockRejectedValue('Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.')
    await vo.dangNhap()
    expect(vo.tt).toMatchObject({ man: 'dang_nhap', dangDangNhap: false, toi: null, loiTaiKhoan: 'Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.' })
    expect(gia.vaoGiaoDien).not.toHaveBeenCalled()
  })

  it('Về máy chủ mặc định: đổi địa chỉ, bỏ mã thiết bị của máy chủ cũ', async () => {
    gia.toi.mockResolvedValue(null)
    const vo = taoVo()
    await vo.nap()
    gia.kiemDiaChiMayChu.mockImplementation(async (d: string) => d)
    await vo.veMayChuMacDinh()
    expect(gia.ghiCaiDat).toHaveBeenLastCalledWith({ mayChu: MAY_CHU_MAC_DINH, thietBiId: null })
    expect(gia.toi).toHaveBeenLastCalledWith(MAY_CHU_MAC_DINH)
    expect(vo.tt.man).toBe('dang_nhap')
  })
})

describe('việc bản web xin (ve_vo → cửa sổ chuyển về trang của app kèm ?viec=…)', () => {
  it('mở trang kèm việc: làm việc đó, không tự vào bản web trước', async () => {
    const vo = taoVo()
    await vo.nap({ viec: 'dang_xuat', du_lieu: '' })
    expect(gia.dangXuat).toHaveBeenCalledWith('https://banin.example.vn')
    expect(gia.toi).not.toHaveBeenCalled()
    expect(gia.vaoGiaoDien).not.toHaveBeenCalled()
    expect(vo.tt.man).toBe('dang_nhap')
  })

  async function daVao() {
    const vo = taoVo()
    await vo.nap()
    gia.vaoGiaoDien.mockClear()
    return vo
  }

  it('đăng xuất: báo máy chủ, về màn đăng nhập; máy chủ không tới được vẫn về màn đăng nhập', async () => {
    const vo = await daVao()
    gia.dangXuat.mockRejectedValue('Không kết nối được máy chủ trung tâm — kiểm tra mạng rồi thử lại.')
    await vo.lamYeuCau({ viec: 'dang_xuat', du_lieu: '' })
    expect(gia.dangXuat).toHaveBeenCalledWith('https://banin.example.vn')
    expect(gia.xoaBanDoNgoaiTuyen).toHaveBeenCalledOnce()          // mốc bản đồ đã lưu là của phiên vừa đăng xuất
    expect(vo.tt).toMatchObject({ man: 'dang_nhap', toi: null })
  })

  it('đăng xuất rồi mở lại app: phiên đã xóa (toi null) → màn đăng nhập, không vào bản web', async () => {
    const vo = await daVao()
    await vo.lamYeuCau({ viec: 'dang_xuat', du_lieu: '' })
    gia.toi.mockResolvedValue(null)
    const moLai = taoVo()
    await moLai.nap()
    expect(moLai.tt.man).toBe('dang_nhap')
    expect(gia.vaoGiaoDien).not.toHaveBeenCalled()
  })

  it('đăng nhập lại (phiên hết trong bản web): còn phiên thì vào lại, hết thì màn đăng nhập', async () => {
    const vo = await daVao()
    await vo.lamYeuCau({ viec: 'dang_nhap', du_lieu: '' })
    expect(gia.vaoGiaoDien).toHaveBeenCalledOnce()
    gia.toi.mockResolvedValue(null)
    await vo.lamYeuCau({ viec: 'dang_nhap', du_lieu: '' })
    expect(vo.tt.man).toBe('dang_nhap')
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
    expect(gia.ghiCaiDat).toHaveBeenLastCalledWith({ mayChu: 'https://moi.example.vn', thietBiId: null })
    expect(vo.tt.man).toBe('dang_nhap')
    // xóa trống ô = về máy chủ gắn sẵn
    gia.kiemDiaChiMayChu.mockResolvedValue('')
    gia.toi.mockResolvedValue(TOI)
    await vo.lamYeuCau({ viec: 'doi_may_chu', du_lieu: '' })
    expect(vo.tt).toMatchObject({ mayChu: MAY_CHU_MAC_DINH, man: 'da_vao' })
  })
})

describe('cập nhật app (trang Cài đặt của bản web xin)', () => {
  async function daVao() {
    const vo = taoVo()
    await vo.nap()
    gia.vaoGiaoDien.mockClear()
    return vo
  }

  it('có bản app mới: cài (app tự đóng — lời hứa không kết thúc)', async () => {
    const vo = await daVao()
    gia.kiemCapNhat.mockResolvedValue({ ban_moi: '0.7.1', ghi_chu: '' })
    gia.caiCapNhat.mockReturnValue(new Promise(() => {}))
    void vo.lamYeuCau({ viec: 'cap_nhat', du_lieu: '' })
    await vi.waitFor(() => expect(gia.caiCapNhat).toHaveBeenCalledWith('https://banin.example.vn'))
    expect(vo.tt).toMatchObject({ man: 'cap_nhat', dangCapNhat: true, banMoi: '0.7.1' })
  })

  it('lỗi: ở lại màn cập nhật với câu lỗi, không vào bản web; Thử lại được', async () => {
    const vo = await daVao()
    gia.kiemCapNhat.mockResolvedValue({ ban_moi: '0.7.1', ghi_chu: '' })
    gia.caiCapNhat.mockRejectedValueOnce('Không tải hoặc không cài được bản mới — thử lại; vẫn lỗi thì báo quản trị.')
    await vo.lamYeuCau({ viec: 'cap_nhat', du_lieu: '' })
    expect(vo.tt).toMatchObject({ man: 'cap_nhat', dangCapNhat: false, loiCapNhat: 'Không tải hoặc không cài được bản mới — thử lại; vẫn lỗi thì báo quản trị.' })
    expect(gia.vaoGiaoDien).not.toHaveBeenCalled()
  })

  it('không có gì mới: vào lại bản web ngay', async () => {
    const vo = await daVao()
    await vo.lamYeuCau({ viec: 'cap_nhat', du_lieu: '' })
    expect(gia.caiCapNhat).not.toHaveBeenCalled()
    expect(vo.tt.man).toBe('da_vao')
  })
})
