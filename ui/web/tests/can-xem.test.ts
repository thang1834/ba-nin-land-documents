// Ô "cần xem" của Rà soát OCR (CN-8): đọc câu vấn đề Bước 4 bản Rust ghi, cờ tắt sẵn thì không tô gì.
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { canXemDong, cotCanXem, DAU_CAN_XEM, oCanXem, TO_O_CAN_XEM } from '../src/components/ra_soat_ocr/can-xem'

const DONG = { _id: 'A#1', _issues: ['Thẻ GT mặt sau thiếu', `${DAU_CAN_XEM}C, I`] }

describe('can-xem', () => {
  it('lấy cột từ câu vấn đề, bỏ câu khác', () => {
    expect(cotCanXem(DONG._issues)).toEqual(['C', 'I'])
    expect(cotCanXem(['khác'])).toEqual([])
    expect(cotCanXem(undefined)).toEqual([])
    expect(cotCanXem([`${DAU_CAN_XEM}AZ`])).toEqual(['AZ'])
  })

  it('cờ tắt sẵn: không tô ô nào', () => {
    expect(TO_O_CAN_XEM).toBe(false)
    expect(canXemDong(DONG)).toEqual([])
    expect(oCanXem([DONG]).size).toBe(0)
  })

  it('bật cờ: khóa ô của lưới ID|cột', () => {
    expect(canXemDong(DONG, true)).toEqual(['C', 'I'])
    expect([...oCanXem([DONG, { _id: 'A#2', _issues: [] }], true)]).toEqual(['A#1|C', 'A#1|I'])
  })

  it('đầu câu trùng hằng CAN_XEM của Bước 4 bản Rust', () => {
    const rs = readFileSync(join(__dirname, '..', '..', '..', 'rust', 'crates', 'banin', 'src', 'buoc_4', 'khung.rs'), 'utf8')
    expect(rs).toContain(`pub const CAN_XEM: &str = "${DAU_CAN_XEM}";`)
  })
})
