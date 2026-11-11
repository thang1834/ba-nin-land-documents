// Bố cục hai khung trang Nhập đơn (port KEO_DOI_JS, PR #158): nấc / giới hạn của cụm − % +, nhớ / đọc lại mức phóng; chuyển phím
// lật trang sang bản xem trước; kéo khe, nhấp đúp về mặc định và đổi chỗ hai khung qua SplitPane (nhớ localStorage theo khóa của trang).
import { beforeEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import SplitPane from '../src/components/chung/SplitPane.vue'
import {
  docZoom, ghiZoom, huongLat, kepZoom, KHOA_DOI, KHOA_TRAI, KHOA_ZOOM, MUC_ZOOM, nhanZoom, type SuKienPhim, ZOOM_MAX, ZOOM_MIN, zoomNho,
  zoomTo,
} from '../src/components/nhap_don/bo-cuc'

beforeEach(() => localStorage.clear())

describe('cụm − % + (bo-cuc.ts)', () => {
  it('nấc như KEO_DOI_JS, kẹp 0,5–3', () => {
    expect(MUC_ZOOM[0]).toBe(ZOOM_MIN)
    expect(MUC_ZOOM[MUC_ZOOM.length - 1]).toBe(ZOOM_MAX)
    expect(zoomTo(1)).toBe(1.1)
    expect(zoomNho(1)).toBe(0.9)
    expect(zoomTo(3)).toBe(3)
    expect(zoomNho(0.5)).toBe(0.5)
    expect(zoomTo(1.17)).toBe(1.25)               // mức lẻ của Ctrl + lăn chuột → nấc gần nhất phía trên / dưới
    expect(zoomNho(1.17)).toBe(1.1)
    expect(kepZoom(5)).toBe(3)
    expect(kepZoom(0.1)).toBe(0.5)
    expect(kepZoom(Number.NaN)).toBe(1)
    expect(kepZoom(0)).toBe(1)
  })

  it('nhãn % làm tròn', () => {
    expect(nhanZoom(1)).toBe('100%')
    expect(nhanZoom(0.67)).toBe('67%')
    expect(nhanZoom(1.234)).toBe('123%')
  })

  it('nhớ / đọc lại cùng khóa với script của bản xem trước; giá trị hỏng / chưa có → 1', () => {
    expect(docZoom()).toBe(1)
    expect(ghiZoom(9)).toBe(3)
    expect(localStorage.getItem(KHOA_ZOOM)).toBe('3')
    expect(docZoom()).toBe(3)
    localStorage.setItem(KHOA_ZOOM, 'hỏng')
    expect(docZoom()).toBe(1)
    localStorage.setItem(KHOA_ZOOM, '0.2')        // giá trị ngoài giới hạn: đọc lại vẫn kẹp
    expect(docZoom()).toBe(0.5)
  })

  it('trình duyệt chặn lưu: không ném lỗi', () => {
    const hong = { getItem: () => { throw new Error('chặn') }, setItem: () => { throw new Error('chặn') } }
    expect(docZoom(hong)).toBe(1)
    expect(ghiZoom(2, hong)).toBe(2)
    expect(docZoom(null)).toBe(1)
  })
})

describe('chuyển phím lật trang sang bản xem trước (huongLat)', () => {
  const phim = (key: string, target: EventTarget | null = document.body, them: Partial<SuKienPhim> = {}): SuKienPhim =>
    ({ key, altKey: false, ctrlKey: false, metaKey: false, defaultPrevented: false, target, ...them })
  function the(html: string, chon: string): Element {
    const goc = document.createElement('div')
    goc.innerHTML = html
    document.body.append(goc)
    return goc.querySelector(chon)!
  }
  beforeEach(() => { document.body.innerHTML = '' })

  it('← PageUp trang trước, → PageDown trang sau (như KEO_DOI_JS); phím khác (↑ ↓ Home End) không chuyển', () => {
    expect(huongLat(phim('ArrowLeft'))).toBe(-1)
    expect(huongLat(phim('PageUp'))).toBe(-1)
    expect(huongLat(phim('ArrowRight'))).toBe(1)
    expect(huongLat(phim('PageDown'))).toBe(1)
    for (const k of ['ArrowUp', 'ArrowDown', 'Home', 'End', 'a', 'Enter']) expect(huongLat(phim(k))).toBe(0)
    expect(huongLat(phim('ArrowRight', null))).toBe(1)
  })

  it('kèm Alt / Ctrl / ⌘, phím đã có ô xử lý, hay đang có hộp thoại mở → không chuyển', () => {
    expect(huongLat(phim('ArrowRight', document.body, { altKey: true }))).toBe(0)
    expect(huongLat(phim('ArrowRight', document.body, { ctrlKey: true }))).toBe(0)
    expect(huongLat(phim('ArrowRight', document.body, { metaKey: true }))).toBe(0)
    expect(huongLat(phim('ArrowRight', document.body, { defaultPrevented: true }))).toBe(0)
    expect(huongLat(phim('ArrowRight'), true)).toBe(0)
  })

  it('con trỏ ở ô nhập / ô chọn / nhóm nút chọn / trong popover, hộp thoại → không chuyển; ở nút thường → chuyển', () => {
    for (const [html, chon] of [
      ['<input>', 'input'], ['<textarea></textarea>', 'textarea'], ['<select><option>a</option></select>', 'select'],
      ['<div contenteditable="true"><b>x</b></div>', 'b'], ['<button role="combobox">Thôn</button>', 'button'],
      ['<div role="radiogroup"><button role="radio">Chỉ năm</button></div>', '[role=radio]'],
      ['<div role="dialog"><button>Lưu</button></div>', 'button'], ['<div role="listbox"><div role="option">a</div></div>', '[role=option]'],
    ] as const) {
      expect(huongLat(phim('ArrowLeft', the(html, chon))), html).toBe(0)
    }
    expect(huongLat(phim('ArrowLeft', the('<div contenteditable="false"><button>x</button></div>', 'button')))).toBe(-1)
    expect(huongLat(phim('PageDown', the('<div class="nd-nut"><button>In đơn</button></div>', 'button')))).toBe(1)
  })
})

describe('kéo khe / đổi chỗ hai khung (SplitPane với khóa của trang Nhập đơn)', () => {
  function gan() {
    return mount(SplitPane, { props: { nhoTrai: KHOA_TRAI, nhoDoi: KHOA_DOI, macDinh: 50, xep: true },
      slots: { trai: '<form>form</form>', phai: '<div>xem</div>' }, attachTo: document.body })
  }
  const rong = (w: ReturnType<typeof gan>) => (w.get('.gtdd-chia__trai').element as HTMLElement).style.flexBasis

  it('mặc định chia đôi; đọc lại độ rộng đã nhớ (kẹp 25–70 %)', () => {
    let w = gan()
    expect(rong(w)).toBe('50%')
    w.unmount()
    localStorage.setItem(KHOA_TRAI, '62.5')
    w = gan()
    expect(rong(w)).toBe('62.5%')
    w.unmount()
    localStorage.setItem(KHOA_TRAI, '640')       // giá trị px kiểu cũ (nếu có) không làm khung vượt giới hạn
    w = gan()
    expect(rong(w)).toBe('70%')
    w.unmount()
  })

  it('kéo khe nhớ %, nhấp đúp về chia đôi và quên', async () => {
    const w = gan()
    const el = w.get('.gtdd-chia').element as HTMLElement
    el.getBoundingClientRect = () => ({ left: 0, top: 0, width: 1000, height: 600, right: 1000, bottom: 600, x: 0, y: 0, toJSON() {} })
    const khe = w.get('.gtdd-chia__khe')
    ;(khe.element as HTMLElement).setPointerCapture = () => {}
    await khe.trigger('pointerdown', { pointerId: 1 })
    await khe.trigger('pointermove', { pointerId: 1, clientX: 900 })
    expect(rong(w)).toBe('70%')                                      // kẹp trên
    await khe.trigger('pointermove', { pointerId: 1, clientX: 400 })
    await khe.trigger('pointerup', { pointerId: 1 })
    expect(rong(w)).toBe('40%')
    expect(localStorage.getItem(KHOA_TRAI)).toBe('40')
    await khe.trigger('dblclick')
    expect(rong(w)).toBe('50%')
    expect(localStorage.getItem(KHOA_TRAI)).toBeNull()
    w.unmount()
  })

  it('đổi chỗ: lật bên, nhớ "1" / "0", mở lại giữ lựa chọn; thứ tự DOM (phím Tab) giữ form trước', async () => {
    let w = gan()
    expect(w.get('.gtdd-chia').classes()).not.toContain('gtdd-chia--doi')
    ;(w.vm as unknown as { doiBen: () => void }).doiBen()
    await nextTick()
    expect(w.get('.gtdd-chia').classes()).toContain('gtdd-chia--doi')
    expect(localStorage.getItem(KHOA_DOI)).toBe('1')
    expect(w.get('.gtdd-chia').element.firstElementChild?.querySelector('form')).not.toBeNull()
    w.unmount()
    w = gan()
    expect(w.get('.gtdd-chia').classes()).toContain('gtdd-chia--doi')
    ;(w.vm as unknown as { doiBen: () => void }).doiBen()
    expect(localStorage.getItem(KHOA_DOI)).toBe('0')
    expect(w.get('.gtdd-chia').classes()).toContain('gtdd-chia--xep')
    w.unmount()
  })
})
