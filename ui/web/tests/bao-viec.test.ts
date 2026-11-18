import { effectScope } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { baoViecXong, cauViecXong, duongDanCuaViec, tieuDeKhiChay } from '../src/api/bao-viec'
import { _datFetch } from '../src/api/client'
import { ganToast } from '../src/api/thong-bao'
import { trangThai, type Trang } from '../src/api/trang-thai'
import { hoiNgay, ketNoi, useViec, viec, type TrangThaiViec } from '../src/api/viec'

function tt(them: Partial<TrangThaiViec> = {}): TrangThaiViec {
  return {
    dang_chay: false, nhan: '', ma_viec: '', da_chay: '', ket_qua: null, so_viec_xong: 0, bat_dau_luc: '', ket_thuc_luc: '', loai: '',
    du_lieu: {}, tong_dong: 0, dau_vet: '', may_chu: 'aaaa1111', trang: '', ...them,
  }
}
function trang(ma: string, duong_dan: string): Trang {
  return { ma, tieu_de: ma, nhom: '', bieu_tuong: '', duong_dan, mac_dinh: duong_dan === '/', can_dia_ban: true, can_kho: true }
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
    expect(duongDanCuaViec(tt({ trang: 'quan_tri_kho' }), DS_TRANG)).toBe('')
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
    expect(cauViecXong(xong('v1', { nhan: 'Đẩy tiếp kết quả lên kho', trang: '' }), '/', '', chua)).toBe('Đẩy tiếp kết quả lên kho — xong')
  })

  it('việc còn chạy, chưa có kết quả, chưa có việc → không báo', () => {
    expect(cauViecXong(tt({ nhan: B4, ma_viec: 'v1', dang_chay: true }), '/tien_do', '/luong_ocr', chua)).toBe('')
    expect(cauViecXong(tt({ nhan: B4, ma_viec: 'v1' }), '/tien_do', '/luong_ocr', chua)).toBe('')
    expect(cauViecXong(tt(), '/tien_do', '', chua)).toBe('')
  })

  it('Đọc bản đồ đã có nhắc riêng (NhacDocBanDo) → không báo trùng', () => {
    expect(cauViecXong(xong('v1', { nhan: 'Đọc bản đồ', trang: 'ban_do' }), '/tien_do', '/ban_do', chua)).toBe('')
  })

  it('việc đã báo rồi → không báo lần nữa', () => {
    expect(cauViecXong(xong('v1'), '/tien_do', '/luong_ocr', new Set(['v1']))).toBe('')
  })
})

describe('thông báo nổi khi việc kết thúc', () => {
  let noi: string[] = []

  /** Máy chủ giả: mỗi lần hỏi trạng thái việc lấy phần tử kế của kịch bản (hết thì lặp phần tử cuối). */
  function mayChu(kichBan: TrangThaiViec[]) {
    let i = 0
    _datFetch(async () => new Response(JSON.stringify(kichBan[Math.min(i++, kichBan.length - 1)]),
      { status: 200, headers: { 'Content-Type': 'application/json' } }))
  }
  async function hoi(n: number) {
    for (let i = 0; i < n; i++) await hoiNgay()
  }

  beforeEach(() => {
    noi = []
    ganToast({ add: t => noi.push(t.title ?? '') })
    Object.assign(viec, { tt: null, loi: '' })
    Object.assign(ketNoi, { hong: 0, mat: false, viecNgat: '' })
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

  it('lần mở trang đầu tiên (việc đã xong từ trước) không báo; việc kết thúc lúc tab đang mở mới báo', async () => {
    const pham_vi = effectScope()
    try {
      mayChu([xong('cu'), xong('cu'), tt({ nhan: B4, ma_viec: 'moi', dang_chay: true, so_viec_xong: 1, trang: 'luong_ocr' }),
        xong('moi', { ket_qua: 'loi', so_viec_xong: 2 })])
      pham_vi.run(() => useViec(t => baoViecXong(t, '/tien_do', DS_TRANG)))
      await vi.waitFor(() => expect(viec.tt?.ma_viec).toBe('cu'))        // lần hỏi đầu của useViec: việc cũ đã xong từ trước
      await hoi(1)
      expect(noi).toEqual([])
      await hoi(1)
      expect(viec.tt?.dang_chay).toBe(true)
      expect(noi).toEqual([])
      await hoi(3)
      expect(noi).toEqual([`${B4} — có lỗi`])
    } finally {
      pham_vi.stop()
    }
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
