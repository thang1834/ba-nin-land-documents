// Token giao diện đợt 2 (#1049): bo góc / bóng / thời gian / tầng xếp / màu bản đồ-bảng khai một lần ở
// src/assets/main.css với đúng giá trị đang dùng (token hoá không đổi hình); ban-do.css ngoài phần in
// không còn literal tương ứng. Tương phản chữ phụ / chữ bản đồ / đỏ lỗi đạt AA ≥ 4,5 : 1.
import { readFileSync } from 'node:fs'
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
  '--gtdd-thoi-gian-nhanh': '120ms',
  '--gtdd-thoi-gian': '180ms',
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
      expect(khoi).toContain('40px')
    }
    expect(luoiSua).toContain('.gtdd-o { height: 40px; line-height: 40px; }')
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
