import { describe, it, expect } from 'vitest'
import { bieuTuong } from '../src/bieu-tuong'

describe('khói', () => {
  it('biểu tượng lạ về dấu hỏi', () => {
    expect(bieuTuong('khong_co')).toBe('material-symbols-light:help-outline')
  })
})
