// Báo cáo Bước 5 và bàn giao trên MÁY CHỦ TRUNG TÂM (trung_tam/routers/bao_cao.py, viec.py, so_sach.py — docs/may-chu-trung-tam.md mục
// 5e–5g): xuất báo cáo là một VIỆC máy chủ tự làm (máy làm việc `banin-tho`), trang xếp việc rồi hỏi lại tới khi xong. Thuần TS, có
// test Vitest (tests/bao-cao-tt.test.ts); phần hiển thị ở BaoCaoTrungTam.vue.
import { LoiApi } from '../../api/client'
import { layPhien, trungTam } from '../../api/trung-tam'
import { ngayVn } from '../chay_buoc/bao-cao'
import { chu, dinhDangSo, type KhoaChu } from '../../ngon-ngu'
import { SO_MUC_LIET_KE } from '../../gioi-han'
import { nhanThongBaoViec } from '../may_tho/nhan-viec'

export interface BanGiaoTt { ngay: string; ghi_chu: string; so_ho_so: number }
/** Gói hồ sơ GCN / GT xuất kèm báo cáo (17/11/2026): file ZIP máy chủ dựng lúc tải. `thieu_tep`: file manifest ghi mà máy chủ không
 *  có; `ho_so_khong_tep`: hồ sơ trong báo cáo không có file GCN / GT nào. */
export interface HoSoKem {
  ten: string; cach: string | null; so_ho_so: number | null; so_tep: number | null; co: number | null; thieu_tep: number; ho_so_khong_tep: number
}
export interface BaoCaoTt {
  id: number; ten: string; tao_luc: string; so_dong: number | null; so_ho_so: number; chua_dat_chuan: number | null
  dat_kiem_cong_thuc: boolean | null; pham_vi: string | null; ban_giao: BanGiaoTt | null
  thong_bao?: { ten: string; so_ho_so: number | null; so: number[] } | null      // Thông báo kết quả đăng ký xuất kèm (16/11/2026)
  ho_so_kem?: HoSoKem | null
}
export interface ViecTt {
  id: number; loai: string; phien_ocr_id: number | null; trang_thai: 'cho' | 'dang_lam' | 'xong' | 'loi' | 'huy'
  loi: string | null; thong_bao: string | null; ket_qua: Record<string, unknown> | null
  khoa_trung?: string | null
}
export interface ThamSoXuat {
  bang: string; tach_chua_dat: boolean; pham_vi: string
  xuat_ho_so?: string                                                         // 'theo-ho-so' | 'chung' — Xuất kèm hồ sơ GCN/GT (17/11/2026)
  thong_bao?: boolean; tb_so_dau?: number | null; tb_ngay?: string | null      // Thông báo kết quả đăng ký (phiên đơn ĐKĐĐ, 16/11/2026)
  ban_giao?: { ngay?: string | null; ghi_chu?: string }                        // Đánh dấu đã bàn giao khi xuất xong (CN-4, 29/11/2026)
}
export interface SoBanGiao { bao_cao: { bao_cao: string; ngay: string; so_ho_so: number }[]; so_ho_so: number }

export const LOAI_VIEC_BAO_CAO = 'bao_cao'
export const NHIP_HOI_MS = 1500
/** Việc xuất báo cáo thường xong trong một phút; quá ngần này mà chưa xong thì thôi hỏi (việc vẫn chạy trên máy chủ). */
export const HAN_CHO_MS = 10 * 60_000
/** Khóa i18n (#1046 đợt 58): hiện qua chu(CAU_QUA_HAN) lúc ném lỗi. */
export const CAU_QUA_HAN: KhoaChu = 'loi.qua_han'

export const dangMo = (v: ViecTt | null) => !!v && (v.trang_thai === 'cho' || v.trang_thai === 'dang_lam')
/** Câu trạng thái của việc đang mở (chờ máy chủ nhận / đang xuất — kèm câu tiến độ máy chủ báo, vd "lấy hồ sơ GCN/GT từ kho: 120/4.493 tệp"). */
export const cauViec = (v: ViecTt) =>
  (v.trang_thai === 'cho' ? chu('rsbc.viec_cho') : v.thong_bao ? chu('rsbc.viec_dang_xuat_tien_do', { tien_do: nhanThongBaoViec(v.thong_bao) }) : chu('rsbc.viec_dang_xuat'))

export const dsBaoCao = (phienId: number) => trungTam.get<BaoCaoTt[]>(`/api/v1/phien-ocr/${phienId}/bao-cao`)
export const soBanGiao = (diaBanId: number) => trungTam.get<SoBanGiao>(`/api/v1/dia-ban/${diaBanId}/ban-giao`)
export const danhDau = (id: number, ngay: string | null, ghi_chu: string) =>
  trungTam.post<{ so_ho_so: number }>(`/api/v1/bao-cao/${id}/ban-giao`, { ngay, ghi_chu })
export const boDanhDau = (id: number) => trungTam.del<{ so_ho_so: number }>(`/api/v1/bao-cao/${id}/ban-giao`)
export const taiVe = (id: number) => trungTam.blob(`/api/v1/bao-cao/${id}/tai`)
export const taiThongBao = (id: number) => trungTam.blob(`/api/v1/bao-cao/${id}/thong-bao`)

// ---- Xuất kèm hồ sơ GCN / GT (17/11/2026 — như ô cùng tên của Bước 5 trên máy; gói là một file ZIP tải ở bảng Báo cáo đã xuất)
export const HELP_XUAT_HO_SO: KhoaChu = 'rsbc.help_xuat_ho_so'
/** Cỡ ước lượng của gói theo từng Phạm vi (máy chủ tính từ tệp đang giữ của hồ sơ có dòng Đã kiểm). */
export type UocKem = Record<string, { so_tep: number; co: number }>
/** Số byte → '512 KB' / '350 MB' / '1,2 GB'. */
export function coHien(byte: number): string {
  const mb = byte / (1024 * 1024)
  if (mb < 1) return `${dinhDangSo(Math.max(1, Math.round(byte / 1024)))} KB`
  return mb < 1000 ? `${dinhDangSo(Math.round(mb))} MB` : `${dinhDangSo(mb / 1024, { maximumFractionDigits: 1 })} GB`
}
/** Cộng cỡ ước lượng của các bảng sẽ xuất theo Phạm vi đang chọn; máy chủ chưa trả số nào → null. */
export function uocKem(ds: (UocKem | undefined)[], phamVi: string): { so_tep: number; co: number } | null {
  const co = ds.map(u => u?.[phamVi]).filter((u): u is { so_tep: number; co: number } => !!u)
  return co.length ? { so_tep: co.reduce((s, u) => s + u.so_tep, 0), co: co.reduce((s, u) => s + u.co, 0) } : null
}
export const cauUocKem = (u: { so_tep: number; co: number }) => (u.so_tep
  ? chu('rsbc.uoc_kem', { co: coHien(u.co), so: so(u.so_tep) })
  : chu('rsbc.uoc_kem_trong'))
export const CAU_KHONG_CO_GOI: KhoaChu = 'rsbc.khong_co_goi'

// Đánh dấu đã bàn giao khi xuất xong (CN-4, 29/11/2026 — bo_chay.tu_ban_giao): mặc định tắt, vì xuất báo cáo chưa là bàn giao (BR-22)
export const NHAN_BAN_GIAO_KHI_XONG: KhoaChu = 'rsbc.ban_giao_khi_xong'
export const GOI_Y_BAN_GIAO_KHI_XONG: KhoaChu = 'rsbc.goi_y_ban_giao_khi_xong'
export const CAU_XUAT_HUY: KhoaChu = 'rsbc.xuat_huy'
export const CAU_XUAT_LOI: KhoaChu = 'rsbc.xuat_loi'
export interface BaoNoi { cau: string; muc: 'success' | 'warning'; giay?: number }
/** Việc xuất kết thúc → các câu báo nổi + câu lỗi đặt vào hộp ('' khi xong): xong → "Đã xuất <tên>" (gói hồ sơ rỗng: câu vàng thay), rồi
 *  câu đánh dấu bàn giao nếu có xin; lỗi / hủy → chỉ câu lỗi. */
export function ketThucXuat(v: Pick<ViecTt, 'trang_thai' | 'loi' | 'ket_qua'>): { bao: BaoNoi[]; loi: string } {
  if (v.trang_thai !== 'xong') return { bao: [], loi: v.trang_thai === 'huy' ? chu(CAU_XUAT_HUY) : (v.loi || chu(CAU_XUAT_LOI)) }
  const kq = v.ket_qua
  const bao: BaoNoi[] = [kq && 'ho_so_kem' in kq && !kq.ho_so_kem ? { cau: chu(CAU_KHONG_CO_GOI), muc: 'warning', giay: 8 }
    : { cau: chu('rsbc.da_xuat', { ten: String(kq?.ten ?? chu('rsbc.bao_cao_mac_dinh')) }), muc: 'success' }]
  const bg = cauBanGiaoKhiXong(kq)
  if (bg) bao.push(bg.muc === 'warning' ? { ...bg, giay: 8 } : bg)
  return { bao, loi: '' }
}
/** ket_qua.ban_giao của việc xuất → câu báo thêm sau "Đã xuất …": đã đánh dấu (success) / lý do không đánh dấu (warning); null: không xin. */
export function cauBanGiaoKhiXong(kq: Record<string, unknown> | null): { cau: string; muc: 'success' | 'warning' } | null {
  const bg = kq?.ban_giao as { so_ho_so?: number; bo_qua?: string } | undefined
  if (!bg) return null
  if (bg.bo_qua) return { cau: nhanCauBoBanGiao(bg.bo_qua), muc: 'warning' }
  return { cau: chu('rsbc.da_danh_dau', { so: so(bg.so_ho_so ?? 0) }), muc: 'success' }
}

/** Lý do không đánh dấu bàn giao máy chủ trả (bo_chay CAU_BO_BG_* — #1046 đợt 89); câu lạ hiện nguyên văn. */
const CAU_BO_BG: Record<string, KhoaChu> = {
  'Báo cáo không có hồ sơ nào trong BIEU 01 — không có gì để đánh dấu bàn giao.': 'rsbc.bo_bg_khong_ho_so',
  'Báo cáo chưa đạt kiểm công thức — chưa đánh dấu bàn giao; xem lại rồi bấm Đánh dấu đã bàn giao.': 'rsbc.bo_bg_chua_dat',
  'Người xuất không còn quyền sửa ở địa bàn này — chưa đánh dấu bàn giao.': 'rsbc.bo_bg_het_quyen',
  'Không đánh dấu bàn giao được — báo cáo vẫn đã xuất; bấm Đánh dấu đã bàn giao ở bảng.': 'rsbc.bo_bg_loi',
}
export function nhanCauBoBanGiao(v: string): string {
  const khoa = CAU_BO_BG[v]
  return khoa ? chu(khoa) : v
}
/** Câu của nhãn cảnh báo cạnh tên báo cáo khi gói hồ sơ không đủ ('' khi đủ). */
export const cauGoiThieu = (g: HoSoKem) => [g.thieu_tep ? chu('rsbc.goi_thieu_tep', { so: so(g.thieu_tep) }) : '',
  g.ho_so_khong_tep ? chu('rsbc.goi_ho_so_khong_tep', { so: so(g.ho_so_khong_tep) }) : ''].filter(Boolean).join(' · ')
// ---- Bàn giao tự động lên Drive (24/11/2026 — trung_tam/ban_giao_drive.py): mỗi báo cáo máy chủ xuất được chép (kèm Thông báo, gói
// hồ sơ) vào thư mục "Bàn giao tự động — <xã>" trên Drive tài khoản kho, timer 2 phút / lần
export interface DriveBc { trang_thai: 'cho' | 'xong'; url: string | null; so_tep: number | null; tong: number | null; so_thieu: number; loi: string }
/** `bat`: máy chủ có nối Drive; `bao_cao`: theo id báo cáo — báo cáo không đưa lên Drive thì không có. */
export interface BanGiaoDrive { bat: boolean; bao_cao: Record<string, DriveBc> }
export const banGiaoDrive = (diaBanId: number) => trungTam.get<BanGiaoDrive>(`/api/v1/dia-ban/${diaBanId}/ban-giao-drive`)
/** Còn báo cáo đang lên Drive thì hộp hỏi lại theo nhịp này. */
export const NHIP_DRIVE_MS = 15_000
export const cauDriveCho = (d: DriveBc) => chu('rsbc.drive_dang_len', { so: d.tong ? ` ${so(d.so_tep ?? 0)}/${so(d.tong)}` : '…' })

/** Xin VÉ TẢI (dùng nhiều lần trong 12 giờ) cho gói hồ sơ của báo cáo → liên kết để trình duyệt tải thẳng file ZIP xuống đĩa (dạng
 *  luồng, gói nhiều GB không nằm trong bộ nhớ trang — như Tải ZIP của Chia phiên; đứt mạng thì trình duyệt tải tiếp từ chỗ đứt) + số
 *  byte của file ZIP. */
export async function veTaiHoSo(id: number): Promise<{ url: string; ten: string; co: number }> {
  const ve = await trungTam.post<{ duong: string; ten: string; co: number }>(`/api/v1/bao-cao/${id}/ho-so/ve-tai`)
  const p = await layPhien()
  if (!p) throw new LoiApi(401, 'chua_dang_nhap', chu('rsbc.chua_dang_nhap_ho_so'))
  return { url: p.may_chu + ve.duong, ten: ve.ten, co: ve.co }
}

// ---- hồ sơ của bảng đối chiếu với sổ bàn giao (16/11/2026 — như thẻ Tiến độ rà soát của Bước 5 trên máy, thêm danh sách từng hồ sơ)
export type TinhTrangBg = 'da_ban_giao' | 'sua_sau_ban_giao' | 'cho_ban_giao' | 'chua_kiem' | 'loai_bo'
export interface HoSoBg {
  ma: string; so_dong: number; da_kiem: number; loai_bo: number; chua_kiem: number; tinh_trang: TinhTrangBg
  bao_cao: string; ngay: string; ghi_chu: string
}
export interface TongBg { ho_so: number; ho_so_chua_kiem_het: number; da_ban_giao: number; cho_ban_giao: number; sua_sau_ban_giao: number; ma_sua: string[] }
export interface BanGiaoPhien { bang: string; ho_so: HoSoBg[]; tong: TongBg; ho_so_kem?: UocKem }
export const banGiaoPhien = (phienId: number, bang: string) =>
  trungTam.get<BanGiaoPhien>(`/api/v1/phien-ocr/${phienId}/ban-giao`, { bang: bang || undefined })

export const NHAN_TINH_TRANG: Record<TinhTrangBg, KhoaChu> = {
  da_ban_giao: 'rsbc.tt_da_ban_giao', sua_sau_ban_giao: 'rsbc.tt_sua_sau', cho_ban_giao: 'rsbc.tt_cho', chua_kiem: 'rsbc.tt_chua_kiem', loai_bo: 'rsbc.tt_loai_bo',
}
/** Màu nhãn tình trạng (màu của Nuxt UI). */
export const MAU_TINH_TRANG: Record<TinhTrangBg, 'success' | 'warning' | 'info' | 'neutral'> = {
  da_ban_giao: 'success', sua_sau_ban_giao: 'warning', cho_ban_giao: 'info', chua_kiem: 'neutral', loai_bo: 'neutral',
}
const so = (n: number) => dinhDangSo(n)
/** "2 đã kiểm · 1 chưa kiểm · 1 loại bỏ" — chỉ phần có dòng. */
export const cauDongHoSo = (h: HoSoBg) =>
  ([[h.da_kiem, 'rsbc.dong_da_kiem'], [h.chua_kiem, 'rsbc.dong_chua_kiem'], [h.loai_bo, 'rsbc.dong_loai_bo']] as [number, KhoaChu][])
    .filter(x => x[0]).map(x => chu(x[1], { so: so(x[0]) })).join(' · ')
/** Câu cảnh báo hồ sơ đã bàn giao bị sửa sau đó (cùng chữ với form Bước 5 trên máy). */
export const cauSuaSauBanGiao = (t: Pick<TongBg, 'sua_sau_ban_giao' | 'ma_sua'>) =>
  chu('rsbc.sua_sau_ban_giao', { so: so(t.sua_sau_ban_giao),
    ma: `${t.ma_sua.slice(0, SO_MUC_LIET_KE).join(', ')}${t.ma_sua.length > SO_MUC_LIET_KE || t.sua_sau_ban_giao > t.ma_sua.length ? '…' : ''}` })
/** Ngày bàn giao của hồ sơ theo kiểu Việt Nam ('' khi chưa bàn giao). */
export const ngayBanGiao = (h: HoSoBg) => ngayVn(h.ngay)

/** Xếp việc xuất báo cáo của phiên. Phiên đang có việc xuất (ai đó vừa bấm) → trả chính việc đó để theo dõi, không báo lỗi. */
export async function xuat(phienId: number, ts: ThamSoXuat): Promise<ViecTt> {
  try {
    return await trungTam.post<ViecTt>(`/api/v1/phien-ocr/${phienId}/bao-cao`, ts)
  } catch (e) {
    if (e instanceof LoiApi && e.ma === 'da_co' && e.than.hien_tai) return e.than.hien_tai as ViecTt
    throw e
  }
}

/** Việc xuất báo cáo đang chờ / đang chạy của phiên (người khác vừa bấm, hay mình đóng hộp giữa chừng); không có → null.
 *  phienId null: việc xuất báo cáo GOM của địa bàn. */
export async function viecDangMo(diaBanId: number, phienId: number | null): Promise<ViecTt | null> {
  const ds = await trungTam.get<ViecTt[]>(`/api/v1/dia-ban/${diaBanId}/viec`, { gioi_han: 30 })
  const dung = (v: ViecTt) => (phienId === null ? v.khoa_trung === KHOA_VIEC_GOM : v.phien_ocr_id === phienId)
  return ds.find(v => v.loai === LOAI_VIEC_BAO_CAO && dung(v) && dangMo(v)) ?? null
}

// ---- báo cáo gom "(cả xã)" (17/11/2026 — như Bước 5 trên máy khi ô Địa bàn ở "(cả xã)": trung_tam/routers/bao_cao.py bao-cao-gom)
export const KHOA_VIEC_GOM = 'bao_cao:gom'
/** Một phiên Bước 4 đã xong của một thôn: số dòng theo trạng thái của bảng ra_soat.xlsx + số hồ sơ theo sổ bàn giao. `loi`: phiên
 *  không gom được (thiếu bảng — khi đó không có số); `canh_bao`: câu cần nói với người xuất (phiên đang Ép chạy lại). */
export interface PhienGom {
  id: number; ma: string; loi: string; canh_bao: string
  tong?: number; da_kiem?: number; chua_kiem?: number; loai_bo?: number
  ho_so?: number; ho_so_chua_kiem_het?: number; da_ban_giao?: number; cho_ban_giao?: number; sua_sau_ban_giao?: number; ma_sua?: string[]
  ho_so_kem?: UocKem
}
/** Lỗi phiên không gom được máy chủ trả (routers/bao_cao.py) theo ngôn ngữ (#1046 đợt 83); câu lạ hiện nguyên văn.
 *  Cảnh báo Ép chạy lại của phiên gom dùng nhanCanhBaoPhienRs (ra-soat.ts, đợt 75). */
export function nhanLoiGom(v: string | null | undefined): string {
  if (!v) return ''
  const m = v.match(/^chưa có bảng (.+) trên máy chủ$/)
  return m ? chu('rsbc.gom_loi_chua_bang', { bang: m[1]! }) : v
}
export interface ThonGom { ten: string; ocr: PhienGom | null; ddk: PhienGom | null }
export interface BaoCaoGom { thon: ThonGom[]; bao_cao: BaoCaoTt[] }
/** Một phiên sẽ đưa vào báo cáo gom: phiên của thôn nào, là phiên đơn ĐKĐĐ hay phiên GCN. */
export interface DongGom extends PhienGom { thon: string; don: boolean }
export interface ThamSoGom extends Omit<ThamSoXuat, 'bang'> { thon: string[]; kem_ddk: boolean }
/** Số của thẻ Tiến độ rà soát (cộng các bảng sẽ xuất) — cùng các ô với form Bước 5 trên máy. */
export interface TongRaSoat { da: number; chua: number; loai: number; hs: number; hsChua: number; daBg: number; choBg: number; sua: number; maSua: string[] }

export const baoCaoGom = (diaBanId: number) => trungTam.get<BaoCaoGom>(`/api/v1/dia-ban/${diaBanId}/bao-cao-gom`)

/** Thôn đã OCR xong (có phiên ocr_<thôn>) / chưa xong, theo thứ tự danh sách thôn. */
export const thonXong = (thon: ThonGom[]) => thon.filter(t => t.ocr).map(t => t.ten)
export const thonChuaXong = (thon: ThonGom[]) => thon.filter(t => !t.ocr).map(t => t.ten)
/** Các phiên Bước 5 sẽ gom — đúng thứ tự máy chủ dựng: phiên OCR của từng thôn chọn, rồi (có Kèm đơn ĐKĐĐ) phiên đơn của các thôn đó. */
export function phienGom(thon: ThonGom[], chon: string[], kemDdk: boolean): DongGom[] {
  const theo = new Map(thon.map(t => [t.ten, t]))
  const co = chon.map(ten => theo.get(ten)).filter((t): t is ThonGom => !!t?.ocr)
  return [...co.map(t => ({ ...t.ocr!, thon: t.ten, don: false })),
    ...(kemDdk ? co.filter(t => t.ddk).map(t => ({ ...t.ddk!, thon: t.ten, don: true })) : [])]
}
export function tongGom(ds: PhienGom[]): TongRaSoat {
  const c = (k: 'da_kiem' | 'chua_kiem' | 'loai_bo' | 'ho_so' | 'ho_so_chua_kiem_het' | 'da_ban_giao' | 'cho_ban_giao' | 'sua_sau_ban_giao') =>
    ds.reduce((s, p) => s + (p[k] ?? 0), 0)
  return { da: c('da_kiem'), chua: c('chua_kiem'), loai: c('loai_bo'), hs: c('ho_so'), hsChua: c('ho_so_chua_kiem_het'), daBg: c('da_ban_giao'),
    choBg: c('cho_ban_giao'), sua: c('sua_sau_ban_giao'), maSua: ds.flatMap(p => p.ma_sua ?? []) }
}
/** Cùng các số đó cho MỘT bảng (hộp ở chế độ "phiên này"): cộng từ danh sách hồ sơ của bảng. */
export function tongCuaBang(b: BanGiaoPhien): TongRaSoat {
  const c = (k: 'da_kiem' | 'chua_kiem' | 'loai_bo') => b.ho_so.reduce((s, h) => s + h[k], 0)
  return { da: c('da_kiem'), chua: c('chua_kiem'), loai: c('loai_bo'), hs: b.tong.ho_so, hsChua: b.tong.ho_so_chua_kiem_het, daBg: b.tong.da_ban_giao,
    choBg: b.tong.cho_ban_giao, sua: b.tong.sua_sau_ban_giao, maSua: b.tong.ma_sua }
}
/** "Thôn A 3, Thôn B (đơn) 1" — phiên còn dòng chưa kiểm, cho câu cảnh báo của báo cáo gom. */
export const thonConChuaKiem = (ds: DongGom[]) =>
  ds.filter(p => (p.chua_kiem ?? 0) > 0).map(p => `${p.thon}${p.don ? chu('rsbc.don_suffix') : ''} ${so(p.chua_kiem ?? 0)}`)
/** Câu cảnh báo còn dòng chưa kiểm khi chế độ xuất là Chỉ xuất khi mọi dòng đạt chuẩn (cùng chữ với form Bước 5 trên máy). */
export const cauConChuaKiem = (n: number, o: string[] = []) =>
  chu('rsbc.con_chua_kiem', { so: so(n), ds: o.length ? ` (${o.join(', ')})` : '' })

/** Xếp việc xuất báo cáo gom của địa bàn; đang có việc gom (ai đó vừa bấm) → trả chính việc đó để theo dõi. */
export async function xuatGom(diaBanId: number, ts: ThamSoGom): Promise<ViecTt> {
  try {
    return await trungTam.post<ViecTt>(`/api/v1/dia-ban/${diaBanId}/bao-cao-gom`, ts)
  } catch (e) {
    if (e instanceof LoiApi && e.ma === 'da_co' && e.than.hien_tai) return e.than.hien_tai as ViecTt
    throw e
  }
}

/** Hỏi lại việc tới khi nó không còn mở (xong / lỗi / hủy) → việc cuối. `capNhat` nhận từng lần hỏi; `conTheoDoi()` false (đóng hộp,
 *  đổi phiên) thì thôi hỏi và trả null. Quá hạn chờ → LoiApi 'qua_han'. */
export async function choViec(v: ViecTt, tc: { capNhat?: (v: ViecTt) => void; conTheoDoi?: () => boolean; ngu?: (ms: number) => Promise<void>; han?: number } = {}): Promise<ViecTt | null> {
  const ngu = tc.ngu ?? ((ms: number) => new Promise<void>(r => setTimeout(r, ms)))
  for (let da = 0; dangMo(v); da += NHIP_HOI_MS) {
    if (da >= (tc.han ?? HAN_CHO_MS)) throw new LoiApi(0, 'qua_han', chu(CAU_QUA_HAN))
    await ngu(NHIP_HOI_MS)
    if (tc.conTheoDoi && !tc.conTheoDoi()) return null
    v = await trungTam.get<ViecTt>(`/api/v1/viec/${v.id}`)
    tc.capNhat?.(v)
  }
  return v
}

/** Giờ máy chủ (ISO, có múi giờ) → 'dd/mm/yyyy hh:mm' theo giờ của máy đang xem. */
export function gioMay(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const hai = (n: number) => String(n).padStart(2, '0')
  return `${hai(d.getDate())}/${hai(d.getMonth() + 1)}/${d.getFullYear()} ${hai(d.getHours())}:${hai(d.getMinutes())}`
}
