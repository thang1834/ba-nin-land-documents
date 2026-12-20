// Đệm ô đã sửa chưa lưu của bảng sửa được (EditableGrid) — theo KHÓA dòng, không theo vị trí (05 mục 12.3; thay tracker_io.gop_sua):
// { khóa dòng: { dong: ảnh chụp dòng lúc bắt đầu sửa, o: { cột: { goc: giá trị lúc bắt đầu sửa, moi } } } }.
// - Giá trị gốc của một ô là giá trị sổ lúc LẦN ĐẦU sửa ô đó; sửa tiếp không đổi gốc (D.160).
// - Ô sửa về đúng giá trị gốc → rời đệm; dòng hết ô → rời đệm (D.161).
// - Đệm sống qua lọc / tìm / trang / nạp lại (D.156–159); ô đang sửa phủ lên dòng hiển thị (D.193).
// Chuỗi so dạng NFC, cắt khoảng trắng hai đầu (như tracker_io._s).

export interface OSua { goc: string; moi: string }
export interface DongSua { dong: Record<string, unknown>; o: Record<string, OSua> }
export type DemSua = Record<string, DongSua>

/** Khóa/cột mang tên này gán vào object thường sẽ đổi prototype thay vì thành khóa riêng (CodeQL js/prototype-polluting-assignment):
 *  khóa dòng/cột đến từ dữ liệu sổ — từ chối đệm ô đó thay vì làm bẩn mọi object của trang. */
const KHOA_CAM = new Set(['__proto__', 'constructor', 'prototype'])

export function chuoi(v: unknown): string {
  return v === null || v === undefined ? '' : String(v).normalize('NFC').trim()
}

/** Đặt giá trị mới cho ô (khóa, cột) của dòng `dong` (giá trị đang lưu trong sổ). Sửa tại chỗ; → đệm. */
export function datO(dem: DemSua, khoa: string, dong: Record<string, unknown>, cot: string, moi: string): DemSua {
  if (KHOA_CAM.has(khoa) || KHOA_CAM.has(cot)) return dem
  const m = chuoi(moi)
  const d = dem[khoa]
  const goc = d?.o[cot]?.goc ?? chuoi(dong[cot])
  if (m === goc) {
    if (d) {
      delete d.o[cot]
      if (!Object.keys(d.o).length) delete dem[khoa]
    }
    return dem
  }
  if (d) d.o[cot] = { goc, moi: m }
  else dem[khoa] = { dong: { ...dong }, o: { [cot]: { goc, moi: m } } }
  return dem
}

/** Giá trị đang hiện của ô: ô trong đệm thắng giá trị sổ. */
export function giaTriO(dem: DemSua, khoa: string, dong: Record<string, unknown>, cot: string): string {
  const o = dem[khoa]?.o[cot]
  return o ? o.moi : chuoi(dong[cot])
}

export function daSua(dem: DemSua, khoa: string, cot: string): boolean {
  return !!dem[khoa]?.o[cot]
}

/** Dòng đã phủ thay đổi (để kiểm quy tắc trên dòng mới — D.195). */
export function dongPhu(d: DongSua): Record<string, unknown> {
  const out: Record<string, unknown> = { ...d.dong }
  for (const [c, o] of Object.entries(d.o)) if (!KHOA_CAM.has(c)) out[c] = o.moi
  return out
}

/** Thân gửi máy chủ: { khóa: { cột: { goc, moi } } }. */
export function thanGui(dem: DemSua): Record<string, Record<string, OSua>> {
  const out: Record<string, Record<string, OSua>> = {}
  for (const [k, d] of Object.entries(dem)) if (!KHOA_CAM.has(k)) out[k] = { ...d.o }
  return out
}

/** Ba quy tắc của cột Kiểm tra (tracker_io.check_rules) — chỉ cảnh báo, không chặn lưu (D.169). */
export function kiemQuyTac(r: Record<string, unknown>): string {
  const s = (c: string) => chuoi(r[c])
  if (s('Tình trạng cấp GCN') === 'Chưa cấp' && s('Đã thu GCN') !== 'Không áp dụng') return 'Chưa cấp GCN → Đã thu GCN phải là Không áp dụng'
  if (s('Tình trạng giấy') === 'Báo mất' && s('Lý do chưa thu') === '') return 'Báo mất: ghi lý do chưa thu, không đánh Không áp dụng'
  if (s('Xác minh chủ') === 'Đã xác minh' && s('Chủ sử dụng xác minh') === '') return 'Đã xác minh nhưng trống chủ sử dụng'
  return ''
}

/** Sau khi Lưu xong (B — soát PR #141): `daGui` = thanGui(đệm) chụp LÚC BẤM, `ghi` = các 'khóa|cột' máy chủ đã ghi. Ô đã gửi mà chưa
 *  sửa tiếp → rời đệm (kể cả ô trùng / không còn: người dùng xem cảnh báo rồi sửa lại, như bản cũ). Ô sửa tiếp trong lúc chờ → GIỮ;
 *  nếu ô đó vừa được ghi thì gốc thành giá trị vừa ghi (sổ giờ mang giá trị đó — lần lưu sau không bị báo "sửa ngoài"). */
export function xongLuu(dem: DemSua, daGui: Record<string, Record<string, OSua>>, ghi: Set<string>): DemSua {
  for (const [k, d] of Object.entries(daGui)) {
    for (const [c, o] of Object.entries(d)) {
      const hien = dem[k]?.o[c]
      if (!hien) continue
      if (hien.moi === o.moi) delete dem[k]!.o[c]
      else if (ghi.has(`${k}|${c}`)) dem[k]!.o[c] = { goc: o.moi, moi: hien.moi }
    }
    if (dem[k] && !Object.keys(dem[k]!.o).length) delete dem[k]
  }
  return dem
}

/** Sổ vừa nạp đã mang đúng giá trị đang gõ (ghi sổ nền / Bước 5 / máy khác ghi trùng) → ô rời đệm (D.161, B32). */
export function boTrungSo(dem: DemSua, dong: Record<string, unknown>[], khoaDong: string): DemSua {
  for (const r of dong) {
    const k = String(r[khoaDong] ?? '')
    const d = dem[k]
    if (!d) continue
    for (const [c, o] of Object.entries(d.o)) if (chuoi(r[c]) === o.moi) delete d.o[c]
    if (!Object.keys(d.o).length) delete dem[k]
  }
  return dem
}
