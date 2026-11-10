import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { LoiApi } from '../src/api/client'
import { CAU_DOI_DIA_BAN, lamSach, taoDon, type MacDinh } from '../src/components/nhap_don/don'

function macDinh(dia_ban: string, kinh_gui: string, thon: string[]): MacDinh {
  return { dia_ban, mau: [{ ma: 'dat_o', nhan: 'Đất ở' }], kinh_gui, dia_danh: `Địa danh ${dia_ban}`, hom_nay: '2026-11-11',
    dia_chi_thon: thon, khac: 'Khác — gõ tay…', loai_dat: { dat_o: [['ONT', 'Đất ở nông thôn'], ['CLN', 'Cây lâu năm']], nn1: [], nnN: [] },
    loai_dat_mac_dinh: { dat_o: 'ONT', nn1: '', nnN: '' }, thoi_han: [], nguon_goc: [], giay_to_mac_dinh: ['CCCD', '', ''] }
}

interface Cho<T> { p: Promise<T>; xong: (v: T) => void; hong: (e: unknown) => void }
function cho<T>(): Cho<T> {
  let xong!: (v: T) => void
  let hong!: (e: unknown) => void
  const p = new Promise<T>((a, b) => { xong = a; hong = b })
  return { p, xong, hong }
}

function gia() {
  const get: Cho<MacDinh>[] = []
  const post: { than: { du_lieu: Record<string, unknown> }; c: Cho<{ html: string; ten_file: string }> }[] = []
  const goi = {
    get: <T,>() => { const c = cho<MacDinh>(); get.push(c); return c.p as unknown as Promise<T> },
    post: <T,>(_u: string, than?: unknown) => {
      const c = cho<{ html: string; ten_file: string }>()
      post.push({ than: than as { du_lieu: Record<string, unknown> }, c })
      return c.p as unknown as Promise<T>
    },
  }
  return { goi, get, post }
}

async function sanSang(g: ReturnType<typeof gia>, d = taoDon(g.goi)) {
  const p = d.napMacDinh(false)
  g.get[0]!.xong(macDinh('t/a', 'Ủy ban A', ['Thôn 1, A']))
  await p
  return d
}

beforeEach(() => { vi.useFakeTimers() })
afterEach(() => { vi.useRealTimers() })

describe('Nhập đơn — In đơn (ND-02)', () => {
  it('xem trước cùng thân đang bay: In chờ chính lời gọi đó (không gửi lại), in bản có chữ vừa gõ', async () => {
    const g = gia()
    const d = await sanSang(g)
    d.f.email = 'thu@vi.du'
    await nextTick()
    vi.advanceTimersByTime(300)                                     // xem trước tự chạy sau 250 ms — đang bay
    expect(g.post.length).toBe(1)
    const ok = d.chuanBiIn()                                         // bấm In khi lời gọi chưa về
    expect(g.post.length).toBe(1)                                    // không gửi thân y hệt lần hai (ApiClient sẽ bỏ vì "đang gửi")
    g.post[0]!.c.xong({ html: '<p>thu@vi.du</p>', ten_file: 'Don.docx' })
    expect(await ok).toBe(true)
    expect(d.html.value).toContain('thu@vi.du')
  })

  it('gõ thêm sau lời gọi đang bay: In gửi bản mới; lời gọi cũ về muộn bị bỏ, không in bản cũ', async () => {
    const g = gia()
    const d = await sanSang(g)
    d.f.ho_ten = 'a'
    await nextTick()
    vi.advanceTimersByTime(300)
    d.f.ho_ten = 'ab'                                                // gõ tiếp, chưa tới 250 ms
    await nextTick()
    const ok = d.chuanBiIn()
    expect(g.post.length).toBe(2)
    expect(g.post[1]!.than.du_lieu.ho_ten).toBe('ab')
    g.post[1]!.c.xong({ html: '<p>AB</p>', ten_file: 'x' })
    g.post[0]!.c.xong({ html: '<p>A</p>', ten_file: 'x' })         // bản cũ về sau
    expect(await ok).toBe(true)
    expect(d.html.value).toBe('<p>AB</p>')
  })

  it('xem trước lỗi (ngữ cảnh đổi, mất kết nối, dữ liệu sai) → không in', async () => {
    for (const ma of ['ngu_canh_doi', 'mat_ket_noi', 'du_lieu_sai']) {
      const g = gia()
      const d = await sanSang(g)
      d.html.value = '<p>bản cũ</p>'
      d.f.cccd = ma
      await nextTick()
      const ok = d.chuanBiIn()
      g.post[0]!.c.hong(new LoiApi(ma === 'ngu_canh_doi' ? 409 : 0, ma, 'lỗi'))
      expect(await ok).toBe(false)
    }
  })
})

describe('Nhập đơn — Đơn mới (ND-21) và đổi địa bàn (Q9, ND-04)', () => {
  it('Đơn mới xóa người / thửa / giấy tờ, giữ mẫu, Kính gửi, Địa danh, ngày, địa chỉ', async () => {
    const g = gia()
    const d = await sanSang(g)
    Object.assign(d.f, { ho_ten: 'x', cccd: '1', thua: '5', dia_chi: 'Thôn 1, A', kinh_gui: 'Sửa tay', thoi_diem: '1993' })
    d.f.gt = ['Sổ', 'b', 'c']
    d.f.loai.dat_o = ['CLN']
    d.donMoi()
    expect([d.f.ho_ten, d.f.cccd, d.f.thua, d.f.thoi_diem]).toEqual(['', '', '', ''])
    expect(d.f.gt).toEqual(['CCCD', '', ''])
    expect(d.f.loai.dat_o).toEqual(['ONT'])
    expect([d.f.mau, d.f.kinh_gui, d.f.dia_chi, d.f.ngay]).toEqual(['dat_o', 'Sửa tay', 'Thôn 1, A', '2026-11-11'])
  })

  it('đổi địa bàn: đặt lại Kính gửi / Địa danh / địa chỉ theo thôn cũ / loại đất và báo; ô khác giữ', async () => {
    const g = gia()
    const d = await sanSang(g)
    Object.assign(d.f, { ho_ten: 'giữ', dia_chi: 'Thôn 1, A', dia_chi_thua: 'gõ tay khác' })
    d.f.loai.dat_o = ['CLN']
    const p = d.napMacDinh(true)
    g.get[1]!.xong(macDinh('t/b', 'Ủy ban B', ['Thôn 9, B']))
    await p
    expect([d.f.kinh_gui, d.f.dia_danh, d.f.dia_chi, d.f.dia_chi_thua, d.f.ho_ten]).toEqual(['Ủy ban B', 'Địa danh t/b', '', 'gõ tay khác', 'giữ'])
    expect(d.f.loai.dat_o).toEqual(['ONT'])
    expect(d.baoDoi.value).toBe(CAU_DOI_DIA_BAN)
  })

  it('đổi địa bàn A → B → C nhanh: mặc định của B về sau C không đè', async () => {
    const g = gia()
    const d = await sanSang(g)
    const pb = d.napMacDinh(true)
    const pc = d.napMacDinh(true)
    g.get[2]!.xong(macDinh('t/c', 'Ủy ban C', []))
    await pc
    g.get[1]!.xong(macDinh('t/b', 'Ủy ban B', []))
    await pb
    expect(d.md.value?.dia_ban).toBe('t/c')
    expect(d.f.kinh_gui).toBe('Ủy ban C')
  })

  it('lần nạp đầu lỗi (mất kết nối) → loiNap có câu (trang không trắng)', async () => {
    const g = gia()
    const d = taoDon(g.goi)
    const p = d.napMacDinh(false)
    g.get[0]!.hong(new LoiApi(0, 'mat_ket_noi', 'Không kết nối được máy chủ giao diện'))
    await p
    expect(d.md.value).toBeNull()
    expect(d.loiNap.value).toContain('Không kết nối được')
  })
})

describe('lamSach', () => {
  it('surrogate lẻ, U+FFFE / U+FFFF → dấu cách; cặp surrogate (emoji) giữ', () => {
    const la = `1${String.fromCharCode(0xd800)}2${String.fromCharCode(0xfffe)}3${String.fromCharCode(0xffff)}4😀`
    expect(lamSach({ a: [la] })).toEqual({ a: ['1 2 3 4😀'] })
  })
})
