// Mục Bộ bản đồ (trang Quản trị): trang chỉ có bảng các bộ (+ bảng Việc đọc bản đồ); nút File .dgn của dòng bộ mở hộp UModal
// 'File .dgn của bộ "<tên>"' với ô tải file, bảng file / tờ và các nút đọc (27/11/2026 — trước là khối dưới trang của bộ đang mở).
// Máy chủ giả, bảng Việc đọc bản đồ là bản giả.
import { afterEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ui from '@nuxt/ui/vue-plugin'
import { TooltipProvider } from 'reka-ui'
import { defineComponent, h } from 'vue'
import MucBoBanDo from '../src/components/quan_tri_ban_do/MucBoBanDo.vue'
import { boMayChuGia, datMayChuGia } from './may-chu-gia'

const BO = [{ ma: 'hong_thai', ten: 'Hồng Thái', mau: '#e53935', so_to: 2, xa_cu: '' }, { ma: 'vu_xa', ten: 'Vũ Xá', mau: '#1e88e5', so_to: 0, xa_cu: '' }]
const tongQuan = () => ({ dia_ban: 't/p', che_do: 'trung_tam', doc_duoc: false, ly_do_khong_doc: '', dang_doc: null, phang: null, so_viec_xong: 0,
  bo: { chinh: 'hong_thai', ds: BO }, to: [], tdp: '', co_buoc_1: false })
const dong = (ten: string, to: string) => ({ ten, trang_thai: 'Đã đọc', to, so_to: 1, thua: 3, doc_luc: '', dung_luong: '1 KB', sua_luc: '', loi: '' })
const bangFile = (ma: string) => ({ ma, ten: BO.find(b => b.ma === ma)!.ten, file: ma === 'hong_thai' ? [dong('DC1.dgn', '1'), dong('DC2.dgn', '2')] : [],
  can_doc: [], khong_ro: [], thu_muc: '' })

afterEach(() => { boMayChuGia(); document.body.innerHTML = '' })

describe('mục Bộ bản đồ: file .dgn của bộ ở hộp riêng', () => {
  it('trang chỉ có bảng bộ; File .dgn mở hộp đúng bộ với danh sách file, đóng hộp thì về bảng bộ', async () => {
    const xin: string[] = []
    await datMayChuGia((url, tham) => {
      if (url.endsWith('/ban-do/tong-quan')) return tongQuan()
      if (url.endsWith('/quan-tri-ban-do/bo')) return { so_dgn: { hong_thai: 2, vu_xa: 0 } }
      if (url.endsWith('/quan-tri-ban-do/bo/file')) { xin.push(tham.ma!); return bangFile(tham.ma!) }
      return {}
    })
    const Vo = defineComponent({ setup: () => () => h(TooltipProvider, null, () => h(MucBoBanDo, { diaBanId: 1 })) })
    const w = mount(Vo, { global: { plugins: [ui], stubs: { ViecMayTho: true } }, attachTo: document.body })
    await flushPromises()
    expect(w.find('section[aria-label="Các bộ bản đồ"]').exists()).toBe(true)        // không tiêu đề h2 (28/11/2026), còn aria-label
    expect(w.find('button[aria-label="Thêm bộ"]').exists()).toBe(true)                 // nút ＋ ở thanh công cụ bảng
    expect(w.text()).toContain('Hồng Thái')
    expect(document.body.textContent).not.toContain('DC1.dgn')         // mới vào mục: không bảng file nào, không hộp nào mở
    expect(xin).toEqual([])

    await w.get('[aria-label="Mở file .dgn của bộ Hồng Thái"]').trigger('click')
    await flushPromises()
    const hop = () => document.body.querySelector('[role="dialog"]')
    expect(hop()?.textContent).toContain('File .dgn của bộ "Hồng Thái"')
    expect(hop()?.textContent).toContain('DC1.dgn')
    expect(hop()?.textContent).toContain('DC2.dgn')
    expect(hop()?.textContent).toContain('Tải file .dgn lên máy chủ vào bộ "Hồng Thái"')
    expect(hop()?.textContent).toContain('Đọc 0 file cần đọc')
    expect(xin).toEqual(['hong_thai'])
    expect(w.text()).not.toContain('DC1.dgn')                          // bảng file nằm trong hộp, không trên trang

    w.findAllComponents({ name: 'Modal' }).find(m => String(m.props('title')).startsWith('File .dgn'))!.vm.$emit('update:open', false)
    await flushPromises()
    expect(hop()).toBeNull()

    await w.get('[aria-label="Mở file .dgn của bộ Vũ Xá"]').trigger('click')
    await flushPromises()
    expect(hop()?.textContent).toContain('File .dgn của bộ "Vũ Xá"')
    expect(hop()?.textContent).toContain('Bộ "Vũ Xá" chưa có file .dgn nào trên máy chủ')
    expect(xin).toEqual(['hong_thai', 'vu_xa'])
    w.unmount()
  })
})
