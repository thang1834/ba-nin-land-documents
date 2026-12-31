// Trạng thái và thao tác của trang gói trong app (src/dung-vo.ts) — phần Rust / plugin Tauri thay bằng bản giả.
// App 0.7.0: cửa sổ của bản web — không còn Thư mục Bá Nin, máy chủ giao diện 8501, gói mã.
import { beforeEach, describe, expect, it, vi } from 'vitest'

const fake = vi.hoisted(() => ({
  readSettings: vi.fn(),
  writeSettings: vi.fn(),
  validateServerAddress: vi.fn(),
  openWebApp: vi.fn(),
  signIn: vi.fn(),
  cancelSignIn: vi.fn(),
  currentUser: vi.fn(),
  signOut: vi.fn(),
  appVersion: vi.fn(),
  checkForUpdate: vi.fn(),
  installUpdate: vi.fn(),
  clearOfflineMap: vi.fn(),
  CONNECTION_ERROR: 'Không kết nối được máy chủ trung tâm — kiểm tra mạng và địa chỉ ở thẻ Cài đặt.',
}))
vi.mock('../src/tauri', () => fake)

import { OLD_SERVERS, DEFAULT_SERVER, createShell } from '../src/dung-vo'

const TOI = { nguoi: { email: 'a@gmail.com', ho_ten: 'A', vai: 'nhan_vien' }, quyen: [] }

beforeEach(() => {
  for (const f of Object.values(fake)) if (typeof f === 'function') f.mockReset()
  fake.readSettings.mockResolvedValue({ server: 'https://banin.example.vn', deviceId: 7 })
  fake.writeSettings.mockResolvedValue(undefined)
  fake.appVersion.mockResolvedValue('0.7.0')
  fake.currentUser.mockResolvedValue(TOI)
  fake.openWebApp.mockResolvedValue(undefined)
  fake.checkForUpdate.mockResolvedValue({ ban_moi: null, ghi_chu: '' })
  fake.clearOfflineMap.mockResolvedValue(undefined)
})

describe('mở app', () => {
  it('còn phiên: chuyển thẳng sang bản web', async () => {
    const shell = createShell()
    expect(shell.state.screen).toBe('dang_mo')
    await shell.load()
    expect(fake.currentUser).toHaveBeenCalledWith('https://banin.example.vn')
    expect(fake.openWebApp).toHaveBeenCalledOnce()
    expect(shell.state).toMatchObject({ screen: 'da_vao', currentVersion: '0.7.0' })
  })

  it('chưa đăng nhập (hay phiên hết): màn đăng nhập, không mở bản web', async () => {
    fake.currentUser.mockResolvedValue(null)
    const shell = createShell()
    await shell.load()
    expect(shell.state.screen).toBe('dang_nhap')
    expect(fake.openWebApp).not.toHaveBeenCalled()
  })

  it('máy chủ không tới được: màn đăng nhập kèm câu lỗi', async () => {
    fake.currentUser.mockRejectedValue('Không kết nối được máy chủ trung tâm — kiểm tra mạng rồi thử lại.')
    const shell = createShell()
    await shell.load()
    expect(shell.state).toMatchObject({ screen: 'dang_nhap', currentUser: null, accountError: 'Không kết nối được máy chủ trung tâm — kiểm tra mạng rồi thử lại.' })
  })

  it('mất mạng mà bản web đã tải sẵn bản đồ: mở thẳng trang Bản đồ đã lưu', async () => {
    fake.readSettings.mockResolvedValue({ server: 'https://banin.example.vn', deviceId: 7, offlineMapAt: '2026-11-19T08:00:00.000Z' })
    fake.currentUser.mockRejectedValue(fake.CONNECTION_ERROR)
    const shell = createShell()
    await shell.load()
    expect(fake.openWebApp).toHaveBeenCalledWith('ban_do')
    expect(shell.state.screen).toBe('da_vao')
  })

  it('mất mạng, chưa tải sẵn bản đồ lần nào / lỗi khác: màn đăng nhập như cũ', async () => {
    fake.currentUser.mockRejectedValue(fake.CONNECTION_ERROR)
    const shell = createShell()
    await shell.load()
    expect(shell.state.screen).toBe('dang_nhap')
    fake.readSettings.mockResolvedValue({ server: 'https://banin.example.vn', deviceId: 7, offlineMapAt: '2026-11-19T08:00:00.000Z' })
    fake.currentUser.mockRejectedValue('App đã cũ — cập nhật bản mới rồi mở lại.')
    const vo2 = createShell()
    await vo2.load()
    expect(vo2.state.screen).toBe('dang_nhap')
    expect(fake.openWebApp).not.toHaveBeenCalled()
  })

  it('nút Thử lại (sự kiện chuột làm tham số) mở gốc bản web, không phải trang Bản đồ', async () => {
    const shell = createShell()
    await (shell.enterWeb as (e: unknown) => Promise<void>)(new MouseEvent('click'))
    expect(fake.openWebApp).toHaveBeenCalledWith()
  })

  it('máy chưa có cài đặt: dùng máy chủ gắn sẵn và ghi lại; máy đã lưu địa chỉ thì giữ nguyên', async () => {
    fake.readSettings.mockResolvedValue({ server: '', deviceId: null })
    fake.currentUser.mockResolvedValue(null)
    const shell = createShell()
    await shell.load()
    expect(shell.state.server).toBe(DEFAULT_SERVER)
    expect(fake.writeSettings).toHaveBeenCalledWith({ server: DEFAULT_SERVER, deviceId: null })
    fake.writeSettings.mockClear()
    fake.readSettings.mockResolvedValue({ server: 'https://khac.example.vn', deviceId: null })
    await createShell().load()
    expect(fake.writeSettings).not.toHaveBeenCalled()
  })

  it('không mở được bản web: màn lỗi với đúng câu, lỗi lạ thì câu chung', async () => {
    fake.openWebApp.mockRejectedValueOnce('Không mở được bản web — thử lại.')
    const shell = createShell()
    await shell.load()
    expect(shell.state).toMatchObject({ screen: 'loi', error: 'Không mở được bản web — thử lại.' })
    fake.openWebApp.mockRejectedValueOnce(new Error('panic at src/vao.rs'))
    await shell.enterWeb()
    expect(shell.state).toMatchObject({ screen: 'loi', error: 'Có lỗi không lường trước — thử lại.' })
    await shell.enterWeb()
    expect(shell.state.screen).toBe('da_vao')
  })
})

describe('lên 0.7.0 từ app 0.6.x', () => {
  it('máy đang lưu địa chỉ mặc định cũ (sslip.io): tự chuyển sang địa chỉ mới, giữ mã thiết bị, vào thẳng; máy tự đặt địa chỉ khác thì giữ', async () => {
    fake.readSettings.mockResolvedValue({ server: OLD_SERVERS[0], deviceId: 7 })
    const shell = createShell()
    await shell.load()
    expect(DEFAULT_SERVER).toBe('https://app.banin.id.vn')
    expect(fake.writeSettings).toHaveBeenCalledWith({ server: DEFAULT_SERVER, deviceId: 7 })
    expect(fake.currentUser).toHaveBeenCalledWith(DEFAULT_SERVER)
    expect(shell.state.screen).toBe('da_vao')
    fake.writeSettings.mockClear()
    fake.readSettings.mockResolvedValue({ server: 'https://banin.example.vn', deviceId: 7 })
    await createShell().load()
    expect(fake.writeSettings).not.toHaveBeenCalled()
  })

  it('cài đặt chỉ đọc / ghi máy chủ + mã thiết bị: khóa thuMuc (Thư mục Bá Nin của 0.6.x) không bị ghi đè', async () => {
    fake.readSettings.mockResolvedValue({ server: '', deviceId: 3 })
    fake.currentUser.mockResolvedValue(null)
    await createShell().load()
    for (const [c] of fake.writeSettings.mock.calls) expect(Object.keys(c).sort()).toEqual(['deviceId', 'server'])
  })
})

describe('đăng nhập', () => {
  it('gửi lại mã thiết bị cũ, lưu mã mới, rồi vào thẳng bản web', async () => {
    fake.currentUser.mockResolvedValue(null)
    const shell = createShell()
    await shell.load()
    fake.signIn.mockResolvedValue({ thiet_bi_id: 9, nguoi: TOI.nguoi })
    fake.currentUser.mockResolvedValue(TOI)
    await shell.signIn()
    expect(fake.signIn).toHaveBeenCalledWith('https://banin.example.vn', 7)
    expect(fake.writeSettings).toHaveBeenLastCalledWith({ server: 'https://banin.example.vn', deviceId: 9 })
    expect(shell.state).toMatchObject({ screen: 'da_vao', signingIn: false })
  })

  it('bị từ chối / hủy: hiện đúng câu, ở lại màn đăng nhập, nút hết quay', async () => {
    fake.currentUser.mockResolvedValue(null)
    const shell = createShell()
    await shell.load()
    fake.signIn.mockRejectedValue('Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.')
    await shell.signIn()
    expect(shell.state).toMatchObject({ screen: 'dang_nhap', signingIn: false, currentUser: null, accountError: 'Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.' })
    expect(fake.openWebApp).not.toHaveBeenCalled()
  })

  it('Về máy chủ mặc định: đổi địa chỉ, bỏ mã thiết bị của máy chủ cũ', async () => {
    fake.currentUser.mockResolvedValue(null)
    const shell = createShell()
    await shell.load()
    fake.validateServerAddress.mockImplementation(async (d: string) => d)
    await shell.useDefaultServer()
    expect(fake.writeSettings).toHaveBeenLastCalledWith({ server: DEFAULT_SERVER, deviceId: null })
    expect(fake.currentUser).toHaveBeenLastCalledWith(DEFAULT_SERVER)
    expect(shell.state.screen).toBe('dang_nhap')
  })
})

describe('việc bản web xin (ve_vo → cửa sổ chuyển về trang của app kèm ?viec=…)', () => {
  it('mở trang kèm việc: làm việc đó, không tự vào bản web trước', async () => {
    const shell = createShell()
    await shell.load({ task: 'dang_xuat', data: '' })
    expect(fake.signOut).toHaveBeenCalledWith('https://banin.example.vn')
    expect(fake.currentUser).not.toHaveBeenCalled()
    expect(fake.openWebApp).not.toHaveBeenCalled()
    expect(shell.state.screen).toBe('dang_nhap')
  })

  async function daVao() {
    const shell = createShell()
    await shell.load()
    fake.openWebApp.mockClear()
    return shell
  }

  it('đăng xuất: báo máy chủ, về màn đăng nhập; máy chủ không tới được vẫn về màn đăng nhập', async () => {
    const shell = await daVao()
    fake.signOut.mockRejectedValue('Không kết nối được máy chủ trung tâm — kiểm tra mạng rồi thử lại.')
    await shell.handleRequest({ task: 'dang_xuat', data: '' })
    expect(fake.signOut).toHaveBeenCalledWith('https://banin.example.vn')
    expect(fake.clearOfflineMap).toHaveBeenCalledOnce()          // mốc bản đồ đã lưu là của phiên vừa đăng xuất
    expect(shell.state).toMatchObject({ screen: 'dang_nhap', currentUser: null })
  })

  it('đăng xuất rồi mở lại app: phiên đã xóa (toi null) → màn đăng nhập, không vào bản web', async () => {
    const shell = await daVao()
    await shell.handleRequest({ task: 'dang_xuat', data: '' })
    fake.currentUser.mockResolvedValue(null)
    const reopened = createShell()
    await reopened.load()
    expect(reopened.state.screen).toBe('dang_nhap')
    expect(fake.openWebApp).not.toHaveBeenCalled()
  })

  it('đăng nhập lại (phiên hết trong bản web): còn phiên thì vào lại, hết thì màn đăng nhập', async () => {
    const shell = await daVao()
    await shell.handleRequest({ task: 'dang_nhap', data: '' })
    expect(fake.openWebApp).toHaveBeenCalledOnce()
    fake.currentUser.mockResolvedValue(null)
    await shell.handleRequest({ task: 'dang_nhap', data: '' })
    expect(shell.state.screen).toBe('dang_nhap')
  })

  it('đổi máy chủ: địa chỉ sai → màn lỗi; đúng → lưu bản chuẩn hóa, có phiên ở máy chủ mới thì vào, không thì đăng nhập', async () => {
    const shell = await daVao()
    fake.validateServerAddress.mockRejectedValueOnce('Địa chỉ máy chủ phải bắt đầu bằng https:// (http chỉ dùng được với 127.0.0.1 khi thử trên máy).')
    await shell.handleRequest({ task: 'doi_may_chu', data: 'http://banin.example.vn' })
    expect(shell.state.screen).toBe('loi')
    expect(shell.state.error).toContain('https://')
    fake.validateServerAddress.mockResolvedValue('https://moi.example.vn')
    fake.currentUser.mockResolvedValue(null)
    await shell.handleRequest({ task: 'doi_may_chu', data: 'https://Moi.example.vn/x' })
    expect(fake.writeSettings).toHaveBeenLastCalledWith({ server: 'https://moi.example.vn', deviceId: null })
    expect(shell.state.screen).toBe('dang_nhap')
    // xóa trống ô = về máy chủ gắn sẵn
    fake.validateServerAddress.mockResolvedValue('')
    fake.currentUser.mockResolvedValue(TOI)
    await shell.handleRequest({ task: 'doi_may_chu', data: '' })
    expect(shell.state).toMatchObject({ server: DEFAULT_SERVER, screen: 'da_vao' })
  })
})

describe('cập nhật app (trang Cài đặt của bản web xin)', () => {
  async function daVao() {
    const shell = createShell()
    await shell.load()
    fake.openWebApp.mockClear()
    return shell
  }

  it('có bản app mới: cài (app tự đóng — lời hứa không kết thúc)', async () => {
    const shell = await daVao()
    fake.checkForUpdate.mockResolvedValue({ ban_moi: '0.7.1', ghi_chu: '' })
    fake.installUpdate.mockReturnValue(new Promise(() => {}))
    void shell.handleRequest({ task: 'cap_nhat', data: '' })
    await vi.waitFor(() => expect(fake.installUpdate).toHaveBeenCalledWith('https://banin.example.vn'))
    expect(shell.state).toMatchObject({ screen: 'cap_nhat', updating: true, newVersion: '0.7.1' })
  })

  it('lỗi: ở lại màn cập nhật với câu lỗi, không vào bản web; Thử lại được', async () => {
    const shell = await daVao()
    fake.checkForUpdate.mockResolvedValue({ ban_moi: '0.7.1', ghi_chu: '' })
    fake.installUpdate.mockRejectedValueOnce('Không tải hoặc không cài được bản mới — thử lại; vẫn lỗi thì báo quản trị.')
    await shell.handleRequest({ task: 'cap_nhat', data: '' })
    expect(shell.state).toMatchObject({ screen: 'cap_nhat', updating: false, updateError: 'Không tải hoặc không cài được bản mới — thử lại; vẫn lỗi thì báo quản trị.' })
    expect(fake.openWebApp).not.toHaveBeenCalled()
  })

  it('không có gì mới: vào lại bản web ngay', async () => {
    const shell = await daVao()
    await shell.handleRequest({ task: 'cap_nhat', data: '' })
    expect(fake.installUpdate).not.toHaveBeenCalled()
    expect(shell.state.screen).toBe('da_vao')
  })
})
