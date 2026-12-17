// MapView của trang Bản đồ — phần thuần (thay TestC4bBanDoJs của tests/test_rs_ban_do.py): escape chữ dữ liệu trong tooltip, cú pháp ô
// tìm, luật phím (đang gõ / Space thuộc phần tử), lựa chọn lưu localStorage với đúng mặc định (06 D.64, D.69, D.70, D.73).
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { caiMacDinh, dangGo, docCai, esc, laTimTen, moTa, NEN, PHIM, spaceCuaPhanTu, tachToThua, taoBanDo, type DuLieuTo } from '../src/components/chung/ban-do/ban-do-leaflet'

const BO = { chinh: { ma: 'sau', ten: 'Sau <b>QH</b>', mau: '#333' }, phu: { ma: 'truoc', ten: 'Trước', mau: '#e53935' } }

describe('bản đồ: escape', () => {
  it('esc mọi ký tự HTML', () => {
    expect(esc('<img src=x onerror="a()">&\'')).toBe('&lt;img src=x onerror=&quot;a()&quot;&gt;&amp;&#39;')
    expect(esc(null)).toBe('')
  })
  it('tooltip không dựng thẻ từ dữ liệu (chủ gõ tay, TDP, tên bộ)', () => {
    const p = { so_thua: 5, to: 81, chu: '<img onerror=x>', loai_dat: 'ODT', dien_tich: 100, trang_thai: 'Có chủ', tdp: '<b>T</b>', doi_ung: null }
    const h = moTa(p, '', BO)
    expect(h).not.toContain('<img')
    expect(h).toContain('&lt;img onerror=x&gt;')
    expect(h).toContain('TDP &lt;b&gt;T&lt;/b&gt;')
    expect(h).toContain('<br>Không có ở Trước')
    expect(moTa({ ...p, doi_ung: { so_thua: 5 }, khac: '' }, 'Trước', BO)).toContain('Giống Sau &lt;b&gt;QH&lt;/b&gt;')
    expect(moTa({ ...p, trang_thai_don: 'đã kiểm, chưa ký', in_lai: 'chưa in' }, '', BO)).toContain('Đơn: đã kiểm, chưa ký · chưa in')
    expect(moTa(p, '', BO)).not.toContain('Đơn:')
  })
})

// 28/11/2026: máy chủ ảnh nền OpenStreetMap trả ảnh "Access blocked" khi yêu cầu không có Referer (trang đặt Referrer-Policy:
// same-origin) → riêng lớp đó gửi tên miền của trang; các nền khác giữ không gửi gì.
describe('bản đồ: nền', () => {
  it('chỉ nền OpenStreetMap gửi tên miền của trang cho máy chủ ảnh nền', () => {
    expect(NEN.filter(n => n.gui_goc).map(n => n.url)).toEqual(['https://tile.openstreetmap.org/{z}/{x}/{y}.png'])
    expect(NEN.filter(n => n.nguon).map(n => n.nguon)).toEqual([expect.stringContaining('OpenStreetMap</a> contributors')])       // ghi nguồn bắt buộc
  })
})

describe('bản đồ: la bàn', () => {
  it('mũi tên Bắc + chữ B ở góc trên-trái, trên cùng cột trái (17/12/2026)', () => {
    const el = document.createElement('div')
    document.body.appendChild(el)
    const bd = taoBanDo(el, { chonThua: () => {}, doiTo: () => {}, full: () => {}, timChu: async () => ({ co_buoc_1: true, loi: '', tong: 0, ds: [] }), moThua: () => {}, moIn: () => {} })
    try {
      const laBan = el.querySelector<HTMLElement>('.leaflet-top.leaflet-left .bdk-la-ban')!
      expect(laBan).not.toBeNull()
      expect(laBan.querySelector('svg path')).not.toBeNull()
      expect(laBan.querySelector('svg text')!.textContent).toBe('B')
      expect(laBan.getAttribute('aria-label')).toContain('hướng Bắc')
      // trên cùng cột trái: phần tử đầu của góc trên-trái, trước thanh nút
      expect(el.querySelector('.leaflet-top.leaflet-left')!.firstElementChild).toBe(laBan)
    } finally {
      bd.huy()
      el.remove()
    }
  })
})

describe('bản đồ: ô tìm', () => {
  it('tờ_thửa, tờ-thửa, "tờ 145 thửa 74", một số', () => {
    expect(tachToThua('145_74')).toEqual(['145', '74'])
    expect(tachToThua('145-74')).toEqual(['145', '74'])
    expect(tachToThua('tờ 145 thửa 74')).toEqual(['145', '74'])
    expect(tachToThua(' 12 ')).toEqual([null, '12'])
    expect(tachToThua('')).toEqual([null, ''])
  })
  it('có chữ ngoài từ khóa tờ / thửa → tìm theo tên chủ', () => {
    for (const s of ['74', '145_74', 'tờ 145 thửa 74', 'to 145 thua 74', 't100 t25', 'Tờ 5', '']) expect(laTimTen(s), s).toBe(false)
    for (const s of ['Nguyễn Duy Chính', 'chinh', 'van tuan', 'Đồng 73', 'Tô']) expect(laTimTen(s), s).toBe(true)
  })
})

describe('bản đồ: tìm theo tên chủ', () => {
  beforeEach(() => localStorage.setItem('gtdd_ban_do', JSON.stringify({ nen: 'Không nền' })))
  const DS = [{ ma: '73_77', to: '73', thua: '77', chu: 'Nguyễn <b>Chính</b>', loai_dat: 'LUK', dien_tich: '310.6', tdp: '' },
    { ma: '99_1', to: '99', thua: '1', chu: 'Nguyễn Chính', loai_dat: 'LUC', dien_tich: '', tdp: '' }]
  const to73: DuLieuTo = { to: '73', dia_ban: 't/p', bo: { chinh: { ma: 'a', ten: 'A', mau: '#000000' }, phu: null }, khung: null, tam: [21.27, 106.1],
    chinh: { type: 'FeatureCollection', features: [] }, phu: { type: 'FeatureCollection', features: [] }, mau_trang_thai: {}, ds_to: ['73'] }
  it('gõ tên → danh sách thửa; bấm dòng có bản đồ → moThua, tờ chưa có bản đồ → báo; gõ lại số → bỏ danh sách', async () => {
    const el = document.createElement('div')
    document.body.appendChild(el)
    const timChu = vi.fn(async () => ({ co_buoc_1: true, loi: '', tong: 2, ds: DS }))
    const moThua = vi.fn()
    const bd = taoBanDo(el, { chonThua: () => {}, doiTo: () => {}, full: () => {}, timChu, moThua, moIn: () => {} })
    bd.datDuLieu(to73)
    const o = el.querySelector<HTMLInputElement>('.bdk-tim')!, ds = el.querySelector<HTMLElement>('.bdk-ds')!
    const tb = el.querySelector<HTMLElement>('.bdk-tb')!
    try {
      o.value = 'nguyen chinh'
      o.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }))
      await vi.waitFor(() => expect(ds.hidden).toBe(false))
      expect(timChu).toHaveBeenCalledWith('nguyen chinh')
      const dong = ds.querySelectorAll<HTMLButtonElement>('.ds-dong')
      expect(dong.length).toBe(2)
      expect(ds.querySelector('.ds-dau')!.textContent).toBe('2 thửa')
      expect(dong[0]!.textContent).toBe('Tờ 73 · Thửa 77Nguyễn <b>Chính</b> · 310,6 m² · LUK')       // chữ dữ liệu không thành thẻ
      expect(dong[1]!.classList.contains('khong')).toBe(true)
      dong[1]!.click()
      expect(moThua).not.toHaveBeenCalled()
      expect(tb.textContent).toBe('Tờ 99 chưa có bản đồ')
      o.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp' }))
      expect(moThua).toHaveBeenCalledWith('73', '73_77')
      o.value = '77'
      o.dispatchEvent(new Event('input'))
      expect(ds.hidden).toBe(true)
    } finally {
      bd.huy()
      el.remove()
    }
  })
})

describe('bản đồ: phím', () => {
  function el(tag: string, thuoc: Record<string, string> = {}) {
    const e = document.createElement(tag)
    for (const [k, v] of Object.entries(thuoc)) e.setAttribute(k, v)
    return e
  }
  it('đang gõ: ô chữ, vùng soạn thảo, ô chọn đang mở; ô đánh dấu / nút thì không', () => {
    expect(dangGo(el('input', { type: 'text' }))).toBe(true)
    expect(dangGo(el('textarea'))).toBe(true)
    expect(dangGo(el('input', { type: 'checkbox' }))).toBe(false)
    expect(dangGo(el('input', { role: 'combobox', 'aria-expanded': 'false' }))).toBe(false)
    expect(dangGo(el('input', { role: 'combobox', 'aria-expanded': 'true' }))).toBe(true)
    expect(dangGo(el('div'))).toBe(false)
  })
  it('Space thuộc nút, ô đánh dấu, công tắc, tab — không bị bản đồ nuốt (T9-105)', () => {
    expect(spaceCuaPhanTu(el('button'))).toBe(true)
    expect(spaceCuaPhanTu(el('input', { type: 'checkbox' }))).toBe(true)
    expect(spaceCuaPhanTu(el('div', { role: 'switch' }))).toBe(true)
    expect(spaceCuaPhanTu(el('div', { role: 'tab' }))).toBe(true)
    expect(spaceCuaPhanTu(el('div'))).toBe(false)
  })
  it('bảng phím tắt đủ các phím của bản cũ (bỏ ? 19/11/2026 — ? mở hộp Phím tắt chung)', () => {
    expect(PHIM.map(p => p[0])).toEqual(['Space', 'T', 'F', 'P', '/', 'L', 'W', 'B', 'M', 'N', 'H', 'X', 'S', 'Esc', '+ / −', '← ↑ → ↓'])
  })
})

describe('bản đồ: dòng đang đọc tờ', () => {
  beforeEach(() => localStorage.clear())
  it('hiện câu giữa khung trong lúc chờ máy chủ trả tờ, có tờ thì ẩn (khung không để trắng trơn)', () => {
    const el = document.createElement('div')
    document.body.appendChild(el)
    const bd = taoBanDo(el, { chonThua: () => {}, doiTo: () => {}, full: () => {}, timChu: async () => ({ co_buoc_1: true, loi: '', tong: 0, ds: [] }), moThua: () => {}, moIn: () => {} })
    const d = el.querySelector<HTMLElement>('.bdk-dang-nap')!
    expect(d.hidden).toBe(true)
    vi.useFakeTimers()
    try {
      bd.datDangNap('Đang đọc tờ 1…')
      vi.advanceTimersByTime(200)
      bd.datDangNap('')                       // tờ về trong 0,3 giây: không nháy dòng chữ
      vi.advanceTimersByTime(500)
      expect(d.hidden).toBe(true)
      bd.datDangNap('Đang đọc tờ 1…')
      vi.advanceTimersByTime(300)
      expect(d.hidden).toBe(false)
      expect(d.textContent).toBe('Đang đọc tờ 1…')
      expect(d.getAttribute('role')).toBe('status')
      bd.datDangNap('')
      expect(d.hidden).toBe(true)
    } finally {
      vi.useRealTimers()
      bd.huy()
      el.remove()
    }
  })
})

describe('bản đồ: lựa chọn lưu', () => {
  beforeEach(() => localStorage.clear())
  it('mặc định như bản cũ', () => {
    expect(docCai()).toEqual(caiMacDinh())
    expect(caiMacDinh()).toMatchObject({ nen: 'Vệ tinh (Google)', mau: 'to', nhan: true, ten: false, bang: false, swipeX: 50, full: false, cot: true })
  })
  it('đọc lại lựa chọn đã lưu; bang chỉ nhận đúng true; JSON hỏng → mặc định', () => {
    localStorage.setItem('gtdd_ban_do', JSON.stringify({ mau: 'vien', bang: 'co', lop: { phu: false }, swipe: true }))
    expect(docCai()).toMatchObject({ mau: 'vien', bang: false, lop: { chinh: true, phu: false }, swipe: true })
    localStorage.setItem('gtdd_ban_do', '{cụt')
    expect(docCai()).toEqual(caiMacDinh())
  })
})
