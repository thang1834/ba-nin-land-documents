import { beforeEach, describe, expect, it } from 'vitest'
import { _datFetch } from '../src/api/client'
import { trangThai } from '../src/api/trang-thai'
import { hoiNgay, ketNoi, NHIP_BAO_MAT, viec, viecBiNgat, type TrangThaiViec } from '../src/api/viec'

function tt(them: Partial<TrangThaiViec> = {}): TrangThaiViec {
  return {
    dang_chay: false, nhan: '', ma_viec: '', da_chay: '', ket_qua: null, so_viec_xong: 0, bat_dau_luc: '', ket_thuc_luc: '', loai: '',
    du_lieu: {}, tong_dong: 0, dau_vet: '', may_chu: 'aaaa1111', ...them,
  }
}

const CHAY = tt({ dang_chay: true, nhan: 'Bước 4 — OCR hồ sơ', ma_viec: '2026-11-12T08:00:00' })

/** Máy chủ giả: mỗi lần hỏi lấy phần tử kế của kịch bản — 'tat' = không tới được máy chủ, số = mã HTTP lỗi, còn lại = trạng thái. */
function mayChu(kichBan: ('tat' | number | TrangThaiViec)[]) {
  let i = 0
  _datFetch(async () => {
    const k = kichBan[Math.min(i++, kichBan.length - 1)]!
    if (k === 'tat') throw new TypeError('Failed to fetch')
    if (typeof k === 'number') return new Response(JSON.stringify({ loi: 'lỗi chương trình', ma: 'loi_chuong_trinh' }), { status: k })
    return new Response(JSON.stringify(k), { status: 200, headers: { 'Content-Type': 'application/json' } })
  })
}

async function hoi(n: number) {
  for (let i = 0; i < n; i++) await hoiNgay()
}

describe('mất kết nối với máy chủ', () => {
  beforeEach(() => {
    Object.assign(viec, { tt: null, loi: '' })
    Object.assign(ketNoi, { hong: 0, mat: false, viecNgat: '' })
    trangThai.nguCanh = null
    trangThai.khoiDong = null
  })

  it(`chưa đủ ${NHIP_BAO_MAT} nhịp hỏng liên tiếp thì chưa báo; đủ thì báo, trạng thái việc giữ nguyên bản cuối`, async () => {
    mayChu([CHAY, 'tat'])
    await hoi(1)
    expect(viec.tt?.dang_chay).toBe(true)
    await hoi(NHIP_BAO_MAT - 1)
    expect(ketNoi).toMatchObject({ hong: NHIP_BAO_MAT - 1, mat: false })
    expect(viec.loi).toContain('Không kết nối được máy chủ')
    await hoi(1)
    expect(ketNoi).toMatchObject({ hong: NHIP_BAO_MAT, mat: true })
    expect(viec.tt).toMatchObject({ dang_chay: true, nhan: 'Bước 4 — OCR hồ sơ' })
    await hoi(4)
    expect(ketNoi.mat).toBe(true)
  })

  it('một nhịp hỏi được xen giữa thì đếm lại từ đầu', async () => {
    mayChu(['tat', 'tat', tt(), 'tat', 'tat'])
    await hoi(5)
    expect(ketNoi).toMatchObject({ hong: 2, mat: false })
  })

  it('máy chủ trả lời bằng lỗi (5xx) không tính là mất kết nối', async () => {
    mayChu([500])
    await hoi(NHIP_BAO_MAT + 2)
    expect(ketNoi).toMatchObject({ hong: 0, mat: false })
    expect(viec.loi).toBe('lỗi chương trình')
  })

  it('nối lại, việc vẫn chạy trên cùng tiến trình máy chủ: dải tự mất, không báo ngắt', async () => {
    mayChu([CHAY, 'tat', 'tat', 'tat', { ...CHAY, tong_dong: 9 }])
    await hoi(4)
    expect(ketNoi.mat).toBe(true)
    await hoi(1)
    expect(ketNoi).toMatchObject({ hong: 0, mat: false, viecNgat: '' })
    expect(viec.loi).toBe('')
    expect(viec.tt?.tong_dong).toBe(9)
  })

  it('nối lại sau khi máy chủ khởi động lại, việc đang chạy không còn: báo một lần việc đã bị ngắt', async () => {
    const moi = tt({ may_chu: 'bbbb2222' })
    mayChu([CHAY, 'tat', 'tat', 'tat', moi, moi])
    await hoi(5)
    expect(ketNoi).toMatchObject({ mat: false, viecNgat: 'Bước 4 — OCR hồ sơ' })
    expect(viec.tt?.dang_chay).toBe(false)
    ketNoi.viecNgat = ''                          // người dùng đóng dải
    await hoi(3)
    expect(ketNoi.viecNgat).toBe('')              // không báo lại
  })

  it('máy chủ khởi động lại nhanh hơn một nhịp hỏi (chưa kịp hiện dải mất kết nối) vẫn báo việc bị ngắt', async () => {
    mayChu([CHAY, tt({ may_chu: 'bbbb2222' })])
    await hoi(2)
    expect(ketNoi).toMatchObject({ mat: false, viecNgat: 'Bước 4 — OCR hồ sơ' })
  })

  it('viecBiNgat: chỉ khi trước đó đang chạy và tiến trình máy chủ đã đổi', () => {
    expect(viecBiNgat(null, tt())).toBe(false)                                                   // lần hỏi đầu của tab
    expect(viecBiNgat(tt(), tt({ may_chu: 'bbbb2222' }))).toBe(false)                            // đang rảnh thì khởi động lại: không có gì bị ngắt
    expect(viecBiNgat(CHAY, tt({ ma_viec: CHAY.ma_viec, ket_qua: 'xong', so_viec_xong: 1 }))).toBe(false)   // xong bình thường
    expect(viecBiNgat(CHAY, tt({ ma_viec: CHAY.ma_viec, ket_qua: 'loi', so_viec_xong: 1 }))).toBe(false)    // việc tự lỗi: trang báo lỗi của việc
    expect(viecBiNgat(CHAY, tt({ may_chu: 'bbbb2222' }))).toBe(true)
    expect(viecBiNgat(CHAY, tt({ may_chu: 'bbbb2222', dang_chay: true, nhan: 'Bước 5', ma_viec: 'khac' }))).toBe(true)   // tab khác đã chạy việc mới
    expect(viecBiNgat({ ...CHAY, may_chu: undefined }, tt({ may_chu: 'bbbb2222' }))).toBe(false) // máy chủ bản cũ chưa có dấu: không đoán
  })
})
