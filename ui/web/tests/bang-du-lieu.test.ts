// Bảng dùng chung BangDuLieu (13/11/2026: mọi bảng có cột STT + sắp xếp, tìm, lọc cột, ẩn cột, phân trang, CSV): logic thuần ở
// bang-du-lieu.ts và hành vi khi dựng thật bằng plugin Nuxt UI (cột STT đánh lại khi sắp / lọc / sang trang).
import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, h, nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { TooltipProvider } from 'reka-ui'
import ui from '@nuxt/ui/vue-plugin'
import BangDuLieu from '../src/components/chung/bang/BangDuLieu.vue'
import { boDau, cauSoDong, CO_TRANG, CO_TRANG_MAC_DINH, coTrangChuan, docNhoLoc, doiCho, giaTriKhac, giaTriSap, khop, noiDungCsv, soSanh, soThuTu } from '../src/components/chung/bang/bang-du-lieu'
import type { Cot } from '../src/components/chung/bang'
import { datNgonNgu } from '../src/ngon-ngu'

const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => null } }] })
const global = { plugins: [router, ui] }
afterEach(() => { datNgonNgu('vi'); localStorage.clear() })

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
    datNgonNgu('en')
    expect(cauSoDong(1, 50, 120, 120)).toBe('Rows 51–100 / 120')
    expect(cauSoDong(0, 50, 3, 1200)).toBe('Rows 1–3 / 3 (filtered from 1,200)')
    expect(cauSoDong(0, 50, 0, 1200)).toBe('No matching rows (1,200 rows)')
  })

  it('cỡ trang mặc định 15, chọn 15/30/50/100; nhớ lựa chọn, cỡ cũ không còn thì bỏ', () => {
    expect(CO_TRANG).toEqual([15, 30, 50, 100])
    expect(CO_TRANG_MAC_DINH).toBe(15)
    expect(docNhoLoc({ tim: '', loc: [], trang: 0, co_trang: 30 }, [])?.coTrang).toBe(30)
    expect(docNhoLoc({ tim: '', loc: [], trang: 0, co_trang: 20 }, [])?.coTrang).toBeUndefined()
    // #1049: prop coTrang ngoài danh sách (20 của quy ước cũ) về mặc định 15; 0 giữ nguyên nghĩa không chia trang
    expect(coTrangChuan(0)).toBe(0)
    expect(coTrangChuan(15)).toBe(15)
    expect(coTrangChuan(30)).toBe(30)
    expect(coTrangChuan(50)).toBe(50)
    expect(coTrangChuan(100)).toBe(100)
    expect(coTrangChuan(20)).toBe(15)
    expect(coTrangChuan(-5)).toBe(15)
  })

  it('giaTriKhac và CSV (BOM, CRLF, cột STT, nháy kép)', () => {
    const cot: Cot[] = [{ khoa: 'ten', nhan: 'Tên' }, { khoa: 'so', nhan: 'Số', so: true }]
    expect(giaTriKhac([{ ten: 'B' }, { ten: 'A' }, { ten: '' }, { ten: 'B' }], cot[0]!)).toEqual(['A', 'B'])
    const csv = noiDungCsv(cot, [{ ten: 'a"b', so: 3 }, { ten: 'c', so: null }])
    expect(csv.startsWith('﻿"STT","Tên","Số"\r\n')).toBe(true)
    expect(csv).toContain('"1","a""b","3"\r\n"2","c",""')
    // #1030: ô công thức thành chữ (tiền tố '), số âm hợp lệ giữ nguyên
    const csv2 = noiDungCsv(cot, [{ ten: '=2+5', so: -5 }, { ten: ' @SUM(A1)', so: '-1,5' }, { ten: '+cmd', so: '-2+5' }])
    expect(csv2).toContain('"1","\'=2+5","-5"\r\n"2","\' @SUM(A1)","-1,5"\r\n"3","\'+cmd","\'-2+5"')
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

  it('120 dòng: trang đầu 15 dòng; sang trang 2 STT bắt đầu 16; câu số dòng đúng', async () => {
    const dong = Array.from({ length: 120 }, (_, i) => ({ ten: `T${i + 1}`, so: i + 1 }))
    const w = mount(Vo({ cot: COT, dong }), { global, attachTo: document.body })
    await nextTick()
    await nextTick()
    expect(w.findAll('tbody tr').length).toBe(15)
    expect(w.text()).toContain('Dòng 1–15 / 120')
    await w.findAll('button').find(b => b.text() === '2')!.trigger('click')
    await nextTick()
    expect(cotDau(w)[0]![0]).toBe('16')
    expect(w.text()).toContain('Dòng 16–30 / 120')
    w.unmount()
  })

  it('coTrang 20 (quy ước cũ, #1049): về mặc định 15 dòng, ô chọn hiện 15 dòng / trang', async () => {
    const dong = Array.from({ length: 40 }, (_, i) => ({ ten: `T${i + 1}`, so: i + 1 }))
    const w = mount(Vo({ cot: COT, dong, coTrang: 20 }), { global, attachTo: document.body })
    await nextTick()
    await nextTick()
    expect(w.findAll('tbody tr').length).toBe(15)
    expect(w.text()).toContain('Dòng 1–15 / 40')
    expect(w.text()).toContain('15 dòng / trang')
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

describe('BangDuLieu: English (#1046)', () => {
  it('chữ mặc định của bảng, aria và câu số dòng theo English; nhãn cột của trang giữ nguyên', async () => {
    datNgonNgu('en')
    const cot: Cot[] = [
      { khoa: 'ten', nhan: 'Name', loc: 'chon' }, { khoa: 'b', nhan: 'B' }, { khoa: 'c', nhan: 'C' },
      { khoa: 'd', nhan: 'D' }, { khoa: 'e', nhan: 'E' }, { khoa: 'f', nhan: 'F' },
    ]
    const dong = Array.from({ length: 20 }, (_, i) => ({ ten: `Row ${i + 1}`, b: i, c: i, d: i, e: i, f: i }))
    const w = mount(Vo({ cot, dong, chon: [], tenCsv: 'rows' }), { global, attachTo: document.body })
    await nextTick()
    await nextTick()
    expect(w.findAll('thead th').map(t => t.text())[0]).toBe('No.')
    expect(w.find('input[aria-label="Search in table"]').exists()).toBe(true)
    expect(w.find('[aria-label="Filter by Name"]').exists()).toBe(true)
    expect(w.find('button[aria-label="Sort by Name"]').exists()).toBe(true)
    expect(w.find('button[aria-label="Show / hide columns"]').exists()).toBe(true)
    expect(w.find('button[aria-label="Select all visible rows"]').exists()).toBe(true)
    expect(w.text()).toContain('Download CSV')
    expect(w.text()).toContain('Rows 1–15 / 20')
    expect(w.text()).toContain('15 rows / page')
    w.unmount()

    const r = mount(Vo({ cot: COT, dong: [] }), { global, attachTo: document.body })
    await nextTick()
    expect(r.text()).toContain('No data yet')
    r.unmount()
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

describe('BangDuLieu: cột ghép, cột thao tác, ghim, mở rộng, bấm dòng, kéo thả (13/11/2026, bảng Quản trị)', () => {
  interface Xa { ma: string; ten: string; thon: string[]; loi: string }
  const DS: Xa[] = [{ ma: 'a', ten: 'An', thon: ['Tam Kiệu'], loi: '' }, { ma: 'b', ten: 'Bình', thon: ['Chợ Sa', 'Bưởi'], loi: 'hỏng' }, { ma: 'c', ten: 'Cẩm', thon: [], loi: '' }]
  const COT_XA: Cot<Xa>[] = [{ khoa: 'ten', nhan: 'Tên' }, { khoa: 'thon', nhan: 'Thôn', giaTri: d => d.thon.join(', ') }, { khoa: 'thao_tac', nhan: '', thaoTac: true }]
  const dung = (props: Record<string, unknown>, slots: Record<string, unknown> = {}) => mount(
    defineComponent({ setup: () => () => h(TooltipProvider, null, () => h(BangDuLieu as never, { cot: COT_XA, dong: DS, khoaDong: 'ma', ...props }, slots)) }),
    { global, attachTo: document.body })

  it('doiCho dời phần tử, vị trí sai giữ nguyên', () => {
    expect(doiCho(['a', 'b', 'c'], 0, 2)).toEqual(['b', 'c', 'a'])
    expect(doiCho(['a', 'b', 'c'], 2, 0)).toEqual(['c', 'a', 'b'])
    expect(doiCho(['a', 'b'], 0, 5)).toEqual(['a', 'b'])
  })

  it('slot #cong-cu: nút của trang ở thanh công cụ (cả khi bảng trống); sttTu đánh STT tiếp', async () => {
    const nut = { 'cong-cu': () => h('button', { 'aria-label': 'Thêm xã' }, '+') }
    const w = dung({ dong: [] }, nut)
    await nextTick()
    expect(w.find('button[aria-label="Thêm xã"]').exists()).toBe(true)
    w.unmount()
    const k = dung({ sttTu: 50 })
    await nextTick()
    expect(cotDau(k).map(r => r[0])).toEqual(['51', '52', '53'])
    expect(k.find('button[aria-label="Thêm xã"]').exists()).toBe(false)          // không có slot: thanh công cụ như cũ
    k.unmount()
  })

  it('cột ghép hiện và sắp theo giaTri; cột thao tác không tiêu đề, không nút sắp', async () => {
    const w = dung({}, { 'o-thao_tac': ({ dong: d, viTri }: { dong: Xa; viTri: number }) => h('button', { class: 'sua' }, `Sửa ${d.ten} ${viTri}`) })
    await nextTick()
    expect(w.findAll('thead th').map(t => t.text())).toEqual(['STT', 'Tên', 'Thôn', ''])
    expect(cotDau(w).map(r => r[2])).toEqual(['Tam Kiệu', 'Chợ Sa, Bưởi', ''])
    expect(w.find('button[aria-label="Sắp xếp theo "]').exists()).toBe(false)
    await w.find('button[aria-label="Sắp xếp theo Thôn"]').trigger('click')
    expect(cotDau(w).map(r => [r[0], r[1], r[3]])).toEqual([['1', 'Bình', 'Sửa Bình 1'], ['2', 'An', 'Sửa An 0'], ['3', 'Cẩm', 'Sửa Cẩm 2']])   // viTri = vị trí gốc
    w.unmount()
  })

  it('ghim: dòng ghim lên đầu, STT 1; lopDong gắn lớp cho dòng', async () => {
    const w = dung({ ghim: (d: Xa) => d.ma === 'c', lopDong: (d: Xa) => (d.ma === 'c' ? 'dang-lam' : '') })
    await nextTick()
    expect(cotDau(w).map(r => [r[0], r[1]])).toEqual([['1', 'Cẩm'], ['2', 'An'], ['3', 'Bình']])
    expect(w.findAll('tbody tr')[0]!.classes()).toContain('dang-lam')
    w.unmount()
  })

  it('mở rộng: chỉ dòng moRongDuoc có mũi tên; bấm thì hiện slot #mo-rong', async () => {
    const w = dung({ moRongDuoc: (d: Xa) => !!d.loi, nhanDong: (d: Xa) => d.ten }, { 'mo-rong': ({ dong: d }: { dong: Xa }) => h('p', { class: 'chi-tiet' }, `Lỗi: ${d.loi}`) })
    await nextTick()
    const nut = w.findAll('button[aria-label^="Mở chi tiết"]')
    expect(nut.map(b => b.attributes('aria-label'))).toEqual(['Mở chi tiết Bình'])
    expect(w.find('.chi-tiet').exists()).toBe(false)
    await nut[0]!.trigger('click')
    expect(w.find('.chi-tiet').text()).toBe('Lỗi: hỏng')
    w.unmount()
  })

  it('bấm vào dòng phát bam; bấm nút trong dòng thì không', async () => {
    const bam: string[] = []
    const w = dung({ onBam: (d: Xa) => bam.push(d.ma) }, { 'o-thao_tac': () => h('button', { class: 'sua' }, 'Sửa') })
    await nextTick()
    await w.findAll('tbody tr')[1]!.findAll('td')[1]!.trigger('click')
    expect(bam).toEqual(['b'])
    await w.find('button.sua').trigger('click')
    expect(bam).toEqual(['b'])
    w.unmount()
  })

  it('kéo thả: có cột tay kéo, không nút sắp, không ô tìm, không chia trang', async () => {
    const nhieu = Array.from({ length: 30 }, (_, i) => ({ ma: `m${i}`, ten: `T${i}`, thon: [], loi: '' }))
    const w = dung({ dong: nhieu, keoTha: true })
    await nextTick()
    expect(w.findAll('.gtdd-bdl-tay-keo').length).toBe(30)
    expect(w.find('button[aria-label^="Sắp xếp theo"]').exists()).toBe(false)
    expect(w.find('input[aria-label="Tìm trong bảng"]').exists()).toBe(false)
    expect(w.findAll('tbody tr').length).toBe(30)
    w.unmount()
  })
})

// Bước 5 kế hoạch bảng (13/11/2026): bảng mới phải đi qua BangDuLieu (STT + đủ công cụ) — không viết UTable / <table> thẳng trong trang.
// Danh sách dưới là các chỗ được giữ riêng kèm lý do; thêm bảng viết thẳng ở file khác (hoặc bỏ bảng ở file trong danh sách mà quên xóa
// khỏi đây) thì test này đỏ.
describe('BangDuLieu: khung trống / tải (#1049 đợt 2)', () => {
  it('không dòng thì khung trống; aria-busy theo dangTai', async () => {
    const w = mount(Vo({ cot: COT, dong: [], trong: 'Chưa có thôn nào' }), { global, attachTo: document.body })
    await nextTick()
    expect(w.text()).toContain('Chưa có thôn nào')
    w.unmount()
    const r = mount(Vo({ cot: COT, dong: [], trong: 'Chưa có thôn nào', dangTai: true }), { global, attachTo: document.body })
    await nextTick()
    expect(r.find('.gtdd-bdl').attributes('aria-busy')).toBe('true')
    r.unmount()
  })
})

describe('mã nguồn giao diện: bảng', () => {
  const GIU_RIENG = [
    '../src/components/chung/bang/BangDuLieu.vue',        // chính bảng dùng chung
    '../src/components/chung/EditableGrid.vue',           // lưới sửa ô cuộn ảo của Sổ theo dõi (có cột STT, sắp ở máy chủ)
    '../src/components/chung/TheThua.vue',                // khung so hai bộ bản đồ trong thẻ thửa (3 cột nhãn / bộ phụ / bộ chính)
    '../src/components/tien_do/BaoCaoNgay.vue',           // bản xem trước báo cáo ngày: in đúng mẫu, đã có cột STT
    '../src/pages/nhap_don.vue',                          // lưới thửa + lưới người chung quyền của đơn: gõ như Excel, đã có cột STT
    '../src/components/ra_soat_ocr/LuoiHoSo.vue',         // chế độ Bảng của Rà soát OCR: gõ như Excel (kiểu lưới Nhập đơn), đã có cột STT
  ]

  it('không viết UTable / <table> thẳng ngoài bảng dùng chung và các chỗ giữ riêng', () => {
    const nguon = import.meta.glob('../src/**/*.{vue,ts}', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
    expect(Object.keys(nguon).length).toBeGreaterThan(50)
    const coBang = Object.entries(nguon).filter(([, ma]) => /<UTable[\s>/]|<table[\s>/]/.test(ma)).map(([f]) => f).sort()
    expect(coBang).toEqual([...GIU_RIENG].sort())
  })

  // UX-9 (28/11/2026): bảng dùng chung tắt phân trang (`:co-trang="0"`) chỉ ở bảng luôn ngắn hay đã chia trang ở máy chủ — mỗi chỗ ghi
  // lý do ngay trên bảng; bảng có thể dài thì để phân trang mặc định. Thêm chỗ tắt mới thì thêm vào đây kèm lý do.
  const KHONG_CHIA_TRANG = [
    '../src/components/may_tho/ViecMayTho.vue',               // tối đa 30 việc
    '../src/components/nhap_don/PhieuKeThua.vue',             // lưới sửa dò với phiếu giấy (≤ 10 trang)
    '../src/components/quan_tri_trung_tam/MucNhatKy.vue',     // chia trang ở máy chủ (sttTu)
    '../src/components/ra_soat_ocr/BaoCaoTrungTam.vue',       // Phiên đưa vào báo cáo: mỗi thôn chọn một, hai dòng
    '../src/components/ra_soat_ocr/GopBang.vue',              // các bảng trả về của một lần chia
    '../src/components/so_theo_doi/TongHopThon.vue',          // mỗi thôn / thôn cũ một dòng
  ]
  it('chỉ tắt phân trang ở các bảng ngắn có chủ đích', () => {
    const nguon = import.meta.glob('../src/**/*.vue', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
    const tat = Object.entries(nguon).filter(([, ma]) => /:co-trang="0"/.test(ma)).map(([f]) => f).sort()
    expect(tat).toEqual([...KHONG_CHIA_TRANG].sort())
  })

  // #1049: mọi cỡ trang ghi cứng trong mã nguồn phải là 0 (không chia trang, danh sách trên) hoặc thuộc CO_TRANG — bảng Hồ sơ của bảng
  // (BaoCaoTrungTam) từng ghi 20, ngoài danh sách chọn 15/30/50/100. Sổ theo dõi 500 dòng cuộn ảo là ngoại lệ riêng, không qua co-trang.
  it('mọi :co-trang ghi cứng thuộc 0 hoặc 15/30/50/100', () => {
    const nguon = import.meta.glob('../src/**/*.vue', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
    const lech = Object.entries(nguon).flatMap(([f, ma]) =>
      [...ma.matchAll(/:co-trang="(\d+)"/g)].map(m => Number(m[1])).filter(n => n !== 0 && !(CO_TRANG as readonly number[]).includes(n))
        .map(n => `${f}: co-trang=${n}`))
    expect(lech).toEqual([])
  })

  it('biểu tượng đi qua bieu-tuong.ts, không gọi thẳng bộ lucide', () => {
    const nguon = import.meta.glob('../src/**/*.{vue,ts}', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
    const lucide = Object.entries(nguon).filter(([f, ma]) => f !== '../src/bieu-tuong.ts' && /['"]lucide:/.test(ma)).map(([f]) => f)
    expect(lucide).toEqual([])
  })
})
