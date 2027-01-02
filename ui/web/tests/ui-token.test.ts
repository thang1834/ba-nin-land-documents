// Token giao diện đợt 2 (#1049): bo góc / bóng / tầng xếp / màu bản đồ-bảng khai một lần ở
// src/assets/main.css với đúng giá trị đang dùng (token hoá không đổi hình); ban-do.css ngoài phần in
// không còn literal tương ứng. Tương phản chữ phụ / chữ bản đồ / đỏ lỗi đạt AA ≥ 4,5 : 1.
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

// Đọc thẳng từ đĩa: Vitest thay nội dung file .css bằng chuỗi rỗng, kể cả khi nhập kèm ?raw
// (cùng cách tests/kha-nang-truy-cap.test.ts đọc main.css).
const doc = (...phan: string[]) => readFileSync(join(__dirname, '..', ...phan), 'utf8')
const mainCss = doc('src', 'assets', 'main.css')
const banDoCss = doc('src', 'components', 'chung', 'ban-do', 'ban-do.css')

const TOKEN: Record<string, string> = {
  '--gtdd-bo-goc-nho': '6px',
  '--gtdd-bo-goc': '8px',
  '--gtdd-bo-goc-lon': '12px',
  '--gtdd-bong-noi': '0 4px 16px rgba(0,0,0,.18)',
  '--gtdd-bong-cot': '-4px 0 16px rgba(0,0,0,.12)',
  '--gtdd-tang-keo': '650',
  '--gtdd-tang-dang-nap': '750',
  '--gtdd-tang-toan-man': '40',
  '--gtdd-tang-cot-phai': '41',
  '--gtdd-chu-ban-do': '#222',
  '--gtdd-nen-kinh': 'rgba(255,255,255,.88)',
  '--gtdd-nen-kinh-dac': 'rgba(255,255,255,.98)',
  '--gtdd-vien-kinh': 'rgba(255,255,255,.65)',
  '--gtdd-nen-bat': 'rgba(0,0,0,.14)',
  '--gtdd-nen-re-kinh': 'rgba(255,255,255,.6)',
  '--gtdd-do-loi': '#b71c1c',
  '--gtdd-nen-re-bang': '#fafafa',
}

function tuongPhan(hexA: string, hexB: string): number {
  const sang = (hex: string) => {
    const h = hex.replace('#', '')
    const rgb = [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16) / 255)
      .map(v => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    return 0.2126 * rgb[0]! + 0.7152 * rgb[1]! + 0.0722 * rgb[2]!
  }
  const [a, b] = [sang(hexA), sang(hexB)].sort((x, y) => y - x)
  return (a! + 0.05) / (b! + 0.05)
}

describe('token giao diện đợt 2 (#1049)', () => {
  it('đủ token sáng nguyên trạng; token bản đồ/bảng có thêm bản tối ở .dark (#1047)', () => {
    const toi: Record<string, string> = {
      '--gtdd-chu-ban-do': '#ececec',
      '--gtdd-nen-kinh': 'rgba(33,33,33,.92)',
      '--gtdd-nen-kinh-dac': 'rgba(33,33,33,.98)',
      '--gtdd-vien-kinh': 'rgba(255,255,255,.18)',
      '--gtdd-nen-bat': 'rgba(255,255,255,.16)',
      '--gtdd-nen-re-kinh': 'rgba(255,255,255,.10)',
      '--gtdd-do-loi': '#fca5a5',
      '--gtdd-nen-re-bang': '#2a2a2a',
      '--gtdd-bong-noi': '0 4px 16px rgba(0,0,0,.55)',
      '--gtdd-bong-cot': '-4px 0 16px rgba(0,0,0,.5)',
    }
    for (const [ten, giaTri] of Object.entries(TOKEN)) {
      const khai = mainCss.match(new RegExp(`${ten}:\\s*([^;]+);`, 'g')) ?? []
      expect(khai, ten).toEqual(toi[ten]
        ? [`${ten}: ${giaTri};`, `${ten}: ${toi[ten]};`]
        : [`${ten}: ${giaTri};`])
    }
  })

  it('ban-do.css ngoài phần in #in-ban-do không còn literal đã token hoá', () => {
    const ngoaiIn = banDoCss.split('/* In tờ')[0]!
    expect(ngoaiIn).not.toContain('#222')
    expect(ngoaiIn).not.toMatch(/border-radius: (6|8|12)px/)
    expect(ngoaiIn).not.toContain('box-shadow: 0 4px 16px')
    expect(ngoaiIn).not.toContain('rgba(255,255,255,.88)')
    expect(ngoaiIn).toContain('var(--gtdd-nen-kinh)')
    expect(ngoaiIn).toContain('var(--gtdd-bong-noi)')
  })

  it('tương phản chữ phụ / chữ bản đồ / đỏ lỗi đạt AA', () => {
    expect(tuongPhan('#6b6b6b', '#ffffff')).toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan('#6b6b6b', '#fafafa')).toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan('#222222', '#ffffff')).toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan('#b71c1c', '#ffffff')).toBeGreaterThanOrEqual(4.5)
  })
})

// Phần đợt 2 còn thiếu (18/12/2026): touch coarse ≥ 40 px mới có ở BangDuLieu (#1096) — ba lưới sửa viết thẳng
// (EditableGrid của Sổ theo dõi, LuoiHoSo của Rà soát OCR, lưới thửa / chung quyền của Nhập đơn) ô nhập còn 31–33 px;
// kèm token bo góc và nền ô theo --gtdd-nen (chế độ tối không còn ô trắng #fff), EditableGrid aria-busy như BangDuLieu.
describe('lưới sửa viết thẳng: touch coarse + token (#1049)', () => {
  const luoiSua = doc('src', 'components', 'chung', 'EditableGrid.vue')
  const luoiHoSo = doc('src', 'components', 'ra_soat_ocr', 'LuoiHoSo.vue')
  const nhapDon = doc('src', 'pages', 'nhap_don.vue')

  it('cả ba lưới có khối pointer: coarse nâng ô nhập lên 40 px', () => {
    for (const ma of [luoiSua, luoiHoSo, nhapDon]) {
      const khoi = ma.split('@media (pointer: coarse)')[1] ?? ''
      expect(khoi).toContain('var(--gtdd-khoang-40)')
    }
    expect(luoiSua).toContain('.gtdd-o { height: var(--gtdd-khoang-40); line-height: var(--gtdd-khoang-40); }')
    expect(luoiHoSo).toContain('.rs-luoi td > input')
    expect(nhapDon).toContain('.gtdd-bang-thua :deep(.nd-o input)')
    expect(nhapDon).toContain('.nd-bang-cq :deep(.nd-o input)')
  })

  it('không còn bo góc literal 8/12 px; nền ô theo token, EditableGrid có aria-busy', () => {
    for (const ma of [luoiSua, luoiHoSo, nhapDon]) expect(ma).not.toMatch(/border-radius: (8|12)px/)
    expect(luoiSua).toContain(':aria-busy="dangTai || undefined"')
    expect(luoiSua).not.toContain('#dc2626')
    expect(luoiHoSo).toContain('background: var(--gtdd-nen)')
    expect(nhapDon).toContain('background: var(--gtdd-nen)')
  })
})

// Phần còn lại (#1049): màu trạng thái hex viết thẳng ở LuoiHoSo / nhap_don / EditableGrid / ImageViewer
// chuyển sang token main.css với đúng giá trị cũ (chưa có bản tối riêng); màu trạng thái bản đồ ở
// ban-do-leaflet.ts thành hằng số JS (Leaflet / canvas không đọc var()); token thời gian không ai dùng
// và prop loi không nơi gọi nào của BangDuLieu đã bỏ.
describe('màu trạng thái theo token, bỏ token/prop chết (#1049 còn lại)', () => {
  const luoiHoSo = doc('src', 'components', 'ra_soat_ocr', 'LuoiHoSo.vue')
  const nhapDon = doc('src', 'pages', 'nhap_don.vue')
  const luoiSua = doc('src', 'components', 'chung', 'EditableGrid.vue')
  const anh = doc('src', 'components', 'chung', 'ImageViewer.vue')
  const banDo = doc('src', 'components', 'chung', 'ban-do', 'ban-do-leaflet.ts')
  const bang = doc('src', 'components', 'chung', 'bang', 'BangDuLieu.vue')

  it('token trạng thái khai đúng giá trị hex cũ ở main.css', () => {
    const token: Record<string, string> = {
      '--gtdd-vien-luoi': '#e0e0e0', '--gtdd-vien-luoi-dam': '#d4d4d4', '--gtdd-nen-o-khoa': '#f7f7f7',
      '--gtdd-nen-o-da-sua': '#fef3c7', '--gtdd-nen-o-canh': '#ffedd5', '--gtdd-vien-o-canh': '#f97316',
      '--gtdd-mau-nguoi-sua': '#3b82f6', '--gtdd-nen-o-se-dien': '#ededed', '--gtdd-vien-o-se-dien': '#8f8f8f',
      '--gtdd-nen-cot-dang': '#dfe3ea', '--gtdd-chu-cot-dang': '#111', '--gtdd-nen-chip-cot-an': '#e0e7ff',
      '--gtdd-chu-chip-cot-an': '#3730a3', '--gtdd-nen-dong-chon': '#e8f0fe', '--gtdd-nen-dau-dong-chon': '#c7dafc',
      '--gtdd-chu-dau-dong-chon': '#1e3a8a', '--gtdd-nen-vung-chon': '#d3e3fd', '--gtdd-mau-canh-vang': '#f59e0b',
      '--gtdd-anh-nut-re': '#4b5563', '--gtdd-anh-nut-loai': '#334155', '--gtdd-anh-nut-bat': '#2563eb',
      '--gtdd-anh-vien-tieu-diem': '#60a5fa', '--gtdd-anh-chu-nhan-gt': '#fbbf24', '--gtdd-anh-chu-trong': '#9ca3af',
      '--gtdd-anh-chu-loi': '#fca5a5', '--gtdd-anh-nen-loi-trang': 'rgba(127,29,29,.92)',
      '--gtdd-anh-chu-loi-trang': '#fee2e2', '--gtdd-anh-nen-vet': 'rgba(250,204,21,.22)',
      '--gtdd-anh-vien-o': '#dc2626', '--gtdd-anh-bong-o': 'rgba(255,255,255,.7)',
      '--gtdd-anh-chu-van-ban-noi': '#b45309', '--gtdd-anh-nen-to': '#fde68a', '--gtdd-anh-nen-re-dong': '#dbeafe',
      '--gtdd-anh-chu-nhan': '#1d4ed8', '--gtdd-anh-nen-da-chep': '#bbf7d0',
    }
    for (const [ten, giaTri] of Object.entries(token)) expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
  })

  it('bốn file lưới/ảnh không còn hex trạng thái viết thẳng', () => {
    for (const ma of [luoiHoSo, nhapDon]) {
      for (const hex of ['#d4d4d4', '#e0e0e0', '#ededed', '#8f8f8f']) expect(ma).not.toContain(hex)
    }
    for (const hex of ['#f7f7f7', '#fef3c7', '#ffedd5', '#f97316', '#3b82f6', '#dfe3ea', '#e0e7ff', '#3730a3',
      '#e8f0fe', '#c7dafc', '#1e3a8a', '#d3e3fd']) expect(luoiHoSo).not.toContain(hex)
    expect(luoiSua).not.toContain('#fef3c7')
    expect(nhapDon).not.toContain('#f59e0b')
    for (const hex of ['#60a5fa', '#4b5563', '#334155', '#2563eb', '#fbbf24', '#9ca3af', '#fca5a5', '#fee2e2',
      '#f59e0b', '#dc2626', '#b45309', '#fde68a', '#dbeafe', '#1d4ed8', '#bbf7d0']) expect(anh).not.toContain(hex)
    expect(luoiHoSo).toContain('var(--gtdd-nen-o-da-sua)')
    expect(anh).toContain('var(--gtdd-anh-nut-bat)')
  })

  it('màu trạng thái bản đồ là hằng số JS ở mau-du-lieu.ts (#1049 đợt 43)', () => {
    const mau = doc('src', 'mau-du-lieu.ts')
    for (const khai of ["export const MAU_BO_CHINH = '#333'", "export const MAU_BO_PHU_MAC_DINH = '#e53935'",
      "export const MAU_VIEN_THUA = '#333333'", "export const MAU_VIEN_THUA_TOI = '#ffffff'",
      "export const MAU_TDP_KHAC = '#b0bec5'", "export const MAU_TDP_KHAC_TOI = '#e0e0e0'",
      "export const MAU_RE = '#ffeb3b'", "export const MAU_NOI_BAT = '#ff1744'",
      "export const MAU_RANH_XU_DONG = '#8d6e63'"]) expect(mau).toContain(khai)
    for (const hex of ['#ff1744', '#ffeb3b', '#8d6e63', '#e53935', '#b0bec5']) {
      expect(banDo, hex).not.toContain(hex)
      expect(mau.split(hex).length - 1, hex).toBe(1)
    }
  })

  it('không còn token thời gian chết và prop loi chết của BangDuLieu', () => {
    expect(mainCss).not.toContain('--gtdd-thoi-gian')
    expect(bang).not.toContain('loi?:')
    expect(bang).not.toContain('onThuLai')
    expect(bang).not.toContain('name="loi"')
  })
})

// Phần còn lại (#1049, 21/12/2026): token bóng kéo bản đồ / thời lượng / chạm tối thiểu; focus-visible
// toàn cục cho phần tử dựng tay và touch coarse ≥ 40 px ở main.css; nút mắt lớp bản đồ 36 → 40 px khi
// chạm; thanh bên + câu hướng dẫn dùng token bo góc / thời lượng thay literal.
describe('token bóng/thời lượng/chạm + focus-visible (#1049 còn lại)', () => {
  const thanhBen = doc('src', 'components', 'chung', 'ThanhBen.vue')
  const thanhBenMuc = doc('src', 'components', 'chung', 'ThanhBenMuc.vue')

  it('token mới khai đúng giá trị đang dùng và đều có nơi dùng', () => {
    const token: Record<string, string> = {
      '--gtdd-bong-keo': '0 0 6px rgba(0,0,0,.5)',
      '--gtdd-bong-nut-keo': '0 2px 8px rgba(0,0,0,.4)',
      '--gtdd-bong-cot-duoi': '0 -4px 16px rgba(0,0,0,.12)',
      '--gtdd-thoi-luong-nhanh': '150ms',
      '--gtdd-thoi-luong-nhan': '2.4s',
      '--gtdd-cham-toi-thieu': '40px',
    }
    for (const [ten, giaTri] of Object.entries(token)) expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
    expect(banDoCss).toContain('var(--gtdd-bong-keo)')
    expect(banDoCss).toContain('var(--gtdd-bong-nut-keo)')
    expect(banDoCss).toContain('var(--gtdd-bong-cot-duoi)')
    expect(thanhBen).toContain('var(--gtdd-thoi-luong-nhanh)')
  })

  it('ban-do.css không còn bóng literal; nút mắt lớp đạt 40 px khi chạm, ô tìm có vòng tiêu điểm', () => {
    const ngoaiIn = banDoCss.split('/* In tờ')[0]!
    expect(ngoaiIn).not.toContain('box-shadow: 0 0 6px')
    expect(ngoaiIn).not.toContain('box-shadow: 0 2px 8px')
    expect(ngoaiIn).not.toContain('box-shadow: 0 -4px 16px')
    expect(ngoaiIn).not.toContain('.lop-dong .mat { width: 36px')
    expect(ngoaiIn).toContain('.lop-dong .mat { width: var(--gtdd-cham-toi-thieu); height: var(--gtdd-cham-toi-thieu); }')
    expect(ngoaiIn).toContain('.bdk .tim:focus-within { outline: var(--gtdd-khoang-2) solid var(--gtdd-chinh); outline-offset: var(--gtdd-khoang-2); }')
  })

  it('main.css có focus-visible toàn cục (lớp base) và touch coarse tối thiểu 40 px', () => {
    expect(mainCss).toContain('@layer base')
    expect(mainCss).toContain(':where(button, a, input, select, textarea, [tabindex]):focus-visible')
    expect(mainCss).toContain('outline: var(--gtdd-khoang-2) solid var(--gtdd-chinh); outline-offset: var(--gtdd-khoang-2);')
    const khoiCham = mainCss.split('@media (pointer: coarse)')[1] ?? ''
    expect(khoiCham).toContain('min-height: var(--gtdd-cham-toi-thieu);')
    expect(khoiCham).toContain('[type="checkbox"]')
  })

  it('thanh bên không còn bo góc literal 6/8 px ở chỗ đã token hoá', () => {
    for (const ma of [thanhBen, thanhBenMuc]) expect(ma).not.toMatch(/border-radius: 8px/)
  })
})

// Lát tiếp theo (#1049/#1047, 21/12/2026): màu cứng còn sót ngoài main.css — khung log (luôn nền tối)
// và chấm ảnh (trên ảnh) thành token một giá trị; viền cảnh báo dải ảnh theo token vàng có bản tối;
// chữ phụ popup bản đồ bỏ inline #555 (chìm trên kính tối) sang lớp dùng --gtdd-chu-phu.
describe('token log/chấm ảnh + popup bản đồ tối (#1049/#1047)', () => {
  const logView = doc('src', 'components', 'chung', 'LogView.vue')
  const chamAnh = doc('src', 'components', 'tiep_nhan', 'ChamAnh.vue')
  const tiepNhan = doc('src', 'components', 'tiep_nhan', 'TiepNhanTrungTam.vue')
  const oChon = doc('src', 'components', 'ra_soat_ocr', 'OChonLuoi.vue')
  const banDo = doc('src', 'components', 'chung', 'ban-do', 'ban-do-leaflet.ts')

  it('token log/chấm ảnh/bóng nhạt khai đúng giá trị cũ, log dùng token ở cả main.css lẫn LogView', () => {
    const token: Record<string, string> = {
      '--gtdd-bong-noi-nhat': '0 6px 20px rgba(0,0,0,.08)',
      '--gtdd-anh-vien-dung': '#10a37f', '--gtdd-anh-nen-dung': 'rgba(16,163,127,.14)',
      '--gtdd-anh-nen-dung-ve': 'rgba(16,163,127,.12)', '--gtdd-anh-vien-sai': '#ea580c',
      '--gtdd-anh-nen-sai': 'rgba(234,88,12,.1)',
      '--gtdd-log-nen': '#0f172a', '--gtdd-log-chu': '#e2e8f0', '--gtdd-log-loi': '#fca5a5',
      '--gtdd-log-canh': '#fcd34d', '--gtdd-log-xong': '#86efac', '--gtdd-log-dich': '#93c5fd',
      '--gtdd-log-buoc': '#c4b5fd', '--gtdd-log-mo': '#64748b', '--gtdd-log-phu': '#cbd5e1',
      '--gtdd-log-chay': '#94a3b8',
    }
    for (const [ten, giaTri] of Object.entries(token)) expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
    expect(mainCss).toContain('background: var(--gtdd-log-nen); color: var(--gtdd-log-chu);')
    for (const hex of ['#64748b', '#94a3b8', '#fca5a5']) expect(logView).not.toContain(hex)
    expect(logView).toContain('var(--gtdd-log-mo)')
    for (const hex of ['#10a37f', '#ea580c']) expect(chamAnh).not.toContain(hex)
    expect(chamAnh).toContain('var(--gtdd-anh-vien-dung)')
    expect(oChon).toContain('box-shadow: var(--gtdd-bong-noi-nhat);')
  })

  it('viền cảnh báo theo token vàng (có bản tối); popup bản đồ không còn #555 cứng', () => {
    expect(tiepNhan).not.toContain('#f59e0b')
    expect(tiepNhan).toContain('border-color: var(--gtdd-mau-canh-vang);')
    expect(mainCss).toContain('--gtdd-mau-canh-vang: #fbbf24;')
    expect(banDo).not.toContain('color:#555')
    expect(banDo).toContain('class="chu-phu-ban-do"')
    expect(banDoCss).toContain('.gtdd-ban-do .chu-phu-ban-do { color: var(--gtdd-chu-phu); }')
    // chữ phụ bản tối đủ tương phản trên kính tối ~#212121
    expect(tuongPhan('#b4b4b4', '#212121')).toBeGreaterThanOrEqual(4.5)
  })
})

// Lát tiếp #1049/#1047 (21/12/2026): khung xem ảnh luôn tối còn màu cứng ở nền khung/thanh/nút/sân/trang
// — chuyển sang token --gtdd-anh-* một giá trị cho cả hai chế độ (như nút thanh ảnh), giá trị nguyên trạng.
describe('khung ảnh theo token (#1049/#1047)', () => {
  const anh = doc('src', 'components', 'chung', 'ImageViewer.vue')
  it('token khung ảnh đủ ở main.css, ImageViewer không còn hex cứng', () => {
    for (const [ten, giaTri] of Object.entries({
      '--gtdd-anh-nen-khung': '#111', '--gtdd-anh-nen-thanh': '#1f2937',
      '--gtdd-anh-chu-thanh': '#e5e7eb', '--gtdd-anh-nen-nut': '#374151',
      '--gtdd-anh-chu-nut': '#fff', '--gtdd-anh-nen-san': '#222',
      '--gtdd-anh-nen-trang': '#fff',
    })) expect(mainCss).toContain(`${ten}: ${giaTri};`)
    expect(anh).not.toMatch(/#[0-9a-fA-F]{3,8}\b/)
    expect(anh).toContain('var(--gtdd-anh-nen-khung)')
    expect(anh).not.toMatch(/border-radius: (8|12)px/)
  })
  it('tương phản chữ thanh/nút ảnh đạt AA trên nền tối của chúng', () => {
    expect(tuongPhan('#e5e7eb', '#1f2937')).toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan('#ffffff', '#374151')).toBeGreaterThanOrEqual(4.5)
  })
})

// Lát tiếp #1049 (23/12/2026): cột theo ngày (CotTheoNgay) còn bo góc literal 12/8 px —
// chuyển sang token --gtdd-bo-goc-lon / --gtdd-bo-goc đúng giá trị cũ, pill 999px giữ literal.
describe('cột theo ngày theo token bo góc (#1049)', () => {
  const cot = doc('src', 'components', 'chung', 'CotTheoNgay.vue')
  it('không còn bo góc literal 8/12 px, dùng token bo góc', () => {
    expect(cot).not.toMatch(/border-radius: (8|12)px/)
    expect(cot).toContain('border-radius: var(--gtdd-bo-goc-lon);')
    expect(cot).toContain('border-radius: var(--gtdd-bo-goc);')
  })
})

// Lát tiếp #1049 (23/12/2026): thanh trạng thái Rà soát OCR (ThanhTrangThai) còn bo góc
// literal 8px — chuyển sang token --gtdd-bo-goc đúng giá trị cũ, không đổi hình.
describe('thanh trạng thái rà soát theo token bo góc (#1049)', () => {
  const thanh = doc('src', 'components', 'ra_soat_ocr', 'ThanhTrangThai.vue')
  it('không còn bo góc literal 8 px, dùng token bo góc', () => {
    expect(thanh).not.toMatch(/border-radius: (6|8|12)px/)
    expect(thanh).toContain('border-radius: var(--gtdd-bo-goc);')
  })
})

// Lát tiếp #1049 (23/12/2026): lịch sử hồ sơ tiếp nhận (LichSuHoSo) còn bo góc
// literal 12px — chuyển sang token --gtdd-bo-goc-lon đúng giá trị cũ, không đổi hình.
describe('lịch sử hồ sơ theo token bo góc (#1049)', () => {
  const lichSu = doc('src', 'components', 'tiep_nhan', 'LichSuHoSo.vue')
  it('không còn bo góc literal 6/8/12 px, dùng token bo góc lớn', () => {
    expect(lichSu).not.toMatch(/border-radius: (6|8|12)px/)
    expect(lichSu).toContain('border-radius: var(--gtdd-bo-goc-lon);')
  })
})

// Lát tiếp #1049 (24/12/2026): lịch sử thao tác (LichSu) còn bo góc
// literal 12px — chuyển sang token --gtdd-bo-goc-lon đúng giá trị cũ, không đổi hình.
describe('lịch sử thao tác theo token bo góc (#1049)', () => {
  const lichSu = doc('src', 'components', 'lich_su', 'LichSu.vue')
  it('không còn bo góc literal 6/8/12 px, dùng token bo góc lớn', () => {
    expect(lichSu).not.toMatch(/border-radius: (6|8|12)px/)
    expect(lichSu).toContain('border-radius: var(--gtdd-bo-goc-lon);')
  })
})

// Lát tiếp #1049 (24/12/2026): trang quản trị (quan_tri) còn bo góc
// literal 12px ở khung bảng — chuyển sang token --gtdd-bo-goc-lon đúng giá trị cũ, không đổi hình.
describe('trang quản trị theo token bo góc (#1049)', () => {
  const quanTri = doc('src', 'pages', 'quan_tri.vue')
  it('không còn bo góc literal 6/8/12 px, dùng token bo góc lớn', () => {
    expect(quanTri).not.toMatch(/border-radius: (6|8|12)px/)
    expect(quanTri.match(/border-radius: var\(--gtdd-bo-goc-lon\);/g)).toHaveLength(2)
  })
})

// Lát tiếp #1049 (24/12/2026): form dòng Rà soát OCR (FormDong) còn bo góc
// literal 8px ở thanh Giới tính/Trạng thái — chuyển sang token --gtdd-bo-goc đúng giá trị cũ.
describe('form dòng rà soát theo token bo góc (#1049)', () => {
  const formDong = doc('src', 'components', 'ra_soat_ocr', 'FormDong.vue')
  it('không còn bo góc literal 6/8/12 px, dùng token bo góc', () => {
    expect(formDong).not.toMatch(/border-radius: (6|8|12)px/)
    expect(formDong.match(/border-radius: var\(--gtdd-bo-goc\);/g)).toHaveLength(2)
  })
})

// Lát tiếp #1049 đợt 4 (24/12/2026): khung tripod (MucTripod) còn bo góc
// literal 8px — chuyển sang token --gtdd-bo-goc đúng giá trị cũ, không đổi hình.
describe('khung tripod theo token bo góc (#1049)', () => {
  const tripod = doc('src', 'components', 'chup', 'MucTripod.vue')
  it('không còn bo góc literal 6/8/12 px, dùng token bo góc', () => {
    expect(tripod).not.toMatch(/border-radius: (6|8|12)px/)
    expect(tripod).toContain('border-radius: var(--gtdd-bo-goc);')
  })
})

// Lát tiếp #1049 đợt 6 (24/12/2026): bo góc literal 6/12 px còn lại trong ui/web/src
// (ngoài hai file đợt 5 ThanhBenQuanTri/XemHoSo) — 6px sang --gtdd-bo-goc-nho,
// 12px sang --gtdd-bo-goc-lon đúng giá trị cũ, không đổi hình. Literal khác cỡ
// (0/2/3/4/7/10/16/19/20px, 50%, 999px, 1.5mm) không thuộc họ token này, giữ nguyên.
describe('bo góc literal còn lại theo token (#1049 đợt 6)', () => {
  const lon: [string, string[]][] = [
    ['main.css (ô số)', ['src', 'assets', 'main.css']],
    ['MapView', ['src', 'components', 'chung', 'MapView.vue']],
    ['PrintFrame', ['src', 'components', 'chung', 'PrintFrame.vue']],
    ['BaoCaoNgay', ['src', 'components', 'tien_do', 'BaoCaoNgay.vue']],
  ]
  const nho: [string, string[]][] = [
    ['MarkdownNhe', ['src', 'components', 'chung', 'MarkdownNhe.vue']],
    ['SafeMarkdown', ['src', 'components', 'chung', 'SafeMarkdown.vue']],
    ['MucHoSo', ['src', 'components', 'chup', 'MucHoSo.vue']],
    ['KhungKy', ['src', 'components', 'nhap_don', 'KhungKy.vue']],
  ]
  it('không còn bo góc literal 6/8/12 px, dùng token bo góc lớn/nhỏ', () => {
    for (const [, phan] of lon) {
      const ma = doc(...phan)
      expect(ma).not.toMatch(/border-radius: (6|8|12)px/)
      expect(ma).toContain('border-radius: var(--gtdd-bo-goc-lon);')
    }
    for (const [, phan] of nho) {
      const ma = doc(...phan)
      expect(ma).not.toMatch(/border-radius: (6|8|12)px/)
      expect(ma).toContain('border-radius: var(--gtdd-bo-goc-nho);')
    }
  })
  it('TiepNhanTrungTam dùng cả token lớn (khung chi tiết) lẫn nhỏ (dải ảnh)', () => {
    const ma = doc('src', 'components', 'tiep_nhan', 'TiepNhanTrungTam.vue')
    expect(ma).not.toMatch(/border-radius: (6|8|12)px/)
    expect(ma.match(/border-radius: var\(--gtdd-bo-goc-lon\);/g)).toHaveLength(1)
    expect(ma.match(/border-radius: var\(--gtdd-bo-goc-nho\);/g)).toHaveLength(1)
  })
})

// Lát tiếp #1049 đợt 5 (24/12/2026): thanh bên quản trị địa bàn (ThanhBenQuanTri) và
// khung xem hồ sơ (XemHoSo) còn bo góc literal 8px — chuyển sang token --gtdd-bo-goc.
describe('thanh bên quản trị + khung xem hồ sơ theo token bo góc (#1049)', () => {
  const thanhBen = doc('src', 'components', 'quan_tri_dia_ban', 'ThanhBenQuanTri.vue')
  const xemHoSo = doc('src', 'components', 'so_theo_doi', 'XemHoSo.vue')
  it('không còn bo góc literal 6/8/12 px, dùng token bo góc', () => {
    for (const ma of [thanhBen, xemHoSo]) {
      expect(ma).not.toMatch(/border-radius: (6|8|12)px/)
      expect(ma).toContain('border-radius: var(--gtdd-bo-goc);')
    }
  })
})

// Lát tiếp #1049 đợt 7 (25/12/2026): bo góc cỡ còn lại (2/3/4/7/10/16 px, ô tìm bản đồ
// 19/20 px, viên 999/9999 px, tròn 50%) và màu trắng/đen/mờ còn lại trong CSS web
// (chữ trên chip màu/nhãn ảnh-bản đồ, nền giấy ký/PDF, nhãn mờ, vạch kéo bản đồ, khung
// quay tripod, viền tay nắm chép, chấm ảnh) — token một giá trị đúng nguyên trạng cũ,
// không đổi hình ở cả hai chế độ. Chỉ bo góc 0 / calc --ui-radius, phần in #in-ban-do
// (1.5mm, #fff/#000) và nét canvas chữ ký ('#000' trong KyToanMan) giữ literal.
describe('bo góc cỡ còn lại + màu trắng/đen/mờ theo token (#1049 đợt 7)', () => {
  const tepBoGoc: [string, string[]][] = [
    ['BieuDo', ['src', 'components', 'chung', 'BieuDo.vue']],
    ['CotTheoNgay', ['src', 'components', 'chung', 'CotTheoNgay.vue']],
    ['ImageViewer', ['src', 'components', 'chung', 'ImageViewer.vue']],
    ['SafeMarkdown', ['src', 'components', 'chung', 'SafeMarkdown.vue']],
    ['SplitPane', ['src', 'components', 'chung', 'SplitPane.vue']],
    ['TheThua', ['src', 'components', 'chung', 'TheThua.vue']],
    ['MucDon', ['src', 'components', 'chup', 'MucDon.vue']],
    ['MucHoSo', ['src', 'components', 'chup', 'MucHoSo.vue']],
    ['MucBoBanDo', ['src', 'components', 'quan_tri_ban_do', 'MucBoBanDo.vue']],
    ['FormDong', ['src', 'components', 'ra_soat_ocr', 'FormDong.vue']],
    ['OChonLuoi', ['src', 'components', 'ra_soat_ocr', 'OChonLuoi.vue']],
    ['ChamAnh', ['src', 'components', 'tiep_nhan', 'ChamAnh.vue']],
    ['nhap_don', ['src', 'pages', 'nhap_don.vue']],
  ]
  it('token đợt 7 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-bo-goc-2': '2px', '--gtdd-bo-goc-3': '3px', '--gtdd-bo-goc-4': '4px',
      '--gtdd-bo-goc-7': '7px', '--gtdd-bo-goc-10': '10px', '--gtdd-bo-goc-16': '16px',
      '--gtdd-bo-goc-tim': '19px', '--gtdd-bo-goc-tim-cham': '20px',
      '--gtdd-bo-goc-vien': '999px', '--gtdd-bo-goc-vien-rong': '9999px',
      '--gtdd-bo-goc-tron': '50%',
      '--gtdd-chu-tren-mau': '#fff', '--gtdd-nen-giay': '#fff',
      '--gtdd-nen-nhan-anh': 'rgb(0 0 0 / 0.6)', '--gtdd-nen-nhan-anh-mo': 'rgb(0 0 0 / .55)',
      '--gtdd-nen-nhan-ban-do': 'rgba(0,0,0,.62)', '--gtdd-vach-keo-ban-do': '#fff',
      '--gtdd-nen-khung-quay': '#000', '--gtdd-vien-nam-chep': '#fff',
      '--gtdd-anh-vien-cham': '#fff', '--gtdd-anh-bong-cham': '0 1px 4px rgba(0, 0, 0, .35)',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('không còn bo góc literal (trừ 0) ở các file đợt 7 và ban-do.css ngoài phần in', () => {
    for (const [ten, phan] of tepBoGoc) {
      expect(doc(...phan), ten).not.toMatch(/border-radius: (?!0[; }!])\d/)
    }
    const ngoaiIn = banDoCss.split('/* In tờ')[0]!
    expect(ngoaiIn).not.toMatch(/border-radius: (?!0[; }!])\d/)
    expect(ngoaiIn.match(/border-radius: var\(--gtdd-bo-goc-tron\);/g)).toHaveLength(3)
    expect(ngoaiIn.match(/border-radius: var\(--gtdd-bo-goc-tim\);/g)).toHaveLength(2)
    expect(ngoaiIn.match(/border-radius: var\(--gtdd-bo-goc-tim-cham\);/g)).toHaveLength(2)
    const cot = doc('src', 'components', 'chung', 'CotTheoNgay.vue')
    expect(cot.match(/border-radius: var\(--gtdd-bo-goc-vien\);/g)).toHaveLength(2)
    const nhapDon = doc('src', 'pages', 'nhap_don.vue')
    expect(nhapDon).toContain('border-radius: var(--gtdd-bo-goc-7) var(--gtdd-bo-goc-7) var(--gtdd-khoang-0) var(--gtdd-khoang-0) !important;')
  })

  it('màu trắng/đen/mờ đã qua token, không còn literal ngoài phần in/canvas', () => {
    const tepMau: [string, string[]][] = [
      ...tepBoGoc.filter(([ten]) => ['TheThua', 'MucDon', 'MucHoSo', 'ChamAnh', 'nhap_don'].includes(ten)),
      ['MucTripod', ['src', 'components', 'chup', 'MucTripod.vue']],
      ['KhungKy', ['src', 'components', 'nhap_don', 'KhungKy.vue']],
      ['LuoiHoSo', ['src', 'components', 'ra_soat_ocr', 'LuoiHoSo.vue']],
      ['TiepNhanTrungTam', ['src', 'components', 'tiep_nhan', 'TiepNhanTrungTam.vue']],
    ]
    for (const [ten, phan] of tepMau) {
      const ma = doc(...phan)
      expect(ma, ten).not.toContain('#fff')
      expect(ma, ten).not.toContain('#000')
      expect(ma, ten).not.toContain('rgb(0 0 0')
      expect(ma, ten).not.toContain('rgba(0, 0, 0')
    }
    const ngoaiIn = banDoCss.split('/* In tờ')[0]!
    expect(ngoaiIn).not.toContain('#fff')
    expect(ngoaiIn).not.toContain('rgba(0,0,0,.62)')
    expect(ngoaiIn.match(/var\(--gtdd-chu-tren-mau\)/g)).toHaveLength(3)
    expect(ngoaiIn).toContain('background: var(--gtdd-nen-nhan-ban-do);')
    expect(ngoaiIn).toContain('background: var(--gtdd-vach-keo-ban-do);')
    // nền giấy luôn trắng: ký toàn màn / xem chữ ký / khung ký / xem PDF
    for (const phan of [
      ['src', 'components', 'chup', 'KyToanMan.vue'],
      ['src', 'components', 'chup', 'MucDon.vue'],
      ['src', 'components', 'nhap_don', 'KhungKy.vue'],
      ['src', 'pages', 'nhap_don.vue'],
    ]) expect(doc(...phan)).toContain('background: var(--gtdd-nen-giay);')
    const chamAnh = doc('src', 'components', 'tiep_nhan', 'ChamAnh.vue')
    expect(chamAnh).toContain('border: var(--gtdd-khoang-2) solid var(--gtdd-anh-vien-cham); box-shadow: var(--gtdd-anh-bong-cham);')
  })
})

// Lát tiếp #1049 đợt 8 (25/12/2026): bo góc/màu/bóng qua lớp tiện ích Tailwind trong template
// (rounded-sm/md/xl, bg/text/ring-neutral-*, bg/text-white, shadow-md) còn là thang mặc định
// của Tailwind — ánh xạ thang đó ở @theme inline trong main.css sang token --gtdd-* đúng giá
// trị cũ, giữ nguyên tên lớp (lớp arbitrary rounded-[var(--gtdd-…)] xếp trước lớp đặt tên cùng
// họ nên chỗ ghi đè nội bộ Nuxt UI có thể thua và đổi hình). rounded trần (0.25rem cứng) đổi
// sang rounded-sm; rounded-full/rounded-none không qua thang theme, giữ nguyên.
describe('thang Tailwind theo token @theme (#1049 đợt 8)', () => {
  it('token đợt 8 khai đúng giá trị cũ, một lần (riêng --gtdd-bong-md thêm bản tối #1047)', () => {
    const token: Record<string, string> = {
      '--gtdd-bo-goc-24': '24px', '--gtdd-bo-goc-32': '32px',
      '--gtdd-trang': '#fff', '--gtdd-den': '#000',
      '--gtdd-xam-100': 'oklch(97% 0 none)', '--gtdd-xam-200': 'oklch(92.2% 0 none)',
      '--gtdd-xam-400': 'oklch(70.8% 0 none)', '--gtdd-xam-700': 'oklch(37.1% 0 none)',
      '--gtdd-xam-800': 'oklch(26.9% 0 none)', '--gtdd-xam-900': 'oklch(20.5% 0 none)',
      '--gtdd-xam-950': 'oklch(14.5% 0 none)',
      '--gtdd-bong-md': '0 4px 6px -1px rgb(0 0 0 / 0.1), 0 2px 4px -2px rgb(0 0 0 / 0.1)',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      // --gtdd-bong-md có thêm bản tối đậm alpha (#1047, tests/bong-toi-1047.test.ts)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(ten === '--gtdd-bong-md' ? 2 : 1)
    }
  })

  it('@theme inline ánh xạ đủ thang bo góc/màu/bóng sang token --gtdd-*', () => {
    expect(mainCss).toContain('@theme inline {')
    for (const anhXa of [
      '--radius-xs: var(--gtdd-bo-goc-2);', '--radius-sm: var(--gtdd-bo-goc-4);',
      '--radius-md: var(--gtdd-bo-goc-nho);', '--radius-lg: var(--gtdd-bo-goc);',
      '--radius-xl: var(--gtdd-bo-goc-lon);', '--radius-2xl: var(--gtdd-bo-goc-16);',
      '--radius-3xl: var(--gtdd-bo-goc-24);', '--radius-4xl: var(--gtdd-bo-goc-32);',
      '--color-white: var(--gtdd-trang);', '--color-black: var(--gtdd-den);',
      '--color-neutral-100: var(--gtdd-xam-100);', '--color-neutral-200: var(--gtdd-xam-200);',
      '--color-neutral-400: var(--gtdd-xam-400);', '--color-neutral-700: var(--gtdd-xam-700);',
      '--color-neutral-800: var(--gtdd-xam-800);', '--color-neutral-900: var(--gtdd-xam-900);',
      '--color-neutral-950: var(--gtdd-xam-950);', '--shadow-md: var(--gtdd-bong-md);',
    ]) expect(mainCss).toContain(anhXa)
  })

  it('không còn rounded trần; lớp bo góc/màu Tailwind trong src đúng số hiện tại', () => {
    // Ba chỗ từng dùng rounded trần nay qua rounded-sm (token --gtdd-bo-goc-4)
    expect(doc('src', 'components', 'chup', 'MucHoSo.vue')).toContain('rounded-sm object-cover')
    expect(doc('src', 'components', 'quan_tri_trung_tam', 'MucThietBi.vue')).toContain('class="rounded-sm bg-[var(--gtdd-nen-phu)]')
    expect(doc('src', 'components', 'tiep_nhan', 'TiepNhanTrungTam.vue')).toContain('rounded-sm bg-[var(--ui-bg-muted)]')
    // Tooltip biểu đồ + chấm máy thợ tắt từng dùng thang neutral/trắng đã ánh xạ; #1047 chuyển
    // sang token ngữ nghĩa sáng/tối (--gtdd-nen/-chu/-vien/-chu-mo), bóng vẫn shadow-md qua @theme
    const bieuDo = doc('src', 'components', 'chung', 'BieuDo.vue')
    expect(bieuDo).toContain('bg-[var(--gtdd-nen)] text-[var(--gtdd-chu)] ring ring-[var(--gtdd-vien)] shadow-md')
    expect(doc('src', 'components', 'chung', 'HuyHieuMuc.vue')).toContain("'bg-[var(--gtdd-chu-mo)]'")
  })
})

// Lát tiếp #1049 đợt 9 (25/12/2026): màu/bóng literal còn lại ở khe chủ đề Nuxt UI trong
// vite.config.ts (thẻ thông báo nổi toast + gợi ý nổi tooltip: hex kèm biến thể dark:,
// bóng arbitrary) — sang token --gtdd-* hai bản sáng/tối đúng giá trị cũ (nền toast tối
// --gtdd-toast, viền/nút × --gtdd-toast-vien/-dong, chữ --gtdd-chu/-bieu-tuong, nền/chữ
// tooltip --gtdd-nhan-noi/-chu-nhan-noi, bóng --gtdd-bong-toast qua shadow-toast ở
// @theme). Bo góc rounded-xl/md của hai khe đã qua thang @theme từ đợt 8, giữ nguyên tên
// lớp; rounded-full nút bấm không qua thang theme, giữ nguyên.
describe('khe chủ đề toast/tooltip theo token (#1049 đợt 9)', () => {
  const viteConfig = doc('vite.config.ts')

  it('token đợt 9 khai đúng giá trị cũ ở cả sáng lẫn tối', () => {
    const sang: Record<string, string> = {
      '--gtdd-chu-nhan-noi': '#fff', '--gtdd-toast-vien': '#ececec',
      '--gtdd-toast-dong': '#b4b4b4', '--gtdd-bong-toast': '0 4px 12px rgba(0,0,0,.1)',
    }
    const toi: Record<string, string> = {
      '--gtdd-chu-nhan-noi': '#0d0d0d', '--gtdd-toast-vien': '#424242',
      '--gtdd-toast-dong': '#8a8a8a',
    }
    for (const [ten, giaTri] of Object.entries(sang)) expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
    const khoiToi = mainCss.split('\n.dark {')[1] ?? ''
    for (const [ten, giaTri] of Object.entries(toi)) expect(khoiToi, ten).toContain(`${ten}: ${giaTri};`)
    expect(mainCss).toContain('--shadow-toast: var(--gtdd-bong-toast);')
  })

  it('vite.config.ts không còn hex/bóng arbitrary, khe toast/tooltip qua token', () => {
    expect(viteConfig).not.toMatch(/\[(#[0-9a-fA-F]{3,8}|0_4px_12px)/)
    for (const lop of [
      'dark:bg-[var(--gtdd-toast)]', 'ring-[color:var(--gtdd-toast-vien)]', 'shadow-toast',
      'text-[var(--gtdd-chu)]', 'text-[var(--gtdd-bieu-tuong)]',
      'text-[var(--gtdd-toast-dong)] hover:text-[var(--gtdd-chu)]',
      'bg-[var(--gtdd-nhan-noi)] text-[var(--gtdd-chu-nhan-noi)]',
    ]) expect(viteConfig).toContain(lop)
    // bo góc hai khe qua thang @theme đợt 8, giữ nguyên tên lớp
    expect(viteConfig).toContain('rounded-xl shadow-toast')
    expect(viteConfig).toContain('ring-0 rounded-md')
  })
})

// Lát tiếp #1049 đợt 10 (25/12/2026): kích thước arbitrary còn lại của KhungCho.vue
// (ô lọc co giãn min-w-[12rem], khung chia hai khối h-[60vh] min-h-[320px]) sang token
// --gtdd-khung-cho-* đúng giá trị cũ, một giá trị cho cả hai chế độ; tỉ lệ cột
// md:grid-cols-[2fr_3fr] là tỉ lệ bố cục, không phải kích thước (đợt 33 sang token --gtdd-phan-*).
describe('khung chờ theo token kích thước (#1049 đợt 10)', () => {
  const khungCho = doc('src', 'components', 'chung', 'KhungCho.vue')

  it('token đợt 10 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-khung-cho-loc-rong-toi-thieu': '12rem',
      '--gtdd-khung-cho-chia-cao': '60vh',
      '--gtdd-khung-cho-chia-cao-toi-thieu': '320px',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('KhungCho không còn kích thước arbitrary, qua token đợt 10', () => {
    expect(khungCho).not.toMatch(/\[(12rem|60vh|320px)\]/)
    for (const lop of [
      'min-w-[var(--gtdd-khung-cho-loc-rong-toi-thieu)]',
      'h-[var(--gtdd-khung-cho-chia-cao)]',
      'min-h-[var(--gtdd-khung-cho-chia-cao-toi-thieu)]',
      'md:grid-cols-[var(--gtdd-phan-2)_var(--gtdd-phan-3)]',
    ]) expect(khungCho).toContain(lop)
  })
})

// Lát tiếp #1049 đợt 11 (25/12/2026): chiều cao tối thiểu khối trống/lỗi
// min-h-[40vh]/[50vh]/[60vh] ở AppShell, TrangChup, MucDon, MucKyBu và
// [...duong_dan] sang token --gtdd-khung-trong-cao-toi-thieu* đúng giá trị cũ,
// một giá trị cho cả hai chế độ; max-h-[60vh] danh sách cuộn giữ literal (lát sau).
describe('khối trống/lỗi theo token chiều cao (#1049 đợt 11)', () => {
  const tep: Record<string, string> = {
    appShell: doc('src', 'components', 'chung', 'AppShell.vue'),
    trangChup: doc('src', 'components', 'chup', 'TrangChup.vue'),
    mucDon: doc('src', 'components', 'chup', 'MucDon.vue'),
    mucKyBu: doc('src', 'components', 'chup', 'MucKyBu.vue'),
    duongDan: doc('src', 'pages', '[...duong_dan].vue'),
  }

  it('token đợt 11 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-khung-trong-cao-toi-thieu': '60vh',
      '--gtdd-khung-trong-cao-toi-thieu-vua': '50vh',
      '--gtdd-khung-trong-cao-toi-thieu-thap': '40vh',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('5 file không còn min-h literal vh, qua token đợt 11 đúng số chỗ', () => {
    const lop: Record<string, Record<string, number>> = {
      appShell: { 'min-h-[var(--gtdd-khung-trong-cao-toi-thieu)]': 2 },
      trangChup: { 'min-h-[var(--gtdd-khung-trong-cao-toi-thieu)]': 2 },
      mucDon: { 'min-h-[var(--gtdd-khung-trong-cao-toi-thieu-vua)]': 2 },
      mucKyBu: { 'min-h-[var(--gtdd-khung-trong-cao-toi-thieu-thap)]': 1 },
      duongDan: {
        'min-h-[var(--gtdd-khung-trong-cao-toi-thieu-vua)]': 1,
        'min-h-[var(--gtdd-khung-trong-cao-toi-thieu)]': 1,
      },
    }
    for (const [ten, noiDung] of Object.entries(tep)) {
      expect(noiDung, ten).not.toMatch(/min-h-\[(40|50|60)vh\]/)
      for (const [lopToken, soCho] of Object.entries(lop[ten]!))
        expect(noiDung.split(lopToken).length - 1, `${ten} ${lopToken}`).toBe(soCho)
    }
  })
})

// Lát tiếp #1049 đợt 12 (25/12/2026): chiều cao tối đa literal còn lại —
// max-h-[60vh] danh sách cuộn (ChipVanDe, TiepNhanTrungTam), max-h-[70vh] ảnh mã
// phóng to, lg:max-h-[780px] cột phải bản đồ và max-height trong CSS scoped/ban-do.css
// (hàng loạt thẻ thửa 40vh, danh sách tìm tên 320px, video tripod 55dvh, danh sách ô
// chọn lưới 260px) sang token --gtdd-*-cao-toi-da đúng giá trị cũ, một giá trị cho cả
// hai chế độ; max-height: none và thang max-h-48/80/96 của Tailwind giữ nguyên.
describe('khối cuộn/nội dung theo token chiều cao tối đa (#1049 đợt 12)', () => {
  const tep: Record<string, string> = {
    chipVanDe: doc('src', 'components', 'ra_soat_ocr', 'ChipVanDe.vue'),
    tiepNhan: doc('src', 'components', 'tiep_nhan', 'TiepNhanTrungTam.vue'),
    doiTen: doc('src', 'components', 'may_tho', 'DoiTenTrungTam.vue'),
    banDo: doc('src', 'pages', 'ban_do.vue'),
    theThua: doc('src', 'components', 'chung', 'TheThua.vue'),
    banDoCss: doc('src', 'components', 'chung', 'ban-do', 'ban-do.css'),
    mucTripod: doc('src', 'components', 'chup', 'MucTripod.vue'),
    oChonLuoi: doc('src', 'components', 'ra_soat_ocr', 'OChonLuoi.vue'),
  }

  it('token đợt 12 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-danh-sach-cuon-cao-toi-da': '60vh',
      '--gtdd-anh-phong-cao-toi-da': '70vh',
      '--gtdd-cot-phai-ban-do-cao-toi-da': '780px',
      '--gtdd-hang-loat-cao-toi-da': '40vh',
      '--gtdd-ds-ten-ban-do-cao-toi-da': '320px',
      '--gtdd-video-tripod-cao-toi-da': '55dvh',
      '--gtdd-ds-chon-luoi-cao-toi-da': '260px',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('8 file không còn max-h/max-height literal, qua token đợt 12', () => {
    const lop: Record<string, string> = {
      chipVanDe: 'max-h-[var(--gtdd-danh-sach-cuon-cao-toi-da)]',
      tiepNhan: 'max-h-[var(--gtdd-danh-sach-cuon-cao-toi-da)]',
      doiTen: 'max-h-[var(--gtdd-anh-phong-cao-toi-da)]',
      banDo: 'lg:max-h-[var(--gtdd-cot-phai-ban-do-cao-toi-da)]',
      theThua: 'max-height: var(--gtdd-hang-loat-cao-toi-da);',
      banDoCss: 'max-height: var(--gtdd-ds-ten-ban-do-cao-toi-da);',
      mucTripod: 'max-height: var(--gtdd-video-tripod-cao-toi-da);',
      oChonLuoi: 'max-height: var(--gtdd-ds-chon-luoi-cao-toi-da);',
    }
    for (const [ten, noiDung] of Object.entries(tep)) {
      expect(noiDung, ten).not.toMatch(/max-h-\[(60vh|70vh|780px)\]/)
      expect(noiDung, ten).not.toMatch(/max-height:\s*(40vh|320px|55dvh|260px)\b/)
      expect(noiDung.split(lop[ten]!).length - 1, `${ten} ${lop[ten]}`).toBe(1)
    }
    // max-height: none (cột phải bản đồ toàn màn) không phải kích thước, giữ nguyên
    expect(tep.banDoCss).toContain('max-height: none !important;')
  })
})

// Lát tiếp #1049 đợt 13 (25/12/2026): bề rộng tối đa/tối thiểu literal trong CSS scoped/main.css
// sang token --gtdd-*-rong-toi-da/toi-thieu đúng giá trị cũ; min-width: 0/%, breakpoint và
// thang Tailwind giữ nguyên.
describe('bề rộng theo token tối đa/tối thiểu (#1049 đợt 13)', () => {
  const tep: Record<string, string> = {
    mainCss2: mainCss,
    dangNhap: doc('src', 'components', 'chung', 'DangNhapWeb.vue'),
    trangChup: doc('src', 'components', 'chup', 'TrangChup.vue'),
    nhapDon: doc('src', 'pages', 'nhap_don.vue'),
    banDoCss: doc('src', 'components', 'chung', 'ban-do', 'ban-do.css'),
    editableGrid: doc('src', 'components', 'chung', 'EditableGrid.vue'),
    oChonLuoi: doc('src', 'components', 'ra_soat_ocr', 'OChonLuoi.vue'),
    imageViewer: doc('src', 'components', 'chung', 'ImageViewer.vue'),
    cotTheoNgay: doc('src', 'components', 'chung', 'CotTheoNgay.vue'),
    mucHoSo: doc('src', 'components', 'chup', 'MucHoSo.vue'),
  }

  it('token đợt 13 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-the-dang-nhap-rong-toi-da': '400px',
      '--gtdd-trang-chup-rong-toi-da': '520px',
      '--gtdd-goi-y-nhap-don-rong-toi-da': '420px',
      '--gtdd-nhan-ban-do-rong-toi-da': '232px',
      '--gtdd-hop-ban-do-rong-toi-thieu': '230px',
      '--gtdd-o-so-rong-toi-thieu': '110px',
      '--gtdd-o-luoi-rong-toi-thieu': '7rem',
      '--gtdd-ds-o-chon-rong-toi-thieu': '12rem',
      '--gtdd-nhan-anh-rong-toi-thieu': '64px',
      '--gtdd-so-ngay-rong-toi-thieu': '22px',
      '--gtdd-so-anh-chup-rong-toi-thieu': '20px',
      '--gtdd-o-nhieu-nhap-don-rong-toi-thieu': '56px',
      '--gtdd-o-bang-huong-dan-rong-toi-thieu': '7.5em',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('các file không còn bề rộng literal đợt 13, qua token', () => {
    for (const [ten, noiDung] of Object.entries(tep)) {
      expect(noiDung, ten).not.toMatch(/(?:^|[;{]\s*)(max|min)-width:\s*(400px|520px|420px|232px|230px|110px|7rem|12rem|64px|22px|20px|56px|7\.5em)\b/m)  // breakpoint @media/@container (max-width: …) không phải khai báo
    }
    expect(tep.dangNhap).toContain('max-width: var(--gtdd-the-dang-nhap-rong-toi-da)')
    expect(tep.banDoCss).toContain('min(var(--gtdd-nhan-ban-do-rong-toi-da),')
    expect(tep.nhapDon).toContain('min-width: var(--gtdd-o-nhieu-nhap-don-rong-toi-thieu)')
  })
})

// Lát tiếp #1049 đợt 14 (25/12/2026): toàn bộ z-index literal còn lại trong CSS sang token
// --gtdd-tang-* đúng giá trị cũ; zIndex pane Leaflet (JS) và thang z-* Tailwind giữ nguyên.
describe('tầng xếp theo token z-index (#1049 đợt 14)', () => {
  const tep: Record<string, string> = {
    thanhBen: doc('src', 'components', 'chung', 'ThanhBen.vue'),
    banDoCss,
    imageViewer: doc('src', 'components', 'chung', 'ImageViewer.vue'),
    luoiHoSo: doc('src', 'components', 'ra_soat_ocr', 'LuoiHoSo.vue'),
    oChonLuoi: doc('src', 'components', 'ra_soat_ocr', 'OChonLuoi.vue'),
    quanTri: doc('src', 'pages', 'quan_tri.vue'),
    banDo: doc('src', 'pages', 'ban_do.vue'),
    nhapDon: doc('src', 'pages', 'nhap_don.vue'),
  }

  it('token đợt 14 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-tang-thanh-ben': '20',
      '--gtdd-tang-thanh-ben-thu': '1',
      '--gtdd-tang-quan-tri-ben': '20',
      '--gtdd-tang-in-ban-do': '1000',
      '--gtdd-tang-anh-mo-rong': '1000',
      '--gtdd-tang-luoi-tieu-de': '5',
      '--gtdd-tang-luoi-cot-ghim': '4',
      '--gtdd-tang-luoi-tieu-de-ghim': '6',
      '--gtdd-tang-luoi-nam': '3',
      '--gtdd-tang-ds-chon-luoi': '50',
      '--gtdd-tang-ban-do-dong': '1',
      '--gtdd-tang-huong-dan-nav': '5',
      '--gtdd-tang-nhap-don-nam': '3',
      '--gtdd-tang-nhap-don-nut': '2',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('các file không còn z-index literal, qua token tầng xếp', () => {
    for (const [ten, noiDung] of Object.entries(tep)) {
      expect(noiDung, ten).not.toMatch(/z-index:\s*-?\d/)
    }
    expect(tep.thanhBen).toContain('z-index: var(--gtdd-tang-thanh-ben);')
    expect(tep.banDoCss.split('z-index: var(--gtdd-tang-in-ban-do);').length - 1).toBe(2)
    expect(tep.luoiHoSo.split('z-index: var(--gtdd-tang-luoi-cot-ghim);').length - 1).toBe(5)
    expect(tep.luoiHoSo.split('z-index: var(--gtdd-tang-luoi-tieu-de-ghim);').length - 1).toBe(3)
    expect(tep.oChonLuoi).toContain('z-index: var(--gtdd-tang-ds-chon-luoi);')
    expect(tep.nhapDon).toContain('z-index: var(--gtdd-tang-nhap-don-nut);')
  })
})

// Lát tiếp #1049 đợt 15 (25/12/2026): toàn bộ min-height literal khác 0 còn lại trong CSS
// sang token --gtdd-*-cao-toi-thieu đúng giá trị cũ; min-height: 0 và thang min-h-* giữ nguyên.
describe('chiều cao tối thiểu theo token (#1049 đợt 15)', () => {
  const tep: Record<string, string> = {
    appShell: doc('src', 'components', 'chung', 'AppShell.vue'),
    cotTheoNgay: doc('src', 'components', 'chung', 'CotTheoNgay.vue'),
    dangNhap: doc('src', 'components', 'chung', 'DangNhapWeb.vue'),
    thanhBenMuc: doc('src', 'components', 'chung', 'ThanhBenMuc.vue'),
    banDoCss,
    bangDuLieu: doc('src', 'components', 'chung', 'bang', 'BangDuLieu.vue'),
    mucTripod: doc('src', 'components', 'chup', 'MucTripod.vue'),
    trangChup: doc('src', 'components', 'chup', 'TrangChup.vue'),
    lichSu: doc('src', 'components', 'lich_su', 'LichSu.vue'),
    nhapDon: doc('src', 'pages', 'nhap_don.vue'),
    quanTri: doc('src', 'pages', 'quan_tri.vue'),
  }

  it('token đợt 15 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-vo-trang-cao-toi-thieu': '100vh',
      '--gtdd-vo-dau-cao-toi-thieu': '28px',
      '--gtdd-vo-dau-hep-cao-toi-thieu': '40px',
      '--gtdd-dong-ngay-cao-toi-thieu': '40px',
      '--gtdd-trang-dang-nhap-cao-toi-thieu': '100vh',
      '--gtdd-nut-dang-nhap-cao-toi-thieu': '44px',
      '--gtdd-muc-thanh-ben-cao-toi-thieu': '34px',
      '--gtdd-muc-thanh-ben-cham-cao-toi-thieu': '40px',
      '--gtdd-thong-bao-ban-do-cao-toi-thieu': '14px',
      '--gtdd-o-bang-cham-cao-toi-thieu': '40px',
      '--gtdd-khung-tripod-cao-toi-thieu': '200px',
      '--gtdd-trang-chup-cao-toi-thieu': '100dvh',
      '--gtdd-o-lich-su-cao-toi-thieu': '28px',
      '--gtdd-o-nhieu-nhap-don-cao-toi-thieu': '32px',
      '--gtdd-thanh-nut-nhap-don-cao-toi-thieu': '36px',
      '--gtdd-quan-tri-dau-cao-toi-thieu': '28px',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('11 file không còn min-height literal khác 0, qua token đợt 15 đúng số chỗ', () => {
    for (const [ten, noiDung] of Object.entries(tep)) {
      expect(noiDung, ten).not.toMatch(/min-height:\s*(?!0[;}\s])[\d.]/)
      expect(noiDung, ten).not.toMatch(/min-h-\[[\d.]/)
    }
    const choDung: Record<string, string[]> = {
      appShell: ['vo-trang', 'vo-dau', 'vo-dau-hep'],
      cotTheoNgay: ['dong-ngay'],
      dangNhap: ['trang-dang-nhap', 'nut-dang-nhap'],
      thanhBenMuc: ['muc-thanh-ben', 'muc-thanh-ben-cham'],
      banDoCss: ['thong-bao-ban-do'],
      bangDuLieu: ['o-bang-cham'],
      mucTripod: ['khung-tripod'],
      trangChup: ['trang-chup'],
      lichSu: ['o-lich-su'],
      nhapDon: ['o-nhieu-nhap-don', 'thanh-nut-nhap-don'],
      quanTri: ['quan-tri-dau'],
    }
    for (const [ten, ds] of Object.entries(choDung)) {
      for (const phan of ds) {
        const lop = `min-height: var(--gtdd-${phan}-cao-toi-thieu)`
        expect(tep[ten]!.split(lop).length - 1, `${ten} ${lop}`).toBe(1)
      }
    }
  })
})

// Lát tiếp #1049 đợt 16 (25/12/2026): toàn bộ lớp bề rộng arbitrary Tailwind
// w-/max-w-/min-w-[literal] còn lại sang token đúng giá trị cũ; slideover thanh bên
// dùng lại --gtdd-thanh-ben-rong sẵn có. Thang Tailwind, calc theo % và
// flex/grid/text arbitrary giữ nguyên.
describe('bề rộng arbitrary theo token (#1049 đợt 16)', () => {
  const tep: Record<string, string> = {
    thanhBen: doc('src', 'components', 'chung', 'ThanhBen.vue'),
    quanTri: doc('src', 'pages', 'quan_tri.vue'),
    doiChieuChu: doc('src', 'components', 'nhap_don', 'DoiChieuChu.vue'),
    mucBoBanDo: doc('src', 'components', 'quan_tri_ban_do', 'MucBoBanDo.vue'),
    ocr4: doc('src', 'components', 'may_tho', 'Ocr4TrungTam.vue'),
    raSoat: doc('src', 'pages', 'ra_soat_ocr.vue'),
    soTheoDoi: doc('src', 'pages', 'so_theo_doi.vue'),
    mucXa: doc('src', 'components', 'quan_tri_dia_ban', 'MucXa.vue'),
    phieuKeThua: doc('src', 'components', 'nhap_don', 'PhieuKeThua.vue'),
    mucNguoiDung: doc('src', 'components', 'quan_tri_trung_tam', 'MucNguoiDung.vue'),
  }

  it('token đợt 16 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-hop-thoai-rong': '96vw',
      '--gtdd-tuy-chon-ocr-rong-toi-da': '90vw',
      '--gtdd-o-ho-so-ra-soat-rong-toi-da': '22rem',
      '--gtdd-o-dong-ra-soat-rong-toi-da': '28rem',
      '--gtdd-o-tim-so-theo-doi-rong-toi-thieu': '18rem',
      '--gtdd-ds-khai-bao-xa-rong-toi-thieu': '250px',
      '--gtdd-o-chu-phieu-ke-thua-rong-toi-thieu': '220px',
      '--gtdd-ds-quyen-nguoi-dung-rong-toi-thieu': '200px',
      '--gtdd-thanh-ben-rong': '280px',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('10 file không còn bề rộng arbitrary literal, qua token đợt 16 đúng số chỗ', () => {
    for (const [ten, noiDung] of Object.entries(tep)) {
      expect(noiDung, ten).not.toMatch(/(?:^|[\s'"])(?:w|max-w|min-w)-\[[\d.]/)
    }
    const choDung: Record<string, string[]> = {
      thanhBen: ['max-w-[var(--gtdd-thanh-ben-rong)]'],
      quanTri: ['max-w-[var(--gtdd-thanh-ben-rong)]'],
      doiChieuChu: ['w-[var(--gtdd-hop-thoai-rong)]'],
      mucBoBanDo: ['w-[var(--gtdd-hop-thoai-rong)]'],
      ocr4: ['max-w-[var(--gtdd-tuy-chon-ocr-rong-toi-da)]'],
      raSoat: [
        'max-w-[var(--gtdd-o-ho-so-ra-soat-rong-toi-da)]',
        'max-w-[var(--gtdd-o-dong-ra-soat-rong-toi-da)]',
      ],
      soTheoDoi: ['min-w-[var(--gtdd-o-tim-so-theo-doi-rong-toi-thieu)]'],
      mucXa: ['min-w-[var(--gtdd-ds-khai-bao-xa-rong-toi-thieu)]'],
      phieuKeThua: ['min-w-[var(--gtdd-o-chu-phieu-ke-thua-rong-toi-thieu)]'],
      mucNguoiDung: ['min-w-[var(--gtdd-ds-quyen-nguoi-dung-rong-toi-thieu)]'],
    }
    for (const [ten, ds] of Object.entries(choDung)) {
      for (const lop of ds) {
        expect(tep[ten]!.split(lop).length - 1, `${ten} ${lop}`).toBe(1)
      }
    }
  })
})

// Lát tiếp #1049 đợt 17 (25/12/2026): toàn bộ cỡ chữ px literal còn lại
// (font-size: …px + lớp text-[…px]) sang thang token --gtdd-co-chu-* đúng
// giá trị cũ; font: shorthand (nhãn bản đồ, panel ảnh), cỡ em/rem tương đối
// và cỡ mm in ấn giữ nguyên.
describe('cỡ chữ px theo token (#1049 đợt 17)', () => {
  it('token đợt 17 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-co-chu-12': '12px',
      '--gtdd-co-chu-12-5': '12.5px',
      '--gtdd-co-chu-13': '13px',
      '--gtdd-co-chu-14': '14px',
      '--gtdd-co-chu-15': '15px',
      '--gtdd-co-chu-16': '16px',
      '--gtdd-co-chu-20': '20px',
      '--gtdd-co-chu-26': '26px',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('toàn bộ src không còn cỡ chữ px literal, qua token đợt 17 đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    expect(noiDung).not.toMatch(/font-size:\s*[\d.]+px/)
    expect(noiDung).not.toMatch(/text-\[[\d.]+px\]/)
    const choDung: Record<string, number> = {
      '12': 42, '12-5': 2, '13': 26, '14': 14,
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-co-chu-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
    // lớp arbitrary phải có gợi ý kiểu length: để Tailwind không hiểu thành màu chữ
    expect(noiDung.split('text-[length:var(--gtdd-co-chu-13)]').length - 1).toBe(2)
    expect(noiDung.split('text-[length:var(--gtdd-co-chu-15)]').length - 1).toBe(0)
  })
})

// Lát tiếp #1049 đợt 18 (25/12/2026): toàn bộ khai báo gap: <literal> còn lại
// trong CSS/style sang thang token --gtdd-khoang-* đúng giá trị cũ (rem giữ rem);
// thang gap-* của Tailwind giữ nguyên.
describe('khoảng gap theo token (#1049 đợt 18)', () => {
  it('token đợt 18 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-khoang-1': '1px',
      '--gtdd-khoang-2': '2px',
      '--gtdd-khoang-4': '4px',
      '--gtdd-khoang-6': '6px',
      '--gtdd-khoang-8': '8px',
      '--gtdd-khoang-10': '10px',
      '--gtdd-khoang-12': '12px',
      '--gtdd-khoang-16': '16px',
      '--gtdd-khoang-0-5-rem': '.5rem',
      '--gtdd-khoang-0-75-rem': '.75rem',
      '--gtdd-khoang-1-rem': '1rem',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('toàn bộ src không còn gap literal, qua token đợt 18 đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    expect(noiDung).not.toMatch(/(?:^|[^-a-z])gap:\s*[\d.]/)
    // 64 khai báo (5 khai báo hai giá trị hàng/cột) = 69 lượt dùng token;
    // đợt 19 margin + đợt 20 padding tái dùng cùng token nên tổng lượt dùng tăng tương ứng
    const choDung: Record<string, number> = {
      '1': 90, '2': 41, // +2 outline mục đang chọn forced-colors, +2 viền popup bản đồ cuộn, +1 viền hộp kéo phóng Shift+kéo (#1047) '4': 49, '6': 45, '8': 64, '10': 35, '12': 36, '16': 20,
      '0-5-rem': 1, '0-75-rem': 3, '1-rem': 5, // +1 @theme đợt 41
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-khoang-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

// Lát tiếp #1049 đợt 19 (26/12/2026): toàn bộ thành phần px trong khai báo
// margin/margin-* còn lại (CSS/style + inline style chuỗi JS của bản đồ) sang
// thang token --gtdd-khoang-* đúng giá trị cũ; margin 0/auto, cỡ em của
// markdown và mm in ấn giữ nguyên. Số lượt dùng token đợt 18 ở trên đã cộng
// phần margin tái dùng cùng token (1: +1, 2: +5, 4: +11, 6: +9, 8: +7, 16: +2).
describe('khoảng margin px theo token (#1049 đợt 19)', () => {
  it('token đợt 19 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-khoang-3': '3px',
      '--gtdd-khoang-5': '5px',
      '--gtdd-khoang-7': '7px',
      '--gtdd-khoang-14': '14px',
      '--gtdd-khoang-am-4': '-4px',
      '--gtdd-khoang-am-6': '-6px',
      '--gtdd-khoang-am-13': '-13px',
      '--gtdd-khoang-am-18': '-18px',
      '--gtdd-khoang-am-22': '-22px',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('toàn bộ src không còn margin px literal, qua token đợt 19 đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    expect(noiDung).not.toMatch(/margin(?:-[a-z]+)?:[^;}{"']*-?\d+px/)
    // 39 khai báo margin chứa px (15 file) = 47 lượt dùng token, trong đó
    // token mới đợt 19: 3/5/7/14px mỗi giá trị 1 chỗ, âm 4/18px 1 chỗ,
    // âm 6/13/22px 2 chỗ; phần còn lại tái dùng token đợt 18.
    const choDung: Record<string, number> = {
      '3': 19, '5': 23,
      'am-4': 5, 'am-6': 2, 'am-13': 2, 'am-18': 2, 'am-22': 2,
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-khoang-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

// Lát tiếp #1049 đợt 21 (26/12/2026): toàn bộ thành phần px trong khai báo
// vị trí top/left/right/bottom còn lại sang thang --gtdd-khoang-* và opacity
// lẻ sang thang --gtdd-do-mo-* đúng giá trị cũ; vị trí 0/auto/%/vh, mm in
// ấn, opacity 0/1 và lớp opacity-* của Tailwind giữ nguyên. Số lượt dùng
// token đợt 18/19 ở trên đã cộng phần vị trí tái dùng (3/5/6/14/16: +1,
// 4: +7, 8: +3, 10: +4, 12: +5, âm-4: +4, âm-18: +1).
describe('vị trí + độ mờ theo token (#1049 đợt 21)', () => {
  it('token đợt 21 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-khoang-9': '9px',
      '--gtdd-khoang-11': '11px',
      '--gtdd-khoang-40': '40px',
      '--gtdd-khoang-50': '50px',
      '--gtdd-khoang-116': '116px',
      '--gtdd-khoang-am-2': '-2px',
      '--gtdd-khoang-am-12': '-12px',
      '--gtdd-do-mo-30': '.3',
      '--gtdd-do-mo-40': '.4',
      '--gtdd-do-mo-45': '.45',
      '--gtdd-do-mo-50': '.5',
      '--gtdd-do-mo-60': '0.6',
      '--gtdd-do-mo-75': '.75',
            '--gtdd-khoang-20': '20px',
      '--gtdd-khoang-22': '22px',
      '--gtdd-khoang-24': '24px',
      '--gtdd-khoang-26': '26px',
      '--gtdd-khoang-36': '36px',
      '--gtdd-khoang-38': '38px',
            '--gtdd-khoang-60': '60px',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('toàn bộ src không còn padding px literal, qua token đợt 20 đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    expect(noiDung).not.toMatch(/(?:scroll-)?padding(?:-[a-z]+)?:[^;}{"']*\d+px/)
    // 116 khai báo padding chứa px (29 file) = 198 lượt dùng token, trong đó
    // token mới đợt 20: 9px 3 chỗ, 20/36/38/60px 1 chỗ, 22/24px 3 chỗ,
    // 26/40px 2 chỗ; phần còn lại tái dùng token đợt 18/19.
    const choDung: Record<string, number> = {
      '9': 8, '20': 4, '22': 4, '24': 5, '26': 8,
      '36': 4, '38': 5, '40': 12, '60': 1,
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-khoang-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})


describe('vị trí + độ mờ theo token (#1049 đợt 21)', () => {
  it('toàn bộ src không còn vị trí px / opacity lẻ literal, qua token đợt 21 đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    // 38 khai báo vị trí chứa px (11 file), trong đó token mới 40/âm-2
    // mỗi giá trị 2 chỗ, 9/11/50/116/âm-12 mỗi giá trị 1 chỗ; phần còn
    // lại tái dùng token đợt 18/19. Token 9/40 còn được padding đợt 20
    // dùng 3/2 chỗ nên tổng lượt dùng là 4/4.
    expect(noiDung).not.toMatch(/(?:^|[^-a-z])(?:top|left|right|bottom):[^;}{"']*-?\d+px/)
    // 8 khai báo opacity lẻ (6 file): 60/75 mỗi giá trị 2 chỗ,
    // 30/40/45/50 mỗi giá trị 1 chỗ; opacity 0/1 giữ nguyên.
    // Đợt 46 thêm lớp opacity-[var(--gtdd-do-mo-30)] ×3 và -50 ×1.
    // @keyframes pulse (đợt 51)/ping/bounce (đợt 53) là mặc định
    // Tailwind chép nguyên, khoá ở test đợt 51/53 nên loại khỏi quét.
    expect(noiDung
      .replace(/@keyframes (?:pulse|ping) \{[^}]*\}[^}]*\}/g, '')
      .replace(/@keyframes bounce \{[\s\S]*?\n\}/, ''))
      .not.toMatch(/opacity:\s*0?\.\d/)
    const choDung: Record<string, number> = {
      'khoang-9': 8, 'khoang-11': 1, 'khoang-40': 12,
      'khoang-116': 1, 'khoang-am-2': 3,
      'do-mo-30': 4, 'do-mo-40': 1, 'do-mo-45': 1,
      'do-mo-50': 3, 'do-mo-60': 2, 'do-mo-75': 2,
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

// Lát tiếp #1049 đợt 22 (26/12/2026): toàn bộ độ dày px trong khai báo
// border/border-top/right/bottom/left/border-width/outline/outline-offset
// còn lại sang thang --gtdd-khoang-* đúng giá trị cũ (thêm token 1.5px);
// viền 0/none, bo góc và mm in ấn giữ nguyên. Số lượt dùng token đợt 18/19
// ở trên đã cộng phần viền tái dùng (1: +75, 2: +11, 3: +2, 4/5/âm-4: +1).
describe('độ dày viền + outline theo token (#1049 đợt 22)', () => {
  it('token đợt 22 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    expect(mainCss).toContain('--gtdd-khoang-1-5: 1.5px;')
    expect(mainCss.split('--gtdd-khoang-1-5:').length - 1).toBe(1)
  })

  it('toàn bộ src không còn độ dày viền/outline px literal, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    expect(noiDung).not.toMatch(/\b(?:border(?:-(?:top|right|bottom|left|width))?|outline(?:-offset)?)\s*:[^;}{"']*-?\d+(?:\.\d+)?px/)
    // 84 khai báo (29 file) = 93 lượt dùng: 1px 75, 2px 11, 1.5/3px 2,
    // 4/5/âm-4px 1; token 1-5 là token mới duy nhất của đợt 22.
    expect(noiDung.split('var(--gtdd-khoang-1-5)').length - 1).toBe(2)
  })
})

// Lát tiếp #1049 đợt 23 (26/12/2026): toàn bộ thành phần px trong khai báo
// width/height còn lại (CSS/style, inline style cột lưới, cssText nút bản đồ,
// min()/calc() màn hẹp của bản đồ + max-width calc còn sót) sang thang
// --gtdd-khoang-* đúng giá trị cũ; kích thước 0/%/vw/vh, breakpoint
// @media/@container và min/max-width/height đã token hoá đợt 11–16 giữ
// nguyên. Số lượt dùng token đợt 18–21 ở trên đã cộng phần width/height tái
// dùng (4/6/10: +3, 9/12/14/26: +4, 16/20: +2, 22/24: +1, 36: +3, 38: +4,
// 40: +5).
describe('kích thước width/height theo token (#1049 đợt 23)', () => {
  it('token đợt 23 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-khoang-18': '18px',
      '--gtdd-khoang-30': '30px',
      '--gtdd-khoang-31': '31px',
      '--gtdd-khoang-32': '32px',
      '--gtdd-khoang-33': '33px',
      '--gtdd-khoang-34': '34px',
      '--gtdd-khoang-41': '41px',
      '--gtdd-khoang-42': '42px',
      '--gtdd-khoang-44': '44px',
      '--gtdd-khoang-52': '52px',
      '--gtdd-khoang-56': '56px',
      '--gtdd-khoang-64': '64px',
      '--gtdd-khoang-72': '72px',
      '--gtdd-khoang-76': '76px',
      '--gtdd-khoang-150': '150px',
      '--gtdd-khoang-232': '232px',
      '--gtdd-khoang-270': '270px',
      '--gtdd-khoang-300': '300px',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('toàn bộ src không còn width/height px literal, qua token đợt 23 đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    // breakpoint @media/@container (max-width: …px) không phải khai báo
    expect(noiDung).not.toMatch(/(?<![-\w(])(?:width|height|max-width)\s*:[^;}{"']*\d+px/)
    // 99 khai báo (18 file) = 100 lượt dùng token, trong đó token mới đợt 23:
    // 18px 6 chỗ, 30/32/34px 7, 31/44px 5, 33/72/76/150px 2, 41/270px 3,
    // 42/52/56/64/232/300px 1; phần còn lại tái dùng token đợt 18–21.
    const choDung: Record<string, number> = {
      '18': 7, '30': 7, '31': 6, '32': 12, '33': 3,
      '41': 3, '42': 1, '44': 6,
      '72': 2, '76': 2, '150': 2, '232': 1, '270': 3, '300': 1,
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-khoang-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

// Lát tiếp #1049 đợt 24 (26/12/2026): toàn bộ thành phần px trong khai báo
// line-height/box-shadow/flex-basis còn lại sang thang --gtdd-khoang-* và cỡ
// chữ px trong font: shorthand sang thang --gtdd-co-chu-* đúng giá trị cũ
// (thêm cỡ chữ 9/11px, âm 1/3px); line-height không đơn vị, box-shadow
// none/token bóng sẵn có, font: inherit và mm in ấn giữ nguyên. Số lượt
// dùng token đợt 17–23 ở trên đã cộng phần đợt 24 tái dùng.
describe('line-height/bóng/flex-basis/font theo token (#1049 đợt 24)', () => {
  it('token đợt 24 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-co-chu-9': '9px',
      '--gtdd-co-chu-11': '11px',
      '--gtdd-khoang-am-1': '-1px',
      '--gtdd-khoang-am-3': '-3px',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('toàn bộ src không còn px literal ở 4 thuộc tính, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    expect(noiDung).not.toMatch(/\b(?:line-height|box-shadow|flex-basis|font)\s*:[^;}{"'\n]*-?\d+(?:\.\d+)?px/)
    // 49 khai báo (9 file nguồn): line-height 15, box-shadow 19,
    // flex-basis 1, font shorthand 14 = 49 lượt dùng token, trong đó
    // token mới đợt 24: cỡ chữ 9px 1 chỗ, 11px 2, âm-1px 2, âm-3px 1;
    // phần còn lại tái dùng token đợt 17–23 (đã cộng vào số khoá ở trên).
    const choDung: Record<string, number> = {
      'co-chu-9': 1, 'co-chu-11': 2, 'khoang-am-1': 3, 'khoang-am-3': 1,
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

// Lát tiếp #1049 đợt 25 (26/12/2026): literal px còn lại trong khai báo
// CSS/style (blur/text-shadow/gạch chân/vertical-align/bo góc từng góc/
// flex shorthand/bề rộng cột ngày/arbitrary Tailwind) sang token đúng giá
// trị cũ (thêm 240/250px); breakpoint @media/@container, canvas/đo chữ JS
// và mm in ấn giữ nguyên. Số lượt dùng token đợt 18–24 ở trên đã cộng
// phần đợt 25 tái dùng (khoang-1, khoang-3, khoang-12, khoang-18, khoang-am-1).
describe('literal px còn lại theo token (#1049 đợt 25)', () => {
  it('token đợt 25 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-khoang-240': '240px',
      '--gtdd-khoang-250': '250px',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('toàn bộ src không còn px literal ở nhóm đợt 25, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    expect(noiDung).not.toMatch(/blur\(\d+(?:\.\d+)?px\)/)
    expect(noiDung).not.toMatch(/\b(?:text-shadow|text-decoration-thickness|vertical-align|border-(?:top|bottom)-(?:left|right)-radius)\s*:[^;}{"'\n]*-?\d+(?:\.\d+)?px/)
    expect(noiDung).not.toMatch(/\bflex\s*:\s*\d+\s+\d+\s+-?\d+(?:\.\d+)?px/)
    expect(noiDung).not.toMatch(/\[[^\]]*\d+(?:\.\d+)?px/)
    // 24 lượt dùng token (9 file nguồn): blur 6, text-shadow 2, gạch chân 1,
    // vertical-align 2, bo góc từng góc 8, flex shorthand 1, cột ngày 1,
    // arbitrary Tailwind 3; token mới đợt 25: 240px 2 chỗ, 250px 1;
    // phần còn lại tái dùng token sẵn có.
    const choDung: Record<string, number> = {
      'khoang-240': 0, 'khoang-250': 1,
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

// Lát tiếp #1049 đợt 26 (26/12/2026): toàn bộ literal rem/em còn lại trong
// khai báo CSS/style/inline/arbitrary Tailwind sang thang --gtdd-khoang-*
// và --gtdd-co-chu-* đúng giá trị cũ; định nghĩa token cũ và chú thích giữ
// nguyên. Số lượt dùng token rem đợt 18 ở trên đã cộng phần đợt 26 tái
// dùng (0-75-rem +1, 1-rem +3).
describe('literal rem/em theo token (#1049 đợt 26)', () => {
  it('token đợt 26 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-khoang-0-375-rem': '.375rem',
      '--gtdd-khoang-1-5-rem': '1.5rem',
      '--gtdd-khoang-2-rem': '2rem',
      '--gtdd-khoang-10-rem': '10rem',
      '--gtdd-khoang-13-rem': '13rem',
      '--gtdd-khoang-15-rem': '15rem',
      '--gtdd-co-chu-1-1-rem': '1.1rem',
      '--gtdd-co-chu-1-25-rem': '1.25rem',
      '--gtdd-co-chu-1-4-rem': '1.4rem',
      '--gtdd-khoang-am-0-02-em': '-0.02em',
      '--gtdd-khoang-0-04-em': '.04em',
      '--gtdd-khoang-0-06-em': '.06em',
      '--gtdd-khoang-0-15-em': '0.15em',
      '--gtdd-khoang-0-3-em': '0.3em',
      '--gtdd-khoang-0-35-em': '0.35em',
      '--gtdd-khoang-0-4-em': '0.4em',
      '--gtdd-khoang-0-5-em': '0.5em',
      '--gtdd-khoang-0-6-em': '0.6em',
      '--gtdd-khoang-0-7-em': '0.7em',
      '--gtdd-khoang-0-8-em': '0.8em',
      '--gtdd-khoang-1-em': '1em',
      '--gtdd-khoang-1-2-em': '1.2em',
      '--gtdd-khoang-1-4-em': '1.4em',
      '--gtdd-khoang-1-5-em': '1.5em',
      '--gtdd-khoang-2-em': '2em',
      '--gtdd-co-chu-0-91-em': '.91em',
      '--gtdd-co-chu-0-92-em': '0.92em',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('toàn bộ src không còn rem/em literal ngoài định nghĩa token/chú thích, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    // Bỏ định nghĩa token (--gtdd-…/--ui-radius: …rem/em;) và chú thích trước khi rà
    const sach = noiDung
      .replace(/--(?:gtdd-[a-z0-9-]+|ui-radius):\s*-?[\d.]+(?:rem|em);/g, '')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/^\s*\/\/.*$/gm, '')
    expect(sach).not.toMatch(/-?\d*\.?\d+(?:rem|em)\b/)
    // 43 lượt dùng token (11 file nguồn): đệm vỏ trang 5, markdown 19,
    // giãn chữ 3, nhãn bản đồ 1, cột lịch sử 1, hướng dẫn 7, flex rà
    // soát OCR 2, calc sổ theo dõi 5; token mới đợt 26 như dưới, phần
    // còn lại tái dùng token rem đợt 18 (đã cộng vào số khoá ở trên).
    const choDung: Record<string, number> = {
      'khoang-0-375-rem': 5, 'khoang-1-5-rem': 2, 'khoang-2-rem': 2, // +1 @theme đợt 41
      'khoang-10-rem': 1, 'khoang-13-rem': 1, 'khoang-15-rem': 1,
      'co-chu-1-1-rem': 1, 'co-chu-1-25-rem': 2, // +1 @theme đợt 41 'co-chu-1-4-rem': 0,
      'khoang-am-0-02-em': 1, 'khoang-0-04-em': 0, 'khoang-0-06-em': 1,
      'khoang-0-15-em': 1, 'khoang-0-3-em': 1, 'khoang-0-35-em': 0,
      'khoang-0-4-em': 3, 'khoang-0-5-em': 2, 'khoang-0-6-em': 2,
      'khoang-0-7-em': 0, 'khoang-0-8-em': 1, 'khoang-1-em': 2,
      'khoang-1-2-em': 1, 'khoang-1-4-em': 2, 'khoang-1-5-em': 1,
      'khoang-2-em': 0, 'co-chu-0-91-em': 1, 'co-chu-0-92-em': 2,
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

// Lát tiếp #1049 đợt 27 (26/12/2026): toàn bộ literal viewport vh/vw/dvh
// còn lại trong khai báo CSS/chuỗi chiều cao/calc sang thang
// --gtdd-khoang-* đúng giá trị cũ, kèm px trong cùng calc; chú thích giữ
// nguyên.
describe('literal viewport theo token (#1049 đợt 27)', () => {
  it('token đợt 27 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-khoang-45-vh': '45vh', '--gtdd-khoang-55-vh': '55vh',
      '--gtdd-khoang-60-vh': '60vh', '--gtdd-khoang-62-vh': '62vh',
      '--gtdd-khoang-72-vh': '72vh', '--gtdd-khoang-78-vh': '78vh',
      '--gtdd-khoang-85-vh': '85vh', '--gtdd-khoang-100-vh': '100vh',
      '--gtdd-khoang-30-vw': '30vw', '--gtdd-khoang-100-vw': '100vw',
      '--gtdd-khoang-100-dvh': '100dvh', '--gtdd-khoang-220': '220px',
      '--gtdd-khoang-292': '292px', '--gtdd-khoang-320': '320px',
      '--gtdd-khoang-430': '430px', '--gtdd-khoang-490': '490px',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('toàn bộ src không còn vh/vw/dvh literal ngoài định nghĩa token/chú thích, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    const sach = noiDung
      .replace(/--gtdd-[a-z0-9-]+:\s*-?[\d.]+(?:vh|vw|dvh);/g, '')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/<!--[\s\S]*?-->/g, '')
      .replace(/^\s*\/\/.*$/gm, '')
    expect(sach).not.toMatch(/-?\d*\.?\d+(?:vh|vw|dvh)\b/)
    // 34 lượt dùng token (12 file nguồn): bản đồ toàn màn hình 13, ký
    // toàn màn 3, chuỗi chiều cao bảng/khối chia 8, khung xem/tiếp
    // nhận/nhập đơn 5, calc kèm px 5.
    const choDung: Record<string, number> = {
      'khoang-45-vh': 2, 'khoang-55-vh': 2, 'khoang-60-vh': 3,
      'khoang-62-vh': 1, 'khoang-72-vh': 2, 'khoang-78-vh': 1,
      'khoang-85-vh': 1, 'khoang-100-vh': 6, // +1 token tờ Chỉ in CCCD #1767 'khoang-30-vw': 2,
      'khoang-100-vw': 7, 'khoang-100-dvh': 2, 'khoang-220': 1,
      'khoang-292': 1, 'khoang-320': 2, 'khoang-430': 1,
      'khoang-490': 1,
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

// Lát tiếp #1049 đợt 28 (26/12/2026): toàn bộ literal phần trăm còn lại
// trong khai báo CSS/chuỗi rộng cột/color-mix/gradient/calc sang thang
// --gtdd-khoang-*-phan-tram đúng giá trị cũ; độ sáng oklch trong định
// nghĩa màu và chú thích giữ nguyên.
describe('literal phần trăm theo token (#1049 đợt 28)', () => {
  it('token đợt 28 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-khoang-7-5-phan-tram': '7.5%',
      '--gtdd-khoang-8-phan-tram': '8%',
      '--gtdd-khoang-9-phan-tram': '9%',
      '--gtdd-khoang-10-phan-tram': '10%',
      '--gtdd-khoang-11-5-phan-tram': '11.5%',
      '--gtdd-khoang-12-phan-tram': '12%',
      '--gtdd-khoang-13-phan-tram': '13%',
      '--gtdd-khoang-14-phan-tram': '14%',
      '--gtdd-khoang-15-phan-tram': '15%',
      '--gtdd-khoang-17-phan-tram': '17%',
      '--gtdd-khoang-20-phan-tram': '20%',
      '--gtdd-khoang-22-phan-tram': '22%',
      '--gtdd-khoang-25-phan-tram': '25%',
      '--gtdd-khoang-28-phan-tram': '28%',
      '--gtdd-khoang-35-phan-tram': '35%',
      '--gtdd-khoang-38-phan-tram': '38%',
      '--gtdd-khoang-46-phan-tram': '46%',
      '--gtdd-khoang-50-phan-tram': '50%',
      '--gtdd-khoang-100-phan-tram': '100%',
      '--gtdd-khoang-am-50-phan-tram': '-50%',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('toàn bộ src không còn % literal ngoài định nghĩa token/màu/chú thích, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    const sach = noiDung
      // Mốc % của @keyframes pulse (đợt 51)/ping/bounce (đợt 53) là
      // bộ chọn keyframe, không phải literal kích thước; khoá ở
      // test đợt 51/53.
      .replace(/@keyframes (?:pulse|ping) \{[^}]*\}[^}]*\}/g, '')
      .replace(/@keyframes bounce \{[\s\S]*?\n\}/, '')
      .replace(/--gtdd-[a-z0-9-]+:\s*-?[\d.]+%;/g, '')
      .replace(/oklch\([^)]*\)/g, '')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/<!--[\s\S]*?-->/g, '')
      .replace(/^\s*\/\/.*$/gm, '')
    expect(sach).not.toMatch(/-?\d*\.?\d+%/)
    // 87 lượt dùng token (27 file nguồn): bề rộng/cao 100% là phần lớn,
    // còn lại vị trí/translate, color-mix, gradient, rộng cột, calc.
    const choDung: Record<string, number> = {
      'khoang-7-5-phan-tram': 1, 'khoang-8-phan-tram': 2,
      'khoang-9-phan-tram': 2, 'khoang-10-phan-tram': 2,
      'khoang-11-5-phan-tram': 1, 'khoang-12-phan-tram': 3,
      'khoang-13-phan-tram': 2, 'khoang-14-phan-tram': 1,
      'khoang-15-phan-tram': 1, 'khoang-17-phan-tram': 1,
      'khoang-20-phan-tram': 1, 'khoang-22-phan-tram': 2,
      'khoang-25-phan-tram': 2, 'khoang-28-phan-tram': 2,
      'khoang-35-phan-tram': 1, 'khoang-38-phan-tram': 1,
      'khoang-46-phan-tram': 1, 'khoang-50-phan-tram': 12,
      'khoang-100-phan-tram': 46, // +1 token tờ Chỉ in CCCD #1767 'khoang-am-50-phan-tram': 3,
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

// Lát tiếp #1049 đợt 29 (26/12/2026): toàn bộ literal mm in ấn còn lại
// (trang in bản đồ #in-ban-do) sang thang --gtdd-khoang-*-mm và
// --gtdd-co-chu-*-mm đúng giá trị cũ; chú thích giữ nguyên.
describe('literal mm in ấn theo token (#1049 đợt 29)', () => {
  it('token đợt 29 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-khoang-am-3000-mm': '-3000mm',
      '--gtdd-khoang-0-3-mm': '.3mm',
      '--gtdd-khoang-1-mm': '1mm',
      '--gtdd-khoang-1-5-mm': '1.5mm',
      '--gtdd-khoang-1-6-mm': '1.6mm',
      '--gtdd-khoang-2-5-mm': '2.5mm',
      '--gtdd-khoang-4-mm': '4mm',
      '--gtdd-khoang-9-mm': '9mm',
      '--gtdd-co-chu-3-2-mm': '3.2mm',
      '--gtdd-co-chu-6-mm': '6mm',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('toàn bộ src không còn mm literal ngoài định nghĩa token/chú thích, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    const sach = noiDung
      .replace(/--gtdd-[a-z0-9-]+:\s*-?[\d.]+mm;/g, '')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/<!--[\s\S]*?-->/g, '')
      .replace(/^\s*\/\/.*$/gm, '')
    expect(sach).not.toMatch(/-?\d*\.?\d+mm\b/)
    // 19 lượt dùng token, toàn bộ ở ban-do.css phần in #in-ban-do.
    const choDung: Record<string, number> = {
      'khoang-am-3000-mm': 1, 'khoang-0-3-mm': 2, 'khoang-1-mm': 3,
      'khoang-1-5-mm': 3, 'khoang-1-6-mm': 1, 'khoang-2-5-mm': 1,
      'khoang-4-mm': 4, 'khoang-9-mm': 1,
      'co-chu-3-2-mm': 2, 'co-chu-6-mm': 1,
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

// Lát tiếp #1049 đợt 30 (26/12/2026): canvas/đo chữ JS không đọc var() CSS —
// phông/kích thước nhãn bản đồ và đo cột lưới thành hằng số JS đúng giá trị cũ.
// Breakpoint @media/@container giữ literal: điều kiện CSS không nhận var().
describe('token canvas/đo chữ JS (#1049 đợt 30)', () => {
  const banDo = doc('src', 'components', 'chung', 'ban-do', 'ban-do-leaflet.ts')
  const cotLuoi = doc('src', 'components', 'ra_soat_ocr', 'cot-luoi.ts')

  it('hằng số canvas bản đồ khai đúng giá trị cũ và được dùng', () => {
    for (const khai of [
      "const PHONG_SO_THUA = 'bold 11px sans-serif'",
      "const PHONG_TEN_CHU = '10px sans-serif'",
      'const PHONG_NHAN_TO = \'600 11px "Segoe UI", sans-serif\'',
      "const PHONG_XU_DONG = 'italic 600 12px sans-serif'",
      'const DO_VIEN_NHAN = 3', 'const LE_NHAN_TO = 7',
      'const CAO_NHAN = 18', 'const BO_GOC_NHAN_TO = 8',
      'const CO_CHU_XU_DONG = 12',
    ]) expect(banDo).toContain(khai)
    expect(banDo).not.toMatch(/ctx\.font = '/)
    expect(banDo).not.toContain('ctx.lineWidth = 3')
    expect(banDo).toContain('ctx.font = PHONG_SO_THUA')
    expect(banDo).toContain('ctx.measureText(nhanTo).width / 2 + LE_NHAN_TO')
  })

  it('hằng số đo chữ/cột lưới khai đúng giá trị cũ và được dùng', () => {
    for (const khai of [
      'const PHONG_DO_CHU = \'13px system-ui, "Segoe UI", sans-serif\'',
      'const RONG_KY_TU_DU_PHONG = 7.5',
      'const RONG_COT_TOI_THIEU = 40', 'const RONG_COT_TOI_DA = 800',
      'const RONG_TEN_DOC_MAC_DINH = 150', 'const RONG_DONG_DOC_MAC_DINH = 180',
    ]) expect(cotLuoi).toContain(khai)
    expect(cotLuoi).not.toContain("doChu.font = '")
    expect(cotLuoi).toContain('doChu.font = PHONG_DO_CHU')
  })
})

// Lát tiếp #1049 đợt 31 (26/12/2026): toàn bộ font-weight số còn lại
// trong CSS/inline sang thang --gtdd-dam-* đúng giá trị cũ;
// font-weight normal/bold và thuộc tính SVG (in-to.ts) giữ nguyên.
describe('độ đậm chữ theo token (#1049 đợt 31)', () => {
  it('token đợt 31 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-dam-400': '400', '--gtdd-dam-500': '500',
      '--gtdd-dam-600': '600', '--gtdd-dam-700': '700',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('toàn bộ src không còn font-weight số literal, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    const sach = noiDung
      .replace(/--gtdd-[a-z0-9-]+:\s*\d+;/g, '')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/<!--[\s\S]*?-->/g, '')
      .replace(/^\s*\/\/.*$/gm, '')
    expect(sach).not.toMatch(/font-weight:\s*\d/)
    // 50 lượt dùng token (16 file nguồn): 400×5, 500×20, 600×24, 700×1.
    const choDung: Record<string, number> = {
      'dam-400': 5, 'dam-500': 19, 'dam-600': 27, 'dam-700': 6, // +1 @theme đợt 41
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

describe('góc/tỉ lệ/nét + hex in bản đồ theo token (#1049 đợt 32)', () => {
  it('token đợt 32 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-goc-90': '90deg', '--gtdd-ti-le-anh': '3 / 4',
      '--gtdd-ti-le-ky': '3 / 1', '--gtdd-net-bieu-tuong': '2',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('CSS ngoài main.css không còn hex trắng/đen, src không còn góc/tỉ lệ/nét literal', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    const sach = noiDung
      .replace(/--gtdd-[a-z0-9-]+:[^;]+;/g, '')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/<!--[\s\S]*?-->/g, '')
      .replace(/^\s*\/\/.*$/gm, '')
    expect(sach).not.toMatch(/\b90deg\b/)
    expect(sach).not.toMatch(/aspect-ratio:\s*\d/)
    expect(sach).not.toMatch(/stroke-width:\s*\d/)
    const css = tep.filter(f => f.endsWith('.css') && !f.endsWith('assets/main.css'))
      .map(f => doc('src', ...f.split('/'))).join('\n')
      .replace(/\/\*[\s\S]*?\*\//g, '')
    expect(css).not.toMatch(/#fff\b|#000\b/)
    // Lượt dùng token đợt 32: goc-90×2, ti-le-anh×1, ti-le-ky×1, net-bieu-tuong×4;
    // in bản đồ + tờ xem trước Chỉ in CCCD (#1767) qua token sẵn nen-giay/den (tổng toàn src 9/6).
    const choDung: Record<string, number> = {
      'goc-90': 2, 'ti-le-anh': 1, 'ti-le-ky': 1, 'net-bieu-tuong': 4,
      'nen-giay': 9, 'den': 6,
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

describe('phần lưới fr + chiều cao dòng theo token (#1049 đợt 33)', () => {
  it('token đợt 33 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-phan-1': '1fr', '--gtdd-phan-1-4': '1.4fr',
      '--gtdd-phan-2': '2fr', '--gtdd-phan-2-8': '2.8fr',
      '--gtdd-phan-3': '3fr', '--gtdd-phan-5': '5fr',
      '--gtdd-dong-1-15': '1.15', '--gtdd-dong-1-2': '1.2',
      '--gtdd-dong-1-3': '1.3', '--gtdd-dong-1-35': '1.35',
      '--gtdd-dong-1-4': '1.4', '--gtdd-dong-1-5': '1.5',
      '--gtdd-dong-1-6': '1.6', '--gtdd-dong-1-7': '1.7',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('toàn bộ src không còn fr/line-height không đơn vị literal, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    const sach = noiDung
      .replace(/--gtdd-[a-z0-9-]+:[^;]+;/g, '')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/<!--[\s\S]*?-->/g, '')
      .replace(/^\s*\/\/.*$/gm, '')
    // fr tính từ dữ liệu (${w}fr ở FormDong) không có chữ số đứng trước, giữ nguyên.
    expect(sach).not.toMatch(/[0-9](?:\.[0-9]+)?fr/)
    expect(sach).not.toMatch(/line-height:\s*1\.\d/)
    const choDung: Record<string, number> = {
      'phan-1': 32, // 15 tới đợt 48 + 17 token lưới cột/hàng đợt 56 'phan-1-4': 2, 'phan-2': 1, 'phan-2-8': 1,
      'phan-3': 1, 'phan-5': 1,
      'dong-1-15': 1, 'dong-1-2': 11, 'dong-1-3': 2, 'dong-1-35': 5,
      'dong-1-4': 1, 'dong-1-5': 2, 'dong-1-6': 1, 'dong-1-7': 0, // +1 @theme đợt 52
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

// Flex shorthand số, grid-column span/toàn hàng, filter nền bản đồ tối,
// stroke-dasharray và order -1 còn lại sang token đúng giá trị cũ;
// flex kèm var() bề rộng, flex none/auto, flex-shrink 0 và lớp
// Tailwind flex-*/col-span-* giữ nguyên.
describe('flex/span lưới/lọc/nét đứt theo token (#1049 đợt 34)', () => {
  it('token đợt 34 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-gian-1': '1', '--gtdd-gian-day': '1 1 0',
      '--gtdd-gian-tu-nhien': '1 1 auto', '--gtdd-khong-gian-tu-nhien': '0 0 auto',
      '--gtdd-cot-toan-hang': '1 / -1', '--gtdd-cot-span-2': 'span 2 / span 2',
      '--gtdd-cot-span-4': 'span 4 / span 4', '--gtdd-cot-span-6': 'span 6 / span 6',
      '--gtdd-loc-nen-ban-do-toi': 'brightness(.72) contrast(1.05) saturate(.82)',
      '--gtdd-net-dut-ve': '6 4', '--gtdd-thu-tu-truoc': '-1',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('toàn bộ src không còn flex/span/filter/nét đứt/order literal, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    const sach = noiDung
      .replace(/--gtdd-[a-z0-9-]+:[^;]+;/g, '')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/<!--[\s\S]*?-->/g, '')
      .replace(/^\s*\/\/.*$/gm, '')
    // flex kèm var() bề rộng (0 0 var(--dl-rong…), 1 1 var(--gtdd-khoang-56)) giữ nguyên.
    expect(sach).not.toMatch(/(?<![-\w])flex:\s*[01](?:\s*[01](?:\s+(?:0|auto))?)?;/)
    expect(sach).not.toMatch(/grid-column:\s*(?:\d|span)/)
    expect(sach).not.toMatch(/filter:\s*brightness/)
    expect(sach).not.toMatch(/stroke-dasharray:\s*\d/)
    expect(sach).not.toMatch(/(?<![-\w])order:\s*-?\d/)
    const choDung: Record<string, number> = {
      'gian-1': 4, 'gian-day': 7, 'gian-tu-nhien': 1, 'khong-gian-tu-nhien': 1,
      'cot-toan-hang': 2, 'cot-span-2': 1, 'cot-span-4': 1, 'cot-span-6': 1,
      'loc-nen-ban-do-toi': 1, 'net-dut-ve': 1, 'thu-tu-truoc': 1,
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

// Flex none, flex kèm token bề rộng 56, flex-shrink 0 và opacity 0/1
// còn lại sang token đúng giá trị cũ; flex kèm biến cục bộ --dl-rong
// (CotTheoNgay) và lớp Tailwind flex-*/opacity-* giữ nguyên.
describe('flex none/co + độ mờ biên theo token (#1049 đợt 35)', () => {
  it('token đợt 35 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-khong-gian': 'none',
      '--gtdd-gian-56': '1 1 var(--gtdd-khoang-56)',
      '--gtdd-khong-co': '0',
      '--gtdd-do-mo-0': '0', '--gtdd-do-mo-100': '1',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('toàn bộ src không còn flex none/co/opacity biên literal, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    const sach = noiDung
      .replace(/--gtdd-[a-z0-9-]+:[^;]+;/g, '')
      // @keyframes ping (đợt 53) opacity: 0 là mặc định Tailwind
      // chép nguyên, khoá ở test đợt 53 nên loại khỏi quét.
      .replace(/@keyframes ping \{[^}]*\}[^}]*\}/, '')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/<!--[\s\S]*?-->/g, '')
      .replace(/^\s*\/\/.*$/gm, '')
    // flex 0 0 var(--dl-rong…) biến cục bộ giữ nguyên.
    expect(sach).not.toMatch(/(?<![-\w])flex:\s*(?:none|auto)\b/)
    expect(sach).not.toMatch(/(?<![-\w])flex:\s*1 1 var\(--gtdd-khoang-56\)/)
    expect(sach).not.toMatch(/flex-shrink:\s*\d/)
    expect(sach).not.toMatch(/opacity:\s*[01];/)
    const choDung: Record<string, number> = {
      'khong-gian': 12, 'gian-56': 1, 'khong-co': 1,
      'do-mo-0': 3, 'do-mo-100': 2,
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

// Kích thước tối thiểu + đệm/lề 0 còn lại sang token đúng giá trị cũ;
// shorthand padding/margin kèm var()/auto và literal 0 vị trí/border
// giữ nguyên.
describe('kích thước tối thiểu + đệm/lề 0 theo token (#1049 đợt 36)', () => {
  it('token đợt 36 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    expect(mainCss).toContain('--gtdd-khoang-0: 0;')
    expect(mainCss.split('--gtdd-khoang-0:').length - 1).toBe(1)
  })

  it('toàn bộ src không còn min-width/min-height/padding/margin 0 literal, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    const sach = noiDung
      .replace(/--gtdd-[a-z0-9-]+:[^;]+;/g, '')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/<!--[\s\S]*?-->/g, '')
      .replace(/^\s*\/\/.*$/gm, '')
    expect(sach).not.toMatch(/(?<![-\w])(?:min-width|min-height|padding|margin): 0;/)
    // min-width 17 + min-height 10 + padding 15 + margin 6 = 48 lượt đợt 36,
    // cộng 71 lượt vị trí/viền đợt 37, 153 lượt shorthand đợt 38
    // = 275 lượt qua token (thêm 3 lượt đợt 39: gradient thước in 1 + flex CotTheoNgay 2).
    expect(noiDung.split('var(--gtdd-khoang-0)').length - 1).toBe(264)
  })
})


// Literal 0 đơn vị trí/viền còn lại sang token --gtdd-khoang-0 sẵn có
// đúng giá trị cũ; shorthand nhiều thành phần (inset/padding/margin/
// border-width/border-radius kèm var()/auto) và transform-origin 0 0
// giữ nguyên.
describe('vị trí/viền 0 theo token (#1049 đợt 37)', () => {
  it('token --gtdd-khoang-0 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    expect(mainCss).toContain('--gtdd-khoang-0: 0;')
    expect(mainCss.split('--gtdd-khoang-0:').length - 1).toBe(1)
  })

  it('toàn bộ src không còn vị trí/viền 0 literal đơn, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    const sach = noiDung
      .replace(/--gtdd-[a-z0-9-]+:[^;]+;/g, '')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/<!--[\s\S]*?-->/g, '')
      .replace(/^\s*\/\/.*$/gm, '')
    expect(sach).not.toMatch(/(?<![-\w])(?:top|right|bottom|left|inset|border|border-radius|border-spacing|border-right|border-bottom|border-top|border-left|outline|margin-top|margin-bottom|margin-left|margin-right|width|height): 0(?: !important)?;/)
    // top 12 + border-radius 12 + border 8 + inset 8 + right 7 + left 7
    // + bottom 5 + border-spacing 3 + margin-top 2 + outline 2
    // + margin-bottom/margin-left/border-right/border-bottom/width 1 mỗi loại
    // = 71 lượt đợt 37, cộng 48 lượt đợt 36, 153 lượt shorthand đợt 38
    // = 275 lượt qua token (thêm 3 lượt đợt 39: gradient thước in 1 + flex CotTheoNgay 2).
    expect(noiDung.split('var(--gtdd-khoang-0)').length - 1).toBe(264)
  })
})


// Thành phần 0 trong shorthand còn lại (padding/margin/box-shadow/
// border-width/border-radius/inset/transform-origin kèm var()/auto)
// sang token --gtdd-khoang-0 sẵn có đúng giá trị cũ; @page margin: 0
// trong chuỗi in (in-to.ts, không chắc var() ăn ở @page), minmax(0, ...)
// lưới, flex 0 0 var cục bộ, font/animation/background giữ nguyên.
describe('shorthand 0 theo token (#1049 đợt 38)', () => {
  it('token --gtdd-khoang-0 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    expect(mainCss).toContain('--gtdd-khoang-0: 0;')
    expect(mainCss.split('--gtdd-khoang-0:').length - 1).toBe(1)
  })

  it('toàn bộ src không còn thành phần 0 literal trong shorthand, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|ts|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    const sach = noiDung
      .replace(/--gtdd-[a-z0-9-]+:[^;]+;/g, '')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/<!--[\s\S]*?-->/g, '')
      .replace(/^\s*\/\/.*$/gm, '')
    expect(sach).not.toMatch(/(?<![-\w])(?:padding|margin|box-shadow|border-width|border-radius|inset|transform-origin):(?:var\([^)]*\)|[^;{},()])*(?<![\w.-])0(?![\w.])(?:var\([^)]*\)|[^;{},()])*;/)
    // box-shadow 49 + padding 34 + margin 29 + border-width 18
    // + inset 15 + transform-origin 6 + border-radius 2
    // = 153 lượt đợt 38, cộng 119 lượt đợt 36/37 = 275 lượt qua token (thêm 3 lượt đợt 39: gradient thước in 1 + flex CotTheoNgay 2).
    expect(noiDung.split('var(--gtdd-khoang-0)').length - 1).toBe(264)
  })
})


// Họ chữ/đậm/dòng trong font shorthand + font-family còn lại, bo góc
// ô nhập calc theo --ui-radius, nền kính in rgba .9, gradient/flex 0,
// lặp animation và leading-[1.3] sang token đúng giá trị cũ; chuỗi
// font canvas JS (ban-do-leaflet, cot-luoi) và font: inherit giữ nguyên.
describe('họ chữ/font shorthand theo token (#1049 đợt 39)', () => {
  it('token đợt 39 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-phong-giao-dien': 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif',
      '--gtdd-phong-he-thong': 'system-ui, "Segoe UI", sans-serif',
      '--gtdd-phong-segoe': '"Segoe UI", sans-serif',
      '--gtdd-phong-segoe-arial': '"Segoe UI", Arial, sans-serif',
      '--gtdd-phong-sans': 'sans-serif',
      '--gtdd-phong-mono': 'Consolas, "Cascadia Mono", monospace',
      '--gtdd-phong-log': 'ui-monospace, Consolas, monospace',
      '--gtdd-bo-goc-o-nhap': 'calc(var(--ui-radius) * 1.5)',
      '--gtdd-nen-kinh-in': 'rgba(255,255,255,.9)',
      '--gtdd-lap-1': '1',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('CSS/Vue không còn họ chữ/đậm/dòng literal trong font, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    const sach = noiDung
      .replace(/--gtdd-[a-z0-9-]+:[^;]+;/g, '')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/<!--[\s\S]*?-->/g, '')
      .replace(/^\s*\/\/.*$/gm, '')
    expect(sach).not.toMatch(/"Segoe UI"|Consolas|font: (?:bold|italic \d|\d)|font-weight: bold|\/1\.(?:2|35) |calc\(var\(--ui-radius\)|background: rgba\(255,255,255,\.9\)|leading-\[1\.3\]|ease-out 1;|flex: 0 0/)
    const choDung: Record<string, number> = {
      'phong-giao-dien': 1, 'phong-he-thong': 2, 'phong-segoe': 9,
      'phong-segoe-arial': 1, 'phong-sans': 4, 'phong-mono': 1,
      'phong-log': 1, 'bo-goc-o-nhap': 2, 'nen-kinh-in': 2, 'lap-1': 1, // +1 giảm chuyển động đợt 40
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})


// Lưới repeat/minmax còn lại, thời lượng giảm chuyển động và alias
// --ui-primary/bg/text/border sang token --gtdd-* cùng giá trị sáng/tối;
// breakpoint @media/@container giữ literal vì điều kiện CSS không
// nhận var(); màu trạng thái --ui-success/warning/error/info và
// --ui-text-dimmed alias sang token --gtdd-* ở đợt 42.
describe('lưới repeat/minmax + alias --ui theo token (#1049 đợt 40)', () => {
  it('token đợt 40 khai đúng giá trị cũ, một lần (không bản tối riêng)', () => {
    const token: Record<string, string> = {
      '--gtdd-luoi-1': 'minmax(0, var(--gtdd-phan-1))',
      '--gtdd-luoi-2': 'repeat(2, minmax(0, var(--gtdd-phan-1)))',
      '--gtdd-luoi-3': 'repeat(3, minmax(0, var(--gtdd-phan-1)))',
      '--gtdd-luoi-3-deu': 'repeat(3, var(--gtdd-phan-1))',
      '--gtdd-luoi-lich-su': 'var(--gtdd-khoang-10-rem) minmax(0, var(--gtdd-phan-1)) auto',
      '--gtdd-luoi-tu-dong': 'auto auto',
      '--gtdd-khoang-4-5-rem': '4.5rem',
      '--gtdd-thoi-luong-giam-chuyen-dong': '.01ms',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
    // Alias --ui-* chính: sáng và tối cùng trỏ token --gtdd-* tương ứng.
    for (const [ui, gtdd] of [['primary', 'chinh'], ['bg', 'nen'], ['text', 'chu'], ['border', 'vien']])
      expect(mainCss.split(`--ui-${ui}: var(--gtdd-${gtdd});`).length - 1, ui).toBe(2)
  })

  it('CSS/Vue không còn repeat/minmax/giảm chuyển động literal, qua token đúng số chỗ', () => {
    const tep = (readdirSync(join(__dirname, '..', 'src'), { recursive: true }) as string[])
      .map(f => f.replaceAll('\\', '/')).filter(f => /\.(vue|css)$/.test(f))
    expect(tep.length).toBeGreaterThan(50)
    const noiDung = tep.map(f => doc('src', ...f.split('/'))).join('\n')
    const sach = noiDung
      .replace(/--gtdd-[a-z0-9-]+:[^;]+;/g, '')
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/<!--[\s\S]*?-->/g, '')
      .replace(/^\s*\/\/.*$/gm, '')
    expect(sach).not.toMatch(/grid-template-columns:[^;]*(?:repeat|minmax)|grid-cols-\[[^\]]*(?:minmax|4\.5rem|auto_auto)|(?:animation|transition)-duration: \.01ms|animation-iteration-count: 1/)
    const choDung: Record<string, number> = {
      'luoi-1': 4, 'luoi-2': 6, 'luoi-3': 3, // +1 mỗi loại ánh xạ @theme đợt 48 'luoi-3-deu': 1,
      'luoi-lich-su': 1, 'luoi-tu-dong': 1, 'khoang-4-5-rem': 1,
      'thoi-luong-giam-chuyen-dong': 2,
    }
    for (const [phan, so] of Object.entries(choDung)) {
      const lop = `var(--gtdd-${phan})`
      expect(noiDung.split(lop).length - 1, lop).toBe(so)
    }
  })
})

describe('thang Tailwind mặc định theo token (#1049 đợt 41)', () => {
  it('token rem đợt 41 khai đúng giá trị cũ, một lần; @theme ánh xạ đủ thang', () => {
    const token: Record<string, string> = {
      '--gtdd-co-chu-0-75-rem': '.75rem', '--gtdd-co-chu-0-875-rem': '.875rem',
      '--gtdd-co-chu-1-rem': '1rem', '--gtdd-co-chu-1-125-rem': '1.125rem',
      '--gtdd-co-chu-1-5-rem': '1.5rem', '--gtdd-co-chu-1-875-rem': '1.875rem',
      '--gtdd-khoang-0-25-rem': '.25rem', '--gtdd-khoang-1-25-rem': '1.25rem',
      '--gtdd-khoang-1-75-rem': '1.75rem', '--gtdd-khoang-2-25-rem': '2.25rem',
    }
    for (const [ten, giaTri] of Object.entries(token)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
    for (const anhXa of [
      '--spacing: var(--gtdd-khoang-0-25-rem);',
      '--text-xs: var(--gtdd-co-chu-0-75-rem);', '--text-sm: var(--gtdd-co-chu-0-875-rem);',
      '--text-base: var(--gtdd-co-chu-1-rem);', '--text-lg: var(--gtdd-co-chu-1-125-rem);',
      '--text-xl: var(--gtdd-co-chu-1-25-rem);', '--text-2xl: var(--gtdd-co-chu-1-5-rem);',
      '--text-3xl: var(--gtdd-co-chu-1-875-rem);',
      '--font-weight-normal: var(--gtdd-dam-400);', '--font-weight-medium: var(--gtdd-dam-500);',
      '--font-weight-semibold: var(--gtdd-dam-600);', '--font-weight-bold: var(--gtdd-dam-700);',
    ]) expect(mainCss, anhXa).toContain(anhXa)
  })
})


// Biến --ui-* còn lại của Nuxt UI (bo góc, màu trạng thái, chữ mờ)
// alias sang token --gtdd-* sáng/tối đúng giá trị cũ; test tương phản
// (chip-trang-thai-1047, kha-nang-truy-cap, ngon-ngu-che-do) đọc hex
// từ token --gtdd-* thay vì --ui-*.
describe('alias --ui-* còn lại theo token (#1049 đợt 42)', () => {
  it('token đợt 42 khai đúng giá trị cũ ở sáng và tối', () => {
    const sang: Record<string, string> = {
      '--gtdd-bo-goc-ui': '0.375rem', '--gtdd-mau-thanh-cong': '#166534',
      '--gtdd-mau-canh-bao': '#92400e', '--gtdd-mau-loi': '#b91c1c',
      '--gtdd-mau-thong-tin': '#1d4ed8', '--gtdd-chu-mo': '#767676',
    }
    const toi: Record<string, string> = {
      '--gtdd-mau-thanh-cong': '#4ade80', '--gtdd-mau-canh-bao': '#fbbf24',
      '--gtdd-mau-loi': '#fca5a5', '--gtdd-mau-thong-tin': '#93c5fd',
      '--gtdd-chu-mo': '#a3a3a3',
    }
    for (const [ten, giaTri] of Object.entries(sang))
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
    for (const [ten, giaTri] of Object.entries(toi))
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
    expect(mainCss.split('--gtdd-bo-goc-ui:').length - 1).toBe(1)
  })

  it('--ui-radius/trạng thái/chữ mờ chỉ còn alias sang token, không hex/rem literal', () => {
    for (const [ui, gtdd, so] of [
      ['radius', 'bo-goc-ui', 1], ['success', 'mau-thanh-cong', 2],
      ['warning', 'mau-canh-bao', 2], ['error', 'mau-loi', 2],
      ['info', 'mau-thong-tin', 2], ['text-dimmed', 'chu-mo', 2],
    ] as const)
      expect(mainCss.split(`--ui-${ui}: var(--gtdd-${gtdd});`).length - 1, ui).toBe(so)
    expect(mainCss).not.toMatch(/--ui-(?:radius|success|warning|error|info|text-dimmed):\s*(?:#|[\d.]+rem)/)
  })
})

// Màu dữ liệu JS (bản đồ/canvas, biểu đồ, người đang làm, tiến độ, màu bộ
// mặc định, mực ký) gom một chỗ ở src/mau-du-lieu.ts đúng giá trị cũ;
// ngoài file đó không còn hex/rgba literal trong src.
describe('màu dữ liệu JS một chỗ (#1049 đợt 43)', () => {
  const mau = doc('src', 'mau-du-lieu.ts')

  it('hằng màu đợt 43 khai đúng giá trị cũ, một lần', () => {
    for (const khai of [
      "export const MAU_TRANG = '#fff'", "export const MAU_DEN = '#000'",
      "export const MAU_BO_PHU_THIEU = '#999'", "export const MAU_KHONG_HOP_LE = '#999999'",
      "export const MAU_VIEN_NHAN_TOI = 'rgba(0,0,0,.8)'",
      "export const MAU_VIEN_NHAN_SANG = 'rgba(255,255,255,.9)'",
      "export const MAU_NEN_NHAN_TO = 'rgba(0,0,0,.62)'",
      "export const MAU_CHUOI_DEN = '#0d0d0d'", "export const MAU_CHUOI_DEN_TOI = '#ececec'",
      "export const MAU_CA_XA_SANG = '#525252'", "export const MAU_CA_XA_TOI = '#a3a3a3'",
      "export const MAU_LOAI_BO_TIEN_DO = '#9ca3af'",
      "export const MAU_CHUA_KIEM_SANG = '#e5e5e5'", "export const MAU_CHUA_KIEM_TOI = '#525252'",
      "export const BANG_MAU_BIEU_DO = ['#4E79A7', '#F28E2B', '#59A14F', '#E15759', '#76B7B2', '#EDC948', '#B07AA1', '#FF9DA7', '#9C755F', '#BAB0AC']",
      "export const BANG_MAU_NGUOI_DANG_LAM = ['#2563eb', '#16a34a', '#db2777', '#9333ea', '#ea580c', '#0891b2', '#ca8a04', '#dc2626']",
    ]) {
      expect(mau, khai).toContain(khai)
      expect(mau.split(khai).length - 1, khai).toBe(1)
    }
  })

  it('nơi dùng nhập từ mau-du-lieu, không còn hex/rgba literal', () => {
    const noiDung: [string, string][] = [
      ['components/chung/ban-do/ban-do-leaflet.ts', '../../../mau-du-lieu'],
      ['components/chung/ban-do/in-to.ts', '../../../mau-du-lieu'],
      ['components/chung/bieu-do.ts', '../../mau-du-lieu'],
      ['components/ra_soat_ocr/dang-lam.ts', '../../mau-du-lieu'],
      ['components/chup/KyToanMan.vue', '../../mau-du-lieu'],
      ['components/nhap_don/ky.ts', '../../mau-du-lieu'],
      ['components/quan_tri_ban_do/MucBoBanDo.vue', '../../mau-du-lieu'],
      ['pages/tien_do.vue', '../mau-du-lieu'],
    ]
    for (const [duong, nhap] of noiDung) {
      const ma = doc('src', ...duong.split('/'))
      expect(ma, duong).toContain(`from '${nhap}'`)
      expect(ma, duong).not.toMatch(/'#[0-9a-fA-F]{3,8}'|'rgba?\(/)
    }
  })
})

// Điểm ngắt @media/@container: điều kiện CSS không nhận var() nên literal
// giữ ở từng luật; token --gtdd-diem-ngat-* là mốc tham chiếu một chỗ và
// kiểm kê literal dưới đây phải khớp đúng các mốc đó.
describe('điểm ngắt một mốc (#1049 đợt 44)', () => {
  const goc = join(__dirname, '..', 'src')
  const tep: string[] = []
  const quet = (thuMuc: string) => {
    for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
      const duong = join(thuMuc, muc.name)
      if (muc.isDirectory()) quet(duong)
      else if (/\.(vue|css)$/.test(muc.name)) tep.push(readFileSync(duong, 'utf8'))
    }
  }
  quet(goc)
  const ma = tep.join('\n')

  it('token điểm ngắt đợt 44 khai đúng giá trị cũ, một lần', () => {
    for (const [ten, giaTri] of Object.entries({
      '--gtdd-diem-ngat-man-hep': '859px',
      '--gtdd-diem-ngat-huong-dan': '1023px',
      '--gtdd-diem-ngat-form-nho': '440px',
      '--gtdd-diem-ngat-form-vua': '520px',
      '--gtdd-diem-ngat-form-lon': '640px',
    })) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
  })

  it('kiểm kê @media/@container khớp đúng mốc token, không mốc lạ', () => {
    const dem = (mau: RegExp) => (ma.match(mau) ?? []).length
    expect(dem(/@media \(max-width: 859px\)/g)).toBe(6)
    expect(dem(/@media \(max-width: 1023px\)/g)).toBe(0)
    expect(dem(/@container nd-form \(max-width: 440px\)/g)).toBe(1)
    expect(dem(/@container nd-form \(max-width: 520px\)/g)).toBe(2)
    expect(dem(/@container nd-form \(max-width: 640px\)/g)).toBe(1)
    expect(dem(/@media \(pointer: coarse\)/g)).toBe(8)
    expect(dem(/@media \(prefers-reduced-motion: reduce\)/g)).toBe(1)
    expect(dem(/@media print \{/g)).toBe(1)
    // Mọi max-width trong điều kiện @media/@container đều thuộc 5 mốc token
    const moc = [...ma.matchAll(/@(?:media|container)[^{]*\(max-width: (\d+)px\)/g)]
      .map(m => m[1]).sort()
    expect(moc).toEqual(['440', '520', '520', '640',
      '859', '859', '859', '859', '859', '859'])
    // matchMedia phía JS dùng cùng mốc màn hẹp
    expect(doc('src', 'components', 'chung', 'man-hep.ts'))
      .toContain("export const MOC_HEP = '(max-width: 859px)'")
  })
})

// Rà soát cuối (#1049 đợt 45): quét toàn bộ src khẳng định không còn
// literal giao diện ngoài hai nơi khai một chỗ — token CSS ở
// assets/main.css và màu dữ liệu JS ở mau-du-lieu.ts. Điểm ngắt
// @media/@container là ngoại lệ duy nhất (đợt 44: điều kiện CSS
// không nhận var(), đã khoá kiểm kê riêng ở trên).
describe('rà soát toàn src không còn literal giao diện (#1049 đợt 45)', () => {
  const goc = join(__dirname, '..', 'src')
  const tep: { duong: string; ma: string }[] = []
  const quet = (thuMuc: string) => {
    for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
      const duong = join(thuMuc, muc.name)
      if (muc.isDirectory()) quet(duong)
      else if (/\.(vue|css|ts)$/.test(muc.name))
        tep.push({ duong, ma: readFileSync(duong, 'utf8') })
    }
  }
  quet(goc)
  const boChuThich = (ma: string) => ma
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/<!--[\s\S]*?-->/g, '')
    .replace(/\/\/[^\n]*/g, '')

  it('.vue/.css ngoài main.css không còn literal độ dài/tỉ lệ/thời gian', () => {
    const loi: string[] = []
    for (const { duong, ma } of tep) {
      if (!/\.(vue|css)$/.test(duong) || duong.endsWith(join('assets', 'main.css'))) continue
      for (const dong of boChuThich(ma).split('\n')) {
        if (/@(?:media|container)\b/.test(dong)) continue
        const trung = dong.match(/(?<![\w-])\d+(?:\.\d+)?(?:px|rem|em|dvh|svh|vh|vw|%|ms|deg|fr)\b/g)
        if (trung) loi.push(`${duong}: ${trung.join(', ')}`)
        if (/\b(?:z-index|opacity|font-weight):\s*\d/.test(dong))
          loi.push(`${duong}: ${dong.trim()}`)
      }
    }
    expect(loi).toEqual([])
  })

  it('.ts/.vue ngoài mau-du-lieu.ts không còn hex/rgba/hsla viết thẳng', () => {
    const loi: string[] = []
    for (const { duong, ma } of tep) {
      if (!/\.(ts|vue)$/.test(duong) || duong.endsWith('mau-du-lieu.ts')) continue
      const trung = ma.match(/['"`]#[0-9a-fA-F]{3,8}['"`]|['"`](?:rgba?|hsla?)\(/g)
      if (trung) loi.push(`${duong}: ${trung.join(', ')}`)
    }
    expect(loi).toEqual([])
  })

  it('lớp arbitrary Tailwind đều qua var(--…), trừ data-*/inherit', () => {
    const loi: string[] = []
    for (const { duong, ma } of tep) {
      if (!duong.endsWith('.vue')) continue
      for (const lop of ma.match(/[a-zA-Z-]+-\[[^\]]+\]/g) ?? [])
        if (!lop.includes('var(--') && !lop.startsWith('data-') && !lop.endsWith('[inherit]') && !lop.endsWith('[length:inherit]'))
          loi.push(`${duong}: ${lop}`)
    }
    expect(loi).toEqual([])
  })
})

// Lớp Tailwind bare-value còn lại (#1049 đợt 46): z-*/opacity-*/rotate-*/
// ring-<số> không qua thang @theme nên đổi sang lớp arbitrary qua token
// --gtdd-*; tracking-tight/leading-tight ánh xạ @theme sang token.
describe('lớp bare-value Tailwind qua token (#1049 đợt 46)', () => {
  it('token đợt 46 khai đúng giá trị mặc định cũ, @theme ánh xạ tracking/leading', () => {
    for (const [ten, gia] of Object.entries({
      '--gtdd-tang-goi-y-anh': '10',
      '--gtdd-tang-ky-toan-man': '60',
      '--gtdd-xoay-180': '180deg',
      '--gtdd-vong-0': '0px',
      '--gtdd-vong-2': '2px',
      '--gtdd-gian-chu-chat': '-0.025em',
      '--gtdd-dong-1-25': '1.25',
    }))
      expect(mainCss).toContain(`${ten}: ${gia};`)
    expect(mainCss).toContain('--tracking-tight: var(--gtdd-gian-chu-chat);')
    expect(mainCss).toContain('--leading-tight: var(--gtdd-dong-1-25);')
  })

  it('toàn src không còn lớp z-/opacity-/rotate-/ring-<số> viết thẳng', () => {
    const goc = join(__dirname, '..', 'src')
    const loi: string[] = []
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(/(?<![\w-])(?:z|opacity|rotate|ring)-\d+\b/g) ?? [])
            loi.push(`${duong}: ${trung}`)
        }
      }
    }
    quet(goc)
    expect(loi).toEqual([])
  })
})

// Mặc định Tailwind còn lại (#1049 đợt 47): rounded-full/none,
// animate-spin, ease-out ánh xạ @theme sang token (giữ tên lớp để
// không thua lớp nội bộ Nuxt UI); line-clamp-2 + ease-out trong CSS
// viết thẳng qua token.
describe('mặc định Tailwind còn lại qua token (#1049 đợt 47)', () => {
  it('token đợt 47 khai đúng giá trị mặc định cũ, @theme ánh xạ đủ', () => {
    for (const [ten, gia] of Object.entries({
      '--gtdd-bo-goc-day': 'calc(infinity * 1px)',
      '--gtdd-bo-goc-0': '0px',
      '--gtdd-quay': 'spin 1s linear infinite',
      '--gtdd-di-ra': 'cubic-bezier(0, 0, 0.2, 1)',
      '--gtdd-cat-dong-2': '2',
    })) {
      expect(mainCss, ten).toContain(`${ten}: ${gia};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
    expect(mainCss).toContain('--radius-full: var(--gtdd-bo-goc-day);')
    expect(mainCss).toContain('--radius-none: var(--gtdd-bo-goc-0);')
    expect(mainCss).toContain('--animate-spin: var(--gtdd-quay);')
    expect(mainCss).toContain('--ease-out: var(--gtdd-di-ra);')
    expect(mainCss).toContain('@keyframes spin')
  })

  it('toàn src không còn line-clamp-<số>/ease-out viết thẳng ngoài token', () => {
    const goc = join(__dirname, '..', 'src')
    const loi: string[] = []
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(/(?<![\w-])line-clamp-\d+\b|(?<![\w-])ease-out\b/g) ?? [])
            loi.push(`${duong}: ${trung}`)
        }
      }
    }
    quet(goc)
    expect(loi).toEqual([])
  })
})

// Lưới cột còn lại (#1049 đợt 48): grid-cols-1/2/3/4/5/6/10 ánh xạ
// @theme sang token --gtdd-luoi-* (1/2/3 từ đợt 40, 4/5/6/10 mới),
// giữ nguyên tên lớp. col-span/row-span/flex-1/shrink-0 không có thang
// @theme trong Tailwind 4, giữ nguyên lớp cấu trúc từng màn.
describe('lưới cột Tailwind qua token (#1049 đợt 48)', () => {
  it('token lưới 4/5/6/10 khai đúng mẫu cũ, @theme ánh xạ đủ 1/2/3/4/5/6/10', () => {
    for (const so of [4, 5, 6, 10]) {
      const ten = `--gtdd-luoi-${so}`
      expect(mainCss, ten)
        .toContain(`${ten}: repeat(${so}, minmax(0, var(--gtdd-phan-1)));`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
    }
    for (const so of [1, 2, 3, 4, 5, 6, 10])
      expect(mainCss).toContain(`--grid-template-columns-${so}: var(--gtdd-luoi-${so});`)
  })

  it('toàn src chỉ dùng grid-cols thuộc thang đã ánh xạ', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(/(?<![\w-])grid-cols-\d+\b/g) ?? [])
            dung.add(trung)
        }
      }
    }
    quet(goc)
    expect([...dung].sort()).toEqual([
      'grid-cols-1', 'grid-cols-10', 'grid-cols-2', 'grid-cols-3',
      'grid-cols-4', 'grid-cols-5', 'grid-cols-6',
    ])
  })
})

// Thang container + phông mono mặc định còn lại (#1049 đợt 49):
// max-w-sm/md/lg/xl/2xl/3xl/4xl/5xl/6xl và font-mono ánh xạ @theme
// sang token --gtdd-khung-chua-*/--gtdd-phong-mono-mac-dinh, giữ
// nguyên tên lớp. Điểm ngắt sm/md/lg/xl/2xl giữ nguyên vì điều kiện
// @media không nhận var().
describe('thang container + font-mono Tailwind qua token (#1049 đợt 49)', () => {
  it('token container/mono khai đúng mặc định cũ, @theme ánh xạ đủ', () => {
    const thang: Record<string, string> = {
      sm: '24rem', md: '28rem', lg: '32rem', xl: '36rem', '2xl': '42rem',
      '3xl': '48rem', '4xl': '56rem', '5xl': '64rem', '6xl': '72rem',
    }
    for (const [co, giaTri] of Object.entries(thang)) {
      const ten = `--gtdd-khung-chua-${co}`
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
      expect(mainCss).toContain(`--container-${co}: var(${ten});`)
    }
    expect(mainCss).toContain(
      '--gtdd-phong-mono-mac-dinh: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;')
    expect(mainCss.split('--gtdd-phong-mono-mac-dinh:').length - 1).toBe(1)
    expect(mainCss).toContain('--font-mono: var(--gtdd-phong-mono-mac-dinh);')
  })

  it('toàn src chỉ dùng max-w thuộc thang đã ánh xạ, font-mono còn dùng', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    let mono = 0
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(/(?<![\w-])max-w-(?:\d*xl|sm|md|lg)\b/g) ?? [])
            dung.add(trung)
          mono += (ma.match(/(?<![\w-])font-mono\b/g) ?? []).length
        }
      }
    }
    quet(goc)
    expect([...dung].sort()).toEqual([
      'max-w-2xl', 'max-w-3xl', 'max-w-4xl', 'max-w-5xl', 'max-w-6xl',
      'max-w-lg', 'max-w-md', 'max-w-sm', 'max-w-xl',
    ])
    expect(mono).toBeGreaterThan(0)
  })
})

// Mặc định còn lại (#1049 đợt 50): chồng phông sans (preflight +
// font-sans), ease-in/ease-in-out và transition mặc định ánh xạ
// @theme sang token --gtdd-phong-sans-mac-dinh/--gtdd-di-vao/
// --gtdd-di-vao-ra/--gtdd-thoi-luong-nhanh, giữ nguyên tên lớp.
describe('phông sans + ease/transition mặc định qua token (#1049 đợt 50)', () => {
  it('token sans/ease khai đúng mặc định cũ, @theme ánh xạ đủ', () => {
    expect(mainCss).toContain(
      '--gtdd-phong-sans-mac-dinh: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", "Noto Sans", Arial, sans-serif, "Apple Color Emoji", "Segoe UI Emoji", "Segoe UI Symbol", "Noto Color Emoji";')
    expect(mainCss.split('--gtdd-phong-sans-mac-dinh:').length - 1).toBe(1)
    expect(mainCss).toContain('--font-sans: var(--gtdd-phong-sans-mac-dinh);')
    expect(mainCss).toContain('--gtdd-di-vao: cubic-bezier(0.4, 0, 1, 1);')
    expect(mainCss.split('--gtdd-di-vao:').length - 1).toBe(1)
    expect(mainCss).toContain('--ease-in: var(--gtdd-di-vao);')
    expect(mainCss).toContain('--gtdd-di-vao-ra: cubic-bezier(0.4, 0, 0.2, 1);')
    expect(mainCss.split('--gtdd-di-vao-ra:').length - 1).toBe(1)
    expect(mainCss).toContain('--ease-in-out: var(--gtdd-di-vao-ra);')
    expect(mainCss).toContain('--gtdd-thoi-luong-nhanh: 150ms;')
    expect(mainCss).toContain(
      '--default-transition-duration: var(--gtdd-thoi-luong-nhanh);')
    expect(mainCss).toContain(
      '--default-transition-timing-function: var(--gtdd-di-vao-ra);')
  })

  it('toàn src không dùng ease/font-sans ngoài thang đã ánh xạ', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(
            /(?<![\w-])(?:ease-(?:linear|in|out|in-out)|font-(?:sans|serif))\b/g) ?? [])
            dung.add(trung)
        }
      }
    }
    quet(goc)
    // Template nhà không dùng lớp ease-*/font-sans/font-serif nào
    // (ease-out viết thẳng đã qua token đợt 47); lớp nội bộ Nuxt UI
    // dùng ease-in-out/transition nên ánh xạ @theme ở trên là đủ.
    // ease-linear không có thang @theme nên không được xuất hiện;
    // font-serif đã ánh xạ đợt 53 nhưng template nhà chưa dùng.
    expect([...dung].sort()).toEqual([])
  })
})

// Thang bóng + nhịp mờ + mờ nền còn lại (#1049 đợt 51):
// shadow-2xs/xs/sm/lg/xl/2xl/inner, animate-pulse, blur-xs/sm ánh xạ
// @theme sang token --gtdd-bong-*/--gtdd-nhip-mo/--gtdd-mo-nen-*,
// giữ nguyên tên lớp; lớp nội bộ Nuxt UI dùng các lớp này.
describe('thang bóng + animate-pulse + blur Tailwind qua token (#1049 đợt 51)', () => {
  it('token bóng/nhịp/mờ khai đúng mặc định cũ, @theme ánh xạ đủ', () => {
    const thang: Record<string, string> = {
      '2xs': '0 1px rgb(0 0 0 / 0.05)',
      xs: '0 1px 2px 0 rgb(0 0 0 / 0.05)',
      sm: '0 1px 3px 0 rgb(0 0 0 / 0.1), 0 1px 2px -1px rgb(0 0 0 / 0.1)',
      lg: '0 10px 15px -3px rgb(0 0 0 / 0.1), 0 4px 6px -4px rgb(0 0 0 / 0.1)',
      xl: '0 20px 25px -5px rgb(0 0 0 / 0.1), 0 8px 10px -6px rgb(0 0 0 / 0.1)',
      '2xl': '0 25px 50px -12px rgb(0 0 0 / 0.25)',
    }
    for (const [co, giaTri] of Object.entries(thang)) {
      const ten = `--gtdd-bong-${co}`
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      // Mỗi bậc thêm bản tối đậm alpha (#1047, tests/bong-toi-1047.test.ts)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(2)
      expect(mainCss).toContain(`--shadow-${co}: var(${ten});`)
    }
    expect(mainCss).toContain(
      '--gtdd-bong-trong: inset 0 2px 4px 0 rgb(0 0 0 / 0.05);')
    expect(mainCss).toContain('--shadow-inner: var(--gtdd-bong-trong);')
    expect(mainCss).toContain(
      '--gtdd-nhip-mo: pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite;')
    expect(mainCss.split('--gtdd-nhip-mo:').length - 1).toBe(1)
    expect(mainCss).toContain('--animate-pulse: var(--gtdd-nhip-mo);')
    expect(mainCss).toContain('@keyframes pulse')
    expect(mainCss).toContain('--gtdd-mo-nen-xs: 4px;')
    expect(mainCss).toContain('--blur-xs: var(--gtdd-mo-nen-xs);')
    expect(mainCss).toContain('--gtdd-mo-nen-sm: 8px;')
    expect(mainCss).toContain('--blur-sm: var(--gtdd-mo-nen-sm);')
  })

  it('toàn src chỉ dùng shadow/animate/blur thuộc thang đã ánh xạ', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(
            /(?<![\w-])(?:shadow|animate|blur|backdrop-blur)-[a-z0-9]+/g) ?? [])
            dung.add(trung)
        }
      }
    }
    quet(goc)
    // Template nhà chỉ dùng shadow-md (đợt 41) + animate-spin (đợt 47);
    // shadow-lg/xs/sm, animate-pulse, backdrop-blur-xs/sm là lớp nội
    // bộ Nuxt UI nên ánh xạ @theme ở trên là đủ.
    expect([...dung].sort()).toEqual(['animate-spin', 'shadow-md'])
  })
})

// Thang chữ còn lại (#1049 đợt 52): text-4xl…9xl, đậm
// thin/extralight/light/extrabold/black, tracking
// tighter/normal/wide/wider/widest, leading
// none/snug/normal/relaxed/loose ánh xạ @theme sang token
// --gtdd-co-chu-*/--gtdd-dam-*/--gtdd-gian-chu-*/--gtdd-dong-*,
// giữ nguyên tên lớp; lớp nội bộ Nuxt UI dùng text-4xl/5xl/7xl.
describe('thang chữ Tailwind còn lại qua token (#1049 đợt 52)', () => {
  it('token chữ/đậm/giãn/dòng khai đúng mặc định cũ, @theme ánh xạ đủ', () => {
    const coChu: Record<string, [string, string]> = {
      '4xl': ['--gtdd-co-chu-2-25-rem', '2.25rem'],
      '5xl': ['--gtdd-co-chu-3-rem', '3rem'],
      '6xl': ['--gtdd-co-chu-3-75-rem', '3.75rem'],
      '7xl': ['--gtdd-co-chu-4-5-rem', '4.5rem'],
      '8xl': ['--gtdd-co-chu-6-rem', '6rem'],
      '9xl': ['--gtdd-co-chu-8-rem', '8rem'],
    }
    for (const [co, [ten, giaTri]] of Object.entries(coChu)) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
      expect(mainCss).toContain(`--text-${co}: var(${ten});`)
    }
    expect(mainCss).toContain('--gtdd-khoang-2-5-rem: 2.5rem;')
    expect(mainCss).toContain(
      '--text-4xl--line-height: var(--gtdd-khoang-2-5-rem);')
    expect(mainCss).toContain('--gtdd-dong-1: 1;')
    expect(mainCss.split('--gtdd-dong-1:').length - 1).toBe(1)
    for (const co of ['5xl', '6xl', '7xl', '8xl', '9xl'])
      expect(mainCss).toContain(`--text-${co}--line-height: var(--gtdd-dong-1);`)
    const dam: Record<string, number> = {
      thin: 100, extralight: 200, light: 300, extrabold: 800, black: 900,
    }
    for (const [ten, giaTri] of Object.entries(dam)) {
      expect(mainCss).toContain(`--gtdd-dam-${giaTri}: ${giaTri};`)
      expect(mainCss.split(`--gtdd-dam-${giaTri}:`).length - 1).toBe(1)
      expect(mainCss).toContain(`--font-weight-${ten}: var(--gtdd-dam-${giaTri});`)
    }
    const gian: Record<string, [string, string]> = {
      tighter: ['--gtdd-gian-chu-chat-nhat', '-0.05em'],
      normal: ['--gtdd-gian-chu-thuong', '0em'],
      wide: ['--gtdd-gian-chu-rong', '0.025em'],
      wider: ['--gtdd-gian-chu-rong-hon', '0.05em'],
      widest: ['--gtdd-gian-chu-rong-nhat', '0.1em'],
    }
    for (const [ten, [token, giaTri]] of Object.entries(gian)) {
      expect(mainCss, token).toContain(`${token}: ${giaTri};`)
      expect(mainCss.split(`${token}:`).length - 1, token).toBe(1)
      expect(mainCss).toContain(`--tracking-${ten}: var(${token});`)
    }
    const dong: Record<string, [string, string]> = {
      none: ['--gtdd-dong-1', '1'],
      snug: ['--gtdd-dong-1-375', '1.375'],
      normal: ['--gtdd-dong-1-5', '1.5'],
      relaxed: ['--gtdd-dong-1-625', '1.625'],
      loose: ['--gtdd-dong-2', '2'],
    }
    for (const [ten, [token, giaTri]] of Object.entries(dong)) {
      expect(mainCss, token).toContain(`${token}: ${giaTri};`)
      expect(mainCss).toContain(`--leading-${ten}: var(${token});`)
    }
  })

  it('toàn src chỉ dùng thang chữ thuộc phần đã ánh xạ', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(
            /(?<![\w-])(?:text-(?:xs|sm|base|lg|xl|[2-9]xl)|font-(?:thin|extralight|light|normal|medium|semibold|bold|extrabold|black)|tracking-(?:tighter|tight|normal|wide|wider|widest)|leading-(?:none|tight|snug|normal|relaxed|loose))\b/g) ?? [])
            dung.add(trung)
        }
      }
    }
    quet(goc)
    // Template nhà chỉ dùng thang đã ánh xạ từ đợt 41/46;
    // text-4xl/5xl/7xl là lớp nội bộ Nuxt UI nên ánh xạ @theme
    // ở trên là đủ.
    expect([...dung].sort()).toEqual([
      'font-medium', 'font-normal', 'font-semibold', 'leading-tight',
      'text-2xl', 'text-3xl', 'text-base', 'text-lg', 'text-sm',
      'text-xl', 'text-xs', 'tracking-tight',
    ])
  })
})

// Thang hiệu ứng + container còn lại (#1049 đợt 53): container
// 3xs/2xs/xs/7xl, font-serif, animate-ping/bounce, blur-md…3xl,
// inset-shadow-2xs/xs/sm, drop-shadow-xs…2xl, aspect-video,
// perspective-* ánh xạ @theme sang token --gtdd-*, giữ nguyên tên
// lớp; lớp nội bộ Nuxt UI dùng max-w-xs.
describe('thang hiệu ứng + container Tailwind còn lại qua token (#1049 đợt 53)', () => {
  it('token hiệu ứng/container khai đúng mặc định cũ, @theme ánh xạ đủ', () => {
    const khung: Record<string, string> = {
      '3xs': '16rem', '2xs': '18rem', xs: '20rem', '7xl': '80rem',
    }
    for (const [co, giaTri] of Object.entries(khung)) {
      const ten = `--gtdd-khung-chua-${co}`
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
      expect(mainCss).toContain(`--container-${co}: var(${ten});`)
    }
    expect(mainCss).toContain(
      '--gtdd-phong-serif-mac-dinh: ui-serif, Georgia, Cambria, "Times New Roman", Times, serif;')
    expect(mainCss.split('--gtdd-phong-serif-mac-dinh:').length - 1).toBe(1)
    expect(mainCss).toContain('--font-serif: var(--gtdd-phong-serif-mac-dinh);')
    expect(mainCss).toContain(
      '--gtdd-nhip-loang: ping 1s cubic-bezier(0, 0, 0.2, 1) infinite;')
    expect(mainCss).toContain('--animate-ping: var(--gtdd-nhip-loang);')
    expect(mainCss).toContain('@keyframes ping')
    expect(mainCss).toContain('--gtdd-nhip-nay: bounce 1s infinite;')
    expect(mainCss).toContain('--animate-bounce: var(--gtdd-nhip-nay);')
    expect(mainCss).toContain('@keyframes bounce')
    const mo: Record<string, string> = {
      md: '12px', lg: '16px', xl: '24px', '2xl': '40px', '3xl': '64px',
    }
    for (const [co, giaTri] of Object.entries(mo)) {
      const ten = `--gtdd-mo-nen-${co}`
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
      expect(mainCss).toContain(`--blur-${co}: var(${ten});`)
    }
    const bongTrong: Record<string, string> = {
      '2xs': 'inset 0 1px rgb(0 0 0 / 0.05)',
      xs: 'inset 0 1px 1px rgb(0 0 0 / 0.05)',
      sm: 'inset 0 2px 4px 0 rgb(0 0 0 / 0.05)',
    }
    for (const [co, giaTri] of Object.entries(bongTrong)) {
      const ten = `--gtdd-bong-trong-${co}`
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
      expect(mainCss).toContain(`--inset-shadow-${co}: var(${ten});`)
    }
    const bongDo: Record<string, string> = {
      xs: '0 1px 1px rgb(0 0 0 / 0.05)',
      sm: '0 1px 2px rgb(0 0 0 / 0.15)',
      md: '0 3px 3px rgb(0 0 0 / 0.12)',
      lg: '0 4px 4px rgb(0 0 0 / 0.15)',
      xl: '0 9px 7px rgb(0 0 0 / 0.1)',
      '2xl': '0 25px 25px rgb(0 0 0 / 0.15)',
    }
    for (const [co, giaTri] of Object.entries(bongDo)) {
      const ten = `--gtdd-bong-do-${co}`
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
      expect(mainCss).toContain(`--drop-shadow-${co}: var(${ten});`)
    }
    expect(mainCss).toContain('--gtdd-ti-le-video: 16 / 9;')
    expect(mainCss).toContain('--aspect-video: var(--gtdd-ti-le-video);')
    const phoiCanh: Record<string, [string, string]> = {
      dramatic: ['--gtdd-phoi-canh-kich-tinh', '100px'],
      near: ['--gtdd-phoi-canh-gan', '300px'],
      normal: ['--gtdd-phoi-canh-thuong', '500px'],
      midrange: ['--gtdd-phoi-canh-trung-binh', '800px'],
      distant: ['--gtdd-phoi-canh-xa', '1200px'],
    }
    for (const [ten, [token, giaTri]] of Object.entries(phoiCanh)) {
      expect(mainCss, token).toContain(`${token}: ${giaTri};`)
      expect(mainCss.split(`${token}:`).length - 1, token).toBe(1)
      expect(mainCss).toContain(`--perspective-${ten}: var(${token});`)
    }
  })

  it('toàn src không dùng hiệu ứng/container ngoài thang đã ánh xạ', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(
            /(?<![\w-])(?:animate-(?:ping|bounce)|(?:backdrop-)?blur-(?:md|lg|xl|2xl|3xl)|inset-shadow-[a-z0-9]+|drop-shadow-[a-z0-9]+|aspect-video|perspective-[a-z]+|max-w-(?:3xs|2xs|xs|7xl)|font-serif)\b/g) ?? [])
            dung.add(trung)
        }
      }
    }
    quet(goc)
    // Template nhà chưa dùng lớp nào trong nhóm đợt 53; max-w-xs là
    // lớp nội bộ Nuxt UI nên ánh xạ @theme ở trên là đủ.
    expect([...dung].sort()).toEqual([])
  })
})

// Mặc định còn lại (#1049 đợt 54): bậc neutral 50/300/500/600,
// bóng chữ text-shadow-2xs/xs/sm/md/lg, mặc định trần đã lỗi thời
// blur/shadow/drop-shadow/rounded và max-w-prose ánh xạ @theme
// sang token --gtdd-*, giữ nguyên tên lớp; lớp nội bộ Nuxt UI
// dùng bậc neutral giữa.
describe('neutral còn lại + bóng chữ + mặc định trần qua token (#1049 đợt 54)', () => {
  it('token neutral/bóng chữ khai đúng mặc định cũ, @theme ánh xạ đủ', () => {
    const xam: Record<string, string> = {
      50: 'oklch(98.5% 0 none)', 300: 'oklch(87% 0 none)',
      500: 'oklch(55.6% 0 none)', 600: 'oklch(43.9% 0 none)',
    }
    for (const [bac, giaTri] of Object.entries(xam)) {
      const ten = `--gtdd-xam-${bac}`
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
      expect(mainCss).toContain(`--color-neutral-${bac}: var(${ten});`)
    }
    const bongChu: Record<string, string> = {
      '2xs': '0px 1px 0px rgb(0 0 0 / 0.15)',
      xs: '0px 1px 1px rgb(0 0 0 / 0.2)',
      sm: '0px 1px 0px rgb(0 0 0 / 0.075), 0px 1px 1px rgb(0 0 0 / 0.075), 0px 2px 2px rgb(0 0 0 / 0.075)',
      md: '0px 1px 1px rgb(0 0 0 / 0.1), 0px 1px 2px rgb(0 0 0 / 0.1), 0px 2px 4px rgb(0 0 0 / 0.1)',
      lg: '0px 1px 2px rgb(0 0 0 / 0.1), 0px 3px 2px rgb(0 0 0 / 0.1), 0px 4px 8px rgb(0 0 0 / 0.1)',
    }
    for (const [co, giaTri] of Object.entries(bongChu)) {
      const ten = `--gtdd-bong-chu-${co}`
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
      expect(mainCss).toContain(`--text-shadow-${co}: var(${ten});`)
    }
    expect(mainCss).toContain(
      '--gtdd-bong-do: 0 1px 2px rgb(0 0 0 / 0.1), 0 1px 1px rgb(0 0 0 / 0.06);')
    expect(mainCss.split('--gtdd-bong-do:').length - 1).toBe(1)
    expect(mainCss).toContain('--drop-shadow: var(--gtdd-bong-do);')
    expect(mainCss).toContain('--gtdd-khung-chua-van-ban: 65ch;')
    expect(mainCss).toContain(
      '--max-width-prose: var(--gtdd-khung-chua-van-ban);')
    // Mặc định trần dùng chung token sẵn có: blur = blur-sm 8px,
    // shadow = shadow-sm, rounded = rounded-sm 0.25rem.
    expect(mainCss).toContain('--blur: var(--gtdd-mo-nen-sm);')
    expect(mainCss).toContain('--shadow: var(--gtdd-bong-sm);')
    expect(mainCss).toContain('--radius: var(--gtdd-bo-goc-4);')
  })

  it('toàn src chỉ dùng neutral thuộc thang đã ánh xạ', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(
            /(?<![\w-])(?:(?:bg|text|border|ring|fill|stroke|from|to|via|divide|outline|decoration|caret|accent)-neutral-(?:50|100|200|300|400|500|600|700|800|900|950)|text-shadow-(?:2xs|xs|sm|md|lg)|max-w-prose|blur|shadow|rounded|drop-shadow)(?![\w-])/g) ?? [])
            dung.add(trung)
        }
      }
    }
    quet(goc)
    // 'blur' ở đây là .blur()/@blur của JS, không phải lớp trần;
    // template nhà chưa dùng text-shadow-*/max-w-prose/lớp trần,
    // bậc neutral giữa là lớp nội bộ Nuxt UI.
    // #1047: tooltip biểu đồ + chấm máy thợ tắt đã sang token ngữ nghĩa nên src không còn
    // lớp neutral nào; chỉ còn 'blur' của JS như ghi chú trên
    expect([...dung].sort()).toEqual(['blur'])
  })
})

// Màu biểu đồ Nuxt UI (#1049 đợt 55): --ui-chart-2…6 lấy
// --color-blue/violet/amber/rose/cyan-500 (sáng) và -400 (tối)
// kèm fallback oklch cứng — ánh xạ 10 bậc đó @theme sang token
// --gtdd-*, giữ nguyên tên lớp; bảng màu Tailwind còn lại chưa
// nơi nào dùng nên giữ nguyên.
describe('màu biểu đồ Nuxt UI qua token (#1049 đợt 55)', () => {
  it('token màu biểu đồ khai đúng mặc định cũ, @theme ánh xạ đủ', () => {
    const mau: Record<string, [string, string]> = {
      'blue-400': ['--gtdd-xanh-duong-400', 'oklch(70.7% 0.165 254.624)'],
      'blue-500': ['--gtdd-xanh-duong-500', 'oklch(62.3% 0.214 259.815)'],
      'violet-400': ['--gtdd-tim-400', 'oklch(70.2% 0.183 293.541)'],
      'violet-500': ['--gtdd-tim-500', 'oklch(60.6% 0.25 292.717)'],
      'amber-400': ['--gtdd-ho-phach-400', 'oklch(82.8% 0.189 84.429)'],
      'amber-500': ['--gtdd-ho-phach-500', 'oklch(76.9% 0.188 70.08)'],
      'rose-400': ['--gtdd-hong-400', 'oklch(71.2% 0.194 13.428)'],
      'rose-500': ['--gtdd-hong-500', 'oklch(64.5% 0.246 16.439)'],
      'cyan-400': ['--gtdd-luc-lam-400', 'oklch(78.9% 0.154 211.53)'],
      'cyan-500': ['--gtdd-luc-lam-500', 'oklch(71.5% 0.143 215.221)'],
    }
    for (const [bac, [token, giaTri]] of Object.entries(mau)) {
      expect(mainCss, token).toContain(`${token}: ${giaTri};`)
      expect(mainCss.split(`${token}:`).length - 1, token).toBe(1)
      expect(mainCss).toContain(`--color-${bac}: var(${token});`)
    }
  })

  it('toàn src không dùng lớp màu biểu đồ ngoài thang đã ánh xạ', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(
            /(?<![\w-])(?:bg|text|border|ring|fill|stroke|from|to|via|divide|outline|decoration|caret|accent)-(?:blue|violet|amber|rose|cyan)-(?:50|100|200|300|400|500|600|700|800|900|950)\b/g) ?? [])
            dung.add(trung)
        }
      }
    }
    quet(goc)
    // Template nhà chưa dùng lớp màu nào trong nhóm đợt 55; bậc
    // 400/500 là màu biểu đồ nội bộ Nuxt UI (--ui-chart-2…6) nên
    // ánh xạ @theme ở trên là đủ.
    expect([...dung].sort()).toEqual([])
  })
})

// Thang lưới + phông mặc định còn lại (#1049 đợt 56): cột
// grid-cols-7/8/9/11/12/none/subgrid và hàng
// grid-rows-1…12/none/subgrid qua token --gtdd-luoi-*/--gtdd-hang-luoi-*,
// phông mặc định preflight trỏ thẳng token phông sans/mono đợt 49/50.
describe('thang lưới + phông mặc định qua token (#1049 đợt 56)', () => {
  it('token lưới khai đúng mẫu cũ, @theme ánh xạ đủ', () => {
    for (const so of [7, 8, 9, 11, 12]) {
      const ten = `--gtdd-luoi-${so}`
      expect(mainCss, ten).toContain(
        `${ten}: repeat(${so}, minmax(0, var(--gtdd-phan-1)));`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
      expect(mainCss).toContain(
        `--grid-template-columns-${so}: var(${ten});`)
    }
    expect(mainCss).toContain('--gtdd-luoi-khong: none;')
    expect(mainCss).toContain('--gtdd-luoi-con: subgrid;')
    expect(mainCss).toContain(
      '--grid-template-columns-none: var(--gtdd-luoi-khong);')
    expect(mainCss).toContain(
      '--grid-template-columns-subgrid: var(--gtdd-luoi-con);')
    expect(mainCss).toContain(
      '--grid-template-rows-none: var(--gtdd-luoi-khong);')
    expect(mainCss).toContain(
      '--grid-template-rows-subgrid: var(--gtdd-luoi-con);')
    for (let so = 1; so <= 12; so++) {
      const ten = `--gtdd-hang-luoi-${so}`
      const giaTri = so === 1
        ? 'minmax(0, var(--gtdd-phan-1))'
        : `repeat(${so}, minmax(0, var(--gtdd-phan-1)))`
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
      expect(mainCss).toContain(
        `--grid-template-rows-${so}: var(${ten});`)
    }
    expect(mainCss).toContain(
      '--default-font-family: var(--gtdd-phong-sans-mac-dinh);')
    expect(mainCss).toContain(
      '--default-mono-font-family: var(--gtdd-phong-mono-mac-dinh);')
  })

  it('toàn src chỉ dùng lưới cột thuộc thang đã ánh xạ', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(
            /(?<![\w-])grid-(?:cols|rows)-(?:[0-9]+|none|subgrid)(?![\w-])/g) ?? [])
            dung.add(trung)
        }
      }
    }
    quet(goc)
    // Template nhà chỉ dùng grid-cols-1…6/10 (đợt 48); cột
    // 7/8/9/11/12/none/subgrid và toàn bộ grid-rows-* là thang
    // hoàn thiện ở đợt 56, chưa nơi nào dùng.
    expect([...dung].sort()).toEqual([
      'grid-cols-1', 'grid-cols-10', 'grid-cols-2', 'grid-cols-3',
      'grid-cols-4', 'grid-cols-5', 'grid-cols-6',
    ])
  })
})

// Bảng màu ấm còn lại (#1049 đợt 57): red/orange/yellow/lime đủ
// bậc 50–950 qua token --gtdd-do/cam/vang/chanh-*, giữ nguyên tên
// lớp; bảng màu còn lại (green/emerald/teal/sky/indigo/purple/
// fuchsia/pink, slate/gray/zinc/stone, taupe/mauve/mist/olive)
// để đợt sau.
describe('bảng màu ấm Tailwind qua token (#1049 đợt 57)', () => {
  it('token màu ấm khai đúng mặc định cũ, @theme ánh xạ đủ', () => {
    const mau: Record<string, [string, string]> = {
      'red-50': ['--gtdd-do-50', 'oklch(97.1% 0.013 17.38)'],
      'red-100': ['--gtdd-do-100', 'oklch(93.6% 0.032 17.717)'],
      'red-200': ['--gtdd-do-200', 'oklch(88.5% 0.062 18.334)'],
      'red-300': ['--gtdd-do-300', 'oklch(80.8% 0.114 19.571)'],
      'red-400': ['--gtdd-do-400', 'oklch(70.4% 0.191 22.216)'],
      'red-500': ['--gtdd-do-500', 'oklch(63.7% 0.237 25.331)'],
      'red-600': ['--gtdd-do-600', 'oklch(57.7% 0.245 27.325)'],
      'red-700': ['--gtdd-do-700', 'oklch(50.5% 0.213 27.518)'],
      'red-800': ['--gtdd-do-800', 'oklch(44.4% 0.177 26.899)'],
      'red-900': ['--gtdd-do-900', 'oklch(39.6% 0.141 25.723)'],
      'red-950': ['--gtdd-do-950', 'oklch(25.8% 0.092 26.042)'],
      'orange-50': ['--gtdd-cam-50', 'oklch(98% 0.016 73.684)'],
      'orange-100': ['--gtdd-cam-100', 'oklch(95.4% 0.038 75.164)'],
      'orange-200': ['--gtdd-cam-200', 'oklch(90.1% 0.076 70.697)'],
      'orange-300': ['--gtdd-cam-300', 'oklch(83.7% 0.128 66.29)'],
      'orange-400': ['--gtdd-cam-400', 'oklch(75% 0.183 55.934)'],
      'orange-500': ['--gtdd-cam-500', 'oklch(70.5% 0.213 47.604)'],
      'orange-600': ['--gtdd-cam-600', 'oklch(64.6% 0.222 41.116)'],
      'orange-700': ['--gtdd-cam-700', 'oklch(55.3% 0.195 38.402)'],
      'orange-800': ['--gtdd-cam-800', 'oklch(47% 0.157 37.304)'],
      'orange-900': ['--gtdd-cam-900', 'oklch(40.8% 0.123 38.172)'],
      'orange-950': ['--gtdd-cam-950', 'oklch(26.6% 0.079 36.259)'],
      'yellow-50': ['--gtdd-vang-50', 'oklch(98.7% 0.026 102.212)'],
      'yellow-100': ['--gtdd-vang-100', 'oklch(97.3% 0.071 103.193)'],
      'yellow-200': ['--gtdd-vang-200', 'oklch(94.5% 0.129 101.54)'],
      'yellow-300': ['--gtdd-vang-300', 'oklch(90.5% 0.182 98.111)'],
      'yellow-400': ['--gtdd-vang-400', 'oklch(85.2% 0.199 91.936)'],
      'yellow-500': ['--gtdd-vang-500', 'oklch(79.5% 0.184 86.047)'],
      'yellow-600': ['--gtdd-vang-600', 'oklch(68.1% 0.162 75.834)'],
      'yellow-700': ['--gtdd-vang-700', 'oklch(55.4% 0.135 66.442)'],
      'yellow-800': ['--gtdd-vang-800', 'oklch(47.6% 0.114 61.907)'],
      'yellow-900': ['--gtdd-vang-900', 'oklch(42.1% 0.095 57.708)'],
      'yellow-950': ['--gtdd-vang-950', 'oklch(28.6% 0.066 53.813)'],
      'lime-50': ['--gtdd-chanh-50', 'oklch(98.6% 0.031 120.757)'],
      'lime-100': ['--gtdd-chanh-100', 'oklch(96.7% 0.067 122.328)'],
      'lime-200': ['--gtdd-chanh-200', 'oklch(93.8% 0.127 124.321)'],
      'lime-300': ['--gtdd-chanh-300', 'oklch(89.7% 0.196 126.665)'],
      'lime-400': ['--gtdd-chanh-400', 'oklch(84.1% 0.238 128.85)'],
      'lime-500': ['--gtdd-chanh-500', 'oklch(76.8% 0.233 130.85)'],
      'lime-600': ['--gtdd-chanh-600', 'oklch(64.8% 0.2 131.684)'],
      'lime-700': ['--gtdd-chanh-700', 'oklch(53.2% 0.157 131.589)'],
      'lime-800': ['--gtdd-chanh-800', 'oklch(45.3% 0.124 130.933)'],
      'lime-900': ['--gtdd-chanh-900', 'oklch(40.5% 0.101 131.063)'],
      'lime-950': ['--gtdd-chanh-950', 'oklch(27.4% 0.072 132.109)'],
    }
    for (const [bac, [token, giaTri]] of Object.entries(mau)) {
      expect(mainCss, token).toContain(`${token}: ${giaTri};`)
      expect(mainCss.split(`${token}:`).length - 1, token).toBe(1)
      expect(mainCss).toContain(`--color-${bac}: var(${token});`)
    }
  })

  it('toàn src không dùng lớp màu ấm ngoài thang đã ánh xạ', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(
            /(?<![\w-])(?:bg|text|border|ring|fill|stroke|from|to|via|divide|outline|decoration|caret|accent)-(?:red|orange|yellow|lime)-(?:50|100|200|300|400|500|600|700|800|900|950)\b/g) ?? [])
            dung.add(trung)
        }
      }
    }
    quet(goc)
    // Template nhà chưa dùng lớp màu ấm nào; ánh xạ @theme ở trên
    // hoàn thiện thang màu để lớp nội bộ/thêm sau qua token.
    expect([...dung].sort()).toEqual([])
  })
})

// Bảng màu xanh còn lại (#1049 đợt 58): green/emerald/teal/sky đủ
// bậc 50–950 qua token --gtdd-xanh-la/ngoc-luc/mong-ket/xanh-troi-*,
// giữ nguyên tên lớp; bảng màu còn lại (indigo/purple/fuchsia/pink,
// slate/gray/zinc/stone, taupe/mauve/mist/olive) để đợt sau.
describe('bảng màu xanh Tailwind qua token (#1049 đợt 58)', () => {
  it('token màu xanh khai đúng mặc định cũ, @theme ánh xạ đủ', () => {
    const mau: Record<string, [string, string]> = {
      'green-50': ['--gtdd-xanh-la-50', 'oklch(98.2% 0.018 155.826)'],
      'green-100': ['--gtdd-xanh-la-100', 'oklch(96.2% 0.044 156.743)'],
      'green-200': ['--gtdd-xanh-la-200', 'oklch(92.5% 0.084 155.995)'],
      'green-300': ['--gtdd-xanh-la-300', 'oklch(87.1% 0.15 154.449)'],
      'green-400': ['--gtdd-xanh-la-400', 'oklch(79.2% 0.209 151.711)'],
      'green-500': ['--gtdd-xanh-la-500', 'oklch(72.3% 0.219 149.579)'],
      'green-600': ['--gtdd-xanh-la-600', 'oklch(62.7% 0.194 149.214)'],
      'green-700': ['--gtdd-xanh-la-700', 'oklch(52.7% 0.154 150.069)'],
      'green-800': ['--gtdd-xanh-la-800', 'oklch(44.8% 0.119 151.328)'],
      'green-900': ['--gtdd-xanh-la-900', 'oklch(39.3% 0.095 152.535)'],
      'green-950': ['--gtdd-xanh-la-950', 'oklch(26.6% 0.065 152.934)'],
      'emerald-50': ['--gtdd-ngoc-luc-50', 'oklch(97.9% 0.021 166.113)'],
      'emerald-100': ['--gtdd-ngoc-luc-100', 'oklch(95% 0.052 163.051)'],
      'emerald-200': ['--gtdd-ngoc-luc-200', 'oklch(90.5% 0.093 164.15)'],
      'emerald-300': ['--gtdd-ngoc-luc-300', 'oklch(84.5% 0.143 164.978)'],
      'emerald-400': ['--gtdd-ngoc-luc-400', 'oklch(76.5% 0.177 163.223)'],
      'emerald-500': ['--gtdd-ngoc-luc-500', 'oklch(69.6% 0.17 162.48)'],
      'emerald-600': ['--gtdd-ngoc-luc-600', 'oklch(59.6% 0.145 163.225)'],
      'emerald-700': ['--gtdd-ngoc-luc-700', 'oklch(50.8% 0.118 165.612)'],
      'emerald-800': ['--gtdd-ngoc-luc-800', 'oklch(43.2% 0.095 166.913)'],
      'emerald-900': ['--gtdd-ngoc-luc-900', 'oklch(37.8% 0.077 168.94)'],
      'emerald-950': ['--gtdd-ngoc-luc-950', 'oklch(26.2% 0.051 172.552)'],
      'teal-50': ['--gtdd-mong-ket-50', 'oklch(98.4% 0.014 180.72)'],
      'teal-100': ['--gtdd-mong-ket-100', 'oklch(95.3% 0.051 180.801)'],
      'teal-200': ['--gtdd-mong-ket-200', 'oklch(91% 0.096 180.426)'],
      'teal-300': ['--gtdd-mong-ket-300', 'oklch(85.5% 0.138 181.071)'],
      'teal-400': ['--gtdd-mong-ket-400', 'oklch(77.7% 0.152 181.912)'],
      'teal-500': ['--gtdd-mong-ket-500', 'oklch(70.4% 0.14 182.503)'],
      'teal-600': ['--gtdd-mong-ket-600', 'oklch(60% 0.118 184.704)'],
      'teal-700': ['--gtdd-mong-ket-700', 'oklch(51.1% 0.096 186.391)'],
      'teal-800': ['--gtdd-mong-ket-800', 'oklch(43.7% 0.078 188.216)'],
      'teal-900': ['--gtdd-mong-ket-900', 'oklch(38.6% 0.063 188.416)'],
      'teal-950': ['--gtdd-mong-ket-950', 'oklch(27.7% 0.046 192.524)'],
      'sky-50': ['--gtdd-xanh-troi-50', 'oklch(97.7% 0.013 236.62)'],
      'sky-100': ['--gtdd-xanh-troi-100', 'oklch(95.1% 0.026 236.824)'],
      'sky-200': ['--gtdd-xanh-troi-200', 'oklch(90.1% 0.058 230.902)'],
      'sky-300': ['--gtdd-xanh-troi-300', 'oklch(82.8% 0.111 230.318)'],
      'sky-400': ['--gtdd-xanh-troi-400', 'oklch(74.6% 0.16 232.661)'],
      'sky-500': ['--gtdd-xanh-troi-500', 'oklch(68.5% 0.169 237.323)'],
      'sky-600': ['--gtdd-xanh-troi-600', 'oklch(58.8% 0.158 241.966)'],
      'sky-700': ['--gtdd-xanh-troi-700', 'oklch(50% 0.134 242.749)'],
      'sky-800': ['--gtdd-xanh-troi-800', 'oklch(44.3% 0.11 240.79)'],
      'sky-900': ['--gtdd-xanh-troi-900', 'oklch(39.1% 0.09 240.876)'],
      'sky-950': ['--gtdd-xanh-troi-950', 'oklch(29.3% 0.066 243.157)'],
    }
    for (const [bac, [token, giaTri]] of Object.entries(mau)) {
      expect(mainCss, token).toContain(`${token}: ${giaTri};`)
      expect(mainCss.split(`${token}:`).length - 1, token).toBe(1)
      expect(mainCss).toContain(`--color-${bac}: var(${token});`)
    }
  })

  it('toàn src không dùng lớp màu xanh ngoài thang đã ánh xạ', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(
            /(?<![\w-])(?:bg|text|border|ring|fill|stroke|from|to|via|divide|outline|decoration|caret|accent)-(?:green|emerald|teal|sky)-(?:50|100|200|300|400|500|600|700|800|900|950)\b/g) ?? [])
            dung.add(trung)
        }
      }
    }
    quet(goc)
    // Template nhà chưa dùng lớp màu xanh nào; ánh xạ @theme ở trên
    // hoàn thiện thang màu để lớp nội bộ/thêm sau qua token.
    expect([...dung].sort()).toEqual([])
  })
})

// Bảng màu tím/hồng còn lại (#1049 đợt 59): indigo/purple/fuchsia/pink đủ
// bậc 50–950 qua token --gtdd-xanh-tim/tia/van-anh/phan-hong-*,
// giữ nguyên tên lớp; bảng màu còn lại (slate/gray/zinc/stone,
// taupe/mauve/mist/olive) để đợt sau.
describe('bảng màu tím/hồng Tailwind qua token (#1049 đợt 59)', () => {
  it('token màu tím/hồng khai đúng mặc định cũ, @theme ánh xạ đủ', () => {
    const mau: Record<string, [string, string]> = {
      'indigo-50': ['--gtdd-xanh-tim-50', 'oklch(96.2% 0.018 272.314)'],
      'indigo-100': ['--gtdd-xanh-tim-100', 'oklch(93% 0.034 272.788)'],
      'indigo-200': ['--gtdd-xanh-tim-200', 'oklch(87% 0.065 274.039)'],
      'indigo-300': ['--gtdd-xanh-tim-300', 'oklch(78.5% 0.115 274.713)'],
      'indigo-400': ['--gtdd-xanh-tim-400', 'oklch(67.3% 0.182 276.935)'],
      'indigo-500': ['--gtdd-xanh-tim-500', 'oklch(58.5% 0.233 277.117)'],
      'indigo-600': ['--gtdd-xanh-tim-600', 'oklch(51.1% 0.262 276.966)'],
      'indigo-700': ['--gtdd-xanh-tim-700', 'oklch(45.7% 0.24 277.023)'],
      'indigo-800': ['--gtdd-xanh-tim-800', 'oklch(39.8% 0.195 277.366)'],
      'indigo-900': ['--gtdd-xanh-tim-900', 'oklch(35.9% 0.144 278.697)'],
      'indigo-950': ['--gtdd-xanh-tim-950', 'oklch(25.7% 0.09 281.288)'],
      'purple-50': ['--gtdd-tia-50', 'oklch(97.7% 0.014 308.299)'],
      'purple-100': ['--gtdd-tia-100', 'oklch(94.6% 0.033 307.174)'],
      'purple-200': ['--gtdd-tia-200', 'oklch(90.2% 0.063 306.703)'],
      'purple-300': ['--gtdd-tia-300', 'oklch(82.7% 0.119 306.383)'],
      'purple-400': ['--gtdd-tia-400', 'oklch(71.4% 0.203 305.504)'],
      'purple-500': ['--gtdd-tia-500', 'oklch(62.7% 0.265 303.9)'],
      'purple-600': ['--gtdd-tia-600', 'oklch(55.8% 0.288 302.321)'],
      'purple-700': ['--gtdd-tia-700', 'oklch(49.6% 0.265 301.924)'],
      'purple-800': ['--gtdd-tia-800', 'oklch(43.8% 0.218 303.724)'],
      'purple-900': ['--gtdd-tia-900', 'oklch(38.1% 0.176 304.987)'],
      'purple-950': ['--gtdd-tia-950', 'oklch(29.1% 0.149 302.717)'],
      'fuchsia-50': ['--gtdd-van-anh-50', 'oklch(97.7% 0.017 320.058)'],
      'fuchsia-100': ['--gtdd-van-anh-100', 'oklch(95.2% 0.037 318.852)'],
      'fuchsia-200': ['--gtdd-van-anh-200', 'oklch(90.3% 0.076 319.62)'],
      'fuchsia-300': ['--gtdd-van-anh-300', 'oklch(83.3% 0.145 321.434)'],
      'fuchsia-400': ['--gtdd-van-anh-400', 'oklch(74% 0.238 322.16)'],
      'fuchsia-500': ['--gtdd-van-anh-500', 'oklch(66.7% 0.295 322.15)'],
      'fuchsia-600': ['--gtdd-van-anh-600', 'oklch(59.1% 0.293 322.896)'],
      'fuchsia-700': ['--gtdd-van-anh-700', 'oklch(51.8% 0.253 323.949)'],
      'fuchsia-800': ['--gtdd-van-anh-800', 'oklch(45.2% 0.211 324.591)'],
      'fuchsia-900': ['--gtdd-van-anh-900', 'oklch(40.1% 0.17 325.612)'],
      'fuchsia-950': ['--gtdd-van-anh-950', 'oklch(29.3% 0.136 325.661)'],
      'pink-50': ['--gtdd-phan-hong-50', 'oklch(97.1% 0.014 343.198)'],
      'pink-100': ['--gtdd-phan-hong-100', 'oklch(94.8% 0.028 342.258)'],
      'pink-200': ['--gtdd-phan-hong-200', 'oklch(89.9% 0.061 343.231)'],
      'pink-300': ['--gtdd-phan-hong-300', 'oklch(82.3% 0.12 346.018)'],
      'pink-400': ['--gtdd-phan-hong-400', 'oklch(71.8% 0.202 349.761)'],
      'pink-500': ['--gtdd-phan-hong-500', 'oklch(65.6% 0.241 354.308)'],
      'pink-600': ['--gtdd-phan-hong-600', 'oklch(59.2% 0.249 0.584)'],
      'pink-700': ['--gtdd-phan-hong-700', 'oklch(52.5% 0.223 3.958)'],
      'pink-800': ['--gtdd-phan-hong-800', 'oklch(45.9% 0.187 3.815)'],
      'pink-900': ['--gtdd-phan-hong-900', 'oklch(40.8% 0.153 2.432)'],
      'pink-950': ['--gtdd-phan-hong-950', 'oklch(28.4% 0.109 3.907)'],
    }
    for (const [bac, [token, giaTri]] of Object.entries(mau)) {
      expect(mainCss, token).toContain(`${token}: ${giaTri};`)
      expect(mainCss.split(`${token}:`).length - 1, token).toBe(1)
      expect(mainCss).toContain(`--color-${bac}: var(${token});`)
    }
  })

  it('toàn src không dùng lớp màu tím/hồng ngoài thang đã ánh xạ', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(
            /(?<![\w-])(?:bg|text|border|ring|fill|stroke|from|to|via|divide|outline|decoration|caret|accent)-(?:indigo|purple|fuchsia|pink)-(?:50|100|200|300|400|500|600|700|800|900|950)\b/g) ?? [])
            dung.add(trung)
        }
      }
    }
    quet(goc)
    // Template nhà chưa dùng lớp màu tím/hồng nào; ánh xạ @theme ở trên
    // hoàn thiện thang màu để lớp nội bộ/thêm sau qua token.
    expect([...dung].sort()).toEqual([])
  })
})

// Bảng màu xám còn lại (#1049 đợt 60): slate/gray/zinc/stone đủ
// bậc 50–950 qua token --gtdd-da-phien/xam-tro/kem/da-*,
// giữ nguyên tên lớp; bảng màu còn lại (taupe/mauve/mist/olive)
// để đợt sau.
describe('bảng màu xám Tailwind qua token (#1049 đợt 60)', () => {
  it('token màu xám khai đúng mặc định cũ, @theme ánh xạ đủ', () => {
    const mau: Record<string, [string, string]> = {
      'slate-50': ['--gtdd-da-phien-50', 'oklch(98.4% 0.003 247.858)'],
      'slate-100': ['--gtdd-da-phien-100', 'oklch(96.8% 0.007 247.896)'],
      'slate-200': ['--gtdd-da-phien-200', 'oklch(92.9% 0.013 255.508)'],
      'slate-300': ['--gtdd-da-phien-300', 'oklch(86.9% 0.022 252.894)'],
      'slate-400': ['--gtdd-da-phien-400', 'oklch(70.4% 0.04 256.788)'],
      'slate-500': ['--gtdd-da-phien-500', 'oklch(55.4% 0.046 257.417)'],
      'slate-600': ['--gtdd-da-phien-600', 'oklch(44.6% 0.043 257.281)'],
      'slate-700': ['--gtdd-da-phien-700', 'oklch(37.2% 0.044 257.287)'],
      'slate-800': ['--gtdd-da-phien-800', 'oklch(27.9% 0.041 260.031)'],
      'slate-900': ['--gtdd-da-phien-900', 'oklch(20.8% 0.042 265.755)'],
      'slate-950': ['--gtdd-da-phien-950', 'oklch(12.9% 0.042 264.695)'],
      'gray-50': ['--gtdd-xam-tro-50', 'oklch(98.5% 0.002 247.839)'],
      'gray-100': ['--gtdd-xam-tro-100', 'oklch(96.7% 0.003 264.542)'],
      'gray-200': ['--gtdd-xam-tro-200', 'oklch(92.8% 0.006 264.531)'],
      'gray-300': ['--gtdd-xam-tro-300', 'oklch(87.2% 0.01 258.338)'],
      'gray-400': ['--gtdd-xam-tro-400', 'oklch(70.7% 0.022 261.325)'],
      'gray-500': ['--gtdd-xam-tro-500', 'oklch(55.1% 0.027 264.364)'],
      'gray-600': ['--gtdd-xam-tro-600', 'oklch(44.6% 0.03 256.802)'],
      'gray-700': ['--gtdd-xam-tro-700', 'oklch(37.3% 0.034 259.733)'],
      'gray-800': ['--gtdd-xam-tro-800', 'oklch(27.8% 0.033 256.848)'],
      'gray-900': ['--gtdd-xam-tro-900', 'oklch(21% 0.034 264.665)'],
      'gray-950': ['--gtdd-xam-tro-950', 'oklch(13% 0.028 261.692)'],
      'zinc-50': ['--gtdd-kem-50', 'oklch(98.5% 0 none)'],
      'zinc-100': ['--gtdd-kem-100', 'oklch(96.7% 0.001 286.375)'],
      'zinc-200': ['--gtdd-kem-200', 'oklch(92% 0.004 286.32)'],
      'zinc-300': ['--gtdd-kem-300', 'oklch(87.1% 0.006 286.286)'],
      'zinc-400': ['--gtdd-kem-400', 'oklch(70.5% 0.015 286.067)'],
      'zinc-500': ['--gtdd-kem-500', 'oklch(55.2% 0.016 285.938)'],
      'zinc-600': ['--gtdd-kem-600', 'oklch(44.2% 0.017 285.786)'],
      'zinc-700': ['--gtdd-kem-700', 'oklch(37% 0.013 285.805)'],
      'zinc-800': ['--gtdd-kem-800', 'oklch(27.4% 0.006 286.033)'],
      'zinc-900': ['--gtdd-kem-900', 'oklch(21% 0.006 285.885)'],
      'zinc-950': ['--gtdd-kem-950', 'oklch(14.1% 0.005 285.823)'],
      'stone-50': ['--gtdd-da-50', 'oklch(98.5% 0.001 106.423)'],
      'stone-100': ['--gtdd-da-100', 'oklch(97% 0.001 106.424)'],
      'stone-200': ['--gtdd-da-200', 'oklch(92.3% 0.003 48.717)'],
      'stone-300': ['--gtdd-da-300', 'oklch(86.9% 0.005 56.366)'],
      'stone-400': ['--gtdd-da-400', 'oklch(70.9% 0.01 56.259)'],
      'stone-500': ['--gtdd-da-500', 'oklch(55.3% 0.013 58.071)'],
      'stone-600': ['--gtdd-da-600', 'oklch(44.4% 0.011 73.639)'],
      'stone-700': ['--gtdd-da-700', 'oklch(37.4% 0.01 67.558)'],
      'stone-800': ['--gtdd-da-800', 'oklch(26.8% 0.007 34.298)'],
      'stone-900': ['--gtdd-da-900', 'oklch(21.6% 0.006 56.043)'],
      'stone-950': ['--gtdd-da-950', 'oklch(14.7% 0.004 49.25)'],
    }
    for (const [bac, [token, giaTri]] of Object.entries(mau)) {
      expect(mainCss, token).toContain(`${token}: ${giaTri};`)
      expect(mainCss.split(`${token}:`).length - 1, token).toBe(1)
      expect(mainCss).toContain(`--color-${bac}: var(${token});`)
    }
  })

  it('toàn src không dùng lớp màu xám ngoài thang đã ánh xạ', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(
            /(?<![\w-])(?:bg|text|border|ring|fill|stroke|from|to|via|divide|outline|decoration|caret|accent)-(?:slate|gray|zinc|stone)-(?:50|100|200|300|400|500|600|700|800|900|950)\b/g) ?? [])
            dung.add(trung)
        }
      }
    }
    quet(goc)
    // Template nhà chưa dùng lớp màu xám nào; ánh xạ @theme ở trên
    // hoàn thiện thang màu để lớp nội bộ/thêm sau qua token.
    expect([...dung].sort()).toEqual([])
  })
})

// Bảng màu còn lại cuối cùng (#1049 đợt 61): taupe/mauve/mist/olive
// đủ bậc 50–950 qua token --gtdd-nau-xam/tim-khoi/suong-mu/xanh-reu-*,
// giữ nguyên tên lớp; đây là 4 họ màu cuối của bảng màu mặc định
// Tailwind 4.
describe('bảng màu còn lại Tailwind qua token (#1049 đợt 61)', () => {
  it('token màu còn lại khai đúng mặc định cũ, @theme ánh xạ đủ', () => {
    const mau: Record<string, [string, string]> = {
      'taupe-50': ['--gtdd-nau-xam-50', 'oklch(98.6% 0.002 67.8)'],
      'taupe-100': ['--gtdd-nau-xam-100', 'oklch(96% 0.002 17.2)'],
      'taupe-200': ['--gtdd-nau-xam-200', 'oklch(92.2% 0.005 34.3)'],
      'taupe-300': ['--gtdd-nau-xam-300', 'oklch(86.8% 0.007 39.5)'],
      'taupe-400': ['--gtdd-nau-xam-400', 'oklch(71.4% 0.014 41.2)'],
      'taupe-500': ['--gtdd-nau-xam-500', 'oklch(54.7% 0.021 43.1)'],
      'taupe-600': ['--gtdd-nau-xam-600', 'oklch(43.8% 0.017 39.3)'],
      'taupe-700': ['--gtdd-nau-xam-700', 'oklch(36.7% 0.016 35.7)'],
      'taupe-800': ['--gtdd-nau-xam-800', 'oklch(26.8% 0.011 36.5)'],
      'taupe-900': ['--gtdd-nau-xam-900', 'oklch(21.4% 0.009 43.1)'],
      'taupe-950': ['--gtdd-nau-xam-950', 'oklch(14.7% 0.004 49.3)'],
      'mauve-50': ['--gtdd-tim-khoi-50', 'oklch(98.5% 0 none)'],
      'mauve-100': ['--gtdd-tim-khoi-100', 'oklch(96% 0.003 325.6)'],
      'mauve-200': ['--gtdd-tim-khoi-200', 'oklch(92.2% 0.005 325.62)'],
      'mauve-300': ['--gtdd-tim-khoi-300', 'oklch(86.5% 0.012 325.68)'],
      'mauve-400': ['--gtdd-tim-khoi-400', 'oklch(71.1% 0.019 323.02)'],
      'mauve-500': ['--gtdd-tim-khoi-500', 'oklch(54.2% 0.034 322.5)'],
      'mauve-600': ['--gtdd-tim-khoi-600', 'oklch(43.5% 0.029 321.78)'],
      'mauve-700': ['--gtdd-tim-khoi-700', 'oklch(36.4% 0.029 323.89)'],
      'mauve-800': ['--gtdd-tim-khoi-800', 'oklch(26.3% 0.024 320.12)'],
      'mauve-900': ['--gtdd-tim-khoi-900', 'oklch(21.2% 0.019 322.12)'],
      'mauve-950': ['--gtdd-tim-khoi-950', 'oklch(14.5% 0.008 326)'],
      'mist-50': ['--gtdd-suong-mu-50', 'oklch(98.7% 0.002 197.1)'],
      'mist-100': ['--gtdd-suong-mu-100', 'oklch(96.3% 0.002 197.1)'],
      'mist-200': ['--gtdd-suong-mu-200', 'oklch(92.5% 0.005 214.3)'],
      'mist-300': ['--gtdd-suong-mu-300', 'oklch(87.2% 0.007 219.6)'],
      'mist-400': ['--gtdd-suong-mu-400', 'oklch(72.3% 0.014 214.4)'],
      'mist-500': ['--gtdd-suong-mu-500', 'oklch(56% 0.021 213.5)'],
      'mist-600': ['--gtdd-suong-mu-600', 'oklch(45% 0.017 213.2)'],
      'mist-700': ['--gtdd-suong-mu-700', 'oklch(37.8% 0.015 216)'],
      'mist-800': ['--gtdd-suong-mu-800', 'oklch(27.5% 0.011 216.9)'],
      'mist-900': ['--gtdd-suong-mu-900', 'oklch(21.8% 0.008 223.9)'],
      'mist-950': ['--gtdd-suong-mu-950', 'oklch(14.8% 0.004 228.8)'],
      'olive-50': ['--gtdd-xanh-reu-50', 'oklch(98.8% 0.003 106.5)'],
      'olive-100': ['--gtdd-xanh-reu-100', 'oklch(96.6% 0.005 106.5)'],
      'olive-200': ['--gtdd-xanh-reu-200', 'oklch(93% 0.007 106.5)'],
      'olive-300': ['--gtdd-xanh-reu-300', 'oklch(88% 0.011 106.6)'],
      'olive-400': ['--gtdd-xanh-reu-400', 'oklch(73.7% 0.021 106.9)'],
      'olive-500': ['--gtdd-xanh-reu-500', 'oklch(58% 0.031 107.3)'],
      'olive-600': ['--gtdd-xanh-reu-600', 'oklch(46.6% 0.025 107.3)'],
      'olive-700': ['--gtdd-xanh-reu-700', 'oklch(39.4% 0.023 107.4)'],
      'olive-800': ['--gtdd-xanh-reu-800', 'oklch(28.6% 0.016 107.4)'],
      'olive-900': ['--gtdd-xanh-reu-900', 'oklch(22.8% 0.013 107.4)'],
      'olive-950': ['--gtdd-xanh-reu-950', 'oklch(15.3% 0.006 107.1)'],
    }
    for (const [bac, [token, giaTri]] of Object.entries(mau)) {
      expect(mainCss, token).toContain(`${token}: ${giaTri};`)
      expect(mainCss.split(`${token}:`).length - 1, token).toBe(1)
      expect(mainCss).toContain(`--color-${bac}: var(${token});`)
    }
  })

  it('toàn src không dùng lớp màu còn lại ngoài thang đã ánh xạ', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(
            /(?<![\w-])(?:bg|text|border|ring|fill|stroke|from|to|via|divide|outline|decoration|caret|accent)-(?:taupe|mauve|mist|olive)-(?:50|100|200|300|400|500|600|700|800|900|950)\b/g) ?? [])
            dung.add(trung)
        }
      }
    }
    quet(goc)
    // Template nhà chưa dùng lớp màu còn lại nào; ánh xạ @theme ở trên
    // hoàn thiện thang màu để lớp nội bộ/thêm sau qua token.
    expect([...dung].sort()).toEqual([])
  })
})

// Hoàn thiện màu biểu đồ (#1049 đợt 62): blue/violet/amber/rose/cyan
// đủ bậc 50–950 qua token --gtdd-xanh-duong/tim/ho-phach/hong/luc-lam-*
// (400/500 từ đợt 55, 45 bậc còn lại đợt 62), giữ nguyên tên lớp;
// sau đợt này toàn bộ họ màu mặc định Tailwind 4 đã qua token.
describe('hoàn thiện màu biểu đồ Tailwind qua token (#1049 đợt 62)', () => {
  it('token màu biểu đồ khai đúng mặc định cũ, @theme ánh xạ đủ 55 bậc', () => {
    const mau: Record<string, [string, string]> = {
      'blue-50': ['--gtdd-xanh-duong-50', 'oklch(97% 0.014 254.604)'],
      'blue-100': ['--gtdd-xanh-duong-100', 'oklch(93.2% 0.032 255.585)'],
      'blue-200': ['--gtdd-xanh-duong-200', 'oklch(88.2% 0.059 254.128)'],
      'blue-300': ['--gtdd-xanh-duong-300', 'oklch(80.9% 0.105 251.813)'],
      'blue-400': ['--gtdd-xanh-duong-400', 'oklch(70.7% 0.165 254.624)'],
      'blue-500': ['--gtdd-xanh-duong-500', 'oklch(62.3% 0.214 259.815)'],
      'blue-600': ['--gtdd-xanh-duong-600', 'oklch(54.6% 0.245 262.881)'],
      'blue-700': ['--gtdd-xanh-duong-700', 'oklch(48.8% 0.243 264.376)'],
      'blue-800': ['--gtdd-xanh-duong-800', 'oklch(42.4% 0.199 265.638)'],
      'blue-900': ['--gtdd-xanh-duong-900', 'oklch(37.9% 0.146 265.522)'],
      'blue-950': ['--gtdd-xanh-duong-950', 'oklch(28.2% 0.091 267.935)'],
      'violet-50': ['--gtdd-tim-50', 'oklch(96.9% 0.016 293.756)'],
      'violet-100': ['--gtdd-tim-100', 'oklch(94.3% 0.029 294.588)'],
      'violet-200': ['--gtdd-tim-200', 'oklch(89.4% 0.057 293.283)'],
      'violet-300': ['--gtdd-tim-300', 'oklch(81.1% 0.111 293.571)'],
      'violet-400': ['--gtdd-tim-400', 'oklch(70.2% 0.183 293.541)'],
      'violet-500': ['--gtdd-tim-500', 'oklch(60.6% 0.25 292.717)'],
      'violet-600': ['--gtdd-tim-600', 'oklch(54.1% 0.281 293.009)'],
      'violet-700': ['--gtdd-tim-700', 'oklch(49.1% 0.27 292.581)'],
      'violet-800': ['--gtdd-tim-800', 'oklch(43.2% 0.232 292.759)'],
      'violet-900': ['--gtdd-tim-900', 'oklch(38% 0.189 293.745)'],
      'violet-950': ['--gtdd-tim-950', 'oklch(28.3% 0.141 291.089)'],
      'amber-50': ['--gtdd-ho-phach-50', 'oklch(98.7% 0.022 95.277)'],
      'amber-100': ['--gtdd-ho-phach-100', 'oklch(96.2% 0.059 95.617)'],
      'amber-200': ['--gtdd-ho-phach-200', 'oklch(92.4% 0.12 95.746)'],
      'amber-300': ['--gtdd-ho-phach-300', 'oklch(87.9% 0.169 91.605)'],
      'amber-400': ['--gtdd-ho-phach-400', 'oklch(82.8% 0.189 84.429)'],
      'amber-500': ['--gtdd-ho-phach-500', 'oklch(76.9% 0.188 70.08)'],
      'amber-600': ['--gtdd-ho-phach-600', 'oklch(66.6% 0.179 58.318)'],
      'amber-700': ['--gtdd-ho-phach-700', 'oklch(55.5% 0.163 48.998)'],
      'amber-800': ['--gtdd-ho-phach-800', 'oklch(47.3% 0.137 46.201)'],
      'amber-900': ['--gtdd-ho-phach-900', 'oklch(41.4% 0.112 45.904)'],
      'amber-950': ['--gtdd-ho-phach-950', 'oklch(27.9% 0.077 45.635)'],
      'rose-50': ['--gtdd-hong-50', 'oklch(96.9% 0.015 12.422)'],
      'rose-100': ['--gtdd-hong-100', 'oklch(94.1% 0.03 12.58)'],
      'rose-200': ['--gtdd-hong-200', 'oklch(89.2% 0.058 10.001)'],
      'rose-300': ['--gtdd-hong-300', 'oklch(81% 0.117 11.638)'],
      'rose-400': ['--gtdd-hong-400', 'oklch(71.2% 0.194 13.428)'],
      'rose-500': ['--gtdd-hong-500', 'oklch(64.5% 0.246 16.439)'],
      'rose-600': ['--gtdd-hong-600', 'oklch(58.6% 0.253 17.585)'],
      'rose-700': ['--gtdd-hong-700', 'oklch(51.4% 0.222 16.935)'],
      'rose-800': ['--gtdd-hong-800', 'oklch(45.5% 0.188 13.697)'],
      'rose-900': ['--gtdd-hong-900', 'oklch(41% 0.159 10.272)'],
      'rose-950': ['--gtdd-hong-950', 'oklch(27.1% 0.105 12.094)'],
      'cyan-50': ['--gtdd-luc-lam-50', 'oklch(98.4% 0.019 200.873)'],
      'cyan-100': ['--gtdd-luc-lam-100', 'oklch(95.6% 0.045 203.388)'],
      'cyan-200': ['--gtdd-luc-lam-200', 'oklch(91.7% 0.08 205.041)'],
      'cyan-300': ['--gtdd-luc-lam-300', 'oklch(86.5% 0.127 207.078)'],
      'cyan-400': ['--gtdd-luc-lam-400', 'oklch(78.9% 0.154 211.53)'],
      'cyan-500': ['--gtdd-luc-lam-500', 'oklch(71.5% 0.143 215.221)'],
      'cyan-600': ['--gtdd-luc-lam-600', 'oklch(60.9% 0.126 221.723)'],
      'cyan-700': ['--gtdd-luc-lam-700', 'oklch(52% 0.105 223.128)'],
      'cyan-800': ['--gtdd-luc-lam-800', 'oklch(45% 0.085 224.283)'],
      'cyan-900': ['--gtdd-luc-lam-900', 'oklch(39.8% 0.07 227.392)'],
      'cyan-950': ['--gtdd-luc-lam-950', 'oklch(30.2% 0.056 229.695)'],
    }
    for (const [bac, [token, giaTri]] of Object.entries(mau)) {
      expect(mainCss, token).toContain(`${token}: ${giaTri};`)
      expect(mainCss.split(`${token}:`).length - 1, token).toBe(1)
      expect(mainCss).toContain(`--color-${bac}: var(${token});`)
    }
  })

  it('toàn src không dùng lớp màu biểu đồ ngoài thang đã ánh xạ', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(
            /(?<![\w-])(?:bg|text|border|ring|fill|stroke|from|to|via|divide|outline|decoration|caret|accent)-(?:blue|violet|amber|rose|cyan)-(?:50|100|200|300|400|500|600|700|800|900|950)\b/g) ?? [])
            dung.add(trung)
        }
      }
    }
    quet(goc)
    // Template nhà chưa dùng lớp màu biểu đồ nào; ánh xạ @theme ở trên
    // hoàn thiện thang màu để lớp nội bộ/thêm sau qua token.
    expect([...dung].sort()).toEqual([])
  })
})

// Mặc định phông còn lại + rà soát cuối (#1049 đợt 63): đặc trưng/biến
// thể phông preflight qua token normal; đối chiếu theme.css Tailwind 4
// (419 biến mặc định) chỉ còn 5 --breakpoint-* không qua token vì điều
// kiện @media không nhận var(). Lớp cấu trúc không thang @theme giữ
// nguyên tên lớp, kiểm kê khoá để đợt sau xét tiêu chí đóng #1049.
describe('mặc định phông + rà soát cuối token Tailwind (#1049 đợt 63)', () => {
  it('token đặc trưng/biến thể phông khai normal, @theme ánh xạ đủ 4 mặc định', () => {
    for (const token of ['--gtdd-dac-trung-phong-mac-dinh', '--gtdd-bien-the-phong-mac-dinh']) {
      expect(mainCss, token).toContain(`${token}: normal;`)
      expect(mainCss.split(`${token}:`).length - 1, token).toBe(1)
    }
    expect(mainCss).toContain(
      '--default-font-feature-settings: var(--gtdd-dac-trung-phong-mac-dinh);')
    expect(mainCss).toContain(
      '--default-font-variation-settings: var(--gtdd-bien-the-phong-mac-dinh);')
    expect(mainCss).toContain(
      '--default-mono-font-feature-settings: var(--gtdd-dac-trung-phong-mac-dinh);')
    expect(mainCss).toContain(
      '--default-mono-font-variation-settings: var(--gtdd-bien-the-phong-mac-dinh);')
    // Kiểm kê cuối khối @theme inline: 446 ánh xạ qua token --gtdd-*
    // (414/419 biến mặc định Tailwind 4 + biến phụ line-height +
    // --shadow-toast nhà), không ánh xạ điểm ngắt nào. Số 468 ghi ở
    // đợt 63/64 là tổng toàn file main.css (446 trong @theme + 22
    // ánh xạ --ui-*/lưới ngoài khối) — đợt 65 sửa lại đúng khối.
    const khoiTheme = mainCss.split('@theme inline {')[1]!.split('\n}')[0]!
    const anhXa = khoiTheme.match(/^\s+--[a-z0-9-]+:\s*var\(--gtdd-/gm) ?? []
    expect(anhXa.length).toBe(446)
    expect(khoiTheme).not.toMatch(/^\s+--breakpoint-[a-z0-9-]+:/m)
  })

  it('kiểm kê lớp cấu trúc không thang @theme còn dùng toàn src', () => {
    const goc = join(__dirname, '..', 'src')
    const dung = new Set<string>()
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          for (const trung of ma.match(
            /(?<![\w-])(?:col-span|row-span|col-start|col-end|row-start|row-end)-(?:\d+|full|auto)\b|(?<![\w-])flex-(?:1|auto|initial|none)\b|(?<![\w-])(?:shrink|grow)(?:-\d+)?\b|(?<![\w-])ease-linear\b/g) ?? [])
            dung.add(trung)
        }
      }
    }
    quet(goc)
    // col-span/row-span/col-start/row-start/flex-1/flex-none/shrink/grow
    // là lớp cấu trúc, ease-linear giá trị cứng trong tiện ích: cả nhóm
    // không có thang @theme trong Tailwind 4 nên giữ nguyên tên lớp.
    expect([...dung].sort()).toEqual([
      'col-span-1', 'col-span-2', 'col-span-3', 'col-span-5',
      'col-span-7', 'col-span-full', 'flex-1', 'flex-none', 'grow',
      'shrink', 'shrink-0',
    ])
  })
})

// Rà soát cuối điểm ngắt (#1049 đợt 64): 5 --breakpoint-* là ngoại lệ
// duy nhất còn lại của theme.css Tailwind 4 (414/419 biến qua token ở
// đợt 63) vì điều kiện @media không nhận var() — đã thử ánh xạ sang
// token và build thật, Tailwind sinh @media (width >= var(...)) không
// hợp lệ, LightningCSS báo lỗi và build đỏ. Kiểm kê khoá biến thể
// điểm ngắt + @media/@container cứng toàn src để xét đóng #1049.
describe('rà soát cuối điểm ngắt token Tailwind (#1049 đợt 64)', () => {
  const quetSrc = (thuMuc: string, xuLy: (ma: string) => void) => {
    for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
      const duong = join(thuMuc, muc.name)
      if (muc.isDirectory()) quetSrc(duong, xuLy)
      else if (/\.(vue|ts|css)$/.test(muc.name)) {
        xuLy(readFileSync(duong, 'utf8')
          .replace(/\/\*[\s\S]*?\*\//g, '')
          .replace(/<!--[\s\S]*?-->/g, '')
          .replace(/\/\/[^\n]*/g, ''))
      }
    }
  }

  it('không ánh xạ --breakpoint-* qua var() trong @theme', () => {
    const khoiTheme = mainCss.split('@theme inline {')[1]!.split('\n}\n')[0]!
    expect(khoiTheme).not.toMatch(/^\s+--breakpoint-[a-z0-9-]+:/m)
  })

  it('kiểm kê biến thể điểm ngắt còn dùng toàn src', () => {
    const dung = new Set<string>()
    quetSrc(join(__dirname, '..', 'src'), (ma) => {
      for (const trung of ma.match(
        /(?<![\w-])((?:max-)?(?:sm|md|lg|xl|2xl)):/g) ?? [])
        dung.add(trung.slice(0, -1))
    })
    // Biến thể trần 2xl, max-xl và max-md chưa dùng ở đâu (max-md hết
    // dùng từ 30/12/2026 khi danh sách người Chỉ in CCCD vào thanh bên);
    // các biến thể còn lại dùng mặc định 40/48/64/80/96rem của Tailwind 4.
    expect([...dung].sort()).toEqual([
      'lg', 'max-2xl', 'max-lg', 'max-sm', 'md', 'sm', 'xl',
    ])
  })

  it('kiểm kê @media/@container cứng và ease-linear toàn src', () => {
    const dieuKien = new Set<string>()
    let easeLinear = 0
    quetSrc(join(__dirname, '..', 'src'), (ma) => {
      for (const trung of ma.matchAll(/@(media|container)\s+([^{]+)\{/g))
        dieuKien.add(`@${trung[1]} ${trung[2]!.trim()}`)
      easeLinear += ma.match(/(?<![\w-])ease-linear\b/g)?.length ?? 0
    })
    // Điều kiện CSS không nhận var() nên các mốc cứng này giữ nguyên:
    // 859px (khung hẹp dùng chung), container
    // nd-form 440/520/640px, pointer/reduced-motion/forced-colors/print không số.
    expect([...dieuKien].sort()).toEqual([
      '@container nd-form (max-width: 440px)',
      '@container nd-form (max-width: 520px)',
      '@container nd-form (max-width: 640px)',
      '@media (forced-colors: active)',
      '@media (max-width: 859px)',
      '@media (pointer: coarse)',
      '@media (prefers-reduced-motion: reduce)',
      '@media print',
    ])
    // ease-linear không có thang @theme và hiện không dùng ở đâu.
    expect(easeLinear).toBe(0)
  })
})

// Rà soát cuối toàn cục (#1049 đợt 65, mở rộng scripts ở đợt 66):
// arbitrary số của toast trong vite.config.ts (356px/92vw/13.5px/18px)
// đã qua token; kiểm kê khoá để xét đóng #1049 — mọi token --gtdd-*
// khai ở main.css đều có nơi dùng qua var() trong src + vite.config.ts
// + scripts (trừ 5 mốc điểm ngắt tham chiếu đợt 44, điều kiện
// @media/@container không nhận var()), mọi var() dùng đều đã khai
// (trừ 2 biến chiều cao SplitPane khai lúc chạy), và không lớp
// arbitrary nào còn số cứng trong src + vite.config.ts + scripts.
describe('rà soát cuối token toàn cục (#1049 đợt 65)', () => {
  const boChuThich = (ma: string) => ma
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/<!--[\s\S]*?-->/g, '')
    .replace(/\/\/[^\n]*/g, '')
  const quetMa = (xuLy: (ma: string) => void) => {
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts|css)$/.test(muc.name))
          xuLy(boChuThich(readFileSync(duong, 'utf8')))
      }
    }
    quet(join(__dirname, '..', 'src'))
    quet(join(__dirname, '..', 'scripts'))
    xuLy(boChuThich(doc('vite.config.ts')))
  }

  it('toast vite.config qua token, không arbitrary số', () => {
    for (const [token, giaTri] of Object.entries({
      '--gtdd-khoang-356': '356px',
      '--gtdd-khoang-92-vw': '92vw',
      '--gtdd-co-chu-13-5': '13.5px',
      '--gtdd-khoang-18': '18px',
    })) {
      expect(mainCss, token).toContain(`${token}: ${giaTri};`)
      expect(mainCss.split(`${token}:`).length - 1, token).toBe(1)
    }
    const viteConfig = doc('vite.config.ts')
    for (const lop of [
      'w-[var(--gtdd-khoang-356)]',
      'max-w-[var(--gtdd-khoang-92-vw)]',
      'text-[length:var(--gtdd-co-chu-13-5)]',
      'size-[var(--gtdd-khoang-18)]',
    ]) expect(viteConfig, lop).toContain(lop)
  })

  it('mọi token khai đều có nơi dùng, mọi var() dùng đều đã khai', () => {
    const khai = new Set(
      [...boChuThich(mainCss).matchAll(/(--gtdd-[a-z0-9-]+)\s*:/g)]
        .map(trung => trung[1]!))
    const dung = new Set<string>()
    quetMa((ma) => {
      for (const trung of ma.matchAll(/var\((--gtdd-[a-z0-9-]+)\)/g))
        dung.add(trung[1]!)
    })
    // Ngoại lệ phía khai: 5 mốc điểm ngắt tham chiếu một chỗ (đợt 44)
    // + token chỉ trang Hướng dẫn dùng, trang đã xoá 29/12/2026 (#1823).
    expect([...khai].filter(ten => !dung.has(ten)).sort()).toEqual([
      '--gtdd-bo-goc-vien-rong', '--gtdd-cat-dong-2',
      '--gtdd-co-chu-1-4-rem', '--gtdd-diem-ngat-form-lon',
      '--gtdd-diem-ngat-form-nho', '--gtdd-diem-ngat-form-vua',
      '--gtdd-diem-ngat-huong-dan', '--gtdd-diem-ngat-man-hep',
      '--gtdd-dong-1-7', '--gtdd-khoang-0-04-em',
      '--gtdd-khoang-0-35-em', '--gtdd-khoang-0-7-em',
      '--gtdd-khoang-2-em', '--gtdd-khoang-240',
      '--gtdd-o-bang-huong-dan-rong-toi-thieu',
      '--gtdd-tang-huong-dan-nav', '--gtdd-thoi-luong-nhan',
    ])
    // Ngoại lệ duy nhất phía dùng: SplitPane khai 2 biến chiều cao
    // lúc chạy qua inline style, không khai tĩnh ở main.css.
    expect([...dung].filter(ten => !khai.has(ten)).sort()).toEqual([
      '--gtdd-chia-cao-phai', '--gtdd-chia-cao-trai',
    ])
  })

  it('không lớp arbitrary nào còn số cứng trong src + vite.config + scripts', () => {
    const ngoaiLe = new Set<string>()
    quetMa((ma) => {
      for (const trung of ma.match(
        /[A-Za-z][\w-]*-\[[^\]\s]+\]/g) ?? []) {
        if (trung.includes('var(--gtdd-')) continue
        ngoaiLe.add(trung)
        // Arbitrary còn lại không được chứa số cứng: chỉ biến --ui-*
        // của Nuxt UI, biến thể data-[...] và inherit cấu trúc.
        expect(trung, trung).not.toMatch(/\d/)
      }
    })
    expect([...ngoaiLe].sort()).toEqual([
      'bg-[var(--ui-bg-muted)]', 'bg-[var(--ui-warning)]',
      'border-[var(--ui-border)]', 'data-[active=true]',
      'data-[state=on]', 'leading-[inherit]',
      'text-[length:inherit]', 'text-[var(--ui-error)]',
      'text-[var(--ui-success)]', 'text-[var(--ui-text-muted)]',
      'text-[var(--ui-warning)]',
    ])
  })
})

// Trang đo bảng + bề mặt tĩnh còn lại (#1049 đợt 66): scripts/do-bang
// ngoài src nhưng đã nạp main.css, còn khung lưới 620px + khung đo
// 1400px viết thẳng — qua token đúng giá trị cũ để số đo so được với
// các lượt trước. Build trang đo lộ 4 comment main.css chứa dấu đóng
// sớm (mẫu lớp max-w-*/min-w-*…): LightningCSS lỗi tại đó, CSS sinh
// ra rơi 276 khai báo token :root — sửa viết cách ra, test khoá mẫu
// đóng sớm trong mọi CSS/Vue. Rà luôn index.html + public + scripts:
// ngoài favicon.svg tĩnh (không đọc được var() của trang, màu khoá
// khớp --gtdd-chinh/--gtdd-trang, hình học là hệ toạ độ riêng của
// SVG) không bề mặt chạy nào còn màu/độ dài cứng.
describe('token trang đo bảng + bề mặt tĩnh còn lại (#1049 đợt 66)', () => {
  it('khung đo bảng qua token, không còn 620px/1400px viết thẳng', () => {
    for (const [token, giaTri] of Object.entries({
      '--gtdd-khoang-620': '620px',
      '--gtdd-khoang-1400': '1400px',
    })) {
      expect(mainCss, token).toContain(`${token}: ${giaTri};`)
      expect(mainCss.split(`${token}:`).length - 1, token).toBe(1)
    }
    const doBang = doc('scripts', 'do-bang', 'do-bang.ts')
    expect(doBang).toContain('height:var(--gtdd-khoang-620)')
    expect(doBang).toContain('width:var(--gtdd-khoang-1400)')
    expect(doBang).not.toMatch(/\b(?:620|1400)px\b/)
    // Prop cao của BangDuLieu là số px theo API thành phần, giữ đúng
    // 620 như token khung lưới để hai kiểu đo cùng một chiều cao.
    expect(doBang.match(/\bcao: 620\b/g)).toHaveLength(2)
  })

  it('comment CSS không chứa dấu đóng sớm làm rơi khai báo token', () => {
    // Mẫu lớp kiểu max-w-*/min-w-* trong comment chứa đúng chuỗi
    // đóng comment: LightningCSS lỗi tại đó và bản build rơi 276
    // khai báo token :root (kể cả --gtdd-chinh sáng, --gtdd-khoang-4)
    // dù test đọc thẳng main.css vẫn xanh. Viết cách ra max-w-* /
    // min-w-* để comment không đóng sớm.
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(css|vue)$/.test(muc.name))
          expect(readFileSync(duong, 'utf8'), duong).not.toContain('-*/')
      }
    }
    quet(join(__dirname, '..', 'src'))
  })

  it('index/public/scripts không còn màu/độ dài cứng ngoài favicon tĩnh', () => {
    const tep: string[] = [join(__dirname, '..', 'index.html')]
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(html|js|ts|css|svg)$/.test(muc.name)) tep.push(duong)
      }
    }
    quet(join(__dirname, '..', 'public'))
    quet(join(__dirname, '..', 'scripts'))
    const beMat = tep
      .filter(duong => !duong.endsWith('favicon.svg'))
      .map(duong => readFileSync(duong, 'utf8')
        .replace(/\/\*[\s\S]*?\*\//g, '')
        .replace(/<!--[\s\S]*?-->/g, '')
        .replace(/\/\/[^\n]*/g, ''))
      .join('\n')
    // Ngoại lệ duy nhất: meta theme-color + script chống nháy sáng trong index.html (#1047) chạy trước khi CSS tải
    // xong nên không đọc var() được — chỉ đúng hai màu nền trang, khóa khớp token --gtdd-nen ở dưới như favicon.
    expect(beMat.replace(/#212121|#ffffff/gi, '')).not.toMatch(/#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(|oklch\(/i)
    expect(mainCss).toContain('--gtdd-nen: #ffffff;')
    expect(mainCss).toContain('--gtdd-nen: #212121;')
    const index = doc('index.html').replace(/<!--[\s\S]*?-->/g, '')
    expect(index.match(/#[0-9a-f]+/gi)).toEqual(['#ffffff', '#212121', '#ffffff', '#212121', '#ffffff'])
    expect(beMat).not.toMatch(/\b\d+(?:\.\d+)?(?:px|rem|em|vh|vw|dvh|svh|ms|deg)\b/)
    // Favicon là tệp tĩnh trình duyệt nạp riêng, không đọc var() của
    // main.css: khoá hai màu khớp token chính/trắng hiện hành.
    expect(mainCss).toContain('--gtdd-chinh: #0d0d0d;')
    expect(mainCss).toContain('--gtdd-trang: #fff;')
    const favicon = doc('public', 'favicon.svg')
    expect(favicon.match(/#[0-9a-f]+/gi)).toEqual(['#0d0d0d', '#fff'])
  })
})

// Giá trị thân @keyframes còn lại (#1049 đợt 67): spin/pulse/ping/bounce
// là bề mặt literal cuối trong main.css ngoài khai báo token — góc quay,
// độ mờ, tỉ lệ phóng, độ nảy dọc và đường cong nảy xuống qua token đúng
// mặc định Tailwind 4; độ mờ 50/0 + ease-out dùng chung token cũ. Mốc phần
// trăm của selector giữ literal vì selector @keyframes không nhận var().
describe('giá trị thân @keyframes qua token (#1049 đợt 67)', () => {
  it('token keyframes khai đúng mặc định cũ, mỗi token một lần', () => {
    for (const [token, giaTri] of Object.entries({
      '--gtdd-xoay-360': '360deg',
      '--gtdd-phong-loang-2': '2',
      '--gtdd-nay-doc': '-25%',
      '--gtdd-nay-xuong': 'cubic-bezier(0.8, 0, 1, 1)',
    })) {
      expect(mainCss, token).toContain(`${token}: ${giaTri};`)
      expect(mainCss.split(`${token}:`).length - 1, token).toBe(1)
    }
    expect(mainCss).toContain('to { transform: rotate(var(--gtdd-xoay-360)); }')
    expect(mainCss).toContain('50% { opacity: var(--gtdd-do-mo-50); }')
    expect(mainCss).toContain(
      '75%, 100% { transform: scale(var(--gtdd-phong-loang-2)); opacity: var(--gtdd-do-mo-0); }')
    expect(mainCss).toContain('transform: translateY(var(--gtdd-nay-doc));')
    expect(mainCss).toContain('animation-timing-function: var(--gtdd-nay-xuong);')
    expect(mainCss).toContain('animation-timing-function: var(--gtdd-di-ra);')
  })

  it('mọi @keyframes trong src không còn literal số trong khai báo', () => {
    const khoiKeyframes = (ma: string) => {
      const khoi: string[] = []
      for (const khop of ma.matchAll(/@keyframes\s+[\w-]+\s*\{/g)) {
        let sau = 1
        let i = khop.index + khop[0].length
        while (i < ma.length && sau > 0) {
          if (ma[i] === '{') sau++
          else if (ma[i] === '}') sau--
          i++
        }
        khoi.push(ma.slice(khop.index, i))
      }
      return khoi
    }
    let soKhoi = 0
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(css|vue)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
          for (const khoi of khoiKeyframes(ma)) {
            soKhoi++
            for (const khai of khoi.matchAll(/([a-z-]+)\s*:\s*([^;{}]+);/g)) {
              const giaTri = khai[2]!.replace(/var\(--[\w-]+\)/g, '')
              expect(giaTri, `${duong}: ${khai[0]}`).not.toMatch(/\d/)
            }
          }
        }
      }
    }
    quet(join(__dirname, '..', 'src'))
    // spin/pulse/ping/bounce ở main.css (gtdd-cau-den ở huong_dan.vue đã xoá).
    expect(soKhoi).toBe(4)
  })
})

// Kiểu nét / hình học nhãn Leaflet (#1049 đợt 68): Leaflet nhận số trực
// tiếp nên độ dày viền, độ mờ tô, nét đứt, ô nhãn, tầng pane và lề khung
// nhìn của bản đồ + bản in là hằng số JS đúng giá trị cũ (màu ở
// mau-du-lieu.ts đợt 43, phông canvas đợt 30); bản in nhân hệ số nét in
// trên cùng hằng số thay vì chép số riêng.
describe('kiểu nét Leaflet qua hằng số JS (#1049 đợt 68)', () => {
  const banDo = doc('src', 'components', 'chung', 'ban-do', 'ban-do-leaflet.ts')
  const inTo = doc('src', 'components', 'chung', 'ban-do', 'in-to.ts')

  it('hằng số nét/nhãn khai đúng giá trị cũ và được dùng chung màn hình + in', () => {
    for (const khai of [
      'export const DO_VIEN_THUA = 1.5', 'export const DO_VIEN_CHE_DO_VIEN = 2.5',
      'export const DO_VIEN_TDP_KHAC = 1', 'export const DO_VIEN_BO_PHU = 2.2',
      'export const DO_VIEN_NOI_BAT = 4', 'export const DO_VIEN_TAT_CA_MANH = 0.6',
      'export const DO_VIEN_RANH_XU_DONG = 1',
      'export const MO_TO_TDP_KHAC = 0.12', 'export const MO_TDP_KHAC = 0.04',
      'export const MO_TO_MAU = 0.35', 'export const MO_CHE_DO_VIEN = 0.08',
      'export const MO_MAC_DINH = 0.05', 'export const MO_BO_PHU_GAT = 0.18',
      'export const MO_NOI_BAT = 0.3', 'export const MO_TANG_TAT_CA = 0.4',
      "export const NET_DUT_DA_CAP_NHAT = '6 4'", "export const NET_DUT_BO_PHU = '9 5'",
      'export const DUT_RANH_XU_DONG: [number, number] = [4, 3]',
      'export const O_NHAN_THUA: [number, number] = [120, 28]',
      'export const CAO_DONG_NHAN_THUA = 7',
      'export const O_NHAN_XU_DONG: [number, number] = [160, 20]',
      'export const O_NHAN_TO: [number, number] = [72, 20]',
      'export const CO_CHU_NHAN_THUA = 11', 'export const BONG_CHU_NHAN = 3',
      "const TANG_PANE_TAT_CA = '402'", "const TANG_PANE_PHU = '405'",
      "const TANG_PANE_CHINH = '410'",
      'const LE_KHUNG_TO = 20', 'const LE_KHUNG_THUA = 40', 'const Z_TOI_DA_THUA = 20',
    ]) expect(banDo).toContain(khai)
    for (const dung of [
      'weight: DO_VIEN_THUA, fillColor: m, fillOpacity: MO_TO_MAU',
      'weight: DO_VIEN_NOI_BAT, fillColor: MAU_NOI_BAT, fillOpacity: MO_NOI_BAT',
      "dashArray: DUT_RANH_XU_DONG.join(' ')",
      'iconSize: O_NHAN_THUA', 'iconSize: O_NHAN_XU_DONG', 'iconSize: O_NHAN_TO',
      'padding: [LE_KHUNG_TO, LE_KHUNG_TO]',
      'padding: [LE_KHUNG_THUA, LE_KHUNG_THUA], maxZoom: Z_TOI_DA_THUA',
    ]) expect(banDo).toContain(dung)
    for (const dung of [
      'weight: (t.kieu.weight ?? DO_VIEN_THUA) * k',
      'weight: DO_VIEN_RANH_XU_DONG * k',
      'dashArray: `${DUT_RANH_XU_DONG[0] * k} ${DUT_RANH_XU_DONG[1] * k}`',
      'iconSize: [O_NHAN_THUA[0] * 2 * k, O_NHAN_THUA[1] * k]',
      'iconSize: [O_NHAN_XU_DONG[0] * 2 * k, O_NHAN_XU_DONG[1] * k]',
      'locNhanXuDong(diemXd, CO_CHU_XU_DONG * k)',
      'const LE_KHUNG_IN = 12', 'const LE_RENDERER_IN = 0.2',
    ]) expect(inTo).toContain(dung)
  })

  it('toàn bộ src không còn số viết thẳng ở kiểu nét/ô nhãn Leaflet', () => {
    const mau = /weight: \d|fillOpacity: \d|fillOpacity: [\w.]+ \? \d|dashArray: '|iconSize: \[\d|iconAnchor: \[\d|zIndex = '\d|padding: \[\d/
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(ts|vue)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/\/\/[^\n]*/g, '')
          expect(ma, duong).not.toMatch(mau)
        }
      }
    }
    quet(join(__dirname, '..', 'src'))
  })
})

// Hình học biểu đồ (#1049 đợt 69): TanStack Charts nhận số trực tiếp
// nên cao biểu đồ, khe cột, đệm trục, độ dày đường và tỉ lệ nhạt màu
// bản "(đơn)" là hằng số JS đúng giá trị cũ trong bieu-do.ts.
describe('hình học biểu đồ qua hằng số JS (#1049 đợt 69)', () => {
  const bieuDo = doc('src', 'components', 'chung', 'bieu-do.ts')

  it('hằng số hình học khai đúng giá trị cũ và được dùng ở mọi kiểu biểu đồ', () => {
    for (const khai of [
      'export const CAO_COT_NGANG_TOI_THIEU = 220',
      'export const CAO_MOI_HANG_COT_NGANG = 28',
      'export const CAO_BIEU_DO_MAC_DINH = 260',
      'export const KHE_COT = 1',
      'export const DEM_TRUC_BANG = 0.2',
      'export const DEM_TRUC_DIEM = 0.5',
      'export const DO_DAY_DUONG = 2',
      'export const TY_NHAT_BAN_DON = 0.45',
    ]) expect(bieuDo).toContain(khai)
    for (const dung of [
      'Math.max(CAO_COT_NGANG_TOI_THIEU, CAO_MOI_HANG_COT_NGANG * (dl.thu_tu?.length ?? 0)) : CAO_BIEU_DO_MAC_DINH',
      'function nhat(hex: string, ty = TY_NHAT_BAN_DON)',
    ]) expect(bieuDo).toContain(dung)
    // Khe cột + đệm trục bảng dùng ở cả cột ngang lẫn cột dọc, độ dày
    // đường ở cả đường theo thời gian lẫn đường theo loại.
    expect(bieuDo.match(/inset: KHE_COT/g)).toHaveLength(2)
    expect(bieuDo.match(/\.padding\(DEM_TRUC_BANG\)/g)).toHaveLength(2)
    expect(bieuDo.match(/\.padding\(DEM_TRUC_DIEM\)/g)).toHaveLength(1)
    expect(bieuDo.match(/strokeWidth: DO_DAY_DUONG/g)).toHaveLength(2)
  })

  it('toàn bộ src không còn số viết thẳng ở hình học biểu đồ', () => {
    const mau = /inset: \d|strokeWidth: \d|\.padding\(\d/
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(ts|vue)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/\/\/[^\n]*/g, '')
          expect(ma, duong).not.toMatch(mau)
        }
      }
    }
    quet(join(__dirname, '..', 'src'))
  })
})

describe('hình học JS còn lại + khai báo CSS hỏng (#1049 đợt 70)', () => {
  it('hằng số hình học/thời gian khai đúng giá trị cũ và được dùng', () => {
    const banDo = doc('src', 'components', 'chung', 'ban-do', 'ban-do-leaflet.ts')
    for (const khai of ['const Z_MAC_DINH = 17', 'export const Z_TOI_DA = 22']) expect(banDo).toContain(khai)
    expect(banDo).toContain('zoom: Z_MAC_DINH, maxZoom: Z_TOI_DA,')
    expect(banDo.match(/maxZoom: Z_TOI_DA\b/g)).toHaveLength(2)
    const inTo = doc('src', 'components', 'chung', 'ban-do', 'in-to.ts')
    expect(inTo.match(/maxZoom: Z_TOI_DA\b/g)).toHaveLength(2)
    expect(banDo.match(/Math\.max\(map\.getZoom\(\), Z_MAC_DINH\)/g)).toHaveLength(2)

    const luoi = doc('src', 'components', 'chung', 'EditableGrid.vue')
    for (const khai of ['const RONG_COT_STT = 56', 'const CAO_DONG_AO = 34', 'const DEM_DONG_AO = 8'])
      expect(luoi).toContain(khai)
    expect(luoi).toContain("id: ID_STT, header: 'STT', size: RONG_COT_STT,")
    expect(luoi).toContain(':virtualize="{ estimateSize: CAO_DONG_AO, overscan: DEM_DONG_AO }"')

    const dangNhap = doc('src', 'components', 'chung', 'DangNhapWeb.vue')
    expect(dangNhap).toContain('const RONG_NUT_GOOGLE = 280')
    expect(dangNhap).toContain('width: RONG_NUT_GOOGLE }')

    const mapView = doc('src', 'components', 'chung', 'MapView.vue')
    expect(mapView).toContain('const CAO_BAN_DO_MAC_DINH = 560')
    expect(mapView).toContain('{ cao: CAO_BAN_DO_MAC_DINH,')
    const logView = doc('src', 'components', 'chung', 'LogView.vue')
    expect(logView).toContain('const CAO_LOG_MAC_DINH = 360')
    expect(logView).toContain('{ cao: CAO_LOG_MAC_DINH,')

    const app = doc('src', 'App.vue')
    // Hằng số thông báo chuyển sang dùng chung ở đợt 77 (thoi-gian.ts + gioi-han.ts)
    expect(app).toContain('duration: THOI_GIAN_THONG_BAO_MS, max: chup ? SO_THONG_BAO_CHUP : SO_THONG_BAO_TOI_DA }')
    expect(app).toContain(':tooltip="{ delayDuration: TRE_TOOLTIP_MS }"')  // hằng số dùng chung từ đợt 72
  })

  it('toàn bộ src không còn số viết thẳng ở hình học JS đợt 70', () => {
    const mau = /\b(zoom|maxZoom|estimateSize|overscan|delayDuration): \d|\bcao: [1-9]|\bduration: [1-9]|\bwidth: 280\b/
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(ts|vue)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/\/\/[^\n]*/g, '')
          expect(ma, duong).not.toMatch(mau)
        }
      }
    }
    quet(join(__dirname, '..', 'src'))
  })

  it('không khai báo CSS nào dính số vào var() làm trình duyệt bỏ qua', () => {
    // ThanhBen từng có `padding-top:0var(--gtdd-khoang-60)` — khai báo hỏng, trình duyệt
    // bỏ qua nên dải biểu tượng thanh bên thu gọn mất đệm trên 60px dự định.
    const thanhBen = doc('src', 'components', 'chung', 'ThanhBen.vue')
    expect(thanhBen).toContain('padding-top: var(--gtdd-khoang-60);')
    const mau = /[0-9.]var\(/
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(css|vue)$/.test(muc.name))
          expect(readFileSync(duong, 'utf8'), duong).not.toMatch(mau)
      }
    }
    quet(join(__dirname, '..', 'src'))
  })
})

// Hằng số thời gian JS dùng chung (#1049 đợt 71): độ trễ/nhịp
// setTimeout/setInterval còn viết thẳng toàn src (gộp nạp/tìm/lưu nháp,
// xoá dấu đã chép, đo khung in, cập nhật bản đồ, nhịp giây, thu hồi URL
// tải xuống) đã thành hằng số đúng giá trị cũ trong src/thoi-gian.ts.
// Trễ 0 (chờ lượt tô/dựng kế tiếp) giữ literal 0 tại chỗ dùng.
describe('hằng số thời gian JS dùng chung (#1049 đợt 71)', () => {
  it('hằng số khai đúng giá trị cũ, mỗi hằng số một lần', () => {
    const tg = doc('src', 'thoi-gian.ts')
    for (const khai of [
      'export const NHIP_GIAY_MS = 1000',
      'export const TRE_NAP_GON_MS = 200',
      'export const TRE_NAP_MS = 250',
      'export const TRE_DOC_LAI_MS = 300',
      'export const TRE_TIM_TEN_MS = 350',
      'export const TRE_TIM_MS = 300',
      'export const TRE_GOM_SU_KIEN_MS = 500',
      'export const TRE_NAP_CHAM_MS = 400',
      'export const TRE_LUU_NHAP_MS = 600',
      'export const TRE_XOA_DAU_CHEP_ANH_MS = 700',
      'export const TRE_XOA_DAU_CHEP_NEO_MS = 1500',
      'export const TRE_DO_KHUNG_IN_MS = 50',
      'export const TRE_DO_LAI_KHUNG_IN_MS = 30',
      'export const TRE_CAP_NHAT_BAN_DO_MS = 50',
      'export const TRE_QUET_BAN_DO_MS = 300',
      'export const TRE_HIEN_DANG_NAP_MS = 300',
      'export const TRE_GIAI_MA_ANH_MS = 300',
      'export const TRE_THU_HOI_URL_MS = 10_000',
      'export const TRE_THU_HOI_URL_DON_MS = 120_000',
      'export const NHIP_HOI_PHIEN_CCCD_MS = 2000',
    ]) {
      expect(tg, khai).toContain(khai)
      expect(tg.split(khai).length - 1, khai).toBe(1)
    }
  })

  it('toàn bộ src không còn số viết thẳng ở độ trễ setTimeout/setInterval', () => {
    // Bắt cả dạng một dòng `, 300)` lẫn đóng nhiều dòng `}, 300)`;
    // trễ 0 là ngoại lệ đã ghi ở đầu thoi-gian.ts.
    const mau = /\bset(?:Timeout|Interval)\b[^\n]*,\s*[1-9][0-9_]*\s*\)|^\s*\},\s*[1-9][0-9_]*\s*\)/m
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(ts|vue)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/\/\/[^\n]*/g, '')
          expect(ma, duong).not.toMatch(mau)
        }
      }
    }
    quet(join(__dirname, '..', 'src'))
  })
})

// Hằng số kích thước JS dùng chung (#1049 đợt 72): chiều cao khung
// bảng/log/bản đồ, bề rộng cột theo ngày và tỉ lệ SplitPane truyền qua
// prop số trực tiếp còn viết thẳng tại chỗ dùng đã thành hằng số đúng
// giá trị cũ trong src/kich-thuoc.ts; trễ tooltip dùng chung
// TRE_TOOLTIP_MS trong src/thoi-gian.ts (App + Nhập đơn).
describe('hằng số kích thước JS dùng chung (#1049 đợt 72)', () => {
  it('hằng số khai đúng giá trị cũ, mỗi hằng số một lần', () => {
    const kt = doc('src', 'kich-thuoc.ts')
    for (const khai of [
      'export const CAO_LOG_VIEC = 520',
      'export const CAO_KHUNG_420 = 420',
      'export const CAO_BANG_DOI_TEN = 620',
      'export const CAO_BANG_360 = 360',
      'export const CAO_BANG_400 = 400',
      'export const CAO_BANG_GOM = 240',
      'export const CAO_BANG_CHIA_PHIEN = 340',
      'export const CAO_BANG_BAN_GOP = 168',
      'export const CAO_BANG_TONG_HOP_THON = 300',
      'export const RONG_COT_THEO_NGAY = 300',
      'export const CAO_BAN_DO = 560',
      'export const CHIA_MAC_DINH = 40',
      'export const CHIA_TOI_THIEU = 25',
      'export const CHIA_TOI_DA = 70',
      'export const CHIA_CAO_TOI_THIEU = 420',
      'export const CHIA_DEU = 50',
      'export const CHIA_CAO_BAN_DAU = 620',
    ]) {
      expect(kt, khai).toContain(khai)
      expect(kt.split(khai).length - 1, khai).toBe(1)
    }
    const tg = doc('src', 'thoi-gian.ts')
    expect(tg).toContain('export const TRE_TOOLTIP_MS = 150')
    const split = doc('src', 'components', 'chung', 'SplitPane.vue')
    expect(split).toContain('macDinh: CHIA_MAC_DINH, min: CHIA_TOI_THIEU, max: CHIA_TOI_DA, caoMin: CHIA_CAO_TOI_THIEU')
    expect(split).toContain('const cao = ref(CHIA_CAO_BAN_DAU)')
  })

  it('toàn bộ src không còn số viết thẳng ở prop kích thước/trễ tooltip', () => {
    const mau = /:(cao|rong-mac-dinh|mac-dinh|delay-duration)="[1-9]/
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.vue$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/<!--[\s\S]*?-->/g, '')
          expect(ma, duong).not.toMatch(mau)
        }
      }
    }
    quet(join(__dirname, '..', 'src'))
  })
})

// Giới hạn hiển thị + cỡ logo qua hằng số JS (#1049 đợt 73): số mục
// liệt kê tối đa trong thông báo/mô tả (5/10/20), số việc máy thợ gần
// nhất (30), số ký tự chép lỗi (4000) và cỡ logo (24/40) còn viết
// thẳng tại chỗ dùng đã thành hằng số dùng chung đúng giá trị cũ
// trong src/gioi-han.ts + src/kich-thuoc.ts. Cắt chuỗi ngày ISO
// slice(0, 10) là định dạng ngày nên không tính.
describe('hằng số giới hạn hiển thị + cỡ logo (#1049 đợt 73)', () => {
  it('hằng số khai đúng giá trị cũ, mỗi hằng số một lần', () => {
    const gh = doc('src', 'gioi-han.ts')
    for (const khai of [
      'export const SO_MUC_TOM_TAT = 5',
      'export const SO_MUC_LIET_KE = 10',
      'export const SO_MUC_CHI_TIET = 20',
      'export const SO_VIEC_GAN_NHAT = 30',
      'export const KY_TU_CHEP_LOI_TOI_DA = 4000',
    ]) {
      expect(gh, khai).toContain(khai)
      expect(gh.split(khai).length - 1, khai).toBe(1)
    }
    const kt = doc('src', 'kich-thuoc.ts')
    for (const khai of [
      'export const CO_LOGO = 24',
      'export const CO_LOGO_DANG_NHAP = 40',
    ]) {
      expect(kt, khai).toContain(khai)
      expect(kt.split(khai).length - 1, khai).toBe(1)
    }
  })

  it('toàn bộ src không còn số viết thẳng ở giới hạn hiển thị/cỡ logo', () => {
    const mau = /\.slice\(0, (?:5|20|30|4000)\)|\.slice\(0, 10\)\.(?:join|map)|\.length > (?:5|10|20)\b|(?:width|height)="(?:24|40)"/
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          expect(ma, duong).not.toMatch(mau)
        }
      }
    }
    quet(join(__dirname, '..', 'src'))
  })
})

// Hình học phóng ảnh/in/bản đồ/ký qua hằng số JS (#1049 đợt 74):
// tỉ lệ phóng khung xem ảnh, cao khung in, tỉ lệ điểm ảnh canvas
// nhãn, giới hạn thanh vuốt so sánh và bề dày nét ký còn viết thẳng
// tại chỗ dùng đã thành hằng số dùng chung đúng giá trị cũ trong
// src/kich-thuoc.ts.
describe('hằng số hình học phóng ảnh/in/bản đồ/ký (#1049 đợt 74)', () => {
  it('hằng số khai đúng giá trị cũ, mỗi hằng số một lần', () => {
    const kt = doc('src', 'kich-thuoc.ts')
    for (const khai of [
      'export const PHONG_ANH_TOI_THIEU = 0.05',
      'export const PHONG_ANH_TOI_DA = 8',
      'export const BUOC_PHONG_ANH = 1.25',
      'export const BUOC_THU_ANH = 0.8',
      'export const HE_SO_PHONG_DUP = 2',
      'export const HE_SO_LAN_ANH_TOI_DA = 1.2',
      'export const HE_SO_LAN_ANH_CTRL = 0.01',
      'export const PHONG_TOI_O_TOI_DA = 4',
      'export const PHONG_TOI_DONG_TOI_DA = 3',
      'export const DEM_HOP_O = 0.1',
      'export const RONG_HOP_O_TOI_THIEU = 0.35',
      'export const TI_LE_CAO_DONG = 0.5',
      'export const LE_KHUNG_O = 0.004',
      'export const LE_DAI_DONG = 0.06',
      'export const CAO_DAI_DONG = 0.12',
      'export const CAO_KHUNG_IN_BAN_DAU = 400',
      'export const CAO_KHUNG_IN_TOI_THIEU = 200',
      'export const TI_LE_DIEM_ANH_TOI_DA = 2',
      'export const VUOT_SO_SANH_TOI_THIEU = 2',
      'export const VUOT_SO_SANH_TOI_DA = 98',
      'export const DAY_NET_KY_TOI_THIEU = 2.8',
      'export const DAY_NET_KY_TOI_DA = 4.5',
      'export const MAU_SO_CAO_NET_KY = 70',
    ]) {
      expect(kt, khai).toContain(khai)
      expect(kt.split(khai).length - 1, khai).toBe(1)
    }
  })

  it('toàn bộ src không còn số viết thẳng ở hình học phóng ảnh/in/bản đồ/ký', () => {
    const mau = /Math\.max\(s\.value \* k, 0\.05\)|zoomAt\((?:1\.25|0\.8|2),|Math\.log\(1\.2\)|e\.ctrlKey \? 0\.01|b\[2\]! - b\[0\]! \+ 0\.1|\(0\.5 \* p\.h\)|d\.y - 0\.06|0\.12 \* p\.h|ref\(400\)|Math\.max\(200, Math\.ceil\(d\.documentElement|devicePixelRatio \|\| 1, 2\)|Math\.min\(98, Math\.max\(2,|Math\.min\(4\.5, Math\.max\(2\.8, caoCss \/ 70\)\)/
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          expect(ma, duong).not.toMatch(mau)
        }
      }
    }
    quet(join(__dirname, '..', 'src'))
  })
})

// Giới hạn nhập liệu + số dòng ô chữ qua hằng số JS (#1049 đợt 75):
// độ dài mã ĐVHC/ghi chú bàn giao/kỳ báo cáo, số máy OCR tối đa,
// workers OCR mặc định và số dòng textarea còn viết thẳng tại chỗ
// dùng đã thành hằng số dùng chung đúng giá trị cũ trong
// src/gioi-han.ts. min/step 1 giữ literal.
describe('hằng số giới hạn nhập liệu + số dòng ô chữ (#1049 đợt 75)', () => {
  it('hằng số khai đúng giá trị cũ, mỗi hằng số một lần', () => {
    const gh = doc('src', 'gioi-han.ts')
    for (const khai of [
      'export const DAI_MA_DVHC = 5',
      'export const DAI_GHI_CHU_BAN_GIAO_TOI_DA = 300',
      'export const DAI_KY_BAO_CAO_TOI_DA = 80',
      'export const SO_MAY_OCR_TOI_DA = 8',
      'export const WORKERS_OCR_MAC_DINH = 4',
      'export const DONG_GHI_CHU = 3',
      'export const DONG_NGAN = 2',
      'export const DONG_DIEN_NHANH = 6',
    ]) {
      expect(gh, khai).toContain(khai)
      expect(gh.split(khai).length - 1, khai).toBe(1)
    }
  })

  it('toàn bộ src không còn số viết thẳng ở giới hạn nhập liệu/số dòng ô chữ', () => {
    const mau = /:rows="[0-9]"|:?maxlength="?\d|:max="8"|workers \?\? 4\b/
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.vue$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/<!--[\s\S]*?-->/g, '')
          expect(ma, duong).not.toMatch(mau)
        }
      }
    }
    quet(join(__dirname, '..', 'src'))
  })
})

// Số dòng/mục khung chờ qua hằng số JS (#1049 đợt 76): thang
// skeleton 3/4/5/6, mặc định 8, 10, 12 còn viết thẳng tại chỗ dùng
// đã thành hằng số dùng chung đúng giá trị cũ trong src/gioi-han.ts.
describe('hằng số số dòng/mục khung chờ (#1049 đợt 76)', () => {
  it('hằng số khai đúng giá trị cũ, mỗi hằng số một lần', () => {
    const gh = doc('src', 'gioi-han.ts')
    for (const khai of [
      'export const DONG_CHO_3 = 3',
      'export const DONG_CHO_4 = 4',
      'export const DONG_CHO_5 = 5',
      'export const DONG_CHO_6 = 6',
      'export const DONG_CHO_MAC_DINH = 8',
      'export const DONG_CHO_10 = 10',
      'export const DONG_CHO_12 = 12',
    ]) {
      expect(gh, khai).toContain(khai)
      expect(gh.split(khai).length - 1, khai).toBe(1)
    }
  })

  it('toàn bộ src không còn số viết thẳng ở số dòng/mục khung chờ', () => {
    const mau = /:dong="[0-9]+"|USkeleton v-for="i in [0-9]+"|dong: 8, loc/
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.vue$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/<!--[\s\S]*?-->/g, '')
          expect(ma, duong).not.toMatch(mau)
        }
      }
    }
    quet(join(__dirname, '..', 'src'))
  })
})

// Thời gian thông báo + thử lại/đồng bộ qua hằng số JS (#1049 đợt 77):
// thời gian/số thông báo nổi, giây hiện mặc định/dài/ngắn, nhịp chờ
// khung + thử lại tripod, camera lý tưởng và cách tự đồng bộ Drive
// còn viết thẳng tại chỗ dùng đã thành hằng số dùng chung đúng giá
// trị cũ trong src/thoi-gian.ts + src/gioi-han.ts + src/kich-thuoc.ts.
describe('hằng số thời gian thông báo + thử lại/đồng bộ (#1049 đợt 77)', () => {
  it('hằng số khai đúng giá trị cũ, mỗi hằng số một lần', () => {
    const tg = doc('src', 'thoi-gian.ts')
    const gh = doc('src', 'gioi-han.ts')
    const kt = doc('src', 'kich-thuoc.ts')
    for (const [ma, khai] of [
      [tg, 'export const THOI_GIAN_THONG_BAO_MS = 5000'],
      [tg, 'export const GIAY_THONG_BAO_MAC_DINH = 5'],
      [tg, 'export const GIAY_THONG_BAO_DAI = 8'],
      [tg, 'export const GIAY_THONG_BAO_NGAN = 4'],
      [tg, 'export const NHIP_CHO_KHUNG_TRIPOD_MS = 100'],
      [tg, 'export const TRE_THU_LAI_TRIPOD_MS = 2000'],
      [tg, 'export const CACH_TU_DONG_BO_DRIVE_MS = 60_000'],
      [gh, 'export const SO_THONG_BAO_TOI_DA = 5'],
      [gh, 'export const SO_THONG_BAO_CHUP = 2'],
      [gh, 'export const SO_LAN_CHO_KHUNG_TRIPOD = 20'],
      [kt, 'export const RONG_CAMERA_TRIPOD = 4096'],
      [kt, 'export const CAO_CAMERA_TRIPOD = 3072'],
    ] as const) {
      expect(ma, khai).toContain(khai)
      expect(ma.split(khai).length - 1, khai).toBe(1)
    }
  })

  it('toàn bộ src không còn số viết thẳng ở thông báo/thử lại/đồng bộ', () => {
    const mau = /(?<!export )const THOI_GIAN_THONG_BAO = 5000|(?<!export )const SO_THONG_BAO_(TOI_DA|CHUP) = [0-9]|giay = 5,|'warning', 4\)|, 8, (\[\]|duong)|nghi\((100|2000)\)|i < 20 && !coKhung|ideal: (4096|3072)|lanTruoc < 60000/
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          expect(ma, duong).not.toMatch(mau)
        }
      }
    }
    quet(join(__dirname, '..', 'src'))
  })
})

// Giới hạn lô/danh sách + đệm khung qua hằng số JS (#1049 đợt 78):
// lô sha256, số việc máy thợ tải, ngữ cảnh hỏi đáp, dãy tờ tối đa,
// đệm dưới trang và ngưỡng mở danh sách chọn còn viết thẳng tại chỗ
// dùng đã thành hằng số dùng chung đúng giá trị cũ trong
// src/gioi-han.ts + src/kich-thuoc.ts.
describe('hằng số giới hạn lô/danh sách + đệm khung (#1049 đợt 78)', () => {
  it('hằng số khai đúng giá trị cũ, mỗi hằng số một lần', () => {
    const gh = doc('src', 'gioi-han.ts')
    const kt = doc('src', 'kich-thuoc.ts')
    for (const [ma, khai] of [
      [gh, 'export const SO_SHA_MOI_LO = 500'],
      [gh, 'export const SO_VIEC_MAY_THO_TAI = 100'],
      [gh, 'export const KY_TU_NGU_CANH_HOI_DAP = 40'],
      [gh, 'export const SO_TO_MOI_DAI_TOI_DA = 500'],
      [kt, 'export const DEM_DUOI_TRANG = 36'],
      [kt, 'export const NGUONG_MO_LEN_DANH_SACH = 200'],
    ] as const) {
      expect(ma, khai).toContain(khai)
      expect(ma.split(khai).length - 1, khai).toBe(1)
    }
  })

  it('toàn bộ src không còn số viết thẳng ở lô/danh sách/đệm khung', () => {
    const mau = /i \+= 500|slice\(i, i \+ 500\)|gioiHan = 100|const GIOI_HAN = 100|tot\.dau - 40|b - a > 500|innerHeight - [^)]* - 36\)|Math\.max\(420, Math\.floor\(window\.innerHeight|r\.bottom < 200/
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          expect(ma, duong).not.toMatch(mau)
        }
      }
    }
    quet(join(__dirname, '..', 'src'))
  })
})

// Rà soát cuối hằng số JS (#1049 đợt 79): điểm bao lồi vét tứ giác
// thẻ chụp, đệm thời gian tải tài nguyên và bề rộng dòng khung chờ
// chữ còn viết thẳng tại chỗ dùng đã thành hằng số đúng giá trị cũ.
// Phần còn lại của #1049 là lớp cấu trúc Tailwind
// (col-span/row-span/flex-1/shrink-0), điểm ngắt @media/@container
// (điều kiện không nhận var()) và ease-linear không thang @theme —
// giữ nguyên theo rà soát đợt 45/63, đủ điều kiện xét đóng #1049
// sau khi đợt này gộp.
describe('hằng số rà soát cuối JS (#1049 đợt 79)', () => {
  it('hằng số khai đúng giá trị cũ, mỗi hằng số một lần', () => {
    const gh = doc('src', 'gioi-han.ts')
    const tg = doc('src', 'components', 'chup', 'cat_anh', 'tim_giay.ts')
    for (const [ma, khai] of [
      [tg, 'export const MAX_HULL_POINTS = 90'],
      [gh, 'export const DEM_THOI_GIAN_TAI_NGUYEN = 3000'],
      [gh, 'export const RONG_CHO_CHU_NEN = 100'],
      [gh, 'export const RONG_CHO_CHU_BUOC = 12'],
      [gh, 'export const RONG_CHO_CHU_VONG = 3'],
    ] as const) {
      expect(ma, khai).toContain(khai)
      expect(ma.split(khai).length - 1, khai).toBe(1)
    }
  })

  it('toàn bộ src không còn số viết thẳng ở bao lồi/đệm timing/khung chờ chữ', () => {
    const mau = /hull\.length > 90|length: 90|setResourceTimingBufferSize\?\.\(3000\)|100 - \(i % 3\) \* 12/
    const quet = (thuMuc: string) => {
      for (const muc of readdirSync(thuMuc, { withFileTypes: true })) {
        const duong = join(thuMuc, muc.name)
        if (muc.isDirectory()) quet(duong)
        else if (/\.(vue|ts)$/.test(muc.name)) {
          const ma = readFileSync(duong, 'utf8')
            .replace(/\/\*[\s\S]*?\*\//g, '')
            .replace(/<!--[\s\S]*?-->/g, '')
            .replace(/\/\/[^\n]*/g, '')
          expect(ma, duong).not.toMatch(mau)
        }
      }
    }
    quet(join(__dirname, '..', 'src'))
  })
})

// Chỉ in CCCD (#1767): tờ A4 xem trước + hộp mặt thẻ qua token tỉ lệ/bề rộng
// ở main.css và lớp Tailwind (không <style scoped> literal), thanh phóng là
// USlider (thanh-phan-chuan khoá thẻ thuần), độ mờ trạng thái qua token
// --gtdd-do-mo-70, nhịp hỏi phiên qua hằng số thoi-gian.ts (đợt 71).
describe('Chỉ in CCCD theo token (#1767)', () => {
  const chiIn = doc('src', 'components', 'nhap_don', 'ChiInCccd.vue')
  it('token Chỉ in CCCD khai đúng giá trị, một lần; component dùng đủ, không style scoped', () => {
    for (const [ten, giaTri] of Object.entries({
      '--gtdd-do-mo-70': '.7',
      '--gtdd-ti-le-a4': '210 / 297',
      '--gtdd-ti-le-the-cccd': '85.6 / 54',
      '--gtdd-khoang-16-rem': '16rem',
      '--gtdd-khoang-85-6-mm': '85.6mm',
      '--gtdd-khoang-80-phan-tram': '80%',
      '--gtdd-to-cccd-rong': 'min(var(--gtdd-khoang-100-phan-tram), calc((var(--gtdd-khoang-100-vh) - var(--gtdd-khoang-16-rem)) * 210 / 297))',
      '--gtdd-the-cccd-rong': 'min(var(--gtdd-khoang-85-6-mm), var(--gtdd-khoang-80-phan-tram))',
    })) {
      expect(mainCss, ten).toContain(`${ten}: ${giaTri};`)
      expect(mainCss.split(`${ten}:`).length - 1, ten).toBe(1)
      expect(chiIn + mainCss, ten).toContain(`var(${ten})`)
    }
    expect(chiIn).not.toContain('<style scoped')
    expect(chiIn).toContain('<USlider')
    // Walter 30/12/2026: bỏ nút chụp lớn giữa trang; icon chụp (tripod / camera máy tính
    // getUserMedia) + icon tải ảnh ở thanh trên cạnh nút Người tiếp theo
    expect(chiIn).not.toContain('min-h-14')
    expect(chiIn).toContain('getUserMedia')
    expect(chiIn).toContain("bieuTuong('upload')")
    expect(chiIn.indexOf("bieuTuong('photo_camera')")).toBeLessThan(chiIn.indexOf("chu('nd.cccd_nguoi_tiep')"))
  })
})
