// Bố cục hai khung trang Nhập đơn (port KEO_DOI_JS, PR #158): nấc / giới hạn của cụm − % +, nhớ / đọc lại mức phóng; kéo khe, nhấp
// đúp về mặc định và đổi chỗ hai khung qua SplitPane (nhớ localStorage theo khóa của trang).
import { beforeEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import SplitPane from '../src/components/chung/SplitPane.vue'
import {
  docZoom, ghiZoom, kepZoom, KHOA_DOI, KHOA_TRAI, KHOA_ZOOM, MUC_ZOOM, nhanZoom, ZOOM_MAX, ZOOM_MIN, zoomNho, zoomTo,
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
