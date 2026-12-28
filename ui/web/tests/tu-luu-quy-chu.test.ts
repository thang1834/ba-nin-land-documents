// Tự lưu tab Quy chủ (soát PR #143): phản hồi lưu đến sau khi đã sang thửa khác không được đè thẻ mới (ghi nhầm thửa); ô sửa trong lúc
// đang lưu không bị đặt lại mà được lưu tiếp.
import { beforeEach, describe, expect, it } from 'vitest'
import { ref } from 'vue'
import { LoiApi } from '../src/api/client'
import { trangThai } from '../src/api/trang-thai'
import { useTuLuuQuyChu, type DichQuyChu, type KetQuaLuu, type The } from '../src/components/chung/ban-do/tu-luu-quy-chu'

function the(ma: string, chu = '', ghi_chu = ''): The {
  return { ma, to: '81', so_thua: Number(ma.split('_')[1]), trang_thai: 'Chưa có chủ', tdp: '', che_do: 'may', chu_b1: '', sheet: 'NN - Chưa có chủ',
    ly_do: '', sua_luc: '', phien: 'p1', o: { chu, ghi_chu }, don: { trang_thai: '', in_lai: '', ghi_chu_don: '' }, ghi_nen: null }
}
function json(than: unknown, status = 200) {
  return new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
}
interface Cho { url: string; than: Record<string, unknown> | null; tra: (r: Response) => void }
let cho: Cho[] = []
/** Nơi đọc / lưu giả: mỗi lời gọi chờ trong `cho` tới khi test trả lời; trả lời lỗi → LoiApi như trung-tam.ts. */
function goi<T>(url: string, than: Record<string, unknown> | null): Promise<T> {
  return new Promise<Response>(tra => { cho.push({ url, than, tra }) }).then(async r => {
    const j = await r.json() as Record<string, unknown>
    if (!r.ok) throw new LoiApi(r.status, String(j.ma ?? 'loi_http'), String(j.loi ?? ''), j)
    return j as T
  })
}
const DICH: DichQuyChu = {
  the: tham => goi<The>(`/ban-do/thua?${new URLSearchParams(tham)}`, null),
  luu: than => goi<KetQuaLuu>('/ban-do/quy-chu', than),
  luuDon: than => goi<KetQuaLuu>('/ban-do/trang-thai-don', than),
  chuyenHangLoat: (ma, doi) => goi('/ban-do/trang-thai-don/hang-loat', { ma, ...doi }),
  timChu: q => goi(`/ban-do/tim-chu?q=${q}`, null),
  sheetDrive: tdp => goi(`/ban-do/sheet-drive?tdp=${tdp}`, null),
  dongBoSheet: (tdp, cheDo, maKeHoach) => goi('/ban-do/dong-bo-sheet', { tdp, che_do: cheDo, ma_ke_hoach: maKeHoach ?? null }),
}

describe('tự lưu quy chủ', () => {
  beforeEach(() => {
    cho = []
    trangThai.nguCanh = { dia_ban: 't/p', ten_tinh: 't', ten_xa: 'p', tdp: '', co_o_thon: true, co_o_dia_ban: true, tieu_de_tab: '' }
  })
  const xong = () => new Promise(r => setTimeout(r, 0))

  it('lưu thửa A chậm, đã sang thửa B: phản hồi của A không đè thẻ B, gõ cho B thì ghi vào B', async () => {
    const khoa = ref('81|81_2')
    const daLuu: string[] = []
    const t = useTuLuuQuyChu(() => khoa.value, ma => daLuu.push(ma), () => DICH)
    void t.nap('81', '81_2')
    cho.shift()!.tra(json(the('81_2')))
    await xong()
    t.o.value.chu = 'Tên A'
    const luuA = t.luu()
    const putA = cho.shift()!
    expect(putA.than!.ma).toBe('81_2')
    khoa.value = '81|81_5'                                  // bấm thửa khác trong lúc PUT của A đang chờ
    void t.nap('81', '81_5')
    cho.shift()!.tra(json(the('81_5')))
    await xong()
    putA.tra(json({ da_luu: ['Chủ sử dụng xác minh'], cau: 'Đã lưu thửa 81_2', the: the('81_2', 'Tên A'), thua: { ma_to_thua: '81_2' }, xung_dot: [] }))
    await luuA
    expect(daLuu).toEqual(['81_2'])                         // bản đồ vẫn tô lại thửa A
    expect(t.the.value!.ma).toBe('81_5')                    // thẻ vẫn là B
    expect(t.o.value).toEqual({ chu: '', ghi_chu: '' })
    t.o.value.chu = 'Tên B'
    void t.luu()
    expect(cho.shift()!.than).toMatchObject({ ma: '81_5', gia_tri: { chu: 'Tên B' } })
  })

  it('409 của thửa A đến sau khi đã sang B cũng bị bỏ', async () => {
    const khoa = ref('81|81_2')
    const t = useTuLuuQuyChu(() => khoa.value, () => undefined, () => DICH)
    void t.nap('81', '81_2')
    cho.shift()!.tra(json(the('81_2')))
    await xong()
    t.o.value.chu = 'Tên A'
    const luuA = t.luu()
    const putA = cho.shift()!
    khoa.value = '81|81_5'
    void t.nap('81', '81_5')
    cho.shift()!.tra(json(the('81_5')))
    await xong()
    putA.tra(json({ loi: 'Không lưu …', ma: 'du_lieu_doi', the: the('81_2', 'Bên khác') }, 409))
    await luuA
    expect(t.the.value!.ma).toBe('81_5')
    expect(t.canhBao.value).toEqual([])
  })

  it('ô thứ hai sửa trong lúc đang lưu ô thứ nhất: giữ chữ vừa gõ rồi lưu tiếp', async () => {
    const khoa = ref('81|81_2')
    const t = useTuLuuQuyChu(() => khoa.value, () => undefined, () => DICH)
    void t.nap('81', '81_2')
    cho.shift()!.tra(json(the('81_2')))
    await xong()
    t.o.value.chu = 'Tên'
    const luu1 = t.luu()
    const put1 = cho.shift()!
    t.o.value.ghi_chu = 'ghi chú mới'                       // sửa ô Ghi chú trong lúc PUT đầu đang chờ
    await t.luu()                                           // bị hoãn, không gửi trùng
    expect(cho).toHaveLength(0)
    put1.tra(json({ da_luu: ['Chủ sử dụng xác minh'], cau: '', the: the('81_2', 'Tên'), thua: null, xung_dot: [] }))
    await luu1
    expect(t.o.value).toEqual({ chu: 'Tên', ghi_chu: 'ghi chú mới' })      // ô Ghi chú không bị đặt lại
    await xong()
    const put2 = cho.shift()!
    expect(put2.than).toMatchObject({ ma: '81_2', gia_tri: { chu: 'Tên', ghi_chu: 'ghi chú mới' }, goc: { chu: 'Tên', ghi_chu: '' } })
    put2.tra(json({ da_luu: ['Ghi chú'], cau: '', the: the('81_2', 'Tên', 'ghi chú mới'), thua: null, xung_dot: [] }))
  })

  it('đang lưu thửa A thì sang B, gõ và rời ô ngay: ô của B được lưu khi lần lưu của A về', async () => {
    const khoa = ref('81|81_2')
    const t = useTuLuuQuyChu(() => khoa.value, () => undefined, () => DICH)
    void t.nap('81', '81_2')
    cho.shift()!.tra(json(the('81_2')))
    await xong()
    t.o.value.chu = 'Tên A'
    const luuA = t.luu()
    const putA = cho.shift()!
    khoa.value = '81|81_5'
    void t.nap('81', '81_5')
    cho.shift()!.tra(json(the('81_5')))
    await xong()
    t.o.value.chu = 'Tên B'
    await t.luu()                                           // hoãn vì lần lưu của A còn chờ
    expect(cho).toHaveLength(0)
    putA.tra(json({ da_luu: ['Chủ sử dụng xác minh'], cau: '', the: the('81_2', 'Tên A'), thua: null, xung_dot: [] }))
    await luuA
    await xong()
    expect(cho.shift()!.than).toMatchObject({ ma: '81_5', gia_tri: { chu: 'Tên B' }, goc: { chu: '' } })
    expect(t.o.value.chu).toBe('Tên B')
  })

  it('cách xem tờ 2 cấp: cach đi kèm lời nạp và lời lưu của thẻ đó; thẻ theo bộ không gửi cach', async () => {
    const khoa = ref('hai_cap|25|25_2')
    const t = useTuLuuQuyChu(() => khoa.value, () => undefined, () => DICH)
    void t.nap('25', '25_2', 'hai_cap')
    const get = cho.shift()!
    expect(get.url).toContain('cach=hai_cap')
    get.tra(json({ ...the('25_2'), to: '25' }))
    await xong()
    t.o.value.chu = 'Tên'
    const luu = t.luu()
    const put = cho.shift()!
    expect(put.than).toMatchObject({ so_to: '25', ma: '25_2', cach: 'hai_cap' })
    put.tra(json({ da_luu: ['Chủ sử dụng xác minh'], cau: '', the: { ...the('25_2', 'Tên'), to: '25' }, thua: null, xung_dot: [] }))
    await luu
    khoa.value = '|81|81_2'
    void t.nap('81', '81_2')
    const get2 = cho.shift()!
    expect(get2.url).not.toContain('cach')
    get2.tra(json(the('81_2')))
    await xong()
    t.o.value.chu = 'Tên'
    void t.luu()
    expect(cho.shift()!.than).not.toHaveProperty('cach')
  })

  it('nạp và lưu đi qua dich của nguồn (máy chủ trung tâm); 409 nạp lại giá trị mới', async () => {
    const goi: string[] = []
    const dich = {
      the: async (tham: Record<string, string>) => { goi.push(`the ${tham.ma} ${tham.cach ?? ''}`); return { ...the('25_2'), che_do: 'trung_tam' as const } },
      luu: async (than: Record<string, unknown>) => {
        goi.push(`luu ${than.ma} ${JSON.stringify(than.gia_tri)}`)
        throw new LoiApi(409, 'du_lieu_doi', 'Không lưu "Tên chủ": người khác vừa sửa', { the: { ...the('25_2', 'Tên Người Khác'), che_do: 'trung_tam' } })
      },
      luuDon: async () => { throw new Error('không gọi luuDon trong ca này') },
      chuyenHangLoat: async () => ({ da_chuyen: [], bo_qua: [], cau: '' }),
      timChu: async () => ({ tong: 0, ds: [] }),
      sheetDrive: async (tdp: string) => ({ tdp, ten_file: null, url: null, quyen: 'xem' as const, sua_duoc: false }),
      dongBoSheet: async () => { throw new Error('không gọi dongBoSheet trong ca này') },
    }
    const t = useTuLuuQuyChu(() => '25|25_2', () => undefined, () => dich)
    await t.nap('25', '25_2', 'hai_cap')
    t.o.value.chu = 'Tên Của Tôi'
    await t.luu()
    expect(goi).toEqual(['the 25_2 hai_cap', 'luu 25_2 {"chu":"Tên Của Tôi","ghi_chu":""}'])
    expect(cho).toEqual([])                                  // không gọi nơi đọc / lưu khác
    expect([t.the.value!.o.chu, t.o.value.chu, t.canhBao.value]).toEqual(['Tên Người Khác', 'Tên Người Khác', ['Không lưu "Tên chủ": người khác vừa sửa']])
  })

  it('tự lưu Tiến độ đơn: gửi gia_tri/goc ba ô, 409 nạp giá trị mới', async () => {
    const khoa = ref('81|81_2')
    const t = useTuLuuQuyChu(() => khoa.value, () => undefined, () => DICH)
    void t.nap('81', '81_2')
    cho.shift()!.tra(json(the('81_2')))
    await xong()
    t.oDon.value = { trang_thai: 'đã kiểm, chưa ký', in_lai: 'chưa in', ghi_chu_don: 'in lại vì sai diện tích' }
    const luu = t.luuDon()
    const put = cho.shift()!
    expect(put.url).toBe('/ban-do/trang-thai-don')
    expect(put.than).toMatchObject({ ma: '81_2', gia_tri: { trang_thai: 'đã kiểm, chưa ký', in_lai: 'chưa in' },
      goc: { trang_thai: '', in_lai: '', ghi_chu_don: '' } })
    const theMoi = the('81_2')
    theMoi.don = { trang_thai: 'đã thu đơn', in_lai: 'chưa in', ghi_chu_don: '' }
    put.tra(json({ loi: 'Không lưu "Trạng thái đơn": người khác vừa sửa', ma: 'du_lieu_doi', the: theMoi }, 409))
    await luu
    expect(t.oDon.value.trang_thai).toBe('đã thu đơn')
    expect(t.canhBao.value.length).toBe(1)
  })

  it('đẩy lên Drive: thử xem diff rồi ghi kèm mã kế hoạch', async () => {
    const thu = DICH.dongBoSheet('Mỏ Thổ', 'thu')
    const goiThu = cho.shift()!
    expect(goiThu.url).toBe('/ban-do/dong-bo-sheet')
    expect(goiThu.than).toMatchObject({ tdp: 'Mỏ Thổ', che_do: 'thu' })
    goiThu.tra(json({ tdp: 'Mỏ Thổ', se_ghi: 2, giong_nhau: 0, bo_qua: 0, xung_dot: 0, ma_ke_hoach: 'abc',
      chi_tiet_ghi: [], chi_tiet_bo_qua: [] }))
    expect((await thu).ma_ke_hoach).toBe('abc')
    const ghi = DICH.dongBoSheet('Mỏ Thổ', 'ghi', 'abc')
    const goiGhi = cho.shift()!
    expect(goiGhi.than).toMatchObject({ che_do: 'ghi', ma_ke_hoach: 'abc' })
    goiGhi.tra(json({ tdp: 'Mỏ Thổ', se_ghi: 0, giong_nhau: 2, bo_qua: 0, xung_dot: 0, da_ghi: 2,
      cau: 'Đã đẩy 2 ô', chi_tiet_ghi: [], chi_tiet_bo_qua: [] }))
    expect((await ghi).da_ghi).toBe(2)
  })
})
