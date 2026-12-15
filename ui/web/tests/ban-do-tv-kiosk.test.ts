import { describe, expect, it } from 'vitest'
import { HAN_CHO_TV_MS, nenVeChoTv } from '../src/components/ban_do/tv-kiosk'

describe('tab TV/kiosk bản đồ', () => {
  it('chưa đủ 3 phút không chạm thì chưa về chờ', () => {
    expect(nenVeChoTv(1_000, 1_000 + HAN_CHO_TV_MS - 1)).toBe(false)
  })
  it('đủ 3 phút không chạm thì về màn hình chờ', () => {
    expect(nenVeChoTv(1_000, 1_000 + HAN_CHO_TV_MS)).toBe(true)
    expect(HAN_CHO_TV_MS).toBe(180_000)
  })
})
