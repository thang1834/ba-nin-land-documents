import { describe, expect, it } from 'vitest'
import { chiaLo, tuInput, type TepChon } from '../src/api/tai-len'

function tep(ten: string, co: number, duong = ten): TepChon {
  return { file: new File([new Uint8Array(co)], ten), duongDan: duong }
}

describe('tải lên: chia lô, giữ đường dẫn thư mục', () => {
  it('chọn thư mục giữ webkitRelativePath — GCN.pdf trong <Mã>/ lấy được mã', () => {
    const f = new File(['x'], 'GCN.pdf')
    Object.defineProperty(f, 'webkitRelativePath', { value: 'Quét 29-10/HS2/GCN.pdf' })
    const g = new File(['y'], 'HS1 - GCN.pdf')
    expect(tuInput([f, g]).map(t => t.duongDan)).toEqual(['Quét 29-10/HS2/GCN.pdf', 'HS1 - GCN.pdf'])
  })

  it('chia theo cỡ và số file; file một mình quá cỡ không gửi', () => {
    const { lo, quaLon } = chiaLo([tep('a', 6), tep('b', 5), tep('c', 20), tep('d', 4), tep('e', 1)], 10, 2)
    expect(lo.map(x => x.map(t => t.file.name))).toEqual([['a'], ['b', 'd'], ['e']])
    expect(quaLon.map(t => t.file.name)).toEqual(['c'])
  })
})
