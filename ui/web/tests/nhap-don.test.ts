import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { LoiApi } from '../src/api/client'
import { CAU_DIEN_QR, CAU_DOI_DIA_BAN, lamSach, quenDonNho, taoDon, type MacDinh, type PhienDon } from '../src/components/nhap_don/don'

function macDinh(dia_ban: string, thon: string[], dien_thoai = false): MacDinh {
  return { dia_ban, mau: [{ ma: 'dat_o', nhan: 'Đất ở' }], hom_nay: '2026-11-11',
    dia_chi_thon: thon, khac: 'Khác — gõ tay…', loai_dat: { dat_o: [['ONT', 'Đất ở nông thôn'], ['CLN', 'Cây lâu năm']], nn1: [], nnN: [] },
    loai_dat_mac_dinh: { dat_o: 'ONT', nn1: '', nnN: '' }, thoi_han: [], nguon_goc: [], giay_to_mac_dinh: ['CCCD', '', ''], dien_thoai }
}

function phien(id: string, rev = 0, cccd = { so: '', ho_ten: '', nguon: '' }, them: Partial<PhienDon> = {}): PhienDon {
  return { id, rev, anh: {}, cccd, dang_mo: true, du: false, co_cccd: false, chua_doc: false, ...them }
}

interface Cho<T> { p: Promise<T>; xong: (v: T) => void; hong: (e: unknown) => void }
function cho<T>(): Cho<T> {
  let xong!: (v: T) => void
  let hong!: (e: unknown) => void
  const p = new Promise<T>((a, b) => { xong = a; hong = b })
  return { p, xong, hong }
}

// Máy chủ giả: mỗi lời gọi một promise chờ test trả lời; tách theo đường dẫn
function gia() {
  const get: Cho<MacDinh>[] = []
  const hoi: { tham?: Record<string, string>; c: Cho<PhienDon> }[] = []
  const post: { than: { du_lieu: Record<string, unknown>; don_id: string; don_rev: number }; c: Cho<{ html: string; ten_file: string }> }[] = []
  const mo: { than: { id: string }; c: Cho<PhienDon> }[] = []
  const goi = {
    get: <T,>(url: string, tham?: Record<string, string>) => {
      if (url.includes('dien-thoai/phien')) { const c = cho<PhienDon>(); hoi.push({ tham, c }); return c.p as unknown as Promise<T> }
      const c = cho<MacDinh>(); get.push(c); return c.p as unknown as Promise<T>
    },
    post: <T,>(url: string, than?: unknown) => {
      if (url.includes('dien-thoai/phien')) { const c = cho<PhienDon>(); mo.push({ than: than as { id: string }, c }); return c.p as unknown as Promise<T> }
      const c = cho<{ html: string; ten_file: string }>()
      post.push({ than: than as never, c })
      return c.p as unknown as Promise<T>
    },
  }
  return { goi, get, post, hoi, mo }
}

async function sanSang(g: ReturnType<typeof gia>, d = taoDon(g.goi), dienThoai = false) {
  const p = d.napMacDinh(false)
  g.get[0]!.xong(macDinh('t/a', ['Thôn 1, A'], dienThoai))
  await p
  return d
}

const xa = () => new Promise(r => setTimeout(r, 0))

beforeEach(() => { vi.useFakeTimers(); quenDonNho() })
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

  it('PR #158: thân không còn Kính gửi / địa danh / ngày (máy chủ theo địa bàn + hôm nay)', async () => {
    const g = gia()
    const d = await sanSang(g)
    expect(Object.keys(d.duLieu.value.du_lieu)).not.toContain('kinh_gui')
    expect(Object.keys(d.duLieu.value.du_lieu)).not.toContain('ngay')
    expect(d.duLieu.value.don_id).toBe('')                            // chế độ kho / chưa có phiên: không ảnh
  })
})

describe('Nhập đơn — Đơn mới (ND-21) và đổi địa bàn (Q9, ND-04)', () => {
  it('Đơn mới xóa người / thửa / giấy tờ, giữ mẫu, địa chỉ', async () => {
    const g = gia()
    const d = await sanSang(g)
    Object.assign(d.f, { ho_ten: 'x', cccd: '1', thua: '5', dia_chi: 'Thôn 1, A', thoi_diem: '1993' })
    d.f.gt = ['Sổ', 'b', 'c']
    d.f.loai.dat_o = ['CLN']
    d.donMoi()
    expect([d.f.ho_ten, d.f.cccd, d.f.thua, d.f.thoi_diem]).toEqual(['', '', '', ''])
    expect(d.f.gt).toEqual(['CCCD', '', ''])
    expect(d.f.loai.dat_o).toEqual(['ONT'])
    expect([d.f.mau, d.f.dia_chi]).toEqual(['dat_o', 'Thôn 1, A'])
  })

  it('đổi địa bàn: đặt lại địa chỉ theo thôn cũ / loại đất và báo; ô khác giữ', async () => {
    const g = gia()
    const d = await sanSang(g)
    Object.assign(d.f, { ho_ten: 'giữ', dia_chi: 'Thôn 1, A', dia_chi_thua: 'gõ tay khác' })
    d.f.loai.dat_o = ['CLN']
    const p = d.napMacDinh(true)
    g.get[1]!.xong(macDinh('t/b', ['Thôn 9, B']))
    await p
    expect([d.f.dia_chi, d.f.dia_chi_thua, d.f.ho_ten]).toEqual(['', 'gõ tay khác', 'giữ'])
    expect(d.f.loai.dat_o).toEqual(['ONT'])
    expect(d.baoDoi.value).toBe(CAU_DOI_DIA_BAN)
  })

  it('đổi địa bàn A → B → C nhanh: mặc định của B về sau C không đè', async () => {
    const g = gia()
    const d = await sanSang(g)
    const pb = d.napMacDinh(true)
    const pc = d.napMacDinh(true)
    g.get[2]!.xong(macDinh('t/c', ['Thôn C, C']))
    await pc
    g.get[1]!.xong(macDinh('t/b', ['Thôn B, B']))
    await pb
    expect(d.md.value?.dia_ban).toBe('t/c')
    expect(d.md.value?.dia_chi_thon).toEqual(['Thôn C, C'])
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

describe('Nhập đơn — CCCD + chữ ký từ điện thoại (PR #158)', () => {
  const A = 'a'.repeat(16)
  const B = 'b'.repeat(16)
  const THE = { so: '001234567890', ho_ten: 'Nguyễn Văn Thử', nguon: 'qr' }

  async function coPhien(g: ReturnType<typeof gia>, bao?: (c: string) => void) {
    const d = await sanSang(g, taoDon(g.goi, { baoDien: bao }), true)
    expect(g.mo.length).toBe(1)                                      // chế độ máy: mở phiên ngay khi nạp xong
    expect(g.mo[0]!.than).toEqual({ id: '' })
    g.mo[0]!.c.xong(phien(A))
    await xa()
    expect(d.don.id).toBe(A)
    return d
  }

  it('rev đổi → thân xem trước mang don_id + don_rev mới; đọc được họ tên / số mới → điền một lần, sửa tay sau đó giữ', async () => {
    vi.useRealTimers()
    const g = gia()
    const bao: string[] = []
    const d = await coPhien(g, c => bao.push(c))
    const p = d.hoiPhien()
    expect(g.hoi[0]!.tham).toEqual({ id: A })
    g.hoi[0]!.c.xong(phien(A, 2, THE))
    await p
    expect([d.f.ho_ten, d.f.cccd]).toEqual([THE.ho_ten, THE.so])
    expect(bao).toEqual([CAU_DIEN_QR])
    expect([d.duLieu.value.don_id, d.duLieu.value.don_rev]).toEqual([A, 2])
    d.f.ho_ten = 'sửa tay'
    const p2 = d.hoiPhien()
    g.hoi[1]!.c.xong(phien(A, 3, THE))                                // cùng lần đọc (chỉ thêm chữ ký): không đè ô đã sửa
    await p2
    expect(d.f.ho_ten).toBe('sửa tay')
    expect(bao.length).toBe(1)
  })

  it('Đơn mới khi lần hỏi phiên cũ đang bay: ảnh / họ tên của đơn cũ về muộn bị bỏ, không gắn vào đơn mới', async () => {
    vi.useRealTimers()
    const g = gia()
    const d = await coPhien(g)
    const p = d.hoiPhien()                                           // hỏi đơn A — chưa về
    d.donMoi()                                                       // bấm Đơn mới
    expect(d.don.id).toBe('')                                        // thân xem trước ngay lập tức không còn ảnh của A
    expect(g.mo[1]!.than).toEqual({ id: '' })
    g.hoi[0]!.c.xong(phien(A, 5, THE, { du: true }))                  // phản hồi của A về muộn
    await p
    expect([d.f.ho_ten, d.f.cccd, d.don.id, d.don.rev]).toEqual(['', '', '', 0])
    g.mo[1]!.c.xong(phien(B))
    await xa()
    expect([d.don.id, d.duLieu.value.don_id]).toEqual([B, B])
    expect(d.don.tt?.du).toBe(false)
  })

  it('đổi địa bàn khi lần hỏi đang bay: kết quả về muộn bị bỏ (không điền ô); phiên giữ nguyên', async () => {
    vi.useRealTimers()
    const g = gia()
    const d = await coPhien(g)
    const p = d.hoiPhien()
    const pm = d.napMacDinh(true)
    g.get[1]!.xong(macDinh('t/b', [], true))
    await pm
    g.hoi[0]!.c.xong(phien(A, 4, THE))
    await p
    expect([d.f.ho_ten, d.don.rev, d.don.id]).toEqual(['', 0, A])
  })

  it('hai lần hỏi chồng nhau: lần cũ về sau không ghi đè lần mới', async () => {
    vi.useRealTimers()
    const g = gia()
    const d = await coPhien(g)
    const p1 = d.hoiPhien()
    const p2 = d.hoiPhien()
    g.hoi[1]!.c.xong(phien(A, 3))
    await p2
    g.hoi[0]!.c.xong(phien(A, 1))
    await p1
    expect(d.don.rev).toBe(3)
  })

  it('phiên đã đóng (404) → mở phiên mới; tab khác giữ đơn mà tab này đang dùng → lấy lại', async () => {
    vi.useRealTimers()
    const g = gia()
    const d = await coPhien(g)
    const p = d.hoiPhien(true)
    g.hoi[0]!.c.xong(phien(A, 1, undefined, { dang_mo: false }))
    await xa()
    expect(g.mo[1]!.than).toEqual({ id: A })                         // lấy lại quyền đơn đang mở
    g.mo[1]!.c.xong(phien(A, 1))
    await p
    const p2 = d.hoiPhien()
    g.hoi[1]!.c.hong(new LoiApi(404, 'khong_co', 'đã đóng'))
    await xa()
    expect(d.don.id).toBe('')
    expect(g.mo[2]!.than).toEqual({ id: '' })
    g.mo[2]!.c.xong(phien(B))
    await p2
    expect(d.don.id).toBe(B)
  })

  it('rời trang rồi quay lại: gắn lại đúng phiên đã chụp (ảnh không mất), họ tên / số điền lại; Đơn mới rồi quay lại → phiên mới', async () => {
    vi.useRealTimers()
    const g = gia()
    await coPhien(g)                                                 // trang lần 1: phiên A
    const g2 = gia()
    const d2 = await sanSang(g2, taoDon(g2.goi), true)               // quay lại trang (dựng lại form trống)
    expect(g2.mo[0]!.than).toEqual({ id: A })
    expect(d2.duLieu.value.don_id).toBe(A)                          // bản xem trước đầu tiên đã mang đúng phiên
    g2.mo[0]!.c.xong(phien(A, 3, THE, { du: true }))
    await xa()
    expect([d2.don.id, d2.f.ho_ten, d2.f.cccd, d2.don.tt?.du]).toEqual([A, THE.ho_ten, THE.so, true])
    d2.donMoi()
    g2.mo[1]!.c.xong(phien(B))
    await xa()
    const g3 = gia()
    await sanSang(g3, taoDon(g3.goi), true)
    expect(g3.mo[0]!.than).toEqual({ id: B })
  })

  it('rời trang, đổi địa bàn rồi quay lại: KHÔNG gắn lại phiên / CCCD của người ở địa bàn cũ — mở phiên mới, form trống', async () => {
    vi.useRealTimers()
    const g = gia()
    const d = await coPhien(g)                                       // địa bàn t/a: chụp CCCD + ký cho người X
    const p = d.hoiPhien()
    g.hoi[0]!.c.xong(phien(A, 3, THE, { du: true }))
    await p
    expect(d.f.ho_ten).toBe(THE.ho_ten)
    const g2 = gia()
    const d2 = taoDon(g2.goi)                                        // quay lại trang sau khi thanh bên đổi sang t/b
    const pm = d2.napMacDinh(false)
    g2.get[0]!.xong(macDinh('t/b', ['Thôn 9, B'], true))
    await pm
    expect(g2.mo[0]!.than).toEqual({ id: '' })                      // không gửi id phiên của X
    expect(d2.duLieu.value.don_id).toBe('')
    g2.mo[0]!.c.xong(phien(B))
    await xa()
    expect([d2.don.id, d2.f.ho_ten, d2.f.cccd, d2.don.tt?.du]).toEqual([B, '', '', false])
    const g3 = gia()                                                 // quay lại lần nữa, vẫn t/b → gắn lại phiên B (của t/b)
    const d3 = taoDon(g3.goi)
    const p3 = d3.napMacDinh(false)
    g3.get[0]!.xong(macDinh('t/b', ['Thôn 9, B'], true))
    await p3
    expect(g3.mo[0]!.than).toEqual({ id: B })
  })

  it('phiên đã nhớ bị dọn: máy chủ trả phiên mới, trang theo phiên mới', async () => {
    vi.useRealTimers()
    const g = gia()
    await coPhien(g)
    const g2 = gia()
    const d2 = await sanSang(g2, taoDon(g2.goi), true)
    g2.mo[0]!.c.xong(phien(B))                                       // POST {id: A} — A đã bị dọn → B
    await xa()
    expect(d2.don.id).toBe(B)
  })

  it('chế độ kho: không mở phiên, không hỏi', async () => {
    const g = gia()
    const d = await sanSang(g)
    await d.hoiPhien(true)
    expect([g.mo.length, g.hoi.length]).toEqual([0, 0])
  })
})

describe('lamSach', () => {
  it('surrogate lẻ, U+FFFE / U+FFFF → dấu cách; cặp surrogate (emoji) giữ', () => {
    const la = `1${String.fromCharCode(0xd800)}2${String.fromCharCode(0xfffe)}3${String.fromCharCode(0xffff)}4😀`
    expect(lamSach({ a: [la] })).toEqual({ a: ['1 2 3 4😀'] })
  })
})
