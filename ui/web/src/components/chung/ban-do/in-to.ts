// In tờ bản đồ đang mở (28/11/2026): dựng một bản đồ Leaflet RIÊNG đúng cỡ khổ giấy (ngoài màn hình), nền đang chọn (vệ tinh Google…),
// thửa + nhãn như trên trang, tiêu đề tờ, thước tỷ lệ, mũi tên Bắc; chờ ảnh nền tải xong rồi gọi lệnh in của trình duyệt (in giấy hoặc
// "Lưu thành PDF" để mang đi in khổ lớn). Ảnh nền là <img> nên in thẳng được, không cần CORS.
// Nét ảnh: khung bản đồ dựng to gấp HE_SO lần rồi thu nhỏ bằng CSS (ảnh nền ~190 dpi thay vì 96 dpi) — trần TRAN_PX điểm ảnh để khổ A0
// không xin quá ~600 ô ảnh.
import L from 'leaflet'
import { TRE_GIAI_MA_ANH_MS } from '../../../thoi-gian'
/* eslint-disable @typescript-eslint/no-explicit-any -- kiểu GeoJSON / tùy chọn lớp ảnh của Leaflet thiếu trường (như ban-do-leaflet.ts) */
import {
  BONG_CHU_NHAN, CAO_DONG_NHAN_THUA, CO_CHU_NHAN_THUA, CO_CHU_XU_DONG, DO_VIEN_RANH_XU_DONG,
  DO_VIEN_THUA, DUT_RANH_XU_DONG, esc, locNhanXuDong, O_NHAN_THUA, O_NHAN_XU_DONG, Z_TOI_DA,
  type DuLieuTo, type XuDong,
} from './ban-do-leaflet'
import { chu, dinhDangSo, type KhoaChu } from '../../../ngon-ngu'
import { MAU_DEN, MAU_RANH_XU_DONG, MAU_TRANG } from '../../../mau-du-lieu'

export const KHO_GIAY = { A0: [841, 1189], A1: [594, 841], A2: [420, 594], A3: [297, 420], A4: [210, 297] } as const
export type KhoGiay = keyof typeof KHO_GIAY
export type HuongGiay = 'tu_dong' | 'ngang' | 'doc'

/** Bản đồ trang đưa sang: tờ đang mở, nền đang chọn, thửa đang hiện kèm kiểu vẽ + dòng nhãn (đã esc);
 *  xuDong: nhãn xứ đồng khi đang bật trên màn hình (#1079 — trước đây bản in thiếu hẳn), rỗng khi tắt. */
export interface DuLieuIn {
  d: DuLieuTo
  nen: { ten: string; khoa?: KhoaChu; url: string; native: number; gui_goc?: boolean }
  veTinh: boolean
  thua: { f: any; kieu: L.PathOptions; dong: string[] }[]
  xuDong?: XuDong[]
}
export interface TuyChonIn { kho: KhoGiay; huong: HuongGiay; tieuDe: string; phuDe: string }

const LE_MM = 8                 // lề giấy
const DAU_MM = 16               // dải tiêu đề trên bản đồ
const PX_MM = 96 / 25.4         // px CSS mỗi mm giấy
const HE_SO = 2
const TRAN_PX = 40e6
const CHO_ANH_MS = 180_000      // ảnh nền chưa về hết sau ngần này thì in luôn (ô thiếu để trống)
const ID = 'in-ban-do'
const LE_KHUNG_IN = 12          // lề khung bản đồ in (px ở hệ số 1, nhân k khi dựng)
const LE_RENDERER_IN = 0.2      // lề renderer SVG của Leaflet khi in

/** 1, 2, 5 × 10ⁿ gần nhất không vượt x. */
function soDep(x: number): number {
  const m = 10 ** Math.floor(Math.log10(x)), r = x / m
  return (r >= 5 ? 5 : r >= 2 ? 2 : 1) * m
}

export function khoGiayMm(kho: KhoGiay, ngang: boolean): [number, number] {
  const [a, b] = KHO_GIAY[kho]
  return ngang ? [b, a] : [a, b]
}

/** Dựng trang in, chờ ảnh nền, gọi window.print(); dọn sau khi hộp in đóng. tienDo: câu tiến độ cho hộp chọn khổ giấy. */
export async function inTo(du: DuLieuIn, tc: TuyChonIn, tienDo: (cau: string) => void): Promise<void> {
  document.getElementById(ID)?.remove()
  const khung = du.d.khung ? L.latLngBounds(du.d.khung) : L.geoJSON(du.d.chinh as any).getBounds()
  const rongM = khung.getSouthWest().distanceTo(khung.getSouthEast()), caoM = khung.getSouthWest().distanceTo(khung.getNorthWest())
  const ngang = tc.huong === 'ngang' || (tc.huong === 'tu_dong' && rongM >= caoM)
  const [W, H] = khoGiayMm(tc.kho, ngang)
  const mw = W - 2 * LE_MM, mh = H - 2 * LE_MM - DAU_MM
  const pxW = mw * PX_MM, pxH = mh * PX_MM
  const k = Math.max(1, Math.min(HE_SO, Math.sqrt(TRAN_PX / (pxW * pxH))))

  const goc = document.createElement('div')
  goc.id = ID
  goc.style.cssText = `width:${W}mm;height:${H - 1}mm;padding:${LE_MM}mm`
  goc.innerHTML = `<div class="in-dau" style="height:${DAU_MM}mm"><div class="in-tieu-de">${esc(tc.tieuDe)}</div>`
    + `<div class="in-phu-de">${esc(tc.phuDe)}</div></div>`
    + `<div class="in-khung" style="width:${mw}mm;height:${mh}mm"><div class="in-ve" style="width:${pxW * k}px;height:${pxH * k}px;`
    + `transform:scale(${1 / k})"></div></div>`
  document.body.appendChild(goc)
  const trang = document.createElement('style')
  trang.id = ID + '-trang'
  trang.textContent = `@page { size: ${W}mm ${H}mm; margin: 0 }`
  document.head.appendChild(trang)

  const ve = goc.querySelector<HTMLElement>('.in-ve')!
  const map = L.map(ve, { zoomControl: false, attributionControl: false, zoomSnap: 0, fadeAnimation: false, zoomAnimation: false,
    markerZoomAnimation: false, inertia: false, maxZoom: Z_TOI_DA, renderer: L.svg({ padding: LE_RENDERER_IN }) })
  map.fitBounds(khung, { padding: [LE_KHUNG_IN * k, LE_KHUNG_IN * k] })

  let xong = 0, tong = 0
  const choNen = new Promise<void>(res => {
    if (!du.nen.url) { res(); return }
    const nen = L.tileLayer(du.nen.url, { maxZoom: Z_TOI_DA, maxNativeZoom: du.nen.native,
      referrerPolicy: du.nen.gui_goc ? 'strict-origin-when-cross-origin' : false } as any)
    const bao = () => tienDo(chu('chung.dang_tai_anh_nen', { xong, tong }))
    nen.on('tileloadstart', () => { tong++; bao() })
    nen.on('tileload tileerror', () => { xong++; bao() })
    nen.on('load', () => res())
    window.setTimeout(res, CHO_ANH_MS)
    nen.addTo(map)
  })

  const nhan = L.layerGroup().addTo(map)
  const mauChu = du.veTinh ? MAU_TRANG : MAU_DEN, bong = du.veTinh ? MAU_DEN : MAU_TRANG
  for (const t of du.thua) {
    const s = { ...t.kieu, weight: (t.kieu.weight ?? DO_VIEN_THUA) * k, interactive: false }
    L.geoJSON(t.f, { style: () => s, interactive: false } as any).addTo(map)
    if (!t.dong.length) continue
    const p = t.f.properties
    L.marker([p.tam_lat, p.tam_lon], { interactive: false, keyboard: false, icon: L.divIcon({
      className: 'nhan-thua-in', iconSize: [O_NHAN_THUA[0] * 2 * k, O_NHAN_THUA[1] * k], iconAnchor: [O_NHAN_THUA[0] * k, CAO_DONG_NHAN_THUA * k * t.dong.length],
      html: `<div style="font-size:${CO_CHU_NHAN_THUA * k}px;color:${mauChu};text-shadow:0 0 ${BONG_CHU_NHAN * k}px ${bong}">${t.dong.join('<br>')}</div>`,
    }) }).addTo(nhan)
  }
  // nhãn + ranh xứ đồng như trên màn hình khi đang bật (#1079); tờ rộng in khổ nhỏ thì lọc nhãn chồng theo px bản in
  for (const e of du.xuDong || []) {
    if (e.ranh && e.ranh.length >= 3) {
      L.polygon(e.ranh.map(p => [p[1], p[0]] as [number, number]),
        { interactive: false, color: MAU_RANH_XU_DONG, weight: DO_VIEN_RANH_XU_DONG * k, dashArray: `${DUT_RANH_XU_DONG[0] * k} ${DUT_RANH_XU_DONG[1] * k}`, fill: false }).addTo(nhan)
    }
  }
  const diemXd = (du.xuDong || []).map(e => {
    const p = map.latLngToContainerPoint([e.tam[1], e.tam[0]])
    return { e, ten: e.ten, x: p.x, y: p.y }
  })
  for (const { e } of locNhanXuDong(diemXd, CO_CHU_XU_DONG * k)) {
    L.marker([e.tam[1], e.tam[0]], { interactive: false, keyboard: false, icon: L.divIcon({
      className: 'nhan-xu-dong-in', iconSize: [O_NHAN_XU_DONG[0] * 2 * k, O_NHAN_XU_DONG[1] * k], iconAnchor: [O_NHAN_XU_DONG[0] * k, O_NHAN_XU_DONG[1] / 2 * k],
      html: `<div style="font-size:${CO_CHU_XU_DONG * k}px;color:${mauChu};text-shadow:0 0 ${BONG_CHU_NHAN * k}px ${bong}">${esc(e.ten)}</div>`,
    }) }).addTo(nhan)
  }

  // tỷ lệ: mét mỗi mm giấy ở giữa khung (Mercator lệch không đáng kể trong một tờ)
  const giua = map.getSize().divideBy(2)
  const mPx = map.containerPointToLatLng(giua).distanceTo(map.containerPointToLatLng(giua.add([100, 0]))) / 100
  const mMm = mPx * k * PX_MM
  const dai = soDep(mMm * 40)
  const kh = goc.querySelector<HTMLElement>('.in-khung')!
  // Dựng bằng DOM API + textContent (không insertAdjacentHTML): mọi giá trị đều là số tính tại chỗ.
  const thuoc = document.createElement('div')
  thuoc.className = 'in-thuoc'
  const vach = document.createElement('div')
  vach.className = 'vach'
  vach.style.width = `${dai / mMm}mm`
  const nhanThuoc = document.createElement('span')
  nhanThuoc.textContent = `${dai >= 1000 ? dai / 1000 + ' km' : dai + ' m'} · ${chu('bdo.in_ty_le', { n: dinhDangSo(Math.round(mMm * 1000)) })}`
  thuoc.append(vach, nhanThuoc)
  const bac = document.createElement('div')
  bac.className = 'in-bac'
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  svg.setAttribute('viewBox', '0 0 24 36')
  const mui = document.createElementNS('http://www.w3.org/2000/svg', 'path')
  mui.setAttribute('d', 'M12 2 L20 26 L12 21 L4 26 Z')
  mui.setAttribute('fill', MAU_DEN)
  mui.setAttribute('stroke', MAU_TRANG)
  mui.setAttribute('stroke-width', '1.2')
  const chuB = document.createElementNS('http://www.w3.org/2000/svg', 'text')
  chuB.setAttribute('x', '12')
  chuB.setAttribute('y', '35')
  chuB.setAttribute('text-anchor', 'middle')
  chuB.setAttribute('font-size', '9')
  chuB.setAttribute('font-weight', '700')
  chuB.setAttribute('fill', MAU_DEN)
  chuB.textContent = chu('bdo.chu_bac')
  svg.append(mui, chuB)
  bac.append(svg)
  kh.append(thuoc, bac)

  try {
    await choNen
    await new Promise(r => window.setTimeout(r, TRE_GIAI_MA_ANH_MS))          // ảnh vừa về kịp giải mã
    tienDo(chu('chung.dang_mo_hop_in'))
    await new Promise<void>(res => {
      const don = () => { window.removeEventListener('afterprint', don); res() }
      window.addEventListener('afterprint', don)
      document.documentElement.classList.add('dang-in-ban-do')
      window.print()
    })
  } finally {
    document.documentElement.classList.remove('dang-in-ban-do')
    map.remove()
    goc.remove()
    trang.remove()
  }
}
