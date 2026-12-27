import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { LoiApi } from '../src/api/client'
import { CAU_DIEN_QR, CAU_DOI_DIA_BAN, cauPhanLoai, doiFormCu, dongTrong, dsNam, KHAC_CU, lamSach, quenDonNho, taoDon, type KetQuaThua, type MacDinh, type PhienDon,
  type TraThua, SO_DONG_SAN, SO_DONG_THEM_MAX, soDongThem } from '../src/components/nhap_don/don'
import { chu } from '../src/ngon-ngu'

function macDinh(dia_ban: string, thon: string[], dien_thoai = false, dia_chi_mac_dinh = ''): MacDinh {
  return { dia_ban, mau: [{ ma: 'dat_o', nhan: 'Đất ở' }], hom_nay: '2026-11-11',
    dia_chi_thon: thon, dia_chi_mac_dinh, loai_dat: { dat_o: [['ONT', 'Đất ở nông thôn'], ['CLN', 'Cây lâu năm']], nn1: [], nnN: [] },
    loai_dat_mac_dinh: { dat_o: 'ONT', nn1: '', nnN: '' }, thoi_han: [], nguon_goc: [], giay_to_mac_dinh: ['CCCD', '', ''], dien_thoai,
    goi_y_to: '' }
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
  const tra: { than: { thua: { to: string; thua: string }[] }; c: Cho<TraThua> }[] = []
  const goi = {
    get: <T,>(url: string, tham?: Record<string, string>) => {
      if (url.includes('dien-thoai/phien')) { const c = cho<PhienDon>(); hoi.push({ tham, c }); return c.p as unknown as Promise<T> }
      const c = cho<MacDinh>(); get.push(c); return c.p as unknown as Promise<T>
    },
    post: <T,>(url: string, than?: unknown) => {
      if (url.includes('dien-thoai/phien')) { const c = cho<PhienDon>(); mo.push({ than: than as { id: string }, c }); return c.p as unknown as Promise<T> }
      if (url.endsWith('/thua')) { const c = cho<TraThua>(); tra.push({ than: than as never, c }); return c.p as unknown as Promise<T> }
      const c = cho<{ html: string; ten_file: string }>()
      post.push({ than: than as never, c })
      return c.p as unknown as Promise<T>
    },
  }
  return { goi, get, post, hoi, mo, tra }
}

const kq = (to: string, thua: string, co: boolean | null, them: Partial<KetQuaThua> = {}): KetQuaThua =>
  ({ to, thua, co, tdp: '', sheet: '', chu: '', dien_tich: '', loai_dat: '', ...them })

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

  it('gõ rồi xóa trong lúc máy chủ chậm (thân về lại thân của lời cũ đang bay): dùng lại lời đó, không gửi POST trùng, kết quả áp cho bản hiện', async () => {
    const g = gia()
    const d = await sanSang(g)
    d.f.ho_ten = 'a'
    await nextTick()
    vi.advanceTimersByTime(300)                                     // lời A thân X đang bay (máy chủ chậm)
    d.f.ho_ten = 'ab'
    await nextTick()
    vi.advanceTimersByTime(300)                                     // lời B thân Y
    d.f.ho_ten = 'a'                                                 // xóa → thân X lại, bấm In
    await nextTick()
    const ok = d.chuanBiIn()
    expect(g.post.length).toBe(2)                                    // không có POST thứ ba trùng A (ApiClient sẽ từ chối "đang gửi")
    g.post[1]!.c.xong({ html: '<p>AB</p>', ten_file: 'x' })         // B về trước: không phải bản mới nhất → bỏ
    g.post[0]!.c.xong({ html: '<p>A</p>', ten_file: 'x' })          // A về: chính là thân đang hiện → áp
    expect(await ok).toBe(true)
    expect(d.html.value).toBe('<p>A</p>')
    expect(d.loiXem.value).toBe('')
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
    expect(d.duLieu.value.don_id).toBe('')                            // chưa có phiên: không ảnh
  })
})

describe('Nhập đơn — tờ / thửa có trong danh sách phân loại Bước 1 (11/11/2026)', () => {
  it('gõ đủ tờ + thửa → 250 ms sau hỏi một lần; thiếu một ô → không hỏi; dấu theo ô, lượt cũ về muộn bị bỏ', async () => {
    const g = gia()
    const d = await sanSang(g)
    d.f.to = '23'
    await nextTick()
    vi.advanceTimersByTime(300)
    expect(g.tra.length).toBe(0)                                     // mới có tờ
    expect(d.dauThua('23', '')).toBeUndefined()
    d.f.thua = '6'
    await nextTick()
    vi.advanceTimersByTime(200)
    d.f.thua = '67'                                                 // gõ tiếp trong 250 ms: gộp một lời hỏi
    await nextTick()
    vi.advanceTimersByTime(300)
    expect(g.tra.length).toBe(1)
    expect(g.tra[0]!.than).toEqual({ thua: [{ to: '23', thua: '67' }] })
    d.f.thua = '68'                                                 // lượt 2 bay trước khi lượt 1 trả lời
    await nextTick()
    vi.advanceTimersByTime(300)
    expect(g.tra.length).toBe(2)
    g.tra[1]!.c.xong({ co_buoc1: true, loi: '', thua: [kq('23', '68', false)] })
    await vi.advanceTimersByTimeAsync(1)
    g.tra[0]!.c.xong({ co_buoc1: true, loi: '', thua: [kq('23', '67', true, { tdp: 'Cẩm Lý', sheet: 'Đất ở - Có chủ', chu: 'NGUYEN A' })] })
    await vi.advanceTimersByTimeAsync(1)
    expect(d.dauThua('23', '68')?.co).toBe(false)                   // kết quả lượt 1 về sau không đè
    expect(d.dauThua('23', '67')).toBeUndefined()
    expect(d.phanLoai.co_buoc1).toBe(true)
    expect(cauPhanLoai(kq('23', '68', false))).toBe('Không có trong danh sách phân loại (Bước 1) — tờ 23 thửa 68: còn phải xử lý')
    expect(cauPhanLoai(kq('23', '67', true, { tdp: 'Cẩm Lý', sheet: 'Đất ở - Có chủ', chu: 'NGUYEN A' })))
      .toBe('Có trong danh sách phân loại (Bước 1) — Cẩm Lý — Đất ở - Có chủ — chủ: NGUYEN A')
    expect(cauPhanLoai(kq('23', '67', null))).toBe('')
  })

  it('mẫu nhiều thửa: hỏi các dòng đã gõ đủ; " 23 " / "23" là một ô; địa bàn chưa có Bước 1 → co_buoc1 false; xóa ô → quên kết quả', async () => {
    const g = gia()
    const d = await sanSang(g)
    d.f.mau = 'nnN'
    d.f.bang[0]!.to = ' 23 '
    d.f.bang[0]!.thua = '1'
    d.f.bang[1]!.to = '24'                                          // thiếu thửa: không hỏi dòng này
    await nextTick()
    vi.advanceTimersByTime(300)
    expect(g.tra[0]!.than.thua).toEqual([{ to: ' 23 ', thua: '1' }])
    g.tra[0]!.c.xong({ co_buoc1: false, loi: '', thua: [kq(' 23 ', '1', null)] })
    await vi.advanceTimersByTimeAsync(1)
    expect(d.phanLoai.co_buoc1).toBe(false)
    expect(d.dauThua('23', '1')).toEqual(kq(' 23 ', '1', null))     // khóa bỏ khoảng trắng
    d.f.bang[0]!.thua = ''
    await nextTick()
    vi.advanceTimersByTime(300)
    expect(g.tra.length).toBe(1)                                     // không còn ô nào đủ: không hỏi, kết quả cũ bỏ
    expect(d.dauThua('23', '1')).toBeUndefined()
  })

  it('có trong danh sách → tự điền Diện tích + Mục đích; ô đã gõ giữ; mã mặc định của địa bàn bị thay; đổi thửa → điền lại; Đơn mới quên', async () => {
    const g = gia()
    const d = await sanSang(g)
    Object.assign(d.f, { to: '2', thua: '461' })
    await nextTick()
    vi.advanceTimersByTime(300)
    g.tra[0]!.c.xong({ co_buoc1: true, loi: '', thua: [kq('2', '461', true, { dien_tich: '1436,3', loai_dat: 'ont+cln' })] })
    await vi.advanceTimersByTimeAsync(1)
    expect(d.f.dien_tich).toBe('1436,3')
    expect(d.f.loai.dat_o).toEqual(['ONT', 'CLN'])                   // ONT mặc định của địa bàn → thay bằng mã của danh sách
    d.f.dien_tich = '1500'                                           // người sửa tay
    d.f.thua = '462'
    await nextTick()
    vi.advanceTimersByTime(300)
    g.tra[1]!.c.xong({ co_buoc1: true, loi: '', thua: [kq('2', '462', true, { dien_tich: '200', loai_dat: 'LUC' })] })
    await vi.advanceTimersByTimeAsync(1)
    expect(d.f.dien_tich).toBe('1500')                               // ô đã sửa tay giữ
    expect(d.f.loai.dat_o).toEqual(['LUC'])                          // ô vẫn là giá trị máy điền → điền lại theo thửa mới
    d.donMoi()
    d.f.loai.dat_o = []
    Object.assign(d.f, { to: '2', thua: '462' })
    await nextTick()
    vi.advanceTimersByTime(300)
    g.tra[2]!.c.xong({ co_buoc1: true, loi: '', thua: [kq('2', '462', false, { dien_tich: '', loai_dat: '' })] })
    await vi.advanceTimersByTimeAsync(1)
    expect([d.f.dien_tich, d.f.loai.dat_o]).toEqual(['', []])         // không có trong danh sách: không điền gì
    // bảng nhiều thửa: theo từng dòng; dòng đã gõ diện tích giữ
    d.f.mau = 'nnN'
    Object.assign(d.f.bang[0]!, { to: '2', thua: '461' })
    Object.assign(d.f.bang[1]!, { to: '2', thua: '462', dien_tich: '9' })
    await nextTick()
    vi.advanceTimersByTime(300)
    g.tra[3]!.c.xong({ co_buoc1: true, loi: '', thua: [kq('2', '461', true, { dien_tich: '1436,3', loai_dat: 'LUC' }),
      kq('2', '462', true, { dien_tich: '200', loai_dat: 'BHK' })] })
    await vi.advanceTimersByTimeAsync(1)
    expect([d.f.bang[0]!.dien_tich, d.f.bang[0]!.loai_dat, d.f.bang[1]!.dien_tich, d.f.bang[1]!.loai_dat]).toEqual(['1436,3', 'LUC', '9', 'BHK'])
  })

  // 12/11/2026: menu chuột phải ở ô STT của lưới nhiều thửa (thay nút × cuối dòng)
  it('Chèn dòng phía trên / Xóa dòng: dòng chèn điền sẵn địa chỉ thôn; ô máy điền của các dòng phía dưới vẫn điền lại theo thửa mới (ghi nhớ dời theo dòng)', async () => {
    const A = 'Thôn 1, A'
    const g = gia()
    const d = taoDon(g.goi)
    const p = d.napMacDinh(false)
    g.get[0]!.xong(macDinh('t/a', [A], false, A))
    await p
    d.f.mau = 'nnN'
    Object.assign(d.f.bang[0]!, { to: '2', thua: '461' })
    Object.assign(d.f.bang[1]!, { to: '2', thua: '462' })
    await nextTick()
    vi.advanceTimersByTime(300)
    g.tra.at(-1)!.c.xong({ co_buoc1: true, loi: '', thua: [kq('2', '461', true, { dien_tich: '100', loai_dat: 'LUC' }),
      kq('2', '462', true, { dien_tich: '200', loai_dat: 'BHK' })] })
    await vi.advanceTimersByTimeAsync(1)
    expect(d.f.bang.slice(0, 2).map(r => r.dien_tich)).toEqual(['100', '200'])

    expect(d.chenDong(1)).toEqual({ ...dongTrong(), dia_chi: A })
    expect(d.f.bang).toHaveLength(SO_DONG_SAN + 1)
    expect(d.f.bang.slice(0, 3).map(r => r.thua)).toEqual(['461', '', '462'])
    d.f.bang[2]!.thua = '463'                                        // dòng 462 nay là dòng thứ ba: đổi thửa → ô máy điền đổi theo
    await nextTick()
    vi.advanceTimersByTime(300)
    g.tra.at(-1)!.c.xong({ co_buoc1: true, loi: '', thua: [kq('2', '461', true, { dien_tich: '100', loai_dat: 'LUC' }),
      kq('2', '463', true, { dien_tich: '300', loai_dat: 'LUA' })] })
    await vi.advanceTimersByTimeAsync(1)
    expect([d.f.bang[1]!.dien_tich, d.f.bang[2]!.dien_tich, d.f.bang[2]!.loai_dat]).toEqual(['', '300', 'LUA'])

    d.xoaDong(0)
    expect(d.f.bang).toHaveLength(SO_DONG_SAN)
    expect(d.f.bang.slice(0, 2).map(r => r.thua)).toEqual(['', '463'])
    d.f.bang[1]!.thua = '464'
    await nextTick()
    vi.advanceTimersByTime(300)
    g.tra.at(-1)!.c.xong({ co_buoc1: true, loi: '', thua: [kq('2', '464', true, { dien_tich: '400', loai_dat: 'BHK' })] })
    await vi.advanceTimersByTimeAsync(1)
    expect([d.f.bang[1]!.dien_tich, d.f.bang[1]!.loai_dat]).toEqual(['400', 'BHK'])
  })

  it('Chèn dòng khi đang sửa đơn đã lưu: dòng chèn không điền địa chỉ; dòng bị đẩy xuống: Mục đích để trống lúc lưu giữ trống, Diện tích trống nhận diện tích danh sách (20/11/2026)', async () => {
    const g = gia()
    const d = taoDon(g.goi)
    const p = d.napMacDinh(false)
    g.get[0]!.xong(macDinh('t/a', ['Thôn 1, A'], false, 'Thôn 1, A'))
    await p
    const mo = d.moDaLuu('id1')
    g.post[0]!.c.xong({ id: 'id1', ma: 'M-1', thon: 'Thôn 1', mau: 'nnN', luu_luc: '11/11 09:00', phien: phien('p1'),
      form: { mau: 'nnN', ho_ten: 'đã lưu', bang: [{ to: '2', thua: '461' }] } } as never)
    expect(await mo).toBe(true)
    expect(d.chenDong(0)).toEqual(dongTrong())
    expect(d.f.bang.map(r => r.thua)).toEqual(['', '461'])
    await nextTick()
    vi.advanceTimersByTime(300)
    g.tra.at(-1)!.c.xong({ co_buoc1: true, loi: '', thua: [kq('2', '461', true, { dien_tich: '100', loai_dat: 'LUC' })] })
    await vi.advanceTimersByTimeAsync(1)
    expect([d.f.bang[1]!.dien_tich, d.f.bang[1]!.loai_dat]).toEqual(['100', ''])
  })

  it('bảng nhiều thửa: Thời hạn / Nguồn gốc nhận chữ gõ tay ngoài danh sách, gửi nguyên văn (không còn mục Khác + ô gõ tay riêng)', async () => {
    const g = gia()
    const d = await sanSang(g)
    d.f.mau = 'nnN'
    Object.assign(d.f.bang[0]!, { thua: '1', to: '2', thoi_han: ' 70 năm ', nguon_goc: 'Nhận thừa kế' })
    const t = (d.duLieu.value.du_lieu as { cac_thua: Record<string, string>[] }).cac_thua
    expect(t[0]).toEqual({ thua: '1', to: '2', dia_chi: '', dien_tich: '', loai_dat: '', thoi_han: ' 70 năm ', nguon_goc: 'Nhận thừa kế' })
    expect(Object.keys(t[1]!).sort()).toEqual(['dia_chi', 'dien_tich', 'loai_dat', 'nguon_goc', 'thoi_han', 'thua', 'to'])
  })

  it('mã loại đất: mã chọn và chữ gõ tay ghép bằng dấu +; địa chỉ / thời hạn gõ tay gửi nguyên văn', async () => {
    const d = await sanSang(gia())
    d.f.loai.dat_o = ['ONT', ' Đất vườn ', '']
    Object.assign(d.f, { dia_chi: 'Số 5, phố Mới', thoi_han: '20 năm' })
    const t = d.duLieu.value.du_lieu as Record<string, string>
    expect([t.loai_dat, t.dia_chi, t.thoi_han]).toEqual(['ONT+Đất vườn', 'Số 5, phố Mới', '20 năm'])
  })

  it('doiFormCu: đơn lưu bằng bản có mục "Khác — gõ tay…" → ô nhận chữ của ô gõ tay kèm; form bản mới giữ nguyên', () => {
    const cu = { dia_chi: KHAC_CU, dia_chi_go: ' Số 1 ', dia_chi_thua: 'Thôn A', thoi_han: KHAC_CU, nguon_goc: 'Nhà nước giao',
      loai: { dat_o: ['ONT', KHAC_CU], nn1: [KHAC_CU], nnN: [] }, loaiGo: { dat_o: 'đất vườn', nn1: '' },
      bang: [{ thua: '1', thoi_han: KHAC_CU, thoi_han_go: '70 năm', nguon_goc: KHAC_CU }] }
    const moi = doiFormCu(cu)
    expect([moi.dia_chi, moi.dia_chi_thua, moi.thoi_han, moi.nguon_goc]).toEqual(['Số 1', 'Thôn A', '', 'Nhà nước giao'])
    expect(moi.loai).toEqual({ dat_o: ['ONT', 'đất vườn'], nn1: [], nnN: [] })
    expect((moi.bang as Record<string, string>[])[0]).toMatchObject({ thua: '1', thoi_han: '70 năm', nguon_goc: '' })
    expect(cu.dia_chi).toBe(KHAC_CU)                                 // không sửa đối số
    const banMoi = { dia_chi: 'Số 2', loai: { dat_o: ['ONT'] }, bang: [{ thua: '3', thoi_han: 'Lâu dài' }] }
    expect(doiFormCu(banMoi)).toEqual(banMoi)
  })
})

describe('Nhập đơn — ô chọn năm của Sử dụng từ thời điểm (12/11/2026)', () => {
  it('dsNam: từ năm của ngày máy chủ lùi về 1900, mới nhất trên cùng', () => {
    const ds = dsNam('2026-11-12')
    expect(ds.slice(0, 3)).toEqual(['2026', '2025', '2024'])
    expect(ds.at(-1)).toBe('1900')
    expect(ds).toHaveLength(127)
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
    expect(d.baoDoi.value).toBe(chu(CAU_DOI_DIA_BAN))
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

describe('Nhập đơn — địa chỉ tự điền theo thôn đang chọn ở thanh bên (11/11/2026)', () => {
  const A = 'Thôn 1, A'
  const B = 'Thôn 2, A'
  /** Lần nạp mặc định thứ i (0 = mở trang, sau đó = đổi thôn / địa bàn ở thanh bên). */
  async function nap(g: ReturnType<typeof gia>, d: ReturnType<typeof taoDon>, i: number, md: MacDinh) {
    const p = d.napMacDinh(i > 0)
    g.get[i]!.xong(md)
    await p
  }

  it('mở trang khi đã chọn thôn → điền hai ô địa chỉ và ô Địa chỉ của mọi dòng bảng; cả xã → để trống', async () => {
    const g = gia()
    const d = taoDon(g.goi)
    await nap(g, d, 0, macDinh('t/a', [A, B], false, A))
    expect([d.f.dia_chi, d.f.dia_chi_thua, d.diaChiMacDinh.value]).toEqual([A, A, A])
    expect(d.f.bang).toHaveLength(SO_DONG_SAN)                       // mở sẵn 10 dòng (11/11/2026 — trước là 2)
    expect(d.f.bang.every(r => r.dia_chi === A)).toBe(true)         // cột Địa chỉ điền sẵn mọi dòng ("sao cột địa chỉ vẫn chưa tự fill");
                                                                     // dòng chỉ có địa chỉ máy chủ coi là chưa nhập (cac_thua)
    expect(d.themDong().dia_chi).toBe(A)                             // dòng thêm sau (＋ Thêm dòng, Enter ở dòng cuối) cũng vậy
    expect(d.f.bang).toHaveLength(SO_DONG_SAN + 1)
    const d2 = await sanSang(gia())                                  // cả xã: dia_chi_mac_dinh ''
    expect([d2.f.dia_chi, d2.f.dia_chi_thua, d2.diaChiMacDinh.value]).toEqual(['', '', ''])
    expect(d2.f.bang.every(r => r.dia_chi === '')).toBe(true)
    expect(d2.themDong().dia_chi).toBe('')
  })

  it('＋ Thêm dòng với ô số dòng (12/11/2026): thêm N dòng một lần, dòng nào cũng điền sẵn địa chỉ; số lạ → 1, quá lớn → kẹp', async () => {
    const g = gia()
    const d = taoDon(g.goi)
    await nap(g, d, 0, macDinh('t/a', [A, B], false, A))
    expect(d.themDong(5).dia_chi).toBe(A)
    expect(d.f.bang).toHaveLength(SO_DONG_SAN + 5)
    expect(d.f.bang.slice(SO_DONG_SAN).every(r => r.dia_chi === A && r.thua === '')).toBe(true)
    d.themDong(0)                                                    // ô số bị gõ 0 → vẫn thêm một dòng
    expect(d.f.bang).toHaveLength(SO_DONG_SAN + 6)
    expect([soDongThem(''), soDongThem('abc'), soDongThem(-3), soDongThem(null), soDongThem('7'), soDongThem(2.9)]).toEqual([1, 1, 1, 1, 7, 2])
    expect(soDongThem(99999)).toBe(SO_DONG_THEM_MAX)
  })

  it('đổi thôn: ô máy điền đổi theo, ô người đã chọn / gõ tay giữ; sang cả xã giữ nguyên; A → cả xã → B vẫn đổi ô máy điền', async () => {
    const g = gia()
    const d = taoDon(g.goi)
    await nap(g, d, 0, macDinh('t/a', [A, B], false, A))
    d.f.dia_chi_thua = 'Xóm Ngoài'                                   // người gõ tay thẳng vào ô
    await nap(g, d, 1, macDinh('t/a', [A, B], false, B))
    expect([d.f.dia_chi, d.f.dia_chi_thua]).toEqual([B, 'Xóm Ngoài'])
    await nap(g, d, 2, macDinh('t/a', [A, B]))                       // (cả xã): không xóa ô đã điền
    expect(d.f.dia_chi).toBe(B)
    await nap(g, d, 3, macDinh('t/a', [A, B], false, A))
    expect(d.f.dia_chi).toBe(A)
    d.f.dia_chi = 'Thôn 9, nơi khác'                                 // người gõ / chọn khác
    await nap(g, d, 4, macDinh('t/a', [A, B], false, B))
    expect([d.f.dia_chi, d.f.dia_chi_thua]).toEqual(['Thôn 9, nơi khác', 'Xóm Ngoài'])
    expect(d.baoDoi.value).toBe('')                                  // đổi thôn không phải đổi địa bàn: không hộp vàng
  })

  it('đổi địa bàn: ô theo thôn cũ bị xóa rồi nhận địa chỉ thôn đang chọn của địa bàn mới; địa bàn mới đang cả xã → trống', async () => {
    const g = gia()
    const d = taoDon(g.goi)
    await nap(g, d, 0, macDinh('t/a', [A, B], false, A))
    await nap(g, d, 1, macDinh('t/b', ['Thôn 9, B'], false, 'Thôn 9, B'))
    expect([d.f.dia_chi, d.f.dia_chi_thua, d.baoDoi.value]).toEqual(['Thôn 9, B', 'Thôn 9, B', chu(CAU_DOI_DIA_BAN)])
    await nap(g, d, 2, macDinh('t/c', ['Thôn C, C']))
    expect([d.f.dia_chi, d.f.dia_chi_thua]).toEqual(['', ''])
  })

  it('Đơn mới: ô địa chỉ đang có giữ nguyên, ô trống nhận lại địa chỉ thôn đang chọn', async () => {
    const g = gia()
    const d = taoDon(g.goi)
    await nap(g, d, 0, macDinh('t/a', [A, B], false, A))
    Object.assign(d.f, { ho_ten: 'x', dia_chi: B, dia_chi_thua: '' })
    d.donMoi()
    expect([d.f.ho_ten, d.f.dia_chi, d.f.dia_chi_thua]).toEqual(['', B, A])
  })

  it('đang sửa đơn đã lưu: đổi thôn không tự điền ô địa chỉ trống của đơn; Thôi sửa (Đơn mới) → điền lại', async () => {
    const g = gia()
    const d = taoDon(g.goi)
    await nap(g, d, 0, macDinh('t/a', [A, B], false, A))
    const p = d.moDaLuu('id1')
    g.post[0]!.c.xong({ id: 'id1', ma: 'M-1', thon: 'Thôn 1', mau: 'dat_o', luu_luc: '11/11 09:00', phien: phien('p1'),
      form: { ho_ten: 'đã lưu', dia_chi: '', dia_chi_thua: '' } } as never)
    expect(await p).toBe(true)
    await nap(g, d, 1, macDinh('t/a', [A, B], false, B))
    expect([d.f.ho_ten, d.f.dia_chi, d.f.dia_chi_thua]).toEqual(['đã lưu', '', ''])
    d.donMoi()
    expect([d.f.dia_chi, d.f.dia_chi_thua]).toEqual([B, B])
  })

  it('dienDiaChiDong: dòng bảng đã xóa địa chỉ → địa chỉ thôn (đúng chuỗi của dia_chi_thon); dòng đã chọn khác giữ; đổi thôn đổi dòng máy điền; cả xã → không điền', async () => {
    const g = gia()
    const d = taoDon(g.goi)
    await nap(g, d, 0, macDinh('t/a', [A, B], false, A))
    const [r0, r1] = d.f.bang as [typeof d.f.bang[number], typeof d.f.bang[number]]
    expect([r0.dia_chi, r1.dia_chi]).toEqual([A, A])                 // điền sẵn lúc mở trang
    r0.dia_chi = ''                                                  // người dùng xóa ô, rồi gõ Thửa / Tờ → điền lại
    r1.dia_chi = 'Thôn 3, A'
    expect([d.dienDiaChiDong(r0), d.dienDiaChiDong(r1)]).toEqual([true, false])
    expect([r0.dia_chi, r1.dia_chi]).toEqual([A, 'Thôn 3, A'])
    expect(d.md.value!.dia_chi_thon).toContain(r0.dia_chi)
    await nap(g, d, 1, macDinh('t/a', [A, B], false, B))
    expect(d.f.bang.slice(0, 3).map(r => r.dia_chi)).toEqual([B, 'Thôn 3, A', B])
    const d2 = await sanSang(gia())
    expect(d2.dienDiaChiDong(d2.f.bang[0]!)).toBe(false)
    expect(d2.f.bang[0]!.dia_chi).toBe('')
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
    expect(bao).toEqual([chu(CAU_DIEN_QR)])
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

  it('máy chủ không nhận ảnh điện thoại (dien_thoai false): không mở phiên, không hỏi', async () => {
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
