// Ô đã sửa trên bảng Đổi tên (DT-03, B30): chỉ dòng người dùng đã chạm; khóa `ma` chỉ có khi người dùng gõ mã, `doi` chỉ khi bấm ô
// tick. Trang bỏ hết mỗi khi nền đổi (đọc xong, đọc lại, đổi tên, đổi thư mục) — dòng vừa thành Cần kiểm không mang tick cũ; đổi Nối -GCN
// chỉ bỏ tick, giữ mã đã gõ (chiGiuMa, 12/11/2026).
export interface SuaDong { ma?: string; doi?: boolean }

export function ganSua(sua: Record<string, SuaDong>, ten: string, thay: SuaDong) {
  sua[ten] = { ...(sua[ten] ?? {}), ...thay }
}

/** Đổi công tắc Nối -GCN: bỏ dấu tick người dùng vừa bấm (tính theo kiểu tên cũ), giữ mã đã gõ — mã không phụ thuộc kiểu tên. */
export function chiGiuMa(sua: Record<string, SuaDong>) {
  for (const k of Object.keys(sua)) {
    const ma = sua[k]!.ma
    if (ma === undefined) delete sua[k]
    else sua[k] = { ma }
  }
}

export function daSua(sua: Record<string, SuaDong>) {
  return Object.keys(sua).length
}

// Chữ dùng chung cho trang trên máy (pages/doi_ten_gcn.vue) và bản qua máy thợ (may_tho/DoiTenTrungTam.vue) — 17/11/2026.
/** Nhãn nút / hộp xác nhận: đổi tên file, tách GCN ra file riêng, hoặc cả hai (`seDoi` = số dòng sẽ đổi, gồm cả `soTach` dòng tách). */
export function nhanViecDoi(seDoi: number, soTach: number): string {
  const doi = seDoi - soTach
  return !soTach ? `Đổi tên ${doi} file` : doi ? `Đổi tên ${doi} file, tách ${soTach} GCN` : `Tách ${soTach} GCN ra file riêng`
}

/** Câu của hộp xác nhận: đổi tên file trên đĩa không có nút hoàn tác. */
export function cauXacNhanDoi(viecDoi: string, soTach: number): string {
  return `${viecDoi} trong thư mục này theo bảng trên. Không có nút hoàn tác — tên cũ của từng file ghi trong file nhật ký của lần đổi này.`
    + (soTach ? ' GCN tách ra là file mới chỉ gồm các trang của GCN đó; file gốc không bị sửa, tách đủ mọi GCN thì được chuyển vào thư mục con _goc.' : '')
}

/** Câu hỏi lại khi rời trang mà bảng còn dòng đã sửa chưa đổi tên; không còn dòng nào → '' (đi luôn). */
export function cauConSua(sua: Record<string, SuaDong>): string {
  const n = daSua(sua)
  return n ? `Còn ${n} dòng đã sửa trên bảng chưa đổi tên — rời trang thì các ô này mất.` : ''
}

/** Như cauConSua, cho việc đổi địa bàn ở ô Địa bàn làm việc khi trang đang làm trên máy chủ trung tâm (bảng dựng lại theo địa bàn). */
export function cauConSuaDoiDiaBan(sua: Record<string, SuaDong>): string {
  const n = daSua(sua)
  return n ? `Còn ${n} dòng đã sửa trên bảng chưa đổi tên — đổi địa bàn thì các ô này mất.` : ''
}

/** Nút "N file đã đúng tên" trên bảng (gập / mở các dòng dongGap) và chữ gợi ý của nó. */
export const NHAN_GAP = 'file đã đúng tên'
export const TT_MO_GAP = 'Các file này không còn gì phải làm — bấm để mở danh sách (mở ra vẫn sửa mã được)'
export const TT_THU_GAP = 'Bấm để thu các dòng đã đúng tên'

/** Tên các dòng gập dưới hàng "N file đã đúng tên" (12/11/2026), theo thứ tự bảng: tình trạng `da_dung` và người dùng CHƯA chạm.
 *  Dòng đã chạm ở lại bảng dù đang là Đã đúng tên — gõ mã ra đúng tên hiện tại thì ô đang gõ không biến mất dưới tay. */
export function dongGap(bang: readonly { ten: string; khoa_tt: string }[], sua: Record<string, SuaDong>): string[] {
  return bang.filter(r => r.khoa_tt === 'da_dung' && !sua[r.ten]).map(r => r.ten)
}
