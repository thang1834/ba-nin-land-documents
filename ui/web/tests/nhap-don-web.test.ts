// Trang Nhập đơn trên bản web (GĐ9-3 — components/nhap_don/don-tt.ts: goiWeb, dungDon, taiGiay, napAnhDon): giấy, tra thửa Bước 1,
// phiên đơn và ảnh đi máy chủ trung tâm (/api/v1/dia-ban/{id}/nhap-don/*) thay máy chủ giao diện trên máy; tuyến chỉ có trong app →
// CHI_TRONG_APP. Dữ liệu giả.
import { effectScope, type EffectScope } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { LoiApi } from '../src/api/client'
import { CHI_TRONG_APP } from '../src/api/la-web'
import { _datMoiTruong } from '../src/api/trung-tam'
import { datPhienWeb } from '../src/api/web'
import {
  dongDonKhiRoi, HOI_DAY_MS, HOI_DAY_TRONG_MS, HOI_THUA_MS, type MacDinh, nhipHoiPhien, type PhienDon, quenDonNho, taoDon,
} from '../src/components/nhap_don/don'
import {
  boSungCccdTt, CAU_BO_SUNG_CHUA_THE, CAU_KY_BU_CHUA_KY, CAU_KY_BU_KHONG_FORM, cauBamDon, cauChuaGhiPhien, cauDaCo, cauInNgay, type DaCoTt,
  dungDon, duongInNgay, ghiVaoHoSoTt,
  goiWeb, kiemTuDungDon, kyBuDonTt, luaChonNguoiLam, luuVaoHoSoTt, MOI_NGUOI, thamNguoiLam, thieuTuLoi,
  napAnhDon, suaDuocDon, thanLuuDon, thonChonSan,
} from '../src/components/nhap_don/don-tt'

interface Goi { duong: string; method: string; than: unknown; auth: string }

function datBase(href: string | null) {
  document.head.querySelectorAll('base').forEach(b => b.remove())
  if (href) {
    const b = document.createElement('base')
    b.href = href
    document.head.prepend(b)
  }
}
function json(than: unknown, status = 200) {
  return new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
}
function datFetch(tra: (duong: string) => Response) {
  const goi: Goi[] = []
  _datMoiTruong(async (url, init) => {
    const u = new URL(String(url))
    const b = init?.body
    const g: Goi = { duong: u.pathname + u.search, method: init?.method ?? 'GET', than: typeof b === 'string' ? JSON.parse(b) : undefined,
      auth: String((init?.headers as Record<string, string>)?.Authorization ?? '') }
    goi.push(g)
    return tra(g.duong)
  }, null)
  return goi
}

/** taoDon trong một phạm vi riêng, dọn sau mỗi ca: watch + hẹn giờ xem trước / tra thửa của đơn tạo ở ca trước không gửi lời gọi trễ vào
 *  máy chủ giả của ca sau (fetch giả là của cả tiến trình) — trước 17/11/2026 các ca so danh sách lời gọi đỏ ngẫu nhiên khi máy bận. */
const phamVi: EffectScope[] = []
function taoDonThu(...a: Parameters<typeof taoDon>): ReturnType<typeof taoDon> {
  const s = effectScope()
  phamVi.push(s)
  return s.run(() => taoDon(...a))!
}

describe('Nhập đơn trên bản web', () => {
  beforeEach(() => {
    datBase('/lam-viec/')
    datPhienWeb('phien-web', 'a@gmail.com')
  })
  afterEach(() => {
    for (const s of phamVi.splice(0)) s.stop()
    datPhienWeb(null)
    datBase(null)
    vi.restoreAllMocks()
  })

  it('mặc định kèm thôn đang chọn và xem trước gọi máy chủ trung tâm, kèm chuỗi phiên của thẻ', async () => {
    const goi = datFetch(d => (d.includes('mac-dinh') ? json({ dia_ban: 'tinh/xa' }) : json({ html: '<p>đơn</p>', ten_file: 'Don.docx' })))
    const g = goiWeb(() => 7, () => 'Thôn Một')
    expect(await g.get('/api/nhap-don/mac-dinh')).toEqual({ dia_ban: 'tinh/xa' })
    expect(await g.post('/api/nhap-don/xem-truoc', { mau: 'dat_o' })).toEqual({ html: '<p>đơn</p>', ten_file: 'Don.docx' })
    expect(goi.map(x => `${x.method} ${x.duong.split('?')[0]}`)).toEqual([
      'GET /api/v1/dia-ban/7/nhap-don/mac-dinh', 'POST /api/v1/dia-ban/7/nhap-don/xem-truoc',
    ])
    expect(new URLSearchParams(goi[0]!.duong.split('?')[1]).get('thon')).toBe('Thôn Một')
    expect(goi[1]!.than).toEqual({ mau: 'dat_o' })
    expect(goi.every(x => x.auth === 'Bearer phien-web')).toBe(true)
  })

  it('tra thửa Bước 1, phiên đơn (mở / hỏi) đi máy chủ trung tâm; tuyến chỉ có trong app → CHI_TRONG_APP; chưa có địa bàn → lỗi', async () => {
    const goi = datFetch(d => (d.includes('/thua') ? json({ co_buoc1: true, loi: '', thua: [] }) : json({ id: '12', rev: 1 })))
    const g = goiWeb(() => 7, () => 'Một')
    expect(await g.post('/api/nhap-don/thua', { thua: [{ to: '1', thua: '2' }] })).toEqual({ co_buoc1: true, loi: '', thua: [] })
    expect(await g.post('/api/nhap-don/dien-thoai/phien', { id: '' })).toEqual({ id: '12', rev: 1 })
    expect(await g.get('/api/nhap-don/dien-thoai/phien', { id: '12' })).toEqual({ id: '12', rev: 1 })
    expect(goi.map(x => `${x.method} ${x.duong}`)).toEqual(['POST /api/v1/dia-ban/7/nhap-don/thua', 'POST /api/v1/dia-ban/7/nhap-don/phien',
      'GET /api/v1/dia-ban/7/nhap-don/phien?id=12'])
    await expect(g.post('/api/nhap-don/da-luu/xoa', { id: 'x' })).rejects.toMatchObject({ ma: 'chi_trong_app', loi: CHI_TRONG_APP })
    await expect(g.get('/api/nhap-don/da-luu')).rejects.toBeInstanceOf(LoiApi)
    await expect(goiWeb(() => null, () => '').get('/api/nhap-don/mac-dinh')).rejects.toMatchObject({ ma: 'chua_dia_ban' })
    expect(goi).toHaveLength(3)
  })

  // ---- 17/11/2026: sửa đơn đã lưu trên máy chủ
  const MD: MacDinh = { dia_ban: 't/x', mau: [{ ma: 'dat_o', nhan: 'Đất ở' }], hom_nay: '2026-11-17', dia_chi_thon: [], dia_chi_mac_dinh: '',
    loai_dat: { dat_o: [], nn1: [], nnN: [] }, loai_dat_mac_dinh: { dat_o: '', nn1: '', nnN: '' }, thoi_han: [], nguon_goc: [],
    giay_to_mac_dinh: ['CCCD', '', ''], dien_thoai: false, goi_y_to: '' }
  const phien = (id: string, rev = 0, anh: PhienDon['anh'] = {}): PhienDon =>
    ({ id, rev, anh, cccd: { so: '', ho_ten: '', nguon: '' }, dang_mo: true, du: false, co_cccd: false, chua_doc: false })
  const PHIEN_SUA: PhienDon = { ...phien('77', 1, { chu_ky: { cat: false }, truoc: { cat: true } }), cccd: { so: '001', ho_ten: 'Người Đã Lưu', nguon: 'da_luu' } }
  /** Máy chủ trung tâm giả cho don.ts qua goiWeb: phiên mới đánh số tăng dần từ 31, hỏi phiên 77 → phiên của đơn đang sửa; mo-da-luu
   *  trả theo `mo`. */
  function mayChuGia(mo: () => Response) {
    let so = 30
    return datFetch(d => (d.includes('mac-dinh') ? json(MD) : d.endsWith('/mo-da-luu') ? mo()
      : d.endsWith('/nhap-don/phien') ? json(phien(String(++so), 1)) : d.endsWith('/nhap-don/phien?id=77') ? json(PHIEN_SUA)
        : d.includes('/nhap-don/phien?') ? json(phien(new URLSearchParams(d.split('?')[1]).get('id')!))
          : d.endsWith('/thua') ? json({ co_buoc1: false, loi: '', thua: [] }) : json({ html: '<p>x</p>', ten_file: 'a.docx' })))
  }

  it('bấm một đơn đã lưu: nạp ô nhập + phiên có ảnh đã lưu từ máy chủ, giữ ma_khach + phien_ban; Thôi sửa / Đơn mới → phiên mới, không dính ảnh đơn cũ', async () => {
    quenDonNho()
    const goi = mayChuGia(() => json({ id: '9', ma: 'CHUACOGIAY_1_23_67', thon: 'Một', mau: 'dat_o', form: { mau: 'dat_o', ho_ten: 'Người Đã Lưu', thua: '67', to: '23', thoi_han: 'Lâu dài', nguon_goc: 'Nhà nước giao đất' },
      luu_luc: '2026-11-16 09:30', co_chu_ky: true, ngay_don: '16/11/2026', ma_khach: 'web-41', phien_ban: 3, phien: PHIEN_SUA }))
    const bao = vi.fn()
    const t = taoDonThu(goiWeb(() => 7, () => ''), { luonPhien: () => true, baoDien: bao, kho: null })
    await t.napMacDinh(false)
    await vi.waitFor(() => expect(t.don.id).toBe('31'))                        // bản web: phiên = đơn đang mở trên máy chủ
    expect([t.don.rev, t.daGo()]).toEqual([1, false])                          // rev của đơn đang mở bắt đầu từ 1: form trống vẫn là chưa gõ (không hỏi lại)
    expect(await t.moDaLuu('9')).toBe(true)
    expect(goi.at(-1)).toMatchObject({ method: 'POST', duong: '/api/v1/dia-ban/7/nhap-don/mo-da-luu', than: { id: '9' } })
    expect(t.sua.value).toEqual({ id: '9', ma: 'CHUACOGIAY_1_23_67', thon: 'Một', luu_luc: '2026-11-16 09:30', co_chu_ky: true, ngay_don: '16/11/2026',
      ma_khach: 'web-41', phien_ban: 3 })
    expect([t.f.ho_ten, t.f.thua, t.f.to]).toEqual(['Người Đã Lưu', '67', '23'])
    expect(t.don.id).toBe('77')
    expect(t.duLieu.value.don_id).toBe('77')                                   // bản xem trước lấy chữ ký + CCCD của phiên vừa nạp
    await t.hoiPhien()                                                         // họ tên của phiên là bản đã lưu: không điền đè, không tính là đã đổi
    expect(t.daGo()).toBe(false)
    t.f.ho_ten = 'Người Đã Sửa'
    await t.hoiPhien()
    expect(t.f.ho_ten).toBe('Người Đã Sửa')
    expect(bao).not.toHaveBeenCalled()
    expect(t.daGo()).toBe(true)
    t.donMoi()                                                                 // Thôi sửa / Đơn mới
    await vi.waitFor(() => expect(t.don.id).toBe('32'))                        // phiên mới — trước 17/11/2026 bản web giữ phiên cũ kèm ảnh
    expect(t.sua.value).toBeNull()
    expect(t.don.tt?.anh).toEqual({})
    expect(t.f.ho_ten).toBe('')
    // đang sửa mà rời trang rồi quay lại (form trống): KHÔNG gắn lại phiên của đơn đã lưu
    expect(await t.moDaLuu('9')).toBe(true)
    await t.hoiPhien()
    const t2 = taoDonThu(goiWeb(() => 7, () => ''), { luonPhien: () => true, kho: null })
    await t2.napMacDinh(false)
    await vi.waitFor(() => expect(t2.don.id).toBe('33'))
    expect(t2.sua.value).toBeNull()
  })

  it('đơn điện thoại gửi: ô nhập máy chủ đổi từ bản ghi app vào form (nhiều thửa), sua giữ tu_dien_thoai + câu báo của dải', async () => {
    quenDonNho()
    const canhBao = ['Đơn điện thoại gửi: Lưu thay đổi dựng lại …', 'Giấy tờ nộp kèm: trang chỉ có ba dòng — chưa đưa vào form: "Sổ hộ khẩu".']
    const o = { mau: 'nnN', ho_ten: 'Trần Thị Thử', nam_sinh: '', cccd: '001', dia_chi: 'Thôn Một', dien_thoai: '0912', email: '', thua: '', to: '',
      dien_tich: '', dt_chung: '', dia_chi_thua: '', loai: { dat_o: [], nn1: [], nnN: [] }, thoi_diem: '', thoi_diem_ngay: '', thoi_diem_kieu: 'Chỉ năm',
      thoi_han: '', nguon_goc: '', gt: ['CCCD', 'Giấy A', ''], tb: { so: '', ngay: '', xac_nhan: '', noi_nhan: '' },
      bang: [{ thua: '67', to: '23', dia_chi: 'Thôn Một', dien_tich: '300', loai_dat: 'LUC', thoi_han: 'Lâu dài', nguon_goc: 'X' }] }
    mayChuGia(() => json({ id: '9', ma: 'CHUACOGIAY_1_23_67', thon: 'Một', mau: 'nnN', form: o, luu_luc: '2026-11-16 09:30', co_chu_ky: false,
      ngay_don: '15/11/2026', ma_khach: 'A1B2', phien_ban: 1, tu_dien_thoai: true, canh_bao: canhBao, phien: PHIEN_SUA }))
    const t = taoDonThu(goiWeb(() => 7, () => ''), { luonPhien: () => true, kho: null })
    await t.napMacDinh(false)
    await vi.waitFor(() => expect(t.don.id).toBe('31'))
    expect(await t.moDaLuu('9')).toBe(true)
    expect(t.sua.value).toMatchObject({ ma_khach: 'A1B2', phien_ban: 1, co_chu_ky: false, ngay_don: '15/11/2026', tu_dien_thoai: true, canh_bao: canhBao })
    expect([t.f.mau, t.f.ho_ten, t.f.gt, t.f.bang]).toEqual(['nnN', 'Trần Thị Thử', ['CCCD', 'Giấy A', ''], o.bang])
    expect(t.duLieu.value.du_lieu).toMatchObject({ ho_ten: 'Trần Thị Thử', cac_thua: o.bang })
    expect(t.daGo()).toBe(false)
  })

  it('máy chủ từ chối nạp (đơn đã chuyển vào OCR…) → ném câu của máy chủ, form và phiên giữ nguyên', async () => {
    quenDonNho()
    mayChuGia(() => json({ loi: 'Đơn này đã chuyển vào OCR — không sửa ở đây được nữa (vẫn mở được PDF đơn để xem).', ma: 'da_chuyen' }, 409))
    const t = taoDonThu(goiWeb(() => 7, () => ''), { luonPhien: () => true, kho: null })
    await t.napMacDinh(false)
    await vi.waitFor(() => expect(t.don.id).toBe('31'))
    t.f.ho_ten = 'đang gõ'
    await expect(t.moDaLuu('9')).rejects.toMatchObject({ status: 409, ma: 'da_chuyen', loi: expect.stringContaining('đã chuyển vào OCR') })
    expect([t.f.ho_ten, t.don.id, t.sua.value]).toEqual(['đang gõ', '31', null])
  })

  it('thân Lưu lên máy chủ: đơn mới → ma_khach mới theo phiên; đang sửa đơn đã lưu → đúng ma_khach + phien_ban của đơn đó', () => {
    const d0 = { ma: 'CHUACOGIAY_1_23_67', thon: 'Một', thon_ds: ['Một'], mau: 'dat_o', ho_ten: 'A', so_thua: 1, canh_bao: [],
      tep: { don: 'x', cccd: null, chu_ky: null, truoc: null, sau: null } }
    const d = { ...d0, ngay: '2026-11-17' }
    const than = { mau: 'dat_o', du_lieu: { ho_ten: 'A' }, don_id: '77', don_rev: 2 }
    const moi = thanLuuDon(d, than, { ho_ten: 'A' }, { don: 'f'.repeat(64) }, null, true)
    expect(moi).toEqual({ ma_khach: 'web-77', don_id: '77', ma: 'CHUACOGIAY_1_23_67', thon: 'Một', ho_ten: 'A', mau: 'dat_o', so_thua: 1, nguon: 'may_tinh',
      form: { than: { mau: 'dat_o', du_lieu: { ho_ten: 'A' } }, o_nhap: { ho_ten: 'A' }, ngay_don: '2026-11-17' }, tep: { don: 'f'.repeat(64) } })
    expect('phien_ban' in moi).toBe(false)
    const sua = thanLuuDon(d, than, { ho_ten: 'A' }, {}, { ma_khach: 'web-41', phien_ban: 3 }, true)
    expect([sua.ma_khach, sua.phien_ban]).toEqual(['web-41', 3])               // cập nhật đúng đơn, máy chủ so phiên bản đã đọc
    // đơn đã lưu trên máy (không có ma_khach) đang mở mà lưu lên máy chủ: là đơn mới; máy chủ giao diện trên máy không trả ngày
    const may = thanLuuDon(d0, { ...than, don_id: 'abc' }, {}, {}, {}, false)
    expect(may.ma_khach).toBe('may-abc')
    expect('phien_ban' in may || 'ngay_don' in may.form || 'don_id' in may).toBe(false)      // don_id: chỉ bản web (giữ kết quả đọc thẻ kèm đơn)
  })

  it('đơn nào bấm thì sửa: bản web, chưa hủy (cả đơn điện thoại gửi — lượt ba; cả đơn đã chuyển vào OCR — 18/11/2026); trong app bấm mở PDF', () => {
    const don = (trang_thai: string, nguon: string, pdf: string | null = 'x') => ({ trang_thai, nguon, tep: { don: pdf, cccd: null } })
    expect([suaDuocDon(don('da_luu', 'may_tinh'), true), suaDuocDon(don('da_luu', 'dien_thoai'), true)]).toEqual([true, true])
    expect([suaDuocDon(don('da_luu', 'may_tinh'), false), suaDuocDon(don('da_chuyen', 'may_tinh'), true), suaDuocDon(don('da_chuyen', 'dien_thoai'), true)])
      .toEqual([false, true, true])
    expect(cauBamDon(don('da_luu', 'may_tinh'), true)).toBe('Bấm để nạp vào form và sửa; chuột phải: xem PDF đơn, CCCD, xuất Word / PDF, Ghép chữ ký, Hủy đơn')
    expect(suaDuocDon(don('huy', 'may_tinh'), true)).toBe(false)
    expect(cauBamDon(don('da_chuyen', 'may_tinh'), true)).toBe('Bấm để nạp vào form và sửa; chuột phải: xem PDF đơn, CCCD, xuất Word / PDF, Ghép chữ ký, Hủy đơn')
    expect(cauBamDon(don('da_luu', 'dien_thoai', null), true)).toBe('Đơn điện thoại gửi. Bấm để nạp vào form và sửa; chuột phải: xem PDF đơn, CCCD, xuất Word / PDF, Ghép chữ ký, Hủy đơn')
    expect(cauBamDon(don('da_luu', 'may_tinh'), false)).toBe('Bấm để xem PDF đơn; chuột phải: CCCD, xuất Word / PDF, Ghép chữ ký, Hủy đơn')   // trong app: như trước
  })

  it('nạp ảnh (chọn file / Ký trên màn hình) → đơn đang mở trên máy chủ trung tâm, multipart giữ nguyên', async () => {
    const goi = datFetch(() => json({ id: '12', rev: 2, anh: { chu_ky: { cat: false } } }))
    const form = new FormData()
    form.append('don_id', '12')
    form.append('loai', 'chu_ky')
    form.append('tep', new Blob(['png']), 'chu_ky.png')
    expect((await napAnhDon(7, form)).rev).toBe(2)
    expect(goi.map(x => `${x.method} ${x.duong}`)).toEqual(['POST /api/v1/dia-ban/7/nhap-don/anh'])
    await expect(napAnhDon(null, form)).rejects.toMatchObject({ ma: 'chua_dia_ban' })
  })

  it('dựng đơn để lưu đi máy chủ trung tâm', async () => {
    const goi = datFetch(() => json({ ma: 'CHUACOGIAY_1_2_3', thon: 'Một', thon_ds: ['Một'], mau: 'dat_o', ho_ten: 'A', so_thua: 1, canh_bao: [], tep: {} }))
    expect((await dungDon(7, { mau: 'dat_o', chi_kiem: true })).ma).toBe('CHUACOGIAY_1_2_3')
    expect(goi.map(x => `${x.method} ${x.duong}`)).toEqual(['POST /api/v1/dia-ban/7/nhap-don/dung-don'])
    expect(goi[0]!.than).toEqual({ mau: 'dat_o', chi_kiem: true })
  })

  // ---- 17/11/2026 (lượt hai): ký bù + bổ sung CCCD cho đơn đã lưu trên máy chủ ngay tại máy tính
  const DUNG = { ma: 'CHUACOGIAY_1_23_67', thon: 'Một', thon_ds: ['Một'], mau: 'dat_o', ho_ten: 'A', so_thua: 1, canh_bao: [] }
  const MOT = { ma: 'CHUACOGIAY_1_23_67', ho_ten: 'Nguyễn Văn A', thon: 'Một', phien_ban: 4, ngay_luu: '2026-11-10',
    form: { than: { mau: 'dat_o', du_lieu: { ho_ten: 'Nguyễn Văn A' } }, ngay_don: '2026-11-12' } }

  it('Ký bù tại máy tính: dựng lại bằng dữ liệu đã lưu + chữ ký của phiên đơn, giữ ngày in trên đơn, rồi /ky-bu với phien_ban vừa đọc', async () => {
    const goi = datFetch(d => (d === '/api/v1/don/41' ? json(MOT)
      : d.endsWith('dung-don') ? json({ ...DUNG, tep: { don: btoa('%PDF don'), cccd: null, chu_ky: btoa('png ky'), truoc: null, sau: null } })
        : d.endsWith('tep/thieu') ? json({ thieu: [] }) : json({ id: 41 })))
    expect(await kyBuDonTt(7, '41', { don_id: '33' })).toEqual({ ma: 'CHUACOGIAY_1_23_67', ho_ten: 'Nguyễn Văn A', ngay: '2026-11-12' })
    expect(goi.map(x => `${x.method} ${x.duong}`)).toEqual(['GET /api/v1/don/41', 'POST /api/v1/dia-ban/7/nhap-don/dung-don',
      'POST /api/v1/dia-ban/7/tep/thieu', 'POST /api/v1/don/41/ky-bu'])
    // thân dựng = thân ĐÃ LƯU (không phải ô đang sửa), phiên đơn giữ chữ ký, thôn + ngày của đơn
    expect(goi[1]!.than).toEqual({ mau: 'dat_o', du_lieu: { ho_ten: 'Nguyễn Văn A' }, don_id: '33', thon: 'Một', ngay: '2026-11-12' })
    expect(goi[3]!.than).toMatchObject({ phien_ban: 4, chu_ky: expect.stringMatching(/^[0-9a-f]{64}$/), don: expect.stringMatching(/^[0-9a-f]{64}$/) })
  })

  it('Ký bù: chữ ký điện thoại gửi chờ ghép đi kèm thân; đơn cũ không có ngay_don → ngày lưu; thiếu form / chưa có chữ ký → câu, không gọi /ky-bu', async () => {
    const mot = { ...MOT, form: { than: MOT.form.than } }
    let goi = datFetch(d => (d === '/api/v1/don/41' ? json(mot)
      : d.endsWith('dung-don') ? json({ ...DUNG, tep: { don: btoa('%PDF'), cccd: null, chu_ky: btoa('ky'), truoc: null, sau: null } })
        : json({ thieu: [] })))
    expect((await kyBuDonTt(7, 41, { chu_ky: 'QUJD' })).ngay).toBe('2026-11-10')
    expect(goi[1]!.than).toMatchObject({ don_id: '', ngay: '2026-11-10', chu_ky: 'QUJD' })
    goi = datFetch(() => json({ ...MOT, form: {} }))
    await expect(kyBuDonTt(7, 41, { don_id: '33' })).rejects.toMatchObject({ ma: 'khong_co_form', loi: CAU_KY_BU_KHONG_FORM })
    expect(goi).toHaveLength(1)
    goi = datFetch(d => (d === '/api/v1/don/41' ? json(MOT) : json({ ...DUNG, tep: { don: btoa('%PDF'), cccd: null, chu_ky: null, truoc: null, sau: null } })))
    await expect(kyBuDonTt(7, 41, { don_id: '33' })).rejects.toMatchObject({ ma: 'chua_ky', loi: CAU_KY_BU_CHUA_KY })
    expect(goi.some(x => x.duong.endsWith('/ky-bu'))).toBe(false)
  })

  it('Bổ sung CCCD: dựng trang CCCD từ ảnh thẻ của phiên ở thôn của đơn đã lưu, tải lên rồi /bo-sung-cccd với phien_ban của đơn đó', async () => {
    const dc: DaCoTt = { id: 41, thon: 'Hai', ho_ten: 'B', ngay: '10/11/2026', co_gt: false, trang_thai: 'da_luu', phien_ban: 2 }
    let goi = datFetch(d => (d.endsWith('dung-don')
      ? json({ ...DUNG, tep: { don: btoa('%PDF don'), cccd: btoa('%PDF gt'), chu_ky: btoa('ky'), truoc: btoa('truoc'), sau: null } })
      : d.endsWith('tep/thieu') ? json({ thieu: [] }) : json({ id: 41 })))
    await boSungCccdTt(7, dc, { mau: 'dat_o', du_lieu: {}, don_id: '33' })
    expect(goi.map(x => `${x.method} ${x.duong}`)).toEqual(['POST /api/v1/dia-ban/7/nhap-don/dung-don', 'POST /api/v1/dia-ban/7/tep/thieu',
      'POST /api/v1/don/41/bo-sung-cccd'])
    expect(goi[0]!.than).toEqual({ mau: 'dat_o', du_lieu: {}, don_id: '33', thon: 'Hai' })
    const than = goi[2]!.than as Record<string, unknown>
    expect(Object.keys(than).sort()).toEqual(['cccd', 'phien_ban', 'truoc'])                  // không gửi đơn / chữ ký: đơn đã lưu giữ nguyên
    expect(than.phien_ban).toBe(2)
    goi = datFetch(() => json({ ...DUNG, tep: { don: btoa('%PDF'), cccd: null, chu_ky: null, truoc: null, sau: null } }))
    await expect(boSungCccdTt(7, dc, {})).rejects.toMatchObject({ ma: 'chua_co_the', loi: CAU_BO_SUNG_CHUA_THE })
    expect(goi).toHaveLength(1)
  })

  it('câu của hộp Lưu khi mã đã có đơn lưu: đủ CCCD / đã chuyển → Lưu bị từ chối; thiếu CCCD → Bổ sung CCCD', () => {
    const dc: DaCoTt = { id: 41, thon: 'Hai', ho_ten: 'Trần B', ngay: '10/11/2026', co_gt: false, trang_thai: 'da_luu', phien_ban: 2 }
    expect(cauDaCo('M1', dc, true)).toBe('Đơn M1 đã lưu ở thôn Hai ngày 10/11/2026 (Trần B) nhưng chưa có CCCD — bấm Bổ sung CCCD để thêm trang CCCD vào đơn đó (đơn và ngày lưu giữ nguyên).')
    expect(cauDaCo('M1', { ...dc, ho_ten: '' }, false)).toBe('Đơn M1 đã lưu ở thôn Hai ngày 10/11/2026 nhưng chưa có CCCD — nạp ảnh thẻ (điện thoại hoặc file) rồi bấm Bổ sung CCCD.')
    expect(cauDaCo('M1', { ...dc, co_gt: true }, false)).toContain('đủ CCCD — Lưu sẽ bị từ chối')
    expect(cauDaCo('M1', { ...dc, co_gt: true, trang_thai: 'da_chuyen' }, false)).toContain('đã chuyển vào OCR — Lưu sẽ bị từ chối')
    // đơn trùng mã là của người khác (máy chủ không trả thôn, họ tên): chỉ báo trùng, không mời sửa / bổ sung
    const khac: DaCoTt = { id: 0, thon: '', ho_ten: '', ngay: '10/11/2026', co_gt: true, trang_thai: 'da_luu', phien_ban: 0, cua_nguoi_khac: true }
    expect(cauDaCo('M1', khac, true)).toBe('Mã M1 đã có đơn do người khác lưu ngày 10/11/2026 — Lưu sẽ bị từ chối, không lưu trùng được; báo quản trị viên.')
    // đơn đã chuyển thiếu CCCD: chỉ cách thêm thẻ bằng Lưu thay đổi (18/11/2026)
    expect(cauDaCo('M1', { ...dc, trang_thai: 'da_chuyen' }, false)).toContain('muốn sửa hay thêm CCCD thì bấm đơn đó ở cột Theo ngày rồi Lưu thay đổi.')
    // không có đơn nhưng mã đã OCR ở phiên (18/11/2026 — như trên máy): Lưu bị từ chối
    const ocr: DaCoTt = { id: 0, thon: '', ho_ten: '', ngay: '', co_gt: true, trang_thai: 'da_ocr', phien_ban: 0, phien_ocr: ['ddk_hai'] }
    expect(cauDaCo('M1', ocr, false)).toBe('Mã M1 đã OCR ở phiên ddk_hai — Lưu sẽ bị từ chối, không lưu thành đơn mới được (hồ sơ chụp trùng hoặc đọc sai mã).')
  })

  it('Lưu vào hồ sơ: dựng đơn ở thôn chọn, tải tệp, lưu đơn rồi ghi thẳng vào phiên ddk_<thôn> với phien_ban + đơn đang mở', async () => {
    const goi = datFetch(d => (d.endsWith('dung-don')
      ? json({ ...DUNG, thon: 'Hai', tep: { don: btoa('%PDF don'), cccd: null, chu_ky: null, truoc: null, sau: null }, ngay: '2026-11-18' })
      : d.endsWith('tep/thieu') ? json({ thieu: [] })
        : d.endsWith('/don') ? json({ id: 41, phien_ban: 1, trang_thai: 'da_luu', ma: DUNG.ma, lech_chu: 2 }, 201)
          : json({ id: 41, phien_ban: 2, trang_thai: 'da_chuyen' })))
    const r = await luuVaoHoSoTt(7, { mau: 'dat_o', du_lieu: {}, don_id: '33' }, 'Hai', { ho_ten: 'A' }, null)
    expect(r).toEqual({ don: { id: 41, phien_ban: 1, trang_thai: 'da_luu', ma: DUNG.ma, lech_chu: 2 }, loiPhien: '' })
    expect(goi.map(x => `${x.method} ${x.duong}`)).toEqual(['POST /api/v1/dia-ban/7/nhap-don/dung-don', 'POST /api/v1/dia-ban/7/tep/thieu',
      'POST /api/v1/dia-ban/7/don', 'POST /api/v1/dia-ban/7/nhap-don/luu-ho-so'])
    expect((goi[0]!.than as Record<string, unknown>).thon).toBe('Hai')
    expect((goi[2]!.than as Record<string, unknown>).ma_khach).toBe('web-33')
    expect(goi[3]!.than).toEqual({ id: '41', phien_ban: 1, don_id: '33' })
  })

  it('Lưu vào hồ sơ: ghi phiên bị từ chối → đơn vẫn đã lưu, câu báo; đơn đã chuyển (sửa không đổi file) → không ghi lại, không báo', async () => {
    let goi = datFetch(() => json({ ma: 'dang_ocr', loi: 'Máy thợ đang chạy OCR đơn ĐKĐĐ của thôn Hai — chờ xong rồi lưu lại.' }, 409))
    const cau = await ghiVaoHoSoTt(7, { id: 41, phien_ban: 1, trang_thai: 'da_luu' }, '33')
    expect(cau).toBe(cauChuaGhiPhien('Máy thợ đang chạy OCR đơn ĐKĐĐ của thôn Hai — chờ xong rồi lưu lại.'))
    expect(cau).toContain('bấm Chuyển vào OCR ở cột Theo ngày')
    goi = datFetch(() => json({ ma: 'da_chuyen', loi: 'x' }, 409))
    expect(await ghiVaoHoSoTt(7, { id: 41, phien_ban: 1, trang_thai: 'da_luu' }, '')).toBe('')
    goi = datFetch(() => json({}))
    expect(await ghiVaoHoSoTt(7, { id: 41, phien_ban: 3, trang_thai: 'da_chuyen' }, '')).toBe('')
    expect(goi).toHaveLength(0)
  })

  it('hộp Lưu vào hồ sơ trên web: dung-don chi_kiem → nội dung hộp như trên máy; thiếu tờ / thửa → danh sách Chưa lưu được', () => {
    const dc: DaCoTt = { id: 41, thon: 'Hai', ho_ten: 'B', ngay: '10/11/2026', co_gt: false, trang_thai: 'da_luu', phien_ban: 2 }
    expect(kiemTuDungDon({ ...DUNG, thon: 'Hai', thon_ds: ['Một', 'Hai'], da_co: dc }, { chu_ky: { cat: false }, truoc: { cat: true } }, null))
      .toEqual({ ma: DUNG.ma, thon: ['Một', 'Hai'], thon_mac_dinh: 'Hai', thieu: [], canh_bao: [], sua: null,
        anh: { chu_ky: true, truoc: true, sau: false }, da_co: { thon: 'Hai', co_gt: false } })
    expect(kiemTuDungDon({ ...DUNG, da_co: null }, undefined, { id: '9', ma: 'M', thon: 'Một' }).sua).toEqual({ id: '9', ma: 'M', thon: 'Một' })
    expect(thieuTuLoi(new LoiApi(422, 'du_lieu_sai', 'Chưa lưu được: Chưa có tờ bản đồ / số thửa; Địa bàn chưa có danh sách thôn.')))
      .toEqual(['Chưa có tờ bản đồ / số thửa', 'Địa bàn chưa có danh sách thôn'])
    expect(thieuTuLoi(new LoiApi(422, 'du_lieu_sai', 'Thôn "X" không có trong danh sách thôn của địa bàn.'))).toBeNull()
    expect(thieuTuLoi(new Error('x'))).toBeNull()
  })

  it('thôn chọn sẵn ở hộp Lưu: theo địa chỉ thửa đang hiện, cả khi sửa đơn đã lưu ở thôn khác (22/11/2026)', () => {
    const ds = ['An Đức', 'Tam Kiệu', 'Trung Tâm']
    expect(thonChonSan(ds, 'Trung Tâm')).toBe('Trung Tâm')                  // đơn mới
    expect(thonChonSan(ds, 'Trung Tâm', 'Tam Kiệu')).toBe('Trung Tâm')      // sửa đơn: đổi địa chỉ thửa → sang phiên của thôn mới
    expect(thonChonSan(ds, '', 'Tam Kiệu')).toBe('Tam Kiệu')                // địa chỉ gõ tay / trống → giữ thôn đang lưu
    expect(thonChonSan(ds, 'Thôn lạ', 'Tam Kiệu')).toBe('Tam Kiệu')
    expect(thonChonSan(ds, '', 'Thôn đã bỏ')).toBe('An Đức')                // thôn đang lưu không còn trong danh sách
    expect(thonChonSan([], 'Trung Tâm', null)).toBe('')
  })

  it('quản trị viên xem đơn của mọi người: ô Người làm, tham số lọc, đường và câu của In cả ngày', () => {
    expect(luaChonNguoiLam(undefined)).toEqual([{ label: 'Mọi người', value: MOI_NGUOI }])
    expect(luaChonNguoiLam([{ id: 7, ten: 'An', so: 3 }, { id: 9, ten: 'binh', so: 0 }])).toEqual([
      { label: 'Mọi người', value: MOI_NGUOI }, { label: 'An (3)', value: '7' }, { label: 'binh (0)', value: '9' }])
    expect(thamNguoiLam(MOI_NGUOI)).toBeUndefined()
    expect(thamNguoiLam('7')).toBe('7')
    expect(duongInNgay(3, '2026-11-17', MOI_NGUOI)).toBe('/api/v1/dia-ban/3/don/in?ngay=2026-11-17')
    expect(duongInNgay(3, '2026-11-17', '7')).toBe('/api/v1/dia-ban/3/don/in?ngay=2026-11-17&nguoi=7')
    expect(cauInNgay(false, '')).toBe('In cả ngày — một PDF in hai mặt: đơn rồi CCCD từng đơn')
    expect(cauInNgay(true, '')).toContain('đơn của mọi người')
    expect(cauInNgay(true, 'An')).toContain('đơn của An')
  })

  it('nhịp hỏi phiên: dày khi đang chờ ảnh (tiêu điểm, chưa đủ ảnh, vừa có động), còn lại thưa; tab ẩn → thôi hỏi', () => {
    const cho = { an: false, tieuDiem: true, du: false, tuLanDong: 0 }
    expect(nhipHoiPhien(cho)).toBe(HOI_DAY_MS)
    expect(nhipHoiPhien({ ...cho, tuLanDong: HOI_DAY_TRONG_MS - 1 })).toBe(HOI_DAY_MS)
    expect(nhipHoiPhien({ ...cho, tuLanDong: HOI_DAY_TRONG_MS })).toBe(HOI_THUA_MS)        // để yên lâu
    expect(nhipHoiPhien({ ...cho, du: true })).toBe(HOI_THUA_MS)                          // đủ mặt trước + sau + chữ ký
    expect(nhipHoiPhien({ ...cho, tieuDiem: false })).toBe(HOI_THUA_MS)                   // cửa sổ khác đang ở trước
    expect(nhipHoiPhien({ ...cho, an: true })).toBeNull()
    expect(HOI_THUA_MS).toBeGreaterThanOrEqual(15_000)
  })

  it('rời / tải lại trang: đóng đơn đang mở bằng fetch keepalive kèm header Authorization; nháp giữ đơn, bộ nhớ đệm, chưa đăng nhập → không đóng', () => {
    const goi: { url: string; init: RequestInit }[] = []
    const f = (async (url: string, init: RequestInit) => { goi.push({ url, init }); return new Response(null, { status: 200 }) }) as unknown as typeof fetch
    const phien = { may_chu: 'https://may.chu', phien: 'phien-web', ban: '' }
    expect(dongDonKhiRoi({ id: '12', persisted: false, giu: false, phien }, f)).toBe(true)
    expect(goi).toHaveLength(1)
    expect(goi[0]!.url).toBe('https://may.chu/api/v1/don-mo/12/dong')
    expect(goi[0]!.init.method).toBe('POST')
    expect(goi[0]!.init.keepalive).toBe(true)
    const h = goi[0]!.init.headers as Record<string, string>
    expect(h.Authorization).toBe('Bearer phien-web')
    expect(h['Idempotency-Key']).toBeTruthy()
    expect('X-BaNin-Ban' in h).toBe(false)
    dongDonKhiRoi({ id: '13', persisted: false, giu: false, phien: { ...phien, ban: '0.9.0' } }, f)
    expect((goi[1]!.init.headers as Record<string, string>)['X-BaNin-Ban']).toBe('0.9.0')
    expect(dongDonKhiRoi({ id: '12', persisted: false, giu: true, phien }, f)).toBe(false)    // đơn mới đã gõ / có ảnh: F5 mở lại nháp
    expect(dongDonKhiRoi({ id: '12', persisted: true, giu: false, phien }, f)).toBe(false)
    expect(dongDonKhiRoi({ id: '12', persisted: false, giu: false, phien: null }, f)).toBe(false)
    expect(dongDonKhiRoi({ id: '', persisted: false, giu: false, phien }, f)).toBe(false)
    expect(goi).toHaveLength(2)
  })
})
