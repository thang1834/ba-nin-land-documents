// Bảng phím tắt chung (api/bang-phim.ts, 29/11/2026 — UX-4): không trùng phím trong các phạm vi chạy cùng lúc, không đè phím quen của
// trình duyệt (trừ GIU_RIENG), phím trong bảng đúng là phím các trang bắt (hàm bắt phím thuần của từng trang), và mã nguồn không còn tự
// gắn keydown ở cửa sổ / viết thẳng chữ phím trong danh sách khai với sổ.
import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import {
  CHO_TRUNG, deTrinhDuyet, GIU_RIENG, khop, PHAM_VI, PHIM_CHUNG_K, PHIM_NHAP_DON, PHIM_NHAP_DON_XEM, PHIM_RA_SOAT, PHIM_RA_SOAT_ANH,
  PHIM_RA_SOAT_LUOI, PHIM_SO_THEO_DOI, PHIM_TIEP_NHAN, PHIM_TRINH_DUYET, phimTrung, toHop,
} from '../src/api/bang-phim'
import { laPhimHoi, useBatPhim } from '../src/api/phim-trang'
import { PHIM as PHIM_BAN_DO } from '../src/components/chung/ban-do/ban-do-leaflet'
import { huongLat, laPhimIn } from '../src/components/nhap_don/bo-cuc'
import { phimRaSoat } from '../src/components/ra_soat_ocr/ra-soat'
import { phimTripod } from '../src/components/tiep_nhan/tripod'
import { phimTiepNhan } from '../src/components/tiep_nhan/trung-tam'

const TEN_PHIM: Record<string, string> = {
  enter: 'Enter', escape: 'Escape', tab: 'Tab', delete: 'Delete', space: ' ', home: 'Home', f2: 'F2', f8: 'F8', f9: 'F9',
  arrowup: 'ArrowUp', arrowdown: 'ArrowDown', arrowleft: 'ArrowLeft', arrowright: 'ArrowRight', pageup: 'PageUp', pagedown: 'PageDown',
}
const MA_PHIM: Record<string, string> = { ']': 'BracketRight', '[': 'BracketLeft', '=': 'Equal', '-': 'Minus' }
/** Sự kiện phím người dùng bấm cho tổ hợp thứ `i` của một mục kbds ('meta' → Ctrl như trên Windows). */
function suKien(kbds: readonly string[], i = 0, them: Partial<KeyboardEvent> = {}) {
  const phan = toHop(kbds)[i]!.split('+')
  const k = phan.pop()!
  const key = TEN_PHIM[k] ?? (phan.includes('shift') && k.length === 1 ? k.toUpperCase() : k)
  const code = /^[a-z]$/.test(k) ? `Key${k.toUpperCase()}` : /^\d$/.test(k) ? `Digit${k}` : MA_PHIM[k] ?? key
  return { key, code, ctrlKey: phan.includes('meta'), metaKey: false, altKey: phan.includes('alt'), shiftKey: phan.includes('shift'),
    isComposing: false, repeat: false, defaultPrevented: false, target: document.body as EventTarget | null, ...them } as KeyboardEvent
}

/** Phím bản đồ (ban-do-leaflet PHIM — bản đồ tự bắt) theo cách MapView khai với sổ. */
const BAN_DO: Record<string, string[]> = Object.fromEntries(PHIM_BAN_DO
  .filter(([k]) => !k.includes(' '))
  .map(([k]) => [k, k === 'Space' ? ['space'] : k === 'Esc' ? ['escape'] : [k.toLowerCase()]]))

describe('toHop / khop', () => {
  it('chuẩn hóa: bổ trợ theo thứ tự meta alt shift, phím thường chữ nhỏ, tên khác cùng một phím, nhiều phím = nhiều tổ hợp', () => {
    expect(toHop(['meta', 'shift', 'enter'])).toEqual(['meta+shift+enter'])
    expect(toHop(['shift', 'meta', 'Enter'])).toEqual(['meta+shift+enter'])
    expect(toHop(['alt', '=', '-'])).toEqual(['alt+=', 'alt+-'])
    expect(toHop(['PgUp', 'PgDn'])).toEqual(['pageup', 'pagedown'])
    expect(toHop(['ctrl', 'P'])).toEqual(['meta+p'])
    expect(toHop(['Esc'])).toEqual(['escape'])
  })
  it('khop: Ctrl hoặc ⌘ cho meta, Shift / Alt phải đúng', () => {
    const e = (key: string, o: Partial<KeyboardEvent> = {}) => ({ key, ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, ...o })
    expect(khop(e('Enter', { ctrlKey: true }), ['meta', 'enter'])).toBe(true)
    expect(khop(e('Enter', { metaKey: true }), ['meta', 'enter'])).toBe(true)
    expect(khop(e('Enter'), ['meta', 'enter'])).toBe(false)
    expect(khop(e('Enter', { ctrlKey: true, shiftKey: true }), ['meta', 'enter'])).toBe(false)
    expect(khop(e('Enter', { ctrlKey: true, altKey: true }), ['meta', 'enter'])).toBe(false)
    expect(khop(e('C', { ctrlKey: true }), ['meta', 'c'])).toBe(true)
    expect(khop(e('Escape'), ['escape'])).toBe(true)
  })
})

describe('bảng phím', () => {
  it('không trùng phím trong các phạm vi chạy cùng lúc (trừ CHO_TRUNG)', () => {
    expect(phimTrung()).toEqual([])
    expect(CHO_TRUNG.every(c => c.ly_do.length > 10)).toBe(true)
  })
  it('soát được trùng: thêm một lệnh đè Alt + N của Rà soát OCR thì báo', () => {
    const bang = { ...PHAM_VI, ra_soat_anh: { ...PHIM_RA_SOAT_ANH, thu: ['alt', 'n'] } }
    expect(phimTrung(bang)).toEqual(['alt+n: ra_soat.them_dong, ra_soat_anh.thu'])
  })
  it('không đè phím quen của trình duyệt (trừ GIU_RIENG, có lý do) — cả phím bản đồ', () => {
    expect(deTrinhDuyet({ ...PHAM_VI, ban_do: BAN_DO })).toEqual([])
    for (const [t, g] of Object.entries(GIU_RIENG)) {
      expect(PHIM_TRINH_DUYET[t], t).toBeTruthy()
      expect(g.ly_do.length, t).toBeGreaterThan(10)
    }
  })
  it('soát được đè: Ctrl + D ngoài lưới, F5 bị báo', () => {
    expect(deTrinhDuyet({ tiep_nhan: { ...PHIM_TIEP_NHAN, chep: ['meta', 'd'], tai: ['F5'] } }))
      .toEqual(['meta+d: tiep_nhan.chep (thêm dấu trang)', 'f5: tiep_nhan.tai (tải lại)'])
  })
  it('mỗi lệnh ít nhất một phím, tên phạm vi trong CUNG_LUC / GIU_RIENG có thật', () => {
    for (const [pv, lenhs] of Object.entries(PHAM_VI)) for (const [l, k] of Object.entries(lenhs)) expect(toHop(k).length, `${pv}.${l}`).toBeGreaterThan(0)
    for (const g of Object.values(GIU_RIENG)) for (const pv of g.pham_vi) expect(pv === 'ban_do' || pv in PHAM_VI, pv).toBe(true)
  })
})

describe('phím trong bảng đúng là phím trang bắt', () => {
  it('vỏ: ? và Ctrl + / mở hộp Phím tắt', () => {
    expect(laPhimHoi(suKien(PHIM_CHUNG_K.hoi), document.body)).toBe(true)
    expect(laPhimHoi(suKien(PHIM_CHUNG_K.hoi_go), document.body)).toBe(true)
  })

  it('Rà soát OCR, Form: Ctrl + Enter lưu (cả khi đang gõ trong ô), thêm Shift lưu và sang dòng kế; Alt + 1/2/3 trạng thái', () => {
    const o = document.createElement('input')
    expect(phimRaSoat(suKien(PHIM_RA_SOAT.luu, 0, { target: o }), false)).toEqual({ viec: 'luu' })
    expect(phimRaSoat(suKien(PHIM_RA_SOAT.luu, 0, { metaKey: true, ctrlKey: false }), false)).toEqual({ viec: 'luu' })
    expect(phimRaSoat(suKien(PHIM_RA_SOAT.luu_ke), false)).toEqual({ viec: 'luu_ke' })
    expect([PHIM_RA_SOAT.tt1, PHIM_RA_SOAT.tt2, PHIM_RA_SOAT.tt3].map(k => phimRaSoat(suKien(k), false)))
      .toEqual([{ viec: 'tt', tt: 'Chưa kiểm' }, { viec: 'tt', tt: 'Đã kiểm' }, { viec: 'tt', tt: 'Loại bỏ' }])
    expect(phimRaSoat(suKien(['enter']), false)).toBeNull()
  })
  it('Rà soát OCR: Alt + PgDn / PgUp hồ sơ, Alt + B Form ↔ Bảng, Alt + N / S chỉ ở Bảng; Bảng: Ctrl + Shift + Enter cũng là Lưu cả hồ sơ', () => {
    for (const bang of [false, true]) {
      expect(phimRaSoat(suKien(PHIM_RA_SOAT.ho_so_ke), bang)).toEqual({ viec: 'ho_so', huong: 1 })
      expect(phimRaSoat(suKien(PHIM_RA_SOAT.ho_so_truoc), bang)).toEqual({ viec: 'ho_so', huong: -1 })
      expect(phimRaSoat(suKien(PHIM_RA_SOAT.doi_che_do), bang)).toEqual({ viec: 'doi_che_do' })
    }
    expect(phimRaSoat(suKien(PHIM_RA_SOAT.them_dong), true)).toEqual({ viec: 'them_dong' })
    expect(phimRaSoat(suKien(PHIM_RA_SOAT.dong_bo), true)).toEqual({ viec: 'dong_bo' })
    expect(phimRaSoat(suKien(PHIM_RA_SOAT.them_dong), false)).toBeNull()
    expect(phimRaSoat(suKien(PHIM_RA_SOAT.dong_bo), false)).toBeNull()
    expect(phimRaSoat(suKien(PHIM_RA_SOAT.luu_ke), true)).toEqual({ viec: 'luu' })
  })
  it('Rà soát OCR: Alt + ] [ = − 0 R điều khiển khung ảnh, so theo vị trí phím (Alt trên Mac ra ký tự khác)', () => {
    expect(phimRaSoat(suKien(PHIM_RA_SOAT_ANH.ke), false)).toEqual({ viec: 'anh', lam: 'next' })
    expect(phimRaSoat(suKien(PHIM_RA_SOAT_ANH.truoc), false)).toEqual({ viec: 'anh', lam: 'prev' })
    expect(phimRaSoat(suKien(PHIM_RA_SOAT_ANH.phong, 0), true)).toEqual({ viec: 'anh', lam: 'in' })
    expect(phimRaSoat(suKien(PHIM_RA_SOAT_ANH.phong, 1), true)).toEqual({ viec: 'anh', lam: 'out' })
    expect(phimRaSoat(suKien(PHIM_RA_SOAT_ANH.vua), false)).toEqual({ viec: 'anh', lam: 'fit' })
    expect(phimRaSoat(suKien(PHIM_RA_SOAT_ANH.xoay, 0, { key: '®' }), false)).toEqual({ viec: 'anh', lam: 'rot' })
  })
  it('Rà soát OCR: không nhận khi con trỏ ở khung ảnh / hộp thoại, AltGr (Ctrl + Alt), đang gõ dấu', () => {
    const anh = document.createElement('div')
    anh.className = 'gtdd-anh'
    const trong = document.createElement('span')
    anh.appendChild(trong)
    const hop = document.createElement('div')
    hop.setAttribute('role', 'dialog')
    expect(phimRaSoat(suKien(PHIM_RA_SOAT.luu, 0, { target: trong }), false)).toBeNull()
    expect(phimRaSoat(suKien(PHIM_RA_SOAT_ANH.ke, 0, { target: hop }), false)).toBeNull()
    expect(phimRaSoat(suKien(PHIM_RA_SOAT.doi_che_do, 0, { ctrlKey: true }), false)).toBeNull()
    expect(phimRaSoat(suKien(PHIM_RA_SOAT.ho_so_ke, 0, { isComposing: true }), false)).toBeNull()
  })

  it('lưới Rà soát OCR (dòng đã chọn): Ctrl + C chép, Ctrl + Z hoàn tác — không kèm Shift / Alt', () => {
    expect(khop(suKien(PHIM_RA_SOAT_LUOI.chep_dong), PHIM_RA_SOAT_LUOI.chep_dong)).toBe(true)
    expect(khop(suKien(PHIM_RA_SOAT_LUOI.hoan_tac, 0, { metaKey: true, ctrlKey: false }), PHIM_RA_SOAT_LUOI.hoan_tac)).toBe(true)
    expect(khop(suKien(PHIM_RA_SOAT_LUOI.hoan_tac, 0, { shiftKey: true }), PHIM_RA_SOAT_LUOI.hoan_tac)).toBe(false)
  })

  it('Sổ theo dõi: Ctrl + Enter lưu, không kèm Shift / Alt', () => {
    expect(khop(suKien(PHIM_SO_THEO_DOI.luu_enter), PHIM_SO_THEO_DOI.luu_enter)).toBe(true)
    expect(khop(suKien(PHIM_SO_THEO_DOI.luu_enter, 0, { shiftKey: true }), PHIM_SO_THEO_DOI.luu_enter)).toBe(false)
    expect(khop(suKien(PHIM_SO_THEO_DOI.luu_enter, 0, { altKey: true }), PHIM_SO_THEO_DOI.luu_enter)).toBe(false)
  })

  it('Tiếp nhận: ↑ ↓ hồ sơ, ← → trang, R / Shift + R xoay, F8 / F9 chụp tripod', () => {
    expect([0, 1].map(i => phimTiepNhan(suKien(PHIM_TIEP_NHAN.ho_so, i)))).toEqual(['tren', 'duoi'])
    expect([0, 1].map(i => phimTiepNhan(suKien(PHIM_TIEP_NHAN.trang, i)))).toEqual(['trang_truoc', 'trang_sau'])
    expect(phimTiepNhan(suKien(PHIM_TIEP_NHAN.xoay_phai))).toBe('xoay_phai')
    expect(phimTiepNhan(suKien(PHIM_TIEP_NHAN.xoay_trai))).toBe('xoay_trai')
    expect(phimTripod(suKien(PHIM_TIEP_NHAN.chup_gcn))).toBe('F8')
    expect(phimTripod(suKien(PHIM_TIEP_NHAN.chup_gt))).toBe('F9')
  })

  it('Nhập đơn: Ctrl + P in đơn, ← → PageUp PageDown lật bản xem trước, F8 / F9 chụp mặt trước / mặt sau', () => {
    expect(laPhimIn(suKien(PHIM_NHAP_DON.in))).toBe(true)
    expect([0, 1].map(i => huongLat(suKien(PHIM_NHAP_DON_XEM.lat, i)))).toEqual([-1, 1])
    expect([0, 1].map(i => huongLat(suKien(PHIM_NHAP_DON_XEM.lat_trang, i)))).toEqual([-1, 1])
    expect(phimTripod(suKien(PHIM_NHAP_DON.chup_truoc))).toBe('F8')
    expect(phimTripod(suKien(PHIM_NHAP_DON.chup_sau))).toBe('F9')
  })
})

describe('useBatPhim', () => {
  it('bắt keydown ở cửa sổ khi thành phần còn gắn, thôi khi gỡ', () => {
    const bam = vi.fn()
    const w = mount(defineComponent({ setup() { useBatPhim(bam); return () => h('div') } }))
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'F8' }))
    expect(bam).toHaveBeenCalledTimes(1)
    w.unmount()
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'F8' }))
    expect(bam).toHaveBeenCalledTimes(1)
  })
})

describe('mã nguồn giao diện', () => {
  const nguon = import.meta.glob('../src/**/*.{vue,ts}', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
  it('không tự gắn keydown ở cửa sổ / tài liệu — qua useBatPhim (trừ bản đồ bắt ở pha bắt và Nhập đơn đếm có động)', () => {
    expect(Object.keys(nguon).length).toBeGreaterThan(50)
    const CHO = [/document\.addEventListener\('keydown', ngheFim, true\)/, /window\.addEventListener\('keydown', coDong, \{ passive: true \}\)/]
    const sai = Object.entries(nguon).filter(([f]) => !f.endsWith('/api/phim-trang.ts')).flatMap(([f, ma]) =>
      ma.split('\n').filter(d => /addEventListener\(\s*['"]keydown['"]/.test(d) && !CHO.some(c => c.test(d))).map(d => `${f}: ${d.trim()}`))
    expect(sai).toEqual([])
  })
  it('chữ phím khai với sổ / defineShortcuts lấy từ api/bang-phim.ts, không viết thẳng', () => {
    const sai = Object.entries(nguon).filter(([f]) => !f.endsWith('/api/bang-phim.ts')).flatMap(([f, ma]) =>
      ma.split('\n').filter(d => /kbds:\s*\[\s*['"`]/.test(d) || /defineShortcuts\(\{\s*(['"][^'"]*['"]|\w+)\s*:/.test(d)).map(d => `${f}: ${d.trim()}`))
    expect(sai).toEqual([])
  })
})
