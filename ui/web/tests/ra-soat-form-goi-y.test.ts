// Form Rà soát OCR (FormDong.vue): ô có danh sách gợi ý là OChon — 18/11/2026 thay <datalist> của trình duyệt (Chrome cắt chữ mục dài,
// người dùng: "hiển thị chưa đủ nội dung nên không nhìn được để chọn"). Dữ liệu giả.
import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { h, reactive } from 'vue'
import { TooltipProvider } from 'reka-ui'
import ui from '@nuxt/ui/vue-plugin'
import FormDong from '../src/components/ra_soat_ocr/FormDong.vue'
import OChon from '../src/components/chung/OChon.vue'
import type { DongRs, NhapForm } from '../src/components/ra_soat_ocr/ra-soat'

// mục danh sách: UInputMenu vẽ ở cuối <body> (29/11/2026); mục của danh sách đang ẩn không tính
const cho = async () => { await flushPromises(); await new Promise(r => setTimeout(r, 5)); await flushPromises() }
function hien(el: Element) {
  for (let p: Element | null = el; p; p = p.parentElement) if ((p as HTMLElement).style?.display === 'none') return false
  return true
}
const muc = () => [...document.querySelectorAll<HTMLElement>('[role="option"]')].filter(hien)

const DAI = 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất'
const DONG = { _id: '1', _ma_ho_so: 'HS1', _trang_thai: 'Chưa kiểm', _ghi_chu_kiem: '', _phan_loai: '', _issues: [], _yellow: [], muc: '',
  la_dong_don: false, ly_do_khong_xoa: '' } as DongRs

function dungI(nhap: NhapForm) {
  return mount({ render: () => h(TooltipProvider, null, () => h(FormDong, {
    nhap, 'onUpdate:nhap': (v: NhapForm) => Object.assign(nhap, v), dong: DONG, dang: false, xungDot: [],
    boCuc: [[['I', 'J'], [1, 1]]], tenCot: { I: 'Số định danh / CCCD', J: 'Ngày sinh' },
    goiY: { loai_dat: [], dia_chi: [], co_dinh: { I: ['Chết'] } },
  })) }, { global: { plugins: [ui] }, attachTo: document.body })
}

function dung(nhap: NhapForm) {
  return mount({ render: () => h(TooltipProvider, null, () => h(FormDong, {
    nhap, 'onUpdate:nhap': (v: NhapForm) => Object.assign(nhap, v), dong: DONG, dang: false, xungDot: [],
    boCuc: [[['Z', 'AL', 'T'], [1, 2, 1]]], tenCot: { Z: 'Loại đất 1', AL: 'Nguồn gốc 3', T: 'Số tờ' },
    goiY: { loai_dat: ['LUC', '', 'LUC', 'ONT'], dia_chi: [], co_dinh: { AL: [DAI, 'Công nhận QSDĐ như giao đất không thu tiền sử dụng đất'] } },
  })) }, { global: { plugins: [ui] }, attachTo: document.body })
}

describe('FormDong — ô có gợi ý', () => {
  it('không còn <datalist>; ô gợi ý là OChon, danh sách đủ chữ (không bỏ trùng / rỗng sai), gõ tay ngoài danh sách vẫn lưu', async () => {
    const nhap: NhapForm = { o: { Z: 'luc', AL: '', T: '5' }, tt: 'Chưa kiểm', gc: '' }
    const w = dung(nhap)
    expect(w.find('datalist').exists()).toBe(false)
    const o = w.findAllComponents(OChon)
    expect(o).toHaveLength(2)                                      // Z (loại đất) và AL; T là ô chữ thường
    expect(o[0]!.props('items')).toEqual([{ value: 'LUC', label: 'LUC' }, { value: 'ONT', label: 'ONT' }])
    expect(o[0]!.classes()).toContain('hoa')
    await o[1]!.get('input').trigger('focus')
    await cho()
    expect(muc().map(li => li.textContent!.trim())).toContain(DAI)   // nguyên văn, không cắt
    const vao = o[1]!.get('input')
    await vao.setValue('Nguồn gốc gõ tay')
    await cho()
    await vao.trigger('keydown', { key: 'Escape' })
    await cho()
    await vao.trigger('blur')
    await cho()
    expect(nhap.o.AL).toBe('Nguồn gốc gõ tay')
    w.unmount()
  })

  it('Enter trong ô gợi ý chỉ nhận giá trị, không Lưu; Enter trong ô chữ thì Lưu', async () => {
    const nhap: NhapForm = { o: { Z: '', AL: '', T: '' }, tt: 'Chưa kiểm', gc: '' }
    const w = dung(nhap)
    const f = w.findComponent(FormDong)
    const vao = w.findAllComponents(OChon)[1]!.get('input')
    await vao.trigger('focus')
    await cho()
    await vao.setValue('giao đất có thu')
    await cho()
    await vao.trigger('keydown', { key: 'Enter' })
    await cho()
    expect(nhap.o.AL).toBe(DAI)
    expect(f.emitted('luu')).toBeUndefined()
    await w.get('input:not([role="combobox"])').trigger('keydown', { key: 'Enter' })
    expect(f.emitted('luu')).toEqual([['luu']])
    w.unmount()
  })

  it('ô I (22/11/2026): gõ số CCCD rồi Enter là Lưu; bấm chọn hoặc gõ "chet" + Enter ra "Chết" mà không Lưu', async () => {
    const nhap: NhapForm = reactive({ o: { I: '', J: '' }, tt: 'Chưa kiểm', gc: '' })
    const w = dungI(nhap)
    const f = w.findComponent(FormDong)
    const vao = w.findComponent(OChon).get('input')
    const o = vao.element as HTMLInputElement
    const boiDen = vi.spyOn(o, 'select')
    await vao.trigger('focus')
    await cho()
    expect(boiDen).not.toHaveBeenCalled()                             // bấm chuột: giữ con trỏ, sửa được một chữ số
    expect(muc().map(li => li.textContent!.trim())).toEqual(['Chết'])
    await vao.setValue('012345678901')
    await cho()
    expect(muc()).toHaveLength(0)                                     // gõ số: danh sách tự ẩn, không che ô dưới
    await vao.trigger('keydown', { key: 'Enter' })
    await cho()
    expect(nhap.o.I).toBe('012345678901')
    expect(f.emitted('luu')).toEqual([['luu']])

    await vao.setValue('chet')
    await cho()
    await vao.trigger('keydown', { key: 'Enter' })
    await cho()
    expect(nhap.o.I).toBe('Chết')
    expect(f.emitted('luu')).toHaveLength(1)                          // Enter nhận "Chết": không Lưu
    await vao.setValue('')
    await cho()
    await vao.trigger('blur')
    await cho()
    expect(nhap.o.I).toBe('')                                         // xóa trắng: bỏ giá trị
    await vao.trigger('focus')
    await cho()
    muc()[0]!.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true }))
    muc()[0]!.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))
    await cho()
    expect(nhap.o.I).toBe('Chết')
    w.unmount()
  })
})
