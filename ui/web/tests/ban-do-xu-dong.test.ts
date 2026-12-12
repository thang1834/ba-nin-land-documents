// Option "Hiện xứ đồng" của trang Bản đồ (12/12/2026): ô chọn trong bảng cài đặt (mặc định tắt, lưu như các cờ khác,
// phím X), lớp Leaflet riêng không tương tác — nhãn divIcon tại tâm mỗi xứ đồng, ranh vùng vẽ mờ nếu có đa giác.
// Dữ liệu giả (tờ có xu_dong từ mot_to; ranh null = nhãn tính từ tên trong thửa, ranh có = tờ đã xuất lại).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { taoBanDo, type DuLieuTo } from '../src/components/chung/ban-do/ban-do-leaflet'

// ---- tờ giả: một thửa vuông, tâm (21.27, 106.1); xứ đồng: một có ranh, một chỉ có tên
const LAT = 21.27, LON = 106.1
function toGia(xuDong?: DuLieuTo['xu_dong']): DuLieuTo {
  return {
    to: '1', dia_ban: 't/p', bo: { chinh: { ma: 'a', ten: 'Bộ A', mau: '#000000' }, phu: null },
    khung: [[LAT - 0.01, LON - 0.01], [LAT + 0.01, LON + 0.01]], tam: [LAT, LON],
    chinh: { type: 'FeatureCollection', features: [{ type: 'Feature', geometry: { type: 'Polygon', coordinates: [[
      [LON - 0.005, LAT - 0.005], [LON + 0.005, LAT - 0.005], [LON + 0.005, LAT + 0.005], [LON - 0.005, LAT + 0.005],
      [LON - 0.005, LAT - 0.005]]] }, properties: {
      to: '1', so_thua: 1, ma_to_thua: '1_1', trang_thai: 'Có chủ', mau: '#00c853', chu: 'Chủ', tam_lat: LAT, tam_lon: LON, da_cap_nhat: false,
    } }] },
    phu: { type: 'FeatureCollection', features: [] },
    xu_dong: xuDong,
    mau_trang_thai: { 'Có chủ': '#00c853' }, ds_to: ['1'],
  }
}
const XU_DONG: NonNullable<DuLieuTo['xu_dong']> = [
  { ten: 'Đồng Cửa', tam: [LON, LAT], ranh: [[LON - 0.004, LAT - 0.004], [LON + 0.004, LAT - 0.004], [LON + 0.004, LAT + 0.004], [LON - 0.004, LAT + 0.004]] },
  { ten: 'xứ đồng Năm Sống', tam: [LON + 0.002, LAT + 0.002], ranh: null },
]

describe('hiện xứ đồng (ban-do-leaflet)', () => {
  const getContext = HTMLCanvasElement.prototype.getContext
  beforeEach(() => {
    localStorage.setItem('gtdd_ban_do', JSON.stringify({ nen: 'Không nền' }))      // không tải ảnh nền
    vi.stubGlobal('Path2D', class { moveTo() {} lineTo() {} closePath() {} })
    HTMLCanvasElement.prototype.getContext = (() => new Proxy({} as Record<string | symbol, unknown>, {
      get: (t, k) => (k in t ? t[k] : () => {}),
      set: (t, k, v) => { t[k] = v; return true },
    })) as unknown as typeof getContext
  })
  afterEach(() => {
    HTMLCanvasElement.prototype.getContext = getContext
    vi.unstubAllGlobals()
    localStorage.clear()
    document.body.innerHTML = ''
  })

  function dung(xuDongLuu?: boolean) {
    if (xuDongLuu !== undefined) localStorage.setItem('gtdd_ban_do', JSON.stringify({ nen: 'Không nền', xuDong: xuDongLuu }))
    const el = document.createElement('div')
    Object.defineProperty(el, 'clientWidth', { value: 800 })
    Object.defineProperty(el, 'clientHeight', { value: 600 })
    document.body.appendChild(el)
    const bd = taoBanDo(el, { chonThua: () => {}, doiTo: () => {}, full: () => {}, timChu: async () => ({ co_buoc_1: true, loi: '', tong: 0, ds: [] }), moThua: () => {}, moIn: () => {} })
    return { el, bd }
  }
  const nhanXuDong = (el: HTMLElement) => [...el.querySelectorAll('.nhan-xu-dong')].map(n => n.textContent)

  it('mặc định tắt; bật ô chọn thì hiện nhãn + ranh, tắt thì ẩn', () => {
    const { el, bd } = dung()
    bd.datDuLieu(toGia(XU_DONG))
    expect(nhanXuDong(el)).toEqual([])
    const cb = el.querySelector<HTMLInputElement>('.bdk-xudong')!
    expect(cb).not.toBeNull()
    expect(cb.checked).toBe(false)
    cb.checked = true; cb.dispatchEvent(new Event('change'))
    expect(nhanXuDong(el)).toEqual(['Đồng Cửa', 'xứ đồng Năm Sống'])
    expect(el.querySelectorAll('.leaflet-pane path').length).toBe(2)   // 1 thửa (pane bộ chính) + 1 ranh xứ đồng (pane phủ)
    cb.checked = false; cb.dispatchEvent(new Event('change'))
    expect(nhanXuDong(el)).toEqual([])
    expect(el.querySelectorAll('.leaflet-pane path').length).toBe(1)
    bd.huy()
  })

  it('lựa chọn đã lưu được giữ (mở trang đã bật sẵn thì hiện ngay)', () => {
    const { el, bd } = dung(true)
    bd.datDuLieu(toGia(XU_DONG))
    expect(el.querySelector<HTMLInputElement>('.bdk-xudong')!.checked).toBe(true)
    expect(nhanXuDong(el)).toEqual(['Đồng Cửa', 'xứ đồng Năm Sống'])
    bd.huy()
  })

  it('tờ cũ không có xu_dong: không vỡ, không nhãn', () => {
    const { el, bd } = dung(true)
    bd.datDuLieu(toGia(undefined))
    expect(nhanXuDong(el)).toEqual([])
    bd.huy()
  })
})
