// Các thành phần dùng chung dựng trên Nuxt UI (UPagination, UStepper, UBadge, USplitter, USkeleton): hành vi mà trang dựa vào —
// phát đúng sự kiện, giữ đúng thứ tự khối, nhớ đúng khóa localStorage. Dựng thật bằng plugin của Nuxt UI (không giả thành phần).
import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, h, nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { TooltipProvider } from 'reka-ui'
import ui from '@nuxt/ui/vue-plugin'
import KhungCho from '../src/components/chung/KhungCho.vue'
import NhanTrangThai from '../src/components/chung/NhanTrangThai.vue'
import Paginator from '../src/components/chung/Paginator.vue'
import SplitPane from '../src/components/chung/SplitPane.vue'
import ThanhBuoc from '../src/components/chung/ThanhBuoc.vue'

const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => null } }] })
const global = { plugins: [router, ui] }

afterEach(() => localStorage.clear())

describe('Paginator (UPagination)', () => {
  it('một trang: chỉ còn câu số dòng, không có nút', () => {
    const w = mount(Paginator, { props: { trang: 1, soTrang: 1, cau: 'Dòng 1–2 / 2' }, global })
    expect(w.findAll('button').length).toBe(0)
    expect(w.text()).toContain('Dòng 1–2 / 2')
  })

  it('nhiều trang: bấm số trang phát update:trang; đầu / trước khóa ở trang 1', async () => {
    const w = mount(Paginator, { props: { trang: 1, soTrang: 58, cau: 'Dòng 1–500 / 28.771' }, global, attachTo: document.body })
    const nut = w.findAll('button')
    const chu = nut.map(b => b.text())
    expect(chu).toContain('1')
    expect(chu).toContain('58')                                     // show-edges: luôn có trang cuối
    expect(nut.slice(0, 2).every(b => b.attributes('disabled') !== undefined)).toBe(true)
    await nut.find(b => b.text() === '2')!.trigger('click')
    expect(w.emitted('update:trang')).toEqual([[2]])
    expect(w.element.firstElementChild!.textContent).toBe('Dòng 1–500 / 28.771')   // câu số dòng bên trái, cụm nút trang bên phải
    expect(w.element.lastElementChild!.classList.contains('ml-auto')).toBe(true)
    w.unmount()
  })
})

describe('ThanhBuoc (UStepper)', () => {
  const BUOC = [
    { so: 4, ten: 'OCR', mau: 'orange', bieu_tuong: 'timelapse', chu: 'Dở dang' },
    { so: 5, ten: 'Báo cáo', mau: 'gray', bieu_tuong: 'radio_button_unchecked', chu: 'Chưa chạy' },
  ]

  // UTooltip của từng bước cần TooltipProvider (trong ứng dụng do UApp cấp)
  const Vo = defineComponent({
    props: { modelValue: { type: Number, required: true } },
    emits: ['update:modelValue'],
    setup: (p, { emit }) => () => h(TooltipProvider, null, () => h(ThanhBuoc, { buoc: BUOC, modelValue: p.modelValue,
      'onUpdate:modelValue': (v: number) => emit('update:modelValue', v) })),
  })

  it('hiện "số · tên" từng bước, bước đang chọn active; bấm bước khác (không cần đi lần lượt) đổi v-model', async () => {
    const w = mount(Vo, { props: { modelValue: 5, 'onUpdate:modelValue': (v: number) => w.setProps({ modelValue: v }) },
      global, attachTo: document.body })
    await nextTick()
    expect(w.text()).toContain('4 · OCR')
    expect(w.text()).toContain('5 · Báo cáo')
    const muc = w.findAll('[data-slot="item"]')
    expect(muc.map(m => m.attributes('data-state'))).toEqual(['completed', 'active'])
    await muc[0]!.get('button').trigger('mousedown', { button: 0 })          // StepperTrigger của Reka chọn bước ở mousedown
    expect(w.props('modelValue')).toBe(4)
    w.unmount()
  })
})

describe('NhanTrangThai (UBadge)', () => {
  it('màu máy chủ trả → màu nhãn: green xanh, orange vàng cam, còn lại xám', () => {
    const lop = (mau: string) => mount(NhanTrangThai, { props: { mau, bt: 'check_circle', chu: 'Đã có kết quả' }, global }).classes().join(' ')
    expect(lop('green')).toContain('success')
    expect(lop('orange')).toContain('warning')
    expect(lop('gray')).not.toMatch(/success|warning/)
  })
})

describe('SplitPane (USplitter)', () => {
  const dung = () => mount(SplitPane, { props: { nhoTrai: 'thu_trai', nhoDoi: 'thu_doi' }, global, attachTo: document.body,
    slots: { trai: () => h('div', { 'data-khoi': 'trai' }, 'TRÁI'), phai: () => h('div', { 'data-khoi': 'phai' }, 'PHẢI') } })
  const thuTu = (w: ReturnType<typeof dung>) => w.findAll('[data-khoi]').map(e => e.attributes('data-khoi'))

  it('khối trái đứng trước; doiBen() đảo thứ tự và nhớ; mở lại vẫn đảo', async () => {
    const w = dung()
    await nextTick()
    expect(thuTu(w)).toEqual(['trai', 'phai'])
    expect(w.findAll('[data-slot="handle"]').length).toBe(1)
    ;(w.vm as unknown as { doiBen: () => void }).doiBen()
    await nextTick()
    expect(thuTu(w)).toEqual(['phai', 'trai'])
    expect(localStorage.getItem('thu_doi')).toBe('1')
    w.unmount()
    const w2 = dung()
    await nextTick()
    expect(thuTu(w2)).toEqual(['phai', 'trai'])
    ;(w2.vm as unknown as { doiBen: () => void }).doiBen()
    await nextTick()
    expect(localStorage.getItem('thu_doi')).toBe('0')
    w2.unmount()
  })

  it('độ rộng đã nhớ ngoài khoảng 25–70 % bị kẹp lại; lúc dựng không tự ghi đè giá trị nhớ', async () => {
    localStorage.setItem('thu_trai', '95')
    const w = dung()
    await nextTick()
    const khoi = w.findAll('[data-slot="panel"]')
    expect(khoi.length).toBe(2)
    expect(khoi[0]!.attributes('data-panel-size')).toBe('70.0')
    expect(localStorage.getItem('thu_trai')).toBe('95')
    w.unmount()
  })
})

describe('KhungCho (USkeleton)', () => {
  it('báo trạng thái đang bận kèm câu chờ cho trình đọc màn hình', () => {
    const w = mount(KhungCho, { props: { kieu: 'bang', loc: true, dong: 3, cau: 'Đang đọc sổ trên kho…' }, global })
    expect(w.attributes('role')).toBe('status')
    expect(w.attributes('aria-busy')).toBe('true')
    expect(w.attributes('aria-label')).toBe('Đang đọc sổ trên kho…')
    expect(w.text()).toContain('Đang đọc sổ trên kho…')
    expect(w.findAll('.animate-pulse').length).toBeGreaterThan(3)
  })
})
