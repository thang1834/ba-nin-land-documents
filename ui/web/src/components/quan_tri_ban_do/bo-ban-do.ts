// Logic thuần của mục Bộ bản đồ (trang Quản trị): số tờ gõ tay áp cho lần "Đọc lại file đã chọn" và nhãn nút đó. Máy chủ kiểm lại
// (POST /api/quan-tri-ban-do/doc bỏ số tờ khi chọn nhiều file / file tổng nhiều tờ).

/** Một dòng của bảng file .dgn (GET /bo/file): `so_to` = số tờ file đã đọc ra (file tổng > 1). */
export interface DongFile {
  ten: string; trang_thai: string; to: string; so_to: number; thua: number | null; doc_luc: string; dung_luong: string; sua_luc: string; loi: string
}

/** Bảng file .dgn của một bộ (GET …/bo/file — máy chủ giao diện trên máy và máy chủ trung tâm cùng khuôn). */
export interface BangFile {
  ma: string; ten: string; file: DongFile[]; can_doc: string[]; khong_ro: { to: string; nguon: string }[]; thu_muc: string; link: string | null
}

/** Giá trị "không thuộc xã cũ nào" của ô chọn xã cũ (USelect không nhận giá trị rỗng). */
export const KHONG_XA = '__khong__'

/** Số tờ ở ô "Số tờ (tùy chọn)" có áp cho lần đọc lại không: chỉ khi chọn ĐÚNG MỘT file và file đó chưa đọc ra nhiều tờ. → số tờ hoặc ''. */
export function soToTay(soTo: string, chon: string[], file: Pick<DongFile, 'ten' | 'so_to'>[]): string {
  const s = soTo.trim()
  if (!s || chon.length !== 1) return ''
  const f = file.find(x => x.ten === chon[0])
  return f && f.so_to <= 1 ? s : ''
}

export function nhanDocChon(soChon: number, toTay: string): string {
  return toTay ? `Đọc lại 1 file đã chọn thành tờ ${toTay}` : `Đọc lại ${soChon} file đã chọn`
}
