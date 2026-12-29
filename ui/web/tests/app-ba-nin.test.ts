// Lệnh của app Bá Nin cho trang giao diện (src/api/app-ba-nin.ts) và khối App Bá Nin của trang Cài đặt (components/cai_dat/khoi-app.ts):
// từ app 0.5.0 cửa sổ vỏ chỉ còn màn đăng nhập (16/11/2026) — tài khoản, thư mục, bản app hiện ở giao diện, việc của vỏ xin bằng ve_vo.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { _datInvoke, chonThuMuc, coBanMoi, nhanLoiApp, tenMay, trongApp, veVo, type BanMoi } from '../src/api/app-ba-nin'
import { _datMoiTruong } from '../src/api/trung-tam'
import type { KhoiDong, Trang } from '../src/api/trang-thai'
import { useKhoiApp } from '../src/components/cai_dat/khoi-app'
import { datNgonNgu } from '../src/ngon-ngu'

const PHIEN = { may_chu: 'https://banin.example.vn', phien: 'p1', ban: '500' }
const TOI = { nguoi: { email: 'a@gmail.com', ho_ten: 'A', vai: 'admin' }, quyen: [] }
const BAN_MOI: BanMoi = { app: { ban_moi: null, ghi_chu: '' }, goi_ma: { trang_thai: 'moi_nhat', dang_co: 'abc1234 2026-11-15' } }

function gia(tra: Record<string, unknown>) {
  const goi: [string, unknown][] = []
  const invoke = vi.fn(async (lenh: string, tham?: Record<string, unknown>) => {
    goi.push([lenh, tham])
    const v = tra[lenh]
    if (v instanceof Error) throw v.message                    // lệnh của app ném câu tiếng Việt (chuỗi)
    return v
  })
  return { invoke, goi }
}
const json = (v: unknown, status = 200) => new Response(JSON.stringify(v), { status, headers: { 'Content-Type': 'application/json' } })

afterEach(() => {
  datNgonNgu('vi')
  _datInvoke(null)
  _datMoiTruong(fetch, null)
})

describe('lệnh của app', () => {
  it('ngoài app: không có lệnh, khối ẩn, không gọi gì', async () => {
    _datInvoke(null)
    expect(trongApp()).toBe(false)
    const k = useKhoiApp()
    await k.nap()
    expect(k.tt.coApp).toBe(false)
    expect(k.tt.app).toBeNull()
  })

  it('ve_vo gửi việc + dữ liệu đúng tên tham số; lỗi của app hiện nguyên câu', async () => {
    const g = gia({ ve_vo: new Error('Việc này không làm ở cửa sổ Bá Nin được.') })
    _datInvoke(g.invoke)
    await expect(veVo('doi_may_chu', 'https://moi.example.vn')).rejects.toThrow('Việc này không làm ở cửa sổ Bá Nin được.')
    expect(g.goi).toEqual([['ve_vo', { viec: 'doi_may_chu', duLieu: 'https://moi.example.vn' }]])
  })

  it('ten_may / chon_thu_muc: app có lệnh thì trả kết quả; ngoài app hay app 0.7.0 chưa có lệnh thì "" — không ném lỗi', async () => {
    expect([await tenMay(), await chonThuMuc()]).toEqual(['', ''])
    const g = gia({ ten_may: ' MAY-A ', chon_thu_muc: 'D:\\Quét\\Thôn A' })
    _datInvoke(g.invoke)
    expect([await tenMay(), await chonThuMuc()]).toEqual(['MAY-A', 'D:\\Quét\\Thôn A'])
    expect(g.goi.map(([l]) => l)).toEqual(['ten_may', 'chon_thu_muc'])
    _datInvoke(gia({ ten_may: new Error('Command ten_may not allowed by ACL'), chon_thu_muc: null }).invoke)
    expect([await tenMay(), await chonThuMuc()]).toEqual(['', ''])         // bấm Hủy ở hộp chọn: null → ''
  })

  it('nhanLoiApp (#1046 đợt 142): câu lỗi lệnh app hiện theo ngôn ngữ, tiếng Việt nguyên văn, câu lạ nguyên văn', () => {
    const cau = [
      'Không hỏi được máy chủ về bản mới — kiểm tra mạng rồi thử lại.',
      'Địa chỉ máy chủ phải có dạng https://tên-miền (ví dụ https://banin.example.vn).',
      'Địa chỉ máy chủ phải bắt đầu bằng https:// (http chỉ dùng được với 127.0.0.1 khi thử trên máy).',
      'Việc này không làm ở cửa sổ Bá Nin được.',
      'Không thấy trang của app — tắt hẳn app rồi mở lại.',
      'Không thấy cửa sổ Bá Nin — mở lại app.',
      'Không chuyển được về trang của app — thử lại.',
    ]
    datNgonNgu('vi')
    expect(cau.map(nhanLoiApp)).toEqual(cau)
    datNgonNgu('en')
    expect(cau.map(nhanLoiApp)).toEqual([
      'Could not ask the server about updates — check your network and try again.',
      'The server address must look like https://domain (for example https://banin.example.vn).',
      'The server address must start with https:// (http only works with 127.0.0.1 for local testing).',
      'This cannot be done in the Bá Nin window.',
      'App page not found — fully quit the app and reopen it.',
      'Bá Nin window not found — reopen the app.',
      'Could not switch back to the app page — try again.',
    ])
    expect(nhanLoiApp('Câu lỗi app bản sau.')).toBe('Câu lỗi app bản sau.')
    expect(nhanLoiApp('')).toBe('')
    expect(nhanLoiApp(null)).toBe('')
  })

  it('coBanMoi: bản app mới hoặc gói mã mới', () => {
    expect(coBanMoi(null)).toBe(false)
    expect(coBanMoi(BAN_MOI)).toBe(false)
    expect(coBanMoi({ ...BAN_MOI, app: { ban_moi: '0.5.1', ghi_chu: '' } })).toBe(true)
    expect(coBanMoi({ ...BAN_MOI, goi_ma: { trang_thai: 'co_ban_moi' } })).toBe(true)
  })
})

describe('khối App Bá Nin (trang Cài đặt)', () => {
  it('trong app: đọc thông tin app, người đang đăng nhập (máy chủ trung tâm), bản mới — lặng lẽ', async () => {
    const g = gia({ thong_tin_app: { ban: '0.5.0', thu_muc: 'C:\\BaNin', may_chu: PHIEN.may_chu }, kiem_ban_moi: BAN_MOI, phien_trung_tam: PHIEN })
    const f = vi.fn(async (_url: string) => json(TOI))
    _datMoiTruong(f as unknown as typeof fetch, g.invoke)
    _datInvoke(g.invoke)
    const k = useKhoiApp()
    await k.nap()
    expect(k.tt).toMatchObject({ coApp: true, app: { ban: '0.5.0', thu_muc: 'C:\\BaNin' }, toi: TOI, hetPhien: false, daKiem: false, loi: '' })
    expect(f.mock.calls[0]![0]).toBe(`${location.origin}/api/v1/toi`)                 // máy chủ đang phục vụ trang
  })

  it('phiên hết (401): hiện Đăng nhập lại; bấm thì xin vỏ dang_nhap', async () => {
    const g = gia({ thong_tin_app: { ban: '0.5.0', thu_muc: '', may_chu: PHIEN.may_chu }, kiem_ban_moi: BAN_MOI, phien_trung_tam: PHIEN, ve_vo: undefined })
    _datMoiTruong((async () => json({ ma: 'het_phien', loi: 'x' }, 401)) as unknown as typeof fetch, g.invoke)
    _datInvoke(g.invoke)
    const k = useKhoiApp()
    await k.nap()
    expect(k.tt).toMatchObject({ toi: null, hetPhien: true, loi: '' })
    await k.xin('dang_nhap')
    expect(g.goi.at(-1)).toEqual(['ve_vo', { viec: 'dang_nhap', duLieu: '' }])
  })

  it('tự bấm Kiểm tra bản mới: không có gì mới → "đang dùng bản mới nhất"; lỗi → hiện câu', async () => {
    const g = gia({ thong_tin_app: { ban: '0.5.0', thu_muc: '', may_chu: PHIEN.may_chu }, kiem_ban_moi: BAN_MOI, phien_trung_tam: PHIEN })
    _datMoiTruong((async () => json(TOI)) as unknown as typeof fetch, g.invoke)
    _datInvoke(g.invoke)
    const k = useKhoiApp()
    await k.nap()
    await k.kiem(true)
    expect(k.tt.daKiem).toBe(true)
    _datInvoke(gia({ kiem_ban_moi: new Error('Không hỏi được máy chủ về bản mới — kiểm tra mạng rồi thử lại.') }).invoke)
    await k.kiem(true)
    expect(k.tt).toMatchObject({ daKiem: false, loi: 'Không hỏi được máy chủ về bản mới — kiểm tra mạng rồi thử lại.' })
  })
})

describe('trang Quản trị hiện theo đăng nhập (16/11/2026: "Đăng nhập tài khoản admin thì hiển thị phần admin")', () => {
  async function danhSach(trang: string[], vai: string | null) {
    const { trangThai } = await import('../src/api/trang-thai')
    const { themTrangQuanTri } = await import('../src/api/quan-tri-goi')
    const g = gia({ phien_trung_tam: vai === null ? null : PHIEN })
    _datMoiTruong((async () => json({ nguoi: { email: 'a@gmail.com', ho_ten: '', vai: vai ?? 'nhan_vien' }, quyen: [] })) as unknown as typeof fetch, g.invoke)
    trangThai.khoiDong = { trang: trang.map(ma => ({ ma, tieu_de: ma, nhom: '', bieu_tuong: '', duong_dan: `/${ma}`, mac_dinh: false,
      can_dia_ban: false })) } as unknown as KhoiDong
    await themTrangQuanTri()
    return trangThai.khoiDong!.trang.map((t: Trang) => t.ma)
  }

  it('quản trị viên → thêm trang Quản trị; nhân viên / không có phiên → không', async () => {
    expect(await danhSach(['tien_do'], 'admin')).toEqual(['tien_do', 'quan_tri'])
    expect(await danhSach(['tien_do'], 'nhan_vien')).toEqual(['tien_do'])
    expect(await danhSach(['tien_do'], null)).toEqual(['tien_do'])
  })

  it('đã có trang Quản trị trong danh sách → không thêm lần nữa', async () => {
    expect(await danhSach(['tien_do', 'quan_tri'], 'admin')).toEqual(['tien_do', 'quan_tri'])
  })
})
