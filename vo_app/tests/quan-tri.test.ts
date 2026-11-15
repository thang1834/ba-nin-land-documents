// Thẻ Quản trị (src/quan-tri.ts) — lệnh quan_tri của phần Rust thay bằng bản giả giữ dữ liệu như máy chủ.
import { beforeEach, describe, expect, it, vi } from 'vitest'

const gia = vi.hoisted(() => ({ quanTri: vi.fn() }))
vi.mock('../src/tauri', () => gia)

import { gio, moTaNhatKy, taoQuanTri, TRANG_NHAT_KY, tenBan, type NguoiDung } from '../src/quan-tri'

const MAY = 'https://may-chu.example'
let nguoi: NguoiDung[]
let goi: [string, string, unknown][]

beforeEach(() => {
  nguoi = [
    { id: 1, email: 'admin@gmail.com', ho_ten: 'Quản trị', vai: 'admin', khoa: false, phien_ban: 1, quyen: [] },
    { id: 2, email: 'nv@gmail.com', ho_ten: '', vai: 'nhan_vien', khoa: false, phien_ban: 3, quyen: [{ dia_ban: 'bac_ninh/cam_ly', vai: 'xem' }] },
  ]
  goi = []
  gia.quanTri.mockReset()
  gia.quanTri.mockImplementation(async (mayChu: string, pt: string, duong: string, than?: unknown) => {
    expect(mayChu).toBe(MAY)
    goi.push([pt, duong, than])
    if (pt === 'GET' && duong === '/api/v1/quan-tri/nguoi-dung') return structuredClone(nguoi)
    if (pt === 'GET' && duong === '/api/v1/dia-ban') return [{ id: 5, ma: 'bac_ninh/cam_ly', ten_tinh: 'Bắc Ninh', ten_xa: 'Cẩm Lý' }]
    if (pt === 'POST' && duong === '/api/v1/quan-tri/nguoi-dung') {
      const t = than as { email: string }
      if (nguoi.some(n => n.email === t.email)) throw 'Gmail này đã có trong danh sách người dùng.'
      nguoi.push({ id: 3, email: t.email, ho_ten: '', vai: 'nhan_vien', khoa: false, phien_ban: 1, quyen: [] })
      return nguoi[2]
    }
    if (pt === 'PATCH') {
      const t = than as { phien_ban: number, khoa?: boolean }
      const n = nguoi.find(x => duong.endsWith(`/${x.id}`))!
      if (t.phien_ban !== n.phien_ban) throw 'Người khác vừa sửa — xem bản mới rồi làm lại.'
      Object.assign(n, { ...t, phien_ban: n.phien_ban + 1 })
      return n
    }
    if (pt === 'PUT' || pt === 'DELETE') return pt === 'PUT' ? { vai: (than as { vai: string }).vai } : { ok: true }
    if (duong.startsWith('/api/v1/quan-tri/thiet-bi')) {
      if (pt === 'POST') return {}
      return [
        { id: 9, nguoi_dung_id: 2, ten: 'Máy cũ', loai: 'windows', ban_app: 100, tao_luc: '2026-11-01T00:00:00Z', dung_cuoi_luc: '2026-11-02T00:00:00Z', thu_hoi_luc: '2026-11-03T00:00:00Z' },
        { id: 11, nguoi_dung_id: 1, ten: 'THANGDZ', loai: 'windows', ban_app: 200, tao_luc: '2026-11-15T16:28:00Z', dung_cuoi_luc: '2026-11-15T16:28:00Z', thu_hoi_luc: null },
      ]
    }
    if (duong.startsWith('/api/v1/nhat-ky')) {
      const truoc = Number(new URLSearchParams(duong.split('?')[1]).get('truoc_id') ?? 1e9)
      return Array.from({ length: TRANG_NHAT_KY }, (_, i) => truoc - 1 - i).filter(id => id > 0)
        .map(id => ({ id, luc: '2026-11-15T15:00:00Z', nguoi_dung_id: 1, thiet_bi_id: 11, dia_ban_id: null, hanh_dong: 'dang_nhap', doi_tuong: 'thiet_bi', doi_tuong_id: '11' }))
    }
    throw `chưa giả: ${pt} ${duong}`
  })
})

describe('người dùng và quyền', () => {
  it('nạp người + địa bàn; thêm Gmail chữ thường; Gmail sai dạng thì không gọi máy chủ', async () => {
    const qt = taoQuanTri(() => MAY)
    await qt.nap()
    expect(qt.tt.nguoi.map(n => n.email)).toEqual(['admin@gmail.com', 'nv@gmail.com'])
    expect(qt.tenXa('bac_ninh/cam_ly')).toBe('Cẩm Lý')
    expect(await qt.themNguoi('khong-phai-email', '', 'nhan_vien')).toBe(false)
    expect(qt.tt.loi).toContain('Gmail chưa đúng dạng')
    expect(goi.some(g => g[0] === 'POST')).toBe(false)
    expect(await qt.themNguoi('  Moi@Gmail.com ', ' Nguyễn A ', 'nhan_vien')).toBe(true)
    expect(goi.find(g => g[0] === 'POST')?.[2]).toEqual({ email: 'moi@gmail.com', ho_ten: 'Nguyễn A', vai: 'nhan_vien' })
    expect(qt.tt.nguoi).toHaveLength(3)
    expect(qt.tt.xong).toBe('Đã thêm moi@gmail.com.')
    expect(await qt.themNguoi('moi@gmail.com', '', 'nhan_vien')).toBe(false)
    expect(qt.tt.loi).toBe('Gmail này đã có trong danh sách người dùng.')          // câu máy chủ, nguyên văn
  })

  it('khóa gửi phiên bản đang có; người khác vừa sửa thì hiện câu 409 và nạp lại bản mới', async () => {
    const qt = taoQuanTri(() => MAY)
    await qt.nap()
    const nv = qt.tt.nguoi[1]!
    expect(await qt.suaNguoi(nv, { khoa: true })).toBe(true)
    expect(goi.find(g => g[0] === 'PATCH')).toEqual(['PATCH', '/api/v1/quan-tri/nguoi-dung/2', { phien_ban: 3, khoa: true }])
    expect(qt.tt.nguoi[1]).toMatchObject({ khoa: true, phien_ban: 4 })
    nguoi[1]!.phien_ban = 9                                                       // người khác sửa trong lúc này
    expect(await qt.suaNguoi(qt.tt.nguoi[1]!, { khoa: false })).toBe(false)
    expect(qt.tt.loi).toContain('Người khác vừa sửa')
    expect(qt.tt.nguoi[1]!.phien_ban).toBe(9)
  })

  it('cấp và bỏ quyền theo mã địa bàn', async () => {
    const qt = taoQuanTri(() => MAY)
    await qt.nap()
    await qt.datQuyen(qt.tt.nguoi[1]!, 'bac_ninh/cam_ly', 'sua')
    expect(goi.at(-3)).toEqual(['PUT', '/api/v1/quan-tri/nguoi-dung/2/quyen/bac_ninh/cam_ly', { vai: 'sua' }])
    expect(qt.tt.xong).toBe('nv@gmail.com: quyền sửa ở Cẩm Lý.')
    await qt.datQuyen(qt.tt.nguoi[1]!, 'bac_ninh/cam_ly', 'bo')
    expect(goi.at(-3)?.slice(0, 2)).toEqual(['DELETE', '/api/v1/quan-tri/nguoi-dung/2/quyen/bac_ninh/cam_ly'])
  })
})

describe('thiết bị và nhật ký', () => {
  it('thiết bị còn hiệu lực trước; thu hồi gọi đúng đường', async () => {
    const qt = taoQuanTri(() => MAY)
    await qt.napThietBi()
    expect(qt.tt.thietBi.map(t => t.id)).toEqual([11, 9])
    expect(qt.emailCua(2)).toBe('nv@gmail.com')
    await qt.thuHoi(qt.tt.thietBi[0]!)
    expect(goi.some(g => g[0] === 'POST' && g[1] === '/api/v1/quan-tri/thiet-bi/11/thu-hoi')).toBe(true)
    expect(qt.tt.xong).toContain('THANGDZ')
  })

  it('nhật ký lật trang bằng truoc_id và lọc theo người', async () => {
    const qt = taoQuanTri(() => MAY)
    qt.tt.locNguoi = 1
    await qt.napNhatKy()
    expect(qt.tt.nhatKy).toHaveLength(TRANG_NHAT_KY)
    expect(qt.tt.conNhatKy).toBe(true)
    const cuoi = qt.tt.nhatKy.at(-1)!.id
    await qt.napNhatKy(true)
    const duong = goi.filter(g => g[1].startsWith('/api/v1/nhat-ky')).at(-1)![1]
    expect(new URLSearchParams(duong.split('?')[1]).get('truoc_id')).toBe(String(cuoi))
    expect(new URLSearchParams(duong.split('?')[1]).get('nguoi_dung_id')).toBe('1')
    expect(qt.tt.nhatKy).toHaveLength(TRANG_NHAT_KY * 2)
  })

  it('chữ hiển thị: bản app, giờ Việt Nam, mô tả nhật ký', () => {
    expect([tenBan(200), tenBan(10203), tenBan(null)]).toEqual(['0.2.0', '1.2.3', '—'])
    expect(gio('2026-11-15T16:28:00Z')).toBe('15/11/2026 23:28')
    expect(moTaNhatKy({ id: 1, luc: '', nguoi_dung_id: 1, thiet_bi_id: 1, dia_ban_id: null, hanh_dong: 'thu_hoi', doi_tuong: 'thiet_bi', doi_tuong_id: '9' }))
      .toBe('Thu hồi thiết bị 9')
    expect(moTaNhatKy({ id: 1, luc: '', nguoi_dung_id: 1, thiet_bi_id: 1, dia_ban_id: null, hanh_dong: 'la', doi_tuong: 'moi', doi_tuong_id: null }))
      .toBe('la moi')
  })
})
