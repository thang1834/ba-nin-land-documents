import { describe, expect, it } from 'vitest'
import { tuInput } from '../src/api/tai-len'

describe('tải lên: giữ đường dẫn thư mục', () => {
  it('chọn thư mục giữ webkitRelativePath — GCN.pdf trong <Mã>/ lấy được mã', () => {
    const f = new File(['x'], 'GCN.pdf')
    Object.defineProperty(f, 'webkitRelativePath', { value: 'Quét 29-10/HS2/GCN.pdf' })
    const g = new File(['y'], 'HS1 - GCN.pdf')
    expect(tuInput([f, g]).map(t => t.duongDan)).toEqual(['Quét 29-10/HS2/GCN.pdf', 'HS1 - GCN.pdf'])
  })

})
