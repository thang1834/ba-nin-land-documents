<script setup lang="ts">
// Trang Rà soát OCR (05-ra-soat-so-theo-doi.md phần Rà soát + "Bổ sung sau soát" D.1) trên máy chủ trung tâm (bảng trong CSDL chung,
// khóa theo dòng, tự cập nhật khi người khác lưu — components/ra_soat_ocr/nguon.ts). Dòng hiện tại nhớ theo ID (vị trí chỉ dự phòng); bản nháp form theo
// (phiên, bảng, ID) — chỉ mất khi chính mình Lưu / ＋ / 🗑 dòng đó, ↻, đổi phiên / bảng; người khác / Excel sửa bảng không nạp lại form
// (D.52). Đổi dòng / hồ sơ: phần đã gõ cất vào kho nháp theo dòng (`khoNhap`), quay lại còn nguyên, nhãn Dòng có "✎ chưa lưu" (12/11/2026).
// Rời trang (chuyển trang trong SPA, F5, đóng tab) khi còn dòng có ô khác bảng (dòng đang mở + kho nháp) → hỏi lại trước (như Sổ theo dõi).
// Ảnh: ImageViewer qua URL; hồ sơ kế được tải trước (D.131). Phím (ngoài khung ảnh): Ctrl+Enter = Lưu, Ctrl+Shift+Enter = Lưu và sang
// dòng kế, Alt+1 / 2 / 3 = đặt trạng thái Chưa kiểm / Đã kiểm / Loại bỏ (không lưu).
// 18/11/2026: nút Form ↔ Bảng (nhớ `gtdd_rs_che_do`). Bảng = mọi dòng của hồ sơ đang xem (không theo bộ lọc), sửa trong lưới, một nút Lưu
// ghi cả hồ sơ và đặt Đã kiểm (dòng Loại bỏ giữ), ⇅ Đồng bộ thửa — components/ra_soat_ocr/bang-ho-so.ts. Ô sửa trong bảng dùng chung kho
// nháp theo dòng với form: chuyển qua lại không mất gì; Ctrl+Enter = Lưu bảng.
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, toRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useHoiRoiTrang } from '../components/chung/hoi-roi-trang'
import { usePhimTrang, type PhimTrang } from '../api/phim-trang'
import { LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { thongBao } from '../api/thong-bao'
import { useDiaBanTt } from '../api/dia-ban-tt'
import { trangThai } from '../api/trang-thai'
import { web } from '../api/web'
import { bieuTuong } from '../bieu-tuong'
import HopThongBao from '../components/chung/HopThongBao.vue'
import ImageViewer, { type TrangAnh, type ViTriO } from '../components/chung/ImageViewer.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import HangDiaBanTt from '../components/chung/HangDiaBanTt.vue'
import SplitPane from '../components/chung/SplitPane.vue'
import BaoCaoTrungTam from '../components/ra_soat_ocr/BaoCaoTrungTam.vue'
import ChiaPhien from '../components/ra_soat_ocr/ChiaPhien.vue'
import ChipVanDe from '../components/ra_soat_ocr/ChipVanDe.vue'
import ThanhTrangThai from '../components/ra_soat_ocr/ThanhTrangThai.vue'
import { taoNguonChiaGopTrungTam } from '../components/ra_soat_ocr/chia-gop-nguon'
import FormDong from '../components/ra_soat_ocr/FormDong.vue'
import GopBang from '../components/ra_soat_ocr/GopBang.vue'
import LuoiHoSo, { type CotLuoi } from '../components/ra_soat_ocr/LuoiHoSo.vue'
import { CAP_NGUON_GOC, capNguonGoc, VW_THEO_TU, vwTheoTu, catNhap, cauRoiTrang, cDongDon, CHUA, chiSoDong, COT_TINH_C, dongConNhap, dongKeId, layNhap, loc as locDong, LOAI, nhanDong, nhanHoSo, nhapTuDong, raSoatXong,
  phanSua, sauThaoTac, soLocKhac, soOChuaLuu, theoHoSo, thongKe, TRANG_THAI, ttTuPhim, type DongRs, type Loc, type NhapForm, type NhapSua,
} from '../components/ra_soat_ocr/ra-soat'
import { boPhanDaGui, cauLech, COT_THUA, dongBoThua, dongSauHoSo, nhomThua, oDongMoi, oLech, SO_THEM_MAX, soThem, ttKhiLuu, type DongBang,
} from '../components/ra_soat_ocr/bang-ho-so'
import { apSuKienDong, taoGiuSuKien, taoNguonTrungTam, type Bang, type DsPhien, type SuKienDong, type XungDot } from '../components/ra_soat_ocr/nguon'
import { nhomNguoi, taoDangLam, type NguoiDangLam, type NguoiNhom, type ViTriLam } from '../components/ra_soat_ocr/dang-lam'
import { apNhapNho, boNhapNho, cauKhoiPhuc, docNhapNho, ghiNhapNho, moGhiNhapNho, type DongNho } from '../components/ra_soat_ocr/nhap-nho'
import AvatarDangLam from '../components/ra_soat_ocr/AvatarDangLam.vue'
import LichSu from '../components/lich_su/LichSu.vue'
import { dauLuoi, dongDaXoa, khoiPhucDong, khoiPhucLuot, khoiPhucO, lichSuPhien, oDaSua, type DauBang, type DongLs, type KhoiPhuc,
  type PhamVi } from '../components/lich_su/lich-su'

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

// ---------------------------------------------------------------- địa bàn trên máy chủ trung tâm (api/dia-ban-tt.ts)
const db = useDiaBanTt()
const diaBanTt = toRef(db.tt, 'diaBanId')
const nguon = taoNguonTrungTam(() => diaBanTt.value)
function bangMoi() {                                    // địa bàn khác: dòng đang mở, cảnh báo, nháp đều của bảng cũ
  tatNghe()
  curId.value = null
  canhBao.value = []
  for (const k of Object.keys(xungDot)) delete xungDot[k]
  boMoiNhap()
  ds.value = null
  bang.value = null
}
function sauDoiDiaBan() {
  bangMoi()
  void napLai()
}
// chưa đăng nhập / mất mạng lúc đọc: bấm Thử lại (hỏi lại phiên)
async function thuLai() {
  await db.hoiLaiApp()
  await napLai()
}

// ---------------------------------------------------------------- nạp
async function napPhien() {
  try {
    await db.napDiaBan()
    ds.value = await nguon.dsPhien()
    loi.value = ''
  } catch (e) {
    ds.value = null
    loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách phiên — tải lại trang (F5).'
    return
  }
  const p = ds.value.phien
  // mở trang lần đầu mà thẻ còn nháp giữ từ trước lần tải lại: mở đúng phiên + bảng của nháp (không còn thì về phiên đầu như thường)
  const nho = daKhoiPhuc || phien.value || toiDong ? null : docNhapNho(web.email, String(diaBanTt.value ?? ''))
  if (nho) { phien.value = nho.phien; bangTen.value = nho.bang }
  if (toiDong) { phien.value = toiDong.phien; bangTen.value = toiDong.bang }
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
    const b = await nguon.bang(phien.value, bangTen.value)
    if (lan !== lanBang) return
    if (b.phien_id !== bang.value?.phien_id || b.bang !== bang.value?.bang) {      // dấu ô đã sửa, khung Lịch sử là của bảng cũ
      lanDau++
      dauBang.value = {}
      moLichSu.value = false
    }
    bang.value = b
    loiBang.value = ''
    batNghe(b)
    henNapDau()
  } catch (e) {
    if (lan !== lanBang) return
    bang.value = null
    loiBang.value = e instanceof LoiApi ? e.loi : 'Không đọc được bảng rà soát.'
  } finally {
    if (lan === lanBang) dangTai.value = false
  }
}

async function napLai() {
  await napPhien()
  await napBang()
}
// 28/11/2026 (Ctrl K — tìm toàn cục): ?phien=<mã>&bang=<bảng>&dong=<ID dòng> mở đúng phiên + bảng + dòng, bộ lọc về mọi trạng thái của
// đúng hồ sơ đó (dòng đã kiểm vẫn hiện) — lúc mở trang và khi địa chỉ đổi lúc đang ở trang; đọc xong thì bỏ khỏi địa chỉ. Đổi sang
// phiên / bảng khác thì như chọn ở ô Phiên (bỏ nháp của bảng cũ).
const route = useRoute()
const router = useRouter()
let toiDong: { phien: string; bang: string; dong: string } | null = null
function docDiaChi(): boolean {
  const q = route.query
  const [p, b, d] = (['phien', 'bang', 'dong'] as const).map(k => (typeof q[k] === 'string' ? q[k] as string : ''))
  if (!p || !d) return false
  toiDong = { phien: p, bang: b!, dong: d }
  const con = { ...q }
  delete con.phien
  delete con.bang
  delete con.dong
  void router.replace({ query: con })
  return true
}
function apToiDong() {
  const t = toiDong, b = bang.value
  toiDong = null
  if (!t || !b) return
  const r = b.phien === t.phien ? b.dong.find(x => x._id === t.dong) : undefined
  if (!r) { thongBao('Không còn dòng này trong bảng rà soát — có thể đã bị xóa hoặc đã chuyển phiên.', 'warning'); return }
  Object.assign(boLoc, { tt: [], ma: r._ma_ho_so, thieu: false })
  curId.value = r._id
}
docDiaChi()
watch(() => route.query.dong, () => {
  if (!docDiaChi()) return
  const t = toiDong!, bs = ds.value?.phien.find(x => x.ma === t.phien)?.bang
  if (bang.value?.phien === t.phien && (!t.bang || bang.value.bang === t.bang)) apToiDong()
  else if (bs) {
    phien.value = t.phien
    bangTen.value = bs.includes(t.bang) ? t.bang : bs[0] ?? ''
    curId.value = null
    boMoiNhap()
    void napBang()                                     // watch(bang) mở dòng khi bảng về
  } else void napLai()
})
watch(() => trangThai.lanDoiNguCanh, async () => {
  curId.value = null
  canhBao.value = []
  for (const k of Object.keys(xungDot)) delete xungDot[k]
  boMoiNhap()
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
// không báo nhầm lần lưu của mình là "người khác sửa"; Lưu cả hồ sơ / xóa nhiều dòng giữ sự kiện của mọi dòng trong lô tới khi cả lô
// xong (taoGiuSuKien). Luồng đứt thì hiện nhãn, tự nối lại; nối lại được thì nhãn mất.
const matTrucTiep = ref(false)
let dungNghe: (() => void) | null = null
let henDocLai = 0
const giuSuKien = taoGiuSuKien(xuLySuKien)
function batNghe(b: Bang) {
  if (dungNghe || !nguon.nghe || b.su_kien_id === undefined) return
  dungNghe = nguon.nghe(b.su_kien_id, giuSuKien.nhan, co => { matTrucTiep.value = !co })
}
function tatNghe() {
  dungNghe?.()
  dungNghe = null
  matTrucTiep.value = false
  giuSuKien.bo()
  window.clearTimeout(henDocLai)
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
    thongBao(conMo ? 'Người khác vừa sửa dòng đang mở — ô bạn chưa gõ đã theo bản mới.'
      : 'Người khác vừa sửa dòng đang mở, dòng không còn khớp bộ lọc — đã sang dòng kế.', 'info')
  }
  if (kq === 'thay') henNapDau()
  if (kq !== 'doc_lai') return
  if (dangMo && sk.loai === 'xoa') thongBao('Dòng đang mở vừa bị người khác xóa khỏi bảng.', 'warning')
  window.clearTimeout(henDocLai)
  henDocLai = window.setTimeout(() => void napBang(), 300)
}
/** Chạy việc ghi của chính mình lên dòng / các dòng `ds`; sự kiện của chúng tới trong lúc chờ được xét sau khi việc xong (gồm đọc lại
 *  bảng). Gọi lồng nhau (lô ngoài, từng dòng trong) thì giữ tới khi lớp ngoài xong. */
function trongLucGhi<T>(ds: DongRs | DongRs[], viec: () => Promise<T>): Promise<T> {
  return giuSuKien.trong([ds].flat().map(d => Number(d.id)), viec)
}

// ---------------------------------------------------------------- lọc, chọn dòng
const view = computed(() => (bang.value ? locDong(bang.value.dong, boLoc) : []))
const idx = computed(() => chiSoDong(view.value, curId.value, viTriCu.value))
const dong = computed<DongRs | null>(() => view.value[idx.value] ?? null)
watch(dong, d => { if (d) { curId.value = d._id; viTriCu.value = idx.value } })

// ---------------------------------------------------------------- ai đang làm hồ sơ nào (máy chủ trung tâm, 20/11/2026)
// Người KHÁC đang mở trang Rà soát OCR ở cùng địa bàn: hình tròn chữ cái đầu tên bên phải nhãn "Phiên" (người trong phiên đang xem) và
// "Hồ sơ" (người đang mở đúng hồ sơ này), rê chuột ra tên — kiểu Google Docs (người dùng 20/11/2026; trước là chữ " · 👤 An" trong ô chọn
// + nhóm hình tròn ở thanh trạng thái); trong danh sách xổ của ô Phiên / Hồ sơ mỗi mục cũng có hình tròn của người đang ở đó; nhãn vàng
// "An cũng đang mở hồ sơ này" sau nút vấn đề. Chỉ để biết, không khóa — components/ra_soat_ocr/dang-lam.ts, AvatarDangLam.vue.
const dangLam = ref<NguoiDangLam[]>([])
const viTriLam = computed<ViTriLam | null>(() => (bang.value?.phien_id !== undefined && dong.value
  ? { phien_ocr_id: bang.value.phien_id, bang: bang.value.bang, ma_ho_so: dong.value._ma_ho_so, ma_dong: dong.value._id } : null))
const dl = taoDangLam({ diaBanId: () => diaBanTt.value, viTri: () => viTriLam.value, nhan: ds => { dangLam.value = ds } })
dl.batDau()
watch(() => `${diaBanTt.value}|${JSON.stringify(viTriLam.value)}`, () => dl.guiNgay())
const nguoiPhienMa = (ma: string) => nhomNguoi(dangLam.value, n => n.phien === ma)
// hồ sơ `ma` trong đúng phiên + bảng đang xem
const nguoiHoSoMa = (ma: string) => nhomNguoi(dangLam.value, n => n.phien === bang.value?.phien && n.bang === bang.value?.bang && n.ma_ho_so === ma)
const nguoiPhienXem = computed(() => nguoiPhienMa(phien.value))
const nguoiHoSoXem = computed(() => (dong.value ? nguoiHoSoMa(dong.value._ma_ho_so) : []))
const cungHoSo = computed(() => nguoiHoSoXem.value.map(n => n.ten))
const cauPhien = (n: NguoiNhom) => `${n.ten} — hồ sơ ${n.ho_so.join(', ')}`
const cauHoSo = (n: NguoiNhom) => `${n.ten} cũng đang mở hồ sơ này`
const cauMucHoSo = (n: NguoiNhom) => `${n.ten} đang mở hồ sơ này`

const hoSo = computed(() => theoHoSo(view.value))
// 12/11/2026: mã hồ sơ có trong danh sách đã làm (Biểu 1 — Bước 5 không xuất) → hậu tố "· đã làm" ở ô Hồ sơ + nhãn nhỏ cạnh dòng đang
// mở; chỉ hiển thị, không tự đặt Loại bỏ (người kiểm quyết)
const maDaLam = computed(() => new Set((bang.value?.da_lam?.ma ?? []).map(([m]) => m)))
// tooltip nhãn "Hồ sơ đã làm" của dòng đang mở (null = không hiện nhãn)
const daLamDong = computed(() => (dong.value && maDaLam.value.has(dong.value._ma_ho_so)
  ? `Có trong ${bang.value?.da_lam?.ten} (đã làm) — Bước 5 không xuất` : null))
const luaChonHoSo = computed(() => [...hoSo.value].map(([ma, ii]) => ({
  label: nhanHoSo(ma, ii.map(i => view.value[i]!), ma === dong.value?._ma_ho_so, maDaLam.value.has(ma)), value: ma, nguoi: nguoiHoSoMa(ma) })))
// 12/11/2026: dòng còn nháp chưa lưu (dòng đang mở: form khác bảng; dòng khác: có mục trong kho nháp) mang hậu tố "✎ chưa lưu"
const luaChonDong = computed(() => (dong.value ? (hoSo.value.get(dong.value._ma_ho_so) ?? []) : []).map(i => view.value[i]!).map(r => ({
  label: nhanDong(r, r._id === dong.value!._id ? dangSua.value : nhapKhac.value.has(r._id)), value: r._id })))
function chonHoSo(ma: string) {                        // đổi hồ sơ → dòng đầu của hồ sơ đó (D.78)
  const i = hoSo.value.get(ma)?.[0]
  if (i !== undefined) curId.value = view.value[i]!._id
}
const maHoSoLoc = computed(() => ['(tất cả)', ...[...new Set((bang.value?.dong ?? []).map(r => r._ma_ho_so))].sort()])
const tk = computed(() => thongKe(bang.value?.dong ?? []))
// 12/11/2026: bộ lọc mặc định mà hết dòng chưa kiểm = đã rà soát xong (không phải "không khớp bộ lọc"); số điều kiện lọc khác mặc định
// hiện trên nút Bộ lọc
const xongHet = computed(() => raSoatXong(boLoc, tk.value))
const soLoc = computed(() => soLocKhac(boLoc))

// ---------------------------------------------------------------- bản nháp form
const khoaCua = (id: string) => `${bang.value!.phien}|${bang.value!.bang}|${id}`
const khoaNhap = computed(() => (dong.value && bang.value ? khoaCua(dong.value._id) : ''))
const nhap = ref<NhapForm>({ o: {}, tt: CHUA, gc: '' })
const cotForm = (d: DongRs) => (d.la_dong_don ? bang.value!.bo_cuc.don : bang.value!.bo_cuc.thuong).flatMap(([c]) => c)
const gocCua = (d: DongRs) => nhapTuDong(d, cotForm(d), { ds: bang.value!.goi_y.dia_chi, phien: bang.value!.goi_y.dia_chi_phien ?? '' })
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
// C của dòng đơn đổi ngay khi gõ V / W / T / U trên form (19/11/2026 — ra-soat.cDongDon); đổi dòng thì không tính lại (giữ C của bảng)
watch([khoaNhap, () => COT_TINH_C.map(c => nhap.value.o[c] ?? '').join('|')], ([k, s], [kc, sc]) => {
  if (k && k === kc && s !== sc && k === khoaDangNhap && dong.value) capC(dong.value, nhap.value)
})
// 21/11/2026: đổi loại đất Z / AE / AJ trên form → nguồn gốc cùng cặp tự chọn theo sổ đỏ / sổ hồng × loại đất (ra-soat.capNguonGoc); đổi dòng thì không
const COT_LOAI = Object.keys(CAP_NGUON_GOC)
watch([khoaNhap, () => COT_LOAI.map(c => nhap.value.o[c] ?? '')], ([k, s], [kc, sc]) => {
  if (!k || k !== kc || k !== khoaDangNhap) return
  COT_LOAI.forEach((c, i) => { if (s[i] !== sc[i]) capNguonGoc(nhap.value.o, c, !!dong.value?.la_dong_don) })
})
// 21/11/2026: dòng đơn — sửa T / U trên form thì V / W đang chép theo đổi cùng (ra-soat.vwTheoTu); C theo sau nhờ watch ở trên
const COT_TU = Object.keys(VW_THEO_TU)
watch([khoaNhap, () => COT_TU.map(c => nhap.value.o[c] ?? '')], ([k, s], [kc, sc]) => {
  if (!k || k !== kc || k !== khoaDangNhap || !dong.value?.la_dong_don) return
  COT_TU.forEach((c, i) => { if (s[i] !== sc[i]) vwTheoTu(nhap.value.o, c, sc[i] ?? '') })
})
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
// dòng của ảnh = dòng đang mở; chế độ Bảng bấm ô của dòng NGOÀI bộ lọc (dòng đó không thành dòng đang mở) → ảnh + vị trí ô theo dòng đó
// (22/11/2026 — trước đó khung đỏ nằm ở ô của dòng đang mở: bấm người này hiện chỗ người khác)
const idNgoaiLoc = ref('')
const dongAnh = computed(() => (idNgoaiLoc.value && bang.value?.dong.find(r => r._id === idNgoaiLoc.value && r._ma_ho_so === dong.value?._ma_ho_so)) || dong.value)
watch(() => dong.value?._id, () => { idNgoaiLoc.value = '' })
let lanAnh = 0
async function napAnh() {
  const d = dongAnh.value, b = bang.value
  if (!d || !b) { anh.value = { trang: [], vi_tri: {}, loi: '' }; return }
  const lan = ++lanAnh
  try {
    const r = await nguon.trangAnh(b, d)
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
watch(() => `${dongAnh.value?._id}|${bang.value?.phien_ban}|${dongAnh.value?.phien_ban ?? ''}`, napAnh)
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
    const r = await nguon.trangAnh(b, view.value[i]!)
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
  if (e instanceof LoiApi && (e.ma === 'du_lieu_doi' || e.status === 404)) {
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
  const r = await nguon.luu(kieu === 'them' ? 'them' : 'luu', b, d, daGui).catch(dongDaDoi)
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
  if (r.xung_dot.length) xungDot[khoaXd] = r.xung_dot
  else delete xungDot[khoaXd]
  // 19/11/2026 người dùng ("lưu nhiều cái 1 lúc nó sổ ra rất khó chịu"): lưu được thì không báo nổi (dòng đổi dấu trạng thái / sang dòng kế);
  // chỉ báo khi có ô trùng người khác vừa sửa
  if (r.xung_dot.length) thongBao(r.thong_bao, 'warning', 8)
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
  const r = await nguon.xoa(b, d).catch(dongDaDoi)
  const sau = sauThaoTac({ kieu: 'xoa', idGui: d._id, idHien: curId.value, keId })
  canhBao.value = r.canh_bao
  thongBao(r.thong_bao, 'success')
  moXoa.value = false
  if (sau.curId !== undefined) curId.value = sau.curId
  await napBang()
  khoNhap.delete(khoaXoa)                                 // 12/11/2026: dòng đã xóa → bỏ nháp của nó
  if (sau.napForm) napLaiNhap(undefined, khoaXoa)         // nháp của dòng kế vừa mở (lấy từ kho) không bị bỏ theo
}
const docLai = useHanhDong(async () => {
  await nguon.docLai(phien.value, bangTen.value)
  canhBao.value = []
  boMoiNhap()                                             // 12/11/2026: bảng nền đã khác → bỏ nháp của MỌI dòng (không chỉ dòng đang mở)
  await napLai()
  napLaiNhap()
})
// 13/11/2026: Chia phiên cho nhiều người / Gộp bảng trả về. Gộp xong: bảng nền
// đã khác → bỏ nháp của mọi dòng, đọc lại bảng
const moChia = ref(false)
const moBaoCao = ref(false)                              // hộp Báo cáo Bước 5 của phiên đang mở
const moGop = ref(false)
// 16/11/2026: chia / gộp trên máy chủ trung tâm (người dùng chốt giữ — chia-gop-nguon.ts)
const nguonChiaGop = taoNguonChiaGopTrungTam(() => bang.value?.phien_id ?? null)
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

// ---------------------------------------------------------------- nháp giữ qua lần tải lại trang (18/11/2026; 28/11/2026 — nhap-nho.ts)
// Kho nháp + phần đã gõ của dòng đang mở ghi (giãn 400 ms) vào sessionStorage của thẻ theo người đăng nhập + địa bàn + phiên + bảng,
// mỗi dòng kèm phiên bản của dòng lúc ghi. Mở trang lần đầu (F5, trang tự tải lại, rời trang rồi quay lại): mở đúng phiên + bảng + dòng
// của nháp, đặt lại các ô đã gõ, báo một dòng có nút Bỏ nháp; dòng người khác đã lưu trong lúc đó vẫn giữ ô mình gõ trên bản mới (như
// khi lưu trùng dòng) và câu báo nói rõ — không tự lưu. Dòng không còn trong bảng, phiên / bảng không còn → bỏ lặng lẽ.
// Trang bị gỡ (rời trang), pagehide / beforeunload (F5, đóng thẻ, trang tự tải lại): lần ghi đang chờ được ghi ngay — ô vừa gõ trong
// 400 ms cuối không mất; đã đăng xuất / hết phiên thì nhap-nho.ts không ghi (bản nhớ vừa bị dọn).
let henGhiNhap = 0                                        // 0 = không có lần ghi nào đang chờ
let daKhoiPhuc = false
moGhiNhapNho()
const noiNhap = (b: Bang) => ({ nguoi: web.email, dia_ban: String(diaBanTt.value ?? ''), phien: b.phien, bang: b.bang })
function ghiNhap() {
  const b = bang.value
  if (!b || !daKhoiPhuc) return
  const theoKhoa = new Map(b.dong.map(d => [khoaCua(d._id), d]))
  const ds: Record<string, DongNho> = {}
  const them = (k: string, sua: NhapSua | null | undefined) => {
    const d = theoKhoa.get(k)
    if (d && sua) ds[d._id] = { sua, pb: String(d.phien_ban ?? '') }
  }
  for (const [k, sua] of khoNhap) them(k, sua)
  const dangMo = theoKhoa.get(khoaDangNhap)
  if (dangMo) them(khoaDangNhap, phanSua(nhap.value, gocCua(dangMo)))
  ghiNhapNho(noiNhap(b), ds, dong.value?._id ?? '')
}
// `bang` trong nguồn theo dõi: Lưu xong form mang đúng chữ vừa gõ (chuỗi nháp không đổi) nhưng bảng đã đọc lại → vẫn ghi lại bản nhớ
watch([() => JSON.stringify([...khoNhap]) + JSON.stringify(nhap.value), bang], () => {
  window.clearTimeout(henGhiNhap)
  henGhiNhap = window.setTimeout(ghiNhapNgay, 400)
})
function ghiNhapNgay() {
  if (!henGhiNhap) return
  window.clearTimeout(henGhiNhap)
  henGhiNhap = 0
  ghiNhap()
}
function khoiPhucNhap() {
  daKhoiPhuc = true
  const b = bang.value
  const nho = docNhapNho(web.email, String(diaBanTt.value ?? ''))
  if (!b || !nho) return
  const { dong: ds, doi } = nho.phien === b.phien && nho.bang === b.bang
    ? apNhapNho(nho, id => { const d = b.dong.find(r => r._id === id); return d ? String(d.phien_ban ?? '') : null }) : { dong: [], doi: [] }
  const khoa = ds.map(([id]) => khoaCua(id))
  ds.forEach(([, sua], i) => {
    if (khoa[i] === khoaDangNhap) nhap.value = { o: { ...nhap.value.o, ...sua.o }, tt: sua.tt ?? nhap.value.tt, gc: sua.gc ?? nhap.value.gc }
    else khoNhap.set(khoa[i]!, sua)
  })
  const con = new Set(dsChuaLuu.value.map(([id]) => id))                     // nháp đã trùng bảng (người khác lưu đúng chữ đó) không tính
  const soDoi = doi.filter(id => con.has(id)).length
  const cau = cauKhoiPhuc(con.size, soDoi)
  if (!cau) { boNhapNho(); return }
  // mở lại dòng đang sửa lúc ghi; dòng đó không còn nháp / ngoài bộ lọc thì dòng đầu còn nháp trong bộ lọc
  const toi = [nho.mo, ...con].find(id => con.has(id) && view.value.some(r => r._id === id))
  if (toi) curId.value = toi
  thongBao(cau, soDoi ? 'warning' : 'info', 5, [{ label: 'Bỏ nháp', onClick: () => {
    for (const k of khoa) khoNhap.delete(k)
    if (!khoa.includes(khoaDangNhap)) return
    khoaDangNhap = ''
    napLaiNhap()
  } }])
}
watch(bang, b => {
  if (b && !daKhoiPhuc) void nextTick(khoiPhucNhap)
  if (b && toiDong) void nextTick(apToiDong)          // sau khôi phục nháp: dòng chọn ở bảng lệnh thắng dòng của nháp
})

// ---------------------------------------------------------------- chế độ Bảng: cả hồ sơ một lần (18/11/2026)
const NHO_CHE_DO = 'gtdd_rs_che_do'
function docCheDo(): 'form' | 'bang' {
  try { return localStorage.getItem(NHO_CHE_DO) === 'bang' ? 'bang' : 'form' } catch { return 'form' }
}
const cheDo = ref<'form' | 'bang'>(docCheDo())
const laBang = computed(() => cheDo.value === 'bang')
function doiCheDo() {
  nhaO()
  idNgoaiLoc.value = ''
  cheDo.value = laBang.value ? 'form' : 'bang'
  try { localStorage.setItem(NHO_CHE_DO, cheDo.value) } catch { /* trình duyệt chặn lưu: chỉ mất phần nhớ */ }
}
// Kiểu lưới chế độ Bảng (19/11/2026, chuyển từ bản mở rộng Streamlit — ở đó mặc định Dọc): 'doc' = mỗi dòng hồ sơ một cột, 'ngang' = như cũ.
const NHO_KIEU_BANG = 'gtdd_rs_kieu_bang'
function docKieuBang(): 'doc' | 'ngang' {
  try { return localStorage.getItem(NHO_KIEU_BANG) === 'ngang' ? 'ngang' : 'doc' } catch { return 'doc' }
}
const kieuBang = ref<'doc' | 'ngang'>(docKieuBang())
function doiKieuBang() {
  nhaO()
  kieuBang.value = kieuBang.value === 'doc' ? 'ngang' : 'doc'
  try { localStorage.setItem(NHO_KIEU_BANG, kieuBang.value) } catch { /* trình duyệt chặn lưu: chỉ mất phần nhớ */ }
}
/** Ô chọn của lưới nhận chữ đang gõ khi rời ô: trước khi Lưu / Đồng bộ / đổi chế độ thì nhả ô đang gõ. */
function nhaO() {
  (document.activeElement as HTMLElement | null)?.blur?.()
}
const COT_TT = '_tt', COT_GC = '_gc'                     // cột Trạng thái / Ghi chú người kiểm của lưới
const luoi = ref<InstanceType<typeof LuoiHoSo> | null>(null)
/** Mọi dòng của hồ sơ đang xem, theo thứ tự bảng — không theo bộ lọc (dòng Đã kiểm / Loại bỏ cũng hiện). */
const dongHoSo = computed(() => (dong.value && bang.value ? bang.value.dong.filter(r => r._ma_ho_so === dong.value!._ma_ho_so) : []))
/** Bản nháp đang hiện của dòng: dòng form đang giữ → form; dòng khác → bảng phủ phần đã gõ trong kho (không lấy ra khỏi kho). */
function nhapCua(d: DongRs): NhapForm {
  if (khoaCua(d._id) === khoaDangNhap) return nhap.value
  const g = gocCua(d), s = khoNhap.get(khoaCua(d._id))
  return s ? { o: { ...g.o, ...s.o }, tt: s.tt ?? g.tt, gc: s.gc ?? g.gc } : g
}
/** Dòng đơn: C theo mã xã + V/W (thiếu thì T/U) như máy chủ khi Lưu. Bảng không có `ma_xa` (máy chủ bản cũ): để C như cũ. */
function capC(d: DongRs, f: NhapForm) {
  const xa = bang.value?.ma_xa
  if (d.la_dong_don && xa !== undefined) f.o.C = cDongDon(xa, f.o)
}
function datOCua(d: DongRs, cot: string, v: string) {
  const dat = (f: NhapForm) => {
    const cu = f.o[cot] ?? ''
    if (cot === COT_TT) f.tt = v; else if (cot === COT_GC) f.gc = v; else f.o[cot] = v
    if (d.la_dong_don && cot in VW_THEO_TU) vwTheoTu(f.o, cot, cu)
    if ((COT_TINH_C as readonly string[]).includes(cot)) capC(d, f)
    if (cot in CAP_NGUON_GOC) capNguonGoc(f.o, cot, d.la_dong_don)
  }
  const k = khoaCua(d._id)
  if (k === khoaDangNhap) { dat(nhap.value); return }
  const f = nhapCua(d), moi: NhapForm = { o: { ...f.o }, tt: f.tt, gc: f.gc }
  dat(moi)
  catNhap(khoNhap, k, moi, gocCua(d))
}
const dsBang = computed<DongBang[]>(() => {
  void nhap.value.o                                       // form đổi (gõ, sang dòng khác) → tính lại
  return dongHoSo.value.map(d => ({ id: d._id, f: nhapCua(d) }))
})
/** 'ID|cột' khác bảng (chưa Lưu) — lưới tô vàng. */
const daSuaLuoi = computed(() => {
  const out = new Set<string>()
  dsBang.value.forEach(({ id, f }, i) => {
    const g = gocCua(dongHoSo.value[i]!)
    for (const [c, v] of Object.entries(f.o)) if (v !== (g.o[c] ?? '')) out.add(`${id}|${c}`)
    if (f.tt !== g.tt) out.add(`${id}|${COT_TT}`)
    if (f.gc !== g.gc) out.add(`${id}|${COT_GC}`)
  })
  return out
})
// độ rộng cột (px) của lưới: ô ngắn hẹp, họ tên / địa chỉ / nguồn gốc rộng; còn lại 110
const RONG: Record<string, number> = { C: 100, D: 130, E: 100, H: 180, I: 120, J: 100, K: 70, L: 220, M: 120, N: 110, O: 170, P: 120,
  Q: 220, R: 120, T: 60, U: 60, V: 60, W: 60, X: 230, Z: 70, AA: 80, AB: 230, AE: 70, AF: 80, AG: 230, AJ: 70, AK: 80, AL: 230, AY: 120, AZ: 110 }
const COT_LOAI_DAT = ['Z', 'AE', 'AJ']
const COT_SO = ['AA', 'AF', 'AK']
const cotLuoi = computed<CotLuoi[]>(() => {
  const b = bang.value
  if (!b) return []
  const thuong = dongHoSo.value.some(d => !d.la_dong_don)
  const cot = (thuong ? b.bo_cuc.thuong : b.bo_cuc.don).flatMap(([c]) => c)
  const ds = (c: string) => {                             // danh sách của ô chọn như form (FormDong.danhSach): bỏ trùng, bỏ rỗng
    const x = COT_LOAI_DAT.includes(c) ? b.goi_y.loai_dat : c === 'X' ? b.goi_y.dia_chi : c === 'K' ? ['Nam', 'Nữ'] : b.goi_y.co_dinh[c]
    return x ? [...new Set(x.filter(Boolean))] : null
  }
  return [
    ...cot.map((c): CotLuoi => ({
      khoa: c, nhan: `${c} · ${b.ten_cot[c] ?? c}`, rong: RONG[c] ?? 110, ngay: c === 'D', danNgay: c === 'J', so: COT_SO.includes(c),
      ghim: c === 'H', luaChon: ds(c),
      goiY: (COT_THUA as readonly string[]).includes(c) ? `${c} · ${b.ten_cot[c] ?? c} — cột thửa: Đồng bộ thửa chép từ dòng đầu của thửa` : undefined,
    })),
    { khoa: COT_TT, nhan: 'Trạng thái', rong: 110, luaChon: DS_TT, goiY: 'Lưu đặt Đã kiểm, trừ dòng Loại bỏ' },
    { khoa: COT_GC, nhan: 'Ghi chú người kiểm', rong: 220 },
  ]
})
/** Ô khóa: cột không thuộc form của loại dòng (dòng đơn ĐKĐĐ), C của dòng đơn (tự tính từ V / W hoặc T / U). */
const khoaOLuoi = computed(() => {
  const out = new Set<string>()
  for (const d of dongHoSo.value) {
    const co = new Set(cotForm(d))
    for (const c of cotLuoi.value) if (!c.khoa.startsWith('_') && (!co.has(c.khoa) || (c.khoa === 'C' && d.la_dong_don))) out.add(`${d._id}|${c.khoa}`)
  }
  return out
})
const oLechLuoi = computed(() => oLech(dsBang.value))
const cauLechThua = computed(() => cauLech(dsBang.value))
const coNhomThua = computed(() => nhomThua(dsBang.value).length > 0)
function suaLuoi(id: string, cot: string, moi: string) {
  const d = dongHoSo.value.find(r => r._id === id)
  if (d) datOCua(d, cot, moi)
}
// ô nhận tiêu điểm: dòng đó thành dòng đang mở nếu nằm trong bộ lọc, ngoài bộ lọc thì chỉ ảnh theo dòng đó; khung ảnh tới ô
let idODang = ''                                         // dòng của ô lưới đang gõ (Alt+1/2/3 ở chế độ Bảng)
function chonO(id: string, cot: string) {
  idODang = id
  const trongLoc = view.value.some(r => r._id === id)
  idNgoaiLoc.value = trongLoc ? '' : id
  if (trongLoc && id !== dong.value?._id) curId.value = id
  if (!cot.startsWith('_')) void nextTick(() => toiO(cot))
}
function dongBo() {
  nhaO()
  const ds = dongBoThua(dsBang.value)
  if (!ds.length) { thongBao('Các dòng cùng thửa đã khớp nhau — không có gì để chép.', 'info'); return }
  luoi.value?.ghiHoanTac(ds.map(([id, c]) => [id, c, nhapCua(dongHoSo.value.find(r => r._id === id)!).o[c] ?? '']))
  for (const [id, c, v] of ds) suaLuoi(id, c, v)
  thongBao(`Đã chép cột thửa từ dòng đầu sang ${new Set(ds.map(([id]) => id)).size} dòng (${ds.length} ô) — bấm Lưu để ghi.`, 'success')
}
// Thêm / xóa dòng trong lưới (18/11/2026, người dùng: "ấn chuột phải có thể thêm dòng như excel, cũng như xoá dòng" + "có nút thêm n dòng
// ở trên như bên phần nhập đơn cho đơn nhiều thửa"). Thêm: lệnh Thêm dòng chép có sẵn gửi đúng giá trị bảng của dòng gốc (không lưu gì
// của dòng gốc), n lần; máy chủ đặt dòng mới cuối hồ sơ, Chưa kiểm. Nháp của dòng mới = cột người của dòng gốc (cả phần đang gõ dở), tờ /
// thửa + cột thửa trống (bang-ho-so.oDongMoi) — gõ rồi Lưu. Máy này / kho khóa cả bảng → đọc lại bảng sau mỗi dòng thêm.
const soThemO = ref('1')
const NHAN_SO_THEM = `Số dòng thêm mỗi lần bấm ＋ Thêm dòng (1–${SO_THEM_MAX})`
/** Đặt lại nháp form sau khi bảng nạp lại (như sau Lưu bảng): form đang giữ dòng nào thì mở lại dòng đó từ kho. */
function moLaiNhap() {
  if (dong.value && !khoaDangNhap) {
    datNhap(dong.value)
    khoaDangNhap = khoaNhap.value
  }
}
const themLuoi = useHanhDong(async (tuId: string, nVao: unknown) => {
  nhaO()
  const n = soThem(nVao)
  let b = bang.value
  const goc0 = b?.dong.find(r => r._id === tuId)
  if (!b || !goc0) return
  const mau = oDongMoi(nhapCua(goc0).o)
  const moi: string[] = []
  let loiThem: unknown = null
  for (let k = 0; k < n; k++) {
    const d = b.dong.find(r => r._id === tuId)
    try {
      if (!d) throw new LoiApi(409, 'du_lieu_doi', `dòng ${tuId} không còn trong bảng — bấm ↻ Đọc lại.`)
      const g = gocCua(d)
      const r = await trongLucGhi(d, () => nguon.luu('them', b!, d, g))
      if (r.id_moi) moi.push(r.id_moi)
    } catch (e) {
      loiThem = e
      break
    }
  }
  catNhapDangMo()
  khoaDangNhap = ''
  await napBang()
  for (const id of moi) {                                  // nháp của dòng mới: cột người chép, cột thửa trống
    const dm = bang.value?.dong.find(r => r._id === id)
    if (!dm) continue
    const g = gocCua(dm)
    catNhap(khoNhap, khoaCua(id), { o: { ...g.o, ...Object.fromEntries(Object.entries(mau).filter(([c]) => c in g.o)) }, tt: g.tt, gc: g.gc }, g)
  }
  moLaiNhap()
  if (loiThem) {
    const l = loiThem instanceof LoiApi ? loiThem : new LoiApi(0, 'loi_trinh_duyet', 'Lỗi trên trình duyệt — tải lại trang (F5) rồi làm lại.')
    throw new LoiApi(l.status, l.ma, `Đã thêm ${moi.length}/${n} dòng; dòng sau chưa thêm được: ${l.loi}`, l.than)
  }
  thongBao(`Đã thêm ${moi.length} dòng cuối hồ sơ ${goc0._ma_ho_so} (chép cột người của ${tuId}, tờ / thửa và cột thửa trống) — gõ rồi Lưu.`, 'success')
})
function themNDong() {
  const n = soThem(soThemO.value)
  soThemO.value = String(n)
  if (dong.value) void themLuoi.chay(dong.value._id, n)
}
// Xóa: hỏi lại (hộp UModal) — một dòng hoặc nhiều dòng đã chọn trong lưới (18/11/2026, "có thể bôi đen nhiều dòng để xoá cùng lúc").
// Dòng có lý do không xóa (dòng máy đọc cuối cùng của hồ sơ…) bỏ ra, báo lý do. Xóa lần lượt từng dòng bằng lệnh Xóa dòng của form; một
// dòng lỗi (máy chủ không cho xóa, bảng đã đổi…) → dừng, báo đã xóa x/n. Dòng đang mở bị xóa → form sang dòng khác (không bị xóa) của hồ
// sơ trong bộ lọc trước, lưới ở lại hồ sơ; hồ sơ không còn dòng nào như vậy → sang hồ sơ kế sau khi xóa.
const hoiXoa = ref<DongRs[]>([])
const boQuaXoa = ref<string[]>([])                       // câu lý do của các dòng đã chọn mà không được xóa
const moHoiXoa = computed({ get: () => hoiXoa.value.length > 0, set: (v: boolean) => { if (!v) hoiXoa.value = [] } })
function xoaODong(ids: string[]) {
  const ds = dongHoSo.value.filter(r => ids.includes(r._id))
  const khong = ds.filter(r => r.ly_do_khong_xoa).map(r => r.ly_do_khong_xoa)
  const duoc = ds.filter(r => !r.ly_do_khong_xoa)
  // chọn hết các dòng máy đọc của hồ sơ: dòng máy đọc cuối cùng giữ lại (máy chủ cũng không cho xóa — ui/core/ra_soat.ly_do_khong_xoa)
  const may = (r: DongRs) => /#[1-9]\d*$/.test(r._id)
  const mayCon = dongHoSo.value.filter(r => may(r) && !duoc.includes(r))
  const mayChon = duoc.filter(may)
  if (mayChon.length && !mayCon.length) {
    const giu = mayChon[mayChon.length - 1]!
    duoc.splice(duoc.indexOf(giu), 1)
    khong.push(`${giu._id} là dòng máy đọc cuối cùng của hồ sơ ${giu._ma_ho_so}: xóa thì lần OCR mới sau Bước 4 thêm lại cả hồ sơ — đặt Loại bỏ thay vì xóa.`)
  }
  if (!duoc.length) { thongBao(khong.join(' '), 'warning', 8); return }
  boQuaXoa.value = khong
  hoiXoa.value = duoc
}
const xoaLuoi = useHanhDong(() => trongLucGhi(hoiXoa.value, xoaLuoiThat))       // giữ sự kiện cả lô như Lưu cả hồ sơ
async function xoaLuoiThat() {
  const ds = [...hoiXoa.value]
  if (!ds.length || !bang.value) return
  nhaO()
  const xoaIds = new Set(ds.map(r => r._id))
  const ma = ds[0]!._ma_ho_so
  let keId: string | null = null
  if (dong.value && xoaIds.has(dong.value._id)) {
    const khac = dongHoSo.value.find(r => !xoaIds.has(r._id) && view.value.some(v => v._id === r._id))
    if (khac) {
      curId.value = khac._id
      await nextTick()
    } else keId = dongSauHoSo(view.value, ma)
  }
  const canh: string[] = []
  let xong = 0, loiXoa: unknown = null
  for (const d of ds) {
    try {
      const r = await trongLucGhi(d, () => nguon.xoa(bang.value!, d))
      canh.push(...r.canh_bao)
      khoNhap.delete(khoaCua(d._id))
      xong++
    } catch (e) {
      loiXoa = e
      break
    }
  }
  hoiXoa.value = []
  canhBao.value = canh
  if (keId) curId.value = keId
  await napBang()
  if (loiXoa) {
    const l = loiXoa instanceof LoiApi ? loiXoa : new LoiApi(0, 'loi_trinh_duyet', 'Lỗi trên trình duyệt — tải lại trang (F5) rồi làm lại.')
    throw new LoiApi(l.status, l.ma, `Đã xóa ${xong}/${ds.length} dòng; dòng ${ds[xong]!._id} chưa xóa: ${l.loi}`, l.than)
  }
  thongBao(ds.length === 1 ? `Đã xóa dòng ${ds[0]!._id}` : `Đã xóa ${ds.length} dòng của hồ sơ ${ma}`, 'success')
}
// Lưu cả hồ sơ: từng dòng một qua đúng lệnh Lưu của form (máy chủ trung tâm khóa theo dòng; máy này / kho khóa cả bảng → đọc lại bảng
// sau mỗi dòng đã ghi để có phiên bản mới). Dòng lỗi giữa chừng: dừng, các dòng đã lưu giữ nguyên, phần chưa lưu còn trong nháp.
// Sự kiện của mọi dòng trong hồ sơ giữ tới khi cả lô + đọc lại bảng xong (21/11/2026: trước giữ từng dòng, dòng #1 về trễ lúc đang gửi
// #2 bị báo nhầm "Người khác vừa sửa dòng đang mở").
const luuBang = useHanhDong(() => trongLucGhi(dongHoSo.value, luuBangThat))
async function luuBangThat() {
  nhaO()
  const b0 = bang.value, d0 = dong.value
  if (!b0 || !d0) return
  const ma = d0._ma_ho_so
  const keId = dongSauHoSo(view.value, ma)                 // tính TRƯỚC khi lưu: lưu xong các dòng có thể rời bộ lọc
  const gui = dongHoSo.value.map(d => {
    const f = nhapCua(d)
    return { id: d._id, khoa: khoaCua(d._id), f: { o: { ...f.o }, tt: ttKhiLuu(f.tt), gc: f.gc } as NhapForm }
  })
  let b = b0, xong = 0, coXd = false, loiLuu: unknown = null
  const canh: string[] = []
  for (const g of gui) {
    const d = b.dong.find(r => r._id === g.id)
    try {
      if (!d) throw new LoiApi(409, 'du_lieu_doi', 'dòng không còn trong bảng — bấm ↻ Đọc lại.')
      const r = await trongLucGhi(d, () => nguon.luu('luu', b, d, g.f))
      xong++
      if (r.khong_doi) continue
      canh.push(...r.canh_bao, ...r.xung_dot.map(x => `Dòng ${g.id}: không lưu "${x.cot}" — ${x.ly_do}.`))
      if (r.xung_dot.length) { xungDot[g.khoa] = r.xung_dot; coXd = true } else delete xungDot[g.khoa]
    } catch (e) {
      loiLuu = e
      break
    }
  }
  // nháp: dòng đã lưu bỏ phần trùng bản đã gửi (ô gõ thêm trong lúc chờ giữ lại); dòng chưa lưu giữ nguyên
  catNhapDangMo()
  khoaDangNhap = ''
  for (const g of gui.slice(0, xong)) {
    const s = khoNhap.get(g.khoa)
    const con = s && boPhanDaGui(s, g.f)
    if (con) khoNhap.set(g.khoa, con)
    else khoNhap.delete(g.khoa)
  }
  canhBao.value = canh
  await napBang()
  if (!view.value.some(r => r._ma_ho_so === ma) && keId) curId.value = keId      // hồ sơ đã rời bộ lọc → sang hồ sơ kế
  moLaiNhap()
  if (loiLuu) {
    const id = gui[xong]?.id ?? ''
    const l = loiLuu instanceof LoiApi ? loiLuu : new LoiApi(0, 'loi_trinh_duyet', 'Lỗi trên trình duyệt — tải lại trang (F5) rồi làm lại.')
    throw new LoiApi(l.status, l.ma, `Đã lưu ${xong}/${gui.length} dòng của hồ sơ ${ma}; dòng ${id} chưa lưu: ${l.loi}`, l.than)
  }
  const loai = gui.filter(g => g.f.tt === LOAI).length
  if (coXd) thongBao(`Đã lưu hồ sơ ${ma}: ${gui.length - loai} dòng Đã kiểm${loai ? `, ${loai} dòng Loại bỏ` : ''} — có ô không lưu, xem cảnh báo.`,
    'warning', 8)                                          // 19/11/2026: lưu trọn vẹn thì không báo nổi
}

// ---------------------------------------------------------------- lịch sử từng ô (máy chủ trung tâm, 23/11/2026)
// Khung Lịch sử (lich_su/LichSu.vue): dòng đang mở lúc bấm nút / cả hồ sơ / dòng đã xóa của bảng, khôi phục được. Dấu "ô đã có người sửa"
// đọc một lần cho cả bảng, đọc lại sau mỗi lần bảng đọc lại và sau khi người khác lưu (gộp các lần dồn dập).
const dauBang = ref<DauBang>({})
let henDau = 0
let lanDau = 0
function henNapDau() {
  window.clearTimeout(henDau)
  henDau = window.setTimeout(() => void napDau(), 600)
}
async function napDau() {
  const b = bang.value
  const lan = ++lanDau
  if (b?.phien_id === undefined) { dauBang.value = {}; return }
  try {
    const d = await oDaSua(b.phien_id, b.bang)
    if (lan === lanDau) dauBang.value = d
  } catch { /* chỉ mất dấu ô đã sửa: lần đọc sau */ }
}
const dauDong = computed(() => (dong.value ? dauBang.value[dong.value._id] : undefined))
const dauSuaLuoi = computed(() => dauLuoi(dauBang.value, dongHoSo.value.map(d => d._id)))
const coLichSu = computed(() => bang.value?.phien_id !== undefined)
const moLichSu = ref(false)
const lichSuCua = ref<{ phienId: number; bang: string; maDong: string; maHoSo: string } | null>(null)
function xemLichSu(id?: string) {
  const b = bang.value, d = (id !== undefined && dongHoSo.value.find(r => r._id === id)) || dong.value
  if (b?.phien_id === undefined || !d) return
  nhaO()
  lichSuCua.value = { phienId: b.phien_id, bang: b.bang, maDong: d._id, maHoSo: d._ma_ho_so }
  moLichSu.value = true
}
const phamViLichSu = computed<PhamVi[]>(() => {
  const c = lichSuCua.value
  if (!c) return []
  const nap = (tham: Record<string, string>) => (truoc_id: number | null) => lichSuPhien(c.phienId, { bang: c.bang, ...tham, truoc_id })
  return [{ ma: 'dong', nhan: 'Dòng này', nap: nap({ ma_dong: c.maDong }) },
    { ma: 'ho_so', nhan: 'Cả hồ sơ', nap: nap({ ma_ho_so: c.maHoSo }), nhieuDong: true },
    { ma: 'da_xoa', nhan: 'Dòng đã xóa', napXoa: () => dongDaXoa(c.phienId, c.bang) }]
})
const dongCuaLs = (d: Pick<DongLs, 'ban_ghi_id' | 'ma_dong'>) =>
  bang.value?.dong.find(r => Number(r.id) === d.ban_ghi_id) ?? bang.value?.dong.find(r => r._id === d.ma_dong)
/** Ghi khôi phục rồi đọc lại bảng; ô đang gõ dở của mọi dòng giữ trong kho nháp. */
function ghiKhoiPhuc(ds: DongRs[], ghi: () => Promise<{ thong_bao: string }>): Promise<string> {
  return trongLucGhi(ds, async () => {
    try {
      return (await ghi()).thong_bao
    } finally {
      catNhapDangMo()
      khoaDangNhap = ''
      await napBang()
      moLaiNhap()
    }
  })
}
const khoiPhuc: KhoiPhuc = {
  conDong: d => !!dongCuaLs(d),
  async o(d, cot, dongY) {
    const r = dongCuaLs(d)
    if (!r) throw new LoiApi(404, 'khong_co', 'Dòng không còn trong bảng — bấm ↻ Đọc lại.')
    return ghiKhoiPhuc([r], () => khoiPhucO(Number(r.id), { phien_ban: Number(r.phien_ban), lich_su_id: d.lich_su_id, o: cot, dong_y: dongY }))
  },
  luot: luot => ghiKhoiPhuc(bang.value?.dong ?? [], () => khoiPhucLuot(lichSuCua.value!.phienId, luot)),
  dong: id => ghiKhoiPhuc([], () => khoiPhucDong(lichSuCua.value!.phienId, id)),
}

// ---------------------------------------------------------------- phím tắt (ngoài khung ảnh)
/** Hồ sơ kế (+1) / trước (−1) trong danh sách đang lọc — dòng đầu của hồ sơ đó (như chọn ở ô Hồ sơ). */
function sangHoSo(huong: 1 | -1) {
  const ds = [...hoSo.value.keys()]
  const k = ds.indexOf(dong.value?._ma_ho_so ?? '') + huong
  if (k < 0 || k >= ds.length) { thongBao(huong > 0 ? 'Đã ở hồ sơ cuối của danh sách đang lọc.' : 'Đã ở hồ sơ đầu.', 'info', 2); return }
  nhaO()
  chonHoSo(ds[k]!)
}
// Phím Alt dùng được cả khi đang gõ trong ô (18/11/2026 — "Làm cả 3 đợt"): hồ sơ kế / trước, khung ảnh, Form ↔ Bảng, Thêm dòng, Đồng
// bộ thửa. Theo e.code (bàn phím tiếng Việt / Unikey không đổi). Tránh phím Chrome giữ (Alt+← →, Alt+D/E/F, Ctrl+PgUp/PgDn).
const PHIM_ANH: Record<string, string> = { BracketRight: 'next', BracketLeft: 'prev', Equal: 'in', Minus: 'out', Digit0: 'fit', KeyR: 'rot' }
function phimAlt(e: KeyboardEvent): boolean {
  if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.isComposing) return false
  if (e.code === 'PageDown' || e.code === 'PageUp') { sangHoSo(e.code === 'PageDown' ? 1 : -1); return true }
  if (PHIM_ANH[e.code]) { xem.value?.lam(PHIM_ANH[e.code]!); return true }
  if (e.code === 'KeyB') { doiCheDo(); return true }
  if (laBang.value && e.code === 'KeyN') { themNDong(); return true }
  if (laBang.value && e.code === 'KeyS') { dongBo(); return true }
  return false
}
function phim(e: KeyboardEvent) {
  // khung Lịch sử đang mở: khôi phục xong tiêu điểm về trang, phím tắt không được lưu dòng đang nằm dưới khung
  if (!dong.value || moLichSu.value || (e.target as HTMLElement | null)?.closest?.('.gtdd-anh, [role="dialog"]')) return
  if (phimAlt(e)) { e.preventDefault(); return }
  const tt = ttTuPhim(e)
  if (laBang.value) {                                    // chế độ Bảng: Ctrl+Enter = Lưu cả hồ sơ; Alt+1/2/3 = trạng thái của dòng đang gõ
    if (tt) {
      e.preventDefault()
      const id = idODang && dongHoSo.value.some(r => r._id === idODang) ? idODang : dong.value._id
      luoi.value?.ghiHoanTac([[id, COT_TT, nhapCua(dongHoSo.value.find(r => r._id === id)!).tt]])
      suaLuoi(id, COT_TT, tt)
      return
    }
    if (e.key !== 'Enter' || !(e.ctrlKey || e.metaKey)) return
    e.preventDefault()
    void luuBang.chay()
    return
  }
  // 12/11/2026: Alt+1 / 2 / 3 đặt trạng thái dòng đang mở theo thứ tự ba nút trên form (không lưu — vẫn Ctrl+Enter / Ctrl+Shift+Enter)
  if (!(tt || (e.key === 'Enter' && (e.ctrlKey || e.metaKey)))) return
  e.preventDefault()
  if (tt) nhap.value.tt = tt
  else bamLuu(e.shiftKey ? 'ke' : 'luu')
}
// Phím / lệnh của trang trong hộp Phím tắt (`?`) và Ctrl K (api/phim-trang.ts); Ctrl/⌘ S = Lưu (Form: dòng đang mở; Bảng: cả hồ sơ)
const NHOM_LUOI = 'Lưới (chế độ Bảng)', NHOM_ANH = 'Khung ảnh (cả khi đang gõ)', NHOM_ANH_BAM = 'Khung ảnh (bấm vào ảnh trước)'
usePhimTrang(() => {
  if (!dong.value || moLichSu.value) return []
  const chung: PhimTrang[] = [
    { nhan: laBang.value ? 'Lưu, Đã kiểm cả hồ sơ' : 'Lưu dòng', kbds: ['meta', 'enter'], luu: true, icon: bieuTuong('save'),
      chay: () => { if (laBang.value) void luuBang.chay(); else bamLuu('luu') } },
    ...(laBang.value ? [] : [{ nhan: 'Lưu và sang dòng kế', kbds: ['meta', 'shift', 'enter'], chay: () => bamLuu('ke') }]),
    ...DS_TT.map((t, i): PhimTrang => ({ nhan: laBang.value ? `${t} (dòng đang gõ)` : t, kbds: ['alt', String(i + 1)] })),
    { nhan: 'Hồ sơ kế', kbds: ['alt', 'PgDn'], chay: () => sangHoSo(1) },
    { nhan: 'Hồ sơ trước', kbds: ['alt', 'PgUp'], chay: () => sangHoSo(-1) },
    { nhan: laBang.value ? 'Chuyển sang Form' : 'Chuyển sang Bảng', kbds: ['alt', 'b'], chay: doiCheDo, icon: bieuTuong(laBang.value ? 'edit_document' : 'table_chart') },
  ]
  const bangPhim: PhimTrang[] = laBang.value ? [
    { nhan: '＋ Thêm dòng (dòng đang mở)', kbds: ['alt', 'n'], chay: themNDong, icon: bieuTuong('add') },
    { nhan: 'Đồng bộ thửa', kbds: ['alt', 's'], chay: dongBo, icon: bieuTuong('swap_vert') },
    // 19/11/2026 kiểu Dọc: Enter / ↑ ↓ sang cột Excel kế, ← → sang dòng hồ sơ bên cạnh, Ctrl + D chép ô bên trái (dòng hồ sơ trước)
    { nhan: kieuBang.value === 'doc' ? 'Sang cột kế (hàng dưới)' : 'Xuống dòng', kbds: ['enter'], nhom: NHOM_LUOI },
    { nhan: kieuBang.value === 'doc' ? 'Về cột trước (hàng trên)' : 'Lên dòng', kbds: ['shift', 'enter'], nhom: NHOM_LUOI },
    { nhan: kieuBang.value === 'doc' ? 'Sang dòng hồ sơ bên (con trỏ ở mép ô)' : 'Sang ô bên (con trỏ ở mép ô)', kbds: ['arrowleft', 'arrowright'], nhom: NHOM_LUOI },
    { nhan: kieuBang.value === 'doc' ? 'Chép ô bên trái' : 'Chép ô phía trên', kbds: ['meta', 'd'], nhom: NHOM_LUOI },
    { nhan: 'Dán khối ô từ Excel', kbds: ['meta', 'v'], nhom: NHOM_LUOI },
    { nhan: 'Hoàn tác', kbds: ['meta', 'z'], nhom: NHOM_LUOI },
    { nhan: 'Trả ô về giá trị lúc vào', kbds: ['escape'], nhom: NHOM_LUOI },
    { nhan: 'Sửa tiếp (con trỏ về cuối ô)', kbds: ['f2'], nhom: NHOM_LUOI },
    { nhan: 'Mở danh sách của ô chọn', kbds: ['alt', 'arrowdown'], nhom: NHOM_LUOI },
    { nhan: 'Ô đầu / ô cuối', kbds: ['meta', 'home'], nhom: NHOM_LUOI },
    { nhan: 'Chọn dòng đang gõ', kbds: ['shift', 'space'], nhom: NHOM_LUOI },
    { nhan: 'Chép các dòng đã chọn (dán vào Excel)', kbds: ['meta', 'c'], nhom: NHOM_LUOI },
    { nhan: 'Xóa các dòng đã chọn', kbds: ['delete'], nhom: NHOM_LUOI },
  ] : [{ nhan: 'Sang ô kế', kbds: ['tab'] }]
  const anhPhim: PhimTrang[] = [
    { nhan: 'Trang ảnh kế', kbds: ['alt', ']'], nhom: NHOM_ANH, chay: () => xem.value?.lam('next') },
    { nhan: 'Trang ảnh trước', kbds: ['alt', '['], nhom: NHOM_ANH, chay: () => xem.value?.lam('prev') },
    { nhan: 'Phóng to / thu nhỏ', kbds: ['alt', '=', '-'], nhom: NHOM_ANH },
    { nhan: 'Vừa khung', kbds: ['alt', '0'], nhom: NHOM_ANH, chay: () => xem.value?.lam('fit') },
    { nhan: 'Xoay ảnh', kbds: ['alt', 'r'], nhom: NHOM_ANH, chay: () => xem.value?.lam('rot') },
    // 19/11/2026: phím khi đã bấm vào ảnh (ImageViewer) — trước chỉ ghi ở bảng của nút ? (đã bỏ)
    { nhan: 'Trang ảnh trước / sau', kbds: ['arrowleft', 'arrowright'], nhom: NHOM_ANH_BAM },
    { nhan: 'Trang ảnh trước / sau', kbds: ['PgUp', 'PgDn'], nhom: NHOM_ANH_BAM },
    { nhan: 'Phóng quanh con trỏ (cả lăn chuột)', kbds: ['+', '-'], nhom: NHOM_ANH_BAM },
    { nhan: 'Vừa khung', kbds: ['space'], nhom: NHOM_ANH_BAM },
    { nhan: 'Kích thước thật', kbds: ['1'], nhom: NHOM_ANH_BAM },
    { nhan: 'Xoay 90°', kbds: ['r'], nhom: NHOM_ANH_BAM },
    { nhan: 'Văn bản máy đọc của trang', kbds: ['t'], nhom: NHOM_ANH_BAM },
    { nhan: 'Mở rộng khung phủ cửa sổ (Esc thu)', kbds: ['m'], nhom: NHOM_ANH_BAM },
    { nhan: 'Toàn màn hình', kbds: ['f'], nhom: NHOM_ANH_BAM },
  ]
  return [...chung, ...bangPhim, ...anhPhim]
})
// Tải lại / đóng tab khi còn ô chưa lưu: trình duyệt hỏi lại (tải lại thì nháp khôi phục từ bản nhớ của thẻ — nhap-nho.ts; đóng thẻ
// thì mất). 12/11/2026: tính MỌI dòng còn nháp chưa lưu (dòng đang mở + kho nháp), không chỉ dòng đang mở
function canhBaoRoi(e: BeforeUnloadEvent) {
  ghiNhapNgay()
  if (dsChuaLuu.value.length) e.preventDefault()
}
// chuyển trang trong ứng dụng khi còn ô chưa lưu: vẫn hỏi lại, và nháp vẫn tính là việc dở (vỏ không tự tải lại khi có bản mới) — bản nhớ
// của thẻ chỉ là lưới đỡ khi lỡ tải lại / rời trang, không thay việc Lưu
useHoiRoiTrang(() => cauRoiTrang(dsChuaLuu.value))
onMounted(() => { window.addEventListener('keydown', phim); window.addEventListener('beforeunload', canhBaoRoi); window.addEventListener('pagehide', ghiNhapNgay) })
// trang bị gỡ: ghi ngay lần ghi nháp đang chờ (đăng xuất / hết phiên thì nhap-nho.ts đã khóa ghi — bản nhớ vừa bị dọn không viết lại)
onBeforeUnmount(() => { window.removeEventListener('keydown', phim); window.removeEventListener('beforeunload', canhBaoRoi); window.removeEventListener('pagehide', ghiNhapNgay); ghiNhapNgay(); tatNghe(); window.clearTimeout(henDau); nguon.dong(); dl.dung() })

const DS_TT: string[] = [...TRANG_THAI]
const luaChonPhien = computed(() => (ds.value?.phien ?? []).map(p => ({
  label: (p.ten || p.ma) + (p.xong ? '' : ' (đang chạy / dở dang)'), value: p.ma, nguoi: nguoiPhienMa(p.ma) })))
const luaChonBang = computed(() => (ds.value?.phien.find(p => p.ma === phien.value)?.bang ?? []).map(t => ({ label: t, value: t })))
const xdHien = computed(() => xungDot[khoaNhap.value] ?? [])
/** Nhãn ô chọn của hàng đầu trang: cỡ chữ như trước khi chuyển sang UFormField (text-sm, cách ô 4 px). */
const NHAN_O = { label: 'text-sm font-normal', container: 'mt-1' }
</script>

<template>
  <div class="flex flex-col gap-4">
    <HangDiaBanTt :co-loi="!!loi" @doi="sauDoiDiaBan" @thu-lai="thuLai">
      <UBadge v-if="matTrucTiep" label="Mất kết nối — đang nối lại" :icon="bieuTuong('doc_lai')" color="warning" variant="subtle"
              class="mb-1.5" title="Bấm ↻ Đọc lại để xem bản mới" />
    </HangDiaBanTt>
    <HopThongBao v-if="loi" muc="error" :cau="loi" />
    <HopThongBao v-else-if="ds && !ds.phien.length" muc="warning" :cau="ds.cau" />
    <template v-else-if="ds">
      <UAlert v-if="bang?.canh_bao_phien" color="warning" variant="subtle" :icon="bieuTuong('warning')" :description="bang.canh_bao_phien" />
      <UAlert v-for="(c, i) in canhBao" :key="`cb${i}`" color="warning" variant="subtle" :description="c" />

      <!-- hàng ô chọn: Phiên · Bảng rà soát · Hồ sơ · Dòng. 18/11/2026 (người dùng chọn ô Bảng rà soát: "bỏ đi, không cần thiết"): phiên chỉ
           có một bảng (ra_soat.xlsx — mọi phiên hiện nay) thì không có ô này. 19/11/2026 (người dùng: "hơi bị to, thừa nhiều"): Phiên / Bảng
           rộng cố định 14 / 12 rem; Hồ sơ / Dòng co giãn 13–22 / 15–28 rem để nút biểu tượng vừa cùng hàng (màn ~1400 px
           vẫn một hàng — "đang bị lơ lửng ở 1 chỗ"); màn hẹp hơn thì xuống dòng -->
      <div class="flex flex-wrap items-end gap-3">
        <!-- 20/11/2026: hình tròn người khác đang làm bên phải nhãn Phiên / Hồ sơ (AvatarDangLam), trong danh sách xổ ở cuối mỗi mục -->
        <UFormField class="w-56 max-w-full" :ui="NHAN_O">
          <template #label><span class="flex h-5 items-center gap-2">Phiên <AvatarDangLam :nguoi="nguoiPhienXem" :cau="cauPhien" @click.prevent /></span></template>
          <USelect :model-value="phien" :items="luaChonPhien" class="w-full" @update:model-value="(v: string) => doiPhien(v)">
            <template #item-trailing="{ item }"><AvatarDangLam :nguoi="item.nguoi" :cau="cauPhien" size="3xs" /></template>
          </USelect>
        </UFormField>
        <UFormField v-if="luaChonBang.length > 1" label="Bảng rà soát" class="w-48 max-w-full" :ui="NHAN_O">
          <USelect :model-value="bangTen" :items="luaChonBang" class="w-full" @update:model-value="(v: string) => doiBang(v)" />
        </UFormField>
        <UFormField class="min-w-0 max-w-[22rem] flex-[1_1_13rem]" :ui="NHAN_O">
          <template #label><span class="flex h-5 items-center gap-2">Hồ sơ <AvatarDangLam :nguoi="nguoiHoSoXem" :cau="cauHoSo" @click.prevent /></span></template>
          <USelectMenu :model-value="dong?._ma_ho_so" :items="luaChonHoSo" value-key="value" :disabled="!dong" class="w-full"
                       @update:model-value="(v: string) => chonHoSo(v)">
            <template #item-trailing="{ item }"><AvatarDangLam :nguoi="item.nguoi" :cau="cauMucHoSo" size="3xs" /></template>
          </USelectMenu>
        </UFormField>
        <UFormField label="Dòng" class="min-w-0 max-w-[28rem] flex-[1_1_15rem]" :ui="NHAN_O">
          <USelect :model-value="dong?._id" :items="luaChonDong" :disabled="!dong" class="w-full" @update:model-value="(v: string) => (curId = v)" />
        </UFormField>
        <!-- 20/11/2026 người dùng: thanh trạng thái xuống hàng nút "N vấn đề" (ThanhTrangThai.vue) -->
        <!-- nút biểu tượng của trang (19/11/2026 người dùng: "chuyển các button này lên dòng cùng dòng với phiên/Hồ sơ/Dòng"); đứng ngay sau
             ô Dòng — đẩy sát mép phải thì màn rộng nằm tít góc, người dùng tưởng mất ("ủa mất mấy cái nút kia của tôi rồi") -->
        <div v-if="bang && !loiBang && !bang.cau_trong" class="flex items-center gap-1">
          <UPopover>
            <!-- 12/11/2026: số trên nút = số điều kiện lọc đang khác mặc định (đang ẩn / thu hẹp dòng mà không thấy vì khung lọc đóng) -->
            <UTooltip text="Bộ lọc">
              <UChip :text="soLoc || undefined" :show="!!soLoc" color="primary" size="lg" inset>
                <UButton :icon="bieuTuong('filter_alt')" color="neutral" variant="ghost" aria-label="Bộ lọc" />
              </UChip>
            </UTooltip>
            <template #content>
              <div class="flex w-72 flex-col gap-3 p-3">
                <UFormField label="Trạng thái" :ui="NHAN_O">
                  <USelectMenu v-model="boLoc.tt" :items="DS_TT" multiple placeholder="Chọn trạng thái" class="w-full" />
                </UFormField>
                <UFormField label="Mã hồ sơ" :ui="NHAN_O">
                  <USelectMenu v-model="boLoc.ma" :items="maHoSoLoc" class="w-full" />
                </UFormField>
                <UCheckbox v-model="boLoc.thieu" label="Chỉ dòng thiếu C/D/I/J" />
              </div>
            </template>
          </UPopover>
          <UPopover v-model:open="moXoa" :disabled="!dong">
            <UTooltip text="Xóa dòng">
              <UButton :icon="bieuTuong('delete')" color="neutral" variant="ghost" :disabled="!dong" aria-label="Xóa dòng" />
            </UTooltip>
            <template #content>
              <div v-if="dong" class="flex w-80 flex-col gap-2 p-3 text-sm">
                <p>Xóa hẳn dòng <strong>{{ dong._id || '(không ID)' }}</strong> — {{ (dong.H as string) || '(chưa có tên)' }} khỏi bảng rà soát?</p>
                <p class="text-xs text-[var(--gtdd-chu-phu)]">Chỉ dùng cho dòng trùng — dòng xóa không vào báo cáo Bước 5; muốn giữ dấu vết thì đặt Loại bỏ.</p>
                <UAlert v-if="dong.ly_do_khong_xoa" color="warning" variant="subtle" :description="dong.ly_do_khong_xoa" />
                <UButton label="Xóa dòng này" color="primary" block :disabled="!!dong.ly_do_khong_xoa" :loading="xoa.dang.value" @click="xoa.chay()" />
              </div>
            </template>
          </UPopover>
          <UDropdownMenu :items="menuChiaGop" :content="{ align: 'end' }">
            <UTooltip text="Chia / Gộp">
              <UButton :icon="bieuTuong('call_split')" color="neutral" variant="ghost" aria-label="Chia / Gộp" />
            </UTooltip>
          </UDropdownMenu>
          <UTooltip v-if="bang.phien_id !== undefined" text="Báo cáo Bước 5">
            <UButton :icon="bieuTuong('description')" color="neutral" variant="ghost" aria-label="Báo cáo Bước 5" @click="moBaoCao = true" />
          </UTooltip>
          <UTooltip v-if="coLichSu" text="Lịch sử — ai sửa ô nào, lúc nào; khôi phục giá trị cũ">
            <UButton :icon="bieuTuong('lich_su')" color="neutral" variant="ghost" :disabled="!dong" aria-label="Lịch sử" @click="xemLichSu()" />
          </UTooltip>
          <UTooltip text="Đọc lại bảng (bỏ ô chưa lưu)">
            <UButton :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" :loading="docLai.dang.value" aria-label="Đọc lại bảng"
                     @click="docLai.chay()" />
          </UTooltip>
          <!-- 18/11/2026: Form (từng dòng) ↔ Bảng (cả hồ sơ, Lưu một lần) -->
          <UTooltip :text="laBang ? 'Chuyển sang Form (từng dòng)' : 'Chuyển sang Bảng (cả hồ sơ)'" :kbds="['alt', 'b']">
            <UButton :icon="bieuTuong(laBang ? 'edit_document' : 'table_chart')" color="neutral" :variant="laBang ? 'soft' : 'ghost'"
                     :aria-label="laBang ? 'Chuyển sang Form' : 'Chuyển sang Bảng'" @click="doiCheDo" />
          </UTooltip>
          <UTooltip text="Đổi bên form ↔ ảnh">
            <UButton :icon="bieuTuong('swap_horiz')" color="neutral" variant="ghost" aria-label="Đổi bên form ↔ ảnh" @click="chia?.doiBen()" />
          </UTooltip>
        </div>
      </div>

      <HopThongBao v-if="loiBang" :muc="loiBang.startsWith('Phiên này chưa có bảng') ? 'warning' : 'error'" :cau="loiBang" />
      <template v-else-if="bang">
        <HopThongBao v-if="bang.cau_trong" muc="info" :cau="bang.cau_trong" />
        <template v-else>
          <!-- hồ sơ đã làm (máy): 19/11/2026 người dùng bỏ mục gập "N hồ sơ đã làm …"; chỉ còn dòng ⚠ khi khai mà không đọc được -->
          <p v-if="bang.da_lam?.canh_bao" class="text-sm text-[var(--gtdd-chu-phu)]">⚠ {{ bang.da_lam.canh_bao }}</p>

          <!-- 12/11/2026: bộ lọc mặc định (chỉ Chưa kiểm) mà không còn dòng chưa kiểm = đã rà soát xong, không phải "không khớp bộ lọc" -->
          <UEmpty v-if="!view.length && xongHet" :icon="bieuTuong('task_alt')" variant="naked" :title="`Đã rà soát xong ${tk.xong}/${tk.n} dòng`"
                  :description="`${tk.da} đã kiểm · ${tk.loai} loại bỏ.`">
            <template #actions><UButton label="Xem lại các dòng đã kiểm" color="neutral" variant="outline" @click="boLoc.tt = []" /></template>
          </UEmpty>
          <UEmpty v-else-if="!view.length" :icon="bieuTuong('filter_alt')" variant="naked" title="Không có dòng khớp bộ lọc"
                  description="Đổi điều kiện ở nút Bộ lọc." />
          <template v-else-if="dong">
            <!-- chế độ Bảng: khung trái mặc định rộng hơn, nhớ riêng (dựng lại khi đổi chế độ để đọc đúng giá trị nhớ) -->
            <SplitPane ref="chia" :key="cheDo" :nho-trai="laBang ? 'gtdd_rs_trai_bang' : 'gtdd_rs_trai'" :mac-dinh="laBang ? 62 : 40" nho-doi="gtdd_rs_doi">
              <template #trai>
                <!-- chế độ Bảng: mọi dòng của hồ sơ, Đồng bộ thửa, Lưu cả hồ sơ (Đã kiểm, dòng Loại bỏ giữ) -->
                <div v-if="laBang" class="flex h-full min-h-0 flex-col gap-2">
                  <div class="flex flex-wrap items-center gap-2">
                    <!-- 19/11/2026 người dùng bỏ dòng "Hồ sơ <mã> · n dòng"; khoảng trống giữ các nút bên phải -->
                    <!-- 20/11/2026 người dùng: nút "N vấn đề" xuống hàng này (trước là hàng chip dưới ô Phiên), rê chuột hiện tooltip;
                         thanh trạng thái đứng trước nó -->
                    <ThanhTrangThai :tk="tk" />
                    <ChipVanDe :issues="dong._issues" :da-lam="daLamDong" :cung-lam="cungHoSo" />
                    <span class="flex-1" />
                    <UTooltip :text="kieuBang === 'doc' ? 'Bảng ngang — mỗi dòng hồ sơ một hàng' : 'Bảng dọc — mỗi dòng hồ sơ một cột, mỗi cột Excel một hàng'">
                      <UButton :icon="bieuTuong(kieuBang === 'doc' ? 'table_rows' : 'view_column')" color="neutral" variant="outline" size="sm"
                               :aria-label="kieuBang === 'doc' ? 'Bảng ngang' : 'Bảng dọc'" @click="doiKieuBang" />
                    </UTooltip>
                    <!-- 19/11/2026 người dùng: ba nút chỉ biểu tượng, tên ở tooltip -->
                    <!-- như nút ＋ Thêm dòng + ô số của lưới Nhập đơn: dòng mới chép cột người của dòng đang mở, cột thửa trống (GCN nhiều thửa) -->
                    <div class="flex items-center gap-1">
                      <UTooltip :text="`Thêm dòng — thêm cuối hồ sơ: chép cột người của dòng ${dong._id}, tờ / thửa và cột thửa để trống`" :kbds="['alt', 'n']">
                        <UButton :icon="bieuTuong('add')" aria-label="Thêm dòng" color="neutral" variant="outline" size="sm" :loading="themLuoi.dang.value" @click="themNDong" />
                      </UTooltip>
                      <UInput v-model="soThemO" type="number" min="1" :max="SO_THEM_MAX" size="sm" class="w-16" :aria-label="NHAN_SO_THEM"
                              :title="NHAN_SO_THEM" @keydown.enter.prevent="themNDong" />
                    </div>
                    <UTooltip text="Đồng bộ thửa — chép các cột thửa từ dòng đầu của mỗi thửa (cùng tờ T + thửa U) sang các dòng cùng thửa" :kbds="['alt', 's']">
                      <UButton aria-label="Đồng bộ thửa" :icon="bieuTuong('swap_vert')" color="neutral" variant="outline" size="sm" :disabled="!coNhomThua"
                               @click="dongBo" />
                    </UTooltip>
                    <UTooltip text="Lưu, Đã kiểm cả hồ sơ — lưu mọi dòng, đặt Đã kiểm (dòng Loại bỏ giữ nguyên)" :kbds="['meta', 'enter']">
                      <UButton aria-label="Lưu, Đã kiểm cả hồ sơ" :icon="bieuTuong('save')" color="primary" size="sm" :loading="luuBang.dang.value"
                               @click="luuBang.chay()" />
                    </UTooltip>
                  </div>
                  <UAlert v-for="(c, i) in cauLechThua" :key="`lt${i}`" color="warning" variant="subtle" :icon="bieuTuong('warning')"
                          :description="`${c} Bấm Đồng bộ thửa để chép từ dòng đầu, hoặc sửa tay.`" />
                  <LuoiHoSo ref="luoi" nho-rong="gtdd_rs_rong" :doc="kieuBang === 'doc'" :cot="cotLuoi" :dong="dsBang" :khoa-o="khoaOLuoi" :o-canh="oLechLuoi" :da-sua="daSuaLuoi" :dau-sua="dauSuaLuoi" :co-lich-su="coLichSu" @sua="suaLuoi" @chon="chonO" @lich-su="xemLichSu"
                            @them="id => themLuoi.chay(id, 1)" @xoa="xoaODong" />
                  <UModal v-model:open="moHoiXoa" :title="hoiXoa.length > 1 ? `Xóa ${hoiXoa.length} dòng?` : 'Xóa dòng?'" :ui="{ content: 'max-w-md' }">
                    <template #body>
                      <div v-if="hoiXoa.length" class="flex flex-col gap-3 text-sm">
                        <p>Xóa hẳn khỏi bảng rà soát:</p>
                        <ul class="max-h-48 list-disc overflow-auto pl-5">
                          <li v-for="r in hoiXoa" :key="r._id"><strong>{{ r._id }}</strong> — {{ (r.H as string) || '(chưa có tên)' }}</li>
                        </ul>
                        <UAlert v-for="(c, i) in boQuaXoa" :key="`bq${i}`" color="warning" variant="subtle" :description="`Không xóa: ${c}`" />
                        <p class="text-xs text-[var(--gtdd-chu-phu)]">Chỉ dùng cho dòng trùng / thêm thừa — dòng xóa không vào báo cáo Bước 5; muốn giữ dấu vết thì đặt Loại bỏ. Ô đang gõ dở của các dòng này mất theo.</p>
                        <div class="flex justify-end gap-2">
                          <UButton label="Thôi" color="neutral" variant="ghost" @click="hoiXoa = []" />
                          <UButton :label="hoiXoa.length > 1 ? `Xóa ${hoiXoa.length} dòng` : 'Xóa dòng này'" color="error" :loading="xoaLuoi.dang.value"
                                   @click="xoaLuoi.chay()" />
                        </div>
                      </div>
                    </template>
                  </UModal>
                </div>
                <div v-else class="flex h-full min-h-0 flex-col gap-2">
                  <!-- chế độ Form không có hàng nút Bảng ngang: thanh trạng thái + nút vấn đề đứng riêng một hàng đầu khung trái -->
                  <div class="flex flex-wrap items-center gap-2">
                    <ThanhTrangThai :tk="tk" />
                    <ChipVanDe :issues="dong._issues" :da-lam="daLamDong" :cung-lam="cungHoSo" />
                  </div>
                  <div ref="khungForm" class="min-h-0 flex-1 overflow-auto rounded-xl border border-[var(--gtdd-vien)]">
                    <FormDong v-model:nhap="nhap" :dong="dong" :bo-cuc="dong.la_dong_don ? bang.bo_cuc.don : bang.bo_cuc.thuong" :ten-cot="bang.ten_cot"
                              :goi-y="bang.goi_y" :dang="luu.dang.value" :xung-dot="xdHien" :dau="dauDong" @tieu-diem="toiO" @luu="bamLuu" />
                  </div>
                </div>
              </template>
              <template #phai>
                <ImageViewer ref="xem" :trang="anh.trang" :vi-tri="anh.vi_tri" :id-dong="(dongAnh ?? dong)._id" :id-ho-so="dong._ma_ho_so" :loi="anh.loi"
                             :khoa-nho="`gtdd_viewer:${bang.phien}/${bang.bang}`" />
              </template>
            </SplitPane>
          </template>
        </template>
      </template>
      <KhungCho v-else-if="dangTai" kieu="chia" cau="Đang đọc bảng rà soát…" />
      <BaoCaoTrungTam v-if="bang && bang.phien_id !== undefined && diaBanTt !== null" v-model:open="moBaoCao" :dia-ban-id="diaBanTt"
                      :phien-id="bang.phien_id" :phien="bang.phien" :bang="bang.bang" :chua-kiem="tk.chua" />
      <LichSu v-if="coLichSu && lichSuCua" v-model:open="moLichSu" :tieu-de="`Lịch sử — ${lichSuCua.maDong}`" :pham-vi="phamViLichSu"
              :khoi-phuc="khoiPhuc" />
      <template v-if="bang">
        <ChiaPhien v-model:open="moChia" :phien="bang.phien" :bang="bang.bang" :nguon="nguonChiaGop" />
        <GopBang v-model:open="moGop" :phien="bang.phien" :bang="bang.bang" :nguon="nguonChiaGop" @xong="sauGop" />
      </template>
    </template>
    <KhungCho v-else kieu="chia" cau="Đang đọc danh sách phiên…" />
  </div>
</template>
