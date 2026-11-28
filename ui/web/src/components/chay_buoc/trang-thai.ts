// Trạng thái phía trình duyệt của hai trang Chạy bước (03 mục 4.1): lựa chọn giữ trong suốt phiên làm việc của tab — rời trang rồi quay
// lại vẫn còn (03 câu hỏi 2, đề xuất "giữ"), riêng Ép chạy lại luôn về tắt khi rời trang / đổi bước / đổi ngữ cảnh. Mỗi luồng một bản.
import { reactive, watch } from 'vue'
import { docPhien, ghiPhien } from '../chung/nho-phien'

export type Luong = 'excel' | 'ocr'

export const NONE = '— không —'

/** Tham số gửi máy chủ (api/chay_buoc.ThamSo): TÊN file / phiên / bảng — máy chủ quy ra đường dẫn và kiểm lại. */
export interface ThamSo {
  moi: string | null
  cu: string | null
  da_xu_ly: string | null
  da_xu_ly_sheet: string
  phien_buoc1: string | null
  che_do1: 'moi' | 'theo_thon' | 'theo_thon_cu'
  loc_chu1: 'tat_ca' | 'co_chu' | 'can_quy_chu'
  che_do4: 'moi' | 'ddk' | 'tao_lai'
  workers: number | null
  sap_xep: boolean
  engine: 'llm' | 'tesseract'
  ghi_de: boolean
  ke_ca_da_lam: boolean
  ocr_lai: string[]                                            // Bước 4 OCR mới: hồ sơ chọn OCR lại (14/11/2026) — bỏ sau mỗi lần ▶ Chạy
  phien_tao_lai: string | null
  phien5: string | null
  ra_soat: string | null
  thon5: string[] | null
  kem_ddk5: boolean                                            // Bước 5 cả xã: gom kèm phiên đơn ĐKĐĐ của các thôn chọn (14/11/2026)
  tach_chua_dat: boolean
  xuat_ho_so: 'khong' | 'theo-ho-so' | 'chung'
  pham_vi5: 'chua-ban-giao' | 'tat-ca' | 'sua-sau-ban-giao'   // Bước 5: sổ bàn giao (14/11/2026)
  thong_bao5: boolean                                          // Bước 5: kèm Thông báo kết quả đăng ký đất đai (đơn ĐKĐĐ, 16/11/2026)
  tb_so5: number | null                                        // số thông báo bắt đầu (null = tiếp sau số đã cấp)
  tb_ngay5: string                                             // ngày ký thông báo yyyy-mm-dd ('' = hôm nay)
}

export interface TrangThaiLuong {
  buoc: number
  tdpChon: string             // Excel: ô Tổ dân phố (chỉ khi địa bàn có danh sách phân loại của nhiều tổ; '' = chưa chọn)
  tdpCuaTep: string | null    // Excel: file TDP mới mà ô Tổ dân phố đang theo (đổi file → theo tên file mới)
  dvPhien5: string | null     // OCR: thôn / đơn vị lúc chọn ô phiên Bước 5 — đổi thôn (kể cả lúc ở bước / trang khác) → ô về phiên thôn mới
  ts: ThamSo
}

function moi(luong: Luong): TrangThaiLuong {
  return {
    buoc: luong === 'excel' ? 0 : 4, tdpChon: '', tdpCuaTep: null, dvPhien5: null,
    ts: { moi: null, cu: null, da_xu_ly: null, da_xu_ly_sheet: 'BIEU 01', phien_buoc1: null, che_do1: 'moi', loc_chu1: 'tat_ca', che_do4: 'moi', workers: null, sap_xep: true,
      engine: 'llm', ghi_de: false, ke_ca_da_lam: false, ocr_lai: [], phien_tao_lai: null, phien5: null, ra_soat: null, thon5: null,
      kem_ddk5: false, tach_chua_dat: false,
      xuat_ho_so: 'khong', pham_vi5: 'chua-ban-giao', thong_bao5: false, tb_so5: null, tb_ngay5: '' },
  }
}

// 18/11/2026: lựa chọn còn qua F5 — mỗi luồng một bản trong sessionStorage của tab (khóa gtdd_chay_buoc_<luồng>), TRỪ các ô có thể làm
// lại / ghi đè việc đã xong: Ép chạy lại (ghi_de), Kể cả hồ sơ đã làm, hồ sơ chọn OCR lại, chế độ Chỉ tạo lại bảng rà soát (về OCR mới),
// số / ngày Thông báo (số tiếp theo do máy chủ cấp — số cũ nhớ lại dễ trùng).
const KHONG_NHO: readonly (keyof ThamSo)[] = ['ghi_de', 'ke_ca_da_lam', 'ocr_lai', 'tb_so5', 'tb_ngay5']
export const khoaNhoLuong = (luong: Luong) => `gtdd_chay_buoc_${luong}`

/** Bản nhớ của một luồng: bỏ các ô không nhớ (về giá trị mặc định khi đọc lại). */
export function banNhoLuong(t: TrangThaiLuong): Record<string, unknown> {
  const tsNho: Record<string, unknown> = { ...t.ts }
  for (const k of KHONG_NHO) delete tsNho[k]
  if (t.ts.che_do4 === 'tao_lai') delete tsNho.che_do4
  return { ...t, ts: tsNho }
}

/** Ô mặc định null mà giá trị không phải chữ: số (workers) hoặc mảng chữ (thon5). */
const NULL_SO = new Set(['workers', 'tb_so5'])
const NULL_MANG = new Set(['thon5'])
/** Cùng kiểu với giá trị mặc định: mặc định null → null hoặc kiểu của ô đó (chữ / số / mảng chữ); còn lại cùng typeof (mảng ↔ mảng chữ). */
function hopKieu(k: string, md: unknown, v: unknown): boolean {
  const mangChu = (x: unknown) => Array.isArray(x) && x.every(s => typeof s === 'string')
  if (md === null) return v === null || (NULL_SO.has(k) ? typeof v === 'number' : NULL_MANG.has(k) ? mangChu(v) : typeof v === 'string')
  if (Array.isArray(md)) return mangChu(v)
  return typeof v === typeof md
}

/** Áp bản nhớ lên trạng thái mặc định của luồng: chỉ các khóa có sẵn, đúng kiểu; các ô không nhớ giữ mặc định. Sửa tại chỗ. */
export function apNhoLuong(t: TrangThaiLuong, nho: unknown): TrangThaiLuong {
  if (!nho || typeof nho !== 'object' || Array.isArray(nho)) return t
  const n = nho as Record<string, unknown>
  const goc = t as unknown as Record<string, unknown>
  for (const k of Object.keys(goc)) {
    if (k === 'ts' || !(k in n)) continue
    if (hopKieu(k, goc[k], n[k])) goc[k] = n[k]
  }
  const ts = n.ts && typeof n.ts === 'object' && !Array.isArray(n.ts) ? n.ts as Record<string, unknown> : {}
  const tsGoc = t.ts as unknown as Record<string, unknown>
  for (const k of Object.keys(tsGoc)) {
    if ((KHONG_NHO as readonly string[]).includes(k) || !(k in ts)) continue
    if (k === 'che_do4' && ts[k] === 'tao_lai') continue
    if (hopKieu(k, tsGoc[k], ts[k])) tsGoc[k] = ts[k]
  }
  return t
}

function taoBan(luong: Luong): TrangThaiLuong {
  const t = reactive(apNhoLuong(moi(luong), docPhien(khoaNhoLuong(luong))))
  watch(t, v => { ghiPhien(khoaNhoLuong(luong), banNhoLuong(v)) }, { deep: true })
  return t
}

const ban: Record<Luong, TrangThaiLuong> = { excel: taoBan('excel'), ocr: taoBan('ocr') }

export function trangThaiLuong(luong: Luong): TrangThaiLuong {
  return ban[luong]
}

/** Danh sách phân loại trang Excel làm việc, từ `danh_sach` máy chủ đã chọn (ui/core/commands.danh_sach_buoc_1): một mục → dùng luôn; nhiều
 *  mục (phường nhập theo từng tổ) → mục ở ô Tổ dân phố, chưa chọn → null (nút Chạy khóa, không tự chọn thay người dùng). */
export function chonDanhSach<T extends { tdp: string }>(ds: T[] | undefined, tdp: string): T | null {
  return (ds?.length === 1 ? ds[0] : ds?.find(d => d.tdp === tdp)) ?? null
}
/** Câu của ô Tổ dân phố (chỉ hiện khi có từ hai danh sách) — dùng chung trang trên máy và bản web. */
export const HELP_TDP = 'Địa bàn có danh sách phân loại riêng của nhiều tổ dân phố: chọn danh sách để làm việc — chạy Bước 1 thay kết quả của '
  + 'đúng tổ đó. Đổi File TDP mới thì ô theo tên file ("TDP Bích Động_1.xlsx" → Bích Động).'
export const CHUA_CHON_TDP = 'Chọn tổ dân phố ở ô Tổ dân phố đầu trang — địa bàn có danh sách phân loại của nhiều tổ.'

/** Khóa so tên TDP / đơn vị như config.chuan_tdp: NFC, gộp khoảng trắng, không phân biệt hoa / thường. */
export function chuanTdp(s: string | null | undefined): string {
  return (s ?? '').normalize('NFC').replace(/\s+/g, ' ').trim().toLocaleLowerCase('vi')
}

// ---- danh sách phân loại của một tổ dân phố mới (28/11/2026 — docs/ke-hoach-cai-thien.md CN-4; trước: dòng lệnh --dot / --tdp)
export const NUT_THEM_TDP = 'Thêm tổ dân phố'
export const HELP_TDP_MOI = 'Tên tổ dân phố của danh sách phân loại mới — ghi vào cột TDP và phan_loai.json (tham số --tdp của Bước 1).'
export const HELP_DOT_MOI = 'Mã phiên của danh sách mới: thư mục kết quả dot/<mã phiên>/phan_loai/ trên máy chủ (tham số --dot của Bước 1) — '
  + 'mỗi tổ một mã, tự gợi ý theo tên tổ.'

/** Mã phiên gợi ý cho tổ mới: 'buoc_1_' + tên bỏ dấu, chữ thường, ký tự khác chữ / số → '_' ('Bích Động' → 'buoc_1_bich_dong'). */
export function dotGoiY(ten: string): string {
  const s = ten.toLowerCase().normalize('NFD').replace(/\p{Mn}/gu, '').replace(/đ/g, 'd').replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '')
  return s ? `buoc_1_${s}` : ''
}

/** Lý do chưa chạy được Bước 1 cho tổ mới ('' khi được): thiếu tên / mã, tên trùng tổ đã có danh sách, mã trùng phiên của tổ khác. */
export function loiTdpMoi(moi: { ten: string; dot: string }, ds: { phien: string; tdp: string; co?: boolean }[]): string {
  const ten = moi.ten.trim(), dot = moi.dot.trim()
  if (!ten) return 'Gõ tên tổ dân phố mới.'
  if (!dot) return 'Gõ mã phiên của danh sách mới.'
  const trungTen = ds.find(d => d.co !== false && chuanTdp(d.tdp) === chuanTdp(ten))
  if (trungTen) return `Tổ "${trungTen.tdp}" đã có danh sách phân loại — chọn ở ô Tổ dân phố, không cần thêm.`
  const trungMa = ds.find(d => d.co !== false && d.phien === dot)
  if (trungMa) return `Mã phiên "${dot}" là danh sách của ${trungMa.tdp} — đặt mã khác.`
  return ''
}
