// Trang Hỏi đáp (pages/huong_dan.vue — 28/11/2026): lọc câu ngay trên trang (không dấu, đủ mọi từ), tô chữ khớp, đoạn trích, nhóm, liên
// kết #<mã câu>. Phần tính (components/huong_dan/hoi-dap.ts, chung/chu.ts) test thẳng; trang dựng thật bằng plugin Nuxt UI, máy chủ giả.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import ui from '@nuxt/ui/vue-plugin'
import { TooltipProvider } from 'reka-ui'
import { _datMoiTruong } from '../src/api/trung-tam'
import { phimTrang } from '../src/api/phim-trang'
import { chiaDoan, viTriKhop } from '../src/components/chung/chu'
import { dungMarkdown } from '../src/components/chung/safe-markdown'
import { chuTron, locNhom, neoCau, timTheoNeo, trichDoan, tuTim, type Nhom } from '../src/components/huong_dan/hoi-dap'
import HuongDan from '../src/pages/huong_dan.vue'

const NHOM: Nhom[] = [
  { ten: 'Chung', cau: [
    { cau_hoi: 'Có phải đặt mã phiên không?', tra_loi: 'Không. Luồng OCR mỗi **thôn** một phiên `ocr_<đơn vị>`.' },
    { cau_hoi: 'Xem phím tắt ở đâu?', tra_loi: 'Bấm `?` ở bất kỳ trang nào, hoặc nút **Mở bảng phím tắt**.' },
  ] },
  { ten: 'Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)', cau: [
    { cau_hoi: 'OCR lại một hồ sơ thế nào?', tra_loi: 'Bật *Ép chạy lại* rồi bấm **▶ Chạy Bước 4**: máy OCR lại tất cả hồ sơ của thôn.' },
    { cau_hoi: 'Bước 4 mất bao lâu?', tra_loi: '| Việc | Thời gian |\n|---|---|\n| OCR | vài phút |\n\n- Hồ sơ mới: nhanh\n- Ép chạy lại: lâu hơn' },
  ] },
]

describe('tìm không dấu', () => {
  it('tuTim: bỏ dấu, chữ thường, tách theo khoảng trắng', () => {
    expect(tuTim('  Ép  CHẠY lại ')).toEqual(['ep', 'chay', 'lai'])
    expect(tuTim('   ')).toEqual([])
  })

  it('locNhom: đủ mọi từ trong câu hỏi hoặc trả lời; nhóm hết câu thì bỏ; ô trống giữ nguyên', () => {
    expect(locNhom(NHOM, [])).toBe(NHOM)
    const kq = locNhom(NHOM, tuTim('ep chay lai'))
    expect(kq.map(n => [n.ten, n.cau.map(c => c.cau_hoi)])).toEqual([
      ['Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)', ['OCR lại một hồ sơ thế nào?', 'Bước 4 mất bao lâu?']]])
    expect(locNhom(NHOM, tuTim('PHIEN ma')).flatMap(n => n.cau.map(c => c.cau_hoi))).toEqual(['Có phải đặt mã phiên không?'])
    expect(locNhom(NHOM, tuTim('khong co chu nay'))).toEqual([])
    // sát ý lên trước: đủ từ ngay ở câu hỏi → có nguyên cụm gõ → từ nằm rải rác
    const xep: Nhom[] = [{ ten: 'N', cau: [
      { cau_hoi: 'Rải rác?', tra_loi: 'Địa bàn này có đơn.' },
      { cau_hoi: 'Nguyên cụm?', tra_loi: 'Mở trang Bản đồ.' },
      { cau_hoi: 'Bản đồ ở đâu?', tra_loi: 'Ở thanh bên.' },
      { cau_hoi: 'Không khớp?', tra_loi: 'Không.' },
    ] }]
    expect(locNhom(xep, tuTim('ban do'))[0].cau.map(c => c.cau_hoi)).toEqual(['Bản đồ ở đâu?', 'Nguyên cụm?', 'Rải rác?'])
  })

  it('viTriKhop / chiaDoan: khoảng khớp tính trên chữ gốc còn dấu, gộp khoảng chồng nhau', () => {
    expect(viTriKhop('Ép chạy lại', ['chay'])).toEqual([[3, 7]])
    expect(chiaDoan('Ép chạy lại', ['ep', 'lai'])).toEqual([
      { chu: 'Ép', khop: true }, { chu: ' chạy ', khop: false }, { chu: 'lại', khop: true }])
    expect(chiaDoan('Đơn đăng ký', ['don', 'on d'])).toEqual([{ chu: 'Đơn đ', khop: true }, { chu: 'ăng ký', khop: false }])
    expect(chiaDoan('không khớp', [])).toEqual([{ chu: 'không khớp', khop: false }])
    // chuỗi dạng dấu rời (NFD): dấu đi theo chữ cái, không bị cắt rời
    const roi = 'chạy'.normalize('NFD')
    expect(chiaDoan(roi, ['a'])).toEqual([{ chu: 'ch', khop: false }, { chu: 'ạ'.normalize('NFD'), khop: true }, { chu: 'y', khop: false }])
  })

  it('trichDoan: chữ trơn quanh chỗ khớp đầu, không cắt giữa từ; trả lời không có chữ khớp → rỗng', () => {
    expect(chuTron(NHOM[1].cau[1].tra_loi)).toBe('Việc Thời gian OCR vài phút Hồ sơ mới: nhanh Ép chạy lại: lâu hơn')
    expect(trichDoan(NHOM[1].cau[0].tra_loi, ['ep'])).toBe('Bật Ép chạy lại rồi bấm ▶ Chạy Bước 4: máy OCR lại tất cả hồ sơ của thôn.')
    const dai = 'đầu '.repeat(40) + 'chữ cần tìm ' + 'cuối '.repeat(60)
    const t = trichDoan(dai, ['can'], 60)
    expect(t.startsWith('… đầu ')).toBe(true)
    expect(t.endsWith(' …')).toBe(true)
    expect(t).toContain('chữ cần tìm')
    expect(t.length).toBeLessThan(80)
    expect(trichDoan('Không có gì.', ['ep'])).toBe('')
    // nhiều từ: lấy chỗ gom đủ các từ, không phải chỗ khớp đầu tiên của một từ lẻ
    const xa = 'cần làm trước. ' + 'x '.repeat(150) + 'Bật Ép chạy lại để OCR lại tất cả. ' + 'y '.repeat(150)
    expect(trichDoan(xa, ['ca', 'ep', 'chay'])).toContain('Ép chạy lại để OCR lại tất cả')
    expect(trichDoan(xa, ['ca']).startsWith('cần làm trước.')).toBe(true)
    expect(trichDoan('Địa bàn có đơn. ' + 'x '.repeat(150) + 'Mở trang Bản đồ rồi chọn tờ.', ['ban', 'do'])).toContain('Mở trang Bản đồ')
  })

  it('SafeMarkdown tô chữ khớp trong chữ thường và mã trong dòng, vẫn thoát HTML', () => {
    const h = dungMarkdown('Bật *Ép chạy lại* ở `ep_chay_lai` <b>ép</b>', ['ep'])
    expect(h).toContain('<em><mark>Ép</mark> chạy lại</em>')
    expect(h).toContain('<code><mark>ep</mark>_chay_lai</code>')
    expect(h).toContain('&lt;b&gt;<mark>ép</mark>&lt;/b&gt;')
    expect(dungMarkdown('Bật *Ép chạy lại*')).not.toContain('<mark>')
  })
})

describe('liên kết tới từng câu', () => {
  it('neoCau: chữ thường không dấu nối bằng gạch; timTheoNeo tìm lại đúng câu', () => {
    expect(neoCau('Bước 0 có sửa gì không? ✓ ⚠ ✗ nghĩa là gì?')).toBe('buoc-0-co-sua-gi-khong-nghia-la-gi')
    expect(neoCau('Địa bàn, thôn / tổ dân phố')).toBe('dia-ban-thon-to-dan-pho')
    const ma = neoCau(NHOM[1].cau[0].cau_hoi)
    expect(timTheoNeo(NHOM, '#' + ma)).toBe(NHOM[1].cau[0])
    expect(timTheoNeo(NHOM, ma)).toBe(NHOM[1].cau[0])
    expect(timTheoNeo(NHOM, '#khong-co')).toBeNull()
    expect(timTheoNeo(NHOM, '')).toBeNull()
  })
})

describe('trang Hỏi đáp', () => {
  const json = (than: unknown) => new Response(JSON.stringify(than), { status: 200, headers: { 'Content-Type': 'application/json' } })
  const MUC = [{ khoa: 'tong_quan', tieu_de: '1. Quy trình một phiên', markdown: '## 1. Quy trình một phiên\n\nNăm việc.' }]

  let dangDung: { unmount: () => void } | null = null
  async function dung(duong = '/huong_dan') {
    const goi: string[] = []
    _datMoiTruong(async (url) => {
      const u = new URL(String(url))
      goi.push(u.pathname + u.search)
      return json(u.pathname.endsWith('/huong-dan') ? { muc: MUC } : { tim: '', mo_dau: 'Câu hỏi thường gặp.', so_cau: 4, nhom: NHOM })
    }, async () => ({ may_chu: 'https://may-chu.example', phien: 'p', ban: '100' }))
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:p(.*)', component: { render: () => null } }] })
    await router.push(duong)
    const Vo = defineComponent({ render: () => h(TooltipProvider, null, () => h(HuongDan)) })
    const w = mount(Vo, { global: { plugins: [ui, router] }, attachTo: document.body })
    dangDung = w
    await flushPromises()
    return { w, goi, router }
  }
  const cauDangMo = () => [...document.body.querySelectorAll('button[aria-expanded="true"]')].map(b => b.querySelector('[id]')?.id)
  const nutNhom = (w: Awaited<ReturnType<typeof dung>>['w'], ten: string) =>
    w.find('nav[aria-label="Nhóm câu hỏi"]').findAll('button').find(b => b.text().startsWith(ten))!

  afterEach(() => {
    dangDung?.unmount()
    dangDung = null
    document.body.replaceChildren()
    localStorage.clear()
    vi.restoreAllMocks()
  })

  it('nạp mọi câu một lần; gõ tìm lọc trên trang (không gọi lại máy chủ), tô chữ khớp, hiện đoạn trích, đếm theo nhóm', async () => {
    const { w, goi } = await dung('/huong_dan?nhom=khong_co')            // ?nhom= lạ: vẫn sang tab Hỏi đáp, không chọn nhóm nào
    expect(goi.sort()).toEqual(['/api/v1/hoi-dap/cau-hoi?tim=', '/api/v1/hoi-dap/huong-dan'])
    const nhom = w.find('nav[aria-label="Nhóm câu hỏi"]')
    expect(nhom.findAll('button').map(b => b.text().replace(/\s+/g, ' '))).toEqual(
      ['Tất cả4', 'Chung2', 'Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)2'])
    expect(w.text()).toContain('Câu hỏi thường gặp.')
    expect(cauDangMo()).toEqual([])

    await w.find('input').setValue('ep chay lai')
    await flushPromises()
    expect(goi.length).toBe(2)
    expect(w.text()).toContain('2 câu khớp')
    expect(nhom.findAll('button').map(b => [b.text().replace(/\s+/g, ' '), b.attributes('disabled') !== undefined])).toEqual(
      [['Tất cả2', false], ['Chung0', true], ['Luồng hồ sơ quét (Bước 4, 5, Rà soát OCR)2', false]])
    expect(cauDangMo().sort()).toEqual(['buoc-4-mat-bao-lau', 'ocr-lai-mot-ho-so-the-nao'])      // còn ≤ 3 câu: mở sẵn
    expect(w.findAll('.gtdd-tra-loi mark').map(m => m.text())).toContain('Ép')

    await w.find('input').setValue('o')                                 // nhiều câu khớp: để đóng, câu có chữ khớp trong trả lời hiện đoạn trích
    await flushPromises()
    expect(w.text()).toContain('4 câu khớp')
    expect(cauDangMo()).toEqual([])
    expect(w.text()).toContain('Luồng OCR mỗi thôn một phiên')
  })

  it('chọn nhóm chỉ còn nhóm đó; nhóm không có câu khớp → lời dẫn sang nhóm khác; không câu nào khớp → Xóa ô tìm', async () => {
    const { w } = await dung('/huong_dan?nhom=Chung')                    // ?nhom=: chọn nhóm, mở sẵn các câu của nhóm
    expect(w.findAll('section h2').map(x => x.text().replace(/\s+/g, ' '))).toEqual(['Chung 2'])
    expect(cauDangMo().sort()).toEqual(['co-phai-dat-ma-phien-khong', 'xem-phim-tat-o-dau'])
    expect(nutNhom(w, 'Chung').attributes('aria-current')).toBe('true')

    await w.find('input').setValue('ep chay')
    await flushPromises()
    expect(w.text()).toContain('Nhóm này không có câu nào khớp "ep chay"')
    await w.findAll('button').find(b => b.text() === 'Xem 2 câu khớp ở nhóm khác')!.trigger('click')
    await flushPromises()
    expect(w.findAll('section h2').length).toBe(1)
    expect(nutNhom(w, 'Tất cả').attributes('aria-current')).toBe('true')

    await w.find('input').setValue('zzz')
    await flushPromises()
    expect(w.text()).toContain('Không có câu nào khớp "zzz"')
    await w.findAll('button').find(b => b.text() === 'Xóa ô tìm')!.trigger('click')
    await flushPromises()
    expect(w.findAll('section h2').length).toBe(2)
  })

  it('liên kết #<mã câu> mở đúng câu ở tab Hỏi đáp; Chép liên kết chép địa chỉ có mã câu, không báo nổi', async () => {
    const { w, router } = await dung('/huong_dan#ocr-lai-mot-ho-so-the-nao')
    await flushPromises()
    expect(localStorage.getItem('gtdd.huong_dan.tab')).toBe('hoi_dap')
    expect(cauDangMo()).toEqual(['ocr-lai-mot-ho-so-the-nao'])

    const chep = vi.fn(async (_: string) => {})
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: chep }, configurable: true })
    await w.findAll('button').find(b => b.text() === 'Chép liên kết')!.trigger('click')
    await flushPromises()
    expect(chep.mock.calls.map(c => c[0])).toEqual([`${location.origin}/huong_dan#ocr-lai-mot-ho-so-the-nao`])
    expect(w.findAll('button').some(b => b.text() === 'Đã chép liên kết')).toBe(true)

    await router.push('/huong_dan#xem-phim-tat-o-dau')                  // đổi mã trên địa chỉ khi trang đang mở
    await flushPromises()
    await nextTick()
    expect(cauDangMo().sort()).toEqual(['ocr-lai-mot-ho-so-the-nao', 'xem-phim-tat-o-dau'])
  })

  it('khai phím / (Tìm câu hỏi) vào hộp Phím tắt; mục lục và Mở hết / Thu hết vẫn chạy', async () => {
    const { w } = await dung('/huong_dan?nhom=Chung')
    expect(phimTrang.value).toEqual([{ nhan: 'Tìm câu hỏi', kbds: ['/'] }])
    expect(w.find('nav[aria-label="Mục lục hướng dẫn"]').findAll('button').map(b => b.text())).toEqual(
      ['Toàn bộ hướng dẫn', '1. Quy trình một phiên'])
    await w.findAll('button').find(b => b.text() === 'Thu hết')!.trigger('click')
    await flushPromises()
    expect(cauDangMo()).toEqual([])
    await w.findAll('button').find(b => b.text() === 'Mở hết')!.trigger('click')
    await flushPromises()
    expect(cauDangMo().length).toBe(2)
  })
})
