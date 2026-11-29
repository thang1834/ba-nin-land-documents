<script setup lang="ts">
// Trang Tiếp nhận trên máy chủ trung tâm (15/11/2026, GĐ6): hồ sơ điện thoại Bá Nin Quét gửi qua Internet vào máy chủ trung tâm
// (trung_tam/routers/tiep_nhan.py — docs/may-chu-trung-tam.md mục 5m). Cùng bố cục ba cột với trang trên máy (Theo ngày · hồ sơ của ngày
// · chi tiết). Danh sách tự cập nhật theo luồng sự kiện (`tn_ho_so`) thay cho hỏi mỗi 5 giây. Ghép điện thoại bằng mã QR một lần
// (POST /api/v1/ma-ghep) thay PIN của máy chủ 8510. Chuyển = máy chủ ghép PDF + xếp việc OCR cho máy thợ (không chạy Bước 4 ở máy này).
// Mã, thôn, tên điện thoại là dữ liệu: chỉ hiện bằng {{ }}.
// 16/11/2026 (bỏ máy chủ 8510): thêm phần trang trên máy từng có — sửa trang (chuột phải vào ảnh / nút Sửa trang: GCN ↔ GT, dời, đổi cả
// nhóm, thay / thêm trang bằng file), Chỉnh 4 góc + Khoanh vùng mã (ChamAnh.vue — máy chủ nắn / đọc bằng RapidOCR), mã máy chủ đọc từ
// bìa, Thu hồi hồ sơ đã chuyển, Dọn ảnh cũ, chế độ tripod (điện thoại Bá Nin Quét cùng tài khoản trên giá, F8 / F9 chụp).
// 18/11/2026 (phím tắt — trung-tam.ts: phimTiepNhan): khi không đang gõ trong ô, ↑ ↓ sang hồ sơ trên / dưới, ← → trang trước / sau, R
// xoay phải, Shift + R xoay trái; chọn một hồ sơ (bấm / ↑ ↓) thì con trỏ vào ô mã, trong ô mã ↑ ↓ vẫn sang hồ sơ trên / dưới; Enter lưu mã
// rồi sang hồ sơ kế tiếp còn thiếu mã (hoSoThieuMaKe). F8 / F9 ghi ở tooltip nút Chụp GCN / Chụp GT; mọi phím khai ở hộp Phím tắt (`?`).
// 19/11/2026 bỏ ô chọn thôn cạnh Lưu mã (người dùng: "địa bàn đã có ở trên góc phải, thì không cần cái chỗ an đức kia nữa"); thôn của
// hồ sơ vẫn ghi ở hàng danh sách, API PUT /tiep-nhan/{id}/thon giữ nguyên.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { LoiApi } from '../../api/client'
import type { DiaBanTtDung } from '../../api/dia-ban-tt'
import { useBatPhim, usePhimTrang } from '../../api/phim-trang'
import { PHIM_TIEP_NHAN as KT } from '../../api/bang-phim'
import { thongBao } from '../../api/thong-bao'
import { layPhien, ngheSuKien, trungTam } from '../../api/trung-tam'
import { capXaDangChon } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { chuThon } from '../chung/cap-don-vi'
import CanhBaoTrung from '../chung/CanhBaoTrung.vue'
import CotTheoNgay from '../chung/CotTheoNgay.vue'
import ImageViewer from '../chung/ImageViewer.vue'
import { hangCua, idHang, KHONG_TYPEAHEAD, khoaDs, mucGiu, UI_DS_COT, veHang } from '../nhap_don/da-luu'
import { luaChonNguoiLam, MOI_NGUOI, thamNguoiLam } from '../nhap_don/don-tt'
import type { Diem } from './cham-anh'
import ChamAnh from './ChamAnh.vue'
import LichSuHoSo from './LichSuHoSo.vue'
import { cauDaChup, CAU_CHUA_CO_TRIPOD, nhanTripod, phimTripod } from './tripod'
import {
  cauChuyen, cauThuHoi, CHO, danhSachHien, dauHoSo, demNhom, docTripodTt, type DsTt, goiYMa, type HoSoTt, hoSoBen, hoSoThieuMaKe, type KetQuaChuyen, khoaAnh,
  maHien, type MaGhep, duongAnhTrang, nhanKetQua, nhanNgay, nhanPhuHoSo, nhomHoSo, type NhomHs, phimTiepNhan, TEN_NHOM, type TrangTt,
  trangChoKhung, trangLa, type TripodTt, tripodTuMayChu,
} from './trung-tam'

const props = defineProps<{ db: DiaBanTtDung }>()
const emit = defineEmits<{ loi: [string] }>()

const ds = ref<DsTt | null>(null)
const ngay = ref('hom-nay')
const tim = ref('')
const ketQuaTim = ref<HoSoTt[] | null>(null)
const chonId = ref<number | null>(null)
const viTri = ref(0)                                   // trang đang xem trong cả hồ sơ (GCN rồi GT)
const khungAnh = ref<InstanceType<typeof ImageViewer> | null>(null)
const oMa = ref('')
const daSuaMa = ref(false)
const tich = ref(false)
const dangGhi = ref(false)
const dangTai = ref(false)
const ketQua = ref<KetQuaChuyen | null>(null)
const hoi = ref<'' | 'huy' | 'xoa_trang' | 'chuyen' | 'thu_hoi' | 'don_anh'>('')
const ghep = ref<MaGhep | null>(null)
const moLichSu = ref(false)                            // khung Lịch sử + Hoàn tác của hồ sơ đang chọn (CN-11, LichSuHoSo.vue)
const conGiay = ref(0)
const ketNoi = ref(true)
const anh = ref<Record<string, string>>({})             // `${trang}:${xoay}` → URL blob
// 24/11/2026 (người dùng: "Cùng địa bàn xem và sửa hồ sơ của nhau ở tiếp nhận và nhập đơn, không xoá"): máy chủ trả hồ sơ của mọi
// người ở địa bàn, hàng ghi người gửi, ô Người làm lọc một người (danh sách, tìm, Chuyển vào OCR theo người đó); Hủy / Thu hồi chỉ người
// gửi + quản trị viên (`xoa_duoc` — nút mờ kèm lời nhắc). Trước đó (19/11/2026) chỉ quản trị viên thấy hồ sơ của người khác.
const NHAN_NGUOI_LAM = 'Người làm'
const CAU_KHONG_XOA = 'Hồ sơ của người khác — chỉ người gửi hoặc quản trị viên hủy / thu hồi được'
const nguoi = ref(MOI_NGUOI)
const luaChonNguoi = computed(() => luaChonNguoiLam(ds.value?.nguoi_lam))
const thamNguoi = computed(() => thamNguoiLam(nguoi.value))
// Mục xổ của nút Người làm (đánh dấu người đang chọn) và tên đang chọn cho chú thích rê chuột.
const mucNguoi = computed(() => [luaChonNguoi.value.map(m => ({
  label: m.label, type: 'checkbox' as const, checked: nguoi.value === m.value, onSelect: () => { nguoi.value = m.value },
}))])
const tenNguoiChon = computed(() => luaChonNguoi.value.find(m => m.value === nguoi.value)?.label ?? 'Mọi người')
// 20/11/2026 (kế hoạch UI/UX trang Tiếp nhận, P3): cột trái = components/chung/CotTheoNgay.vue như trang Nhập đơn — ô tìm, các ngày, hồ sơ
// của ngày, dòng đáy cùng một cột (trước là hai cột Theo ngày · hồ sơ riêng), thu gọn được (nhớ `gtdd_tn_tt_thu` như trước), kéo khe đổi
// độ rộng (nhớ riêng `gtdd_tn_tt_rong`, mặc định 300 px).
const KHOA_THU = 'gtdd_tn_tt_thu'
const KHOA_RONG = 'gtdd_tn_tt_rong'
const NUT_THU = 'Thu gọn cột hồ sơ'
const NUT_MO = 'Mở cột hồ sơ theo ngày'
const cacNgay = computed(() => ds.value?.cac_ngay.map(n => ({ ...n, nhan: nhanNgay(n.ngay) })) ?? [])
// Nút lọc trên danh sách (P1): bấm một nhóm (Đang nhận ảnh, Cần kiểm mã, …) → danh sách chỉ còn nhóm đó; bấm lại hoặc Tất cả → bỏ lọc. Đổi
// ngày / địa bàn / người làm, hay nhóm hết hồ sơ → bỏ lọc. ↑ ↓ và Enter sang hồ sơ thiếu mã đi trong danh sách đang lọc.
const loc = ref<NhomHs | ''>('')
const nutLoc = computed(() => demNhom(ds.value?.ho_so ?? []))
watch(nutLoc, n => { if (loc.value && !n.some(x => x.nhom === loc.value)) loc.value = '' })
// 20/11/2026 (người dùng: "phần đơn chưa có scroll, hiển thị tràn lan" — tham khảo Nhập đơn): khung ba cột cao vừa cửa sổ như SplitPane của
// trang Nhập đơn (từ đỉnh khung tới đáy vùng nhìn, tối thiểu 420 px; tính lại khi đổi cỡ cửa sổ / phần phía trên đổi cao), mỗi cột tự cuộn
// bên trong thay cho cả trang dài theo danh sách hồ sơ.
const khungCot = ref<HTMLDivElement | null>(null)
const caoCot = ref(620)
function vuaCot() {
  const el = khungCot.value
  if (!el || document.fullscreenElement) return
  caoCot.value = Math.max(420, Math.floor(window.innerHeight - el.getBoundingClientRect().top - 36))   // 36: đệm dưới của vùng trang
}
let roCot: ResizeObserver | null = null
onMounted(() => {
  vuaCot()
  window.addEventListener('resize', vuaCot)
  const tren = khungCot.value?.parentElement
  if (tren && typeof ResizeObserver !== 'undefined') { roCot = new ResizeObserver(() => setTimeout(vuaCot, 0)); roCot.observe(tren) }
})
onBeforeUnmount(() => { window.removeEventListener('resize', vuaCot); roCot?.disconnect() })

const diaBan = computed(() => props.db.tt.diaBanId)
const ct = computed(() => ds.value?.ho_so.find(h => h.id === chonId.value) ?? ketQuaTim.value?.find(h => h.id === chonId.value) ?? null)
const trangCt = computed(() => ct.value?.trang ?? [])
const trangXem = computed(() => trangCt.value[viTri.value] ?? null)
const chuaChuyen = computed(() => !!ct.value && !['da_chuyen', 'huy'].includes(ct.value.trang_thai))
const khoiChuyen = computed(() => (ds.value ? cauChuyen(ds.value, tich.value) : { duoc: 0, cau: '' }))
const coChoChuyen = computed(() => !!ds.value?.ho_so.some(h => CHO.includes(h.trang_thai) || h.trang_thai === 'dang_chup'))

function baoLoi(e: unknown) {
  const cau = e instanceof LoiApi ? e.loi : 'Có lỗi — thử lại.'
  thongBao(cau, 'error')
  if (e instanceof LoiApi && (e.status === 0 || e.status === 401)) emit('loi', cau)
}

let lan = 0
async function nap() {
  const id = diaBan.value
  if (id == null) return
  const l = ++lan
  dangTai.value = true
  try {
    const d = await trungTam.get<DsTt>(`/api/v1/dia-ban/${id}/tiep-nhan`, { ngay: ngay.value, nguoi: thamNguoi.value })
    if (l !== lan) return
    ds.value = d
    emit('loi', '')
    if (choMo != null && d.ho_so.some(h => h.id === choMo)) chonId.value = choMo
    choMo = null
    if (chonId.value == null || !d.ho_so.some(h => h.id === chonId.value) && !ketQuaTim.value) {
      const ngoai = d.ho_so.filter(h => nhomHoSo(h) !== 'trung')             // thư mục Trùng đóng sẵn: chọn hồ sơ ngoài thư mục trước
      chonId.value = (ngoai.find(h => h.muc === 'kiem' || h.muc === 'loi') ?? ngoai[0] ?? d.ho_so[0])?.id ?? null
    }
    batNghe(d.su_kien_id)
  } catch (e) {
    if (l === lan) baoLoi(e)
  } finally {
    if (l === lan) dangTai.value = false
  }
}

// Luồng sự kiện: hồ sơ của địa bàn đổi (điện thoại gửi trang, người khác sửa mã…) → đọc lại danh sách (gộp các sự kiện sát nhau)
let dung: (() => void) | null = null
let henNap: ReturnType<typeof setTimeout> | undefined
function batNghe(tu: number) {
  if (dung) return
  dung = ngheSuKien(tu, sk => {
    if (sk.doi_tuong !== 'tn_ho_so' || sk.dia_ban_id !== diaBan.value) return
    clearTimeout(henNap)
    henNap = setTimeout(() => { void nap() }, 400)
  }, { ketNoi: co => { ketNoi.value = co } })
}
function boNghe() {
  dung?.()
  dung = null
}

// 28/11/2026 (Ctrl K — tìm toàn cục): ?ngay=yyyy-mm-dd&mo=<id> mở đúng ngày + hồ sơ (lúc mở trang và khi địa chỉ đổi lúc đang ở trang);
// đọc xong thì bỏ khỏi địa chỉ. `choMo`: hồ sơ cần chọn khi danh sách của ngày đó về.
const route = useRoute()
const router = useRouter()
let choMo: number | null = null
function docDiaChi(): boolean {
  const mo = Number(route.query.mo), n = route.query.ngay
  if (!Number.isInteger(mo) || mo <= 0 || typeof n !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(n)) return false
  const con = { ...route.query }
  delete con.mo
  delete con.ngay
  void router.replace({ query: con })
  choMo = mo
  ngay.value = n
  loc.value = ''
  tim.value = ''
  ketQuaTim.value = null
  return true
}
watch(() => route.query.mo, () => {
  if (!docDiaChi()) return
  if (nguoi.value !== MOI_NGUOI) nguoi.value = MOI_NGUOI          // watch(nguoi) đọc lại danh sách
  else void nap()
})
watch(diaBan, () => {
  boNghe()
  ds.value = null
  chonId.value = null
  ketQua.value = null
  ngay.value = 'hom-nay'
  nguoi.value = MOI_NGUOI
  loc.value = ''
  docDiaChi()
  void nap()
}, { immediate: true })
watch(nguoi, () => {
  chonId.value = null
  loc.value = ''
  tim.value = ''
  ketQuaTim.value = null
  void nap()
})
onBeforeUnmount(() => {
  boNghe()
  clearTimeout(henNap)
  clearInterval(demNguoc)
  clearInterval(hoiTripod)
  for (const u of Object.values(anh.value)) URL.revokeObjectURL(u)
})

function chonNgay(n: string) {
  ngay.value = n
  loc.value = ''
  tim.value = ''
  ketQuaTim.value = null
  chonId.value = null
  void nap()
}
let henTim: ReturnType<typeof setTimeout> | undefined
watch(tim, v => {
  clearTimeout(henTim)
  if (!v.trim()) { ketQuaTim.value = null; return }
  henTim = setTimeout(async () => {
    try {
      ketQuaTim.value = (await trungTam.get<{ ho_so: HoSoTt[] }>(`/api/v1/dia-ban/${diaBan.value}/tiep-nhan/tim`,
        { tu: v.trim(), nguoi: thamNguoi.value })).ho_so
    } catch (e) { baoLoi(e) }
  }, 300)
})

// Ô mã theo hồ sơ: chưa sửa thì theo máy chủ; đã sửa thì giữ chữ đang gõ (như components/tiep_nhan/o-ma.ts)
watch(ct, (h, cu) => {
  if (!h) return
  if (h.id !== cu?.id) { viTri.value = 0; daSuaMa.value = false }
  if (!daSuaMa.value) oMa.value = h.ma ?? ''
  if (viTri.value >= h.trang.length) viTri.value = Math.max(0, h.trang.length - 1)
})

// Ảnh trang: thẻ ảnh không gửi được Authorization → tải bằng fetch rồi dựng URL blob (nhớ theo trang + góc xoay + góc nắn; `goc` = ảnh
// chưa nắn cho khung Chỉnh 4 góc). 19/11/2026: tải trước mọi trang của hồ sơ đang chọn (khung ảnh ImageViewer lật trang không chờ) và đo cỡ
// ảnh thật (đã xoay / nắn) cho khung.
const coAnh = ref<Record<string, [number, number]>>({})
const dangTaiAnh = new Set<string>()
function doCo(url: string): Promise<[number, number] | null> {
  return new Promise(ok => {
    const im = new Image()
    im.onload = () => ok(im.naturalWidth ? [im.naturalWidth, im.naturalHeight] : null)
    im.onerror = () => ok(null)
    im.src = url
  })
}
async function taiAnh(t: TrangTt, chuaNan = false) {
  const h = ct.value
  const khoa = khoaAnh(t, chuaNan)
  if (!h || anh.value[khoa] || dangTaiAnh.has(khoa)) return
  dangTaiAnh.add(khoa)
  try {
    const url = URL.createObjectURL(await trungTam.blob(duongAnhTrang(h.id, t, 1600, chuaNan)))
    const co = await doCo(url)
    if (co) coAnh.value = { ...coAnh.value, [khoa]: co }
    anh.value = { ...anh.value, [khoa]: url }
  } catch (e) { baoLoi(e) } finally { dangTaiAnh.delete(khoa) }
}
watch(trangCt, ts => { for (const t of ts) void taiAnh(t) }, { immediate: true })
const urlAnh = computed(() => (trangXem.value ? anh.value[khoaAnh(trangXem.value)] : undefined))
const trangAnh = computed(() => trangChoKhung(trangCt.value, anh.value, coAnh.value))

async function ghi(viec: () => Promise<unknown>, xong?: string, giuTrang?: number) {
  if (dangGhi.value) return
  dangGhi.value = true
  try {
    await viec()
    if (xong) thongBao(xong, 'success')
    await nap()
    if (giuTrang != null) xemTrang(giuTrang)
  } catch (e) {
    baoLoi(e)
    if (e instanceof LoiApi && e.status === 409) await nap()
  } finally {
    dangGhi.value = false
  }
}
const duong = (h: HoSoTt) => `/api/v1/tiep-nhan/${h.id}`
function luuMa() {
  const h = ct.value
  if (!h || !oMa.value.trim()) return
  void ghi(async () => {
    await trungTam.put(`${duong(h)}/ma`, { ma: oMa.value.trim(), rev: h.rev, boi: 'tay' })
    daSuaMa.value = false
    // sang hồ sơ kế tiếp còn thiếu mã (dưới hồ sơ vừa lưu, hết thì vòng lên đầu — 18/11/2026; trước đó: hồ sơ cần kiểm đầu danh sách)
    const ke = hoSoThieuMaKe(dsHien.value, h.id)
    if (ke) chonHoSo(ke.id)
  })
}
// ---- chọn hồ sơ + phím tắt (18/11/2026)
const ID_O_MA = 'tn-o-ma'
/** Chọn hồ sơ `id` (bấm hàng, ↑ ↓, sau khi lưu mã): con trỏ vào ô mã (hồ sơ chưa chuyển), bôi đen chữ để gõ là thay. */
function chonHoSo(id: number) {
  chonId.value = id
  void nextTick(() => {
    document.querySelector('.tn-hang.chon')?.scrollIntoView({ block: 'nearest' })   // danh sách cuộn riêng: ↑ ↓ ra ngoài vùng nhìn
    const o = document.getElementById(ID_O_MA) as HTMLInputElement | null
    o?.focus()
    o?.select()
  })
}
// 29/11/2026: sang hồ sơ trên / dưới = bấm hộ hàng của nó trong UListbox (hàng đó nhận con trỏ, tô, cuộn tới như khi bấm chuột, rồi
// chonHoSo đưa con trỏ vào ô mã); hàng chưa có trên trang → chọn thẳng.
function sangHoSo(huong: 1 | -1) {
  const h = hoSoBen(dsHien.value, chonId.value, huong)
  if (!h) return
  const hang = hangCua(khungCot.value, h.id)
  if (hang) hang.click()
  else chonHoSo(h.id)
}
/** ↑ ↓ khi con trỏ ở một hàng: UListbox đã dời con trỏ (và chặn phím của trang — defaultPrevented) → chọn hồ sơ trên / dưới hồ sơ đang
 *  chọn như phím trang. */
function phimDs(e: KeyboardEvent) {
  if ((e.key === 'ArrowUp' || e.key === 'ArrowDown') && idHang(e.target) != null) sangHoSo(e.key === 'ArrowDown' ? 1 : -1)
}
/** Trong ô mã: ↑ ↓ sang hồ sơ trên / dưới (ô một dòng, ↑ ↓ không có việc gì khác). */
function phimOMa(e: KeyboardEvent) {
  if (e.isComposing || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || (e.key !== 'ArrowUp' && e.key !== 'ArrowDown')) return
  e.preventDefault()
  sangHoSo(e.key === 'ArrowDown' ? 1 : -1)
}
function phimTn(e: KeyboardEvent) {
  const p = phimTiepNhan(e, !!document.querySelector('[role="dialog"], [role="alertdialog"]'))
  if (!p) return
  if (p === 'tren' || p === 'duoi') { e.preventDefault(); sangHoSo(p === 'duoi' ? 1 : -1); return }
  if (cheDo.value) return                                 // đang Khoanh vùng mã / Chỉnh 4 góc: không lật / xoay trang
  if (p === 'trang_truoc' || p === 'trang_sau') {
    e.preventDefault()
    viTri.value = Math.max(0, Math.min(trangCt.value.length - 1, viTri.value + (p === 'trang_sau' ? 1 : -1)))
    return
  }
  if (!trangXem.value) return
  if (!chuaChuyen.value) {                                // đã chuyển / đã hủy: chỉ xoay để xem (như Rà soát OCR), không ghi máy chủ
    e.preventDefault()
    for (let k = p === 'xoay_phai' ? 1 : 3; k > 0; k--) khungAnh.value?.lam('rot')
    return
  }
  if (dangGhi.value) return
  e.preventDefault()
  void xoay(p === 'xoay_phai' ? 90 : -90)
}
useBatPhim(phimTn)
usePhimTrang(() => [
  { nhan: 'Hồ sơ trên / hồ sơ dưới (cả trong ô mã)', kbds: KT.ho_so },
  { nhan: 'Trang trước / trang sau của hồ sơ', kbds: KT.trang },
  { nhan: 'Xoay phải', kbds: KT.xoay_phai },
  { nhan: 'Xoay trái', kbds: KT.xoay_trai },
  { nhan: 'Lưu mã, sang hồ sơ còn thiếu mã', kbds: KT.luu_ma },
  ...(cheDo.value ? [{ nhan: cheDo.value === 'vung' ? 'Thoát Khoanh vùng mã' : 'Thoát Chỉnh 4 góc', kbds: KT.thoat_cham }] : []),
  ...(tripod.value ? [
    { nhan: 'Chụp GCN (tripod)', kbds: KT.chup_gcn, chay: () => { if (chupDuoc.value) void chupTripod('GCN') }, icon: bieuTuong('add_a_photo') },
    { nhan: 'Chụp GT (tripod)', kbds: KT.chup_gt, chay: () => { if (chupDuoc.value) void chupTripod('GT') }, icon: bieuTuong('add_a_photo') },
  ] : []),
])
const xoay = (d: number) => ct.value && trangXem.value &&
  ghi(() => trungTam.post(`${duong(ct.value!)}/trang/${trangXem.value!.id}/xoay`, { do: d, rev: ct.value!.rev }))
/** Xem trang `id` của hồ sơ đang chọn (sau khi sửa / chụp: trang vừa đổi chỗ / đổi loại / vừa thêm). */
function xemTrang(id: number) {
  const i = trangCt.value.findIndex(t => t.id === id)
  if (i >= 0) viTri.value = i
}

// ------------------------------------------------------------------ sửa trang (chuột phải vào ảnh, hoặc nút Sửa trang)
type ViecTrang = 'doi_loai' | 'len' | 'xuong'
function suaTrang(viec: ViecTrang) {
  const h = ct.value, t = trangXem.value
  if (h && t) void ghi(() => trungTam.post(`${duong(h)}/trang/${t.id}/sua`, { viec, rev: h.rev }), undefined, t.id)
}
const doiNhom = () => ct.value && ghi(() => trungTam.post(`${duong(ct.value!)}/doi-nhom`, { rev: ct.value!.rev }), 'Đã đổi chỗ cả nhóm GCN ↔ GT')
const cungLoai = computed(() => trangCt.value.filter(t => t.loai === trangXem.value?.loai))
const MUC_ANH = computed(() => {
  const t = trangXem.value
  const i = t ? cungLoai.value.findIndex(x => x.id === t.id) : -1
  const khac = t?.loai === 'GCN' ? 'GT' : 'GCN'
  const bia = t?.loai === 'GCN' && t.stt === 1
  return [
    [...(bia ? [{ label: 'Khoanh vùng mã', icon: bieuTuong('crop_free'), onSelect: () => { cheDo.value = 'vung' } }] : []),
     { label: 'Chỉnh 4 góc', icon: bieuTuong('crop'), onSelect: () => { cheDo.value = 'goc' } },
     { label: 'Lấy lại ảnh gốc', icon: bieuTuong('reset_image'), disabled: !t?.goc, onSelect: () => { void nanGoc(null) } }],
    [{ label: 'Xoay trái', icon: bieuTuong('rotate_left'), onSelect: () => { void xoay(-90) } },
     { label: 'Xoay phải', icon: bieuTuong('rotate_right'), onSelect: () => { void xoay(90) } }],
    [{ label: `Chuyển sang ${khac}`, icon: bieuTuong('swap_horiz'), onSelect: () => suaTrang('doi_loai') },
     { label: 'Dời lên trước', icon: bieuTuong('keyboard_arrow_up'), disabled: i <= 0, onSelect: () => suaTrang('len') },
     { label: 'Dời ra sau', icon: bieuTuong('keyboard_arrow_down'), disabled: i < 0 || i >= cungLoai.value.length - 1, onSelect: () => suaTrang('xuong') },
     { label: 'Đổi chỗ cả nhóm GCN ↔ GT', icon: bieuTuong('swap_vert'), onSelect: () => { void doiNhom() } }],
    [{ label: 'Thay bằng file…', icon: bieuTuong('upload'), onSelect: () => chonTep('thay') },
     { label: 'Thêm trang GCN từ file…', icon: bieuTuong('add'), onSelect: () => chonTep('GCN') },
     { label: 'Thêm trang GT từ file…', icon: bieuTuong('add'), onSelect: () => chonTep('GT') }],
    [{ label: 'Xóa trang', icon: bieuTuong('delete'), color: 'error' as const, onSelect: () => { hoi.value = 'xoa_trang' } }],
  ]
})

// Khoanh vùng mã trên bìa (máy chủ đọc lại bằng RapidOCR chỉ trong vùng, mã điền vào ô — người kiểm vẫn bấm Xác nhận) và Chỉnh 4 góc
// (nắn phẳng phối cảnh; ảnh gốc giữ nguyên) — components/tiep_nhan/ChamAnh.vue, như trang trên máy.
const cheDo = ref<'' | 'vung' | 'goc'>('')
watch(() => `${ct.value?.id}/${trangXem.value?.id}/${trangXem.value?.xoay}`, () => { cheDo.value = '' })
watch(cheDo, c => { if (c === 'goc' && trangXem.value) void taiAnh(trangXem.value, true) })
const anhChuaNan = computed(() => (trangXem.value ? anh.value[khoaAnh(trangXem.value, true)] ?? '' : ''))
function khoanhVungMa() {
  const i = trangCt.value.findIndex(t => t.loai === 'GCN')
  if (i < 0) return
  viTri.value = i
  void nextTick(() => { cheDo.value = 'vung' })
}
const dangCham = ref(false)
async function xongCham(gt: [number, number, number, number] | Diem[]) {
  const h = ct.value, t = trangXem.value
  if (!h || !t || dangCham.value) return
  dangCham.value = true
  try {
    if (cheDo.value === 'vung') {
      const d = await trungTam.post<{ ma: string; ung_vien: string[] }>(`${duong(h)}/trang/${t.id}/doc-vung`, { vung: gt })
      if (!d.ma) {
        thongBao('Không đọc được mã — khoanh rộng hơn hoặc gõ mã theo ảnh.', 'warning')
        return
      }
      oMa.value = d.ma
      daSuaMa.value = true
      cheDo.value = ''
      const khac = d.ung_vien.filter(u => u !== d.ma)
      thongBao(`Đọc được: ${d.ma}${khac.length ? ` (khác: ${khac.join(', ')})` : ''} — đối chiếu ảnh rồi bấm Xác nhận.`, 'success')
    } else {
      cheDo.value = ''
      await nanGoc(gt as Diem[])
    }
  } catch (e) { baoLoi(e) } finally { dangCham.value = false }
}
function nanGoc(goc: Diem[] | null) {
  const h = ct.value, t = trangXem.value
  if (!h || !t) return
  return ghi(() => trungTam.post(`${duong(h)}/trang/${t.id}/nan`, { goc, rev: h.rev }),
    goc ? 'Đã nắn phẳng trang' : 'Đã lấy lại ảnh gốc', t.id)
}

// Thay trang đang xem / thêm trang bằng file ảnh từ máy tính (JPEG / PNG — máy chủ chuẩn hóa như ảnh điện thoại gửi); nhận cả hồ sơ đã
// Hoàn tất chưa chuyển (may_chu=true). op ngẫu nhiên: bấm hai lần khi mạng chậm không thêm hai trang.
const oTep = ref<HTMLInputElement | null>(null)
const kieuTep = ref<'thay' | 'GCN' | 'GT'>('thay')
function chonTep(k: 'thay' | 'GCN' | 'GT') {
  kieuTep.value = k
  oTep.value?.click()
}
function napTep(e: Event) {
  const o = e.target as HTMLInputElement
  const f = o.files?.[0]
  o.value = ''
  const h = ct.value, t = trangXem.value, k = kieuTep.value
  if (!f || !h || (k === 'thay' && !t)) return
  const form = new FormData()
  form.append('anh', f, f.name)
  form.append('loai', k === 'thay' ? t!.loai : k)
  form.append('op', `may-tinh-${crypto.randomUUID()}`)
  form.append('may_tinh', 'true')
  if (k === 'thay') form.append('thay', String(t!.id))
  let moi = 0
  void ghi(async () => {
    const d = await trungTam.guiForm<{ trang: { id: number } }>(`${duong(h)}/trang`, form)
    moi = d.trang.id
  }, k === 'thay' ? `Đã thay trang bằng file ${f.name}` : `Đã thêm trang ${k} từ file ${f.name}`).then(() => { if (moi) xemTrang(moi) })
}

// Mã máy chủ đọc từ bìa (RapidOCR) — người kiểm bấm để điền vào ô rồi Xác nhận
const goiY = computed(() => (ct.value && chuaChuyen.value ? goiYMa(ct.value) : []))
function chonGoiY(m: string) {
  oMa.value = m
  daSuaMa.value = true
}

function xacNhan() {
  const h = ct.value, viec = hoi.value
  hoi.value = ''
  if (viec === 'huy' && h) void ghi(() => trungTam.del(duong(h)), 'Đã hủy hồ sơ')
  else if (viec === 'xoa_trang' && h && trangXem.value) void ghi(() => trungTam.del(`${duong(h)}/trang/${trangXem.value!.id}`), 'Đã xóa trang')
  else if (viec === 'thu_hoi' && h) {
    void ghi(async () => {
      const d = await trungTam.post<HoSoTt>(`${duong(h)}/thu-hoi`, { rev: h.rev })
      thongBao(cauThuHoi(d), 'success')
    })
  } else if (viec === 'don_anh') {
    void ghi(async () => {
      const d = await trungTam.post<{ ho_so: number; trang: number }>(`/api/v1/dia-ban/${diaBan.value}/tiep-nhan/don-anh`, {})
      thongBao(d.ho_so ? `Đã dọn ảnh ${d.trang} trang của ${d.ho_so} hồ sơ` : 'Không có ảnh cũ nào để dọn', 'success')
    })
  }
  else if (viec === 'chuyen' && ds.value) {
    void ghi(async () => {
      ketQua.value = await trungTam.post<KetQuaChuyen>(`/api/v1/dia-ban/${diaBan.value}/tiep-nhan/chuyen`,
        { ngay: ds.value!.ngay, ca_chua_kiem: tich.value, ...(thamNguoi.value ? { nguoi: Number(thamNguoi.value) } : {}) })
      tich.value = false
    })
  }
}

// Ghép điện thoại: mã QR một lần (hạn 10 phút) — điện thoại vào bằng tài khoản của chính người đang dùng app. 19/11/2026: mã mở trang
// Điện thoại của bản web ở mục Hồ sơ (camera thường — iPhone chưa có app); app Bá Nin Quét quét mã trong app như trước.
let demNguoc: ReturnType<typeof setInterval> | undefined
async function moGhep() {
  try {
    const p = await layPhien()
    ghep.value = await trungTam.post<MaGhep>('/api/v1/ma-ghep', { dia_ban_id: diaBan.value, goc: p?.may_chu, trang: 'ho_so' })
    conGiay.value = ghep.value.giay
    clearInterval(demNguoc)
    demNguoc = setInterval(() => { if (--conGiay.value <= 0) clearInterval(demNguoc) }, 1000)
  } catch (e) { baoLoi(e) }
}
function chepLienKet() {
  if (ghep.value?.lien_ket) void navigator.clipboard?.writeText(ghep.value.lien_ket).then(() => thongBao('Đã chép liên kết ghép nối', 'success'))
}

// ------------------------------------------------------------------ chế độ tripod: điện thoại cùng tài khoản trên giá, máy tính bấm chụp
const tripodMc = ref<TripodTt | null>(null)
const tripod = computed(() => tripodTuMayChu(tripodMc.value))
let hoiTripod: ReturnType<typeof setInterval> | undefined
async function napTripod() {
  if (diaBan.value == null || document.hidden) return
  // hỏi mỗi 4 giây: lượt sau là lần thử lại (docTripodTt tắt thử lại của lớp gọi chung); lỗi → coi như chưa có điện thoại nào trên giá
  try { tripodMc.value = await docTripodTt(diaBan.value) } catch { tripodMc.value = null }
}
onMounted(() => {
  void napTripod()
  hoiTripod = setInterval(() => { void napTripod() }, 4000)
})
useBatPhim(phimChup)
const chupDuoc = computed(() => !!tripod.value && chuaChuyen.value)
const dangChup = ref(false)
async function chupTripod(loai: 'GCN' | 'GT', lai = false) {
  const h = ct.value
  if (!h || dangChup.value) return
  const thay = lai ? trangXem.value?.id ?? null : null
  dangChup.value = true
  try {
    const d = await trungTam.post<{ trang: TrangTt; anh_goc: { rong: number; cao: number; kieu: string } }>(
      `/api/v1/dia-ban/${diaBan.value}/tripod/chup`, { kieu: 'ho_so', ho_so_id: h.id, loai: lai ? trangXem.value?.loai ?? loai : loai, thay })
    await nap()
    xemTrang(d.trang.id)
    if (d.trang.canh_bao.length) thongBao(`Ảnh ${d.trang.loai} trang ${d.trang.stt}: ${d.trang.canh_bao.join(', ')} — chụp lại nếu cần`, 'warning', 10)
    else thongBao(cauDaChup(`${lai ? 'lại ' : ''}${d.trang.loai} trang ${d.trang.stt}`, { ...d.anh_goc, canh_bao: '' }), 'success', 3)
  } catch (e) {
    baoLoi(e)
    void napTripod()
  } finally { dangChup.value = false }
}
const thonMoi = ref('')
const dangTao = ref(false)
async function hoSoMoi() {
  if (!thonMoi.value || dangTao.value) return
  dangTao.value = true
  try {
    const h = await trungTam.post<HoSoTt>(`/api/v1/dia-ban/${diaBan.value}/tiep-nhan`, { thon: thonMoi.value })
    tim.value = ''
    ketQuaTim.value = null
    ngay.value = 'hom-nay'
    chonId.value = h.id
    await nap()
  } catch (e) { baoLoi(e) } finally { dangTao.value = false }
}
// F8 = chụp trang GCN, F9 = chụp trang GT vào hồ sơ đang xem (ăn cả khi con trỏ ở ô mã); không chụp được thì nói vì sao
function phimChup(e: KeyboardEvent) {
  const p = phimTripod(e, !!document.querySelector('[role="dialog"], [role="alertdialog"]'))
  if (!p) return
  e.preventDefault()
  if (!tripod.value) thongBao(CAU_CHUA_CO_TRIPOD, 'warning')
  else if (!chupDuoc.value) thongBao(`Chọn hồ sơ đang chụp (hoặc Hồ sơ mới) rồi bấm ${p}.`, 'warning')
  else void chupTripod(p === 'F9' ? 'GT' : 'GCN')
}

// Nhãn nút chính ở đáy cột: số hồ sơ sẽ chuyển (không tích "chuyển cả hồ sơ chưa kiểm mã"); chỉ còn hồ sơ cần kiểm → hỏi trong hộp.
const nhanNutChuyen = computed(() => {
  const so = ds.value?.chuyen_ngay ?? 0
  return so ? `Chuyển ${so} hồ sơ vào OCR` : coChoChuyen.value ? 'Chuyển vào OCR' : 'Chưa có hồ sơ chờ chuyển'
})
const soLieu = computed(() => {
  const t = ds.value?.tong
  return t ? [
    { ten: 'ho_so', bieu_tuong: 'folder', so: t.ho_so, cau: `${t.ho_so} hồ sơ` },
    { ten: 'trang', bieu_tuong: 'description', so: t.trang, cau: `${t.trang} trang ảnh` },
  ] : []
})
const nhanLuuMa = computed(() => (ct.value?.can_kiem && ct.value.ma ? 'Xác nhận' : 'Lưu mã'))
const TIEU_DE_HOI = { huy: 'Hủy hồ sơ?', xoa_trang: 'Xóa trang?', chuyen: 'Chuyển vào OCR?', thu_hoi: 'Thu hồi hồ sơ đã chuyển?', don_anh: 'Dọn ảnh cũ?' }
const moTrung = ref(false)                                   // thư mục Trùng ở đầu danh sách: đóng sẵn
const cot = computed(() => (ketQuaTim.value ? { trung: [], hien: ketQuaTim.value } : danhSachHien(ds.value?.ho_so ?? [], loc.value, moTrung.value)))
const dsHien = computed(() => cot.value.hien)
// hàng của UListbox; hồ sơ đang chọn tô bằng lớp `chon` (không v-model: Reka dời con trỏ vào hàng được chọn mỗi lần giá trị đổi không do
// bấm — sẽ kéo con trỏ khỏi ô mã sau Lưu mã / ↑ ↓ trong ô mã)
const nhoMucHs = new Map()
const mucHs = computed(() => mucGiu(dsHien.value,
  h => `dl-hang tn-hang${h.id === chonId.value ? ' chon' : ''}${cot.value.trung.length > 0 && nhomHoSo(h) === 'trung' ? ' ms-4 w-auto' : ''}`,
  (h, lop) => ({ id: h.id, hs: h, ...KHONG_TYPEAHEAD, class: lop, onSelect: () => { chonHoSo(h.id) } }), nhoMucHs))
// danh sách đổi (luồng sự kiện, lọc, thư mục Trùng) → dựng lại UListbox (khoaDs); con trỏ đang ở một hàng thì về đúng hồ sơ đó
const khoaHs = computed(() => khoaDs(dsHien.value))
watch(khoaHs, () => {
  const id = idHang(document.activeElement)
  if (id != null) setTimeout(() => veHang(khungCot.value, id), 0)            // sau lượt tô hàng đầu của Reka lúc dựng (da-luu.ts)
})
const MUC_THEM = [[{ label: 'Dọn ảnh cũ…', icon: bieuTuong('cleaning_services'), onSelect: () => { hoi.value = 'don_anh' } }]]
const nhanTrang = computed(() => {
  const t = trangXem.value
  return t ? `${t.loai} ${t.stt}/${trangCt.value.filter(x => x.loai === t.loai).length}` : ''
})
</script>

<template>
  <div class="flex flex-col gap-3">
    <!-- 19/11/2026 người dùng: không cần dòng "Đang nhận hồ sơ từ điện thoại" — chỉ báo khi mất kết nối; nút Ghép điện thoại vào khung chi
         tiết, chỉ biểu tượng (20/11/2026: cùng hàng với mã) -->
    <div v-if="!ketNoi" class="flex flex-wrap items-center gap-3 text-sm">
      <span class="flex items-center gap-1.5">
        <span class="size-2 rounded-full bg-[var(--ui-warning)]" />
        Mất kết nối — đang nối lại…
      </span>
    </div>
    <!-- chế độ tripod: điện thoại (cùng tài khoản) trên giá đang chờ lệnh chụp -->
    <div v-if="tripod" class="flex flex-wrap items-center gap-2 rounded-md border border-[var(--ui-border)] px-3 py-2 text-sm">
      <UIcon :name="bieuTuong('photo_camera')" class="size-4 text-success" />
      <span class="truncate" :title="nhanTripod(tripod)">Tripod: {{ nhanTripod(tripod) }}</span>
      <!-- 18/11/2026: phím chụp hiện bằng UKbd (trước là chữ trong tooltip) -->
      <span class="flex items-center gap-1 text-xs text-muted"><UKbd value="F8" size="sm" /> GCN <UKbd value="F9" size="sm" /> GT</span>
      <USelect v-model="thonMoi" :items="ds?.thon ?? []" :placeholder="chuThon(capXaDangChon())" size="sm" class="ml-auto w-40" />
      <UButton label="Hồ sơ mới" :icon="bieuTuong('add')" size="sm" :disabled="!thonMoi" :loading="dangTao" @click="hoSoMoi" />
    </div>

    <div ref="khungCot" class="tn-khung" :style="{ height: `${caoCot}px` }">
      <!-- Cột hồ sơ theo ngày (components/chung/CotTheoNgay.vue — như trang Nhập đơn): ô tìm mã, Người làm (quản trị viên), các ngày, nút lọc
           theo nhóm, hồ sơ của ngày (hai dòng: dấu + mã + số trang GCN / GT, rồi thôn · giờ · người gửi), dòng đáy: tổng + Chuyển vào OCR + ⋯ -->
      <CotTheoNgay v-model:tim="tim" :khoa-thu="KHOA_THU" :khoa-rong="KHOA_RONG" :rong-mac-dinh="300" :nut-thu="NUT_THU" :nut-mo="NUT_MO"
                   nhan-tim="Tìm theo mã" nhan-tim-day-du="Tìm hồ sơ theo mã trên mọi ngày" :cac-ngay="cacNgay" :ngay-chon="ds?.ngay" don-vi="hồ sơ"
                   :so-ray="ds ? ds.ho_so.length : null" :cau-ray="ds ? `${ds.ho_so.length} hồ sơ ngày ${nhanNgay(ds.ngay)}` : undefined"
                   @chon-ngay="chonNgay">
        <!-- 20/11/2026 (người dùng: "redesign lại ui phần này", chọn Một hàng; rồi "hiển thị icon rồi ấn vào thì sổ xuống thôi chứ không cần
             hiển thị chữ"): ô Người làm là nút biểu tượng nhóm cùng hàng ô tìm, bấm xổ danh sách; đang lọc một người thì nút tô nền, rê
             chuột xem đang chọn ai -->
        <template #canh-tim>
          <UDropdownMenu v-if="ds?.xem_tat_ca" :items="mucNguoi" :content="{ align: 'end' }" :ui="{ content: 'min-w-56 max-h-96 overflow-auto' }">
            <UTooltip :text="`${NHAN_NGUOI_LAM}: ${tenNguoiChon}`">
              <UButton :icon="bieuTuong('group')" :aria-label="`${NHAN_NGUOI_LAM}: ${tenNguoiChon}`" color="neutral"
                       :variant="nguoi === MOI_NGUOI ? 'ghost' : 'soft'" />
            </UTooltip>
          </UDropdownMenu>
        </template>
        <template #truoc-ds>
          <div v-if="ds && !ketQuaTim && nutLoc.length > 1" class="flex flex-wrap gap-1 px-1" role="group" aria-label="Lọc hồ sơ theo nhóm">
            <UButton :label="`Tất cả ${ds.ho_so.length}`" size="xs" color="neutral" :variant="loc ? 'ghost' : 'solid'" @click="loc = ''" />
            <UButton v-for="n in nutLoc" :key="n.nhom" :label="`${n.ten} ${n.so}`" size="xs" color="neutral" :variant="loc === n.nhom ? 'solid' : 'soft'"
                     :aria-pressed="loc === n.nhom" @click="loc = loc === n.nhom ? '' : n.nhom" />
          </div>
        </template>
        <div v-if="dangTai && !ds" class="flex flex-col gap-2 p-1" role="status" aria-label="Đang đọc hồ sơ…">
          <USkeleton v-for="i in 8" :key="i" class="h-11 w-full" />
        </div>
        <p v-else-if="!dsHien.length && !cot.trung.length" class="dl-trong-chu">{{ ketQuaTim ? `Không có hồ sơ nào có mã chứa “${tim.trim()}”.` : loc ? `Không còn hồ sơ ${TEN_NHOM[loc].toLowerCase()}.` : 'Ngày này chưa có hồ sơ.' }}</p>
        <!-- 22/11/2026 (người dùng: "để vào 1 folder trùng đi"): hồ sơ Trùng mã nằm trong thư mục, bấm mở / đóng -->
        <UButton v-if="cot.trung.length" :label="`${TEN_NHOM.trung} ${cot.trung.length}`" :icon="bieuTuong(moTrung ? 'folder_open' : 'folder')"
                 :trailing-icon="bieuTuong(moTrung ? 'keyboard_arrow_up' : 'keyboard_arrow_down')" :ui="{ trailingIcon: 'ms-auto' }" color="neutral"
                 variant="ghost" block class="justify-start" :aria-expanded="moTrung" title="Hồ sơ có mã đã OCR hoặc đã chuyển — không chuyển được"
                 @click="moTrung = !moTrung" />
        <!-- hàng hồ sơ = UListbox (29/11/2026): bấm / Enter chọn hồ sơ; ↑ ↓ ở một hàng chọn hồ sơ trên / dưới (phimDs) -->
        <UListbox v-if="mucHs.length" :key="khoaHs" :items="mucHs" by="id" selection-behavior="replace" :highlight-on-hover="false" aria-label="Hồ sơ"
                  :ui="UI_DS_COT" @keydown="phimDs">
          <template #item="{ item: { hs: h } }">
            <div class="dl-mo" :data-hang="h.id" :title="[dauHoSo(h).chu, ...(h.kiem ?? []).map(k => k.cau), h.thiet_bi.ten].filter(Boolean).join('\n')">
              <span class="dl-ten">
                <UIcon :name="bieuTuong(dauHoSo(h).bieu_tuong)" :class="dauHoSo(h).mau" class="size-4 shrink-0 self-center" />
                <strong class="font-mono" :class="h.ma ? '' : 'text-muted'">{{ maHien(h) }}</strong>
                <small class="dl-loai" :title="`GCN ${h.so_trang.GCN} trang, GT ${h.so_trang.GT} trang`">
                  <em class="not-italic" :class="trangLa(h).gcn ? 'text-warning' : ''">{{ h.so_trang.GCN || '–' }}</em> /
                  <em class="not-italic" :class="trangLa(h).gt ? 'text-warning' : ''">{{ h.so_trang.GT || '–' }}</em>
                </small>
              </span>
              <small>{{ [ketQuaTim ? nhanNgay(h.ngay) : '', nhanPhuHoSo(h, !!thamNguoi)].filter(Boolean).join(' · ') }}</small>
            </div>
          </template>
        </UListbox>
        <template #day>
          <template v-if="ketQuaTim">{{ ketQuaTim.length }} hồ sơ trên mọi ngày</template>
          <!-- 20/11/2026 (người dùng chọn "Nút to ghi số"): số liệu + ⋯ một dòng, nút chính rộng hết cột ghi số hồ sơ sẽ chuyển -->
          <div v-else-if="ds" class="flex w-full flex-col gap-1.5 pb-1.5">
            <div class="flex items-center justify-between gap-2 text-xs text-muted">
              <!-- 20/11/2026 (người dùng: "sử dụng icon như bên nhap_don"): biểu tượng + số, tên ở chú thích rê chuột -->
              <span class="flex items-center gap-x-2.5 tabular-nums">
                <UTooltip v-for="m in soLieu" :key="m.ten" :text="m.cau">
                  <span class="inline-flex items-center gap-0.5" :aria-label="m.cau">
                    <UIcon :name="bieuTuong(m.bieu_tuong)" class="size-4 shrink-0" />{{ m.so }}
                  </span>
                </UTooltip>
              </span>
              <UDropdownMenu :items="MUC_THEM">
                <UButton :icon="bieuTuong('more_horiz')" color="neutral" variant="ghost" size="xs" aria-label="Thêm" :disabled="dangGhi" />
              </UDropdownMenu>
            </div>
            <UTooltip :text="khoiChuyen.cau">
              <UButton :label="nhanNutChuyen" :icon="bieuTuong('drive_file_move')" block :color="ds.chuyen_ngay ? 'primary' : 'neutral'"
                       :variant="ds.chuyen_ngay ? 'solid' : 'outline'" :disabled="!coChoChuyen || dangGhi" :loading="dangGhi && hoi === ''"
                       @click="hoi = 'chuyen'" />
            </UTooltip>
          </div>
        </template>
      </CotTheoNgay>

      <!-- Chi tiết. 20/11/2026 (người dùng): bỏ dòng trạng thái ở đầu khung, Ghép điện thoại lên cùng hàng với mã; bỏ luôn người gửi ·
           điện thoại · giờ (đã có ở hàng danh sách). Nút chỉ có biểu tượng, tên ở UTooltip + aria-label (19/11/2026). Một hàng: trái việc với mã (ô mã liền nút Lưu, Khoanh
           vùng mã) hoặc mã đã chuyển; phải phần còn thiếu, Hủy hồ sơ / Thu hồi, Ghép điện thoại. Bỏ Hoàn tất / Mở lại để chụp
           (20/11/2026: bỏ bước Hoàn tất — máy chủ tự coi hồ sơ là xong khi 2 phút không nhận ảnh mới). -->
      <div class="tn-chi-tiet">
        <div class="flex flex-wrap items-center gap-1">
          <template v-if="ct && chuaChuyen">
            <UFieldGroup>
              <UInput :id="ID_O_MA" v-model="oMa" placeholder="Mã hồ sơ (ví dụ AB 00305474)" class="w-64 font-mono" @update:model-value="daSuaMa = true"
                      @keydown.enter="luuMa" @keydown="phimOMa" />
              <UTooltip :text="nhanLuuMa" :kbds="['enter']">
                <UButton :icon="bieuTuong(ct.can_kiem && ct.ma ? 'check_circle' : 'save')" :aria-label="nhanLuuMa" :disabled="!oMa.trim() || dangGhi"
                         @click="luuMa" />
              </UTooltip>
            </UFieldGroup>
            <UTooltip v-if="goiY.length || ct.can_kiem" text="Khoanh vùng mã (khoanh quanh số phát hành)">
              <UButton :icon="bieuTuong('crop_free')" aria-label="Khoanh vùng mã" color="neutral" variant="ghost" @click="khoanhVungMa" />
            </UTooltip>
            <CanhBaoTrung :dia-ban-id="diaBan" :ma="oMa" :bo-qua-tn="ct.id" />
          </template>
          <p v-else-if="ct" class="font-mono text-2xl">{{ ct.ma }}</p>
          <span class="ml-auto" />
          <template v-if="ct">
            <UBadge v-if="ct.thieu" :label="ct.thieu" color="warning" variant="subtle" size="sm" />
            <template v-if="chuaChuyen">
              <USeparator orientation="vertical" class="mx-1 h-5" />
              <UTooltip :text="ct.xoa_duoc === false ? CAU_KHONG_XOA : 'Hủy hồ sơ'">
                <UButton :icon="bieuTuong('delete')" aria-label="Hủy hồ sơ" color="error" variant="ghost"
                         :disabled="dangGhi || ct.xoa_duoc === false" @click="hoi = 'huy'" />
              </UTooltip>
            </template>
            <!-- 20/11/2026 (người dùng: "chỉ dùng icon"): Thu hồi chỉ còn biểu tượng như các nút khác của hàng -->
            <UTooltip v-else-if="ct.trang_thai === 'da_chuyen'"
                      :text="ct.chuyen?.don_anh ? 'Ảnh đã dọn — không thu hồi được' : ct.xoa_duoc === false ? CAU_KHONG_XOA : 'Thu hồi — đưa về Chờ chuyển'">
              <UButton :icon="bieuTuong('undo')" aria-label="Thu hồi" color="neutral" variant="ghost"
                       :disabled="dangGhi || !!ct.chuyen?.don_anh || ct.xoa_duoc === false" @click="hoi = 'thu_hoi'" />
            </UTooltip>
          </template>
          <UTooltip v-if="ct" text="Lịch sử · Hoàn tác">
            <UButton :icon="bieuTuong('lich_su')" aria-label="Lịch sử" color="neutral" variant="ghost" @click="moLichSu = true" />
          </UTooltip>
          <UTooltip text="Ghép điện thoại">
            <UButton :icon="bieuTuong('smartphone')" aria-label="Ghép điện thoại" color="neutral" variant="ghost" @click="moGhep" />
          </UTooltip>
        </div>
        <p v-if="!ct" class="m-auto text-sm text-muted">Chọn một hồ sơ để xem</p>
        <template v-else>
          <ul v-if="ct.kiem?.length" class="text-xs">
            <li v-for="k in ct.kiem" :key="k.cau" :class="k.muc === 'loi' ? 'text-error' : k.muc === 'kiem' ? 'text-warning' : 'text-muted'">{{ k.cau }}</li>
          </ul>
          <p v-if="ct.chuyen?.ly_do" class="text-xs text-error">{{ ct.chuyen.ly_do }}</p>
          <div v-if="chuaChuyen && goiY.length" class="flex flex-wrap items-center gap-1.5 text-xs">
            <span class="text-muted">Mã đọc từ bìa:</span>
            <UButton v-for="m in goiY" :key="m" :label="m" color="neutral" variant="soft" size="xs" class="font-mono" @click="chonGoiY(m)" />
          </div>

          <ChamAnh v-if="cheDo && trangXem && chuaChuyen && (cheDo === 'vung' ? urlAnh : anhChuaNan)" :key="`${cheDo}/${trangXem.id}`"
                   :src="(cheDo === 'vung' ? urlAnh : anhChuaNan)!" :kieu="cheDo" :goc-dau="trangXem.goc_hien" :dang="dangCham"
                   class="min-h-80 flex-1" @xong="xongCham" @thoi="cheDo = ''" />
          <div v-else-if="!trangCt.length" class="flex min-h-80 flex-1 items-center justify-center rounded bg-[var(--ui-bg-muted)]">
            <span class="text-sm text-muted">Hồ sơ chưa có trang nào</span>
          </div>
          <!-- 19/11/2026: khung ảnh của Rà soát OCR (ImageViewer) — nút GCN / GT, ◀ trang ▶, lăn chuột phóng quanh con trỏ, kéo di, Space vừa
               khung, M phủ kín cửa sổ, ⛶ toàn màn hình; ⟳ / R = xoay thật trên máy chủ; chuột phải = Sửa trang. 20/11/2026 hồ sơ đã chuyển /
               đã hủy: ⟳ / R / Shift + R chỉ xoay để xem như Rà soát OCR (nhớ theo hồ sơ trong phiên trình duyệt, không ghi máy chủ) -->
          <UContextMenu v-else :items="MUC_ANH" :disabled="!chuaChuyen">
            <div class="min-h-64 flex-1" :title="chuaChuyen ? 'Chuột phải để sửa trang' : undefined">
              <ImageViewer ref="khungAnh" :trang="trangAnh" :id-dong="String(ct.id)" khoa-nho="gtdd_tn_tt_anh" :chi-so="viTri" :co-van-ban="false"
                           :kieu-xoay="chuaChuyen ? 'ngoai' : 'xem'" @trang="(j: number) => viTri = j" @xoay="!dangGhi && xoay(90)" />
            </div>
          </UContextMenu>
          <!-- Dải ảnh nhỏ các trang (20/11/2026, P2): thấy cả hồ sơ một lượt, bấm để sang trang; trang có cảnh báo viền cam -->
          <div v-if="trangCt.length > 1 && !cheDo" class="tn-dai" role="group" aria-label="Các trang của hồ sơ">
            <button v-for="(t, i) in trangCt" :key="t.id" type="button" class="tn-dai__o" :class="{ chon: i === viTri, 'canh-bao': t.canh_bao.length }"
                    :title="[`${t.loai} ${t.stt}`, ...t.canh_bao].join(' — ')" :aria-current="i === viTri ? 'true' : undefined" @click="viTri = i">
              <img v-if="anh[khoaAnh(t)]" :src="anh[khoaAnh(t)]" alt="" draggable="false">
              <span>{{ t.loai }} {{ t.stt }}</span>
            </button>
          </div>
          <div class="flex flex-wrap items-center gap-2 text-sm">
            <span v-if="trangXem?.canh_bao.length" class="text-xs text-warning">{{ trangXem.canh_bao.join(', ') }}</span>
            <span class="ml-auto" />
            <template v-if="chupDuoc">
              <UTooltip text="Chụp GCN" :kbds="['F8']">
                <UButton label="Chụp GCN" :icon="bieuTuong('add_a_photo')" size="sm" :loading="dangChup" :disabled="dangChup" @click="chupTripod('GCN')" />
              </UTooltip>
              <UTooltip text="Chụp GT" :kbds="['F9']">
                <UButton label="Chụp GT" :icon="bieuTuong('add_a_photo')" color="neutral" variant="outline" size="sm" :disabled="dangChup"
                         @click="chupTripod('GT')" />
              </UTooltip>
              <UButton v-if="trangXem" label="Chụp lại" color="neutral" variant="ghost" size="sm" :disabled="dangChup"
                       title="Chụp lại trang này" @click="chupTripod('GCN', true)" />
            </template>
            <template v-if="chuaChuyen && trangXem">
              <UTooltip text="Xoay trái" :kbds="['shift', 'r']">
                <UButton :icon="bieuTuong('rotate_left')" color="neutral" variant="ghost" aria-label="Xoay trái" :disabled="dangGhi" @click="xoay(-90)" />
              </UTooltip>
              <UTooltip text="Xoay phải" :kbds="['r']">
                <UButton :icon="bieuTuong('rotate_right')" color="neutral" variant="ghost" aria-label="Xoay phải" :disabled="dangGhi" @click="xoay(90)" />
              </UTooltip>
              <UDropdownMenu :items="MUC_ANH">
                <UTooltip text="Sửa trang">
                  <UButton :icon="bieuTuong('edit')" aria-label="Sửa trang" color="neutral" variant="ghost" :disabled="dangGhi" />
                </UTooltip>
              </UDropdownMenu>
            </template>
            <UButton v-else-if="chuaChuyen" label="Thêm trang từ file…" :icon="bieuTuong('upload')" color="neutral" variant="ghost" size="sm"
                     :disabled="dangGhi" @click="chonTep('GCN')" />
            <input ref="oTep" type="file" accept="image/jpeg,image/png" class="hidden" aria-label="Chọn file ảnh trang" @change="napTep">
          </div>
        </template>
      </div>
    </div>

    <!-- Kết quả lần chuyển: hộp thoại (20/11/2026, P1 — trước là khối dưới khung ba cột, nay khung cao vừa cửa sổ nên khối đó khuất) -->
    <UModal :open="!!ketQua" title="Kết quả chuyển vào OCR" :ui="{ content: 'max-w-2xl' }" @update:open="(v: boolean) => { if (!v) ketQua = null }">
      <template #body>
        <div v-if="ketQua" class="flex flex-col gap-2 text-sm">
          <p>{{ ketQua.ket_qua.filter(k => k.ket_qua === 'da_chuyen').length }} đã chuyển,
            {{ ketQua.ket_qua.filter(k => k.ket_qua !== 'da_chuyen').length }} không chuyển.
            {{ ketQua.viec.length ? `Đã xếp ${ketQua.viec.length} việc OCR (${ketQua.viec.map(v => v.thon).join(', ')}) cho máy thợ.` : '' }}</p>
          <div class="flex max-h-[60vh] flex-col gap-1 overflow-auto">
            <div v-for="k in ketQua.ket_qua" :key="k.id" class="flex gap-3 text-xs">
              <span class="w-36 shrink-0 font-mono">{{ k.ma || '(chưa có mã)' }}</span><span class="w-28 shrink-0">{{ k.thon }}</span>
              <span class="w-40 shrink-0">{{ nhanKetQua(k.ket_qua) }}</span><span class="text-muted">{{ k.ghi_chu }}</span>
            </div>
          </div>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full justify-end"><UButton label="Xong" @click="ketQua = null" /></div>
      </template>
    </UModal>

    <UModal :open="!!hoi" :title="TIEU_DE_HOI[hoi || 'chuyen']" :ui="{ content: 'max-w-md' }" @update:open="(v: boolean) => { if (!v) hoi = '' }">
      <template #body>
        <p v-if="hoi === 'huy' && ct" class="text-sm">Hủy hồ sơ <code>{{ maHien(ct) }}</code> ({{ ct.thon }})? Hồ sơ sẽ không được chuyển / OCR.</p>
        <p v-else-if="hoi === 'xoa_trang'" class="text-sm">Xóa trang {{ nhanTrang }}? Các trang sau dồn số.</p>
        <p v-else-if="hoi === 'thu_hoi' && ct" class="text-sm">Thu hồi hồ sơ <code>{{ maHien(ct) }}</code> về Chờ chuyển? Nếu đã OCR, các dòng rà soát
          của mã này sẽ đặt Loại bỏ.</p>
        <p v-else-if="hoi === 'don_anh'" class="text-sm">Dọn ảnh trang của hồ sơ đã chuyển / hủy hơn 30 ngày? Hồ sơ đã dọn không thu hồi được nữa.</p>
        <div v-else class="flex flex-col gap-3 text-sm">
          <p>{{ khoiChuyen.cau }}</p>
          <UCheckbox v-if="ds && ds.chuyen_khi_tich > ds.chuyen_ngay" v-model="tich" label="Chuyển cả hồ sơ chưa kiểm mã" />
        </div>
      </template>
      <template #footer>
        <div class="flex w-full justify-end gap-2">
          <UButton :label="hoi === 'huy' ? 'Không hủy' : 'Hủy'" color="neutral" variant="ghost" @click="hoi = ''" />
          <UButton :label="hoi === 'chuyen' ? 'Chuyển' : 'Xác nhận'" :color="hoi === 'chuyen' || hoi === 'thu_hoi' ? 'primary' : 'error'"
                   :disabled="hoi === 'chuyen' && !khoiChuyen.duoc" @click="xacNhan" />
        </div>
      </template>
    </UModal>

    <UModal :open="!!ghep" title="Ghép điện thoại" :ui="{ content: 'max-w-sm' }" @update:open="(v: boolean) => { if (!v) ghep = null }">
      <template #body>
        <div v-if="ghep" class="flex flex-col items-center gap-3 text-sm">
          <img v-if="ghep.qr && conGiay > 0" :src="ghep.qr" alt="Mã QR ghép nối" class="size-56">
          <p v-if="conGiay > 0">Quét mã bằng camera điện thoại để chụp hồ sơ ngay trên trình duyệt. Mã dùng một lần, còn
            {{ Math.floor(conGiay / 60) }}:{{ String(conGiay % 60).padStart(2, '0') }}.</p>
          <p v-else class="text-warning">Mã đã hết hạn — tạo mã mới.</p>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full justify-end gap-2">
          <UButton v-if="ghep?.lien_ket && conGiay > 0" label="Chép liên kết" :icon="bieuTuong('content_copy')" color="neutral" variant="ghost" @click="chepLienKet" />
          <UButton label="Tạo mã mới" color="neutral" variant="outline" @click="moGhep" />
          <UButton label="Xong" @click="ghep = null" />
        </div>
      </template>
    </UModal>

    <LichSuHoSo v-model:open="moLichSu" :ho-so="ct" @da-hoan-tac="nap" />
  </div>
</template>

<style scoped>
/* Cột hồ sơ + khung chi tiết cạnh nhau, cao vừa cửa sổ (caoCot); cửa sổ hẹp hơn 860 px thì xếp trên dưới như trang Nhập đơn */
.tn-khung { display: flex; align-items: stretch; gap: 12px; min-width: 0; }
.tn-chi-tiet { display: flex; flex: 1 1 0; flex-direction: column; gap: 8px; min-width: 0; min-height: 0; overflow-y: auto; padding: 8px;
  border: 1px solid var(--gtdd-vien); border-radius: 12px; }
@media (max-width: 859px) {
  .tn-khung { flex-direction: column; height: auto !important; }
  .tn-chi-tiet { flex: none; height: 85vh; }
  /* cột hồ sơ có thêm ô Người làm + nút lọc: 300 px của CotTheoNgay không còn chỗ cho danh sách */
  .tn-khung > .dl-cot:not(.thu) { height: 60vh; }
}
.dl-mo .dl-ten { align-items: center; }
/* dải ảnh nhỏ các trang */
.tn-dai { display: flex; flex: none; gap: 6px; overflow-x: auto; padding-bottom: 2px; }
.tn-dai__o { position: relative; flex: none; width: 56px; height: 72px; overflow: hidden; border: 2px solid transparent; border-radius: 6px;
  background: var(--ui-bg-muted); }
.tn-dai__o img { width: 100%; height: 100%; object-fit: cover; }
.tn-dai__o span { position: absolute; inset: auto 0 0; padding: 1px 0; background: rgb(0 0 0 / .55); color: #fff; font-size: 12px; text-align: center; }
.tn-dai__o.canh-bao { border-color: #f59e0b; }
.tn-dai__o.chon { border-color: #0d0d0d; }
</style>
