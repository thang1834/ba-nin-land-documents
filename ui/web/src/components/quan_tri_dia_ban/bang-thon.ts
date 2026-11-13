// Logic thuần của bảng thôn (mục Thôn / TDP của trang Quản trị — 01 mục 4.2). Từ 13/11/2026 bảng CHỈ ĐỌC, mỗi dòng có cột thao tác
// (Sửa / Bỏ) mở hộp sửa từng thôn (người dùng: "sử dụng component table với các cột action, chứ không điền các tờ bản đồ, chọn tờ bản
// đồ trực tiếp như thế này"); ở đây là form của hộp ↔ dòng, thân gửi máy chủ (PUT /thon nhận cả bảng: sửa / thêm / bỏ một thôn = gửi lại
// bảng đã đổi), chuỗi thôn cũ. Kiểm tên / tờ / trùng do máy chủ làm (POST /thon/kiem).
// Thôn cũ gộp vào thôn gõ trong MỘT ô chữ: "Triệu: 26-27, 34; Bưởi: 17" — mỗi thôn cũ cách nhau dấu chấm phẩy, sau dấu hai chấm là các
// tờ theo số của xã cũ (dãy liền ghi 30-32; không có tờ thì chỉ ghi tên).
// Cùng ngày, người dùng: trang quản trị chung cho mọi địa bàn → "Thôn mọi xã, chọn xã khi thêm": bảng gộp thôn của MỌI xã (GET /thon-moi-xa,
// mỗi xã một khối XaThon), lọc theo xã; form của hộp mang mã xã (`dia_ban`) và mọi phép tính trên đây làm trên bảng thôn của RIÊNG xã đó.
// 14/11/2026 (người dùng: "phần thôn cũ cho vào thôn"): mỗi thôn mang thêm `ten_cu` — tên thôn cũ ghi trong địa chỉ người sử dụng thì
// đổi sang thôn này ("thon_doi" của Địa chỉ 2 cấp trong dia_ban.json; trước là bảng Thôn cũ đổi tên / gộp ở mục Xã / phường).
import { chuoiDayTo } from './to-ban-do'

export interface ThonCu { ten: string; to: string[] }

export interface DongThon { ten: string; to_ban_do: string[]; thon_cu: ThonCu[]; ten_cu: string[]; so_ho_so: number }

/** Bảng thôn của một xã trong GET /thon-moi-xa: `loi` khi thon.json của xã hỏng (dong rỗng); `co_dia_chi` = xã đã khai Địa chỉ 2 cấp. */
export interface XaThon {
  ma: string; ten_xa: string; cap_xa: string; ten_tinh: string; loi: string; co_dia_chi: boolean
  dong: DongThon[]; to_chon: string[]; goi_y: string[]; ghi_chu: string[]
}

/** Dòng của bảng gộp: thôn kèm mã xã, tên xã để hiện và chỉ số trong bảng thôn của xã đó. */
export interface DongBang extends DongThon { dia_ban: string; xa: string; vi_tri: number }

/** Giá trị "mọi xã" của ô lọc (ô chọn của Nuxt UI không nhận giá trị rỗng; mã xã luôn có dấu '/'). */
export const MOI_XA = 'moi_xa'

/** "Xã Cẩm Lý" — tên xã kèm chữ cấp khi máy chủ biết cấp. */
export function tenXaThon(x: Pick<XaThon, 'cap_xa' | 'ten_xa'>): string {
  return [x.cap_xa, x.ten_xa].filter(Boolean).join(' ')
}

/** Dòng của bảng gộp theo ô lọc (MOI_XA = mọi xã), giữ thứ tự xã rồi thứ tự thôn trong thon.json của xã. */
export function dongMoiXa(ds: XaThon[], loc: string = MOI_XA): DongBang[] {
  return ds.filter(x => loc === MOI_XA || x.ma === loc)
    .flatMap(x => x.dong.map((d, i) => ({ ...d, dia_ban: x.ma, xa: tenXaThon(x), vi_tri: i })))
}

/** Form của hộp sửa / thêm thôn; `vi_tri` = chỉ số dòng đang sửa trong bảng thôn của xã `dia_ban`, -1 = thêm thôn mới. */
export interface FormThon { dia_ban: string; vi_tri: number; ten: string; to_ban_do: string[]; thon_cu: string; ten_cu: string[] }

export function formThon(ds: DongThon[], viTri: number, ten = '', diaBan = ''): FormThon {
  const d = ds[viTri]
  return d ? { dia_ban: diaBan, vi_tri: viTri, ten: d.ten, to_ban_do: [...d.to_ban_do], thon_cu: chuoiThonCu(d.thon_cu), ten_cu: [...d.ten_cu] }
    : { dia_ban: diaBan, vi_tri: -1, ten, to_ban_do: [], thon_cu: '', ten_cu: [] }
}

/** Danh sách thôn cũ của máy chủ → chuỗi của ô, tờ liền nhau gộp thành dãy: [{ten:'Triệu',to:['26','27','34']},{ten:'Bưởi',to:[]}] →
 *  "Triệu: 26-27, 34; Bưởi". */
export function chuoiThonCu(ds: ThonCu[]): string {
  return ds.map(c => (c.to.length ? `${c.ten}: ${chuoiDayTo(c.to)}` : c.ten)).join('; ')
}

/** Chuỗi của ô → danh sách gửi máy chủ (tên gọn khoảng trắng; tờ tách theo dấu phẩy / khoảng trắng, "30-32" để nguyên cho máy chủ đọc dãy). */
export function docThonCu(chuoi: string): ThonCu[] {
  return chuoi.split(';').map(phan => {
    const i = phan.indexOf(':')
    const ten = (i < 0 ? phan : phan.slice(0, i)).trim().replace(/\s+/g, ' ')
    const to = i < 0 ? [] : phan.slice(i + 1).split(/[,\s]+/).map(t => t.trim()).filter(Boolean)
    return { ten, to }
  }).filter(c => c.ten || c.to.length)
}

/** Bảng sau khi áp form của hộp (sửa dòng `vi_tri`, hoặc thêm cuối bảng); form chưa có tên thì bảng giữ nguyên. */
export function apForm(ds: DongThon[], f: FormThon): DongThon[] {
  if (!f.ten.trim()) return ds
  const moi: DongThon = { ten: f.ten, to_ban_do: [...f.to_ban_do], thon_cu: docThonCu(f.thon_cu), ten_cu: [...f.ten_cu],
    so_ho_so: ds[f.vi_tri]?.so_ho_so ?? 0 }
  return f.vi_tri >= 0 ? ds.map((d, i) => (i === f.vi_tri ? moi : d)) : [...ds, moi]
}

/** Thân gửi PUT /thon và POST /thon/kiem: cả bảng thôn của xã `diaBan` ('' = địa bàn đang làm). */
export function thanGui(ds: DongThon[], diaBan = '') {
  return { dong: ds.filter(d => d.ten.trim()).map(d => ({ ten: d.ten, to_ban_do: d.to_ban_do, thon_cu: d.thon_cu, ten_cu: d.ten_cu })), them: [] as string[],
    dia_ban: diaBan }
}

/** Lựa chọn ô Tờ bản đồ của hộp sửa: tờ đã đọc + tờ đã khai ở mọi thôn + tờ đang chọn trong hộp, xếp theo số (tờ không phải số sau cùng). */
export function luaChonTo(toChon: string[], ds: DongThon[], dangChon: string[] = []): string[] {
  const tat = new Set([...toChon, ...ds.flatMap(d => d.to_ban_do), ...dangChon])
  return [...tat].sort((a, b) => {
    const x = /^\d+$/.test(a), y = /^\d+$/.test(b)
    if (x && y) return Number(a) - Number(b)
    if (x !== y) return x ? -1 : 1
    return a.localeCompare(b, 'vi')
  })
}
