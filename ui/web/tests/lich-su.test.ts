// Nút Lịch sử (23/11/2026): phần thuần lich-su.ts (nối trang, lọc, chữ, dấu ô) và khung LichSu.vue dựng thật bằng Nuxt UI, máy chủ giả.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import ui from '@nuxt/ui/vue-plugin'
import OverlayProvider from '@nuxt/ui/components/OverlayProvider.vue'
import { TooltipProvider } from 'reka-ui'
import { LoiApi } from '../src/api/client'
import LichSu from '../src/components/lich_su/LichSu.vue'
import { cauDau, dauLuoi, dsNguoi, dsNguon, gioLs, locLuot, noiTrang, TAT_CA, tenNguoi, tenNguon, tenO, KHOA_NGUON, type DongLs, type KhoiPhuc,
  type LuotLs, type PhamVi } from '../src/components/lich_su/lich-su'

const dong = (id: number, them: Partial<DongLs> = {}): DongLs => ({ lich_su_id: id, viec: 'sua', ma_dong: 'HS1#1', ma_ho_so: 'HS1', ban_ghi_id: 5,
  nhom: 'ra_soat.xlsx', phien_ocr_id: 1, o: [{ cot: 'H', ten: 'Họ và tên', cu: 'A', moi: 'B' }], ...them })
const luot = (ma: string, them: Partial<LuotLs> = {}): LuotLs => ({ luot: ma, luc: '2026-11-23T08:05:09', email: 'an@x', ten: 'An', nguon: 'tay',
  thiet_bi: 'Máy 1', cac_dong: [dong(1)], ...them })

describe('lich-su.ts', () => {
  it('nối trang: lượt bị cắt giữa hai trang gộp lại, không sửa danh sách cũ', () => {
    const cu = [luot('a'), luot('b')]
    const kq = noiTrang(cu, [luot('b', { cac_dong: [dong(9)] }), luot('c')])
    expect(kq.map(l => [l.luot, l.cac_dong.length])).toEqual([['a', 1], ['b', 2], ['c', 1]])
    expect(cu[1]!.cac_dong.length).toBe(1)
  })
  it('lọc theo người và nguồn; lượt không có người: máy thợ / máy chủ', () => {
    const ds = [luot('a'), luot('b', { ten: '', email: '', nguon: 'ocr' }), luot('c', { ten: 'Bình', nguon: 'gop' }), luot('d', { ten: '', nguon: 'khac' })]
    expect(ds.map(tenNguoi)).toEqual(['An', 'Máy thợ', 'Bình', 'Máy chủ'])
    expect(locLuot(ds, TAT_CA, TAT_CA).length).toBe(4)
    expect(locLuot(ds, 'An', TAT_CA).map(l => l.luot)).toEqual(['a'])
    expect(locLuot(ds, TAT_CA, 'gop').map(l => l.luot)).toEqual(['c'])
    expect(dsNguoi(ds).map(x => x.label)).toEqual(['Mọi người', 'An', 'Bình', 'Máy chủ', 'Máy thợ'])
    expect(dsNguon(ds).map(x => x.label)).toEqual(['Mọi nguồn', 'Sửa tay', 'Máy đọc', 'Gộp bảng', 'Sửa thẳng máy chủ'])
  })
  it('mọi nguồn của máy chủ (trung_tam/lich_su.NGUON) có tên; nguồn lạ giữ nguyên', () => {
    expect(Object.keys(KHOA_NGUON).sort()).toEqual(['day_len', 'gop', 'khac', 'khoi_phuc', 'nhap_don', 'ocr', 'tay', 'thu_hoi', 'tu_dong'])
    expect(tenNguon('moi')).toBe('moi')
  })
  it('chữ: giờ, tên ô, dấu ô đã sửa', () => {
    expect(gioLs('2026-11-23T08:05:09')).toBe('08:05 23/11/2026')
    expect(tenO({ cot: 'AA', ten: 'Diện tích 1' })).toBe('AA · Diện tích 1')
    expect(tenO({ cot: 'trang_thai', ten: 'Trạng thái' })).toBe('Trạng thái')
    const d = { luc: '2026-11-23T08:05:09', ai: 'An', nguon: 'tay', cu: '' }
    expect(cauDau(d)).toBe('An · 08:05 23/11/2026 · cũ: (trống)')
    expect(cauDau({ ...d, ai: '', nguon: 'gop', cu: 'X' })).toBe('Gộp bảng · 08:05 23/11/2026 · cũ: X')
    const m = dauLuoi({ 'HS1#1': { H: d, trang_thai: d, ghi_chu: d }, 'HS2#1': { H: d } }, ['HS1#1', 'HS1#2'])
    expect([...m.keys()]).toEqual(['HS1#1|H', 'HS1#1|_gc'])
  })
})

describe('LichSu.vue', () => {
  afterEach(() => { document.body.innerHTML = '' })
  function dung(phamVi: PhamVi[], khoiPhuc?: KhoiPhuc) {
    const mo = ref(true)
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => null } }] })
    const Vo = defineComponent({ setup: () => () => h(TooltipProvider, null, () => [
      h(LichSu, { open: mo.value, 'onUpdate:open': (v: boolean) => { mo.value = v }, tieuDe: 'Lịch sử — HS1#1', phamVi, khoiPhuc }),
      h(OverlayProvider)]) })
    return mount(Vo, { global: { plugins: [router, ui] }, attachTo: document.body })
  }
  const chu = () => document.body.textContent ?? ''
  const nut = (nhan: string) => [...document.body.querySelectorAll<HTMLButtonElement>('button')]
    .find(b => b.getAttribute('aria-label') === nhan || b.textContent?.trim() === nhan)
  const cho = (dk: () => unknown) => vi.waitFor(() => { if (!dk()) throw new Error('chưa') })
  async function bam(nhan: string) {
    await cho(() => nut(nhan))
    nut(nhan)!.click()
  }

  it('chỉ xem: cũ → mới, nguồn, Xem cũ hơn nối tiếp; không có nút khôi phục', async () => {
    const dau = luot('b', { ten: '', nguon: 'ocr', cac_dong: [dong(2, { viec: 'them', o: [{ cot: 'H', ten: 'Họ và tên', cu: '', moi: 'A' }] })] })
    const nap = vi.fn().mockResolvedValueOnce({ luot: [luot('a')], truoc_id: 7, duoc_sua: true }).mockResolvedValueOnce({ luot: [dau], truoc_id: null, duoc_sua: true })
    const w = dung([{ ma: 'x', nhan: '', nap }])
    await cho(() => chu().includes('Sửa tay'))
    expect(chu()).toContain('08:05 23/11/2026')
    expect([document.body.querySelector('del')?.textContent, document.body.querySelector('ins')?.textContent]).toEqual(['A', 'B'])
    expect(nut('Khôi phục H · Họ và tên về giá trị cũ')).toBeUndefined()
    await bam('Xem cũ hơn')
    await cho(() => document.querySelectorAll('[data-luot]').length === 2)
    expect(nap.mock.calls.map(c => c[0])).toEqual([null, 7])
    expect(chu()).toContain('Máy đọc lần đầu · 1 ô')
    expect(nut('Xem cũ hơn')).toBeUndefined()
    w.unmount()
  })

  it('khôi phục một ô: hỏi lại; ô đã sửa tiếp thì hỏi lần nữa rồi mới ghi đè', async () => {
    const o = vi.fn().mockRejectedValueOnce(new LoiApi(409, 'o_da_sua_tiep', '1 ô đã được sửa tiếp', {})).mockResolvedValueOnce('Đã khôi phục 1 ô của HS1#1')
    const nap = vi.fn().mockResolvedValue({ luot: [luot('a')], truoc_id: null, duoc_sua: true })
    const w = dung([{ ma: 'x', nhan: '', nap }], { conDong: () => true, o, luot: vi.fn(), dong: vi.fn() })
    await bam('Khôi phục H · Họ và tên về giá trị cũ')
    await cho(() => chu().includes('Đặt lại H · Họ và tên của HS1#1 thành "A"?'))
    await bam('Khôi phục')
    await cho(() => chu().includes('1 ô đã được sửa tiếp'))
    expect(o.mock.calls[0]!.slice(1)).toEqual([['H'], false])
    await bam('Vẫn khôi phục')
    await cho(() => nap.mock.calls.length === 2)
    expect(o.mock.calls[1]!.slice(1)).toEqual([['H'], true])
    w.unmount()
  })

  it('dòng đã xóa: thêm lại sau khi hỏi', async () => {
    const xoa = { lich_su_id: 9, luc: '2026-11-23T08:05:09', email: 'an@x', ten: 'An', nguon: 'tay', ma_dong: 'HS1#2', ma_ho_so: 'HS1',
      ho_ten: 'TRẦN THỊ GIẢ', o: [{ cot: 'H', ten: 'Họ và tên', cu: 'TRẦN THỊ GIẢ', moi: '' }] }
    const lenh = vi.fn().mockResolvedValue('Đã thêm lại dòng HS1#2')
    const w = dung([{ ma: 'da_xoa', nhan: 'Dòng đã xóa', napXoa: async () => ({ dong: [xoa], duoc_sua: true }) }],
      { conDong: () => false, o: vi.fn(), luot: vi.fn(), dong: lenh })
    await cho(() => chu().includes('TRẦN THỊ GIẢ'))
    await bam('Thêm lại')
    await bam('Thêm lại dòng')
    await cho(() => lenh.mock.calls.length)
    expect(lenh).toHaveBeenCalledWith(9)
    w.unmount()
  })

  it('không được sửa (duoc_sua = false) hay dòng không còn trong bảng: không có nút khôi phục; cả lượt chỉ ở phạm vi nhiều dòng', async () => {
    const kp: KhoiPhuc = { conDong: () => true, o: vi.fn(), luot: vi.fn(), dong: vi.fn() }
    const hai = luot('a', { cac_dong: [dong(1), dong(2, { ma_dong: 'HS1#2', ban_ghi_id: 6 })] })
    const thu = async (duoc: boolean, conDong: boolean, nhieuDong: boolean) => {
      const w = dung([{ ma: 'x', nhan: '', nap: async () => ({ luot: [hai], truoc_id: null, duoc_sua: duoc }), nhieuDong }], { ...kp, conDong: () => conDong })
      await cho(() => chu().includes('Sửa tay'))
      const co = [!!nut('Khôi phục H · Họ và tên về giá trị cũ'), !!nut('Khôi phục cả lượt')]
      w.unmount()
      document.body.innerHTML = ''
      return co
    }
    expect(await thu(false, true, true)).toEqual([false, false])
    expect(await thu(true, false, true)).toEqual([false, true])
    expect(await thu(true, true, false)).toEqual([true, false])
  })
})
