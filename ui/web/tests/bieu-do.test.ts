import { describe, expect, it } from 'vitest'
import { caoBieuDo, dinhDangNgay, dinhNghia, type DuLieuBieuDo } from '../src/components/chung/bieu-do'
import { _datLai, boDanhDau, canChupMoc } from '../src/components/tien_do/moc'

const dl: DuLieuBieuDo = {
  truc_nhom: 'Thôn', truc_so: 'Thửa', thu_tu: ['Tứ Sơn', 'An Đức'], loai: ['Có chủ', 'Chưa quy chủ'], mau: ['#0d0d0d', '#e0e0e0'],
  dong: [{ nhom: 'Tứ Sơn', loai: 'Có chủ', so: 2 }, { nhom: 'Tứ Sơn', loai: 'Chưa quy chủ', so: 1 }, { nhom: 'An Đức', loai: 'Có chủ', so: 5 }],
}

describe('Chart (bieu-do.ts)', () => {
  it('cao như Altair cũ: cột ngang max(220, 28 × hàng), còn lại 260', () => {
    expect(caoBieuDo('cot-ngang', dl)).toBe(220)
    expect(caoBieuDo('cot-ngang', { ...dl, thu_tu: Array.from({ length: 10 }, (_, i) => String(i)) })).toBe(280)
    expect(caoBieuDo('cot-doc', dl)).toBe(260)
  })

  it('dựng được ba kiểu; trục loại giữ đúng thứ tự danh sách (không xếp chữ cái)', () => {
    for (const k of ['cot-ngang', 'cot-doc', 'duong'] as const) expect(dinhNghia(k, dl)).toBeTruthy()
    const d = dinhNghia('cot-ngang', dl) as unknown as { scales: { y: { scale: { domain(): string[] } } } }
    expect(d.scales.y.scale.domain()).toEqual(['Tứ Sơn', 'An Đức'])
    const t = dinhNghia('duong', { loai: ['A'], mau: ['#000'], dong: [{ nhom: '2026-11-02', loai: 'A', so: 1 }] }, true)
    expect(t).toBeTruthy()
    expect(dinhDangNgay(new Date('2026-11-02T00:00:00Z'))).toBe('02/11')
  })
})

describe('mốc chụp một lần mỗi phiên trình duyệt', () => {
  it('lần đầu trong ngày mới chụp; lỗi thì bỏ đánh dấu để thử lại', () => {
    _datLai()
    expect(canChupMoc('2026-11-11')).toBe(true)
    expect(canChupMoc('2026-11-11')).toBe(false)
    expect(canChupMoc('2026-11-12')).toBe(true)
    boDanhDau('2026-11-11')
    expect(canChupMoc('2026-11-11')).toBe(true)
  })
})
