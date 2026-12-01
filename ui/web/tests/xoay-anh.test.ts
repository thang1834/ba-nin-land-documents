// Ảnh trang Rà soát của bản Rust (ảnh quét gốc + header x-banin-xoay): khung thu nhỏ / xoay như Pillow rotate(expand=True) của bản Python.
import { describe, expect, it } from 'vitest'
import { gocXoay, khungXoay } from '../src/components/ra_soat_ocr/xoay-anh'

describe('khungXoay', () => {
  it('thu cạnh dài về 1600, không phóng to', () => {
    expect(khungXoay(2480, 3508, 0)).toMatchObject({ rong: 1131, cao: 1600, canvasRong: 1131, canvasCao: 1600 })
    expect(khungXoay(800, 600, 0)).toMatchObject({ rong: 800, cao: 600 })
  })
  it('90 / 270 đổi chiều canvas, quay ngược dấu Pillow (Pillow dương = ngược chiều kim đồng hồ)', () => {
    const k = khungXoay(1240, 1754, 90)
    expect([k.canvasRong, k.canvasCao]).toEqual([1600, 1131])
    expect(k.quay).toBeCloseTo(-Math.PI / 2)
    expect(khungXoay(1240, 1754, 270).quay).toBeCloseTo(-3 * Math.PI / 2)
    expect(khungXoay(1240, 1754, -90)).toMatchObject({ canvasRong: 1600, canvasCao: 1131 })
    expect(khungXoay(1240, 1754, 180)).toMatchObject({ canvasRong: 1131, canvasCao: 1600 })
  })
})

describe('gocXoay', () => {
  it('chỉ đọc số nguyên; thiếu / lạ → null (ảnh bản Python đã xoay sẵn)', () => {
    expect(gocXoay(new Headers({ 'x-banin-xoay': '90' }))).toBe(90)
    expect(gocXoay(new Headers({ 'x-banin-xoay': '0' }))).toBe(0)
    expect(gocXoay(new Headers())).toBeNull()
    expect(gocXoay(new Headers({ 'x-banin-xoay': 'abc' }))).toBeNull()
  })
})
