// Dán một khối ô chép từ Excel / Google Sheets vào bảng sửa được (EditableGrid — Sổ theo dõi; 18/11/2026, như lưới nhiều thửa của trang
// Nhập đơn): Ctrl + V ở một ô, khối trải từ ô đó sang phải theo các cột SỬA ĐƯỢC đang hiện (cột chỉ đọc / đang ẩn bỏ qua, như cột PL của
// lưới Nhập đơn) và xuống dưới trên các dòng ĐANG CÓ của trang (không thêm dòng: sổ chỉ thêm dòng ở Bước 2). Tách khối bằng tachDan của
// Nhập đơn (components/nhap_don/bo-cuc.ts). Ô chọn chỉ nhận giá trị có trong danh mục (không phân biệt hoa / thường); dòng không có Mã
// tờ-thửa chỉ đọc, bỏ qua.
import { chu } from '../../ngon-ngu'
import { chuoi } from './dem-sua'

export interface CotDan { khoa: string; luaChon?: string[] | null }
export interface ODan { dong: number; cot: string; moi: string }
export interface KetQuaDan {
  o: ODan[]
  boDanhMuc: number            // ô chọn: giá trị không có trong danh mục
  ngoaiBang: number            // ô thừa bên phải (hết cột sửa được) hoặc dưới dòng cuối của trang
}

/** Giá trị của ô chọn khớp với giá trị dán: trống → ''; trùng một mục (không phân biệt hoa / thường, NFC) → mục đó; không → null. */
export function khopDanhMuc(v: string, ds: readonly string[]): string | null {
  const s = chuoi(v)
  if (!s) return ''
  const t = s.toLocaleLowerCase('vi')
  return ds.find(x => x === s) ?? ds.find(x => chuoi(x).toLocaleLowerCase('vi') === t) ?? null
}

/** Trải `khoi` từ dòng `dongDau`, cột `cotDau`. `cotSua` = các cột sửa được đang hiện theo thứ tự trên bảng; `soDong` = số dòng của bảng;
 *  `dongKhoa(i)` = dòng i chỉ đọc. Cột đầu không thuộc `cotSua` → không dán gì. */
export function traiKhoi(khoi: readonly (readonly string[])[], dongDau: number, soDong: number, cotDau: string,
  cotSua: readonly CotDan[], dongKhoa: (i: number) => boolean = () => false): KetQuaDan {
  const kq: KetQuaDan = { o: [], boDanhMuc: 0, ngoaiBang: 0 }
  const tu = cotSua.findIndex(c => c.khoa === cotDau)
  if (tu < 0) return kq
  const cac = cotSua.slice(tu)
  khoi.forEach((hang, k) => {
    const i = dongDau + k
    if (i >= soDong) { kq.ngoaiBang += hang.length; return }
    kq.ngoaiBang += Math.max(0, hang.length - cac.length)
    if (dongKhoa(i)) return
    hang.slice(0, cac.length).forEach((v, j) => {
      const c = cac[j]!
      const moi = c.luaChon ? khopDanhMuc(v, c.luaChon) : chuoi(v)
      if (moi === null) kq.boDanhMuc++
      else kq.o.push({ dong: i, cot: c.khoa, moi })
    })
  })
  return kq
}

/** Câu báo sau khi dán. */
export function cauDan(kq: KetQuaDan): string {
  const them = [kq.boDanhMuc ? chu('bang.dan_bo_danh_muc', { so: kq.boDanhMuc }) : '',
    kq.ngoaiBang ? chu('bang.dan_bo_ngoai', { so: kq.ngoaiBang }) : ''].filter(Boolean)
  return chu('bang.dan_xong', { so: kq.o.length, them: them.length ? ` — ${them.join(', ')}` : '' })
}
