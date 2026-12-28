// Ba phần tách khỏi pages/nhap_don.vue 29/11/2026 (UX-5): lưới nhiều thửa (components/nhap_don/luoi-thua.ts), nhịp hỏi phiên đơn
// (hoi-phien-don.ts), khung xem PDF (xem-pdf.ts). Dựng trong một thành phần rỗng, máy chủ / đơn giả, dữ liệu giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import { defineComponent, h, nextTick, reactive, ref } from 'vue'
import { COT_THUA, KHOA_COT_THUA } from '../src/components/nhap_don/bo-cuc'
import { HOI_THUA_MS, SO_DONG_THEM_MAX } from '../src/components/nhap_don/don'
import { MUC_CHEN_DONG, MUC_XOA_DONG, useLuoiThua } from '../src/components/nhap_don/luoi-thua'
import { useHoiPhienDon } from '../src/components/nhap_don/hoi-phien-don'
import { useXemPdf } from '../src/components/nhap_don/xem-pdf'
import { chu } from '../src/ngon-ngu'

let w: VueWrapper | null = null
function dung<T>(fn: () => T): T {
  let kq: T
  w = mount(defineComponent({ setup() { kq = fn(); return () => h('div') } }))
  return kq!
}
afterEach(() => { w?.unmount(); w = null; vi.useRealTimers() })

const dong = (thua: string, to: string) => ({ thua, to, dia_chi: '', dien_tich: '', loai_dat: '', thoi_han: '', nguon_goc: '' })
function luoi(coBuoc1 = true) {
  const d = {
    f: reactive({ bang: [dong('5', '3'), dong('', '')] }),
    md: ref({ loai_dat: { nnN: [['ONT', 'Đất ở tại nông thôn']] }, goi_y_to: '' }),
    phanLoai: reactive({ co_buoc1: coBuoc1, loi: '' }),
    themDong: vi.fn(), chenDong: vi.fn(), xoaDong: vi.fn(), dienDiaChiDong: vi.fn(), sapBang: vi.fn(),
  }
  return { d, l: dung(() => useLuoiThua(d as never, ref(null))) }
}

describe('useLuoiThua', () => {
  beforeEach(() => localStorage.clear())
  it('cột theo thứ tự mặc định, tooltip có câu kéo cột; cột PL nói địa bàn chưa có Bước 1; Mục đích kể mã loại đất', () => {
    const { l } = luoi(false)
    expect(l.cotThua.value.map(c => c.khoa)).toEqual([...COT_THUA])
    expect(l.cotThua.value.every(c => c.goi_y.endsWith(' — kéo tiêu đề để đổi vị trí cột'))).toBe(true)
    expect(l.cotThua.value.find(c => c.khoa === 'pl')!.goi_y).toContain('Địa bàn chưa có kết quả Bước 1')
    expect(l.cotThua.value.find(c => c.khoa === 'loai_dat')!.goi_y).toContain('ONT (Đất ở tại nông thôn)')
  })
  it('bấm tiêu đề sắp: lần hai giảm dần; cột PL không sắp', () => {
    const { d, l } = luoi()
    l.sapTheo('to')
    l.sapTheo('to')
    l.sapTheo('pl')
    expect(d.sapBang.mock.calls).toEqual([['to', false], ['to', true]])
    expect(l.sapCot.value).toEqual({ khoa: 'to', giam: true })
  })
  it('kéo tiêu đề thả sau cột khác: đổi chỗ và nhớ; Thứ tự cột mặc định trả lại', () => {
    const { l } = luoi()
    l.batDauKeoCot('nguon_goc', { dataTransfer: null } as never)
    const o = { getBoundingClientRect: () => ({ left: 0, width: 100 }) }
    l.keoQuaCot('thua', { preventDefault() {}, currentTarget: o, clientX: 10 } as never)            // nửa trái → thả trước
    expect(l.thaCot.value).toEqual({ khoa: 'thua', sau: false })
    l.thaVaoCot()
    expect(l.thuTuCot.value[0]).toBe('nguon_goc')
    expect(JSON.parse(localStorage.getItem(KHOA_COT_THUA)!)[0]).toBe('nguon_goc')
    expect(l.keoCot.value).toBeNull()
    l.cotVeMacDinh()
    expect(l.thuTuCot.value).toEqual([...COT_THUA])
  })
  it('Ctrl + D chép ô phía trên và điền địa chỉ như khi gõ Thửa; ＋ Thêm dòng kẹp số dòng; menu ô STT chèn / xóa đúng dòng', () => {
    const { d, l } = luoi()
    const e = new KeyboardEvent('keydown', { key: 'd', ctrlKey: true, cancelable: true })
    l.phimO(e, 1, 'thua')
    expect(e.defaultPrevented).toBe(true)
    expect(d.f.bang[1]!.thua).toBe('5')
    expect(d.dienDiaChiDong).toHaveBeenCalledWith(d.f.bang[1])
    l.soThem.value = '9999'
    l.themNDong()
    expect(d.themDong).toHaveBeenCalledWith(SO_DONG_THEM_MAX)
    expect(l.soThem.value).toBe(String(SO_DONG_THEM_MAX))
    const m = l.mucDong(1)
    expect(m.map(x => x.label)).toEqual([chu(MUC_CHEN_DONG), chu(MUC_XOA_DONG)])
    m[0]!.onSelect()
    m[1]!.onSelect()
    expect(d.chenDong).toHaveBeenCalledWith(1)
    expect(d.xoaDong).toHaveBeenCalledWith(1)
  })
})

describe('useHoiPhienDon', () => {
  it('hỏi theo nhịp sau lượt trước; có tiêu điểm → hỏi ngay; gỡ trang thì thôi', async () => {
    vi.useFakeTimers()
    vi.spyOn(document, 'hasFocus').mockReturnValue(false)            // không có tiêu điểm → nhịp thưa
    const hoiPhien = vi.fn(() => Promise.resolve())
    const don = reactive({ id: '1', rev: 0, tt: null })
    dung(() => useHoiPhienDon({ don, hoiPhien } as never))
    await vi.advanceTimersByTimeAsync(HOI_THUA_MS)
    expect(hoiPhien).toHaveBeenCalledTimes(1)
    window.dispatchEvent(new Event('focus'))
    await vi.advanceTimersByTimeAsync(0)
    expect(hoiPhien).toHaveBeenCalledTimes(2)
    w!.unmount(); w = null
    await vi.advanceTimersByTimeAsync(HOI_THUA_MS * 3)
    expect(hoiPhien).toHaveBeenCalledTimes(2)
    vi.restoreAllMocks()
  })
})

describe('useXemPdf', () => {
  it('mở PDF thành URL blob, mở cái khác thì thu URL cũ; lời mở về muộn bị bỏ; đóng thu URL', async () => {
    let so = 0
    const tao = vi.spyOn(URL, 'createObjectURL').mockImplementation(() => `blob:${++so}`)
    const thu = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
    const x = dung(() => useXemPdf(ref(null)))
    await x.hienPdf({ tieu_de: 'A — PDF đơn', lay: () => Promise.resolve(new Blob(['a'])) })
    expect(x.xemPdf.value).toEqual({ tieu_de: 'A — PDF đơn', url: 'blob:1' })
    let xong!: (b: Blob) => void
    const cham = x.hienPdf({ tieu_de: 'B', lay: () => new Promise<Blob>(r => { xong = r }) })
    expect(thu).toHaveBeenCalledWith('blob:1')
    x.dongPdf()                                            // đóng trước khi lời mở B về
    xong(new Blob(['b']))
    await cham
    expect(x.xemPdf.value).toBeNull()
    expect(thu).toHaveBeenCalledWith('blob:2')
    await nextTick()
    tao.mockRestore()
    thu.mockRestore()
  })
})
