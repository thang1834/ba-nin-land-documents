// Bố cục hai khung trang Nhập đơn (port KEO_DOI_JS, PR #158): nấc / giới hạn của cụm − % +, nhớ / đọc lại mức phóng; chuyển phím
// lật trang sang bản xem trước; đổi độ rộng ở khe, nhấp đúp về mặc định và đổi chỗ hai khung qua SplitPane (nhớ localStorage theo khóa của trang).
import { beforeEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import SplitPane from '../src/components/chung/SplitPane.vue'
import {
  COT_THUA, cotKe, cotThuaMacDinh, dienDong, docCotThua, docZoom, doiCho, dongTaiY, ghiCotThua, ghiZoom, huongLat, huongRoiO, kepZoom, KHOA_COT_THUA,
  KHOA_DOI, KHOA_TRAI, KHOA_ZOOM, laPhimIn, MUC_ZOOM, nhanZoom, type SuKienPhim, thuTuCotHopLe, ZOOM_MAX, ZOOM_MIN, zoomNho, zoomTo,
} from '../src/components/nhap_don/bo-cuc'
import { dongTrong } from '../src/components/nhap_don/don'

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

describe('Ctrl + P = nút In đơn (laPhimIn, 12/11/2026)', () => {
  const phim = (key: string, them: Partial<Parameters<typeof laPhimIn>[0]> = {}) =>
    ({ key, ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, repeat: false, ...them })

  it('Ctrl + P / ⌘ + P (cả khi bật Caps Lock); P trần, kèm Shift / Alt, giữ phím lặp lại, phím khác → không', () => {
    expect(laPhimIn(phim('p', { ctrlKey: true }))).toBe(true)
    expect(laPhimIn(phim('P', { ctrlKey: true }))).toBe(true)
    expect(laPhimIn(phim('p', { metaKey: true }))).toBe(true)
    expect(laPhimIn(phim('p'))).toBe(false)
    expect(laPhimIn(phim('p', { ctrlKey: true, shiftKey: true }))).toBe(false)
    expect(laPhimIn(phim('p', { ctrlKey: true, altKey: true }))).toBe(false)
    expect(laPhimIn(phim('p', { ctrlKey: true, repeat: true }))).toBe(false)
    expect(laPhimIn(phim('d', { ctrlKey: true }))).toBe(false)
  })

  it('có hộp thoại đang mở hoặc chưa có bản xem trước → không nhận (phím về trình duyệt)', () => {
    expect(laPhimIn(phim('p', { ctrlKey: true }), true)).toBe(false)
    expect(laPhimIn(phim('p', { ctrlKey: true }), false, false)).toBe(false)
    expect(laPhimIn(phim('p', { ctrlKey: true }), false, true)).toBe(true)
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

describe('kéo khe / đổi chỗ hai khung (SplitPane — USplitter — với khóa của trang Nhập đơn)', () => {
  function gan() {
    return mount(SplitPane, { props: { nhoTrai: KHOA_TRAI, nhoDoi: KHOA_DOI, macDinh: 50, xep: true },
      slots: { trai: '<form>form</form>', phai: '<div class="xem">xem</div>' }, attachTo: document.body })
  }
  // cỡ khối trái (form) theo % — thuộc tính data-panel-size của khối USplitter chứa nó
  const rong = (w: ReturnType<typeof gan>) => w.get('.gtdd-chia__o-trai').attributes('data-panel-size')
  const thuTu = (w: ReturnType<typeof gan>) => w.findAll('form, .xem').map(e => e.element.tagName)

  it('mặc định chia đôi; đọc lại độ rộng đã nhớ (kẹp 25–70 %)', async () => {
    let w = gan()
    await nextTick()
    expect(rong(w)).toBe('50.0')
    w.unmount()
    localStorage.setItem(KHOA_TRAI, '62.5')
    w = gan()
    await nextTick()
    expect(rong(w)).toBe('62.5')
    expect(localStorage.getItem(KHOA_TRAI)).toBe('62.5')              // lúc dựng không ghi lại
    w.unmount()
    localStorage.setItem(KHOA_TRAI, '640')       // giá trị px kiểu cũ (nếu có) không làm khung vượt giới hạn
    w = gan()
    await nextTick()
    expect(rong(w)).toBe('70.0')
    w.unmount()
  })

  it('đổi độ rộng ở khe (phím → khi khe giữ tiêu điểm) nhớ %, nhấp đúp về chia đôi và quên', async () => {
    const w = gan()
    await nextTick()
    const khe = w.get('[data-slot="handle"]')
    await khe.trigger('keydown', { key: 'ArrowRight' })               // mỗi lần 10 %
    await nextTick()
    expect(rong(w)).toBe('60.0')
    expect(localStorage.getItem(KHOA_TRAI)).toBe('60')
    await khe.trigger('keydown', { key: 'ArrowRight' })
    await khe.trigger('keydown', { key: 'ArrowRight' })
    await nextTick()
    expect(rong(w)).toBe('70.0')                                      // kẹp trên
    await w.get('.gtdd-chia__nam').trigger('dblclick')
    await nextTick()
    expect(rong(w)).toBe('50.0')
    expect(localStorage.getItem(KHOA_TRAI)).toBeNull()
    w.unmount()
  })

  it('đổi chỗ: lật bên, nhớ "1" / "0", mở lại giữ lựa chọn; thứ tự DOM (phím Tab) theo thứ tự trên màn hình, độ rộng form giữ nguyên', async () => {
    localStorage.setItem(KHOA_TRAI, '40')
    let w = gan()
    await nextTick()
    expect(thuTu(w)).toEqual(['FORM', 'DIV'])
    ;(w.vm as unknown as { doiBen: () => void }).doiBen()
    await nextTick()
    expect(thuTu(w)).toEqual(['DIV', 'FORM'])
    expect(rong(w)).toBe('40.0')
    expect(localStorage.getItem(KHOA_DOI)).toBe('1')
    w.unmount()
    w = gan()
    await nextTick()
    expect(thuTu(w)).toEqual(['DIV', 'FORM'])
    ;(w.vm as unknown as { doiBen: () => void }).doiBen()
    await nextTick()
    expect(localStorage.getItem(KHOA_DOI)).toBe('0')
    expect(thuTu(w)).toEqual(['FORM', 'DIV'])
    expect(w.get('.gtdd-chia').classes()).toContain('gtdd-chia--xep')
    w.unmount()
  })
})

describe('thứ tự cột lưới nhiều thửa (bo-cuc.ts)', () => {
  it('dời cột tới trước / sau cột đích, không mất cột nào', () => {
    expect(doiCho(COT_THUA, 'nguon_goc', 'thua', false)[0]).toBe('nguon_goc')
    expect(doiCho(COT_THUA, 'thua', 'to', true).slice(0, 3)).toEqual(['to', 'thua', 'pl'])
    expect(doiCho(COT_THUA, 'dia_chi', 'nguon_goc', true).at(-1)).toBe('dia_chi')
    expect(doiCho(COT_THUA, 'to', 'thua', true)).toEqual([...COT_THUA])          // thả ngay sau cột đứng trước nó: giữ nguyên
    expect(doiCho(COT_THUA, 'to', 'to', false)).toEqual([...COT_THUA])
    for (const k of COT_THUA) expect(thuTuCotHopLe(doiCho(COT_THUA, k, 'dien_tich', false))).toBe(true)
  })

  it('nhớ theo trình duyệt; giá trị hỏng / thiếu cột / trùng cột → mặc định', () => {
    expect(docCotThua()).toEqual([...COT_THUA])
    const moi = doiCho(COT_THUA, 'dia_chi', 'thua', false)
    ghiCotThua(moi)
    expect(docCotThua()).toEqual(moi)
    expect(cotThuaMacDinh(moi)).toBe(false)
    expect(cotThuaMacDinh(docCotThua({ getItem: () => null }))).toBe(true)
    for (const hong of ['{', '"thua"', '["thua","to"]', JSON.stringify([...COT_THUA.slice(1), 'la']),
      JSON.stringify([...COT_THUA.slice(1), COT_THUA[1]])]) {
      localStorage.setItem(KHOA_COT_THUA, hong)
      expect(docCotThua()).toEqual([...COT_THUA])
    }
    expect(docCotThua({ getItem: () => { throw new Error('chặn') } })).toEqual([...COT_THUA])
  })
})

describe('chép ô / cả dòng như Excel (bo-cuc.ts)', () => {
  const bang = () => {
    const ds = [dongTrong(), dongTrong(), dongTrong(), dongTrong()]
    Object.assign(ds[0]!, { thua: '458', to: '73', dia_chi: 'Thôn A, Xã B, Thành phố C', dien_tich: '120', loai_dat: 'LUC', thoi_han: '20 năm',
      nguon_goc: 'Nhà nước giao' })
    ds[3]!.thua = '9'
    return ds
  }

  it('kéo ô xuống: chỉ cột đó đổi, các cột khác giữ nguyên', () => {
    const ds = bang()
    expect(dienDong(ds, 0, 2, 'to')).toEqual([1, 2])
    expect(ds.map(r => r.to)).toEqual(['73', '73', '73', ''])
    expect(ds.map(r => r.thua)).toEqual(['458', '', '', '9'])
  })

  it('chữ gõ tay ngoài danh sách chép như mọi giá trị; cột PL không có gì để chép', () => {
    const ds = bang()
    dienDong(ds, 0, 1, 'thoi_han')
    expect(ds[1]!.thoi_han).toBe('20 năm')
    expect(dienDong(ds, 0, 3, 'pl')).toEqual([])
  })

  it('kéo cột số dòng: cả dòng giống nhau; kéo lên, kéo quá bảng thì kẹp', () => {
    const ds = bang()
    expect(dienDong(ds, 0, 99, '*')).toEqual([1, 2, 3])
    expect(ds[3]).toEqual(ds[0])
    expect(ds[3]).not.toBe(ds[0])
    const ds2 = bang()
    expect(dienDong(ds2, 3, -5, 'thua')).toEqual([0, 1, 2])
    expect(ds2.map(r => r.thua)).toEqual(['9', '9', '9', '9'])
    expect(dienDong(ds2, 7, 0, '*')).toEqual([])                     // dòng nguồn không có
    expect(dienDong(ds2, 1, 1, '*')).toEqual([])
  })

  it('dòng dưới con trỏ', () => {
    expect(dongTaiY([40, 80, 120], 10)).toBe(0)
    expect(dongTaiY([40, 80, 120], 40)).toBe(1)
    expect(dongTaiY([40, 80, 120], 119)).toBe(2)
    expect(dongTaiY([40, 80, 120], 500)).toBe(2)
    expect(dongTaiY([], 5)).toBe(0)
  })
})

describe('← → sang ô bên cạnh của lưới nhiều thửa (bo-cuc.ts, 12/11/2026)', () => {
  it('ô trống / con trỏ chữ ở mép: rời ô về phía đó; con trỏ giữa chữ: phím của con trỏ chữ', () => {
    expect(huongRoiO('ArrowRight', 0, 0, 0)).toBe(1)                 // ô trống
    expect(huongRoiO('ArrowLeft', 0, 0, 0)).toBe(-1)
    expect(huongRoiO('ArrowRight', 3, 3, 3)).toBe(1)                 // "458|" → sang phải
    expect(huongRoiO('ArrowLeft', 3, 3, 3)).toBe(0)                  // "458|" ← đi trong chữ
    expect(huongRoiO('ArrowLeft', 0, 0, 3)).toBe(-1)                 // "|458" → sang trái
    expect(huongRoiO('ArrowRight', 0, 0, 3)).toBe(0)
    expect(huongRoiO('ArrowRight', 1, 1, 3)).toBe(0)
    expect(huongRoiO('ArrowLeft', 1, 1, 3)).toBe(0)
  })

  it('cả ô đang bôi đen (ô vừa vào bằng phím): ← → đều rời ô; bôi đen một phần thì không', () => {
    expect(huongRoiO('ArrowRight', 0, 14, 14)).toBe(1)
    expect(huongRoiO('ArrowLeft', 0, 14, 14)).toBe(-1)
    expect(huongRoiO('ArrowRight', 0, 5, 14)).toBe(0)
    expect(huongRoiO('ArrowLeft', 5, 14, 14)).toBe(0)
  })

  it('phím khác, ô không có vùng chọn (selectionStart null): không rời ô', () => {
    expect(huongRoiO('ArrowDown', 0, 0, 0)).toBe(0)
    expect(huongRoiO('ArrowRight', null, null, 2)).toBe(0)
  })

  it('cột kế: theo thứ tự đang bày, bỏ qua PL, hết hàng thì dừng', () => {
    expect(cotKe(COT_THUA, 'thua', 1)).toBe('to')
    expect(cotKe(COT_THUA, 'to', 1)).toBe('dia_chi')                 // nhảy qua PL
    expect(cotKe(COT_THUA, 'dia_chi', -1)).toBe('to')
    expect(cotKe(COT_THUA, 'thua', -1)).toBeNull()
    expect(cotKe(COT_THUA, 'nguon_goc', 1)).toBeNull()
    const doi = doiCho(COT_THUA, 'to', 'thua', false)                // Tờ đứng trước Thửa (như ảnh người dùng gửi), PL cuối hàng
    const plCuoi = doiCho(doi, 'pl', 'nguon_goc', true)
    expect(cotKe(doi, 'to', 1)).toBe('thua')
    expect(cotKe(doi, 'to', -1)).toBeNull()
    expect(cotKe(plCuoi, 'nguon_goc', 1)).toBeNull()                 // sau Nguồn gốc chỉ còn PL
    expect(cotKe(['thua'], 'to', 1)).toBeNull()                      // khóa không có trong thứ tự
  })
})
