// Thẻ thửa (TheThua.vue): bấm dòng thông tin chép giá trị, dòng trống không chép (17/12/2026).
import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ui from '@nuxt/ui/vue-plugin'
import { defineComponent, h } from 'vue'
import { TooltipProvider } from 'reka-ui'
import TheThua from '../src/components/chung/TheThua.vue'

describe('thẻ thửa: chép thông tin', () => {
  it('bấm dòng có giá trị → chép; bấm dòng trống → không chép', async () => {
    const chep = vi.fn(async () => {})
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: chep }, configurable: true })
    const p = { to: 244, so_thua: 97, ma_to_thua: '244_97', trang_thai: 'Chưa có chủ', mau: '#f90', tam_lat: 21, tam_lon: 106,
      sheet_nguon: 'NN - Chưa có chủ', chu_gd1: '', loai_dat_gd1: 'BHK', ten_loai_dat_gd1: 'Đất bằng trồng cây hàng năm khác',
      dien_tich_gd1: 451, dia_chi: 'Thôn Mỏ Thổ', tdp: 'Mỏ Thổ', chu_ban_do: 'Nguyễn Đình Khương', loai_dat: '',
      dien_tich: 451, dien_tich_tinh: 451, so_khac: '', canh_bao: '', doi_ung: null }
    const Vo = defineComponent({ render: () => h(TooltipProvider, null, () => h(TheThua, { p: p as never, phuRieng: null,
      bo: { chinh: { ma: 'md', ten: 'Minh Đức', mau: '#333' }, phu: null }, coBoPhu: false, chiXem: true, dich: {} as never })) })
    const w = mount(Vo, { global: { plugins: [ui] } })
    const dong = w.findAll('.tt-dong')
    const ma = dong.find(d => d.text().includes('244_97'))!
    expect(ma.classes()).toContain('tt-chep')
    await ma.trigger('click')
    await flushPromises()
    expect(chep).toHaveBeenCalledWith('244_97')
    const chu = dong.find(d => d.text().startsWith('Chủ—') || d.text().startsWith('Chủ —'))!
    expect(chu.classes()).not.toContain('tt-chep')
    await chu.trigger('click')
    await flushPromises()
    expect(chep).toHaveBeenCalledTimes(1)
    const ten = dong.find(d => d.text().includes('Nguyễn Đình Khương'))!
    await ten.trigger('click')
    await flushPromises()
    expect(chep).toHaveBeenLastCalledWith('Nguyễn Đình Khương')
  })
})
