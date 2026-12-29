import { beforeEach, describe, expect, it } from 'vitest'
import { baoViecXong, cauViecXong, duongDanCuaViec, tieuDeKhiChay } from '../src/api/bao-viec'
import { ganToast } from '../src/api/thong-bao'
import { trangThai, type Trang } from '../src/api/trang-thai'
import type { TrangThaiViec } from '../src/api/viec'

function tt(them: Partial<TrangThaiViec> = {}): TrangThaiViec {
  return {
    dang_chay: false, nhan: '', ma_viec: '', da_chay: '', ket_qua: null, so_viec_xong: 0, bat_dau_luc: '', ket_thuc_luc: '', loai: '',
    du_lieu: {}, tong_dong: 0, dau_vet: '', trang: '', ...them,
  }
}
function trang(ma: string, duong_dan: string): Trang {
  return { ma, tieu_de: ma, nhom: '', bieu_tuong: '', duong_dan, mac_dinh: duong_dan === '/', can_dia_ban: true }
}

const DS_TRANG = [trang('luong_excel', '/'), trang('luong_ocr', '/luong_ocr'), trang('tien_do', '/tien_do')]
const B4 = 'Bước 4 — OCR hồ sơ quét'
const xong = (ma: string, them: Partial<TrangThaiViec> = {}) =>
  tt({ nhan: B4, ma_viec: ma, ket_qua: 'xong', so_viec_xong: 1, trang: 'luong_ocr', ...them })

describe('trang của việc (theo mã trang máy chủ trả)', () => {
  it('mã trang có trong bản → đường dẫn của trang; trang mặc định ở "/"', () => {
    expect(duongDanCuaViec(tt({ trang: 'luong_ocr' }), DS_TRANG)).toBe('/luong_ocr')
    expect(duongDanCuaViec(tt({ trang: 'luong_excel' }), DS_TRANG)).toBe('/')
  })

  it('máy chủ không xác định được, bản không có trang đó, chưa có trạng thái → rỗng', () => {
    expect(duongDanCuaViec(tt({ trang: '' }), DS_TRANG)).toBe('')
    expect(duongDanCuaViec(tt({ trang: 'trang_da_bo' }), DS_TRANG)).toBe('')
    expect(duongDanCuaViec(tt(), DS_TRANG)).toBe('')
    expect(duongDanCuaViec(null, DS_TRANG)).toBe('')
  })
})

describe('có nên báo việc vừa kết thúc không', () => {
  const chua = new Set<string>()

  it('đang ở trang khác: "<nhãn> — xong / đã dừng / có lỗi"', () => {
    expect(cauViecXong(xong('v1'), '/tien_do', '/luong_ocr', chua)).toBe(`${B4} — xong`)
    expect(cauViecXong(xong('v1', { ket_qua: 'dung' }), '/tien_do', '/luong_ocr', chua)).toBe(`${B4} — đã dừng`)
    expect(cauViecXong(xong('v1', { ket_qua: 'loi' }), '/', '/luong_ocr', chua)).toBe(`${B4} — có lỗi`)
  })

  it('đang ở đúng trang của việc → không báo (trang đó tự hiện kết quả)', () => {
    expect(cauViecXong(xong('v1'), '/luong_ocr', '/luong_ocr', chua)).toBe('')
  })

  it('không biết trang của việc → trang nào cũng báo', () => {
    expect(cauViecXong(xong('v1', { nhan: 'Việc lạ', trang: '' }), '/', '', chua)).toBe('Việc lạ — xong')
  })

  it('việc còn chạy, chưa có kết quả, chưa có việc → không báo', () => {
    expect(cauViecXong(tt({ nhan: B4, ma_viec: 'v1', dang_chay: true }), '/tien_do', '/luong_ocr', chua)).toBe('')
    expect(cauViecXong(tt({ nhan: B4, ma_viec: 'v1' }), '/tien_do', '/luong_ocr', chua)).toBe('')
    expect(cauViecXong(tt(), '/tien_do', '', chua)).toBe('')
  })

  it('Đọc bản đồ đã có nhắc riêng (NhacDocBanDo) → không báo trùng, nhận theo mã loại việc (#1046 đợt 145)', () => {
    expect(cauViecXong(xong('v1', { nhan: 'Đọc bản đồ DGN — bộ A', loai: 'doc_ban_do', trang: 'quan_tri' }), '/tien_do', '/quan_tri/bo_ban_do', chua)).toBe('')
    // English: nhãn "Read DGN map" không khớp tiền tố tiếng Việt — vẫn không báo trùng
    expect(cauViecXong(xong('v1', { nhan: 'Read DGN map — set A', loai: 'doc_ban_do', trang: 'quan_tri' }), '/tien_do', '/quan_tri/bo_ban_do', chua)).toBe('')
    // nhãn giống Đọc bản đồ nhưng loại việc khác thì vẫn báo như thường
    expect(cauViecXong(xong('v1', { nhan: 'Đọc bản đồ', loai: 'ocr', trang: 'luong_ocr' }), '/tien_do', '/luong_ocr', chua)).toBe('Đọc bản đồ — xong')
  })

  it('việc đã báo rồi → không báo lần nữa', () => {
    expect(cauViecXong(xong('v1'), '/tien_do', '/luong_ocr', new Set(['v1']))).toBe('')
  })
})

describe('thông báo nổi khi việc kết thúc', () => {
  let noi: string[] = []

  beforeEach(() => {
    noi = []
    ganToast({ add: t => noi.push(t.title ?? '') })
    trangThai.nguCanh = null
    trangThai.khoiDong = null
  })

  it('mỗi việc chỉ báo một lần dù gọi nhiều lần; việc kết thúc lúc đang ở trang của nó thì về sau cũng không báo', () => {
    baoViecXong(xong('mot-lan'), '/tien_do', DS_TRANG)
    baoViecXong(xong('mot-lan'), '/tien_do', DS_TRANG)
    expect(noi).toEqual([`${B4} — xong`])
    baoViecXong(xong('tai-trang'), '/luong_ocr', DS_TRANG)
    baoViecXong(xong('tai-trang'), '/tien_do', DS_TRANG)
    expect(noi).toEqual([`${B4} — xong`])
  })
})

describe('tiêu đề thẻ khi việc chạy', () => {
  it('có % khi biết i / n, không thì chỉ dấu chờ; không chạy → tiêu đề gốc', () => {
    const tt = (dang_chay: boolean, i: number | null, n: number | null) => ({ dang_chay, tien_do: { i, n } }) as never
    expect(tieuDeKhiChay('Bá Nin', tt(true, 45, 100))).toBe('⏳ 45% · Bá Nin')
    expect(tieuDeKhiChay('Bá Nin', tt(true, null, null))).toBe('⏳ Bá Nin')
    expect(tieuDeKhiChay('Bá Nin', tt(false, 45, 100))).toBe('Bá Nin')
    expect(tieuDeKhiChay('Bá Nin', null)).toBe('Bá Nin')
  })
})
