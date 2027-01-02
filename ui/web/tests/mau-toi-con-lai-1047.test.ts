// Màu sáng cứng còn sót ngoài lưới/ảnh/bảng/bản đồ (#1047 đợt 2): token hoá --gtdd-* giữ nguyên giá trị sáng,
// thêm bản tối ở khối .dark; biểu đồ đen/xám đậm đổi bậc sáng khi tối. Giữ literal có chủ ý: khung log luôn
// tối, giấy ký trắng (KyToanMan/KhungKy), chữ/nền phủ trên ảnh-bản đồ-TV, bảng màu phân loại biểu đồ/avatar,
// màu mặc định của bộ bản đồ (dữ liệu), phần in tờ bản đồ.
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { mauHienThi, type DuLieuBieuDo } from '../src/components/chung/bieu-do'
import { cheDo } from '../src/sang-toi'

const doc = (...phan: string[]) => readFileSync(join(__dirname, '..', ...phan), 'utf8')
const mainCss = doc('src', 'assets', 'main.css')

const TOKEN: Record<string, [string, string]> = {
  '--gtdd-vien-nhat': ['#f0f0f0', '#2c2c2c'],
  '--gtdd-vien-ro': ['#d9d9d9', '#3d3d3d'],
  '--gtdd-vien-nhan': ['#b4b4b4', '#6b6b6b'],
  '--gtdd-khe-keo': ['#cbd5e1', '#454545'],
  '--gtdd-nen-cho': ['#e8e8e8', '#2a2a2a'],
  '--gtdd-nen-trang-thai': ['#f3f6fb', '#232a35'],
  '--gtdd-vien-trang-thai': ['#dbe3ef', '#374151'],
  '--gtdd-nen-danh-dau': ['#fde68a', '#713f12'],
  '--gtdd-nen-khac': ['#fff7d6', '#3a3413'],
  '--gtdd-nen-chip-don': ['#455a64', '#546e7a'],
  '--gtdd-chu-canh': ['#c2410c', '#fdba74'],
  '--gtdd-chu-canh-vang': ['#b26a00', '#fbbf24'],
  '--gtdd-chu-xoa': ['#9f1239', '#fda4af'],
  '--gtdd-chu-them': ['#166534', '#86efac'],
  '--gtdd-cham-sua': ['#3b82f6', '#60a5fa'],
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

describe('token màu còn lại (#1047 đợt 2)', () => {
  it('đủ token sáng nguyên trạng + bản tối, khai đúng một lần mỗi chế độ', () => {
    for (const [ten, [sang, toi]] of Object.entries(TOKEN)) {
      const khai = mainCss.match(new RegExp(`${ten}:\\s*([^;]+);`, 'g')) ?? []
      expect(khai, ten).toEqual([`${ten}: ${sang};`, `${ten}: ${toi};`])
    }
  })

  it('chữ trạng thái bản tối đủ tương phản AA trên nền tối; chữ trên nền đánh dấu/khác/chip đủ đọc', () => {
    for (const ten of ['--gtdd-chu-canh', '--gtdd-chu-canh-vang', '--gtdd-chu-xoa', '--gtdd-chu-them', '--gtdd-cham-sua'])
      expect(tuongPhan(TOKEN[ten]![1], '#212121'), ten).toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan('#ececec', TOKEN['--gtdd-nen-danh-dau']![1])).toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan('#ececec', TOKEN['--gtdd-nen-khac']![1])).toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan('#ececec', TOKEN['--gtdd-nen-trang-thai']![1])).toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan('#ffffff', TOKEN['--gtdd-nen-chip-don']![1])).toBeGreaterThanOrEqual(4.5)
  })

  it('các file đã token hoá không còn literal sáng cũ', () => {
    const cu: Record<string, string[]> = {
      'src/components/chung/CotTheoNgay.vue': ['#d9d9d9', '#c2410c', '#0d0d0d', '#f4f4f4', '#ececec'],
      'src/components/chung/TheThua.vue': ['#455a64', '#f0f0f0', '#b26a00', '#fff7d6', '#b4b4b4', '#0d0d0d'],
      'src/components/chung/MapView.vue': ['#e8e8e8'],
      'src/components/chung/PrintFrame.vue': ['#ececec'],
      'src/components/chung/SafeMarkdown.vue': ['#fde68a'],
      'src/components/chung/SplitPane.vue': ['#cbd5e1'],
      'src/components/ra_soat_ocr/FormDong.vue': ['#dbe3ef', '#f3f6fb', '#3b82f6'],
      'src/components/ra_soat_ocr/ThanhTrangThai.vue': ['#dbe3ef', '#f3f6fb', '#15803d'],
      'src/components/ra_soat_ocr/OChonLuoi.vue': ['#0d0d0d', 'background: #fff'],
      'src/components/lich_su/LichSu.vue': ['#9f1239', '#166534'],
      'src/components/quan_tri_dia_ban/ThanhBenQuanTri.vue': ['#fef9c3'],
      'src/components/tien_do/BaoCaoNgay.vue': ['#f0f0f0', '#fafafa'],
      'src/components/tiep_nhan/ChamAnh.vue': ['#f4f4f4'],
      'src/components/so_theo_doi/XemHoSo.vue': ['#fff'],
    }
    for (const [tep, literals] of Object.entries(cu)) {
      const ma = doc(...tep.split('/'))
      for (const lit of literals) expect(ma, `${tep} còn ${lit}`).not.toContain(lit)
      expect(ma, tep).toContain('var(--gtdd-')
    }
  })

  it('nút đăng nhập Google theo sáng/tối: tối dùng theme filled_black của Google, đổi chế độ vẽ lại', () => {
    const dangNhap = doc('src', 'components', 'chung', 'DangNhapWeb.vue')
    expect(dangNhap).toContain("theme: dangToi.value ? 'filled_black' : 'outline'")
    expect(dangNhap).toContain('watch([dangToi, ngonNgu], veNutGoogle)')
    expect(dangNhap).toContain('oNut.value.replaceChildren()')
    expect(dangNhap).not.toContain("theme: 'outline',")
  })

  it('thước tỉ lệ Leaflet ở tối gỡ bóng chữ trắng mặc định, sáng không khai lại', () => {
    const banDoCss = doc('src', 'components', 'chung', 'ban-do', 'ban-do.css')
    const khoiToi = /\.dark \.gtdd-ban-do \.leaflet-control-scale-line \{([^}]*)\}/.exec(banDoCss)![1]!
    expect(khoiToi).toContain('text-shadow: none;')
    expect(khoiToi).toContain('background: var(--gtdd-nen-kinh);')
    // Chỉ một chỗ gỡ bóng chữ trong file (khối tối của thước): sáng vẫn dùng bóng trắng của Leaflet.
    expect(banDoCss.match(/text-shadow: none;/g)).toHaveLength(1)
  })

  it('biểu đồ: chuỗi đen một loại và xám "(cả xã)" đổi bậc sáng khi tối, sáng giữ nguyên', () => {
    const mot: DuLieuBieuDo = { loai: ['Cộng dồn'], mau: ['#0d0d0d'], dong: [] }
    const nhieu: DuLieuBieuDo = { loai: ['Trung Tâm', 'Trung Tâm (cả xã)'], mau: [], dong: [] }
    try {
      cheDo.value = 'sang'
      expect(mauHienThi(mot)).toEqual(['#0d0d0d'])
      expect(mauHienThi(nhieu)[1]).toBe('#525252')
      cheDo.value = 'toi'
      expect(mauHienThi(mot)).toEqual(['#ececec'])
      expect(mauHienThi(nhieu)[1]).toBe('#a3a3a3')
      expect(mauHienThi(nhieu)[0]).toBe('#4E79A7')   // bảng màu phân loại không đổi
    } finally {
      cheDo.value = 'he-thong'
    }
  })
})
