// Màn hẹp cho các trang nhập liệu (UX-6 phần hai, 01/12/2026): SplitPane xếp trên dưới với cao riêng từng khối (`caoXep`), quy tắc xếp chỉ
// nhắm USplitter của khung (trước đó bắt nhầm mọi thành phần Nuxt UI lồng bên trong — ô tích Có chung quyền của Nhập đơn dựng thành cột),
// Rà soát OCR bật xếp, hàng nút khung xem trước Nhập đơn xuống dòng, nút biểu tượng 40 px trên màn cảm ứng. Bố cục thật đã đo bằng trình
// duyệt (PR); ở đây chặn lùi bằng props / mã nguồn. Dữ liệu giả.
import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { h, nextTick } from 'vue'
import ui from '@nuxt/ui/vue-plugin'
import { createMemoryHistory, createRouter } from 'vue-router'
import SplitPane from '../src/components/chung/SplitPane.vue'
import { NUT_CHAM } from '../src/components/chung/man-hep'
import { bocGoiY } from './boc-goi-y'

const nguon = import.meta.glob('../src/**/*.vue', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
const tep = (ten: string) => Object.entries(nguon).find(([f]) => f.endsWith(`/${ten}`))![1]
const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => null } }] })

afterEach(() => { localStorage.clear(); document.body.innerHTML = '' })

describe('SplitPane xếp trên dưới', () => {
  const dung = (props: Record<string, unknown>) => mount(bocGoiY(SplitPane), { props, global: { plugins: [router, ui] }, attachTo: document.body,
    slots: { trai: () => h('div', 'TRÁI'), phai: () => h('div', 'PHẢI') } })
  it('cao từng khối khi xếp: mặc định trái theo nội dung, phải 78vh; caoXep đặt riêng', async () => {
    const khung = (w: ReturnType<typeof dung>) => w.find<HTMLElement>('.gtdd-chia').element.style
    const a = dung({ xep: true })
    await nextTick()
    expect([khung(a).getPropertyValue('--gtdd-chia-cao-trai'), khung(a).getPropertyValue('--gtdd-chia-cao-phai')]).toEqual(['auto', 'var(--gtdd-khoang-78-vh)'])
    expect(a.find('.gtdd-chia').classes()).toContain('gtdd-chia--xep')
    a.unmount()
    const b = dung({ xep: true, caoXep: ['62vh', '72vh'] })
    await nextTick()
    expect([khung(b).getPropertyValue('--gtdd-chia-cao-trai'), khung(b).getPropertyValue('--gtdd-chia-cao-phai')]).toEqual(['62vh', '72vh'])
    b.unmount()
  })
  it('quy tắc xếp chỉ nhắm USplitter là con trực tiếp của khung, không bắt thành phần lồng bên trong', () => {
    const quy = tep('SplitPane.vue').split('\n').filter(d => d.includes('.gtdd-chia--xep') && d.includes(':deep('))
    expect(quy.length).toBeGreaterThanOrEqual(5)
    for (const d of quy) expect(d).toMatch(/\.gtdd-chia--xep > :deep\(\[data-slot="root"\]/)
  })
})

describe('trang nhập liệu ở màn hẹp', () => {
  it('Rà soát OCR bật xếp với form / lưới 62vh, ảnh 72vh; hàng nút biểu tượng xuống dòng, 40 px trên màn cảm ứng', () => {
    const rs = tep('ra_soat_ocr.vue')
    expect(rs).toMatch(/<SplitPane[^>]*\sxep :cao-xep="\['var\(--gtdd-khoang-62-vh\)', 'var\(--gtdd-khoang-72-vh\)'\]"/)
    expect(rs).toContain('flex flex-wrap items-center gap-1 pointer-coarse:[&_button]:size-10')
  })
  it('Nhập đơn: hàng nút khung xem trước xuống dòng; hàng ô form có lớp cho khung hẹp; tab mẫu đơn cuộn ngang', () => {
    const nd = tep('nhap_don.vue')
    expect(nd).toMatch(/\.nd-nut \{[^}]*flex-wrap: wrap/)
    for (const l of ['nd-hang-nguoi', 'nd-hang-thua', 'nd-hang-muc', 'nd-hang-han']) expect(nd.match(new RegExp(`\\b${l}\\b`, 'g'))!.length).toBeGreaterThanOrEqual(2)
    expect(nd).toContain(':ui="UI_TAB_MAU"')
  })
  it('nút biểu tượng 40 px trên màn cảm ứng: lớp chung, dùng ở Nhập đơn, Tiếp nhận, hàng nút Bảng của Rà soát', () => {
    expect(NUT_CHAM).toBe('pointer-coarse:size-10 pointer-coarse:justify-center')
    for (const f of ['nhap_don.vue', 'TiepNhanTrungTam.vue', 'HangNutBang.vue']) expect(tep(f)).toContain(':class="NUT_CHAM"')
  })
})
