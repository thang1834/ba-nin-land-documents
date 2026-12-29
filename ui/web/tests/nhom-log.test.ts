import { describe, expect, it } from 'vitest'
import type { DongLog } from '../src/api/viec'
import { locCanhBao, nhomLog } from '../src/components/chung/nhom-log'

let so = 0
function d(chu: string, lop = '', them: Partial<DongLog> = {}): DongLog {
  return { so: ++so, chu, lop, ...them }
}

describe('nhomLog (logview.group_lines_by_record / group_detail_lines / chi_canh_bao)', () => {
  it('gom dòng của một hồ sơ vào một khối tại vị trí dòng đầu, tiêu đề là dòng tổng kết; ẩn dòng nhiễu', () => {
    const ds = [
      d('[2] Đọc và OCR 2 hồ sơ', 'step'),
      d('  · HS1: 2 trang cần đọc', '', { ma: 'HS1', nhom: 'start', tong: 2 }),
      d('  · HS2: 1 trang cần đọc', '', { ma: 'HS2', nhom: 'start', tong: 1 }),
      d('  · HS1 - GCN.pdf trang 1: GCN', '', { ma: 'HS1', nhom: 'page' }),
      d('C:/x/site-packages/a.py: UserWarning', 'dim', { an: true }),
      d('  ✗ HS1: 1/2 trang chưa OCR — lỗi mạng', 'err', { ma: 'HS1', nhom: 'err', err_k: 1, err_tail: '1/2 trang chưa OCR — lỗi mạng' }),
      d('  • [1/2] HS1: GCN 1 file', 'bullet', { ma: 'HS1', nhom: 'done' }),
    ]
    const m = nhomLog(ds)
    expect(m.map(x => x.loai)).toEqual(['dong', 'ho_so', 'ho_so'])
    const hs1 = m[1]!
    expect(hs1.loai === 'ho_so' && hs1.g.ma).toBe('HS1')
    if (hs1.loai !== 'ho_so') throw new Error()
    expect(hs1.g.xong?.chu).toContain('[1/2] HS1')
    expect([hs1.g.trang, hs1.g.loi, hs1.g.tong, hs1.g.err, hs1.g.errTail]).toEqual([1, 0, 2, 1, '1/2 trang chưa OCR — lỗi mạng'])
    const hs2 = m[2]!
    expect(hs2.loai === 'ho_so' && !hs2.g.xong && hs2.g.tong === 1).toBe(true)        // chưa xong: "đang đọc… 0/1 trang"
  })

  it('lọc Chỉ cảnh báo & lỗi: khối chỉ còn dòng ✗ thành dòng thường; ↳ giữ theo dòng nó thuộc về', () => {
    const ds = [
      d('[1] Đọc', 'step'), d('  · HS1: 2 trang cần đọc', '', { ma: 'HS1', nhom: 'start', tong: 2 }),
      d('  ✗ HS1: 2/2 trang chưa OCR', 'err', { ma: 'HS1', nhom: 'err', err_k: 2, err_tail: '2/2 trang chưa OCR' }),
      d('⚠ 2 mã không có trong sổ', 'warn'), d('  ↳ 1_2', 'sub'), d('  ↳ 1_3', 'sub'),
      d('- dòng thường', 'bullet'), d('  ↳ con của dòng thường', 'sub'),
    ]
    expect(locCanhBao(ds).map(x => x.chu.trim())).toEqual(['[1] Đọc', '✗ HS1: 2/2 trang chưa OCR', '⚠ 2 mã không có trong sổ', '↳ 1_2', '↳ 1_3'])
    const m = nhomLog(ds, true)
    expect(m.map(x => x.loai)).toEqual(['dong', 'dong', 'ds'])
    const ds2 = m[2]!
    expect(ds2.loai === 'ds' && ds2.con.length).toBe(2)
    const tat = nhomLog(ds)
    expect(tat.map(x => x.loai)).toEqual(['dong', 'ho_so', 'ds', 'ds'])                 // không lọc: ↳ dưới dòng "-" cũng gom
  })

  it('hai khối ↳ dưới hai dòng giống hệt nhau có khóa khác nhau (giữ khối đang mở đúng khối)', () => {
    const m = nhomLog([d('⚠ 2 mã', 'warn'), d('  ↳ 1_2', 'sub'), d('⚠ 2 mã', 'warn'), d('  ↳ 1_3', 'sub')])
    const khoa = m.map(x => (x.loai === 'ds' ? x.khoa : ''))
    expect(khoa[0]).not.toBe(khoa[1])
  })
})
