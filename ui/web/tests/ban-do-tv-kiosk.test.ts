import { describe, expect, it } from 'vitest'
import { MOI_TO_TV_MS, apLenhTv, lenhTuPhimTv, toKeTiepTv } from '../src/components/ban_do/tv-kiosk'

describe('tab Bản đồ TV — trình chiếu chỉ xem', () => {
  it('mỗi tờ hiện 12 giây', () => {
    expect(MOI_TO_TV_MS).toBe(12_000)
  })
  it('phím remote: mũi tên chuyển tờ, OK dừng/tiếp, Back tiếp tục, phím khác bỏ qua', () => {
    expect(lenhTuPhimTv('ArrowRight')).toBe('sau')
    expect(lenhTuPhimTv('ArrowDown')).toBe('sau')
    expect(lenhTuPhimTv('ArrowLeft')).toBe('truoc')
    expect(lenhTuPhimTv('ArrowUp')).toBe('truoc')
    expect(lenhTuPhimTv('Enter')).toBe('dung_tiep')
    expect(lenhTuPhimTv(' ')).toBe('dung_tiep')
    expect(lenhTuPhimTv('Escape')).toBe('tiep_tuc')
    expect(lenhTuPhimTv('Backspace')).toBe('tiep_tuc')
    expect(lenhTuPhimTv('a')).toBeNull()
    expect(lenhTuPhimTv('Tab')).toBeNull()
  })
  it('trình chiếu vòng quanh danh sách tờ, tờ lạ về tờ đầu', () => {
    const ds = ['252', '253', '254']
    expect(toKeTiepTv(ds, '252', 1)).toBe('253')
    expect(toKeTiepTv(ds, '254', 1)).toBe('252')
    expect(toKeTiepTv(ds, '252', -1)).toBe('254')
    expect(toKeTiepTv(ds, '999', 1)).toBe('252')
    expect(toKeTiepTv([], '252', 1)).toBe('')
  })
  it('chuyển tờ bằng remote thì tạm dừng ở tờ đó; OK bật/tắt; Back chạy tiếp', () => {
    const ds = ['252', '253']
    expect(apLenhTv('sau', true, ds, '252')).toEqual({ dangChay: false, to: '253' })
    expect(apLenhTv('truoc', true, ds, '252')).toEqual({ dangChay: false, to: '253' })
    expect(apLenhTv('dung_tiep', true, ds, '252')).toEqual({ dangChay: false, to: '' })
    expect(apLenhTv('dung_tiep', false, ds, '252')).toEqual({ dangChay: true, to: '' })
    expect(apLenhTv('tiep_tuc', false, ds, '252')).toEqual({ dangChay: true, to: '' })
  })
})
