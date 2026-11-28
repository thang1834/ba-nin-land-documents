// Các thành phần dùng chung dựng trên Nuxt UI (UPagination, UBadge, USplitter, USkeleton): hành vi mà trang dựa vào —
// phát đúng sự kiện, giữ đúng thứ tự khối, nhớ đúng khóa localStorage. Dựng thật bằng plugin của Nuxt UI (không giả thành phần).
import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { h, nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import ui from '@nuxt/ui/vue-plugin'
import UInput from '@nuxt/ui/components/Input.vue'
import KhungCho from '../src/components/chung/KhungCho.vue'
import LogView from '../src/components/chung/LogView.vue'
import NhanTrangThai from '../src/components/chung/NhanTrangThai.vue'
import OTruong from '../src/components/chung/OTruong.vue'
import Paginator from '../src/components/chung/Paginator.vue'
import SplitPane from '../src/components/chung/SplitPane.vue'
import { bocGoiY } from './boc-goi-y'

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

describe('NhanTrangThai (UBadge)', () => {
  it('màu máy chủ trả → màu nhãn: green xanh, orange vàng cam, còn lại xám', () => {
    const lop = (mau: string) => mount(NhanTrangThai, { props: { mau, bt: 'check_circle', chu: 'Đã có kết quả' }, global }).classes().join(' ')
    expect(lop('green')).toContain('success')
    expect(lop('orange')).toContain('warning')
    expect(lop('gray')).not.toMatch(/success|warning/)
  })
})

describe('SplitPane (USplitter)', () => {
  const dung = () => mount(bocGoiY(SplitPane), { props: { nhoTrai: 'thu_trai', nhoDoi: 'thu_doi' }, global, attachTo: document.body,
    slots: { trai: () => h('div', { 'data-khoi': 'trai' }, 'TRÁI'), phai: () => h('div', { 'data-khoi': 'phai' }, 'PHẢI') } })
  const thuTu = (w: ReturnType<typeof dung>) => w.findAll('[data-khoi]').map(e => e.attributes('data-khoi'))

  it('khối trái đứng trước; doiBen() đảo thứ tự và nhớ; mở lại vẫn đảo', async () => {
    const w = dung()
    await nextTick()
    expect(thuTu(w)).toEqual(['trai', 'phai'])
    expect(w.findAll('[data-slot="handle"]').length).toBe(1)
    ;(w.findComponent(SplitPane).vm as unknown as { doiBen: () => void }).doiBen()
    await nextTick()
    expect(thuTu(w)).toEqual(['phai', 'trai'])
    expect(localStorage.getItem('thu_doi')).toBe('1')
    w.unmount()
    const w2 = dung()
    await nextTick()
    expect(thuTu(w2)).toEqual(['phai', 'trai'])
    ;(w2.findComponent(SplitPane).vm as unknown as { doiBen: () => void }).doiBen()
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

describe('LogView (UCollapsible)', () => {
  const dong = [{ so: 1, chu: '⚠ 2 mã không có trong sổ', lop: 'warn' }, { so: 2, chu: '  ↳ 1_2', lop: 'sub' }, { so: 3, chu: '  ↳ 1_3', lop: 'sub' }]

  it('khối ↳ đóng sẵn, dòng con không vẽ; bấm mở thì hiện, có dòng log mới vẫn mở; bấm lại thì đóng (28/11/2026 thay <details>)', async () => {
    const w = mount(LogView, { props: { dong }, global, attachTo: document.body })
    const nut = () => w.get('button[aria-expanded]')
    expect(nut().text()).toBe('⚠ 2 mã không có trong sổ (2 mục)')
    expect(nut().attributes('aria-expanded')).toBe('false')
    expect(w.text()).not.toContain('↳ 1_2')
    await nut().trigger('click')
    expect(nut().attributes('aria-expanded')).toBe('true')
    expect(w.text()).toContain('↳ 1_3')
    await w.setProps({ dong: [...dong, { so: 4, chu: '- xong', lop: 'ok' }] })
    expect(w.text()).toContain('↳ 1_3')
    expect(w.text()).toContain('- xong')
    await nut().trigger('click')
    await nextTick()
    expect(w.text()).not.toContain('↳ 1_2')
    w.unmount()
  })
})

describe('OTruong (UFormField)', () => {
  it('nhãn nối với ô nhập (label for = id của ô); có gợi ý thì kèm biểu tượng ? không nhận Tab', async () => {
    const w = mount(bocGoiY(OTruong), { props: { nhan: 'Sheet đã xử lý', goiY: 'Tên sheet trong file' }, global, attachTo: document.body,
      slots: { default: () => h(UInput) } })
    await nextTick()
    const nhan = w.get('label')
    expect(nhan.text()).toBe('Sheet đã xử lý')
    const o = w.get('input')
    expect(o.attributes('id')).toBeTruthy()
    expect(nhan.attributes('for')).toBe(o.attributes('id'))
    expect(w.find('label [tabindex="-1"]').exists()).toBe(true)
    w.unmount()
  })
})
