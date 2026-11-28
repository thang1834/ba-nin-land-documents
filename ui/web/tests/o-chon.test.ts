// Ô chọn gõ được OChon (form Nhập đơn, form Rà soát OCR, lưới thửa của Nhập đơn). Test hành vi, không theo thẻ HTML: viết 29/11/2026 trước
// khi thay ô tự dựng bằng UInputMenu của Nuxt UI (người dùng chốt 28/11/2026: "OChon → UInputMenu giữ hành vi gõ") — chạy được trên cả
// hai bản: mục danh sách tìm theo role="option" trong cả trang (UInputMenu vẽ danh sách ở cuối <body>), gợi ý đang tô là lớp `to` (bản
// cũ) hoặc thuộc tính data-highlighted (Reka). Dữ liệu giả.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { h } from 'vue'
import ui from '@nuxt/ui/vue-plugin'
import UFormField from '@nuxt/ui/components/FormField.vue'
import OChon, { type MucChon } from '../src/components/chung/OChon.vue'

const THON = ['Thôn An Đức, Xã Thử, Tỉnh Thử', 'Thôn Chợ Sa, Xã Thử, Tỉnh Thử']
const LOAI: MucChon[] = [{ value: 'LUA', label: 'LUA', phu: 'Đất trồng lúa' }, { value: 'LUC', label: 'LUC', phu: 'Đất chuyên trồng lúa' },
  { value: 'ONT', label: 'ONT', phu: 'Đất ở tại nông thôn' }]

const dangMo: { unmount(): void }[] = []
afterEach(() => {                                                   // test hỏng giữa chừng không để danh sách sót lại cho test sau
  for (const w of dangMo.splice(0)) { try { w.unmount() } catch { /* đã gỡ */ } }
  document.body.innerHTML = ''
})
function dung(giaTri = '', items: (string | MucChon)[] = THON, them: Record<string, unknown> = {}) {
  const w = mount(OChon, { props: { items, modelValue: giaTri, ...them,
    'onUpdate:modelValue': (v: string) => w.setProps({ modelValue: v }) }, global: { plugins: [ui] }, attachTo: document.body })
  dangMo.push(w)
  return w
}
type W = ReturnType<typeof dung>
const cho = async () => { await flushPromises(); await new Promise(r => setTimeout(r, 5)); await flushPromises() }
const chu = (w: W) => (w.get('input').element as HTMLInputElement).value
function hien(el: Element) {
  for (let p: Element | null = el; p; p = p.parentElement) if ((p as HTMLElement).style?.display === 'none') return false
  return true
}
const muc = () => [...document.querySelectorAll<HTMLElement>('[role="option"]')].filter(hien)
const chuMuc = () => muc().map(x => x.textContent!.trim())
const dangTo = () => muc().filter(x => x.classList.contains('to') || x.hasAttribute('data-highlighted')).map(x => x.textContent!.trim())
async function phim(w: W, key: string, them: Record<string, unknown> = {}) {
  await w.get('input').trigger('keydown', { key, ...them })
  await cho()
}
async function vao(w: W) {
  await w.get('input').trigger('focus')
  await cho()
}
async function go(w: W, s: string) {
  await vao(w)
  await w.get('input').setValue(s)                                   // setValue phát sự kiện input
  await cho()
}
async function roi(w: W) {
  await w.get('input').trigger('blur')
  await cho()
}
/** Bấm chuột vào mục: bản cũ chọn ở mousedown, Reka chọn ở click. Trả về sự kiện mousedown để xem đã chặn mặc định chưa. */
async function bamMuc(el: HTMLElement) {
  const xuong = new MouseEvent('mousedown', { bubbles: true, cancelable: true })
  el.dispatchEvent(xuong)
  el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))
  await cho()
  return xuong
}

describe('OChon — ô chọn gõ được (11/11/2026: không mục "—", không mục "Khác — gõ tay…", gõ thẳng vào ô)', () => {
  it('ô trống để trống: không chữ mờ; vào ô xổ đủ các mục thật, không tô mục nào; vào rồi ra không gõ gì thì không đổi', async () => {
    const w = dung()
    expect(w.get('input').attributes('placeholder')).toBeUndefined()
    expect(chu(w)).toBe('')
    await vao(w)
    expect(chuMuc()).toEqual(THON)
    expect(dangTo()).toEqual([])
    await roi(w)
    expect(w.props('modelValue')).toBe('')
    w.unmount()
  })

  it('vào ô đang có giá trị: tô sẵn mục đang chọn; rời ô không gõ gì thì giữ nguyên', async () => {
    const w = dung(THON[1])
    expect(chu(w)).toBe(THON[1])
    await vao(w)
    expect(dangTo()).toEqual([THON[1]])
    await roi(w)
    expect(w.props('modelValue')).toBe(THON[1])
    w.unmount()
  })

  it('gõ không dấu lọc (mọi từ phải khớp), gợi ý khớp đầu được tô; Enter hoặc rời ô (Tab) nhận gợi ý đang tô', async () => {
    const w = dung()
    await go(w, 'cho')
    expect(chuMuc()).toEqual([THON[1]])
    expect(dangTo()).toEqual([THON[1]])
    await phim(w, 'Enter')
    expect(w.props('modelValue')).toBe(THON[1])
    expect(chu(w)).toBe(THON[1])
    await go(w, 'an duc')
    expect(chuMuc()).toEqual([THON[0]])
    await roi(w)
    expect(w.props('modelValue')).toBe(THON[0])
    expect(chu(w)).toBe(THON[0])
    w.unmount()
  })

  it('29/11/2026 (kiểm chéo #881) — gõ dở rồi bấm chuột ra ngoài: danh sách đóng ở pointerdown, TRƯỚC khi ô mất tiêu điểm — vẫn nhận gợi ý đang tô', async () => {
    const ngoai = document.body.appendChild(document.createElement('div'))
    const w = dung()
    await go(w, 'cho')
    expect(dangTo()).toEqual([THON[1]])
    ngoai.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, cancelable: true }))
    await cho()
    expect(muc()).toHaveLength(0)                                     // danh sách đã đóng trước blur (đúng đường đi của chuột thật)
    await roi(w)
    expect(w.props('modelValue')).toBe(THON[1])
    expect(chu(w)).toBe(THON[1])
    const k = dung('', LOAI)                                         // ô Mục đích: mã loại đất có chữ phụ
    await go(k, 'lu')
    expect(dangTo()).toEqual(['LUAĐất trồng lúa'])
    ngoai.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, cancelable: true }))
    await cho()
    await roi(k)
    expect(k.props('modelValue')).toBe('LUA')
  })

  it('29/11/2026 (kiểm chéo #881) — gõ dở rồi Tab (tiêu điểm sang ô kế thật): nhận gợi ý đang tô; Esc rồi Tab: giữ đúng chữ đang gõ', async () => {
    const ke = document.body.appendChild(document.createElement('input'))
    const w = dung('', LOAI)
    const o = w.get('input').element as HTMLInputElement
    o.focus()
    await go(w, 'nong')
    expect(dangTo()).toEqual(['ONTĐất ở tại nông thôn'])
    await phim(w, 'Tab')
    ke.focus()
    await cho()
    expect(document.activeElement).toBe(ke)
    expect(w.props('modelValue')).toBe('ONT')
    o.focus()
    await go(w, 'lu')
    await phim(w, 'Escape')
    await phim(w, 'Tab')
    ke.focus()
    await cho()
    expect(w.props('modelValue')).toBe('lu')
  })

  it('không gợi ý nào khớp → danh sách ẩn, giữ nguyên chữ đã gõ (bỏ khoảng trắng hai đầu) làm giá trị — Enter hoặc rời ô', async () => {
    const w = dung(THON[0])
    await go(w, '  Số 5, phố Mới ')
    expect(muc()).toHaveLength(0)
    await phim(w, 'Enter')
    expect(w.props('modelValue')).toBe('Số 5, phố Mới')
    expect(chu(w)).toBe('Số 5, phố Mới')
    await roi(w)
    await go(w, '20 năm')
    await roi(w)
    expect(w.props('modelValue')).toBe('20 năm')
    expect(chu(w)).toBe('20 năm')
    w.unmount()
  })

  it('xóa trắng ô → không tô gợi ý nào; rời ô hoặc Enter → bỏ giá trị (không nhận mục đầu danh sách)', async () => {
    const w = dung(THON[1])
    await go(w, '')
    expect(dangTo()).toEqual([])
    await roi(w)
    expect(w.props('modelValue')).toBe('')
    const k = dung(THON[1])
    await go(k, 'x')
    await k.get('input').setValue('')
    await cho()
    await phim(k, 'Enter')
    expect(k.props('modelValue')).toBe('')
    k.unmount()
    w.unmount()
  })

  it('Esc: đóng danh sách, giữ chữ đang gõ — rời ô nhận đúng chữ ấy dù trùng một phần với gợi ý', async () => {
    const w = dung('', ['Lâu dài', '50 năm'])
    await go(w, 'Lâu')
    expect(dangTo()).toEqual(['Lâu dài'])
    await phim(w, 'Escape')
    expect(muc()).toHaveLength(0)
    expect(chu(w)).toBe('Lâu')
    await roi(w)
    expect(w.props('modelValue')).toBe('Lâu')
    w.unmount()
  })

  it('gõ trùng hẳn một mục (không kể dấu, hoa thường) → mục đó, kể cả khi mục khác đứng trước cũng khớp; lọc theo cả chữ phụ, ô chỉ hiện nhãn', async () => {
    const w = dung('', LOAI)
    await go(w, 'luc')                                               // "lúa" có trong tên của cả LUA lẫn LUC; "luc" trùng mã LUC
    expect(dangTo()).toEqual(['LUCĐất chuyên trồng lúa'])
    await roi(w)
    expect(w.props('modelValue')).toBe('LUC')
    await go(w, 'nong thon')
    expect(chuMuc()).toEqual(['ONTĐất ở tại nông thôn'])
    await phim(w, 'Enter')
    expect(w.props('modelValue')).toBe('ONT')
    expect(chu(w)).toBe('ONT')
    w.unmount()
  })

  it('mục có giá trị khác nhãn (thôn của lưới nhiều thửa): ô hiện nhãn, giá trị là value; giá trị ngoài danh sách hiện nguyên văn', async () => {
    const THON_NGAN: MucChon[] = THON.map(a => ({ value: a, label: a.split(',')[0]! }))
    const w = dung(THON[0], THON_NGAN)
    expect(chu(w)).toBe('Thôn An Đức')
    await go(w, 'cho sa')
    await phim(w, 'Enter')
    expect(w.props('modelValue')).toBe(THON[1])
    expect(chu(w)).toBe('Thôn Chợ Sa')
    w.unmount()
    const k = dung('Xóm Mới', THON_NGAN)
    expect(chu(k)).toBe('Xóm Mới')
    k.unmount()
  })

  it('tuDo = false: chữ không khớp mục nào thì trả ô về giá trị cũ', async () => {
    const w = dung(THON[0], THON, { tuDo: false })
    await go(w, 'zzz')
    await roi(w)
    expect(w.props('modelValue')).toBe(THON[0])
    expect(chu(w)).toBe(THON[0])
    w.unmount()
  })

  it('↓ mở danh sách khi đang đóng; chưa tô gì thì ↓ tô mục đầu, ↑ tô mục cuối, đi vòng; rê chuột không đổi gợi ý đang tô', async () => {
    const w = dung()
    await vao(w)
    await phim(w, 'Escape')
    expect(muc()).toHaveLength(0)
    await phim(w, 'ArrowDown')                                       // đóng → mở lại, chưa tô gì
    expect(chuMuc()).toEqual(THON)
    expect(dangTo()).toEqual([])
    await phim(w, 'ArrowDown')
    expect(dangTo()).toEqual([THON[0]])
    muc()[1]!.dispatchEvent(new MouseEvent('mousemove', { bubbles: true }))
    muc()[1]!.dispatchEvent(new PointerEvent('pointermove', { bubbles: true }))
    await cho()
    expect(dangTo()).toEqual([THON[0]])
    await phim(w, 'ArrowDown')
    await phim(w, 'ArrowDown')                                       // từ mục cuối về mục đầu
    expect(dangTo()).toEqual([THON[0]])
    await phim(w, 'Enter')
    expect(w.props('modelValue')).toBe(THON[0])
    w.unmount()
    const k = dung()
    await vao(k)
    await phim(k, 'ArrowUp')
    expect(dangTo()).toEqual([THON[1]])
    k.unmount()
  })

  it('bấm chuột vào mục thì chọn mục đó, không lấy tiêu điểm khỏi ô (chặn mặc định của mousedown)', async () => {
    const w = dung()
    await vao(w)
    const xuong = await bamMuc(muc()[1]!)
    expect(xuong.defaultPrevented).toBe(true)
    expect(w.props('modelValue')).toBe(THON[1])
    expect(chu(w)).toBe(THON[1])
    expect(muc()).toHaveLength(0)
    w.unmount()
  })

  it('một điểm dừng Tab: chỉ ô gõ nhận Tab (nút, mục danh sách không nhận); khongTab: ô không là điểm dừng Tab', async () => {
    const w = dung()
    await vao(w)
    const nhanTab = [...document.querySelectorAll<HTMLElement>('input, button, [tabindex]')]
      .filter(el => (w.element.contains(el) || el.closest('[role="listbox"]')) && el.getAttribute('tabindex') !== '-1' && el.tabIndex !== -1)
    expect(nhanTab).toEqual([w.get('input').element])
    w.unmount()
    const k = dung('', THON, { khongTab: true })
    expect(k.get('input').attributes('tabindex')).toBe('-1')
    k.unmount()
  })

  it('29/11/2026 — Tab sau ô có danh sách dài không rơi về <body>: khung cuộn của danh sách không nằm trong thứ tự Tab ngay sau ô', async () => {
    const w = dung('', Array.from({ length: 80 }, (_, i) => String(2026 - i)))
    await vao(w)
    const ds = document.querySelector<HTMLElement>('[role="listbox"]')!
    expect(ds).not.toBeNull()
    expect(!w.element.contains(ds) || ds.getAttribute('tabindex') === '-1').toBe(true)
    w.unmount()
  })

  it('29/11/2026 — nhãn UFormField trỏ vào ô gõ (bấm chữ nhãn là vào ô)', async () => {
    const f = mount({ render: () => h(UFormField, { label: 'Địa chỉ' }, () => h(OChon, { items: THON, modelValue: '' })) },
      { global: { plugins: [ui] }, attachTo: document.body })
    dangMo.push(f)
    const nhan = f.get('label')
    expect(nhan.attributes('for')).toBeTruthy()
    expect(f.get('input').attributes('id')).toBe(nhan.attributes('for'))
    f.unmount()
  })

  it('vào ô bôi đen cả chữ (gõ đè ngay); giuConTro: con trỏ ở đúng chỗ bấm, không bôi đen', async () => {
    const w = dung(THON[0])
    const boiDen = vi.spyOn(w.get('input').element as HTMLInputElement, 'select')
    await vao(w)
    expect(boiDen).toHaveBeenCalled()
    w.unmount()
    const k = dung('', ['Chết'], { giuConTro: true })
    const kBoiDen = vi.spyOn(k.get('input').element as HTMLInputElement, 'select')
    await vao(k)
    expect(kBoiDen).not.toHaveBeenCalled()
    k.unmount()
  })

  it('nhe (lưới nhiều thửa, 29/11/2026): chưa có tiêu điểm là ô chữ chỉ đọc; vào ô thì dựng ô chọn và đưa tiêu điểm sang; rời ô thì về ô chữ', async () => {
    const w = dung(THON[0], THON, { nhe: true, khongTab: true })
    expect(w.find('[role="combobox"]').exists()).toBe(false)
    expect(chu(w)).toBe(THON[0])
    expect(w.get('input').attributes('tabindex')).toBe('-1')
    ;(w.get('input').element as HTMLInputElement).focus()
    await cho()
    const o = w.get('input[role="combobox"]')
    expect(document.activeElement).toBe(o.element)
    expect(o.attributes('tabindex')).toBe('-1')
    expect(chuMuc()).toEqual(THON)
    await o.setValue('cho')
    await cho()
    await phim(w, 'Enter')
    expect(w.props('modelValue')).toBe(THON[1])
    await roi(w)
    expect(w.find('[role="combobox"]').exists()).toBe(false)
    expect(chu(w)).toBe(THON[1])
  })

  it('danh sách năm (ô Sử dụng từ thời điểm): gõ vài số lọc năm, chữ ngoài danh sách giữ nguyên', async () => {
    const w = dung('', ['2026', '2025', '1993', '1992'])
    await go(w, '199')
    expect(chuMuc()).toEqual(['1993', '1992'])
    await phim(w, 'Enter')
    expect(w.props('modelValue')).toBe('1993')
    await roi(w)
    await go(w, 'trước 1980')
    await roi(w)
    expect(w.props('modelValue')).toBe('trước 1980')
    w.unmount()
  })
})
