// Bản tối cho token trạng thái lưới / ảnh (#1047): các token --gtdd-* của LuoiHoSo, nhap_don, EditableGrid,
// ImageViewer trước đây chỉ khai giá trị sáng nên ở chế độ tối nền ô vẫn sáng trong khi chữ đã #ececec.
// Nay khai thêm bản tối ở khối .dark (nền trầm cùng họ màu, giữ ý nghĩa trạng thái) và panel văn bản của
// ImageViewer hết literal sáng cứng. Token trên thanh ảnh luôn tối / vệt trên ảnh giữ một giá trị.
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

const doc = (...phan: string[]) => readFileSync(join(__dirname, '..', ...phan), 'utf8')
const mainCss = doc('src', 'assets', 'main.css')
const anh = doc('src', 'components', 'chung', 'ImageViewer.vue')

const TOKEN: Record<string, [string, string]> = {
  '--gtdd-vien-luoi': ['#e0e0e0', '#333333'],
  '--gtdd-vien-luoi-dam': ['#d4d4d4', '#454545'],
  '--gtdd-nen-o-khoa': ['#f7f7f7', '#262626'],
  '--gtdd-nen-o-da-sua': ['#fef3c7', '#3a3413'],
  '--gtdd-nen-o-canh': ['#ffedd5', '#3d2a17'],
  '--gtdd-vien-o-canh': ['#f97316', '#fb923c'],
  '--gtdd-mau-nguoi-sua': ['#3b82f6', '#60a5fa'],
  '--gtdd-nen-o-se-dien': ['#ededed', '#2f2f2f'],
  '--gtdd-vien-o-se-dien': ['#8f8f8f', '#a3a3a3'],
  '--gtdd-nen-cot-dang': ['#dfe3ea', '#2b3442'],
  '--gtdd-chu-cot-dang': ['#111', '#ececec'],
  '--gtdd-nen-chip-cot-an': ['#e0e7ff', '#2e2a5e'],
  '--gtdd-chu-chip-cot-an': ['#3730a3', '#c7d2fe'],
  '--gtdd-nen-dong-chon': ['#e8f0fe', '#1e3a5f'],
  '--gtdd-nen-dau-dong-chon': ['#c7dafc', '#274b73'],
  '--gtdd-chu-dau-dong-chon': ['#1e3a8a', '#dbeafe'],
  '--gtdd-nen-vung-chon': ['#d3e3fd', '#24466e'],
  '--gtdd-mau-canh-vang': ['#f59e0b', '#fbbf24'],
  '--gtdd-anh-chu-van-ban-noi': ['#b45309', '#fbbf24'],
  '--gtdd-anh-nen-to': ['#fde68a', '#713f12'],
  '--gtdd-anh-nen-re-dong': ['#dbeafe', '#1e3a5f'],
  '--gtdd-anh-chu-nhan': ['#1d4ed8', '#93c5fd'],
  '--gtdd-anh-nen-da-chep': ['#bbf7d0', '#14532d'],
  '--gtdd-anh-nen-van-ban': ['rgba(255,255,255,.96)', 'rgba(33,33,33,.96)'],
  '--gtdd-anh-chu-van-ban': ['#111827', '#ececec'],
  '--gtdd-anh-vien-van-ban': ['#999', '#525252'],
  '--gtdd-anh-vien-dong-van-ban': ['#e5e7eb', '#333333'],
  '--gtdd-anh-vien-o-van-ban': ['#cbd5e1', '#454545'],
  '--gtdd-anh-nen-o-van-ban': ['#fff', '#2a2a2a'],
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

describe('bản tối token trạng thái lưới / ảnh (#1047)', () => {
  it('đủ token sáng nguyên trạng + bản tối, khai đúng một lần mỗi chế độ', () => {
    for (const [ten, [sang, toi]] of Object.entries(TOKEN)) {
      const khai = mainCss.match(new RegExp(`${ten}:\\s*([^;]+);`, 'g')) ?? []
      expect(khai, ten).toEqual([`${ten}: ${sang};`, `${ten}: ${toi};`])
    }
  })

  it('chữ tối #ececec đủ tương phản AA trên mọi nền trạng thái bản tối; cặp chữ/nền riêng cũng đạt', () => {
    for (const ten of ['--gtdd-nen-o-khoa', '--gtdd-nen-o-da-sua', '--gtdd-nen-o-canh', '--gtdd-nen-o-se-dien',
      '--gtdd-nen-cot-dang', '--gtdd-nen-dong-chon', '--gtdd-nen-vung-chon', '--gtdd-anh-nen-to',
      '--gtdd-anh-nen-re-dong', '--gtdd-anh-nen-da-chep', '--gtdd-anh-nen-o-van-ban'])
      expect(tuongPhan('#ececec', TOKEN[ten]![1]), ten).toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan(TOKEN['--gtdd-chu-chip-cot-an']![1], TOKEN['--gtdd-nen-chip-cot-an']![1])).toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan(TOKEN['--gtdd-chu-dau-dong-chon']![1], TOKEN['--gtdd-nen-dau-dong-chon']![1])).toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan(TOKEN['--gtdd-anh-chu-nhan']![1], '#212121')).toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan(TOKEN['--gtdd-anh-chu-van-ban-noi']![1], '#212121')).toBeGreaterThanOrEqual(4.5)
    // Sáng giữ nguyên cặp cũ vẫn đạt AA (chữ đậm trên nền trạng thái sáng).
    expect(tuongPhan('#111827', TOKEN['--gtdd-nen-o-da-sua']![0])).toBeGreaterThanOrEqual(4.5)
    expect(tuongPhan(TOKEN['--gtdd-chu-chip-cot-an']![0], TOKEN['--gtdd-nen-chip-cot-an']![0])).toBeGreaterThanOrEqual(4.5)
  })

  it('panel văn bản ImageViewer không còn literal sáng cứng, dùng token panel', () => {
    for (const lit of ['rgba(255, 255, 255, .96)', '#111827', 'border-bottom: 1px solid #e5e7eb', '#cbd5e1', 'background: #fff; font-weight'])
      expect(anh, lit).not.toContain(lit)
    for (const ten of ['--gtdd-anh-nen-van-ban', '--gtdd-anh-chu-van-ban', '--gtdd-anh-vien-van-ban',
      '--gtdd-anh-vien-dong-van-ban', '--gtdd-anh-vien-o-van-ban', '--gtdd-anh-nen-o-van-ban'])
      expect(anh, ten).toContain(`var(${ten})`)
  })
})
