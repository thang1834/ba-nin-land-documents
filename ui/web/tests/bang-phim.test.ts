// Bảng phím tắt chung (api/bang-phim.ts, 29/11/2026 — UX-4): không trùng phím trong các phạm vi chạy cùng lúc (cả chuỗi g + chữ), không
// đè phím quen của trình duyệt (trừ GIU_RIENG), phím trong bảng đúng là phím các trang bắt (hàm bắt phím thuần của từng trang, hay gắn
// thành phần rồi bấm phím dựng tay), và mã nguồn không còn tự gắn keydown ở cửa sổ / viết thẳng chữ phím trong danh sách khai với sổ hay
// khóa defineShortcuts (soát theo khối nhiều dòng, cả biến / computed / hằng khai riêng).
import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import ui from '@nuxt/ui/vue-plugin'
import { defineShortcuts } from '@nuxt/ui/composables'
import { createMemoryHistory, createRouter } from 'vue-router'
import { defineComponent, h } from 'vue'
import {
  CHO_TRUNG, CUNG_LUC, deTrinhDuyet, GIU_RIENG, hienPhim, khop, PHAM_VI, PHIM_CHUNG_K, PHIM_NHAP_DON, PHIM_NHAP_DON_XEM, PHIM_NHAY_TRANG, PHIM_RA_SOAT,
  PHIM_RA_SOAT_ANH, PHIM_RA_SOAT_LUOI, PHIM_SO_THEO_DOI, PHIM_TIEP_NHAN, PHIM_TRINH_DUYET, phimTrung, toHop,
} from '../src/api/bang-phim'
import { laPhimHoi, useBatPhim } from '../src/api/phim-trang'
import { trangThai, type NguCanh } from '../src/api/trang-thai'
import { PHIM as PHIM_BAN_DO } from '../src/components/chung/ban-do/ban-do-leaflet'
import { huongLat, laPhimIn } from '../src/components/nhap_don/bo-cuc'
import LuoiHoSo, { type CotLuoi } from '../src/components/ra_soat_ocr/LuoiHoSo.vue'
import type { DongBang } from '../src/components/ra_soat_ocr/bang-ho-so'
import { phimRaSoat } from '../src/components/ra_soat_ocr/ra-soat'
import { phimTripod } from '../src/components/tiep_nhan/tripod'
import { phimTiepNhan } from '../src/components/tiep_nhan/trung-tam'
import TrangSoTheoDoi from '../src/pages/so_theo_doi.vue'
import { boMayChuGia, datMayChuGia } from './may-chu-gia'

const TEN_PHIM: Record<string, string> = {
  enter: 'Enter', escape: 'Escape', tab: 'Tab', delete: 'Delete', space: ' ', home: 'Home', f2: 'F2', f8: 'F8', f9: 'F9',
  arrowup: 'ArrowUp', arrowdown: 'ArrowDown', arrowleft: 'ArrowLeft', arrowright: 'ArrowRight', pageup: 'PageUp', pagedown: 'PageDown',
}
const MA_PHIM: Record<string, string> = { ']': 'BracketRight', '[': 'BracketLeft', '=': 'Equal', '-': 'Minus', '/': 'Slash' }
/** Ký tự chỉ gõ được bằng Shift trên bàn phím Mỹ / Việt → phím vật lý (e.code); trình duyệt báo key là chính ký tự đó, shiftKey true. */
const CAN_SHIFT: Record<string, string> = { '?': 'Slash', '+': 'Equal' }
/** Sự kiện phím người dùng bấm cho tổ hợp thứ `i` của một mục kbds ('meta' → Ctrl như trên Windows). */
function suKien(kbds: readonly string[], i = 0, them: Partial<KeyboardEvent> = {}) {
  const phan = toHop(kbds)[i]!.split('+')
  const k = phan.pop()!
  const key = TEN_PHIM[k] ?? (phan.includes('shift') && k.length === 1 ? k.toUpperCase() : k)
  const code = /^[a-z]$/.test(k) ? `Key${k.toUpperCase()}` : /^\d$/.test(k) ? `Digit${k}` : CAN_SHIFT[k] ?? MA_PHIM[k] ?? key
  return { key, code, ctrlKey: phan.includes('meta'), metaKey: false, altKey: phan.includes('alt'), shiftKey: phan.includes('shift') || k in CAN_SHIFT,
    isComposing: false, repeat: false, defaultPrevented: false, target: document.body as EventTarget | null, ...them } as KeyboardEvent
}
/** Bấm một phím thật: KeyboardEvent keydown phát ở `dich` (mặc định cửa sổ), nổi bọt, chặn được. */
function bam(o: KeyboardEventInit, dich: EventTarget = window): KeyboardEvent {
  const e = new KeyboardEvent('keydown', { bubbles: true, cancelable: true, ...o })
  dich.dispatchEvent(e)
  return e
}

/** Phím bản đồ (ban-do-leaflet PHIM — bản đồ tự bắt) theo cách MapView khai với sổ. */
const BAN_DO: Record<string, string[]> = Object.fromEntries(PHIM_BAN_DO
  .filter(([k]) => !k.includes(' '))
  .map(([k]) => [k, k === 'Space' ? ['space'] : k === 'Esc' ? ['escape'] : [k.toLowerCase()]]))

describe('hienPhim', () => {
  it('phím một chữ viết hoa lúc hiện (UKbd hiện nguyên chuỗi), tên phím dài và ký hiệu giữ nguyên, không đổi mảng gốc', () => {
    const goc = ['meta', 'k', 'r', 'enter', '/', '?', 'F8', 'arrowleft']
    expect(hienPhim(goc)).toEqual(['meta', 'K', 'R', 'enter', '/', '?', 'F8', 'arrowleft'])
    expect(goc[1]).toBe('k')
    expect(hienPhim(PHIM_RA_SOAT.doi_che_do)).toEqual(['alt', 'B'])
  })
})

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
  it('chuỗi g + chữ (PHIM_NHAY_TRANG) có trong bảng: mỗi trang có chữ một chuỗi g rồi chữ, chạy trong mọi nhóm CUNG_LUC', () => {
    expect(PHIM_NHAY_TRANG.ra_soat_ocr).toEqual(['g', 'r'])
    expect(Object.values(PHIM_NHAY_TRANG).every(k => k.length === 2 && k[0] === 'g' && /^[a-z]$/.test(k[1]!))).toBe(true)
    expect(CUNG_LUC.every(n => n.includes('chung') && n.includes('nhay_trang'))).toBe(true)
  })
  it('soát được chuỗi: phím một chữ (cả Shift + chữ) trùng một bước của chuỗi g + chữ thì báo; có Ctrl / ⌘ / Alt thì không', () => {
    const bang = { ...PHAM_VI, tiep_nhan: { ...PHIM_TIEP_NHAN, thu: ['i'], thu2: ['shift', 'e'], thu3: ['meta', 'i'], thu4: ['alt', 'e'] } }
    expect(phimTrung(bang).sort()).toEqual(['g e: nhay_trang.luong_excel, tiep_nhan.thu2', 'g i: nhay_trang.tien_do, tiep_nhan.thu'])
    expect(phimTrung({ ...PHAM_VI, tiep_nhan: { g: ['g'] } })).toHaveLength(Object.keys(PHIM_NHAY_TRANG).length)    // g riêng: trùng mọi chuỗi
  })
  it('g + chữ với phím một chữ: Tiếp nhận / khung ảnh không phải xung đột (CHO_TRUNG kèm lý do); bản đồ ăn mất chữ thứ hai — ghi rõ', () => {
    const nhom = [...CUNG_LUC, ['chung', 'nhay_trang', 'ban_do']]
    const bang = { ...PHAM_VI, ban_do: BAN_DO }
    expect(phimTrung(bang, nhom)).toEqual([])
    expect(phimTrung(bang, nhom, CHO_TRUNG.filter(c => !c.to_hop.includes(' '))).sort()).toEqual([
      'g b: nhay_trang.ban_do, ban_do.B', 'g h: nhay_trang.huong_dan, ban_do.H', 'g n: nhay_trang.nhap_don, ban_do.N',
      'g r: nhay_trang.ra_soat_ocr, khung_anh.xoay', 'g r: nhay_trang.ra_soat_ocr, tiep_nhan.xoay_phai, tiep_nhan.xoay_trai',
      'g s: nhay_trang.so_theo_doi, ban_do.S', 'g t: nhay_trang.tiep_nhan, ban_do.T', 'g t: nhay_trang.tiep_nhan, khung_anh.van_ban',
    ])
  })
  it('mỗi lệnh ít nhất một phím, tên phạm vi trong CUNG_LUC / GIU_RIENG có thật', () => {
    for (const [pv, lenhs] of Object.entries(PHAM_VI)) for (const [l, k] of Object.entries(lenhs)) expect(toHop(k).length, `${pv}.${l}`).toBeGreaterThan(0)
    for (const g of Object.values(GIU_RIENG)) for (const pv of g.pham_vi) expect(pv === 'ban_do' || pv in PHAM_VI, pv).toBe(true)
  })
})

describe('phím trong bảng đúng là phím trang bắt', () => {
  it('vỏ: ? và Ctrl + / mở hộp Phím tắt', () => {
    expect(suKien(PHIM_CHUNG_K.hoi)).toMatchObject({ key: '?', code: 'Slash', shiftKey: true })
    expect(laPhimHoi(suKien(PHIM_CHUNG_K.hoi), document.body)).toBe(true)
    expect(laPhimHoi(suKien(PHIM_CHUNG_K.hoi_go), document.body)).toBe(true)
  })
  it('vỏ: ? như bàn phím thật báo — Shift + / (key ?, có shiftKey) hay phím ? riêng / bàn phím ảo (key ?, không Shift); Ctrl / ⌘ + /', () => {
    const e = (o: KeyboardEventInit) => new KeyboardEvent('keydown', { bubbles: true, cancelable: true, ...o })
    expect(laPhimHoi(e({ key: '?', code: 'Slash', shiftKey: true }), document.body)).toBe(true)
    expect(laPhimHoi(e({ key: '?', code: 'Slash', shiftKey: true }), document.createElement('input'))).toBe(true)   // cả khi gõ trong ô một dòng
    expect(laPhimHoi(e({ key: '?' }), document.body)).toBe(true)
    expect(laPhimHoi(e({ key: '/', code: 'Slash', ctrlKey: true }), document.body)).toBe(true)
    expect(laPhimHoi(e({ key: '/', code: 'Slash', metaKey: true }), document.createElement('textarea'))).toBe(true)
    expect(laPhimHoi(e({ key: '/', code: 'Slash' }), document.body)).toBe(false)                                    // / không Shift: không phải ?
    expect(laPhimHoi(e({ key: '?', code: 'Slash', shiftKey: true }), document.createElement('textarea'))).toBe(false)
    expect(laPhimHoi(e({ key: '?', code: 'Slash', shiftKey: true, ctrlKey: true }), document.body)).toBe(false)
    expect(laPhimHoi(e({ key: '?', code: 'Slash', shiftKey: true, altKey: true }), document.body)).toBe(false)
    expect(laPhimHoi(e({ key: '?', code: 'Slash', shiftKey: true, isComposing: true }), document.body)).toBe(false)
  })
  it('vỏ: g rồi R ở Tiếp nhận sang Rà soát OCR mà không xoay ảnh (vỏ gắn trước trang, chặn phím; phimTiepNhan bỏ phím đã chặn)', () => {
    const sang = vi.fn()
    const xoay: string[] = []
    const w = mount(defineComponent({
      setup() {
        defineShortcuts({ [PHIM_NHAY_TRANG.ra_soat_ocr!.join('-')]: sang })      // như vỏ (AppShell) — gắn lúc dựng vỏ, trước trang
        useBatPhim(e => { const v = phimTiepNhan(e); if (v) xoay.push(v) })       // như trang Tiếp nhận
        return () => h('div')
      },
    }))
    bam({ key: 'g', code: 'KeyG' })
    expect(bam({ key: 'r', code: 'KeyR' }).defaultPrevented).toBe(true)
    bam({ key: 'g', code: 'KeyG' })
    bam({ key: 'R', code: 'KeyR', shiftKey: true })
    expect([sang.mock.calls.length, xoay]).toEqual([2, []])
    bam({ key: 'r', code: 'KeyR' })                                                // R riêng vẫn xoay
    bam({ key: 'R', code: 'KeyR', shiftKey: true })
    expect([sang.mock.calls.length, xoay]).toEqual([2, ['xoay_phai', 'xoay_trai']])
    w.unmount()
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

describe('lưới Rà soát OCR (LuoiHoSo) — phím của lưới khi đã chọn dòng (gắn thành phần, bấm phím ở cửa sổ)', () => {
  const COT: CotLuoi[] = [{ khoa: 'V', nhan: 'V', rong: 60 }]
  const dong = (id: string, v: string): DongBang => ({ id, f: { o: { V: v }, tt: 'Chưa kiểm', gc: '' } })
  let w: VueWrapper | null = null
  afterEach(() => { w?.unmount(); w = null; vi.restoreAllMocks() })
  /** Dựng lưới hai dòng a, b; `chon` → bấm ô STT dòng b (chọn dòng như người dùng). */
  async function dung(chon = true) {
    w = mount(LuoiHoSo, {
      props: { cot: COT, dong: [dong('a', '1'), dong('b', '2')], khoaO: new Set<string>(), oCanh: new Set<string>(), daSua: new Set<string>() },
      global: { plugins: [ui] }, attachTo: document.body,
    })
    if (chon) await w.findAll('tbody tr')[1]!.find('td.rs-stt').trigger('pointerdown', { button: 0 })
    return w
  }
  const xoa = () => w!.emitted('xoa') ?? []

  it('bảng ghi Delete (xoa_dong); Delete và Shift + Delete xóa các dòng đã chọn', async () => {
    expect(toHop(PHIM_RA_SOAT_LUOI.xoa_dong)).toEqual(['delete'])
    await dung()
    expect(bam({ key: 'Delete', code: 'Delete' }).defaultPrevented).toBe(true)
    expect(xoa()).toEqual([[['b']]])
    expect(bam({ key: 'Delete', code: 'Delete', shiftKey: true }).defaultPrevented).toBe(true)     // như trước 29/11/2026: Shift không chặn
    expect(xoa()).toEqual([[['b']], [['b']]])
  })
  it('Delete không xóa dòng: kèm Ctrl / ⌘ / Alt (Ctrl + Shift + Delete của trình duyệt), đang gõ trong ô, chưa chọn dòng', async () => {
    await dung()
    for (const m of [{ ctrlKey: true }, { metaKey: true }, { altKey: true }, { ctrlKey: true, shiftKey: true }]) {
      expect(bam({ key: 'Delete', code: 'Delete', ...m }).defaultPrevented, JSON.stringify(m)).toBe(false)
    }
    bam({ key: 'Delete', code: 'Delete' }, w!.find('tbody tr td[data-cot="V"] input').element)
    expect(xoa()).toEqual([])
    w!.unmount()
    await dung(false)
    expect(bam({ key: 'Delete', code: 'Delete' }).defaultPrevented).toBe(false)
    expect(xoa()).toEqual([])
  })
  it('Ctrl / ⌘ + C chép các dòng đã chọn (TSV); Ctrl + Shift + C thì không', async () => {
    const chep = vi.fn(async (_t: string) => {})
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: chep }, configurable: true })
    await dung()
    expect(bam({ key: 'c', code: 'KeyC', ctrlKey: true }).defaultPrevented).toBe(true)
    bam({ key: 'c', code: 'KeyC', metaKey: true })
    expect(bam({ key: 'C', code: 'KeyC', ctrlKey: true, shiftKey: true }).defaultPrevented).toBe(false)
    expect(chep.mock.calls).toEqual([['2'], ['2']])
  })
  it('Ctrl / ⌘ + Z hoàn tác bước đã ghi; kèm Shift thì không', async () => {
    await dung()
    const vm = w!.vm as unknown as { ghiHoanTac(cu: [string, string, string][]): void }
    vm.ghiHoanTac([['a', 'V', 'cũ']])
    vm.ghiHoanTac([['b', 'V', 'cũ 2']])
    expect(bam({ key: 'Z', code: 'KeyZ', ctrlKey: true, shiftKey: true }).defaultPrevented).toBe(false)
    expect(w!.emitted('sua')).toBeUndefined()
    expect(bam({ key: 'z', code: 'KeyZ', ctrlKey: true }).defaultPrevented).toBe(true)
    bam({ key: 'z', code: 'KeyZ', metaKey: true })
    expect(w!.emitted('sua')).toEqual([['b', 'V', 'cũ 2'], ['a', 'V', 'cũ']])
  })
})

describe('Sổ theo dõi — Ctrl / ⌘ + Enter của trang (dựng nông trang trên máy chủ giả, bấm phím ở cửa sổ)', () => {
  const NC: NguCanh = { dia_ban: 't/p', ten_tinh: 'T', ten_xa: 'P', tdp: '', co_o_thon: true, co_o_dia_ban: true, tieu_de_tab: 'GTDD' }
  afterEach(() => { vi.restoreAllMocks(); trangThai.nguCanh = null; boMayChuGia(); document.body.replaceChildren() })
  it('Ctrl / ⌘ + Enter nhả ô lưới đang gõ (giá trị vào đệm rồi mới Lưu); kèm Shift / Alt hay Enter riêng thì không', async () => {
    vi.spyOn(console, 'warn').mockImplementation(() => {})                   // onBeforeRouteLeave ngoài router (dựng nông không có RouterView)
    trangThai.nguCanh = { ...NC }
    await datMayChuGia(() => ({}))
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:p(.*)*', component: { render: () => null } }] })
    await router.push('/so_theo_doi')
    const w = mount(TrangSoTheoDoi, { shallow: true, global: { plugins: [ui, router] } })
    await flushPromises()
    const luoi = document.createElement('div')
    luoi.className = 'gtdd-luoi'
    const o = document.createElement('input')
    luoi.appendChild(o)
    document.body.appendChild(luoi)
    expect(toHop(PHIM_SO_THEO_DOI.luu_enter)).toEqual(['meta+enter'])
    for (const m of [{ ctrlKey: true, shiftKey: true }, { ctrlKey: true, altKey: true }, {}]) {
      o.focus()
      bam({ key: 'Enter', code: 'Enter', ...m }, o)
      expect(document.activeElement, JSON.stringify(m)).toBe(o)
    }
    for (const m of [{ ctrlKey: true }, { metaKey: true }]) {
      o.focus()
      expect(document.activeElement).toBe(o)
      bam({ key: 'Enter', code: 'Enter', ...m }, o)
      expect(document.activeElement, JSON.stringify(m)).not.toBe(o)
    }
    w.unmount()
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

// ------------------------------------------------------------------ soát mã nguồn: chữ phím lấy từ bảng (phân tích cú pháp nhẹ)
/** Che chú thích và ruột chuỗi / regex bằng dấu cách (giữ vị trí, giữ xuống dòng): dò ngoặc / khóa mà chữ trong chuỗi, chú thích không lẫn. */
function che(ma: string): string {
  const o = ma.split('')
  const xoa = (a: number, b: number) => { for (let k = a; k < b && k < o.length; k++) if (o[k] !== '\n') o[k] = ' ' }
  let truoc = ''
  for (let i = 0; i < ma.length;) {
    const c = ma[i]!, d = ma[i + 1]
    if (c === '/' && d === '/') { const j = ma.indexOf('\n', i); const e = j < 0 ? ma.length : j; xoa(i, e); i = e; continue }
    if (c === '/' && d === '*') { const j = ma.indexOf('*/', i + 2); const e = j < 0 ? ma.length : j + 2; xoa(i, e); i = e; continue }
    const laRegex = c === '/' && (truoc === '' || '(,=:[!&|?{};'.includes(truoc))
    if (c === '"' || c === "'" || c === '`' || laRegex) {
      let j = i + 1, lop = false
      for (; j < ma.length; j++) {
        const x = ma[j]
        if (x === '\\') { j++; continue }
        if (laRegex && x === '[') lop = true
        else if (laRegex && x === ']') lop = false
        else if (x === c && !lop) break
        else if (x === '\n' && c !== '`') break
      }
      xoa(i + 1, j)
      i = j + 1
      truoc = 'a'
      continue
    }
    if (!/\s/.test(c)) truoc = c
    i++
  }
  return o.join('')
}
const MO = '([{', DONG = ')]}'
/** Hết biểu thức bắt đầu ở `i` (mã đã che): dấu phẩy / chấm phẩy / xuống dòng / ngoặc đóng ở mức ngoài cùng. */
function hetBieuThuc(m: string, i: number): number {
  let sau = 0
  for (let j = i; j < m.length; j++) {
    const c = m[j]!
    if (MO.includes(c)) sau++
    else if (DONG.includes(c)) { if (!sau) return j; sau-- }
    else if (!sau && (c === ',' || c === ';' || c === '\n')) return j
  }
  return m.length
}
/** Ngoặc đóng khớp ngoặc mở ở `i`. */
function ngoacDong(m: string, i: number): number {
  let sau = 0
  for (let j = i; j < m.length; j++) {
    if (MO.includes(m[j]!)) sau++
    else if (DONG.includes(m[j]!) && !--sau) return j
  }
  return m.length
}
/** Tách theo dấu phẩy ở mức ngoài cùng — trả các đoạn của `goc` (cùng vị trí với `m`). */
function tachPhay(goc: string, m: string): string[] {
  const out: string[] = []
  let sau = 0, tu = 0
  for (let j = 0; j <= m.length; j++) {
    const c = m[j]
    if (c !== undefined && MO.includes(c)) sau++
    else if (c !== undefined && DONG.includes(c)) sau--
    else if (c === undefined || (c === ',' && !sau)) { out.push(goc.slice(tu, j).trim()); tu = j + 1 }
  }
  return out.filter(Boolean)
}
const kyTruoc = (m: string, j: number) => m.slice(0, j).trimEnd().slice(-1)
const kySau = (m: string, j: number) => m.slice(j + 1).trimStart()

/** Chữ phím viết thẳng trong một tệp: khóa defineShortcuts (đối số là đối tượng — kể cả viết nhiều dòng — hay biến / computed khai trong
 *  tệp) phải là `<từ bảng>.join('_' | '-')`; giá trị `kbds:` phải dựng từ tên nhập từ api/bang-phim (hay hằng trong tệp dựng từ đó, mảng
 *  các phần tử như vậy). `cho`: biểu thức kbds được phép, kèm lý do. */
function soatPhimTep(tep: string, nguon: string, cho: Record<string, string> = {}): string[] {
  const goc = tep.endsWith('.vue') ? [...nguon.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/g)].map(x => x[1]).join('\n') : nguon
  const m = che(goc)
  const nhap = new Set<string>()
  for (const x of goc.matchAll(/import\s*\{([^}]*)\}\s*from\s*['"][^'"]*bang-phim['"]/g)) {
    for (const ten of x[1]!.split(',')) {
      const t = ten.trim().replace(/^type\s+/, '').split(/\s+as\s+/).pop()!.trim()
      if (t) nhap.add(t)
    }
  }
  const hang = new Map<string, string[]>()
  for (const x of m.matchAll(/\b(?:const|let)\s+([\w$]+)\s*(?::[^=;\n]*)?=(?![=>])\s*/g)) {
    const tu = x.index! + x[0].length
    hang.set(x[1]!, [...(hang.get(x[1]!) ?? []), goc.slice(tu, hetBieuThuc(m, tu)).trim()])
  }
  const tuBang = (bt: string, sau = 0): boolean => {
    const e = bt.trim().replace(/\s+as\s+[\w$]+$/, '')
    if (sau > 8 || !e) return false
    const hien = /^hienPhim\(([\s\S]*)\)$/.exec(e)                       // hienPhim(<từ bảng>) — chỉ đổi chữ hoa lúc hiện
    if (hien && nhap.has('hienPhim')) return tuBang(hien[1]!.replace(/\s*\?\?\s*\[\]$/, ''), sau + 1)
    if (/^[\w$]+(?:\??\.[\w$]+|\[[^[\]]+\])*$/.test(e)) {
      const ten = /^[\w$]+/.exec(e)![0]
      if (nhap.has(ten)) return true
      const ds = hang.get(ten)
      return !!ds?.length && ds.every(d => tuBang(d, sau + 1))
    }
    if (e.startsWith('[')) {                                           // [a, b][i]: mọi phần tử từ bảng
      const me = che(e), het = ngoacDong(me, 0)
      if (!/^(?:\[[^[\]]+\])*$/.test(e.slice(het + 1).trim())) return false
      const phan = tachPhay(e.slice(1, het), me.slice(1, het))
      return phan.length > 0 && phan.every(p => tuBang(p, sau + 1))
    }
    return false
  }
  const khoaTuBang = (k: string) => { const x = /^([\s\S]+)\.join\(\s*(['"])[_-]\2\s*\)$/.exec(k.trim()); return !!x && tuBang(x[1]!) }
  const loi: string[] = []
  const dong = (i: number) => goc.slice(0, i).split('\n').length
  for (const x of m.matchAll(/\bkbds\s*:\s*/g)) {
    const tu = x.index! + x[0].length
    const bt = goc.slice(tu, hetBieuThuc(m, tu)).trim()
    if (/^(?:readonly\s+)?string\[\]$/.test(bt) || cho[bt] || tuBang(bt)) continue
    loi.push(`${tep}:${dong(x.index!)} kbds: ${bt}`)
  }
  for (const x of m.matchAll(/\bdefineShortcuts\s*\(\s*/g)) {
    const tu = x.index! + x[0].length
    if (m[tu] === '{') {                                               // đối tượng viết tại chỗ (một hay nhiều dòng)
      const het = ngoacDong(m, tu)
      for (const muc of tachPhay(goc.slice(tu + 1, het), m.slice(tu + 1, het))) {
        const k = /^\[([\s\S]*?)\]\s*:/.exec(muc)
        if (!k || !khoaTuBang(k[1]!)) loi.push(`${tep}:${dong(tu)} defineShortcuts khóa ${muc.split(':')[0]!.trim()}`)
      }
      continue
    }
    const ds = goc.slice(tu, hetBieuThuc(m, tu)).trim()                // biến / computed khai trong tệp
    const ten = /^[\w$]+/.exec(ds)?.[0] ?? ''
    const dn = hang.get(ten) ?? []
    if (!dn.length) { loi.push(`${tep}:${dong(tu)} defineShortcuts(${ds}) — không thấy ${ten} khai trong tệp`); continue }
    for (const d of dn) {
      const md = che(d)
      let co = 0
      for (let j = 0; j < md.length; j++) {
        const c = md[j]!
        if (c === '[') {
          const het = ngoacDong(md, j), tr = kyTruoc(md, j), sa = kySau(md, het)
          const laKhoa = ('{,'.includes(tr) && tr !== '' && sa.startsWith(':')) || (/[\w$)\]]/.test(tr) && /^=(?![=>])/.test(sa))
          if (!laKhoa) continue
          co++
          if (!khoaTuBang(d.slice(j + 1, het))) loi.push(`${tep}:${dong(tu)} defineShortcuts(${ten}) khóa [${d.slice(j + 1, het)}]`)
        } else if ((c === "'" || c === '"' || c === '`') && '{,'.includes(kyTruoc(md, j)) && kyTruoc(md, j) !== '') {
          const het = md.indexOf(c, j + 1)
          if (het > 0 && kySau(md, het).startsWith(':')) { co++; loi.push(`${tep}:${dong(tu)} defineShortcuts(${ten}) khóa ${d.slice(j, het + 1)}`) }
          if (het > 0) j = het
        }
      }
      if (!co) loi.push(`${tep}:${dong(tu)} defineShortcuts(${ten}) — không thấy khóa nào để soát`)
    }
  }
  return loi
}

/** Biểu thức kbds không lấy thẳng từ bảng nhưng được phép (theo tên tệp) — kèm lý do. */
const CHO_KBDS: Record<string, Record<string, string>> = {
  'AppShell.vue': { 'hienPhim(p.kbds ?? [])': 'lệnh của trang đưa sang Ctrl K — phím đã khai ở sổ (đã soát ở trang khai)' },
  'MapView.vue': { 'KBD[k] ?? [k.toLowerCase()]': 'phím bản đồ: ban-do-leaflet PHIM (bản đồ tự bắt ở pha bắt), KBD chỉ đổi tên phím để hiện — '
    + 'Vitest dựng BAN_DO cùng cách để soát đè trình duyệt và trùng chuỗi g + chữ' },
}

/** Gợi ý phím viết thẳng trong <template>: `:kbds="[…]"` (mảng viết tại chỗ) hay `<UKbd value="…">` (chữ tĩnh, không `:value`). */
function phimThangTrongMau(nguon: string): string[] {
  const m = /<template>([\s\S]*)<\/template>/.exec(nguon)
  if (!m) return []
  const t = m[1]!.replace(/<!--[\s\S]*?-->/g, '')
  return [
    ...[...t.matchAll(/:kbds="\s*\[([^"]*)\]\s*"/g)].map(x => `kbds [${x[1]}]`),
    ...[...t.matchAll(/<UKbd\b[^>]*?\svalue="([^"]*)"/g)].map(x => `UKbd ${x[1]}`),
  ]
}

/** Tệp được giữ gợi ý phím viết thẳng trong template — kèm lý do. */
const CHO_PHIM_MAU: Record<string, string> = {
  'HopPhimTat.vue': 'chữ g của chuỗi "g rồi chữ" nhảy trang: chuỗi do vỏ dựng (PHIM_NHAY_TRANG), hộp chỉ vẽ chữ g đứng trước chữ của trang',
  'TiepNhanTrungTam.vue': 'đang được một phiên khác sửa (29/11/2026) — đổi sang KT.* khi phiên đó gộp xong, rồi bỏ dòng này',
}

describe('mã nguồn giao diện', () => {
  const nguon = import.meta.glob('../src/**/*.{vue,ts}', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
  it('không tự gắn keydown ở cửa sổ / tài liệu — qua useBatPhim (trừ bản đồ bắt ở pha bắt và Nhập đơn đếm có động)', () => {
    expect(Object.keys(nguon).length).toBeGreaterThan(50)
    const CHO = [/document\.addEventListener\('keydown', ngheFim, true\)/, /window\.addEventListener\('keydown', coDong, \{ passive: true \}\)/]
    const sai = Object.entries(nguon).filter(([f]) => !f.endsWith('/api/phim-trang.ts')).flatMap(([f, ma]) =>
      ma.split('\n').filter(d => /addEventListener\(\s*['"]keydown['"]/.test(d) && !CHO.some(c => c.test(d))).map(d => `${f}: ${d.trim()}`))
    expect(sai).toEqual([])
  })
  it('chữ phím khai với sổ (kbds) / khóa defineShortcuts lấy từ api/bang-phim.ts, không viết thẳng — soát theo khối, cả biến / hằng riêng', () => {
    const co = Object.entries(nguon).filter(([, ma]) => /defineShortcuts\s*\(|\bkbds\s*:/.test(ma)).map(([f]) => f.split('/').pop()!)
    for (const f of ['AppShell.vue', 'nhap_don.vue', 'DoiTenTrungTam.vue', 'phim-cot-don.ts', 'huong_dan.vue', 'phim-ra-soat.ts']) expect(co).toContain(f)
    const sai = Object.entries(nguon).filter(([f]) => !f.endsWith('/api/bang-phim.ts'))
      .flatMap(([f, ma]) => soatPhimTep(f, ma, CHO_KBDS[f.split('/').pop()!]))
    expect(sai).toEqual([])
    for (const g of Object.values(CHO_KBDS)) for (const l of Object.values(g)) expect(l.length).toBeGreaterThan(10)
  })
  it('gợi ý phím trong template (:kbds, UKbd) lấy từ bảng phím, không viết thẳng (trừ CHO_PHIM_MAU, có lý do)', () => {
    const sai = Object.entries(nguon).filter(([f]) => f.endsWith('.vue') && !CHO_PHIM_MAU[f.split('/').pop()!])
      .flatMap(([f, ma]) => phimThangTrongMau(ma).map(x => `${f.replace('../src/', '')}: ${x}`))
    expect(sai).toEqual([])
    for (const [ten, ly] of Object.entries(CHO_PHIM_MAU)) {
      expect(ly.length, ten).toBeGreaterThan(10)
      expect(Object.entries(nguon).some(([f, ma]) => f.endsWith('/' + ten) && phimThangTrongMau(ma).length > 0), `${ten} không còn phím viết thẳng — bỏ khỏi danh sách`).toBe(true)
    }
  })
  it('soát được: mảng kbds viết tại chỗ và UKbd chữ tĩnh bị báo; kbds / value động và chú thích thì không', () => {
    expect(phimThangTrongMau('<template><UTooltip :kbds="[\'meta\', \'enter\']" /><UKbd value="K" size="sm" /></template>'))
      .toEqual(["kbds ['meta', 'enter']", 'UKbd K'])
    expect(phimThangTrongMau('<template><UTooltip :kbds="PHIM.luu" /><UKbd :value="k" /><UKbd v-for="k in X" :key="k" :value="k" />'
      + '<!-- <UKbd value="Z" /> --></template>')).toEqual([])
  })
  it('soát được: khóa defineShortcuts viết thẳng — đối tượng nhiều dòng, khóa chuỗi, biến / computed, khóa ghép chuỗi', () => {
    const NHAP = "import { PHIM_NHAP_DON as KN } from '../api/bang-phim'\n"
    expect(soatPhimTep('a.ts', `${NHAP}defineShortcuts({\n  [KN.luu.join('_')]: () => {},\n  meta_p: () => {},\n})`))
      .toEqual(['a.ts:2 defineShortcuts khóa meta_p'])
    expect(soatPhimTep('a.ts', `${NHAP}defineShortcuts({\n  'meta_p': { usingInput: true, handler: f },\n})`)).toHaveLength(1)
    expect(soatPhimTep('a.ts', `${NHAP}const K = ['meta', 'p']\ndefineShortcuts({ [K.join('_')]: f })`)).toHaveLength(1)
    expect(soatPhimTep('a.ts', `${NHAP}const p = computed(() => ({\n  'g-r': () => {},\n}))\ndefineShortcuts(p)`))
      .toEqual(["a.ts:5 defineShortcuts(p) khóa 'g-r'"])
    expect(soatPhimTep('a.ts', `${NHAP}const p = computed(() => {\n  const out: Record<string, unknown> = {}\n`
      + '  for (const c of ds) out[`g-${c}`] = f\n  return out\n})\ndefineShortcuts(p as never)')).toHaveLength(1)
    expect(soatPhimTep('a.ts', `${NHAP}defineShortcuts(q)`)).toHaveLength(1)                                       // biến không khai trong tệp
    // đúng: khóa tính từ bảng — tại chỗ nhiều dòng, trong computed (khóa đối tượng + gán out[…]), qua hằng trung gian
    expect(soatPhimTep('a.vue', `<script setup lang="ts">\n${NHAP}defineShortcuts({\n  [KN.luu.join('_')]: { usingInput: true, handler: f },\n`
      + "  [KN.moi.join('_')]: f,\n})\nconst p = computed(() => {\n  const out: Record<string, unknown> = { [KN.in.join('_')]: { usingInput: true, handler: f } }\n"
      + "  for (const t of ds) {\n    const k = KN.chup_truoc\n    if (k) out[k.join('-')] = () => {}\n  }\n  return out\n})\ndefineShortcuts(p as never)\n</script>"))
      .toEqual([])
  })
  it('soát được: kbds là hằng mảng khai riêng rồi gán, mảng có phần tử viết thẳng, biểu thức điều kiện', () => {
    const NHAP = "import { PHIM_NHAP_DON as KN } from '../api/bang-phim'\n"
    expect(soatPhimTep('a.ts', `${NHAP}const PHIM_IN = ['meta', 'p']\nusePhimTrang(() => [{ nhan: 'In', kbds: PHIM_IN }])`))
      .toEqual(['a.ts:3 kbds: PHIM_IN'])
    expect(soatPhimTep('a.ts', `${NHAP}const A = ['meta', 'p']\nconst PHIM_IN = A\nx({ kbds: PHIM_IN })`)).toHaveLength(1)      // qua hai hằng
    expect(soatPhimTep('a.ts', `${NHAP}x({ kbds: [KN.luu, ['meta', 'x']][i] })`)).toHaveLength(1)
    expect(soatPhimTep('a.ts', `${NHAP}x({ kbds: co ? KN.luu : ['meta', 's'] })`)).toHaveLength(1)
    expect(soatPhimTep('a.ts', `${NHAP}x({ kbds: ['g', chu] })`)).toHaveLength(1)
    expect(soatPhimTep('a.ts', `${NHAP}const PHIM_IN = KN.in\nx({ kbds: PHIM_IN, y: 1 })\nx({ kbds: [KN.luu, KN.moi][i] })\n`
      + "// kbds: ['meta', 'x'] trong chú thích không tính\nconst s = \"kbds: ['meta', 'y']\"\ntype T = { kbds: string[] }")).toEqual([])
  })
})
