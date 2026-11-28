// Dấu ✓ / ✗ cạnh ô tờ / thửa của Nhập đơn (DauPhanLoai): hiện đúng theo kết quả tra, câu đầy đủ ở aria-label và gợi ý khi rê chuột.
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ui from '@nuxt/ui/vue-plugin'
import { createMemoryHistory, createRouter } from 'vue-router'
import DauPhanLoai from '../src/components/nhap_don/DauPhanLoai.vue'
import { cauPhanLoai, type KetQuaThua } from '../src/components/nhap_don/don'
import { bocGoiY } from './boc-goi-y'

const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => null } }] })
const global = { plugins: [router, ui] }
const kq = (co: boolean | null): KetQuaThua => ({ to: '3', thua: '12', co, tdp: 'Thôn 1', sheet: 'S1', chu: '', dien_tich: '', loai_dat: '' })
const dung = (k?: KetQuaThua) => mount(bocGoiY(DauPhanLoai), { props: { kq: k }, global, attachTo: document.body })

describe('DauPhanLoai', () => {
  it('chưa có kết quả hoặc chưa tra được (co null) → không hiện gì', () => {
    expect(dung().find('[role=img]').exists()).toBe(false)
    expect(dung(kq(null)).find('[role=img]').exists()).toBe(false)
  })

  it('có trong danh sách → dấu xanh, aria-label là câu phân loại', () => {
    const d = dung(kq(true)).find('[role=img]')
    expect(d.attributes('data-co')).toBe('1')
    expect(d.attributes('aria-label')).toBe(cauPhanLoai(kq(true)))
    expect(d.classes()).toContain('text-success')
  })

  it('không có → dấu đỏ, câu nói thửa còn phải xử lý', () => {
    const d = dung(kq(false)).find('[role=img]')
    expect(d.attributes('data-co')).toBe('0')
    expect(d.classes()).toContain('text-error')
    expect(d.attributes('aria-label')).toContain('còn phải xử lý')
  })
})
