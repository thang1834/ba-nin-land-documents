// Điện thoại tripod của địa bàn (src/components/tiep_nhan/dung-tripod.ts — 29/11/2026, UX-5, chung cho Nhập đơn và Tiếp nhận): hỏi mỗi
// 4 giây khi tab đang hiện, lỗi → chưa có điện thoại, gỡ trang thì thôi hỏi. Máy chủ giả (docTripodTt giả), dữ liệu giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import { defineComponent, h, ref } from 'vue'

const doc = vi.hoisted(() => vi.fn())
vi.mock('../src/components/tiep_nhan/trung-tam', async goc => ({ ...(await goc<object>()), docTripodTt: doc }))
import { NHIP_TRIPOD_MS, useTripodTt } from '../src/components/tiep_nhan/dung-tripod'

const SAN_SANG = { san_sang: true, thiet_bi: { ten: 'Điện thoại thử' }, anh: { rong: 4000, cao: 3000, kieu: 'anh' } }
let w: VueWrapper | null = null
let kq: ReturnType<typeof useTripodTt>
const diaBan = ref<number | null>(7)
function dung(ngay = false) {
  w = mount(defineComponent({ setup() { kq = useTripodTt(() => diaBan.value, ngay); return () => h('div') } }))
}
beforeEach(() => { vi.useFakeTimers(); doc.mockReset(); diaBan.value = 7 })
afterEach(() => { w?.unmount(); w = null; vi.useRealTimers() })
const cho = async (ms: number) => { await vi.advanceTimersByTimeAsync(ms) }

describe('useTripodTt', () => {
  it('mặc định: lượt đầu sau một nhịp, rồi mỗi nhịp; sẵn sàng → tripod theo khuôn tripod.ts', async () => {
    doc.mockResolvedValue(SAN_SANG)
    dung()
    await cho(0)
    expect(doc).not.toHaveBeenCalled()
    await cho(NHIP_TRIPOD_MS)
    expect(doc).toHaveBeenCalledWith(7)
    expect(kq.tripod.value).toEqual({ san_sang: true, ten: 'Điện thoại thử', rong: 4000, cao: 3000, kieu: 'anh' })
    await cho(NHIP_TRIPOD_MS)
    expect(doc).toHaveBeenCalledTimes(2)
  })
  it('ngay: hỏi luôn lúc gắn; lỗi → null; chưa sẵn sàng → null', async () => {
    doc.mockResolvedValueOnce(SAN_SANG).mockRejectedValueOnce(new Error('mất mạng')).mockResolvedValueOnce({ san_sang: false, anh: {} })
    dung(true)
    await cho(0)
    expect(kq.tripod.value?.ten).toBe('Điện thoại thử')
    await cho(NHIP_TRIPOD_MS)
    expect(kq.tripodTt.value).toBeNull()
    await cho(NHIP_TRIPOD_MS)
    expect(kq.tripod.value).toBeNull()
  })
  it('chưa có địa bàn: không hỏi; gỡ trang: thôi hỏi', async () => {
    doc.mockResolvedValue(SAN_SANG)
    diaBan.value = null
    dung(true)
    await cho(NHIP_TRIPOD_MS * 2)
    expect(doc).not.toHaveBeenCalled()
    diaBan.value = 3
    await cho(NHIP_TRIPOD_MS)
    expect(doc).toHaveBeenCalledWith(3)
    w!.unmount(); w = null
    await cho(NHIP_TRIPOD_MS * 3)
    expect(doc).toHaveBeenCalledTimes(1)
  })
})
