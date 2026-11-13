// MapView của trang Bản đồ — phần thuần (thay TestC4bBanDoJs của tests/test_rs_ban_do.py): escape chữ dữ liệu trong tooltip, cú pháp ô
// tìm, luật phím (đang gõ / Space thuộc phần tử), lựa chọn lưu localStorage với đúng mặc định (06 D.64, D.69, D.70, D.73).
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { caiMacDinh, dangGo, docCai, esc, moTa, PHIM, spaceCuaPhanTu, tachToThua, taoBanDo } from '../src/components/chung/ban-do/ban-do-leaflet'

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
  it('bảng phím tắt đủ các phím của bản cũ', () => {
    expect(PHIM.map(p => p[0])).toEqual(['Space', 'T', 'F', 'P', '/', 'L', 'W', 'B', 'M', 'N', 'H', 'U', 'S', '?', 'Esc', '+ / −', '← ↑ → ↓'])
  })
})

describe('bản đồ: dòng đang đọc tờ', () => {
  beforeEach(() => localStorage.clear())
  it('hiện câu giữa khung trong lúc chờ máy chủ trả tờ, có tờ thì ẩn (khung không để trắng trơn)', () => {
    const el = document.createElement('div')
    document.body.appendChild(el)
    const bd = taoBanDo(el, { chonThua: () => {}, doiTo: () => {}, full: () => {} })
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
