// In tờ bản đồ (28/11/2026): nút máy in trên bản đồ gọi moIn; duLieuIn lấy đúng thửa đang hiện + nền đang chọn; inTo dựng trang in đúng
// khổ giấy (@page), chữ dữ liệu được escape, gọi window.print rồi dọn sạch sau khi hộp in đóng.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { taoBanDo, type DuLieuTo } from '../src/components/chung/ban-do/ban-do-leaflet'
import { inTo, khoGiayMm } from '../src/components/chung/ban-do/in-to'

const vuong = (x: number, y: number) => [[[y, x], [y + 0.001, x], [y + 0.001, x + 0.001], [y, x + 0.001], [y, x]]]
const thua = (so: number, tt: string, chu: string, x: number) => ({ type: 'Feature', geometry: { type: 'Polygon', coordinates: vuong(x, 106.1) },
  properties: { so_thua: so, to: 5, chu, loai_dat: 'ONT', dien_tich: 100, trang_thai: tt, tdp: '', doi_ung: null, tam_lat: x + 0.0005, tam_lon: 106.1005 } })
const TO: DuLieuTo = { to: '5', dia_ban: 't/p', bo: { chinh: { ma: 'a', ten: 'Bộ A', mau: '#000' }, phu: null }, khung: [[21.27, 106.1], [21.28, 106.11]],
  tam: [21.275, 106.105], chinh: { type: 'FeatureCollection', features: [thua(1, 'Có chủ', '<b>An</b>', 21.27), thua(2, 'Chưa chủ', '', 21.272)] },
  phu: { type: 'FeatureCollection', features: [] }, mau_trang_thai: { 'Có chủ': '#4caf50', 'Chưa chủ': '#f44336' }, ds_to: ['5'] }

afterEach(() => { localStorage.clear(); document.body.innerHTML = ''; vi.restoreAllMocks() })

function dung(moIn = () => {}, xuDong = false) {
  localStorage.setItem('gtdd_ban_do', JSON.stringify({ nen: 'Không nền', an: ['Chưa chủ'], ten: true, xuDong }))
  const el = document.createElement('div')
  document.body.appendChild(el)
  const bd = taoBanDo(el, { chonThua: () => {}, doiTo: () => {}, full: () => {}, timChu: async () => ({ co_buoc_1: true, loi: '', tong: 0, ds: [] }),
    moThua: () => {}, moIn })
  return { el, bd }
}

describe('bản đồ: in tờ', () => {
  it('nút máy in gọi moIn; chưa có tờ thì duLieuIn null; có tờ thì chỉ thửa đang hiện, nhãn đã escape', () => {
    const moIn = vi.fn()
    const { el, bd } = dung(moIn)
    expect(bd.duLieuIn()).toBeNull()
    el.querySelector<HTMLElement>('a[title^="In tờ đang mở"]')!.click()
    expect(moIn).toHaveBeenCalledOnce()
    bd.datDuLieu(TO)
    const du = bd.duLieuIn()!
    expect(du.nen.ten).toBe('Không nền')
    expect(du.thua.map(t => t.f.properties.so_thua)).toEqual([1])          // "Chưa chủ" đang ẩn → không in
    expect(du.thua[0]!.dong.join('')).toContain('&lt;b&gt;An&lt;/b&gt;')
    bd.huy()
  })

  it('xứ đồng (#1079): đang bật trên màn hình thì bản in kèm nhãn + ranh; tắt thì duLieuIn không mang', async () => {
    const toXd: DuLieuTo = { ...TO, xu_dong: [
      { ten: 'Đồng <b>Cửa</b>', tam: [106.105, 21.275], ranh: [[106.101, 21.271], [106.109, 21.271], [106.109, 21.279]] },
      { ten: 'Đồng Chồng', tam: [106.105, 21.275], ranh: null },          // sát nhãn đầu → lọc khi in
    ] }
    const tat = dung()
    tat.bd.datDuLieu(toXd)
    expect(tat.bd.duLieuIn()!.xuDong).toEqual([])
    tat.bd.huy()
    document.body.innerHTML = ''
    const { bd } = dung(() => {}, true)
    bd.datDuLieu(toXd)
    const du = bd.duLieuIn()!
    expect(du.xuDong).toHaveLength(2)
    let nhanIn: string[] = []
    window.print = vi.fn(() => {
      nhanIn = [...document.querySelectorAll('#in-ban-do .nhan-xu-dong-in')].map(x => x.innerHTML)
      setTimeout(() => window.dispatchEvent(new Event('afterprint')), 0)
    })
    await inTo(du, { kho: 'A4', huong: 'doc', tieuDe: 'Tờ 5', phuDe: 'x' }, () => {})
    expect(nhanIn).toHaveLength(1)
    expect(nhanIn[0]).toContain('Đồng &lt;b&gt;Cửa&lt;/b&gt;')
    bd.huy()
  })

  it('khổ giấy ngang / dọc theo mm', () => {
    expect(khoGiayMm('A0', false)).toEqual([841, 1189])
    expect(khoGiayMm('A1', true)).toEqual([841, 594])
  })

  it('dựng trang in đúng khổ, gọi window.print, hộp in đóng thì dọn sạch', async () => {
    const { bd } = dung()
    bd.datDuLieu(TO)
    const du = bd.duLieuIn()!
    let trongLucIn = { trang: '', tieuDe: '', lop: false }
    window.print = vi.fn(() => {
      trongLucIn = { trang: document.getElementById('in-ban-do-trang')!.textContent!, lop: document.documentElement.classList.contains('dang-in-ban-do'),
        tieuDe: document.querySelector('#in-ban-do .in-tieu-de')!.innerHTML }
      setTimeout(() => window.dispatchEvent(new Event('afterprint')), 0)
    })
    await inTo(du, { kho: 'A3', huong: 'doc', tieuDe: 'Tờ <i>5</i>', phuDe: 'x' }, () => {})
    expect(window.print).toHaveBeenCalledOnce()
    expect(trongLucIn.trang).toContain('size: 297mm 420mm')
    expect(trongLucIn.lop).toBe(true)
    expect(trongLucIn.tieuDe).toBe('Tờ &lt;i&gt;5&lt;/i&gt;')
    expect(document.getElementById('in-ban-do')).toBeNull()
    expect(document.getElementById('in-ban-do-trang')).toBeNull()
    expect(document.documentElement.classList.contains('dang-in-ban-do')).toBe(false)
    bd.huy()
  })
})
