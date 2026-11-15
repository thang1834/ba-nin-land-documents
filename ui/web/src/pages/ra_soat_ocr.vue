<script setup lang="ts">
// Trang Rà soát OCR (05-ra-soat-so-theo-doi.md phần Rà soát + "Bổ sung sau soát" D.1). Máy chủ: ui/api/routers/ra_soat_ocr.py (bảng, lưu,
// thêm dòng chép, xóa, đọc lại) và ra_soat_ocr_anh.py (trang ảnh); trong app Bá Nin đã đăng nhập thì chọn được Nơi làm = Máy chủ trung tâm
// (bảng trong CSDL chung, khóa theo dòng, tự cập nhật khi người khác lưu — components/ra_soat_ocr/nguon.ts). Dòng hiện tại nhớ theo ID (vị trí chỉ dự phòng); bản nháp form theo
// (phiên, bảng, ID) — chỉ mất khi chính mình Lưu / ＋ / 🗑 dòng đó, ↻, đổi phiên / bảng; người khác / Excel sửa bảng không nạp lại form
// (D.52). Đổi dòng / hồ sơ: phần đã gõ cất vào kho nháp theo dòng (`khoNhap`), quay lại còn nguyên, nhãn Dòng có "✎ chưa lưu" (12/11/2026).
// Rời trang (chuyển trang trong SPA, F5, đóng tab) khi còn dòng có ô khác bảng (dòng đang mở + kho nháp) → hỏi lại trước (như Sổ theo dõi).
// Ảnh: ImageViewer qua URL; hồ sơ kế được tải trước (D.131). Phím (ngoài khung ảnh): Ctrl+Enter = Lưu, Ctrl+Shift+Enter = Lưu và sang
// dòng kế, Alt+1 / 2 / 3 = đặt trạng thái Chưa kiểm / Đã kiểm / Loại bỏ (không lưu).
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useHoiRoiTrang } from '../components/chung/hoi-roi-trang'
import { api, laCong, LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { thongBao } from '../api/thong-bao'
import { trangThai } from '../api/trang-thai'
import { layPhien, trungTam, type DiaBanTt } from '../api/trung-tam'
import { bieuTuong } from '../bieu-tuong'
import BlockedPageNotice from '../components/chung/BlockedPageNotice.vue'
import HopThongBao from '../components/chung/HopThongBao.vue'
import ImageViewer, { type TrangAnh, type ViTriO } from '../components/chung/ImageViewer.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import MarkdownNhe from '../components/chung/MarkdownNhe.vue'
import SplitPane from '../components/chung/SplitPane.vue'
import BaoCaoTrungTam from '../components/ra_soat_ocr/BaoCaoTrungTam.vue'
import ChiaPhien from '../components/ra_soat_ocr/ChiaPhien.vue'
import FormDong from '../components/ra_soat_ocr/FormDong.vue'
import GopBang from '../components/ra_soat_ocr/GopBang.vue'
import { catNhap, cauRoiTrang, CHUA, chiSoDong, dongConNhap, dongKeId, layNhap, loc as locDong, nhanDong, nhanHoSo, nhapTuDong, raSoatXong,
  sauThaoTac, soLocKhac, soOChuaLuu, theoHoSo, thongKe, TRANG_THAI, ttTuPhim, type DongRs, type Loc, type NhapForm, type NhapSua,
} from '../components/ra_soat_ocr/ra-soat'
import { apSuKienDong, CHE_DO_TRUNG_TAM, nguonMay, taoNguonTrungTam, type Bang, type DsPhien, type SuKienDong, type XungDot } from '../components/ra_soat_ocr/nguon'

const cong = ref<LoiApi | null>(null)
const loi = ref('')
const ds = ref<DsPhien | null>(null)
const phien = ref('')
const bangTen = ref('')
const bang = ref<Bang | null>(null)
const loiBang = ref('')
const dangTai = ref(false)
const boLoc = reactive<Loc>({ tt: [CHUA], ma: '(tất cả)', thieu: false })
const curId = ref<string | null>(null)
const viTriCu = ref(0)
const canhBao = ref<string[]>([])
const xungDot = reactive<Record<string, XungDot[]>>({})
const soNen = ref<string | null>(null)
const moChip = ref(false)
const anh = ref<{ trang: TrangAnh[]; vi_tri: Record<string, ViTriO>; loi: string }>({ trang: [], vi_tri: {}, loi: '' })
const xem = ref<InstanceType<typeof ImageViewer> | null>(null)
const chia = ref<InstanceType<typeof SplitPane> | null>(null)
const khungForm = ref<HTMLDivElement | null>(null)
// 12/11/2026: kho nháp theo dòng — phần đã gõ (khác bảng) của các dòng KHÔNG đang mở, khóa `phiên|bảng|ID`; đổi dòng / hồ sơ không còn
// làm mất ô đang gõ. Bỏ cả kho khi ↻ Đọc lại, đổi phiên, đổi bảng, đổi địa bàn (bảng nền đã khác).
const khoNhap = reactive(new Map<string, NhapSua>())
let khoaDangNhap = ''                                   // khóa của dòng mà form (`nhap`) đang giữ nháp
function boMoiNhap() {
  khoNhap.clear()
  khoaDangNhap = ''
}

// ---------------------------------------------------------------- nơi làm: máy này / máy chủ trung tâm (15/11/2026)
// Chỉ hiện khi app Bá Nin trao được phiên máy chủ trung tâm (mở bằng trình duyệt thường: không có, trang như cũ). Lựa chọn và địa bàn
// trên máy chủ nhớ theo trình duyệt. Địa bàn của máy chủ trung tâm là danh sách người đó được cấp quyền — không theo địa bàn ở thanh bên.
type NoiLam = 'may' | typeof CHE_DO_TRUNG_TAM
const NHO_NOI_LAM = 'gtdd_rs_noi_lam', NHO_DIA_BAN_TT = 'gtdd_rs_dia_ban_tt'
const nho = (k: string) => { try { return localStorage.getItem(k) } catch { return null } }
const ghiNho = (k: string, v: string) => { try { localStorage.setItem(k, v) } catch { /* trình duyệt chặn lưu */ } }
const coTrungTam = ref(false)
const noiLam = ref<NoiLam>('may')
const dsDiaBanTt = ref<DiaBanTt[]>([])
const diaBanTt = ref<number | null>(null)
const nguonTt = taoNguonTrungTam(() => diaBanTt.value)
const nguon = computed(() => (noiLam.value === CHE_DO_TRUNG_TAM ? nguonTt : nguonMay))
const trenTrungTam = computed(() => noiLam.value === CHE_DO_TRUNG_TAM)
const LUA_CHON_NOI_LAM = [{ label: 'Trên máy này', value: 'may' }, { label: 'Máy chủ trung tâm', value: CHE_DO_TRUNG_TAM }]
const luaChonDiaBanTt = computed(() => dsDiaBanTt.value.map(d => ({ label: `${d.ten_xa} — ${d.ten_tinh}`, value: d.id })))
const sanSang = (async () => {
  coTrungTam.value = !!(await layPhien())
  if (coTrungTam.value && nho(NHO_NOI_LAM) === CHE_DO_TRUNG_TAM) noiLam.value = CHE_DO_TRUNG_TAM
})()
// danh sách địa bàn người này được làm trên máy chủ; chọn: lần trước → địa bàn đang chọn ở thanh bên → địa bàn đầu
async function napDiaBanTt() {
  dsDiaBanTt.value = await trungTam.get<DiaBanTt[]>('/api/v1/dia-ban')
  const ds = dsDiaBanTt.value
  if (!ds.length) throw new LoiApi(403, 'chua_co_dia_ban_trung_tam', 'Tài khoản của bạn chưa được cấp địa bàn nào trên máy chủ trung tâm — báo quản trị viên.')
  if (!ds.some(d => d.id === diaBanTt.value)) {
    diaBanTt.value = (ds.find(d => String(d.id) === nho(NHO_DIA_BAN_TT)) ?? ds.find(d => d.ma === trangThai.nguCanh?.dia_ban) ?? ds[0]!).id
  }
}
function bangMoi() {                                    // nguồn / địa bàn khác: dòng đang mở, cảnh báo, nháp đều của bảng cũ
  tatNghe()
  curId.value = null
  canhBao.value = []
  for (const k of Object.keys(xungDot)) delete xungDot[k]
  boMoiNhap()
  ds.value = null
  bang.value = null
}
function doiNoiLam(v: NoiLam) {
  if (v === noiLam.value) return
  noiLam.value = v
  ghiNho(NHO_NOI_LAM, v)
  bangMoi()
  void napLai()
}
function doiDiaBanTt(id: number) {
  diaBanTt.value = id
  ghiNho(NHO_DIA_BAN_TT, String(id))
  bangMoi()
  void napLai()
}
// chưa đăng nhập / mất mạng lúc đọc: sau khi đăng nhập ở cửa sổ Bá Nin thì bấm Thử lại (hỏi lại app phiên mới)
async function thuLai() {
  await layPhien(true)
  await napLai()
}

// ---------------------------------------------------------------- nạp
async function napPhien() {
  try {
    if (trenTrungTam.value) await napDiaBanTt()
    ds.value = await nguon.value.dsPhien()
    cong.value = null
    loi.value = ''
  } catch (e) {
    ds.value = null
    if (laCong(e)) cong.value = e
    else loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách phiên — tải lại trang (F5).'
    return
  }
  const p = ds.value.phien
  if (!p.some(x => x.ma === phien.value)) phien.value = p[0]?.ma ?? ''          // nhớ theo MÃ phiên (D.77)
  const bs = p.find(x => x.ma === phien.value)?.bang ?? []
  if (!bs.includes(bangTen.value)) bangTen.value = bs[0] ?? ''
}

let lanBang = 0
async function napBang() {
  const lan = ++lanBang                                 // đổi phiên / bảng nhanh: phản hồi muộn của lần trước không đè lần sau
  if (!phien.value) { bang.value = null; return }
  dangTai.value = true
  try {
    const b = await nguon.value.bang(phien.value, bangTen.value)
    if (lan !== lanBang) return
    bang.value = b
    soNen.value = b.so_nen
    loiBang.value = ''
    batNghe(b)
  } catch (e) {
    if (lan !== lanBang) return
    bang.value = null
    loiBang.value = e instanceof LoiApi ? e.loi : 'Không đọc được bảng rà soát.'
    if (e instanceof LoiApi && e.ma === 'loi_kho') loi.value = e.loi
  } finally {
    if (lan === lanBang) dangTai.value = false
  }
}

async function napLai() {
  await napPhien()
  await napBang()
}
watch(() => trangThai.lanDoiNguCanh, async () => {
  curId.value = null
  canhBao.value = []
  for (const k of Object.keys(xungDot)) delete xungDot[k]
  boMoiNhap()
  await sanSang                                          // biết Nơi làm rồi mới đọc (không đọc máy này rồi lại đọc máy chủ trung tâm)
  void napLai()
}, { immediate: true })

function doiPhien(m: string) {                         // đổi phiên → bảng mới nhất của phiên đó (D.78)
  phien.value = m
  bangTen.value = ds.value?.phien.find(x => x.ma === m)?.bang[0] ?? ''
  curId.value = null
  boMoiNhap()                                          // 12/11/2026: bảng nền đã khác → bỏ nháp của mọi dòng
  void napBang()
}
function doiBang(t: string) {
  bangTen.value = t
  boMoiNhap()
  void napBang()
}

// ---------------------------------------------------------------- tự cập nhật khi người khác lưu (máy chủ trung tâm, 15/11/2026)
// Máy chủ trung tâm báo từng dòng vừa được thêm / sửa / xóa (luồng sự kiện). Dòng người khác sửa được thay tại chỗ; thêm / xóa thì đọc
// lại bảng (gộp các sự kiện tới dồn dập). Dòng ĐANG MỞ bị người khác sửa: các ô mình đã gõ giữ nguyên, ô chưa đụng tới theo bản mới
// (như khi lưu trùng dòng). Trong lúc chính mình đang ghi một dòng, sự kiện của dòng đó xếp lại tới khi ghi xong (bảng đã đọc lại) —
// không báo nhầm lần lưu của mình là "người khác sửa". Luồng đứt thì hiện nhãn, tự nối lại; nối lại được thì nhãn mất.
const matTrucTiep = ref(false)
let dungNghe: (() => void) | null = null
let idDangGhi: number | null = null
let henDocLai = 0
const choXuLy: SuKienDong[] = []
function batNghe(b: Bang) {
  if (dungNghe || !nguon.value.nghe || b.su_kien_id === undefined) return
  dungNghe = nguon.value.nghe(b.su_kien_id, nhanSuKien, co => { matTrucTiep.value = !co })
}
function tatNghe() {
  dungNghe?.()
  dungNghe = null
  matTrucTiep.value = false
  choXuLy.length = 0
  window.clearTimeout(henDocLai)
}
function nhanSuKien(sk: SuKienDong) {
  if (sk.id === idDangGhi) choXuLy.push(sk)
  else xuLySuKien(sk)
}
function xuLySuKien(sk: SuKienDong) {
  const b = bang.value
  if (!b || sk.phien_id !== b.phien_id || sk.bang !== b.bang) return
  const dangMo = !!dong.value && Number(dong.value.id) === sk.id
  const cu = b.dong.find(r => Number(r.id) === sk.id)
  const banMoi = dangMo && sk.loai === 'sua' && !!sk.dong && !!cu && Number(sk.dong.phien_ban) > Number(cu.phien_ban)
  if (banMoi) {                                            // phần mình đã gõ (khác bản cũ) cất lại trước khi bản cũ bị thay
    catNhapDangMo()
    khoaDangNhap = ''
  }
  const kq = apSuKienDong(b.dong, sk)
  if (banMoi && dong.value) {
    const conMo = Number(dong.value.id) === sk.id          // bản mới có thể rời bộ lọc (người kia đặt Đã kiểm): form sang dòng kế
    datNhap(dong.value)
    khoaDangNhap = khoaNhap.value
    thongBao(conMo ? 'Dòng đang mở vừa được người khác sửa — các ô bạn chưa gõ đã theo bản mới.'
      : 'Dòng đang mở vừa được người khác sửa và không còn khớp bộ lọc — đã sang dòng kế.', 'info')
  }
  if (kq !== 'doc_lai') return
  if (dangMo && sk.loai === 'xoa') thongBao('Dòng đang mở vừa bị người khác xóa khỏi bảng.', 'warning')
  window.clearTimeout(henDocLai)
  henDocLai = window.setTimeout(() => void napBang(), 300)
}
/** Chạy một lệnh ghi của chính mình lên dòng `d`; sự kiện của dòng đó tới trong lúc chờ được xét sau khi lệnh xong. */
async function trongLucGhi<T>(d: DongRs, viec: () => Promise<T>): Promise<T> {
  idDangGhi = trenTrungTam.value ? Number(d.id) : null
  try {
    return await viec()
  } finally {
    idDangGhi = null
    for (const sk of choXuLy.splice(0)) xuLySuKien(sk)
  }
}

// ---------------------------------------------------------------- lọc, chọn dòng
const view = computed(() => (bang.value ? locDong(bang.value.dong, boLoc) : []))
const idx = computed(() => chiSoDong(view.value, curId.value, viTriCu.value))
const dong = computed<DongRs | null>(() => view.value[idx.value] ?? null)
watch(dong, d => { if (d) { curId.value = d._id; viTriCu.value = idx.value } })
const hoSo = computed(() => theoHoSo(view.value))
// 12/11/2026: mã hồ sơ có trong danh sách đã làm (Biểu 1 — Bước 5 không xuất) → hậu tố "· đã làm" ở ô Hồ sơ + nhãn nhỏ cạnh dòng đang
// mở; chỉ hiển thị, không tự đặt Loại bỏ (người kiểm quyết)
const maDaLam = computed(() => new Set((bang.value?.da_lam?.ma ?? []).map(([m]) => m)))
const luaChonHoSo = computed(() => [...hoSo.value].map(([ma, ii]) => ({
  label: nhanHoSo(ma, ii.map(i => view.value[i]!), ma === dong.value?._ma_ho_so, maDaLam.value.has(ma)), value: ma })))
// 12/11/2026: dòng còn nháp chưa lưu (dòng đang mở: form khác bảng; dòng khác: có mục trong kho nháp) mang hậu tố "✎ chưa lưu"
const luaChonDong = computed(() => (dong.value ? (hoSo.value.get(dong.value._ma_ho_so) ?? []) : []).map(i => view.value[i]!).map(r => ({
  label: nhanDong(r, r._id === dong.value!._id ? dangSua.value : nhapKhac.value.has(r._id)), value: r._id })))
function chonHoSo(ma: string) {                        // đổi hồ sơ → dòng đầu của hồ sơ đó (D.78)
  const i = hoSo.value.get(ma)?.[0]
  if (i !== undefined) curId.value = view.value[i]!._id
}
const maHoSoLoc = computed(() => ['(tất cả)', ...[...new Set((bang.value?.dong ?? []).map(r => r._ma_ho_so))].sort()])
const tk = computed(() => thongKe(bang.value?.dong ?? []))
// thanh trạng thái (UProgressGroup): hai đoạn Đã kiểm (xanh) + Loại bỏ (xám) trên tổng số dòng; phần còn lại của rãnh = chưa kiểm
const thanhTk = computed(() => [{ value: tk.value.da, color: 'success' as const }, { value: tk.value.loai, color: '#9ca3af' }])
// 12/11/2026: bộ lọc mặc định mà hết dòng chưa kiểm = đã rà soát xong (không phải "không khớp bộ lọc"); số điều kiện lọc khác mặc định
// hiện trên nút Bộ lọc
const xongHet = computed(() => raSoatXong(boLoc, tk.value))
const soLoc = computed(() => soLocKhac(boLoc))

// ---------------------------------------------------------------- bản nháp form
const khoaCua = (id: string) => `${bang.value!.phien}|${bang.value!.bang}|${id}`
const khoaNhap = computed(() => (dong.value && bang.value ? khoaCua(dong.value._id) : ''))
const nhap = ref<NhapForm>({ o: {}, tt: CHUA, gc: '' })
const cotForm = (d: DongRs) => (d.la_dong_don ? bang.value!.bo_cuc.don : bang.value!.bo_cuc.thuong).flatMap(([c]) => c)
const gocCua = (d: DongRs) => nhapTuDong(d, cotForm(d))
function datNhap(d: DongRs) {
  nhap.value = layNhap(khoNhap, khoaCua(d._id), gocCua(d))      // 12/11/2026: dòng có nháp cất trong kho → các ô đã gõ còn nguyên
}
// 12/11/2026: form sắp nhận dòng khác → phần đã gõ (khác bảng) của dòng nó đang giữ cất vào kho nháp; dòng không còn trong bảng → bỏ
function catNhapDangMo() {
  if (!khoaDangNhap || !bang.value) return
  const d = bang.value.dong.find(r => khoaCua(r._id) === khoaDangNhap)
  catNhap(khoNhap, khoaDangNhap, nhap.value, d ? gocCua(d) : null)
}
// số ô trên form khác dòng trong bảng (chưa Lưu): rời trang / F5 thì hỏi lại
const conChuaLuu = computed(() => (dong.value && bang.value ? soOChuaLuu(nhap.value, gocCua(dong.value)) : 0))
const dangSua = computed(() => conChuaLuu.value > 0)
// 12/11/2026: các dòng KHÁC còn nháp chưa lưu trong kho {ID: số ô} và danh sách [ID, số ô] của mọi dòng còn nháp (đang mở + kho) —
// nhãn ô Dòng, cảnh báo rời trang / F5 tính đủ mọi dòng
const nhapKhac = computed(() => (bang.value ? dongConNhap(khoNhap, bang.value.dong, d => khoaCua(d._id), gocCua) : new Map<string, number>()))
const dsChuaLuu = computed<[string, number][]>(() => [
  ...(dong.value && conChuaLuu.value ? [[dong.value._id, conChuaLuu.value] as [string, number]] : []), ...nhapKhac.value])
// dòng khác / bảng khác (cùng ID ở bảng khác → giá trị bảng mới — D.8) → nạp form; cùng khóa thì giữ ô đang gõ. 12/11/2026: nháp của
// dòng vừa rời (kể cả khi bộ lọc không còn dòng nào) cất vào kho thay vì bị đè; bảng không đọc được thì form + kho để nguyên
watch(khoaNhap, (k, cu) => {
  if (k === khoaDangNhap || !bang.value) return
  catNhapDangMo()
  khoaDangNhap = ''
  if (!k || !dong.value) return
  datNhap(dong.value)
  khoaDangNhap = k
  if (k !== cu) void nextTick(() => khungForm.value?.scrollTo({ top: 0 }))              // đổi dòng → cuộn về ô đầu (D.83)
}, { immediate: true })
function napLaiNhap(daGui?: NhapForm, khoaGui?: string) {   // sau Lưu / ＋ / 🗑 / ↻ của chính mình: form nạp lại từ bảng (giữ chỗ cuộn)
  const truoc = nhap.value
  // 12/11/2026: form đang giữ nháp của dòng KHÁC dòng vừa gửi (bảng nạp lại làm dòng kế trượt vào, đã mở nháp của nó) → cất, không bỏ
  if (khoaDangNhap !== khoaGui) catNhapDangMo()
  khoaDangNhap = ''
  if (!dong.value) return
  datNhap(dong.value)
  khoaDangNhap = khoaNhap.value
  // vẫn dòng vừa gửi: ô gõ thêm TRONG LÚC chờ lưu (khác bản đã gửi) giữ lại trên form, không bị bảng vừa đọc đè (soát PR #141)
  if (daGui && khoaGui === khoaNhap.value) {
    for (const [c, v] of Object.entries(truoc.o)) if (v !== daGui.o[c]) nhap.value.o[c] = v
    if (truoc.tt !== daGui.tt) nhap.value.tt = truoc.tt
    if (truoc.gc !== daGui.gc) nhap.value.gc = truoc.gc
  }
}

// ---------------------------------------------------------------- ảnh
let lanAnh = 0
async function napAnh() {
  const d = dong.value, b = bang.value
  if (!d || !b) { anh.value = { trang: [], vi_tri: {}, loi: '' }; return }
  const lan = ++lanAnh
  try {
    const r = await nguon.value.trangAnh(b, d)
    if (lan !== lanAnh) return
    anh.value = { trang: r.trang, vi_tri: r.vi_tri, loi: '' }
    // máy chủ trung tâm: ảnh tải bằng fetch (cần đăng nhập) — lần lượt từ trang đầu, trang nào xong hiện trang đó
    for (let i = 0; r.taiAnh && i < r.trang.length; i++) {
      if (r.trang[i]!.url || r.trang[i]!.loi) continue
      const url = await r.taiAnh(i).catch(() => '')
      if (lan !== lanAnh) return
      const t = anh.value.trang[i]
      if (t && url) t.url = url
      else if (t) t.loi = `Không tải được ảnh trang ${t.label} — bấm ↻ Đọc lại.`
    }
  } catch (e) {
    if (lan === lanAnh) anh.value = { trang: [], vi_tri: {}, loi: e instanceof LoiApi ? e.loi : 'Không đọc được ảnh trang.' }   // Q13: form vẫn dùng
  }
  void taiTruoc()
}
// khóa nạp ảnh là CHUỖI (id dòng, phiên bản bảng, phiên bản của chính dòng đó): dòng khác đổi (sự kiện, lưu) không nạp lại ảnh dòng đang mở
watch(() => `${dong.value?._id}|${bang.value?.phien_ban}|${dong.value?.phien_ban ?? ''}`, napAnh)
const daTaiTruoc = new Set<string>()
async function taiTruoc() {                            // ảnh hồ sơ KẾ trong danh sách: lần "Lưu và sang dòng kế" có ảnh ngay (D.131)
  const d = dong.value, b = bang.value
  if (!d || !b) return
  const ma = [...hoSo.value.keys()]
  const ke = ma[ma.indexOf(d._ma_ho_so) + 1]
  const i = ke !== undefined ? hoSo.value.get(ke)?.[0] : undefined
  if (i === undefined) return
  const id = view.value[i]!._id, khoa = `${b.phien}|${b.bang}|${b.phien_ban}|${id}`
  if (daTaiTruoc.has(khoa)) return
  daTaiTruoc.add(khoa)
  try {
    const r = await nguon.value.trangAnh(b, view.value[i]!)
    for (let j = 0; j < r.trang.length; j++) {
      const t = r.trang[j]!
      if (t.url) { const im = new Image(); im.src = t.url } else if (r.taiAnh && !t.loi) await r.taiAnh(j)
    }
  } catch { /* tải trước hỏng: lượt xem thật sẽ báo */ }
}
function toiO(cot: string) {
  xem.value?.toiO(cot)
}

// ---------------------------------------------------------------- lưu / thêm dòng chép
// Máy chủ trung tâm từ chối vì dòng vừa bị người khác sửa (409 du_lieu_doi) hoặc xóa (404): đọc lại bảng để thấy bản mới, GIỮ các ô
// mình đã gõ (phần khác bản cũ cất vào kho nháp rồi đặt lại lên bản mới — ô mình không đụng tới theo bản của người kia), rồi báo câu
// của máy chủ; bấm Lưu lần nữa là ghi phần của mình lên bản mới.
async function dongDaDoi(e: unknown): Promise<never> {
  if (trenTrungTam.value && e instanceof LoiApi && (e.ma === 'du_lieu_doi' || e.status === 404)) {
    catNhapDangMo()
    khoaDangNhap = ''
    await napBang()
    if (dong.value && bang.value) {
      datNhap(dong.value)
      khoaDangNhap = khoaNhap.value
    }
  }
  throw e
}
const luu = useHanhDong(async (kieu: 'luu' | 'ke' | 'them') => {
  if (dong.value) await trongLucGhi(dong.value, () => luuThat(kieu))
})
async function luuThat(kieu: 'luu' | 'ke' | 'them') {
  const d = dong.value, b = bang.value
  if (!d || !b) return
  const keId = dongKeId(view.value, idx.value)            // tính TRƯỚC khi lưu: lưu xong dòng có thể rời bộ lọc (D.74)
  const khoaXd = `${b.phien}|${b.bang}|${d._id}`
  const daGui: NhapForm = { o: { ...nhap.value.o }, tt: nhap.value.tt, gc: nhap.value.gc }
  const khoaGui = khoaNhap.value
  const r = await nguon.value.luu(kieu === 'them' ? 'them' : 'luu', b, d, daGui).catch(dongDaDoi)
  if (r.khong_doi) {
    // 12/11/2026: máy chủ coi bản đã gửi trùng bảng (chữ thường của loại đất, khoảng trắng thừa, ngày viết khác…) → không còn là nháp
    // chưa lưu: bỏ nháp đã cất của dòng đó (đã tự sang dòng khác trong lúc chờ); còn ở dòng đó mà form khác bảng thì form về giá trị
    // bảng, giữ ô gõ thêm trong lúc chờ — không thì dòng mang dấu "✎ chưa lưu" mà Lưu mãi vẫn "Không có gì thay đổi."
    khoNhap.delete(khoaGui)
    if (khoaGui === khoaNhap.value && conChuaLuu.value) napLaiNhap(daGui, khoaGui)
    // 12/11/2026: "Lưu và sang dòng kế" ở dòng không sửa gì vẫn sang dòng kế (trước đó đứng yên, phải chọn tay ở ô Dòng); dòng cuối
    // hoặc đã tự sang dòng khác trong lúc chờ → chỉ báo
    const ke = kieu === 'ke' ? sauThaoTac({ kieu, idGui: d._id, idHien: curId.value, keId }).curId : undefined
    if (ke) curId.value = ke
    else thongBao(r.thong_bao, 'info')
    return
  }
  const sau = sauThaoTac({ kieu, idGui: d._id, idHien: curId.value, keId, idMoi: r.id_moi, coXungDot: !!r.xung_dot.length })
  canhBao.value = r.canh_bao
  soNen.value = r.so_nen
  if (r.xung_dot.length) xungDot[khoaXd] = r.xung_dot
  else delete xungDot[khoaXd]
  thongBao(r.thong_bao, r.xung_dot.length ? 'warning' : 'success', r.xung_dot.length ? 8 : 5)
  await napBang()
  khoNhap.delete(khoaGui)                                 // 12/11/2026: dòng đã lưu → bỏ nháp đã cất của nó (đã tự sang dòng khác trong lúc chờ)
  if (kieu === 'them' && sau.curId) {
    if (boLoc.tt.length && !boLoc.tt.includes(CHUA)) {    // dòng mới là Chưa kiểm: bộ lọc đang ẩn nó → mở thêm, báo rõ (B8)
      boLoc.tt = [...boLoc.tt, CHUA]
      thongBao('Đã thêm "Chưa kiểm" vào bộ lọc trạng thái để mở dòng mới.', 'info')
    }
    if (boLoc.ma !== '(tất cả)' && boLoc.ma !== d._ma_ho_so) boLoc.ma = d._ma_ho_so
  }
  if (sau.curId !== undefined) curId.value = sau.curId      // có ô trùng thì ở lại dòng (D.65); đã tự sang dòng khác thì giữ
  if (sau.napForm) napLaiNhap(daGui, khoaGui)
}
function bamLuu(kieu: 'luu' | 'ke' | 'them') {
  void luu.chay(kieu)
}

// ---------------------------------------------------------------- xóa, đọc lại
const moXoa = ref(false)
const xoa = useHanhDong(async () => {
  if (dong.value) await trongLucGhi(dong.value, xoaThat)
})
async function xoaThat() {
  const d = dong.value, b = bang.value
  if (!d || !b) return
  const keId = dongKeId(view.value, idx.value) ?? (idx.value > 0 ? view.value[idx.value - 1]!._id : null)     // tính trước khi xóa (D.76)
  const khoaXoa = khoaNhap.value
  const r = await nguon.value.xoa(b, d).catch(dongDaDoi)
  const sau = sauThaoTac({ kieu: 'xoa', idGui: d._id, idHien: curId.value, keId })
  canhBao.value = r.canh_bao
  thongBao(r.thong_bao, 'success')
  moXoa.value = false
  if (sau.curId !== undefined) curId.value = sau.curId
  await napBang()
  khoNhap.delete(khoaXoa)                                 // 12/11/2026: dòng đã xóa → bỏ nháp của nó
  if (sau.napForm) napLaiNhap(undefined, khoaXoa)         // nháp của dòng kế vừa mở (lấy từ kho) không bị bỏ theo
}
// 📂 thư mục hồ sơ đang xem (chế độ máy): dot/<phiên>/ho_so/<Mã>/ mở trên máy chạy máy chủ
const moHoSo = useHanhDong(async () => {
  if (!dong.value || !bang.value) return
  const r = await api.post<{ cau: string }>('/api/ra-soat/mo-ho-so', { phien: bang.value.phien, ma: dong.value._ma_ho_so })
  thongBao(r.cau, 'success')
})
const docLai = useHanhDong(async () => {
  await nguon.value.docLai(phien.value, bangTen.value)
  canhBao.value = []
  boMoiNhap()                                             // 12/11/2026: bảng nền đã khác → bỏ nháp của MỌI dòng (không chỉ dòng đang mở)
  await napLai()
  napLaiNhap()
})
// 13/11/2026: Chia phiên cho nhiều người / Gộp bảng trả về (chế độ máy, không có ở bản chỉ Rà soát của đồng nghiệp). Gộp xong: bảng nền
// đã khác → bỏ nháp của mọi dòng, đọc lại bảng
const moChia = ref(false)
const moBaoCao = ref(false)                              // máy chủ trung tâm: hộp Báo cáo Bước 5 của phiên đang mở
const moGop = ref(false)
const coChiaGop = computed(() => ds.value?.che_do === 'local' && !ds.value.chi_ra_soat)
// 13/11/2026: cách làm của nút ? đã sang trang Hỏi đáp (nhóm huong_dan.NHOM_RA_SOAT) — nút ? dẫn tới đó; bản chỉ Rà soát không có trang
// Hỏi đáp thì máy chủ ghép nhóm ấy vào ds.huong_dan
const hoiDapLink = computed(() => {
  const t = trangThai.khoiDong?.trang.find(x => x.ma === 'huong_dan')
  return t ? { path: t.duong_dan, query: { nhom: 'Trang Rà soát OCR' } } : null
})
const menuChiaGop = [[
  { label: 'Chia phiên cho nhiều người', icon: bieuTuong('call_split'), onSelect: () => { moChia.value = true } },
  { label: 'So sánh / Gộp bảng trả về', icon: bieuTuong('call_merge'), onSelect: () => { moGop.value = true } },
]]
async function sauGop() {
  canhBao.value = []
  boMoiNhap()
  await napLai()
  napLaiNhap()
}
const tooltipDocLai = computed(() => ds.value?.che_do === CHE_DO_TRUNG_TAM ? 'Đọc lại bảng từ máy chủ trung tâm; bỏ các ô đang gõ chưa lưu'
  : ds.value?.che_do === 'drive' ? 'Đọc lại bảng trên kho; bỏ các ô đang gõ chưa lưu'
    : 'Đọc lại bảng từ file sau khi sửa bằng Excel; bỏ các ô đang gõ chưa lưu')
const chuThichXoa = computed(() => 'Chỉ cho dòng thừa (trùng): dòng đã xóa không còn trong bảng và không vào báo cáo Bước 5 — muốn giữ dấu vết trong báo cáo thì đặt Loại bỏ. '
  + (ds.value?.che_do === CHE_DO_TRUNG_TAM ? 'Nội dung dòng ghi vào nhật ký của máy chủ trung tâm.'
    : ds.value?.che_do === 'drive' ? 'Nội dung dòng ghi vào tab _NHAT_KY của Sheet.' : 'Bảng được sao lưu vào log/sao_luu_ra_soat/ trước khi xóa.'))

// ---------------------------------------------------------------- phím tắt (ngoài khung ảnh)
function phim(e: KeyboardEvent) {
  // 12/11/2026: Alt+1 / 2 / 3 đặt trạng thái dòng đang mở theo thứ tự ba nút trên form (không lưu — vẫn Ctrl+Enter / Ctrl+Shift+Enter)
  const tt = ttTuPhim(e)
  if (!(tt || (e.key === 'Enter' && (e.ctrlKey || e.metaKey))) || !dong.value) return
  if ((e.target as HTMLElement | null)?.closest?.('.gtdd-anh')) return
  e.preventDefault()
  if (tt) nhap.value.tt = tt
  else bamLuu(e.shiftKey ? 'ke' : 'luu')
}
// Tải lại / đóng tab khi còn ô chưa lưu: trình duyệt hỏi lại (bản nháp không nhớ qua lần tải lại). 12/11/2026: tính MỌI dòng còn nháp
// chưa lưu (dòng đang mở + kho nháp), không chỉ dòng đang mở
function canhBaoRoi(e: BeforeUnloadEvent) {
  if (dsChuaLuu.value.length) e.preventDefault()
}
// chuyển trang trong ứng dụng khi còn ô chưa lưu: hỏi lại (bản nháp không giữ khi rời trang)
useHoiRoiTrang(() => cauRoiTrang(dsChuaLuu.value))
onMounted(() => { window.addEventListener('keydown', phim); window.addEventListener('beforeunload', canhBaoRoi) })
onBeforeUnmount(() => { window.removeEventListener('keydown', phim); window.removeEventListener('beforeunload', canhBaoRoi); tatNghe(); nguonTt.dong() })

const DS_TT: string[] = [...TRANG_THAI]
const luaChonPhien = computed(() => (ds.value?.phien ?? []).map(p => ({ label: p.ma + (p.xong ? '' : ' (đang chạy / dở dang)'), value: p.ma })))
const luaChonBang = computed(() => (ds.value?.phien.find(p => p.ma === phien.value)?.bang ?? []).map(t => ({ label: t, value: t })))
const xdHien = computed(() => xungDot[khoaNhap.value] ?? [])
const daLamNhan = computed(() => {
  const d = bang.value?.da_lam
  if (!d || (!d.ma.length && !d.to_thua.length)) return ''
  return `${d.ma.length} hồ sơ của phiên đã có trong ${d.ten} (đã làm) — Bước 5 không xuất, không đánh dấu sổ`
    + (d.to_thua.length ? `; ${d.to_thua.length} dòng có tờ/thửa trùng dưới mã khác` : '')
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- 15/11/2026: Nơi làm — chỉ có trong app Bá Nin đã đăng nhập máy chủ trung tâm -->
    <div v-if="coTrungTam" class="flex flex-wrap items-end gap-3">
      <label class="flex flex-col gap-1 text-sm">Nơi làm
        <USelect :model-value="noiLam" :items="LUA_CHON_NOI_LAM" class="w-56" @update:model-value="(v: string) => doiNoiLam(v as NoiLam)" />
      </label>
      <label v-if="trenTrungTam && dsDiaBanTt.length" class="flex flex-col gap-1 text-sm">Địa bàn trên máy chủ
        <USelect :model-value="diaBanTt ?? undefined" :items="luaChonDiaBanTt" class="w-72" @update:model-value="(v: number) => doiDiaBanTt(v)" />
      </label>
      <UBadge v-if="trenTrungTam && matTrucTiep" label="Mất kết nối trực tiếp — đang nối lại" :icon="bieuTuong('doc_lai')" color="warning" variant="subtle"
              class="mb-1.5" title="Phần người khác lưu chưa tự hiện; bấm ↻ Đọc lại để xem ngay" />
      <UButton v-if="trenTrungTam && (loi || cong)" label="Thử lại" :icon="bieuTuong('doc_lai')" color="neutral" variant="outline" @click="thuLai" />
    </div>
    <BlockedPageNotice v-if="cong" :loi="cong" />
    <HopThongBao v-else-if="loi" muc="error" :cau="loi" />
    <HopThongBao v-else-if="ds && !ds.phien.length" muc="warning" :cau="ds.cau" />
    <template v-else-if="ds">
      <UAlert v-for="(c, i) in canhBao" :key="`cb${i}`" color="warning" variant="subtle" :description="c" />

      <!-- hàng ô chọn: Phiên · Bảng rà soát · Hồ sơ · Dòng (2 : 2 : 3 : 4) -->
      <div class="grid grid-cols-[2fr_2fr_3fr_4fr] items-end gap-3">
        <label class="flex min-w-0 flex-col gap-1 text-sm">Phiên
          <USelect :model-value="phien" :items="luaChonPhien" class="w-full" @update:model-value="(v: string) => doiPhien(v)" />
        </label>
        <label class="flex min-w-0 flex-col gap-1 text-sm">Bảng rà soát
          <USelect :model-value="bangTen" :items="luaChonBang" class="w-full" @update:model-value="(v: string) => doiBang(v)" />
        </label>
        <label class="flex min-w-0 flex-col gap-1 text-sm">Hồ sơ
          <USelectMenu :model-value="dong?._ma_ho_so" :items="luaChonHoSo" value-key="value" :disabled="!dong" class="w-full"
                       @update:model-value="(v: string) => chonHoSo(v)" />
        </label>
        <label class="flex min-w-0 flex-col gap-1 text-sm">Dòng người–thửa trong hồ sơ
          <USelect :model-value="dong?._id" :items="luaChonDong" :disabled="!dong" class="w-full" @update:model-value="(v: string) => (curId = v)" />
        </label>
      </div>

      <HopThongBao v-if="loiBang" :muc="loiBang.startsWith('Phiên này chưa có bảng') ? 'warning' : 'error'" :cau="loiBang" />
      <template v-else-if="bang">
        <HopThongBao v-if="bang.cau_trong" muc="info" :cau="bang.cau_trong" />
        <template v-else>
          <!-- hồ sơ đã làm (máy) -->
          <p v-if="bang.da_lam?.canh_bao" class="text-sm text-[var(--gtdd-chu-phu)]">⚠ {{ bang.da_lam.canh_bao }}</p>
          <UCollapsible v-else-if="daLamNhan">
            <UButton :label="daLamNhan" :icon="bieuTuong('task_alt')" color="neutral" variant="ghost" size="sm" />
            <template #content>
              <ul class="list-disc pl-6 text-sm">
                <li v-for="[m, d] in bang.da_lam!.ma" :key="m"><code>{{ m }}</code> — dòng {{ d.slice(0, 5).join(', ') }}{{ d.length > 5 ? ' …' : '' }} của {{ bang.da_lam!.ten }}</li>
              </ul>
              <template v-if="bang.da_lam!.to_thua.length">
                <p class="text-sm">Tờ/thửa V/W trùng một dòng của danh sách dưới <strong>mã khác</strong> (GCN cấp đổi? quy đổi tờ sai?) — vẫn xuất, chỉ báo:</p>
                <ul class="list-disc pl-6 text-sm">
                  <li v-for="[i, k, m, d] in bang.da_lam!.to_thua" :key="i"><code>{{ i }}</code>: thửa {{ k }} — <code>{{ m }}</code> (dòng {{ d }})</li>
                </ul>
              </template>
            </template>
          </UCollapsible>

          <!-- thanh trạng thái + nút biểu tượng -->
          <div class="flex items-center gap-2">
            <div class="rs-tt min-w-0 flex-1">
              <UProgressGroup :items="thanhTk" :max="tk.n || 1" size="md" class="w-[140px] flex-none"
                              :title="`Đã kiểm ${tk.da} · Loại bỏ ${tk.loai} · Chưa kiểm ${tk.chua}`" />
              <b :class="{ 'rs-tt-xong': tk.n && !tk.chua }">Đã xong {{ tk.xong }}/{{ tk.n }}</b><span class="rs-tt-pt">{{ tk.pt }} %</span>
              <UBadge :label="`${tk.da} đã kiểm`" :icon="bieuTuong('check_circle')" color="success" variant="subtle" class="flex-none rounded-full" />
              <UBadge :label="`${tk.loai} loại bỏ`" :icon="bieuTuong('block')" color="neutral" variant="subtle" class="flex-none rounded-full" />
              <UBadge :label="`${tk.chua} chưa kiểm`" :icon="bieuTuong('radio_button_unchecked')" :color="tk.chua ? 'warning' : 'neutral'"
                      variant="subtle" class="flex-none rounded-full" />
              <span v-if="soNen && view.length" class="rs-tt-so rs-tt-so-nen" :title="soNen">· {{ soNen }}</span>
            </div>
            <UPopover>
              <!-- 12/11/2026: số trên nút = số điều kiện lọc đang khác mặc định (đang ẩn / thu hẹp dòng mà không thấy vì khung lọc đóng) -->
              <UTooltip text="Bộ lọc">
                <UChip :text="soLoc || undefined" :show="!!soLoc" color="primary" size="lg" inset>
                  <UButton :icon="bieuTuong('filter_alt')" color="neutral" variant="ghost" aria-label="Bộ lọc" />
                </UChip>
              </UTooltip>
              <template #content>
                <div class="flex w-72 flex-col gap-3 p-3">
                  <label class="flex flex-col gap-1 text-sm">Trạng thái
                    <USelectMenu v-model="boLoc.tt" :items="DS_TT" multiple placeholder="Chọn trạng thái" class="w-full" />
                  </label>
                  <label class="flex flex-col gap-1 text-sm">Mã hồ sơ
                    <USelectMenu v-model="boLoc.ma" :items="maHoSoLoc" class="w-full" />
                  </label>
                  <UCheckbox v-model="boLoc.thieu" label="Chỉ dòng thiếu C/D/I/J" />
                </div>
              </template>
            </UPopover>
            <UPopover v-model:open="moXoa" :disabled="!dong">
              <UTooltip text="Xóa hẳn dòng người–thửa đang xem khỏi bảng (dòng thừa, trùng)">
                <UButton :icon="bieuTuong('delete')" color="neutral" variant="ghost" :disabled="!dong" aria-label="Xóa dòng" />
              </UTooltip>
              <template #content>
                <div v-if="dong" class="flex w-80 flex-col gap-2 p-3 text-sm">
                  <p>Xóa hẳn dòng <strong>{{ dong._id || '(không ID)' }}</strong> — {{ (dong.H as string) || '(chưa có tên)' }} khỏi bảng rà soát?</p>
                  <p class="text-xs text-[var(--gtdd-chu-phu)]">{{ chuThichXoa }}</p>
                  <UAlert v-if="dong.ly_do_khong_xoa" color="warning" variant="subtle" :description="dong.ly_do_khong_xoa" />
                  <UButton label="Xóa dòng này" color="primary" block :disabled="!!dong.ly_do_khong_xoa" :loading="xoa.dang.value" @click="xoa.chay()" />
                </div>
              </template>
            </UPopover>
            <UTooltip v-if="bang.che_do === 'local'" text="Mở thư mục hồ sơ đang xem trong Explorer (PDF GCN / GT và file máy đọc của phiên)">
              <UButton :icon="bieuTuong('folder_open')" color="neutral" variant="ghost" :disabled="!dong" :loading="moHoSo.dang.value"
                       aria-label="Mở thư mục hồ sơ" @click="moHoSo.chay()" />
            </UTooltip>
            <UDropdownMenu v-if="coChiaGop" :items="menuChiaGop" :content="{ align: 'end' }">
              <UTooltip text="Chia phiên cho nhiều người cùng rà soát, rồi gộp các bảng trả về">
                <UButton :icon="bieuTuong('call_split')" color="neutral" variant="ghost" aria-label="Chia / Gộp" />
              </UTooltip>
            </UDropdownMenu>
            <UTooltip v-if="trenTrungTam && bang.phien_id !== undefined" text="Xuất báo cáo Bước 5 của phiên này, tải về, đánh dấu đã bàn giao">
              <UButton :icon="bieuTuong('description')" color="neutral" variant="ghost" aria-label="Báo cáo Bước 5" @click="moBaoCao = true" />
            </UTooltip>
            <UTooltip :text="tooltipDocLai">
              <UButton :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" :loading="docLai.dang.value" aria-label="Đọc lại bảng"
                       @click="docLai.chay()" />
            </UTooltip>
            <UTooltip text="Đổi bên form ↔ khung ảnh (trình duyệt nhớ)">
              <UButton :icon="bieuTuong('swap_horiz')" color="neutral" variant="ghost" aria-label="Đổi bên" @click="chia?.doiBen()" />
            </UTooltip>
            <UPopover>
              <UTooltip text="Hướng dẫn và phím tắt"><UButton :icon="bieuTuong('help')" color="neutral" variant="ghost" aria-label="Hướng dẫn" /></UTooltip>
              <template #content>
                <div class="flex max-h-[70vh] w-[34rem] flex-col gap-3 overflow-auto p-3 text-sm">
                  <div class="flex flex-wrap items-center gap-x-4 gap-y-1.5 border-b border-[var(--gtdd-vien)] pb-3">
                    <span class="flex items-center gap-1"><UKbd value="meta" /><UKbd value="enter" /> Lưu</span>
                    <span class="flex items-center gap-1"><UKbd value="meta" /><UKbd value="shift" /><UKbd value="enter" /> Lưu và sang dòng kế</span>
                    <span class="flex items-center gap-1"><UKbd value="Tab" /> Sang ô kế</span>
                    <!-- 12/11/2026: Alt+1 / 2 / 3 đặt trạng thái theo thứ tự ba nút trên form (không lưu) -->
                    <span v-for="(t, i) in DS_TT" :key="t" class="flex items-center gap-1"><UKbd value="alt" /><UKbd :value="String(i + 1)" /> {{ t }}</span>
                  </div>
                  <ULink v-if="hoiDapLink" :to="hoiDapLink" class="flex items-center gap-1.5 font-medium underline underline-offset-2">
                    <UIcon :name="bieuTuong('help')" class="size-4" /> Cách làm: xem Hỏi đáp → Trang Rà soát OCR
                  </ULink>
                  <MarkdownNhe :cau="ds.huong_dan" />
                </div>
              </template>
            </UPopover>
          </div>

          <!-- 12/11/2026: bộ lọc mặc định (chỉ Chưa kiểm) mà không còn dòng chưa kiểm = đã rà soát xong, không phải "không khớp bộ lọc" -->
          <UEmpty v-if="!view.length && xongHet" :icon="bieuTuong('task_alt')" variant="naked" :title="`Đã rà soát xong ${tk.xong}/${tk.n} dòng`"
                  :description="`${tk.da} đã kiểm · ${tk.loai} loại bỏ — không còn dòng chưa kiểm.`">
            <template #actions><UButton label="Xem lại các dòng đã kiểm" color="neutral" variant="outline" @click="boLoc.tt = []" /></template>
          </UEmpty>
          <UEmpty v-else-if="!view.length" :icon="bieuTuong('filter_alt')" variant="naked" title="Không có dòng khớp bộ lọc"
                  description="Đổi điều kiện ở nút Bộ lọc phía trên để thấy lại các dòng." />
          <template v-else-if="dong">
            <!-- chip vấn đề; 12/11/2026: thêm nhãn "Hồ sơ đã làm" đầu hàng khi mã hồ sơ của dòng đang mở có trong danh sách đã làm -->
            <div v-if="dong._issues.length || maDaLam.has(dong._ma_ho_so)" class="vd-chips" :class="{ mo: moChip }">
              <UBadge v-if="maDaLam.has(dong._ma_ho_so)" label="Hồ sơ đã làm" :icon="bieuTuong('task_alt')" color="neutral" variant="subtle"
                      :title="`Mã hồ sơ này đã có trong ${bang.da_lam?.ten} (đã làm) — Bước 5 không xuất, không đánh dấu sổ. Có đặt Loại bỏ hay không do người kiểm quyết.`" />
              <UBadge v-if="dong._issues.length" as="button" type="button" :label="`${dong._issues.length} vấn đề`" color="warning" variant="solid" class="cursor-pointer"
                      :trailing-icon="bieuTuong(moChip ? 'keyboard_arrow_up' : 'keyboard_arrow_down')" title="Bấm để xem hết / thu gọn"
                      @click="moChip = !moChip" />
              <UBadge v-for="(v, i) in dong._issues" :key="i" :label="v" color="warning" variant="subtle"
                      :ui="{ label: moChip ? 'whitespace-normal' : '' }" />
            </div>
            <SplitPane ref="chia" nho-trai="gtdd_rs_trai" nho-doi="gtdd_rs_doi">
              <template #trai>
                <div ref="khungForm" class="h-full overflow-auto rounded-xl border border-[var(--gtdd-vien)]">
                  <FormDong v-model:nhap="nhap" :dong="dong" :bo-cuc="dong.la_dong_don ? bang.bo_cuc.don : bang.bo_cuc.thuong" :ten-cot="bang.ten_cot"
                            :goi-y="bang.goi_y" :dang="luu.dang.value" :xung-dot="xdHien" @tieu-diem="toiO" @luu="bamLuu" />
                </div>
              </template>
              <template #phai>
                <ImageViewer ref="xem" :trang="anh.trang" :vi-tri="anh.vi_tri" :id-dong="dong._id" :loi="anh.loi"
                             :khoa-nho="`gtdd_viewer:${bang.phien}/${bang.bang}`" />
              </template>
            </SplitPane>
          </template>
        </template>
      </template>
      <KhungCho v-else-if="dangTai" kieu="chia" cau="Đang đọc bảng rà soát…" />
      <BaoCaoTrungTam v-if="trenTrungTam && bang && bang.phien_id !== undefined && diaBanTt !== null" v-model:open="moBaoCao" :dia-ban-id="diaBanTt"
                      :phien-id="bang.phien_id" :phien="bang.phien" :bang="bang.bang" :chua-kiem="tk.chua" />
      <template v-if="coChiaGop && bang">
        <ChiaPhien v-model:open="moChia" :phien="bang.phien" :bang="bang.bang" />
        <GopBang v-model:open="moGop" :phien="bang.phien" :bang="bang.bang" @xong="sauGop" />
      </template>
    </template>
    <KhungCho v-else kieu="chia" cau="Đang đọc danh sách phiên…" />
  </div>
</template>

<style scoped>
.rs-tt { display: flex; align-items: center; gap: 10px; min-height: 40px; padding: 4px 12px; border: 1px solid #dbe3ef; border-radius: 12px;
  background: #f3f6fb; font-size: 14px; white-space: nowrap; overflow: hidden; }
.rs-tt-xong { color: #15803d; }
.rs-tt-pt { color: #1d4ed8; font-weight: 600; }
.rs-tt-so { color: #4b5563; font-size: 13px; }
.rs-tt-so-nen { min-width: 0; overflow: hidden; text-overflow: ellipsis; color: #6b7280; }
.vd-chips { display: flex; flex-wrap: nowrap; gap: 4px 6px; overflow: hidden;
  -webkit-mask-image: linear-gradient(to right, #000 calc(100% - 40px), transparent); mask-image: linear-gradient(to right, #000 calc(100% - 40px), transparent); }
.vd-chips.mo { flex-wrap: wrap; -webkit-mask-image: none; mask-image: none; }
.vd-chips > * { flex: none; }
.vd-chips.mo > * { flex: 0 1 auto; text-align: left; }
</style>
