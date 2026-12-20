// Option "Hiện xứ đồng" của trang Bản đồ (12/12/2026): ô chọn trong bảng cài đặt (mặc định tắt, lưu như các cờ khác,
// phím X), lớp Leaflet riêng không tương tác — nhãn divIcon tại tâm mỗi xứ đồng, ranh vùng vẽ mờ nếu có đa giác.
// Dữ liệu giả (tờ có xu_dong từ mot_to; ranh null = nhãn tính từ tên trong thửa, ranh có = tờ đã xuất lại).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { locNhanXuDong, moTa, taoBanDo, xuDongCuaThua, type DuLieuTo } from '../src/components/chung/ban-do/ban-do-leaflet'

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

  function dung(xuDongLuu?: boolean, tv = false) {
    if (xuDongLuu !== undefined) localStorage.setItem('gtdd_ban_do', JSON.stringify({ nen: 'Không nền', xuDong: xuDongLuu }))
    const el = document.createElement('div')
    Object.defineProperty(el, 'clientWidth', { value: 800 })
    Object.defineProperty(el, 'clientHeight', { value: 600 })
    document.body.appendChild(el)
    const bd = taoBanDo(el, { chonThua: () => {}, doiTo: () => {}, full: () => {}, timChu: async () => ({ co_buoc_1: true, loi: '', tong: 0, ds: [] }), moThua: () => {}, moIn: () => {} }, { tv })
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

  // Tờ rộng / nhìn xa (#1079): nhãn chồng nhau chỉ giữ nhãn đầu, ranh vẫn vẽ đủ; TV chữ 22 px nên lọc chặt hơn trang thường
  it('nhãn chồng nhau bị lọc, ranh vẫn vẽ; TV lọc theo cỡ chữ lớn', async () => {
    const gan: NonNullable<DuLieuTo['xu_dong']> = [
      { ten: 'xứ đồng Năm Sống', tam: [LON, LAT], ranh: [[LON - 0.004, LAT - 0.004], [LON + 0.004, LAT - 0.004], [LON + 0.004, LAT + 0.004]] },
      { ten: 'Đồng Cửa', tam: [LON + 0.005, LAT], ranh: [[LON, LAT], [LON + 0.004, LAT], [LON + 0.004, LAT + 0.004]] },
    ]
    const thuong = dung(true)
    thuong.bd.datDuLieu(toGia(gan))
    await new Promise(r => setTimeout(r, 600))          // fitBounds xong (zoomend vẽ lại nhãn theo khung tờ)
    expect(nhanXuDong(thuong.el)).toEqual(['xứ đồng Năm Sống', 'Đồng Cửa'])   // cách ~130 px ở khung tờ: đủ chỗ ở chữ 12
    thuong.bd.huy()
    document.body.innerHTML = ''
    const tv = dung(undefined, true)
    tv.bd.datDuLieu(toGia(gan))
    await new Promise(r => setTimeout(r, 600))
    expect(nhanXuDong(tv.el)).toEqual(['xứ đồng Năm Sống'])                    // chữ TV 22 px: hai nhãn chồng, giữ nhãn đầu
    expect(tv.el.querySelectorAll('.leaflet-pane path').length).toBe(3)        // 1 thửa + 2 ranh (ranh không bị lọc theo nhãn)
    tv.bd.huy()
  })
})

describe('locNhanXuDong (#1079)', () => {
  it('giữ nhãn đầu, bỏ nhãn chồng hộp đã giữ / hộp cho trước; tách đủ xa thì giữ hết', () => {
    const ds = [
      { ten: 'Đồng Cửa', x: 100, y: 100 },
      { ten: 'Đồng Thóc', x: 110, y: 105 },     // chồng nhãn đầu
      { ten: 'Đồng Mương', x: 100, y: 140 },    // dưới đủ xa (cao hộp 18)
      { ten: 'Đồng Xa', x: 400, y: 100 },
    ]
    expect(locNhanXuDong(ds).map(e => e.ten)).toEqual(['Đồng Cửa', 'Đồng Mương', 'Đồng Xa'])
    expect(locNhanXuDong(ds, 12, [{ x: 400, y: 100, w: 60, h: 18 }]).map(e => e.ten)).toEqual(['Đồng Cửa', 'Đồng Mương'])
    // chữ TV 22 px: hộp rộng hơn — nhãn cách 120 px ngang đủ ở chữ 12, chồng ở chữ 22
    const ngang = [{ ten: 'xứ đồng Năm Sống', x: 0, y: 0 }, { ten: 'Đồng Cửa', x: 120, y: 0 }]
    expect(locNhanXuDong(ngang, 12)).toHaveLength(2)
    expect(locNhanXuDong(ngang, 22).map(e => e.ten)).toEqual(['xứ đồng Năm Sống'])
  })
})

// Xứ đồng trong tooltip / thẻ thửa (12/12/2026): thửa hiện tên xứ đồng của nó (cùng tên với nhãn đang vẽ);
// không có thì không hiện dòng. Khớp ranh trước (tờ đã xuất lại), rồi khớp tên trong thửa (tờ cũ).
describe('xứ đồng của thửa (xuDongCuaThua / moTa)', () => {
  const BO = { chinh: { ma: 'a', ten: 'Bộ A', mau: '#000000' }, phu: null }
  const thua = (them: Record<string, unknown> = {}) => ({
    to: '1', so_thua: 1, chu: 'Chủ', loai_dat: 'ODT', dien_tich: 100, trang_thai: 'Có chủ',
    tam_lat: LAT + 0.01, tam_lon: LON + 0.01, ...them,   // ngoài ranh 'Đồng Cửa' (±0.004) — chỉ khớp theo tên
  })

  it('tâm thửa trong ranh thì lấy tên vùng đó (nguồn A)', () => {
    expect(xuDongCuaThua({ ...thua(), tam_lat: LAT, tam_lon: LON }, XU_DONG)).toBe('Đồng Cửa')
  })

  it('ranh thắng tên: trong ranh vùng này nhưng ghi_chu tên vùng khác', () => {
    expect(xuDongCuaThua({ ...thua({ ghi_chu: 'xứ đồng Năm Sống' }), tam_lat: LAT, tam_lon: LON }, XU_DONG)).toBe('Đồng Cửa')
  })

  it('khớp tên trong thửa: ghi_chu tách ";" / chu_ban_do / dia_chi, chuẩn hóa tiền tố + hoa thường', () => {
    expect(xuDongCuaThua(thua({ ghi_chu: 'ghi khác; xứ đồng Năm Sống' }), XU_DONG)).toBe('xứ đồng Năm Sống')
    expect(xuDongCuaThua(thua({ chu_ban_do: 'ĐỒNG NĂM SỐNG' }), XU_DONG)).toBe('xứ đồng Năm Sống')
    expect(xuDongCuaThua(thua({ dia_chi: 'Đồng Cửa' }), XU_DONG)).toBe('Đồng Cửa')
    expect(xuDongCuaThua(thua({ ghi_chu: 'Xứ đồng  Năm   Sống' }), XU_DONG)).toBe('xứ đồng Năm Sống')
  })

  it('tên người không khớp: chủ / địa chỉ mở đầu bằng họ không phải tên xứ đồng', () => {
    expect(xuDongCuaThua(thua({ chu_ban_do: 'Nguyễn Văn Tam' }), XU_DONG)).toBe('')
    expect(xuDongCuaThua(thua({ ghi_chu: 'Nguyễn Văn Tam' }), XU_DONG)).toBe('')
    expect(xuDongCuaThua(thua({ chu: 'Nguyễn Văn Tam' }), XU_DONG)).toBe('')   // chu (chủ) không dùng để khớp
  })

  it('không khớp thì rỗng; danh sách rỗng thì rỗng', () => {
    expect(xuDongCuaThua(thua({ ghi_chu: 'Đồng Không Có' }), XU_DONG)).toBe('')
    expect(xuDongCuaThua(thua({ ghi_chu: 'xứ đồng Năm Sống' }), [])).toBe('')
    expect(xuDongCuaThua(thua(), undefined as unknown as NonNullable<DuLieuTo['xu_dong']>)).toBe('')
  })

  it('moTa hiện dòng Xứ đồng khi có, không hiện khi không có; tên esc như dữ liệu khác', () => {
    const p = { so_thua: 5, to: 81, chu: 'Chủ', loai_dat: 'ODT', dien_tich: 100, trang_thai: 'Có chủ', tdp: '', doi_ung: null }
    expect(moTa(p, '', BO, 'Đồng Cửa')).toContain('<br>Xứ đồng: Đồng Cửa')
    expect(moTa(p, '', BO)).not.toContain('Xứ đồng')
    expect(moTa(p, '', BO, '')).not.toContain('Xứ đồng')
    expect(moTa(p, '', BO, '<img onerror=x>')).toContain('Xứ đồng: &lt;img onerror=x&gt;')
    expect(moTa(p, '', BO, '<img onerror=x>')).not.toContain('<img')
  })
})
