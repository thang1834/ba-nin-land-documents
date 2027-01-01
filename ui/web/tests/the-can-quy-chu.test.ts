// Thẻ Cần quy chủ (components/ban_do/TheCanQuyChu.vue), tab "không có số thửa trong tờ bản đồ" (21/12/2026):
// bấm tab hiện bảng, mở ô Lọc theo tờ phải ra danh sách "Tất cả tờ" + từng tờ, chọn tờ thì bảng lọc theo tờ đó.
// Khóa lỗi 24/12/2026: mục "Tất cả tờ" từng mang value rỗng — Reka SelectItem ném lỗi khi mở danh sách, lỗi chưa
// ai bắt thành toast "Có lỗi ngoài dự kiến" trên banin.id.vn trong khi bảng vẫn hiện (ô chọn là anh em của bảng).
import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import ui from '@nuxt/ui/vue-plugin'
import TheCanQuyChu, { type CanQuyChu } from '../src/components/ban_do/TheCanQuyChu.vue'
import { bocGoiY } from './boc-goi-y'

const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => null } }] })

const dong = (ma: string, to: string) => ({
  ma, to, thua: ma.split('_')[1] ?? '', chu: 'Chủ giả', loai_dat: 'ONT', dien_tich: '100', sheet: 'Đất ở', trang_thai_don: '',
})
const DL: CanQuyChu = {
  co_buoc_1: true, loi: '', con: 0, tong: 0, to_co_ban_do: ['81', '82'], to_bo_chinh: ['81', '82'], ten_bo_chinh: 'Bộ chính', ds: [],
  // kèm một dòng thiếu số tờ (to rỗng): vẫn hiện ở "Tất cả tờ", không sinh mục value rỗng trong ô lọc
  khong_so_thua: [dong('81_1', '81'), dong('81_2', '81'), dong('82_3', '82'), dong('_4', '')],
}

afterEach(() => { document.body.innerHTML = '' })

describe('TheCanQuyChu — tab không có số thửa trong tờ bản đồ', () => {
  it('bấm tab hiện bảng; mở ô Lọc theo tờ không ném lỗi, chọn tờ lọc đúng, về Tất cả tờ hiện lại đủ', async () => {
    const loi: unknown[] = []
    const w = mount(bocGoiY(TheCanQuyChu), {
      props: { dl: DL, toDangXem: '81' },
      global: { plugins: [router, ui], config: { errorHandler: e => { loi.push(e) } } },
      attachTo: document.body,
    })
    await nextTick()
    const tab = w.findAll('button[role="tab"]').find(b => b.text().includes('không có số thửa trong tờ bản đồ'))!
    expect(tab.text()).toContain('· 4')
    await tab.trigger('click')
    await nextTick()
    const maDong = () => w.findAll('tbody tr').map(r => r.findAll('td')[1]!.text())
    expect(maDong()).toEqual(['81_1', '81_2', '82_3', '_4'])

    // mở danh sách ô lọc: mục value rỗng làm Reka SelectItem ném lỗi ở đúng bước này
    const oLoc = w.get('button[aria-label="Lọc theo tờ"]')
    expect(oLoc.text()).toContain('Tất cả tờ · 4 thửa')
    await oLoc.trigger('pointerdown', { button: 0 })
    await oLoc.trigger('click')
    await nextTick()
    await nextTick()
    expect(loi).toEqual([])
    const muc = [...document.body.querySelectorAll<HTMLElement>('[role="option"]')]
    expect(muc.map(m => m.textContent?.trim())).toEqual(['Tất cả tờ · 4 thửa', 'Tờ 81 · 2 thửa', 'Tờ 82 · 1 thửa'])

    // chọn Tờ 81 → bảng còn 2 dòng của tờ 81; mở lại chọn Tất cả tờ → đủ 4 dòng (Reka chọn ở pointerup)
    const chon = async (m: HTMLElement) => { m.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, button: 0 })); await nextTick(); await nextTick() }
    await chon(muc.find(m => m.textContent?.includes('Tờ 81'))!)
    await nextTick()
    expect(maDong()).toEqual(['81_1', '81_2'])
    await oLoc.trigger('pointerdown', { button: 0 })
    await oLoc.trigger('click')
    await nextTick()
    await nextTick()
    expect(loi).toEqual([])
    await chon([...document.body.querySelectorAll<HTMLElement>('[role="option"]')]
      .find(m => m.textContent?.includes('Tất cả tờ'))!)
    await nextTick()
    expect(maDong()).toEqual(['81_1', '81_2', '82_3', '_4'])
    expect(loi).toEqual([])
    w.unmount()
  })

  // Cùng cơ chế #1369 ở tab Cần quy chủ: thửa thiếu số tờ (to rỗng, máy chủ trả từ cột Số tờ bản đồ trống)
  // từng thành mục value rỗng trong ô Tờ — mở ô Tờ là Reka ném lỗi thành toast chung.
  it('tab Cần quy chủ: thửa thiếu số tờ gom mục "Chưa có số tờ", mở ô Tờ/Thửa không ném lỗi, chọn thửa báo vàng', async () => {
    const loi: unknown[] = []
    const qc = (ma: string, to: string) => ({
      ma, to, thua: ma.split('_')[1] ?? '', loai_dat: 'ONT', dien_tich: '100', sheet: 'Đất ở', da_quy_chu: false, chu: '',
    })
    const w = mount(bocGoiY(TheCanQuyChu), {
      props: {
        dl: { ...DL, con: 2, tong: 2, ds: [qc('81_1', '81'), qc('_4', '')], khong_so_thua: [] },
        toDangXem: '81',
      },
      global: { plugins: [router, ui], config: { errorHandler: e => { loi.push(e) } } },
      attachTo: document.body,
    })
    await nextTick()
    const moO = async (nhan: string) => {
      const o = w.get(`button[aria-label="${nhan}"]`)
      await o.trigger('pointerdown', { button: 0 })
      await o.trigger('click')
      await nextTick()
      await nextTick()
      return [...document.body.querySelectorAll<HTMLElement>('[role="option"]')]
    }
    const chon = async (m: HTMLElement) => { m.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, button: 0 })); await nextTick(); await nextTick() }

    const mucTo = await moO('Tờ')
    expect(loi).toEqual([])
    expect(mucTo.map(m => m.textContent?.trim())).toEqual(['Tờ 81 · 1 thửa', 'Chưa có số tờ · 1 thửa'])
    await chon(mucTo.find(m => m.textContent?.includes('Chưa có số tờ'))!)

    const mucThua = await moO('Thửa')
    expect(loi).toEqual([])
    await chon(mucThua.find(m => m.textContent?.includes('4 · ONT'))!)
    await nextTick()
    expect(w.text()).toContain('Thửa này chưa có số tờ nên chưa mở được trên bản đồ.')
    expect(w.emitted('moThua')).toBeUndefined()
    expect(loi).toEqual([])
    w.unmount()
  })
})
