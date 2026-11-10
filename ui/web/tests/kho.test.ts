import { afterEach, describe, expect, it, vi } from 'vitest'
import { _datFetch } from '../src/api/client'
import { dangNhap, kho, khoOk, napKho } from '../src/api/kho'
import { trangThai } from '../src/api/trang-thai'

function tra(json: unknown, status = 200) {
  return new Response(JSON.stringify(json), { status, headers: { 'Content-Type': 'application/json' } })
}

afterEach(() => {
  vi.useRealTimers()
  Object.assign(kho, { tt: null, tomTat: null, loi: '', lan: '', ketQua: null })
})

describe('khối Kho Drive', () => {
  it('khoOk: null ở chế độ máy, false khi chưa đăng nhập / đang chờ / lỗi đọc', () => {
    kho.tt = { che_do: 'local', da_dang_nhap: false, dang_cho_dang_nhap: false }
    expect(khoOk()).toBeNull()
    kho.tt = { che_do: 'drive', da_dang_nhap: false, dang_cho_dang_nhap: false }
    expect(khoOk()).toBe(false)
    kho.tt = { che_do: 'drive', da_dang_nhap: true, dang_cho_dang_nhap: true }
    expect(khoOk()).toBe(false)
    kho.tt = { che_do: 'drive', da_dang_nhap: true, dang_cho_dang_nhap: false }
    kho.loi = 'Kho Drive: mất mạng'
    expect(khoOk()).toBe(false)
    kho.loi = ''
    expect(khoOk()).toBe(true)
  })

  it('đọc số liệu lỗi → giữ câu lỗi của máy chủ (khối hiện Đăng nhập lại)', async () => {
    _datFetch(async (url) => String(url).includes('trang-thai')
      ? tra({ che_do: 'drive', da_dang_nhap: true, dang_cho_dang_nhap: false })
      : tra({ loi: 'Kho Drive: hết hạn đăng nhập', ma: 'loi_kho' }, 502))
    await napKho()
    expect(kho.loi).toBe('Kho Drive: hết hạn đăng nhập')
    expect(khoOk()).toBe(false)
  })

  it('đăng nhập: giữ mã lượt của tab, chờ xong thì lấy câu lỗi của lượt đó và nạp lại giao diện', async () => {
    vi.useFakeTimers()
    let cho = true
    _datFetch(async (url, init) => {
      const u = String(url)
      if (u.endsWith('/api/kho/dang-nhap') && init?.method === 'POST') return tra({ lan: 'abc', moi: true }, 202)
      if (u.includes('/api/kho/trang-thai')) return tra({ che_do: 'drive', da_dang_nhap: false, dang_cho_dang_nhap: cho })
      if (u.includes('/api/kho/dang-nhap/abc')) return tra({ xong: true, thanh_cong: false, loi: 'Đăng nhập không xong: đã hủy', chi_tiet: '' })
      return tra({})
    })
    const truoc = trangThai.lanDoiNguCanh
    await dangNhap()
    expect(kho.lan).toBe('abc')
    cho = false
    await vi.advanceTimersByTimeAsync(2100)
    expect(kho.ketQua?.loi).toBe('Đăng nhập không xong: đã hủy')
    expect(kho.lan).toBe('')
    expect(trangThai.lanDoiNguCanh).toBe(truoc + 1)
  })
})
