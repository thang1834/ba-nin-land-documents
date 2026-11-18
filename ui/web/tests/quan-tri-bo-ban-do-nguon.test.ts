import { describe, expect, it } from 'vitest'
import { _datMoiTruong } from '../src/api/trung-tam'
import { CO_TEP_TOI_DA, sha256Tep } from '../src/components/may_tho/may-tho'
import { nguonBoBanDo, nguonTrungTam } from '../src/components/quan_tri_ban_do/nguon'

// Nguồn của mục Bộ bản đồ khi Nơi làm = Máy chủ trung tâm (bản web / app Windows): cùng khuôn với /api/quan-tri-ban-do/… của máy,
// tuyến /api/v1/dia-ban/{id}/quan-tri-ban-do/…; tải .dgn = đưa lên theo sha256 rồi xếp đọc ở máy thợ.
const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '100' }
const json = (than: unknown, status = 200) => new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
interface Goi { duong: string; method: string; than: unknown }
function datFetch(tra: (duong: string, method: string) => Response) {
  const goi: Goi[] = []
  _datMoiTruong(async (url, init) => {
    const body = init?.body
    const g = { duong: decodeURIComponent(String(url).replace(PHIEN.may_chu, '')), method: init?.method ?? 'GET',
      than: body instanceof Blob ? await body.text() : body ? JSON.parse(String(body)) : undefined }
    goi.push(g)
    return tra(g.duong, g.method)
  }, async () => PHIEN)
  return goi
}
const G = '/api/v1/dia-ban/5/quan-tri-ban-do'
const VIEC = { id: 9, loai: 'doc_ban_do', tham_so: { bo: 'bo_a', dgn: ['dau_vao/ban_do/bo_a/DC81.dgn'] }, trang_thai: 'cho' }

describe('nguồn Bộ bản đồ trên máy chủ trung tâm', () => {
  it('không có id địa bàn: nguồn trên máy; có: máy chủ trung tâm', () => {
    expect(nguonBoBanDo().trungTam).toBe(false)
    expect(nguonBoBanDo(5).trungTam).toBe(true)
  })

  it('tổng quan của trang Bản đồ, coi là đọc được (máy thợ đọc); các lệnh bộ đi đúng tuyến, mã bộ ở tham số khi xóa', async () => {
    const goi = datFetch(d => (d.includes('/tong-quan') ? json({ dia_ban: 't/p', che_do: 'trung_tam', doc_duoc: false })
      : d.endsWith('/bo') ? json({ so_dgn: { bo_a: 2 } }) : json({ ma: 'bo_a', chinh: null, da_xoa: ['99'] })))
    const ng = nguonTrungTam(5)
    expect((await ng.tongQuan()).doc_duoc).toBe(true)
    expect(await ng.soDgn()).toEqual({ bo_a: 2 })
    await ng.bangFile('bo_a')
    await ng.taoBo('Bộ A', '#e53935')
    await ng.suaBo({ ma: 'bo_a', ten: 'Bộ A', mau: '#000000', xa_cu: '' })
    await ng.datChinh('bo_a')
    expect(await ng.boBo('bo_a')).toEqual({ ma: 'bo_a', chinh: null, da_xoa: ['99'] })
    await ng.doc('bo_a', 'chon', ['DC81.dgn'], '81')
    expect((await ng.xoaKhongRo('bo_a', 1)).da_xoa).toEqual(['99'])
    expect(goi.map(g => [g.method, g.duong, g.than])).toEqual([
      ['GET', '/api/v1/dia-ban/5/ban-do/tong-quan', undefined],
      ['GET', `${G}/bo`, undefined],
      ['GET', `${G}/bo/file?ma=bo_a`, undefined],
      ['POST', `${G}/bo`, { ten: 'Bộ A', mau: '#e53935' }],
      ['PUT', `${G}/bo`, { ma: 'bo_a', ten: 'Bộ A', mau: '#000000', xa_cu: '' }],
      ['PUT', `${G}/bo-chinh`, { ma: 'bo_a' }],
      ['DELETE', `${G}/bo?ma=bo_a`, undefined],
      ['POST', `${G}/doc`, { ma: 'bo_a', kieu: 'chon', ten: ['DC81.dgn'], so_to: '81' }],
      ['DELETE', `${G}/to-khong-ro-nguon?ma=bo_a&da_thay=1`, undefined]])
  })

  it('tải .dgn: bỏ file không phải .dgn, chỉ tải phần máy chủ chưa có, ghi vào bộ rồi xếp đọc đúng các file đó kèm Số tờ', async () => {
    const a = await sha256Tep(new Blob(['dgn 81']))
    const goi = datFetch((d, m) => (d.endsWith('/tep/thieu') ? json({ thieu: [a] }) : m === 'PUT' && d.includes('/tep/') ? json({})
      : d.endsWith('/ban-do/dgn') ? json({ bo: 'bo_a', them: 1, thay: 0, giu: 0 }) : json({ viec: VIEC, dung_so_to: true }, 201)))
    const kq = await nguonTrungTam(5).taiLen('bo_a', '81', [new File(['dgn 81'], 'DC81.dgn'), new File(['x'], 'ghi chu.txt')])
    expect(kq).toEqual({ da_chay_doc: true, dung_so_to: true, tin: 'Đã đưa 1 file .dgn lên máy chủ — thêm 1, thay 0, giữ 0. Đã xếp đọc ở máy thợ.',
      loi: 'Không tải lên: ghi chu.txt — chỉ nhận file .dgn' })
    expect(goi.map(g => [g.method, g.duong])).toEqual([['POST', '/api/v1/dia-ban/5/tep/thieu'], ['PUT', `/api/v1/dia-ban/5/tep/${a}`],
      ['PUT', '/api/v1/dia-ban/5/ban-do/dgn'], ['POST', `${G}/doc`]])
    expect(goi[2]!.than).toEqual({ bo: 'bo_a', tep: [{ ten: 'DC81.dgn', sha256: a }] })
    expect(goi[3]!.than).toEqual({ ma: 'bo_a', kieu: 'chon', ten: ['DC81.dgn'], so_to: '81' })
  })

  it('tải .dgn: đã lưu mà chưa xếp đọc được (đang đọc) → báo lỗi máy chủ, giữ câu đã đưa lên; file quá lớn → không gửi gì', async () => {
    datFetch((d, m) => (d.endsWith('/tep/thieu') ? json({ thieu: [] }) : d.endsWith('/ban-do/dgn') && m === 'PUT' ? json({ bo: 'bo_a', them: 0, thay: 1, giu: 0 })
      : json({ loi: 'Đang đọc bản đồ ở máy thợ — chờ xong rồi làm lại.', ma: 'dang_chay_viec' }, 423)))
    const kq = await nguonTrungTam(5).taiLen('bo_a', '', [new File(['dgn'], 'DC82.dgn')])
    expect(kq).toEqual({ da_chay_doc: false, dung_so_to: false, tin: 'Đã đưa 1 file .dgn lên máy chủ — thêm 0, thay 1, giữ 0.',
      loi: 'Đang đọc bản đồ ở máy thợ — chờ xong rồi làm lại.' })

    const goi = datFetch(() => json({}))
    const lon = new File(['x'], 'DC83.dgn')
    Object.defineProperty(lon, 'size', { value: CO_TEP_TOI_DA + 1 })
    const k2 = await nguonTrungTam(5).taiLen('bo_a', '', [lon])
    expect(k2.da_chay_doc).toBe(false)
    expect(k2.loi).toContain('DC83.dgn lớn hơn')
    expect(goi).toEqual([])
  })
})
