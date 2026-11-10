import { reactive } from 'vue'
import { boMa, gieoMa, taoOMa } from '../src/components/tiep_nhan/o-ma'

describe('ô mã Tiếp nhận (Q6)', () => {
  it('chưa sửa → nạp lại gieo theo máy chủ, rev mới', () => {
    const o = taoOMa(reactive<Record<string, string>>({}))
    gieoMa(o, 'a', '', 1)
    gieoMa(o, 'a', 'MA1', 2)                   // máy đọc xong mã
    expect(o.go.a).toBe('MA1')
    expect(o.rev.a).toBe(2)
  })

  it('đã sửa → giữ chữ đang gõ và rev lúc bắt đầu sửa', () => {
    const o = taoOMa(reactive<Record<string, string>>({}))
    gieoMa(o, 'a', 'MA1', 2)
    o.go.a = 'MA9'
    gieoMa(o, 'a', 'MA2', 3)                   // điện thoại sửa mã ở nơi khác
    expect(o.go.a).toBe('MA9')
    expect(o.rev.a).toBe(2)                    // Lưu gửi rev 2 → máy chủ 409 du_lieu_doi
  })

  it('chữ đang gõ trùng giá trị mới → coi như chưa sửa', () => {
    const o = taoOMa(reactive<Record<string, string>>({}))
    gieoMa(o, 'a', 'MA1', 2)
    o.go.a = 'MA2'
    gieoMa(o, 'a', 'MA2', 3)
    expect(o.rev.a).toBe(3)
    gieoMa(o, 'a', 'MA3', 4)
    expect(o.go.a).toBe('MA3')
  })

  it('bỏ → lần nạp sau gieo lại', () => {
    const o = taoOMa(reactive<Record<string, string>>({}))
    gieoMa(o, 'a', 'MA1', 2)
    o.go.a = 'X'
    boMa(o, 'a')
    gieoMa(o, 'a', 'MA2', 5)
    expect(o.go.a).toBe('MA2')
    expect(o.rev.a).toBe(5)
  })
})
