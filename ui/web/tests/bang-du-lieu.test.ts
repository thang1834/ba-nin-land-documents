// Bảng dùng chung BangDuLieu (13/11/2026: mọi bảng có cột STT + sắp xếp, tìm, lọc cột, ẩn cột, phân trang, CSV): logic thuần ở
// bang-du-lieu.ts và hành vi khi dựng thật bằng plugin Nuxt UI (cột STT đánh lại khi sắp / lọc / sang trang).
import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, h, nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { TooltipProvider } from 'reka-ui'
import ui from '@nuxt/ui/vue-plugin'
import BangDuLieu from '../src/components/chung/bang/BangDuLieu.vue'
import { boDau, cauSoDong, giaTriKhac, giaTriSap, khop, noiDungCsv, soSanh, soThuTu } from '../src/components/chung/bang/bang-du-lieu'
import type { Cot } from '../src/components/chung/bang'

const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => null } }] })
const global = { plugins: [router, ui] }
afterEach(() => localStorage.clear())

describe('bang-du-lieu (logic thuần)', () => {
  it('giaTriSap: ô trống → undefined; cột số đọc số kiểu Việt', () => {
    expect(giaTriSap('')).toBeUndefined()
    expect(giaTriSap(null)).toBeUndefined()
    expect(giaTriSap('  ', true)).toBeUndefined()
    expect(giaTriSap('1.234', true)).toBe(1234)
    expect(giaTriSap('1,5', true)).toBe(1.5)
    expect(giaTriSap(7, true)).toBe(7)
    expect(giaTriSap('12 tờ', true)).toBe(12)
    expect(giaTriSap('abc', true)).toBe('abc')
  })

  it('soSanh: chữ theo tiếng Việt và số trong chữ, số trước chữ', () => {
    expect(['Tờ 10', 'Tờ 2', 'Ân', 'Anh'].sort((a, b) => soSanh(a, b))).toEqual(['Anh', 'Ân', 'Tờ 2', 'Tờ 10'])
    expect(soSanh(2, 10)).toBeLessThan(0)
    expect(soSanh(5, 'x')).toBeLessThan(0)
  })

  it('tìm không phân biệt dấu, hoa thường', () => {
    expect(boDau('  Cẩm   Lý  Đông ')).toBe('cam ly dong')
    expect(khop('Thôn Chợ Sa', 'cho sa')).toBe(true)
    expect(khop('Thôn Chợ Sa', 'tam')).toBe(false)
    expect(khop(null, '')).toBe(true)
  })

  it('soThuTu đánh tiếp qua trang; câu số dòng có (lọc từ N)', () => {
    expect(soThuTu(0)).toBe(1)
    expect(soThuTu(0, 2, 50)).toBe(101)
    expect(cauSoDong(1, 50, 120, 120)).toBe('Dòng 51–100 / 120')
    expect(cauSoDong(0, 50, 3, 120)).toBe('Dòng 1–3 / 3 (lọc từ 120)')
    expect(cauSoDong(0, 50, 0, 120)).toBe('Không có dòng nào khớp (120 dòng)')
  })

  it('giaTriKhac và CSV (BOM, CRLF, cột STT, nháy kép)', () => {
    const cot: Cot[] = [{ khoa: 'ten', nhan: 'Tên' }, { khoa: 'so', nhan: 'Số', so: true }]
    expect(giaTriKhac([{ ten: 'B' }, { ten: 'A' }, { ten: '' }, { ten: 'B' }], cot[0]!)).toEqual(['A', 'B'])
    const csv = noiDungCsv(cot, [{ ten: 'a"b', so: 3 }, { ten: 'c', so: null }])
    expect(csv.startsWith('﻿"STT","Tên","Số"\r\n')).toBe(true)
    expect(csv).toContain('"1","a""b","3"\r\n"2","c",""')
  })
})

const COT: Cot[] = [{ khoa: 'ten', nhan: 'Tên' }, { khoa: 'so', nhan: 'Số', so: true }, { khoa: 'thon', nhan: 'Thôn', loc: 'chon' }]
const Vo = (props: Record<string, unknown>) => defineComponent({ setup: () => () => h(TooltipProvider, null, () => h(BangDuLieu as never, props)) })
const cotDau = (w: ReturnType<typeof mount>) => w.findAll('tbody tr').map(r => r.findAll('td').map(td => td.text()))

describe('BangDuLieu (dựng thật)', () => {
  it('cột STT đứng đầu, đánh 1..n; bấm tiêu đề sắp tăng rồi giảm, STT vẫn 1..n, ô trống cuối', async () => {
    const dong = [{ ten: 'Bưởi', so: 10 }, { ten: 'An Đức', so: '' }, { ten: 'Chợ Sa', so: 2 }]
    const w = mount(Vo({ cot: COT, dong }), { global, attachTo: document.body })
    await nextTick()
    expect(w.findAll('thead th').map(t => t.text())[0]).toBe('STT')
    expect(cotDau(w).map(r => r[0])).toEqual(['1', '2', '3'])
    const nutSo = w.find('button[aria-label="Sắp xếp theo Số"]')
    await nutSo.trigger('click')
    expect(cotDau(w).map(r => [r[0], r[2]])).toEqual([['1', '2'], ['2', '10'], ['3', '']])
    await nutSo.trigger('click')
    expect(cotDau(w).map(r => [r[0], r[2]])).toEqual([['1', '10'], ['2', '2'], ['3', '']])
    w.unmount()
  })

  it('hơn 10 dòng: có ô Tìm trong bảng (không dấu), STT đánh lại theo dòng còn lại', async () => {
    const dong = Array.from({ length: 12 }, (_, i) => ({ ten: i === 7 ? 'Thôn Tam Kiệu' : `Dòng ${i + 1}`, so: i }))
    const w = mount(Vo({ cot: COT, dong }), { global, attachTo: document.body })
    await nextTick()
    const o = w.find('input[aria-label="Tìm trong bảng"]')
    expect(o.exists()).toBe(true)
    await o.setValue('tam kieu')
    await nextTick()
    expect(cotDau(w)).toEqual([['1', 'Thôn Tam Kiệu', '7', '']])
    w.unmount()
  })

  it('120 dòng: trang đầu 50 dòng; sang trang 2 STT bắt đầu 51; câu số dòng đúng', async () => {
    const dong = Array.from({ length: 120 }, (_, i) => ({ ten: `T${i + 1}`, so: i + 1 }))
    const w = mount(Vo({ cot: COT, dong }), { global, attachTo: document.body })
    await nextTick()
    await nextTick()
    expect(w.findAll('tbody tr').length).toBe(50)
    expect(w.text()).toContain('Dòng 1–50 / 120')
    await w.findAll('button').find(b => b.text() === '2')!.trigger('click')
    await nextTick()
    expect(cotDau(w)[0]![0]).toBe('51')
    expect(w.text()).toContain('Dòng 51–100 / 120')
    w.unmount()
  })

  it('coTrang 0: không chia trang; ít cột: không có menu ẩn cột; trống: khung trống', async () => {
    const dong = Array.from({ length: 60 }, (_, i) => ({ ten: `T${i}`, so: i }))
    const w = mount(Vo({ cot: COT, dong, coTrang: 0 }), { global, attachTo: document.body })
    await nextTick()
    expect(w.findAll('tbody tr').length).toBe(60)
    expect(w.find('button[aria-label="Ẩn / hiện cột"]').exists()).toBe(false)
    w.unmount()
    const r = mount(Vo({ cot: COT, dong: [], trong: 'Chưa có thôn nào' }), { global, attachTo: document.body })
    await nextTick()
    expect(r.text()).toContain('Chưa có thôn nào')
    r.unmount()
  })

  it('hơn 5 cột: có menu Ẩn / hiện cột; cột khai an ẩn sẵn', async () => {
    const cot: Cot[] = ['a', 'b', 'c', 'd', 'e', 'f'].map((k, i) => ({ khoa: k, nhan: k.toUpperCase(), an: i === 5 }))
    const w = mount(Vo({ cot, dong: [{ a: 1, b: 2, c: 3, d: 4, e: 5, f: 6 }] }), { global, attachTo: document.body })
    await nextTick()
    expect(w.find('button[aria-label="Ẩn / hiện cột"]').exists()).toBe(true)
    expect(w.findAll('thead th').map(t => t.text())).toEqual(['STT', 'A', 'B', 'C', 'D', 'E'])
    w.unmount()
  })
})

describe('BangDuLieu: cột chọn dòng và ô do trang vẽ (13/11/2026, bảng Đổi tên)', () => {
  it('ô ở tiêu đề chọn mọi dòng chọn được; ô từng dòng phát update:chon; slot #o-<khoa> vẽ ô', async () => {
    const dong = [{ k: 'a', ten: 'A', duoc: true }, { k: 'b', ten: 'B', duoc: false }, { k: 'c', ten: 'C', duoc: true }]
    const cot: Cot[] = [{ khoa: 'ten', nhan: 'Tên' }]
    const chon: string[][] = []
    const W = defineComponent({
      setup: () => () => h(TooltipProvider, null, () => h(BangDuLieu as never, {
        cot, dong, khoaDong: 'k', chon: ['a'], chonDuoc: (d: Record<string, unknown>) => !!d.duoc, 'onUpdate:chon': (v: string[]) => chon.push(v),
      }, { 'o-ten': ({ dong: d }: { dong: Record<string, unknown> }) => h('b', `[${d.ten}]`) })),
    })
    const w = mount(W, { global, attachTo: document.body })
    await nextTick()
    expect(cotDau(w).map(r => r[2])).toEqual(['[A]', '[B]', '[C]'])
    const o = w.findAll('button[role="checkbox"]')
    expect(o.length).toBe(4)                                              // tiêu đề + 3 dòng
    expect(o[2]!.attributes('disabled')).toBeDefined()                    // dòng B không chọn được
    await o[0]!.trigger('click')
    expect(chon.at(-1)?.sort()).toEqual(['a', 'c'])
    await o[3]!.trigger('click')
    expect(chon.at(-1)?.sort()).toEqual(['a', 'c'])
    w.unmount()
  })
})
