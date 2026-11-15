<script setup lang="ts">
// Trang Tiếp nhận hồ sơ — bố cục ba cột của PR #131 (Theo ngày · hồ sơ của ngày · chi tiết), khe giữa cột kéo được (nhớ theo trình
// duyệt, nhấp đúp về mặc định). Máy chủ: ui/api/routers/tiep_nhan.py (gọi hộ máy chủ tiếp nhận qua TiepNhanBridge; hàng đợi OCR là việc
// nền ở máy chủ — Q5 có nút hủy). Tự cập nhật: hỏi trang-thai mỗi 5 giây, `vet` đổi mới nạp lại danh sách — ô mã đang gõ giữ nguyên (Q6).
// Mã, thôn, tên điện thoại là dữ liệu: chỉ hiện bằng {{ }} (04 B18).
// Sửa hồ sơ (11/11/2026): hàng nút dưới ô mã — đổi Thôn, Hoàn tất (hộ điện thoại), Mở lại để chụp (điện thoại nào đã ghép nối cũng chụp
// lại được), Xóa hồ sơ; hồ sơ đã chuyển có Thu hồi (kể cả đã OCR). Thanh đáy khung ảnh: Thay bằng file… / Thêm trang… / Xóa trang của
// trang đang xem. Xóa hồ sơ, Xóa trang, Thu hồi hỏi lại trong hộp thoại.
// Chế độ tripod (12/11/2026): điện thoại trên giá mở camera trong trang, máy tính bấm chụp. Khi `tt.tripod.san_sang`: dải "Tripod" dưới
// khung nhận (tên máy, cỡ ảnh, ô thôn + Hồ sơ mới — tạo hồ sơ không chạm điện thoại); hồ sơ đang chụp có nút Chụp <loại> (phím F8) ở
// hàng sửa và Chụp lại (trang đang xem) ở thanh đáy khung ảnh. Máy chủ chờ ảnh về rồi mới trả — nút xoay tới khi có trang mới.
// Bàn phím và phóng ảnh (12/11/2026): F9 chụp một trang GT; ← → lật trang, PageUp / PageDown sang hồ sơ trước / sau (khi không gõ, không
// có hộp thoại); ảnh trang lăn chuột để phóng quanh con trỏ, kéo để di, nhấp đúp về vừa khung (components/tiep_nhan/phong-anh.ts).
// Nơi làm (15/11/2026, GĐ6): trong app Bá Nin đã đăng nhập máy chủ trung tâm, ô Nơi làm = Máy chủ trung tâm thay cả trang bằng
// components/tiep_nhan/TiepNhanTrungTam.vue (hồ sơ điện thoại gửi qua Internet); khi đó trang không hỏi máy chủ tiếp nhận trên máy.
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { api, laCong, LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { thongBao } from '../api/thong-bao'
import { trangThai } from '../api/trang-thai'
import { useViec } from '../api/viec'
import { TRUNG_TAM, useNoiLam } from '../api/noi-lam'
import { bieuTuong } from '../bieu-tuong'
import BangChiDoc from '../components/chung/BangChiDoc.vue'
import type { Cot } from '../components/chung/bang'
import BlockedPageNotice from '../components/chung/BlockedPageNotice.vue'
import HopThongBao from '../components/chung/HopThongBao.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import { huongLat } from '../components/nhap_don/bo-cuc'
import { boMa, gieoMa, taoOMa } from '../components/tiep_nhan/o-ma'
import { diAnh, heSoLan, kieuPhong, type Phong, phongQuanh, VUA_KHUNG } from '../components/tiep_nhan/phong-anh'
import type { Diem } from '../components/tiep_nhan/cham-anh'
import ChamAnh from '../components/tiep_nhan/ChamAnh.vue'
import TiepNhanTrungTam from '../components/tiep_nhan/TiepNhanTrungTam.vue'
import ONoiLam from '../components/chung/ONoiLam.vue'
import { cauChuaNhan } from '../components/tiep_nhan/trang-thai-nhan'
import { type AnhTripod, cauDaChup, CAU_CHUA_CO_TRIPOD, nhanTripod, phimTripod, type Tripod } from '../components/tiep_nhan/tripod'

interface Dong {
  id: string; dau: string; co_ma: boolean; ma_hien: string; thon: string; ngay: string; nhan_ngay: string; gcn: number; gt: number
  gcn_la: boolean; gt_la: boolean; goi_y: string; can_kiem: boolean; trang_thai: string; mo_lai: boolean
  gio: string; thiet_bi: string                 // 12/11/2026: giờ tạo hồ sơ (hh:mm) + tên điện thoại gửi — hàng ghi giờ, lời nhắc ghi tên máy
  kiem: '' | 'loi' | 'kiem' | 'canh_bao'; kiem_cau: string[]   // 13/11/2026: kiểm lô trước khi chuyển (scripts/may_chu/kiem_lo.py)
}
interface HangDoi { id: number; trang_thai: string; dang_chay: boolean; loi: string; tien_do: { cau: string }; ket_qua: { canh_bao?: string; dang_chay?: string }
  du_lieu: { hang_doi: string[]; thon: string[] } }
interface TrangThaiTrang {
  hom_nay: string; ngay: string; nhan_ngay: string; cac_ngay: { ngay: string; nhan: string; so: number }[]
  may_chu: { trang: 'chay' | 'tat' | 'ban' | 'khac'; goi_y_ma: boolean; khac_goc: string; lech_dia_ban: string }; phien: { mo: boolean; mo_luc: string; so_thiet_bi: number; khoa_vi_sai_pin: boolean }
  ds: Dong[]; tong_ket: { ho_so: number; trang: number; can_kiem: number; dang_chup: number; cho_chuyen: number }; goi_y_tong_ket: string
  cho: number; can_kiem: number; dang_chup: number; viec_dang_chay: string; hang_doi: HangDoi | null; vet: string
  tripod: Tripod; thon_ds: string[]
  kiem: { dat: number; kiem: number; canh_bao: number; loi: number }; chuyen_ngay: number; chuyen_khi_tich: number
  don: { ngay: string; nhan: string; so: number }[]              // ngày cũ đã chuyển hết, còn ảnh — nhắc dọn (13/11/2026)
}
interface ChiTiet {
  id: string; dau: string; dau_chu: string; cau: string; da_chuyen: boolean; co_ma: boolean; ma: string; ma_goi_y: string; ung_vien: string[]
  can_kiem: boolean; rev: number | null; trang: { GCN: Trang[]; GT: Trang[] }; thon: string; thiet_bi: string; gio: string
  trang_thai: string; mo_lai: boolean; thon_ds: string[]; da_ocr: string[]
  kiem: { muc: 'loi' | 'kiem' | 'canh_bao'; cau: string }[]
  gt_chep_tu: string                            // 13/11/2026: mã hồ sơ mà điện thoại đã chép GT sang (Dùng GT của hồ sơ khác), '' khi không
}
interface Trang { id: string; stt: number; xoay: number; goc: Diem[] | null }   // goc (14/11/2026): 4 góc đã nắn, theo ảnh đang hiện
interface KetNoi { pin: string; url: string; qr: string; loi_qr: string; goi_y_ma: boolean; thiet_bi: { id: string; ten: string; ip: string; lan_cuoi: string }[] }

const khongOcr = computed(() => !!trangThai.khoiDong?.khong_ocr)      // bản không chạy OCR: chỉ chuyển, không chạy Bước 4
const NHAN_CHUYEN = computed(() => (khongOcr.value ? 'Chuyển vào thư mục quét' : 'Chuyển vào thư mục quét và OCR'))
const DAU: Record<string, { bt: string; mau: string; chu: string }> = {
  co_ma: { bt: 'check_circle', mau: 'text-green-600', chu: 'Đã có mã' },
  cho_xac_nhan: { bt: 'help', mau: 'text-orange-500', chu: 'Chờ xác nhận mã' },
  chua_co_ma: { bt: 'warning', mau: 'text-red-600', chu: 'Chưa có mã' },
  loi: { bt: 'error', mau: 'text-red-600', chu: 'Trùng mã hoặc lỗi chuyển' },
  dang_chup: { bt: 'photo_camera', mau: 'text-neutral-400', chu: 'Đang chụp trên điện thoại' },
  dang_doc: { bt: 'hourglass_top', mau: 'text-neutral-400', chu: 'Đang đọc mã' },
  cho_gcn: { bt: 'schedule', mau: 'text-neutral-400', chu: 'Chờ GCN' },
  da_chuyen: { bt: 'done_all', mau: 'text-neutral-400', chu: 'Đã chuyển vào thư mục quét' },
}

const cong = ref<LoiApi | null>(null)
const tt = ref<TrangThaiTrang | null>(null)
const ngay = ref('')
const tim = ref('')
const ketQuaTim = ref<Dong[] | null>(null)
const chon = ref<string | null>(null)
const ct = ref<ChiTiet | null>(null)
const maGo = reactive<Record<string, string>>({})               // ô mã theo hồ sơ — gieo / giữ chữ đang gõ: components/tiep_nhan/o-ma.ts
const oMa = taoOMa(maGo)
const loai = ref<'GCN' | 'GT'>('GCN')
const viTri = ref(0)
const caChuaKiem = ref(false)
const ketQuaMo = ref<{ buoc: string; ok: boolean; cau: string }[]>([])
const anHangDoi = ref('')                                      // câu cảnh báo / lỗi hàng đợi người dùng đã bấm Ẩn
const thuHoiId = ref('')                                       // điện thoại đang thu hồi (nút xoay riêng dòng đó)
const ketQuaChuyen = ref<{ ma: string; thon: string; ket_qua: string; ghi_chu: string }[] | null>(null)
const canhBaoTrung = ref('')
const moQr = ref(false)
const ketNoi = ref<KetNoi | null>(null)
const hoiDong = ref(false)

// ------------------------------------------------------------------ nơi làm (máy này / máy chủ trung tâm)
const nl = useNoiLam()
const trenTt = computed(() => nl.tt.noiLam === TRUNG_TAM)
const loiTt = ref('')
async function napDiaBanTt() {
  try {
    await nl.napDiaBan()
    loiTt.value = ''
  } catch (e) {
    loiTt.value = e instanceof LoiApi ? e.loi : 'Không đọc được địa bàn trên máy chủ trung tâm.'
  }
}
void nl.sanSang.then(() => { if (trenTt.value) void napDiaBanTt() })
function sauDoiNoiLam() {
  if (trenTt.value) void napDiaBanTt()
  else void nap()
}
async function thuLaiTt() {
  await nl.hoiLaiApp()
  await napDiaBanTt()
}

// ------------------------------------------------------------------ nạp
let lanNap = 0
async function nap() {
  await nl.sanSang
  if (trenTt.value) return                                            // máy chủ trung tâm: TiepNhanTrungTam tự đọc
  const so = ++lanNap
  try {
    const d = await api.get<TrangThaiTrang>('/api/tiep-nhan/trang-thai', ngay.value ? { ngay: ngay.value } : undefined)
    if (so !== lanNap) return                   // lượt cũ về muộn (đã sang ngày khác / đã nạp lại)
    cong.value = null
    tt.value = d
    ngay.value = d.ngay
    const ids = d.ds.map(r => r.id)
    if (!chon.value || (!tim.value && !ids.includes(chon.value))) {
      chon.value = d.ds.find(r => r.can_kiem)?.id ?? d.ds.find(r => r.gcn || r.gt)?.id ?? ids[0] ?? null
    }
    await napChiTiet()
    loiNap.value = ''
  } catch (e) {
    if (so !== lanNap) return
    if (laCong(e)) cong.value = e
    else if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') { thongBao(e.loi, 'error'); loiNap.value = e.loi }
    else if (!(e instanceof LoiApi)) loiNap.value = 'Không đọc được trang Tiếp nhận — kiểm máy chủ giao diện rồi bấm Thử lại.'
  }
}
const loiNap = ref('')                            // lỗi nạp không phải cổng (mất kết nối, 500): hiện khung + nút thử lại thay trang trắng (11/11/2026)
let lanCt = 0
async function napChiTiet() {
  const so = ++lanCt
  if (!chon.value) { ct.value = null; return }
  try {
    const d = await api.get<ChiTiet>('/api/tiep-nhan/ho-so', { id: chon.value })
    if (so !== lanCt) return
    const doiHoSo = ct.value?.id !== d.id
    ct.value = d
    gieoMa(oMa, d.id, d.co_ma ? d.ma : d.ma_goi_y, d.rev)
    if (doiHoSo) { loai.value = d.trang.GCN.length || !d.trang.GT.length ? 'GCN' : 'GT'; viTri.value = 0 }
    else if (viTri.value >= d.trang[loai.value].length) viTri.value = Math.max(0, d.trang[loai.value].length - 1)   // trang vừa bị xóa
  } catch {
    if (so === lanCt) ct.value = null
  }
}
watch(() => trangThai.lanDoiNguCanh, () => { chon.value = null; ngay.value = ''; void nap() }, { immediate: true })
useViec(() => { void nap() })

let hen: ReturnType<typeof setInterval> | undefined
let lanTu = 0
onMounted(() => {
  hen = setInterval(async () => {
    if (document.hidden || !tt.value || trenTt.value) return
    const so = ++lanTu                                                  // bộ đếm riêng: không hủy lượt nap() người dùng vừa bấm (11/11/2026)
    const napLucGoi = lanNap
    const n = ngay.value
    try {
      const d = await api.get<TrangThaiTrang>('/api/tiep-nhan/trang-thai', { ngay: n })
      if (so !== lanTu || napLucGoi !== lanNap || d.ngay !== ngay.value) return   // đã sang ngày khác / có lượt nạp mới hơn
      const doi = d.vet !== tt.value?.vet
      tt.value = d
      if (doi) await napChiTiet()
    } catch { /* lần sau thử lại */ }
  }, 5000)
})
onBeforeUnmount(() => clearInterval(hen))

let henTim: ReturnType<typeof setTimeout> | undefined
let lanTim = 0
watch(tim, v => {
  clearTimeout(henTim)
  henTim = setTimeout(async () => {
    if (!v.trim()) { ketQuaTim.value = null; return }
    const so = ++lanTim                                                 // phản hồi của chuỗi cũ về muộn không đè kết quả mới (11/11/2026)
    try {
      const ds = (await api.get<{ ds: Dong[] }>('/api/tiep-nhan/tim', { tu: v.trim() })).ds
      if (so === lanTim) ketQuaTim.value = ds
    } catch { if (so === lanTim) ketQuaTim.value = [] }
  }, 200)
})

function chonNgay(n: string, id: string | null = null) {
  ngay.value = n
  tim.value = ''
  chon.value = id
  void nap()
}
function chonHoSo(id: string) {
  chon.value = id
  return napChiTiet()
}

// ------------------------------------------------------------------ danh sách
const ds = computed(() => tt.value?.ds ?? [])
const ids = computed(() => ds.value.map(r => r.id))
const viTriChon = computed(() => (chon.value ? ids.value.indexOf(chon.value) : -1))
const dauDauTien = computed(() => ds.value.find(r => r.can_kiem)?.id)
// 12/11/2026: lời nhắc của hàng kèm tên điện thoại gửi (trước chỉ có ở đáy khung chi tiết — phải mở từng hồ sơ mới biết máy nào gửi)
const goiYHang = (r: Dong) => [r.thiet_bi ? `${r.goi_y} · Điện thoại: ${r.thiet_bi}` : r.goi_y, ...r.kiem_cau.map(c => `• ${c}`)].join('\n')
const DAU_KIEM = { loi: { bt: 'error', mau: 'text-red-600', chu: 'Lỗi — không chuyển' }, canh_bao: { bt: 'warning', mau: 'text-orange-500', chu: 'Có cảnh báo — vẫn chuyển' } } as const

// ------------------------------------------------------------------ nhận từ điện thoại
const moNhan = useHanhDong(async () => {
  const d = await api.post<{ buoc: { buoc: string; ok: boolean; cau: string }[] }>('/api/tiep-nhan/mo-nhan')
  ketQuaMo.value = d.buoc.filter(b => !b.ok)                // chỉ báo bước hỏng — chấm xanh "Đang nhận hồ sơ" là đủ (PR #131)
  await nap()
})
watch(moQr, async v => {
  hoiDong.value = false
  if (!v) return
  try { ketNoi.value = await api.get<KetNoi>('/api/tiep-nhan/ket-noi') } catch (e) { if (e instanceof LoiApi) thongBao(e.loi, 'error') }
})
const dongNhan = useHanhDong(async () => {
  const d = await api.post<{ da_thu_hoi: number }>('/api/tiep-nhan/dong-nhan')
  thongBao(`Đã đóng nhận hồ sơ, thu hồi ${d.da_thu_hoi} điện thoại`, 'success')
  moQr.value = false
  await nap()
})
const thuHoi = useHanhDong(async (id: string) => {
  thuHoiId.value = id
  await api.post('/api/tiep-nhan/thu-hoi', { id })
  ketNoi.value = await api.get<KetNoi>('/api/tiep-nhan/ket-noi')
  await nap()
})
async function chepLienKet() {
  try { await navigator.clipboard.writeText(ketNoi.value?.url ?? ''); thongBao('Đã chép liên kết', 'success') } catch { /* trình duyệt chặn */ }
}

// ------------------------------------------------------------------ chuyển
// Kiểm lô (13/11/2026, scripts/may_chu/kiem_lo.py): lỗi (✗) không chuyển; cần kiểm mã chỉ chuyển khi tích ô; cảnh báo (⚠: thiếu GT,
// số trang lạ, ảnh mờ / tối) chỉ hiện — không giữ hồ sơ lại
const soDuoc = computed(() => (tt.value ? (caChuaKiem.value ? tt.value.chuyen_khi_tich : tt.value.chuyen_ngay) : 0))
const cauKiem = computed(() => {
  const k = tt.value?.kiem
  if (!k) return ''
  return [k.dat && `${k.dat} đạt`, k.canh_bao && `${k.canh_bao} cảnh báo`, k.kiem && `${k.kiem} cần kiểm mã`, k.loi && `${k.loi} lỗi`].filter(Boolean).join(' · ')
})
const lyDoKhoa = computed(() => {
  const t = tt.value
  if (!t) return ''
  if (t.viec_dang_chay) return `Đang chạy ${t.viec_dang_chay} — chờ xong rồi chuyển.`
  if (!t.cho) return 'Chưa có hồ sơ chờ chuyển (điện thoại phải bấm Hoàn tất).'
  if (!soDuoc.value) {
    if (t.chuyen_khi_tich) return `Còn ${t.kiem.kiem} hồ sơ cần kiểm mã — sửa mã rồi Lưu mã, hoặc tích "Chuyển cả hồ sơ chưa kiểm mã".`
    return `Cả ${t.cho} hồ sơ chờ chuyển đều có lỗi (dấu ✗ ở danh sách) — sửa rồi chuyển.`
  }
  return ''
})
const cauChuyen = computed(() => {
  const t = tt.value
  if (!t) return ''
  const chup = t.dang_chup && t.cho ? ` ${t.dang_chup} hồ sơ đang chụp trên điện thoại (chưa Hoàn tất) không chuyển.` : ''
  if (lyDoKhoa.value) return lyDoKhoa.value + chup
  const duoc = soDuoc.value
  const cau = duoc < t.cho ? `Chuyển ${duoc} hồ sơ; ${t.cho - duoc} hồ sơ để lại (có lỗi, hoặc cần kiểm mã khi chưa tích ô).`
    : `Chuyển ${duoc} hồ sơ vào thư mục quét của thôn` + (khongOcr.value ? '.' : ' rồi chạy Bước 4 cho từng thôn.')
  return cau + chup
})
const chuyen = useHanhDong(async () => {
  const d = await api.post<{ ket_qua: { ma: string; thon: string; ket_qua: string; ghi_chu: string }[] }>('/api/tiep-nhan/chuyen',
    { ngay: ngay.value, ca_chua_kiem: caChuaKiem.value })
  ketQuaChuyen.value = d.ket_qua
  caChuaKiem.value = false                                    // 04 B7: không để ô tích "dính" sang lô sau
  await nap()
})
const huyHangDoi = useHanhDong(async () => { await api.post('/api/tiep-nhan/hang-doi/huy'); await nap() })
const COT_KQ: Cot[] = [{ khoa: 'ma', nhan: 'Mã' }, { khoa: 'thon', nhan: 'Thôn' }, { khoa: 'ket_qua', nhan: 'Kết quả' }, { khoa: 'ghi_chu', nhan: 'Ghi chú' }]
const soOk = computed(() => (ketQuaChuyen.value ?? []).filter(k => k.ket_qua.startsWith('✓')).length)

// ------------------------------------------------------------------ chi tiết: lưu mã → sang hồ sơ cần kiểm kế
const luuMa = useHanhDong(async () => {
  const h = ct.value
  if (!h) return
  const ma = (maGo[h.id] ?? '').trim()
  let d: { ma: string; canh_bao: string }
  try {
    d = await api.put<{ ma: string; canh_bao: string }>('/api/tiep-nhan/ma', { id: h.id, ma, rev: oMa.rev[h.id] ?? h.rev })
  } catch (e) {
    if (e instanceof LoiApi && e.ma === 'du_lieu_doi') {        // hồ sơ vừa đổi ở nơi khác: ô về giá trị mới của máy chủ, báo lỗi
      boMa(oMa, h.id)
      await napChiTiet()
    }
    throw e
  }
  boMa(oMa, h.id)
  canhBaoTrung.value = d.canh_bao ? `${ma}: ${d.canh_bao}` : ''
  thongBao(`Đã lưu mã ${ma}`, 'success')
  const vt = ids.value.indexOf(h.id)
  const rows = ds.value
  const sau = [...rows.slice(vt + 1), ...rows.slice(0, vt)].find(r => r.can_kiem && r.id !== h.id)
  await nap()
  chon.value = sau?.id ?? ids.value[Math.min(vt + 1, ids.value.length - 1)] ?? h.id
  await napChiTiet()
})
// 📂 thư mục của hồ sơ đang xem, mở trên máy chạy máy chủ: đã chuyển → thư mục trong thư mục quét của thôn; chưa → ảnh chụp ở vùng chờ
const GOI_Y_THU_MUC = 'Mở thư mục hồ sơ trong Explorer — đã chuyển: dau_vao/ho_so_quet/<thôn>/<Mã>/ (hai file PDF); chưa chuyển: thư mục ảnh chụp ở vùng chờ'
const moThuMuc = useHanhDong(async () => {
  if (!ct.value) return
  const r = await api.post<{ cau: string; da_chuyen: boolean }>('/api/tiep-nhan/mo-thu-muc', { id: ct.value.id })
  thongBao(r.cau, ct.value.da_chuyen && !r.da_chuyen ? 'warning' : 'success')
})
const trangDangXem = computed(() => ct.value?.trang[loai.value][viTri.value] ?? null)
// &x= / &g=: trang vừa xoay / vừa nắn 4 góc → địa chỉ mới, trình duyệt tải lại ảnh
const anhUrl = computed(() => (ct.value && trangDangXem.value
  ? `/api/tiep-nhan/anh?id=${encodeURIComponent(ct.value.id)}&trang=${encodeURIComponent(trangDangXem.value.id)}&x=${trangDangXem.value.xoay}`
    + `&g=${(trangDangXem.value.goc ?? []).flat().map(v => Math.round(v * 1000)).join('.')}` : ''))
function buoc(b: number): ['GCN' | 'GT', number] | null {
  const h = ct.value
  if (!h) return null
  const day: ['GCN' | 'GT', number][] = [...h.trang.GCN.map((_, i) => ['GCN', i] as ['GCN', number]), ...h.trang.GT.map((_, i) => ['GT', i] as ['GT', number])]
  const i = day.findIndex(([l, v]) => l === loai.value && v === viTri.value)
  if (i < 0) return day.length && b > 0 ? day[0]! : null
  return day[i + b] ?? null
}
const truoc = computed(() => buoc(-1))
const sau = computed(() => buoc(1))
function lat(d: ['GCN' | 'GT', number] | null) { if (d) { loai.value = d[0]; viTri.value = d[1] } }
// 12/11/2026: ← → lật trang (như hai nút mũi tên), PageUp / PageDown sang hồ sơ trước / sau (như hai nút Hồ sơ trước / sau) — kiểm ảnh
// cả lô không phải rời bàn phím. huongLat (của Nhập đơn) bỏ qua khi con trỏ ở ô nhập / ô chọn / menu hay có hộp thoại, bảng nổi đang mở.
function phimLat(e: KeyboardEvent) {
  const d = huongLat(e, !!document.querySelector('[role="dialog"], [role="alertdialog"]'))
  if (!d || e.shiftKey || !ct.value || tim.value.trim() || cheDo.value) return
  if (e.key.startsWith('Arrow')) {
    const den = d > 0 ? sau.value : truoc.value
    if (!den) return
    e.preventDefault()
    lat(den)
  } else {
    const id = viTriChon.value < 0 ? undefined : ids.value[viTriChon.value + d]
    if (!id) return
    e.preventDefault()
    void chonHoSo(id)
  }
}
onMounted(() => window.addEventListener('keydown', phimLat))
onBeforeUnmount(() => window.removeEventListener('keydown', phimLat))

// 12/11/2026: phóng ảnh trang — trước ảnh chỉ co vừa khung, chữ nhỏ trên GCN không soi được. Lăn chuột phóng quanh con trỏ, kéo để di
// khi đang phóng, nhấp đúp về vừa khung; đổi trang / đổi hồ sơ về vừa khung. Chuột phải vẫn mở menu Xóa trang (chỉ nút trái mới kéo).
const phong = ref<Phong>({ ...VUA_KHUNG })
const dangKeoAnh = ref(false)
watch(anhUrl, () => { phong.value = { ...VUA_KHUNG } })
function coAnh(el: HTMLElement) {                 // khung ảnh đang hiện + cỡ của ảnh lúc vừa khung
  const r = el.getBoundingClientRect()
  return { r, rong: r.width / phong.value.z, cao: r.height / phong.value.z }
}
function lanAnh(e: WheelEvent) {
  const el = e.currentTarget as HTMLElement
  const { r, rong, cao } = coAnh(el)
  phong.value = phongQuanh(phong.value, heSoLan(e.deltaY, e.deltaMode, e.ctrlKey, el.clientHeight), e.clientX - r.left, e.clientY - r.top, rong, cao)
}
function keoAnh(e: PointerEvent) {
  if (e.button !== 0 || phong.value.z <= 1) return
  const { rong, cao } = coAnh(e.currentTarget as HTMLElement)
  let [x, y] = [e.clientX, e.clientY]
  const di = (ev: PointerEvent) => {
    phong.value = diAnh(phong.value, ev.clientX - x, ev.clientY - y, rong, cao)
    x = ev.clientX
    y = ev.clientY
  }
  const tha = () => {
    document.removeEventListener('pointermove', di)
    document.removeEventListener('pointerup', tha)
    dangKeoAnh.value = false
  }
  e.preventDefault()
  dangKeoAnh.value = true
  document.addEventListener('pointermove', di)
  document.addEventListener('pointerup', tha)
}
const GOI_Y_ANH = 'Lăn chuột để phóng to / thu nhỏ, kéo để di ảnh, nhấp đúp về vừa khung'

// ------------------------------------------------------------------ sửa hồ sơ (11/11/2026): máy chủ quyết định được / không, trang chỉ gọi
const hoi = ref<'' | 'xoa' | 'xoa_trang' | 'thu_hoi'>('')         // hộp thoại hỏi lại đang mở
const TIEU_DE_HOI = { xoa: 'Xóa hồ sơ', xoa_trang: 'Xóa trang', thu_hoi: 'Thu hồi hồ sơ đã chuyển' } as const
const NUT_HOI = { xoa: 'Xóa hồ sơ', xoa_trang: 'Xóa trang', thu_hoi: 'Thu hồi' } as const
const dsThon = computed(() => (ct.value ? [...new Set([ct.value.thon, ...ct.value.thon_ds].filter(Boolean))] : []))
// 12/11/2026: hồ sơ ĐANG chụp chưa hề đóng nên nhãn "Mở lại để chụp" sai nghĩa — nhưng lệnh vẫn có tác dụng (KhoTam.mo_lai nhận cả
// dang_chup: bật cờ mo_lai để điện thoại KHÁC máy đã tạo hồ sơ cũng mở được — máy đang chụp hết pin / phải ghép nối lại, hồ sơ dở của ngày
// trước), nên giữ nút với nhãn nói đúng việc đó.
const NHAN_MO_LAI = 'Mở lại để chụp'
const NHAN_CHO_MAY_KHAC = 'Cho điện thoại khác chụp'
const GOI_Y_MO_LAI = 'Đưa hồ sơ về Đang chụp: điện thoại nào đã ghép nối cũng thấy hồ sơ ở đầu danh sách, chụp lại / xóa / thêm trang rồi bấm Hoàn tất'
const GOI_Y_CHO_MAY_KHAC = 'Hồ sơ đang chụp chỉ điện thoại đã tạo ra nó mở được. Bấm để điện thoại nào đã ghép nối cũng thấy hồ sơ ở đầu danh sách và chụp tiếp (máy đang chụp hết pin, phải ghép nối lại, hồ sơ dở của ngày trước)'
const moLai = useHanhDong(async () => {
  const h = ct.value
  if (!h) return
  await api.post('/api/tiep-nhan/ho-so/mo-lai', { id: h.id, rev: h.rev })
  thongBao(h.trang_thai === 'dang_chup' ? 'Điện thoại nào đã ghép nối cũng thấy hồ sơ này ở đầu danh sách và chụp tiếp được'
    : 'Đã mở lại để chụp — điện thoại đã ghép nối thấy hồ sơ này ở đầu danh sách', 'success')
  await nap()
})
const hoanTat = useHanhDong(async () => {
  const h = ct.value
  if (!h) return
  try {
    await api.post('/api/tiep-nhan/ho-so/hoan-tat', { id: h.id, rev: h.rev })
  } catch (e) {
    // Chụp bằng tripod rồi bấm Hoàn tất ngay: máy vừa ghi mã đọc được từ trang GCN đầu nên rev trang đang giữ đã cũ — nạp lại, hồ sơ
    // vẫn đang chụp thì hoàn tất với rev mới (một lần); đổi vì lý do khác thì báo như cũ.
    if (!(e instanceof LoiApi && e.ma === 'du_lieu_doi')) throw e
    await napChiTiet()
    const moi = ct.value
    if (!moi || moi.id !== h.id || moi.trang_thai !== 'dang_chup') throw e
    await api.post('/api/tiep-nhan/ho-so/hoan-tat', { id: moi.id, rev: moi.rev })
  }
  await nap()
})
const doiThon = useHanhDong(async (thon: string) => {
  const h = ct.value
  if (!h || !thon || thon === h.thon) return
  try {
    await api.put('/api/tiep-nhan/thon', { id: h.id, thon, rev: h.rev })
    thongBao(`Đã đổi thôn thành ${thon}`, 'success')
  } finally { await nap() }                                       // lỗi: ô chọn về lại thôn của máy chủ
})
const xoaHoSo = useHanhDong(async () => {
  const h = ct.value
  if (!h) return
  await api.post('/api/tiep-nhan/ho-so/xoa', { id: h.id })
  hoi.value = ''
  thongBao('Đã xóa hồ sơ khỏi danh sách (ảnh vẫn còn trong thư mục vùng chờ)', 'success')
  const vt = ids.value.indexOf(h.id)
  chon.value = ids.value[vt + 1] ?? ids.value[vt - 1] ?? null
  await nap()
})
const thuHoiHoSo = useHanhDong(async () => {
  const h = ct.value
  if (!h) return
  const d = await api.post<{ so_dong: number; phien: { phien: string }[] }>('/api/tiep-nhan/ho-so/thu-hoi', { id: h.id })
  hoi.value = ''
  thongBao(d.phien.length ? `Đã thu hồi về Chờ chuyển; kết quả OCR cũ ở phiên ${d.phien.map(p => p.phien).join(', ')} đã dời vào _cu_, ${d.so_dong} dòng rà soát đặt Loại bỏ`
    : 'Đã thu hồi hồ sơ về Chờ chuyển', 'success')
  await nap()
})
const xoaTrang = useHanhDong(async () => {
  const h = ct.value
  const t = trangDangXem.value
  if (!h || !t) return
  await api.post('/api/tiep-nhan/trang/xoa', { id: h.id, trang: t.id })
  hoi.value = ''
  await nap()
})
// Xóa hồ sơ / Xóa trang nằm ở menu chuột phải (hàng hồ sơ, ảnh trang), không còn là nút thường trực cạnh Hoàn tất và nút lật trang
// (12/11/2026 — như cột Theo ngày của Nhập đơn). Bấm chuột phải vào hàng chưa chọn: chọn hồ sơ đó trước rồi mới mở hộp hỏi lại; hồ sơ
// đã chuyển thì mục là Thu hồi.
async function hoiTuHang(id: string) {
  if (ct.value?.id !== id) await chonHoSo(id)
  if (ct.value?.id === id) hoi.value = ct.value.da_chuyen ? 'thu_hoi' : 'xoa'
}
const mucHang = (r: Dong) => [r.dau === 'da_chuyen'
  ? { label: NUT_HOI.thu_hoi, icon: bieuTuong('undo'), onSelect: () => { void hoiTuHang(r.id) } }
  : { label: NUT_HOI.xoa, icon: bieuTuong('delete'), color: 'error' as const, onSelect: () => { void hoiTuHang(r.id) } }]
// Sửa trang từ máy (13/11/2026, kế hoạch giai đoạn 2 mục 8): xoay (chỉ ghi số độ, áp lúc xem và lúc ghép PDF), chuyển GCN ↔ GT, dời
// trước / sau trong nhóm, đổi chỗ cả nhóm — ở menu chuột phải của ảnh; hai nút xoay ở thanh đáy khung ảnh.
type ViecTrang = 'xoay_trai' | 'xoay_phai' | 'doi_loai' | 'len' | 'xuong'
const suaTrang = useHanhDong(async (viec: ViecTrang) => {
  const h = ct.value
  const t = trangDangXem.value
  if (!h || !t) return
  await api.post('/api/tiep-nhan/trang/sua', { id: h.id, trang: t.id, viec, rev: h.rev })
  await nap()
  const moi = ct.value
  if (moi?.id !== h.id) return
  for (const l of ['GCN', 'GT'] as const) {                     // vẫn xem đúng trang vừa sửa (đã đổi loại / đổi chỗ)
    const i = moi.trang[l].findIndex(x => x.id === t.id)
    if (i >= 0) { loai.value = l; viTri.value = i }
  }
})
const doiNhom = useHanhDong(async () => {
  const h = ct.value
  if (!h) return
  await api.post('/api/tiep-nhan/ho-so/doi-nhom', { id: h.id, rev: h.rev })
  thongBao('Đã đổi chỗ cả nhóm GCN ↔ GT', 'success')
  loai.value = loai.value === 'GCN' ? 'GT' : 'GCN'
  await nap()
})
const MUC_ANH = computed(() => {
  const h = ct.value
  const khac = loai.value === 'GCN' ? 'GT' : 'GCN'
  const n = h?.trang[loai.value].length ?? 0
  const bia = loai.value === 'GCN' && viTri.value === 0
  return [
    [...(bia ? [{ label: NHAN_KHOANH, icon: bieuTuong('crop_free'), onSelect: () => { cheDo.value = 'vung' } }] : []),
     { label: 'Chỉnh 4 góc', icon: bieuTuong('crop'), onSelect: () => { cheDo.value = 'goc' } },
     { label: 'Lấy lại ảnh gốc', icon: bieuTuong('reset_image'), disabled: !trangDangXem.value?.goc, onSelect: () => { void nanGoc.chay(null) } }],
    [{ label: 'Xoay trái', icon: bieuTuong('rotate_left'), onSelect: () => { void suaTrang.chay('xoay_trai') } },
     { label: 'Xoay phải', icon: bieuTuong('rotate_right'), onSelect: () => { void suaTrang.chay('xoay_phai') } }],
    [{ label: `Chuyển sang ${khac}`, icon: bieuTuong('swap_horiz'), onSelect: () => { void suaTrang.chay('doi_loai') } },
     { label: 'Dời lên trước', icon: bieuTuong('keyboard_arrow_up'), disabled: viTri.value <= 0, onSelect: () => { void suaTrang.chay('len') } },
     { label: 'Dời ra sau', icon: bieuTuong('keyboard_arrow_down'), disabled: viTri.value >= n - 1, onSelect: () => { void suaTrang.chay('xuong') } },
     { label: 'Đổi chỗ cả nhóm GCN ↔ GT', icon: bieuTuong('swap_vert'), onSelect: () => { void doiNhom.chay() } }],
    [{ label: NUT_HOI.xoa_trang, icon: bieuTuong('delete'), color: 'error' as const, onSelect: () => { hoi.value = 'xoa_trang' } }],
  ]
})
// Học CamScan (14/11/2026): khoanh vùng đọc mã trên ảnh bìa (máy đọc lại chỉ trong vùng, mã điền vào ô — người kiểm vẫn bấm Xác nhận)
// và chỉnh 4 góc trang (nắn phẳng phối cảnh; ảnh gốc giữ nguyên, Lấy lại ảnh gốc bỏ nắn) — components/tiep_nhan/ChamAnh.vue.
const NHAN_KHOANH = 'Khoanh vùng mã'
const cheDo = ref<'' | 'vung' | 'goc'>('')
watch(() => `${ct.value?.id}/${trangDangXem.value?.id}/${trangDangXem.value?.xoay}`, () => { cheDo.value = '' })   // đổi trang / vừa xoay: thôi chấm
const anhChuaNan = computed(() => (anhUrl.value ? `${anhUrl.value}&nan=0` : ''))
function khoanhVungMa() {
  if (!ct.value?.trang.GCN.length) return
  loai.value = 'GCN'
  viTri.value = 0
  void nextTick(() => { cheDo.value = 'vung' })                    // sau watch đổi trang (đổi trang thì thôi chế độ chấm)
}
const docVung = useHanhDong(async (vung: [number, number, number, number]) => {
  const h = ct.value
  const t = trangDangXem.value
  if (!h || !t) return
  const d = await api.post<{ ma: string; ung_vien: string[] }>('/api/tiep-nhan/doc-vung', { id: h.id, trang: t.id, vung })
  if (!d.ma) {
    thongBao('Không đọc được mã trong vùng này — khoanh rộng hơn một chút quanh số phát hành, hoặc gõ mã theo ảnh.', 'warning')
    return
  }
  maGo[h.id] = d.ma
  cheDo.value = ''
  const khac = d.ung_vien.filter(u => u !== d.ma)
  thongBao(`Máy đọc trong vùng: ${d.ma}${khac.length ? ` (ứng viên khác: ${khac.join(', ')})` : ''} — đối chiếu ảnh rồi bấm Xác nhận.`, 'success')
})
const nanGoc = useHanhDong(async (goc: Diem[] | null) => {
  const h = ct.value
  const t = trangDangXem.value
  if (!h || !t) return
  await api.post('/api/tiep-nhan/trang/nan', { id: h.id, trang: t.id, goc, rev: h.rev })
  cheDo.value = ''
  thongBao(goc ? 'Đã nắn phẳng trang (ảnh gốc vẫn giữ — chuột phải: Lấy lại ảnh gốc)' : 'Đã lấy lại ảnh gốc của trang', 'success')
  await nap()
  const moi = ct.value
  if (moi?.id !== h.id) return
  for (const l of ['GCN', 'GT'] as const) {                     // vẫn xem đúng trang vừa nắn
    const i = moi.trang[l].findIndex(x => x.id === t.id)
    if (i >= 0) { loai.value = l; viTri.value = i }
  }
})
function xongCham(gt: [number, number, number, number] | Diem[]) {
  if (cheDo.value === 'vung') void docVung.chay(gt as [number, number, number, number])
  else void nanGoc.chay(gt as Diem[])
}

// Dọn ảnh đã chuyển (13/11/2026, mục 15): ngày cũ hơn 7 ngày mà mọi hồ sơ đã chuyển / đã hủy — ảnh dời vào thùng rác của vùng chờ (không
// xóa), sổ hồ sơ giữ nguyên, ảnh vẫn xem được; Thu hồi hồ sơ tự lấy ảnh về.
const hoiDon = ref(false)
const don = useHanhDong(async () => {
  const ds = tt.value?.don ?? []
  if (!ds.length) return
  const d = await api.post<{ so_ho_so: number; so_tep: number }>('/api/tiep-nhan/don-vung-cho', { ngay: ds.map(x => x.ngay) })
  hoiDon.value = false
  thongBao(`Đã dọn ảnh của ${d.so_ho_so} hồ sơ vào thùng rác của vùng chờ`, 'success')
  await nap()
})
function xacNhanHoi() {
  if (hoi.value === 'xoa') void xoaHoSo.chay()
  else if (hoi.value === 'xoa_trang') void xoaTrang.chay()
  else if (hoi.value === 'thu_hoi') void thuHoiHoSo.chay()
}
const dangHoi = computed(() => xoaHoSo.dang.value || xoaTrang.dang.value || thuHoiHoSo.dang.value)
// Thay trang đang xem / thêm trang vào loại đang xem bằng file ảnh từ máy tính (JPEG / PNG — máy chủ chuẩn hóa như ảnh điện thoại gửi)
const dangTep = ref('')
const napTep = useHanhDong(async (kieu: 'thay' | 'them', e: Event) => {
  const o = e.target as HTMLInputElement
  const f = o.files?.[0]
  o.value = ''
  const h = ct.value
  if (!f || !h) return
  const l = loai.value
  const form = new FormData()
  form.append('id', h.id)
  form.append('loai', l)
  if (kieu === 'thay' && trangDangXem.value) form.append('thay', trangDangXem.value.id)
  form.append('tep', f, f.name)
  dangTep.value = kieu
  try {
    await api.taiLen('/api/tiep-nhan/trang', form)
    const so = h.trang[l].length
    await nap()
    if (kieu === 'them') viTri.value = Math.min(so, (ct.value?.trang[l].length ?? 1) - 1)        // sang trang vừa thêm
    thongBao(kieu === 'thay' ? `Đã thay trang ${l} bằng file ${f.name}` : `Đã thêm trang ${l} từ file ${f.name}`, 'success', 3)
  } finally { dangTep.value = '' }
})

// ------------------------------------------------------------------ chế độ tripod (12/11/2026): bấm chụp từ máy tính
const KHOA_THON_MOI = 'gtdd_tn_thon_moi'
const thonMoi = ref('')
try { thonMoi.value = localStorage.getItem(KHOA_THON_MOI) ?? '' } catch { /* không có localStorage */ }
const tripod = computed(() => (tt.value?.tripod.san_sang ? tt.value.tripod : null))
const chupDuoc = computed(() => !!tripod.value && ct.value?.trang_thai === 'dang_chup' && !tim.value.trim())
const dangChupLai = ref(false)
const chupTripod = useHanhDong(async (lai: boolean) => {
  const h = ct.value
  if (!h) return
  const l = loai.value
  const thay = lai ? trangDangXem.value?.id ?? '' : ''
  dangChupLai.value = lai
  try {
    const d = await api.post<{ trang: { id: string; stt: number }; anh: AnhTripod }>('/api/tiep-nhan/tripod/chup', { id: h.id, loai: l, thay })
    await nap()
    if (ct.value?.id === h.id) {                                  // sang đúng trang vừa chụp
      loai.value = l
      viTri.value = Math.max(0, ct.value.trang[l].findIndex(t => t.id === d.trang.id))
    }
    if (d.anh.canh_bao) thongBao(d.anh.canh_bao, 'warning', 10)
    else thongBao(cauDaChup(`${lai ? 'lại ' : ''}${l} trang ${d.trang.stt}`, d.anh), 'success', 3)
  } finally { dangChupLai.value = false }
})
const hoSoMoi = useHanhDong(async () => {
  if (!thonMoi.value) return
  const d = await api.post<{ id: string; ngay: string }>('/api/tiep-nhan/ho-so/moi', { thon: thonMoi.value })
  try { localStorage.setItem(KHOA_THON_MOI, thonMoi.value) } catch { /* bỏ qua */ }
  tim.value = ''
  ngay.value = d.ngay
  chon.value = d.id
  await nap()
  loai.value = 'GCN'
  viTri.value = 0
})
watch(() => tt.value?.thon_ds, ds => { if (ds && thonMoi.value && !ds.includes(thonMoi.value)) thonMoi.value = '' })   // thôn nhớ của địa bàn khác
// F8 = Chụp vào loại đang chọn của hồ sơ đang xem (ăn cả khi con trỏ đang ở ô mã). Không chụp được thì nói vì sao thay vì im lặng.
// 12/11/2026: F9 = chụp một trang GT — tự sang tab GT rồi chụp, khỏi phải bấm chuột đổi tab giữa GCN và giấy tờ kèm. Đang chờ ảnh của
// lượt trước thì bỏ qua (không đổi tab giữa chừng).
function phimChup(e: KeyboardEvent) {
  const p = phimTripod(e, !!document.querySelector('[role="dialog"], [role="alertdialog"]'))
  if (!p) return
  e.preventDefault()
  if (!tripod.value) thongBao(CAU_CHUA_CO_TRIPOD, 'warning')
  else if (!chupDuoc.value) thongBao(`Chọn một hồ sơ đang chụp (hoặc bấm Hồ sơ mới) rồi bấm ${p} để chụp.`, 'warning')
  else if (!chupTripod.dang.value) {
    if (p === 'F9' && loai.value !== 'GT') { loai.value = 'GT'; viTri.value = 0 }
    void chupTripod.chay(false)
  }
}
onMounted(() => window.addEventListener('keydown', phimChup))
onBeforeUnmount(() => window.removeEventListener('keydown', phimChup))

// ------------------------------------------------------------------ kéo dãn cột (nhớ theo trình duyệt; nhấp đúp về mặc định)
const KHOA_COT = ['gtdd_tn_ngay', 'gtdd_tn_giua']
const rong = reactive<[number | null, number | null]>([null, null])
try { KHOA_COT.forEach((k, i) => { const p = parseFloat(localStorage.getItem(k) ?? ''); if (p > 0) rong[i] = p }) } catch { /* không có localStorage */ }
const khung = ref<HTMLElement | null>(null)
const cot = computed(() => `${rong[0] ? `${rong[0]}px` : 'minmax(150px, 16%)'} 8px ${rong[1] ? `${rong[1]}px` : 'minmax(280px, 34%)'} 8px minmax(0, 1fr)`)
function keo(i: 0 | 1, e: PointerEvent) {
  const goc = khung.value?.children[i * 2] as HTMLElement | undefined
  if (!goc) return
  const trai = goc.getBoundingClientRect().left
  const di = (ev: PointerEvent) => { rong[i] = Math.max(120, Math.round(ev.clientX - trai - 4)) }
  const tha = () => {
    document.removeEventListener('pointermove', di)
    document.removeEventListener('pointerup', tha)
    try { if (rong[i]) localStorage.setItem(KHOA_COT[i]!, String(rong[i])) } catch { /* bỏ qua */ }
  }
  e.preventDefault()
  document.addEventListener('pointermove', di)
  document.addEventListener('pointerup', tha)
}
function veMacDinh(i: 0 | 1) { rong[i] = null; try { localStorage.removeItem(KHOA_COT[i]!) } catch { /* bỏ qua */ } }
</script>

<template>
  <div class="flex flex-col gap-4">
    <ONoiLam :nl="nl" :co-loi="!!loiTt" @doi="sauDoiNoiLam" @thu-lai="thuLaiTt" />
    <template v-if="trenTt">
      <HopThongBao v-if="loiTt" muc="error" :cau="loiTt" />
      <TiepNhanTrungTam v-else-if="nl.tt.diaBanId != null" :nl="nl" @loi="(c: string) => loiTt = c" />
      <KhungCho v-else kieu="chia" cau="Đang đọc địa bàn trên máy chủ trung tâm…" />
    </template>
    <BlockedPageNotice v-else-if="cong" :loi="cong" />
    <template v-else-if="!tt && loiNap">
      <HopThongBao muc="error" :cau="loiNap" />
      <div><UButton label="↻ Thử lại" color="neutral" variant="outline" size="sm" @click="nap()" /></div>
    </template>
    <template v-else-if="tt">
      <!-- thông báo của lượt bấm vừa rồi -->
      <template v-if="ketQuaMo.length">
        <HopThongBao v-for="b in ketQuaMo" :key="b.buoc" muc="error" :cau="''">{{ b.buoc }}: {{ b.cau }}</HopThongBao>
        <div><UButton label="Ẩn lỗi" color="neutral" variant="outline" size="xs" @click="ketQuaMo = []" /></div>
      </template>
      <HopThongBao v-if="tt.may_chu.khac_goc" muc="error" :cau="''">{{ tt.may_chu.khac_goc }}</HopThongBao>
      <HopThongBao v-if="tt.may_chu.lech_dia_ban" muc="warning" :cau="''">Máy chủ tiếp nhận đang nhận cho địa bàn {{ tt.may_chu.lech_dia_ban }} — khác địa bàn đang chọn; điện thoại đang chụp dở sẽ không gửi được. Đóng nhận hồ sơ rồi mở lại.</HopThongBao>
      <div v-if="ketQuaChuyen" class="flex flex-col gap-2">
        <p><strong>Kết quả chuyển:</strong> {{ soOk }} đã chuyển<template v-if="ketQuaChuyen.length > soOk">, {{ ketQuaChuyen.length - soOk }} không chuyển (xem Ghi chú)</template></p>
        <BangChiDoc :cot="COT_KQ" :dong="ketQuaChuyen" ten-csv="ket_qua_chuyen" />
        <div><UButton label="Ẩn kết quả" color="neutral" variant="outline" size="sm" @click="ketQuaChuyen = null" /></div>
      </div>
      <template v-if="tt.hang_doi">
        <template v-if="tt.hang_doi.ket_qua.canh_bao">
          <template v-if="anHangDoi !== tt.hang_doi.ket_qua.canh_bao">
            <HopThongBao muc="warning" :cau="''">{{ tt.hang_doi.ket_qua.canh_bao }}</HopThongBao>
            <div><UButton label="Ẩn" color="neutral" variant="outline" size="xs" @click="anHangDoi = tt.hang_doi.ket_qua.canh_bao" /></div>
          </template>
        </template>
        <template v-else-if="tt.hang_doi.trang_thai === 'loi'">
          <template v-if="anHangDoi !== tt.hang_doi.loi">
            <HopThongBao muc="error" :cau="''">Hàng đợi OCR dừng: {{ tt.hang_doi.loi }}</HopThongBao>
            <div><UButton label="Ẩn" color="neutral" variant="outline" size="xs" @click="anHangDoi = tt.hang_doi.loi" /></div>
          </template>
        </template>
        <div v-else-if="tt.hang_doi.dang_chay" class="flex flex-wrap items-center gap-3 rounded-xl bg-[var(--gtdd-nen-phu)] px-4 py-2 text-sm">
          <span>{{ tt.hang_doi.tien_do.cau || 'Đang xếp hàng OCR…' }} Xem chi tiết ở trang Chạy bước OCR.</span>
          <UButton label="Hủy hàng đợi" color="neutral" variant="outline" size="xs" :loading="huyHangDoi.dang.value"
                   title="Không chạy thêm thôn nào; Bước 4 đang chạy (nếu có) vẫn chạy — dừng bằng ⏹ Dừng" @click="huyHangDoi.chay()" />
        </div>
      </template>

      <!-- ba cột -->
      <div ref="khung" class="tn-ba-cot" :style="{ gridTemplateColumns: cot }">
        <!-- ===== Theo ngày (khung viền như hai cột bên — port PR #158, 11/11/2026) -->
        <div class="tn-the tn-cot-ngay gap-2">
          <UInput v-model="tim" :icon="bieuTuong('search')" placeholder="Tìm theo mã" aria-label="Tìm theo mã hồ sơ"
                  title="Tìm hồ sơ theo mã trên mọi ngày" class="w-full" />
          <p class="tn-muc">Theo ngày</p>
          <div class="tn-ngay-ds">
            <button v-for="n in tt.cac_ngay" :key="n.ngay" type="button" class="tn-ngay" :class="{ chon: !tim && n.ngay === tt.ngay }"
                    @click="chonNgay(n.ngay)">
              <UIcon :name="bieuTuong('calendar_month')" /><strong>{{ n.nhan }}</strong><em>{{ n.so }}</em>
            </button>
          </div>
          <div v-if="tt.don.length" class="tn-don">
            <p>{{ tt.don.length }} ngày cũ đã chuyển hết ({{ tt.don.reduce((s, d) => s + d.so, 0) }} hồ sơ) vẫn giữ ảnh chụp.</p>
            <UButton v-if="!hoiDon" label="Dọn ảnh đã chuyển" :icon="bieuTuong('cleaning_services')" color="neutral" variant="outline" size="xs"
                     :title="`Ngày ${tt.don.map(d => d.nhan).join(', ')}: dời ảnh vào thùng rác của vùng chờ (không xóa). Sổ hồ sơ giữ nguyên, ảnh vẫn xem được; Thu hồi tự lấy ảnh về.`"
                     @click="hoiDon = true" />
            <div v-else class="flex gap-1">
              <UButton label="Thôi" color="neutral" variant="outline" size="xs" @click="hoiDon = false" />
              <UButton label="Dọn" color="primary" size="xs" :loading="don.dang.value" @click="don.chay()" />
            </div>
          </div>
        </div>
        <div class="tn-khe" title="Kéo để đổi độ rộng; nhấp đúp về mặc định" @pointerdown="keo(0, $event)" @dblclick="veMacDinh(0)" />

        <!-- ===== hồ sơ của ngày -->
        <div class="tn-the">
          <div class="tn-nhan">
            <template v-if="tt.phien.mo">
              <p class="tn-tt"><span class="tn-dot" />Đang nhận hồ sơ <small>từ {{ tt.phien.mo_luc }} · {{ tt.phien.so_thiet_bi }} điện thoại</small></p>
              <UPopover v-model:open="moQr">
                <UTooltip text="Mã QR và PIN ghép nối điện thoại">
                  <UChip :text="tt.phien.so_thiet_bi || undefined" :show="!!tt.phien.so_thiet_bi" color="success" size="lg">
                    <UButton :icon="bieuTuong('qr_code_2')" color="primary" aria-label="Mã QR và PIN ghép nối điện thoại" />
                  </UChip>
                </UTooltip>
                <template #content>
                  <div class="flex w-[328px] flex-col items-center gap-2 p-4">
                    <template v-if="ketNoi">
                      <img v-if="ketNoi.qr" :src="ketNoi.qr" alt="Mã QR ghép nối" class="tn-qr">
                      <p v-else class="text-xs text-[var(--gtdd-chu-phu)]">{{ ketNoi.loi_qr }}</p>
                      <div class="flex w-full items-center gap-1">
                        <code class="tn-lien-ket">{{ ketNoi.url }}</code>
                        <UButton :icon="bieuTuong('content_copy')" color="neutral" variant="ghost" size="xs" aria-label="Chép liên kết" @click="chepLienKet" />
                      </div>
                      <p class="text-xs font-medium text-[var(--gtdd-chu-phu)]">PIN dùng chung cho mọi điện thoại</p>
                      <p class="tn-pin"><span v-for="(c, i) in ketNoi.pin" :key="i">{{ c }}</span></p>
                      <p class="text-xs leading-relaxed text-[var(--gtdd-chu-phu)]">Điện thoại cùng Wi-Fi với máy này: mở Camera, quét mã, bấm liên kết hiện ra (PIN điền sẵn), đặt tên rồi bấm <b>Ghép nối</b>. Mỗi máy ghép một lần, giữ 12 giờ.</p>
                      <p v-if="!ketNoi.goi_y_ma" class="text-xs text-[var(--gtdd-chu-phu)]">Máy chủ không đọc mã tự động (RapidOCR tắt hoặc chưa cài) — mã hồ sơ sẽ là CHUARO_… chờ sửa ở khung chi tiết.</p>
                      <div class="flex w-full flex-col gap-1 border-t border-[var(--gtdd-vien)] pt-3">
                        <div v-for="t in ketNoi.thiet_bi" :key="t.id" class="flex items-center gap-2 text-sm">
                          <UIcon :name="bieuTuong('smartphone')" class="text-neutral-400" />
                          <span class="flex min-w-0 flex-1 flex-col">{{ t.ten }}<small class="text-xs text-[var(--gtdd-chu-phu)]">{{ t.ip }} · dùng lần cuối {{ t.lan_cuoi }}</small></span>
                          <UButton label="Thu hồi" color="neutral" variant="ghost" size="xs" title="Điện thoại này phải ghép nối lại bằng PIN"
                                   :loading="thuHoi.dang.value && thuHoiId === t.id" :disabled="thuHoi.dang.value" @click="thuHoi.chay(t.id)" />
                        </div>
                        <div v-if="!hoiDong" class="flex justify-end pt-2">
                          <UButton label="Đóng nhận hồ sơ" :icon="bieuTuong('stop_circle')" color="neutral" variant="outline" size="sm"
                                   title="Thu hồi mọi điện thoại và hủy PIN dùng chung. Hồ sơ đã nhận vẫn còn." @click="hoiDong = true" />
                        </div>
                        <template v-else>
                          <p class="text-xs text-[var(--gtdd-chu-phu)]">Đóng sẽ thu hồi mọi điện thoại đang ghép nối và hủy PIN dùng chung; hồ sơ đã nhận vẫn còn. Điện thoại muốn chụp tiếp phải ghép nối lại sau khi mở.</p>
                          <div class="flex justify-end gap-2">
                            <UButton label="Hủy" color="neutral" variant="outline" size="sm" @click="hoiDong = false" />
                            <UButton label="Xác nhận đóng" color="primary" size="sm" :loading="dongNhan.dang.value" @click="dongNhan.chay()" />
                          </div>
                        </template>
                      </div>
                    </template>
                  </div>
                </template>
              </UPopover>
            </template>
            <template v-else>
              <p class="tn-tt"><span class="tn-dot tat" />Nhận từ điện thoại <small>{{ cauChuaNhan(tt.may_chu.trang, tt.phien.khoa_vi_sai_pin) }}</small></p>
              <UTooltip text="Tự mở cổng trên tường lửa Windows (lần đầu Windows hỏi quyền quản trị — bấm Yes), khởi động máy chủ và tạo PIN dùng chung cho điện thoại. Hồ sơ đã nhận vẫn xem và chuyển được khi chưa mở.">
                <UButton label="Mở nhận hồ sơ" :icon="bieuTuong('qr_code_2')" color="primary" :loading="moNhan.dang.value" @click="moNhan.chay()" />
              </UTooltip>
            </template>
          </div>

          <!-- chế độ tripod: điện thoại trên giá đang chờ lệnh chụp -->
          <div v-if="tripod" class="tn-tripod">
            <UIcon :name="bieuTuong('photo_camera')" class="shrink-0 text-green-600" />
            <span class="tn-tripod-ten" :title="`Điện thoại ở chế độ tripod: ${nhanTripod(tripod)}. Bấm Chụp (F8) ở khung chi tiết — điện thoại tự chụp và gửi vào hồ sơ đang xem.`">Tripod: {{ nhanTripod(tripod) }}</span>
            <span class="flex-1" />
            <USelect v-model="thonMoi" :items="tt.thon_ds" placeholder="Thôn" size="xs" class="w-32" aria-label="Thôn của hồ sơ mới" />
            <UButton label="Hồ sơ mới" :icon="bieuTuong('note_add')" color="neutral" variant="outline" size="xs" :disabled="!thonMoi"
                     :loading="hoSoMoi.dang.value" title="Tạo hồ sơ mới ở thôn đã chọn (Đang chụp) rồi bấm Chụp — không phải chạm vào điện thoại"
                     @click="hoSoMoi.chay()" />
          </div>

          <!-- danh sách -->
          <div class="tn-ds">
            <template v-if="tim.trim()">
              <UEmpty v-if="ketQuaTim && !ketQuaTim.length" :icon="bieuTuong('search_off')" variant="naked" size="sm"
                      :title="`Không có hồ sơ nào có mã chứa “${tim.trim()}”`" description="Tìm trên mọi ngày — thử ít ký tự hơn." />
              <button v-for="r in ketQuaTim ?? []" :key="r.id" type="button" class="tn-hang" :title="goiYHang(r)" @click="chonNgay(r.ngay, r.id)">
                <UIcon :name="bieuTuong(DAU[r.dau]!.bt)" :class="DAU[r.dau]!.mau" />
                <code v-if="r.co_ma">{{ r.ma_hien }}</code><strong v-else>{{ r.ma_hien }}</strong>
                <span class="phu">{{ [r.nhan_ngay, r.thon].filter(Boolean).join(' · ') }}</span><span v-if="r.gio" class="gio">· {{ r.gio }}</span>
                <em :class="{ la: r.gcn_la }">GCN {{ r.gcn || '–' }}</em><em :class="{ la: r.gt_la }">GT {{ r.gt || '–' }}</em>
              </button>
            </template>
            <UEmpty v-else-if="!ds.length" :icon="bieuTuong('inbox')" variant="naked" size="sm"
                    :title="tt.ngay !== tt.hom_nay ? 'Chưa có hồ sơ nào trong ngày này' : 'Chưa có hồ sơ nào hôm nay'"
                    :description="tt.ngay !== tt.hom_nay ? undefined
                      : tt.phien.mo ? 'Bấm nút mã QR ở góc trên để điện thoại quét và ghép nối, rồi chọn thôn, chụp GCN, GT và bấm Hoàn tất.'
                        : 'Bấm Mở nhận hồ sơ, điện thoại quét QR để ghép nối, chọn thôn, chụp GCN rồi GT, bấm Hoàn tất.'" />
            <UContextMenu v-for="r in tim.trim() ? [] : ds" :key="r.id" :items="mucHang(r)">
            <button type="button" class="tn-hang" :class="{ chon: r.id === chon }"
                    :title="`${goiYHang(r)} — bấm chuột phải để ${r.dau === 'da_chuyen' ? 'thu hồi' : 'xóa hồ sơ'}`" @click="chonHoSo(r.id)">
              <UIcon :name="bieuTuong(DAU[r.dau]!.bt)" :class="DAU[r.dau]!.mau" />
              <code v-if="r.co_ma">{{ r.ma_hien }}</code><strong v-else>{{ r.ma_hien }}</strong>
              <span class="phu">{{ r.thon }}</span><span v-if="r.gio" class="gio">· {{ r.gio }}</span>
              <span v-if="r.mo_lai" class="tn-nhan-nho" title="Máy tính đã mở lại hồ sơ này để chụp lại trên điện thoại">chụp lại</span>
              <UIcon v-if="r.kiem === 'loi' || r.kiem === 'canh_bao'" :name="bieuTuong(DAU_KIEM[r.kiem].bt)" :class="DAU_KIEM[r.kiem].mau"
                     class="shrink-0" :aria-label="DAU_KIEM[r.kiem].chu" />
              <em :class="{ la: r.gcn_la }">GCN {{ r.gcn || '–' }}</em><em :class="{ la: r.gt_la }">GT {{ r.gt || '–' }}</em>
            </button>
            </UContextMenu>
          </div>
          <div v-if="tim.trim()" class="tn-day">Tìm “{{ tim.trim() }}”: {{ (ketQuaTim ?? []).length }} hồ sơ trên mọi ngày</div>
          <div v-else-if="ds.length" class="tn-day">
            <span class="flex-1" :title="tt.goi_y_tong_ket">{{ tt.tong_ket.ho_so }} hồ sơ, {{ tt.tong_ket.trang }} trang</span>
            <span v-if="tt.tong_ket.dang_chup" class="text-neutral-400"><UIcon :name="bieuTuong('photo_camera')" /> Đang chụp: {{ tt.tong_ket.dang_chup }}</span>
            <UButton v-if="tt.tong_ket.can_kiem" color="warning" variant="ghost" size="xs" :icon="bieuTuong('error')" title="Mở hồ sơ cần kiểm mã đầu tiên"
                     :label="`Cần kiểm mã: ${tt.tong_ket.can_kiem}`" @click="dauDauTien && chonHoSo(dauDauTien)" />
            <span v-else-if="!tt.tong_ket.dang_chup" class="text-green-600"><UIcon :name="bieuTuong('check_circle')" /> Đã có đủ mã</span>
          </div>
          <div v-if="!tim.trim() && (tt.cho || tt.dang_chup)" class="tn-hanh-dong">
            <p v-if="tt.cho" class="text-xs text-[var(--gtdd-chu-phu)]" title="Kiểm hồ sơ chờ chuyển: ✗ lỗi — không chuyển; cần kiểm mã — chỉ chuyển khi tích ô dưới; ⚠ cảnh báo — vẫn chuyển, nên xem lại. Rê chuột lên hàng để xem lý do.">Kiểm: {{ cauKiem }}</p>
            <UCheckbox v-if="tt.chuyen_khi_tich > tt.chuyen_ngay" v-model="caChuaKiem" label="Chuyển cả hồ sơ chưa kiểm mã"
                       title="Hồ sơ mã CHUARO_… hoặc máy đọc chưa chắc vẫn chuyển và được OCR ngay dưới mã đó — sau này đổi tên thư mục trong ho_so_quet rồi Ép chạy lại Bước 4. Hồ sơ lỗi (✗) không bao giờ chuyển." />
            <UButton :label="NHAN_CHUYEN" :icon="bieuTuong('drive_file_move')" color="primary" block :disabled="!!lyDoKhoa" :loading="chuyen.dang.value"
                     @click="chuyen.chay()" />
            <p class="text-xs leading-snug text-[var(--gtdd-chu-phu)]">{{ cauChuyen }}</p>
          </div>
        </div>
        <div class="tn-khe" title="Kéo để đổi độ rộng; nhấp đúp về mặc định" @pointerdown="keo(1, $event)" @dblclick="veMacDinh(1)" />

        <!-- ===== chi tiết -->
        <div class="tn-the">
          <UEmpty v-if="!ct || tim.trim()" :icon="bieuTuong('description')" variant="naked" class="flex-1" title="Chọn một hồ sơ để xem"
                  description="Bấm một hồ sơ ở danh sách bên cạnh để xem ảnh và kiểm mã." />
          <template v-else>
            <div class="tn-thanh-ma">
              <p class="text-sm text-[#5d5d5d]">{{ ct.cau }}</p>
              <ul v-if="ct.kiem.length" class="tn-kiem">
                <li v-for="(k, i) in ct.kiem" :key="i" :class="k.muc"><UIcon :name="bieuTuong(k.muc === 'loi' ? 'error' : 'warning')" />{{ k.cau }}</li>
              </ul>
              <div v-if="ct.da_chuyen" class="flex items-center gap-2">
                <UIcon :name="bieuTuong(DAU[ct.dau]!.bt)" :class="DAU[ct.dau]!.mau" class="size-6" /><span class="tn-ma">{{ ct.ma }}</span>
              </div>
              <p v-if="ct.da_chuyen" class="text-xs text-[var(--gtdd-chu-phu)]">Muốn sửa mã, thôn, ảnh hoặc xóa hồ sơ đã chuyển: bấm <b>Thu hồi</b> — hồ sơ về Chờ chuyển, sửa xong thì chuyển lại.</p>
              <template v-else>
                <form class="flex items-center gap-2" @submit.prevent="luuMa.chay()">
                  <UIcon :name="bieuTuong(DAU[ct.dau]!.bt)" :class="DAU[ct.dau]!.mau" class="size-6 shrink-0" />
                  <UInput v-model="maGo[ct.id]" placeholder="Mã hồ sơ, ví dụ AA 00305474" aria-label="Mã hồ sơ" class="tn-o-ma flex-1" />
                  <UButton type="submit" :label="ct.can_kiem && (ct.co_ma ? ct.ma : ct.ma_goi_y) ? 'Xác nhận' : 'Lưu mã'" color="primary" :loading="luuMa.dang.value"
                           title="Số phát hành GCN in ở góc bìa (2 chữ cái + 6 hoặc 8 chữ số). Enter để lưu và sang hồ sơ cần kiểm kế tiếp." />
                </form>
                <p class="flex flex-wrap items-center gap-x-2 text-xs text-[var(--gtdd-chu-phu)]">
                  <span>Máy đọc: {{ ct.ma_goi_y || '(không đọc được)' }}<template v-if="ct.ung_vien.length"> · ứng viên khác: {{ ct.ung_vien.join(', ') }}</template></span>
                  <UButton v-if="ct.trang.GCN.length" :label="NHAN_KHOANH" :icon="bieuTuong('crop_free')" color="neutral" variant="link" size="xs" class="p-0"
                           :disabled="cheDo === 'vung'" title="Máy đọc sai hoặc không ra mã: khoanh quanh số phát hành trên ảnh bìa GCN, máy đọc lại chỉ trong vùng đó và điền vào ô mã — kiểm rồi bấm Xác nhận"
                           @click="khoanhVungMa" />
                </p>
                <HopThongBao v-if="canhBaoTrung" muc="warning" :cau="''">{{ canhBaoTrung }}</HopThongBao>
              </template>
            </div>
            <div class="tn-sua">
              <template v-if="ct.da_chuyen">
                <UButton label="Thu hồi" :icon="bieuTuong('undo')" color="neutral" variant="outline" size="xs"
                         title="Đưa hồ sơ đã chuyển về Chờ chuyển để sửa, xóa hoặc chụp lại: thư mục trong thư mục quét dời về vùng chờ; đã OCR thì kết quả cũ dời vào _cu_ và dòng rà soát đặt Loại bỏ (không xóa gì)"
                         @click="hoi = 'thu_hoi'" />
                <span v-if="ct.da_ocr.length" class="text-xs text-[var(--gtdd-chu-phu)]">Đã OCR ở phiên {{ ct.da_ocr.join(', ') }}</span>
              </template>
              <template v-else>
                <UButton v-if="chupDuoc" :label="`Chụp ${loai}`" :icon="bieuTuong('photo_camera')" color="primary" size="xs"
                         :loading="chupTripod.dang.value && !dangChupLai" :disabled="chupTripod.dang.value"
                         :title="`Điện thoại tripod chụp một trang ${loai} vào hồ sơ này (phím F8${loai === 'GT' ? ' hoặc F9' : '; F9 chụp một trang GT'})`"
                         @click="chupTripod.chay(false)" />
                <label class="flex items-center gap-1.5 text-xs text-[var(--gtdd-chu-phu)]">Thôn
                  <USelect :model-value="ct.thon" :items="dsThon" size="xs" class="w-36" aria-label="Thôn của hồ sơ" :disabled="doiThon.dang.value"
                           @update:model-value="v => doiThon.chay(String(v))" />
                </label>
                <UButton v-if="ct.trang_thai === 'dang_chup'" label="Hoàn tất" :icon="bieuTuong('task_alt')" color="neutral" variant="outline" size="xs"
                         :disabled="!ct.trang.GCN.length" :loading="hoanTat.dang.value"
                         title="Hoàn tất hộ điện thoại: hồ sơ sang Chờ chuyển (cần ít nhất một trang GCN)" @click="hoanTat.chay()" />
                <UButton v-if="!ct.mo_lai" :label="ct.trang_thai === 'dang_chup' ? NHAN_CHO_MAY_KHAC : NHAN_MO_LAI" :icon="bieuTuong('add_a_photo')"
                         color="neutral" variant="outline" size="xs" :loading="moLai.dang.value"
                         :title="ct.trang_thai === 'dang_chup' ? GOI_Y_CHO_MAY_KHAC : GOI_Y_MO_LAI" @click="moLai.chay()" />
              </template>
            </div>
            <div class="flex items-center gap-2 px-4 py-2.5">
              <UFieldGroup>
                <UButton v-for="l in (['GCN', 'GT'] as const)" :key="l" :label="`${l} (${ct.trang[l].length})`" color="neutral" size="sm"
                         :variant="loai === l ? 'solid' : 'outline'" @click="loai = l; viTri = 0" />
              </UFieldGroup>
              <span v-if="ct.gt_chep_tu" class="text-xs text-[var(--gtdd-chu-phu)]">GT chép từ hồ sơ {{ ct.gt_chep_tu }}</span>
              <span class="flex-1" />
              <UButton :icon="bieuTuong('folder_open')" color="neutral" variant="ghost" size="sm" aria-label="Mở thư mục hồ sơ" :title="GOI_Y_THU_MUC"
                       :loading="moThuMuc.dang.value" @click="moThuMuc.chay()" />
              <UButton :icon="bieuTuong('keyboard_arrow_up')" color="neutral" variant="ghost" size="sm" aria-label="Hồ sơ trước" title="Hồ sơ trước (phím PageUp)"
                       :disabled="viTriChon <= 0" @click="chonHoSo(ids[viTriChon - 1]!)" />
              <UButton :icon="bieuTuong('keyboard_arrow_down')" color="neutral" variant="ghost" size="sm" aria-label="Hồ sơ sau" title="Hồ sơ sau (phím PageDown)"
                       :disabled="viTriChon < 0 || viTriChon >= ids.length - 1" @click="chonHoSo(ids[viTriChon + 1]!)" />
            </div>
            <ChamAnh v-if="cheDo && trangDangXem && !ct.da_chuyen" :key="`${cheDo}/${trangDangXem.id}`" :src="cheDo === 'goc' ? anhChuaNan : anhUrl"
                     :kieu="cheDo === 'goc' ? 'goc' : 'vung'" :goc-dau="trangDangXem.goc" :dang="docVung.dang.value || nanGoc.dang.value"
                     @xong="xongCham" @thoi="cheDo = ''" />
            <div v-else class="tn-anh" :class="{ phong: phong.z > 1, keo: dangKeoAnh }">
              <UEmpty v-if="!ct.trang[loai].length" :icon="bieuTuong('photo_camera')" variant="naked" size="sm" :title="`Chưa có ${loai}`"
                      :description="!(ct.trang.GCN.length || ct.trang.GT.length) ? 'Điện thoại chưa gửi trang nào.' : undefined" />
              <UContextMenu v-else :items="MUC_ANH" :disabled="ct.da_chuyen">
                <img :src="anhUrl" :alt="`${loai} trang ${viTri + 1}`" draggable="false" :style="{ transform: kieuPhong(phong) }"
                     :title="ct.da_chuyen ? GOI_Y_ANH : `${GOI_Y_ANH} — bấm chuột phải để khoanh vùng mã, chỉnh 4 góc, xoay, đổi GCN ↔ GT, dời hoặc xóa trang này`"
                     @wheel.prevent="lanAnh" @pointerdown="keoAnh" @dblclick="phong = { ...VUA_KHUNG }">
              </UContextMenu>
            </div>
            <div class="tn-day">
              <span class="min-w-0 flex-1 truncate text-[var(--gtdd-chu-phu)]">{{ ct.thon }} · {{ ct.thiet_bi }} · {{ ct.gio }}</span>
              <template v-if="!ct.da_chuyen">
                <template v-if="trangDangXem">
                  <UButton :icon="bieuTuong('rotate_left')" color="neutral" variant="ghost" size="xs" aria-label="Xoay trái"
                           title="Xoay trang đang xem 90° ngược chiều kim đồng hồ (áp khi ghép PDF; ảnh gốc giữ nguyên). Chuột phải vào ảnh: đổi GCN ↔ GT, dời trang, đổi cả nhóm"
                           :disabled="suaTrang.dang.value" @click="suaTrang.chay('xoay_trai')" />
                  <UButton :icon="bieuTuong('rotate_right')" color="neutral" variant="ghost" size="xs" aria-label="Xoay phải"
                           title="Xoay trang đang xem 90° theo chiều kim đồng hồ (áp khi ghép PDF; ảnh gốc giữ nguyên)"
                           :disabled="suaTrang.dang.value" @click="suaTrang.chay('xoay_phai')" />
                </template>
                <UButton v-if="trangDangXem && chupDuoc" label="Chụp lại" :icon="bieuTuong('add_a_photo')" color="neutral" variant="ghost" size="xs"
                         :loading="chupTripod.dang.value && dangChupLai" :disabled="chupTripod.dang.value"
                         title="Điện thoại tripod chụp lại trang đang xem (giữ số trang; ảnh cũ vào _xoa/ của hồ sơ)" @click="chupTripod.chay(true)" />
                <label v-if="trangDangXem" class="tn-chon-tep" title="Thay trang đang xem bằng một file ảnh JPEG / PNG từ máy tính (giữ số trang)">
                  <UButton label="Thay bằng file…" :icon="bieuTuong('upload')" color="neutral" variant="ghost" size="xs" as="span" :loading="dangTep === 'thay'" />
                  <input type="file" accept="image/jpeg,image/png" aria-label="Thay trang đang xem bằng file ảnh" :disabled="!!dangTep" @change="napTep.chay('thay', $event)">
                </label>
                <label class="tn-chon-tep" :title="`Thêm một trang ${loai} vào cuối bằng file ảnh JPEG / PNG từ máy tính`">
                  <UButton label="Thêm trang…" :icon="bieuTuong('add')" color="neutral" variant="ghost" size="xs" as="span" :loading="dangTep === 'them'" />
                  <input type="file" accept="image/jpeg,image/png" aria-label="Thêm trang bằng file ảnh" :disabled="!!dangTep" @change="napTep.chay('them', $event)">
                </label>
              </template>
              <UButton :icon="bieuTuong('chevron_left')" color="neutral" variant="ghost" size="xs" :disabled="!truoc" title="Trang trước (phím ←)"
                       :aria-label="!truoc || truoc[0] === loai ? 'Trang trước' : `Sang ${truoc[0]}`" @click="lat(truoc)" />
              <UButton :icon="bieuTuong('chevron_right')" color="neutral" variant="ghost" size="xs" :disabled="!sau" title="Trang sau (phím →)"
                       :aria-label="!sau || sau[0] === loai ? 'Trang sau' : `Sang ${sau[0]}`" @click="lat(sau)" />
              <span class="text-[var(--gtdd-chu-phu)]">Trang {{ ct.trang[loai].length ? viTri + 1 : 0 }}/{{ ct.trang[loai].length }}</span>
            </div>
          </template>
        </div>
      </div>

      <UModal :open="!!hoi" :title="hoi ? TIEU_DE_HOI[hoi] : ''" :ui="{ content: 'max-w-md' }" @update:open="v => { if (!v) hoi = '' }">
        <template #body>
          <div v-if="ct" class="flex flex-col gap-2 text-sm">
            <template v-if="hoi === 'xoa'">
              <p>Xóa hồ sơ <code>{{ ct.co_ma ? ct.ma : 'chưa có mã' }}</code> ({{ ct.thon }}, GCN {{ ct.trang.GCN.length }} · GT {{ ct.trang.GT.length }}) khỏi danh sách?</p>
              <p class="text-xs text-[var(--gtdd-chu-phu)]">Hồ sơ không còn được chuyển / OCR. Ảnh đã chụp vẫn nằm trong thư mục vùng chờ của ngày (không xóa hẳn).</p>
            </template>
            <template v-else-if="hoi === 'xoa_trang'">
              <p>Xóa trang {{ loai }} {{ viTri + 1 }} của hồ sơ <code>{{ ct.co_ma ? ct.ma : 'chưa có mã' }}</code>?</p>
              <p class="text-xs text-[var(--gtdd-chu-phu)]">Ảnh chuyển vào thư mục _xoa của hồ sơ, các trang sau dồn số. Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN.</p>
            </template>
            <template v-else-if="hoi === 'thu_hoi'">
              <p>Thu hồi hồ sơ <code>{{ ct.ma }}</code> khỏi thư mục quét của thôn {{ ct.thon }}?</p>
              <p class="text-xs text-[var(--gtdd-chu-phu)]">Hồ sơ về Chờ chuyển để sửa mã, thôn, ảnh hoặc xóa; thư mục của nó trong thư mục quét dời về vùng chờ (không xóa). Sửa xong bấm chuyển lại.</p>
              <p v-if="ct.da_ocr.length" class="text-xs">Hồ sơ đã có kết quả OCR ở phiên <b>{{ ct.da_ocr.join(', ') }}</b>: kết quả cũ dời vào thư mục _cu_ của phiên, mọi dòng của hồ sơ trong bảng rà soát đặt <b>Loại bỏ</b> (kể cả dòng đã kiểm). Sau khi chuyển lại, hồ sơ được OCR lại và phải rà soát lại.</p>
            </template>
          </div>
        </template>
        <template #footer>
          <div class="flex w-full gap-2">
            <UButton label="Thôi" color="neutral" variant="outline" class="flex-1 justify-center" @click="hoi = ''" />
            <UButton :label="hoi ? NUT_HOI[hoi] : ''" :color="hoi === 'thu_hoi' ? 'primary' : 'error'" class="flex-1 justify-center" :loading="dangHoi"
                     @click="xacNhanHoi()" />
          </div>
        </template>
      </UModal>
    </template>
    <KhungCho v-else kieu="chia" cau="Đang đọc hồ sơ tiếp nhận…" />
  </div>
</template>

<style scoped>
.tn-ba-cot { display: grid; align-items: stretch; height: calc(100vh - 152px); min-height: 440px; }
.tn-khe { cursor: col-resize; position: relative; }
.tn-khe::after { content: ""; position: absolute; top: 50%; left: 2px; width: 4px; height: 44px; margin-top: -22px; border-radius: 2px; background: #d9d9d9; }
.tn-khe:hover::after { background: #0d0d0d; }
.tn-the { display: flex; flex-direction: column; min-width: 0; min-height: 0; border: 1px solid var(--gtdd-vien); border-radius: 12px; overflow: hidden; }
.tn-cot-ngay { padding: 12px 10px; }
.tn-muc { font-size: 12px; font-weight: 600; color: #8f8f8f; margin: 10px 0 0 10px; }
.tn-ngay-ds { display: flex; flex-direction: column; gap: 2px; overflow-y: auto; }
.tn-ngay { display: flex; align-items: center; gap: 8px; padding: 7px 10px; border-radius: 8px; font-size: 14px; text-align: left; }
.tn-ngay:hover { background: #f4f4f4; }
.tn-ngay strong { font-weight: 500; font-variant-numeric: tabular-nums; }
.tn-ngay em { margin-left: auto; font-style: normal; color: #8f8f8f; }
.tn-ngay.chon, .tn-ngay.chon:hover { background: #0d0d0d; color: #fff; }
.tn-ngay.chon em { color: #fff; }
.tn-nhan { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 14px 16px 12px; border-bottom: 1px solid #ececec; }
.tn-tt { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; font-size: 15px; font-weight: 600; min-width: 0; }
.tn-tt small { font-size: 13px; font-weight: 400; color: #8f8f8f; }
.tn-dot { width: 9px; height: 9px; border-radius: 50%; background: #10a37f; box-shadow: 0 0 0 4px rgba(16, 163, 127, .14); flex: none; }
.tn-dot.tat { background: #c4c4c4; box-shadow: none; }
.tn-tripod { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; padding: 8px 16px; border-bottom: 1px solid #ececec; font-size: 13px; }
.tn-tripod-ten { flex: 0 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tn-ds { flex: 1 1 0; min-height: 0; overflow-y: auto; padding: 4px 6px; }
.tn-hang { display: flex; align-items: center; gap: 8px; width: 100%; padding: 9px 10px; border-radius: 8px; font-size: 13px; color: #8f8f8f; text-align: left; }
.tn-hang:hover { background: #f4f4f4; }
.tn-hang.chon { background: #ececec; }
.tn-hang code { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 14px; color: #0d0d0d; }
.tn-hang strong { font-weight: 400; font-size: 14px; }
.tn-hang .phu { flex: 0 1000 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* 12/11/2026: giờ gửi ngay sau thôn ("Đông Hòa · 16:49"), hàng không cao thêm: mã không co (trước đây hàng hẹp thì mã xuống dòng), thôn
   (.phu, hệ số co 1000) co lại trước, hết thôn mới tới giờ */
.tn-hang code, .tn-hang strong { flex: none; }
.tn-hang .gio { flex: 0 1 auto; min-width: 0; margin-left: -4px; overflow: hidden; white-space: nowrap; font-variant-numeric: tabular-nums; }
.tn-hang em { font-style: normal; flex: none; width: 46px; text-align: right; font-variant-numeric: tabular-nums; }
.tn-hang em:first-of-type { margin-left: auto; }
.tn-hang em.la { color: #f97316; }
.tn-day { display: flex; align-items: center; gap: 10px; min-height: 46px; padding: 0 16px; border-top: 1px solid #ececec; font-size: 13px; white-space: nowrap; }
.tn-hanh-dong { display: flex; flex-direction: column; gap: 6px; padding: 10px 16px 12px; border-top: 1px solid #ececec; }
.tn-thanh-ma { display: flex; flex-direction: column; gap: 6px; padding: 12px 16px; border-bottom: 1px solid #ececec; }
.tn-ma { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 20px; font-weight: 500; }
.tn-o-ma :deep(input) { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 18px; }
.tn-sua { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; padding: 8px 16px; border-bottom: 1px solid #ececec; }
.tn-don { display: flex; flex-direction: column; gap: 6px; margin-top: auto; padding: 10px 4px 0; border-top: 1px solid #ececec; font-size: 12px; color: #5d5d5d; }
.tn-kiem { display: flex; flex-direction: column; gap: 2px; font-size: 12px; }
.tn-kiem li { display: flex; align-items: flex-start; gap: 6px; }
.tn-kiem li.loi { color: #dc2626; }
.tn-kiem li.kiem, .tn-kiem li.canh_bao { color: #c2410c; }
.tn-nhan-nho { flex: none; padding: 0 6px; border: 1px solid #d9d9d9; border-radius: 999px; font-size: 11px; color: #5d5d5d; }
.tn-chon-tep { position: relative; display: inline-flex; cursor: pointer; }
.tn-chon-tep input { position: absolute; inset: 0; width: 100%; opacity: 0; cursor: pointer; }
.tn-anh { flex: 1 1 0; min-height: 0; padding: 0 16px 12px; overflow: auto; }
.tn-anh img { display: block; margin: 0 auto; max-width: 100%; max-height: 100%; object-fit: contain; background: #f4f4f4; border-radius: 12px; padding: 8px;
  transform-origin: 0 0; user-select: none; }
/* 12/11/2026: ảnh đang phóng (transform) tràn khung thì cắt, không hiện thanh cuộn; con trỏ bàn tay báo kéo được */
.tn-anh.phong { overflow: hidden; }
.tn-anh.phong img { cursor: grab; }
.tn-anh.keo img { cursor: grabbing; }
.tn-qr { width: 200px; height: 200px; border: 1px solid #ececec; border-radius: 12px; padding: 8px; background: #fff; }
.tn-lien-ket { flex: 1; min-width: 0; font-size: 11.5px; white-space: pre-wrap; word-break: break-all; background: #f9f9f9; border-radius: 8px; padding: 6px 10px; }
.tn-pin { display: flex; gap: 6px; justify-content: center; }
.tn-pin span { width: 34px; height: 44px; border: 1px solid #e5e5e5; border-radius: 10px; display: inline-flex; align-items: center;
  justify-content: center; font-size: 22px; font-weight: 600; font-variant-numeric: tabular-nums; }
</style>
