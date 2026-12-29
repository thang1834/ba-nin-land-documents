// Logic thuần của mục Bộ bản đồ (trang Quản trị): số tờ gõ tay áp cho lần "Đọc lại file đã chọn" và nhãn nút đó. Máy chủ kiểm lại
// (POST /api/quan-tri-ban-do/doc bỏ số tờ khi chọn nhiều file / file tổng nhiều tờ).

/** Một dòng của bảng file .dgn (GET /bo/file): `so_to` = số tờ file đã đọc ra (file tổng > 1). */
export interface DongFile {
  ten: string; trang_thai: string; to: string; so_to: number; thua: number | null; doc_luc: string; dung_luong: string; sua_luc: string; loi: string
}

/** Bảng file .dgn của một bộ (GET …/bo/file — máy chủ trung tâm). */
export interface BangFile {
  ma: string; ten: string; file: DongFile[]; can_doc: string[]; khong_ro: { to: string; nguon: string }[]; thu_muc: string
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

import { chu, type KhoaChu } from '../../ngon-ngu'
import { nhanLoiDocTo } from '../ban_do/nhan-loi-to'

// Nhãn trạng thái file .dgn máy chủ trả tiếng Việt (kho.to_ban_do.xep_dgn) hiện theo ngôn ngữ (#1046 đợt 65);
// giá trị gốc giữ nguyên để lọc/so sánh ở máy chủ, trạng thái lạ hiện nguyên văn.
const KHOA_TT_FILE: Record<string, KhoaChu> = {
  'Đã đọc': 'bbd.tt_da_doc', 'Chưa đọc': 'bbd.tt_chua_doc', 'Cần đọc lại': 'bbd.tt_can_doc_lai',
  'Đang đọc…': 'bbd.tt_dang_doc', 'Lỗi': 'bbd.tt_loi',
}
export const nhanTrangThaiFile = (v: string): string => (KHOA_TT_FILE[v] ? chu(KHOA_TT_FILE[v]) : v)

export function nhanDocChon(soChon: number, toTay: string): string {
  return toTay ? chu('bbd.doc_lai_chon_to', { to: toTay }) : chu('bbd.doc_lai_chon', { n: soChon })
}

/** Câu lỗi đọc tờ bên trong dòng lỗi file .dgn ("tờ {tờ}: {lỗi đọc}" nối "; " — kho.to_ban_do.xep_dgn +
 *  quan_tri_ban_do.bang_file) theo ngôn ngữ (#1046 đợt 122): bốn mẫu qua nhanLoiDocTo, khung "tờ {tờ}:"
 *  giữ nguyên (đợt 121 dịch khung + cột Tờ tóm tắt — gộp cả hai thì nhanLoiFile(nhanLoiFileDgn(v)));
 *  phần lạ hiện nguyên văn. */
export function nhanLoiFileDgn(v: string): string {
  if (!v) return v
  return v.split(/; (?=tờ \S+: )/).map(phan => {
    const m = phan.match(/^(tờ \S+: )([\s\S]+)$/)
    return m ? m[1]! + nhanLoiDocTo(m[2]!) : phan
  }).join('; ')
}
// Cột Tờ của bảng file .dgn máy chủ tóm tắt "{n} tờ: 1, 2, …" khi file đọc ra hơn 8 tờ (quan_tri_ban_do.bang_file);
// danh sách số tờ giữ nguyên, tóm tắt lạ hiện nguyên văn (#1046 đợt 121).
export function nhanToFile(v: string): string {
  const m = /^(\d+) tờ: (.*)$/.exec(v)
  return m ? chu('bbd.to_tom_tat', { n: m[1]!, ds: m[2]! }) : v
}

// Dòng lỗi mở rộng của file .dgn: máy chủ nối các lỗi từng tờ "tờ {tờ}: {lỗi}" bằng "; "
// (kho.to_ban_do.xep_dgn + quan_tri_ban_do.bang_file); số tờ và nội dung lỗi giữ nguyên (#1046 đợt 121).
export function nhanLoiFile(v: string): string {
  return v.replace(/(^|; )tờ ([^:;]+): /g, (_m, dau: string, to: string) => dau + chu('bbd.loi_to', { to }) + ' ')
}
