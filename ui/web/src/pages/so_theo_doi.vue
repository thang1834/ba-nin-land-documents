<script setup lang="ts">
// Trang Sổ theo dõi (05-ra-soat-so-theo-doi.md phần Sổ, đã xoá 17/12/2026 + "Bổ sung sau soát" D.2) trên máy chủ trung tâm (sổ trong CSDL chung, lưu theo
// từng dòng — components/so_theo_doi/nguon.ts; 16/11/2026: dòng người khác vừa sửa tự hiện; thửa của phiên Bước 1 vào sổ nhờ Bước 2 máy chủ tự chạy sau Bước 1 phân loại — không có nút;
// 17/11/2026: cột Xem hồ sơ — bấm ô Xem là mở hộp xem PDF của hồ sơ trong kho tệp máy chủ, XemHoSo.vue).
// Lọc / tìm / phân trang 500 dòng ở máy chủ; bảng sửa được theo Mã tờ-thửa (EditableGrid); đệm ô chưa lưu giữ ở trình duyệt theo SHEET
// (B15) — sống qua lọc, ô Tìm, đổi trang, sổ bị ghi ngoài, F5 (18/11/2026); mất khi Lưu xong, ↻ Đọc lại hoặc đóng tab. Lọc áp trên giá trị ĐÃ
// LƯU (ô đang sửa không làm dòng rời / vào bộ lọc). Kết quả lần lưu ở lại tới khi sửa tiếp. Nút Lưu nằm trong dải "Còn N thửa chưa
// lưu" phía TRÊN bảng (Ctrl+Enter / ⌘+Enter = Lưu); ↻ Đọc lại khi còn ô chưa lưu thì hỏi lại trước khi bỏ (12/11/2026).
// 18/11/2026 (công việc trơn chu hơn): bộ lọc / trang / cột sắp nằm trên địa chỉ (?sheet=&gcn=&don=&tim=&canh_bao=&trang=&sap=&giam=) và
// nhớ trong phiên của tab — F5, rời trang rồi quay lại vẫn còn; đệm ô chưa lưu nhớ trong phiên của tab theo người đăng nhập + địa bàn
// (dem-nho.ts; 28/11/2026: bản của người khác / quá 24 giờ không nạp, đăng xuất / hết phiên thì bỏ)
// — F5 / rời trang rồi quay lại thì khôi phục (ô mà sổ đã đổi khác giá trị gốc bỏ), báo "Đã khôi phục n ô chưa lưu"; Ctrl/⌘ S = Lưu
// (sổ phím tắt chung api/phim-trang.ts — hộp ? liệt kê cả phím của bảng).
// 20/11/2026: ô Xem theo (Cả xã / Thôn / Thôn cũ — quy tắc Tách theo thôn của Bước 1) mở bảng tổng hợp từng thôn
// (TongHopThon.vue: số thửa, đã nộp GCN/GT, đã nộp đơn, còn thiếu) và ô Thôn lọc bảng thửa; nút Mở trên Google Sheets + Chia sẻ (Sheet
// cố định "Sổ theo dõi theo thôn" của địa bàn — ChiaSeSheet.vue). Xem theo / Thôn nằm trên địa chỉ (?theo=&thon=) như các ô lọc khác.
// 21/11/2026: ô tích Một trong hai (hiện khi cả hai ô Hồ sơ GCN/GT, Đơn ĐKĐĐ cùng lọc; ?hoac=) — khớp một trong hai ô thay vì cả hai:
// Đã nộp + Đã nộp = thửa đã thu ít nhất một loại hồ sơ (tracker_io.khop_loc_nop).
// 29/11/2026 (UX-6): dưới 640 px các ô lọc hai ô một hàng; màn cảm ứng nút biểu tượng 40 px. Bảng cuộn ngang trong khung (UTable).
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useHoiRoiTrang } from '../components/chung/hoi-roi-trang'
import { LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { useDiaBanTt } from '../api/dia-ban-tt'
import { useBatPhim, usePhimTrang } from '../api/phim-trang'
import { hienPhim, khop, PHIM_SO_THEO_DOI as KS, PHIM_SO_THEO_DOI_BANG as KB } from '../api/bang-phim'
import { thongBao } from '../api/thong-bao'
import { trangThai } from '../api/trang-thai'
import { capXaDangChon, web } from '../api/web'
import { bieuTuong } from '../bieu-tuong'
import EditableGrid, { type CotSua } from '../components/chung/EditableGrid.vue'
import HopThongBao from '../components/chung/HopThongBao.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import HangDiaBanTt from '../components/chung/HangDiaBanTt.vue'
import Paginator from '../components/chung/Paginator.vue'
import { chuCaXa, chuThon, chuThonNho } from '../components/chung/cap-don-vi'
import { boDoiGoc, docDemNho, ghiDemNho, soO } from '../components/chung/dem-nho'
import { boTrungSo, datO, dongPhu, kiemQuyTac, thanGui, xongLuu, type DemSua } from '../components/chung/dem-sua'
import { moGhiNho } from '../components/chung/nho-nguoi'
import { cungQuery, docPhien, ghepQuery, ghiPhien, locSangQuery, locTuQuery } from '../components/chung/nho-phien'
import LichSu from '../components/lich_su/LichSu.vue'
import { phamViDiaBan, type PhamVi } from '../components/lich_su/lich-su'
import ChiaSeSheet from '../components/so_theo_doi/ChiaSeSheet.vue'
import TongHopThon from '../components/so_theo_doi/TongHopThon.vue'
import XemHoSo from '../components/so_theo_doi/XemHoSo.vue'
import { apSuKienDong, doiMaHoSo, sheetSo, taoNguonTrungTam, type Dong, type KetQua, type SuKienSo, type TrangSo } from '../components/so_theo_doi/nguon'

const KHOA = 'Mã tờ-thửa'
const MO = 'Mở hồ sơ'                          // khóa cột của sổ (máy chủ trả `_mo`)
const XEM = 'Xem hồ sơ'                         // tên cột hiện (hồ sơ trong kho tệp của máy chủ: xem PDF)
const LS = 'Lịch sử'                            // cột nút mở lịch sử của thửa (23/11/2026)
const LOC_NOP = ['(tất cả)', 'Đã nộp', 'Chưa nộp']

const loi = ref('')
const so = ref<TrangSo | null>(null)
const dangTai = ref(false)
const loc = reactive({ sheet: '', gcn: LOC_NOP[0]!, don: LOC_NOP[0]!, hoac: false, tim: '', canhBao: false, theo: '', thon: '' })
const trang = ref(1)
const sapTheo = ref<{ cot: string; giam: boolean } | null>(null)      // cột đang sắp (bấm tiêu đề cột) — hàm sap() bên dưới
const demTheoSheet = reactive<Record<string, DemSua>>(Object.create(null))   // object không prototype: sheet tên '__proto__' vẫn là khóa riêng
const ketQua = ref<KetQua | null>(null)
const loiLuu = ref<LoiApi | null>(null)          // lỗi Lưu đứng tới lần sửa / lưu sau (bản cũ st.error đứng)

// địa bàn trên máy chủ trung tâm theo ô Địa bàn làm việc (api/dia-ban-tt.ts)
const db = useDiaBanTt()
const nguon = taoNguonTrungTam(() => db.tt.diaBanId)
/** Cả hai ô Hồ sơ GCN/GT, Đơn ĐKĐĐ đang lọc — mới hiện / áp ô tích Một trong hai. */
const haiOLoc = computed(() => loc.gcn !== LOC_NOP[0] && loc.don !== LOC_NOP[0])
const sheetHien = computed(() => so.value?.sheet ?? loc.sheet)
// eslint-disable-next-line vue/no-side-effects-in-computed-properties -- tạo sẵn bộ đếm trống của sheet lần đầu xem, có chủ đích
const dem = computed<DemSua>(() => (demTheoSheet[sheetHien.value] ??= {}))
const soChuaLuu = computed(() => Object.keys(dem.value).length)

// 18/11/2026: bộ lọc / trang / cột sắp ↔ địa chỉ (?…) + nhớ trong phiên của tab. Mở trang: địa chỉ có khóa nào thì theo địa chỉ, không thì
// theo lần xem trước trong tab (bấm mục Sổ theo dõi ở thanh bên vẫn về đúng chỗ đang xem). Ghi bằng router.replace (không thêm lịch sử);
// so route.path: lúc rời trang địa chỉ đã là của trang khác, không ghi sang đó.
const LOC_MAC_DINH = { sheet: '', gcn: LOC_NOP[0]!, don: LOC_NOP[0]!, hoac: false, tim: '', canh_bao: false, trang: 1, sap: '', giam: false, theo: '', thon: '' }
type BoLocSo = typeof LOC_MAC_DINH
const NHO_LOC = 'gtdd_so_loc'
const route = useRoute()
const router = useRouter()
const duongTrang = route.path
function locHien(): BoLocSo {
  return { sheet: loc.sheet, gcn: loc.gcn, don: loc.don, hoac: loc.hoac, tim: loc.tim, canh_bao: loc.canhBao, trang: trang.value,
    sap: sapTheo.value?.cot ?? '', giam: !!sapTheo.value?.giam, theo: loc.theo, thon: loc.thon }
}
function apLoc(x: Partial<BoLocSo>) {
  if (x.sheet !== undefined) loc.sheet = x.sheet
  if (x.gcn !== undefined && LOC_NOP.includes(x.gcn)) loc.gcn = x.gcn
  if (x.don !== undefined && LOC_NOP.includes(x.don)) loc.don = x.don
  if (x.hoac !== undefined) loc.hoac = x.hoac
  if (x.tim !== undefined) loc.tim = x.tim
  if (x.canh_bao !== undefined) loc.canhBao = x.canh_bao
  if (x.trang !== undefined) trang.value = x.trang
  if (x.sap) sapTheo.value = { cot: x.sap, giam: !!x.giam }
  if (x.theo !== undefined) loc.theo = x.theo
  if (x.thon !== undefined) loc.thon = x.thon
}
apLoc(locTuQuery(route.query, LOC_MAC_DINH) ?? locTuQuery(docPhien<Record<string, unknown>>(NHO_LOC), LOC_MAC_DINH) ?? {})
// 28/11/2026 (Ctrl K — tìm toàn cục): đang ở trang mà địa chỉ đổi từ ngoài (chọn một thửa ở bảng lệnh: ?sheet=&tim=) → bộ lọc về mặc
// định rồi theo địa chỉ; lần trang tự ghi bộ lọc lên địa chỉ thì như nhau, không làm gì
watch(() => route.query, q => {
  const moi = route.path === duongTrang ? locTuQuery(q, LOC_MAC_DINH) : null
  if (moi && !cungQuery(locSangQuery({ ...LOC_MAC_DINH, ...moi }, LOC_MAC_DINH), locSangQuery(locHien(), LOC_MAC_DINH))) apLoc({ ...LOC_MAC_DINH, ...moi })
})
watch(() => locSangQuery(locHien(), LOC_MAC_DINH), q => {
  ghiPhien(NHO_LOC, q)
  if (route.path !== duongTrang) return
  const moi = ghepQuery(route.query, q, LOC_MAC_DINH)
  if (!cungQuery(moi, route.query)) void router.replace({ query: moi as Record<string, string> })
}, { immediate: true })

// 18/11/2026: đệm ô chưa lưu ↔ sessionStorage của tab, theo người đăng nhập + địa bàn. `ncDem` = ngữ cảnh mà đệm đang mang (null: chưa
// đọc lại từ bản nhớ — chưa ghi, để lần xóa đệm khi đổi địa bàn không xóa bản nhớ của địa bàn mới trước khi đọc nó).
moGhiNho()
const nguoiDem = web.email                          // chụp lúc dựng trang: lượt ghi bắn muộn vẫn mang đúng người đã sửa
let ncDem: string | null = null
const nhoDuoc = ref(true)                           // trình duyệt chặn lưu: rời trang lại hỏi như cũ (đệm sẽ mất)
const khoaNc = () => `tt:${db.tt.diaBanId ?? ''}`
watch(demTheoSheet, () => { if (ncDem !== null) nhoDuoc.value = ghiDemNho(nguoiDem, ncDem, demTheoSheet) }, { deep: true })
function boDem() {
  ncDem = null
  for (const k of Object.keys(demTheoSheet)) delete demTheoSheet[k]
}
/** Sổ của ngữ cảnh mới vừa đọc xong: đọc lại đệm đã nhớ, bỏ ô của các dòng đang hiện mà sổ đã đổi khác giá trị gốc, báo số ô. */
function khoiPhucDem(d: TrangSo) {
  const nc = khoaNc()
  if (ncDem === nc) return
  const nho = docDemNho(nguoiDem, nc)
  for (const [s, dm] of Object.entries(nho)) demTheoSheet[s] = dm
  const bo = nho[d.sheet] ? boDoiGoc(demTheoSheet[d.sheet]!, d.dong, KHOA) : 0
  ncDem = nc
  const n = soO(demTheoSheet)
  if (n) thongBao(`Đã khôi phục ${n} ô chưa lưu${bo ? ` — bỏ ${bo} ô vì sổ đã đổi khác lúc bạn sửa` : ''}`, bo ? 'warning' : 'success')
  else if (bo) thongBao(`Bỏ ${bo} ô chưa lưu vì sổ đã đổi khác lúc bạn sửa`, 'warning')
}

// 16/11/2026 — máy chủ trung tâm: nghe luồng sự kiện từ con trỏ của lần đọc đầu. Dòng người khác vừa sửa thay tại chỗ (ô mình đang
// sửa dở vẫn nằm trong đệm, lúc lưu máy chủ tự gộp theo ô); sổ đổi cả loạt (Bước 2 / Bước 5 vừa chạy) thì đọc lại trang sau 300 ms.
// Luồng đứt thì hiện nhãn, tự nối lại.
const matTrucTiep = ref(false)
const xemHoSo = ref<number | null>(null)          // id dòng đang mở hộp Xem hồ sơ (máy chủ trung tâm)
let dungNghe: (() => void) | null = null
let henDocLai: ReturnType<typeof setTimeout> | undefined
function nhanSuKien(sk: SuKienSo) {
  if (sk.kieu === 'dong') {
    const s = so.value
    const cu = s?.dong.find(d => Number(d.id) === Number(sk.dong.id))
    if (!s || !apSuKienDong(s, sk)) return
    boTrungSo(demTheoSheet[s.sheet] ??= {}, s.dong, KHOA)
    if (!cu || !doiMaHoSo(cu, sk.dong, s.cot_mo)) return        // mã hồ sơ của dòng đổi: đọc lại trang để biết máy chủ có hồ sơ mới không
  }
  clearTimeout(henDocLai)
  henDocLai = setTimeout(() => void napLai(), 300)
}
function batNghe(d: TrangSo) {
  if (dungNghe || !nguon.nghe || d.su_kien_id === undefined) return
  dungNghe = nguon.nghe(d.su_kien_id, nhanSuKien, co => { matTrucTiep.value = !co })
}
function tatNghe() {
  dungNghe?.()
  dungNghe = null
  matTrucTiep.value = false
  clearTimeout(henDocLai)
  xemHoSo.value = null                               // đổi địa bàn / rời trang: đóng hộp Xem hồ sơ của sổ cũ
}

let lanGoi = 0
async function napLai() {
  const lan = ++lanGoi
  dangTai.value = true
  try {
    await db.napDiaBan()
    const d = await nguon.doc({ sheet: loc.sheet, gcn: loc.gcn, don: loc.don, hoac: haiOLoc.value && loc.hoac, tim: loc.tim, canhBao: loc.canhBao, trang: trang.value,
      sap: sapTheo.value?.cot, giam: sapTheo.value?.giam, theo: loc.theo, thon: loc.thon })
    if (lan !== lanGoi) return                         // đã có yêu cầu mới hơn (gõ Tìm nhanh)
    so.value = d
    batNghe(d)
    khoiPhucDem(d)
    boTrungSo(demTheoSheet[d.sheet] ??= {}, d.dong, KHOA)        // ô sổ đã mang đúng giá trị đang gõ → rời đệm (D.161)
    trang.value = d.trang
    loc.sheet = d.sheet
    loi.value = ''
  } catch (e) {
    if (lan !== lanGoi) return
    // sheet / cột sắp lấy từ địa chỉ hay lần xem trước mà sổ không có (sổ khác, địa chỉ gõ tay): bỏ lựa chọn đó rồi đọc lại
    const truong = e instanceof LoiApi ? e.than.truong : undefined
    if (truong === 'sap' && sapTheo.value) { sapTheo.value = null; void napLai(); return }
    if (truong === 'sheet' && loc.sheet) { loc.sheet = ''; return }     // watch bộ lọc đọc lại từ trang 1
    if (truong === 'theo' && loc.theo) { loc.theo = ''; loc.thon = ''; return }      // địa bàn chưa khai tờ thôn / thôn cũ
    if (truong === 'thon' && loc.thon) { loc.thon = ''; return }      // thôn không còn trong danh sách (địa bàn khác, thôn đổi tên)
    so.value = null
    loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được sổ — tải lại trang (F5).'
  } finally {
    if (lan === lanGoi) dangTai.value = false
  }
}

// Đổi ngữ cảnh: sổ khác — bỏ đệm (đệm của địa bàn cũ không bao giờ được gửi sang địa bàn mới; máy chủ cũng chặn bằng 409)
// (18/11/2026: lần chạy đầu khi mở trang giữ sheet / trang lấy từ địa chỉ hay lần xem trước)
watch(() => trangThai.lanDoiNguCanh, (_m, cu) => {
  tatNghe()
  ketQua.value = null
  loiLuu.value = null
  if (cu !== undefined) {
    boDem()                                        // đệm của địa bàn cũ vẫn nằm trong bản nhớ của nó — quay lại địa bàn đó thì khôi phục
    loc.sheet = ''                                 // địa bàn mới có thể không có sheet HỒ SƠ OCR: về sheet đầu của sổ mới
    loc.thon = ''                                  // thôn của địa bàn khác
    trang.value = 1
  }
  void napLai()
}, { immediate: true })

// Đổi địa bàn trên máy chủ: sổ khác hẳn — bỏ đệm, kết quả, bộ lọc sheet, cách sắp
function sauDoiDiaBan() {
  tatNghe()
  boDem()
  ketQua.value = null
  loiLuu.value = null
  sapTheo.value = null
  loc.canhBao = false
  loc.sheet = ''
  loc.thon = ''
  trang.value = 1
  so.value = null
  void napLai()
}
async function thuLai() {
  await db.hoiLaiApp()
  await napLai()
}

// Đổi sheet / lọc / Tìm / ô tích → về trang 1 (D.186). Ô Tìm chờ 300 ms sau phím cuối.
let hen: ReturnType<typeof setTimeout> | undefined
watch(() => [loc.sheet, loc.gcn, loc.don, loc.hoac, loc.canhBao, loc.theo, loc.thon], (m, c) => {
  if (m[0] !== c[0] && so.value?.sheet === m[0]) return     // sheet do chính máy chủ trả về (lần nạp đầu)
  trang.value = 1
  void napLai()
})
watch(() => loc.tim, () => {
  clearTimeout(hen)
  hen = setTimeout(() => { trang.value = 1; void napLai() }, 300)
})
// 13/11/2026 (bảng dùng chung): bấm tiêu đề cột → sắp ở máy chủ trên cả sổ đã lọc (tăng → giảm → thứ tự trong sổ), về trang 1
function sap(cot: string) {
  const s = sapTheo.value
  sapTheo.value = s?.cot !== cot ? { cot, giam: false } : !s.giam ? { cot, giam: true } : null
  trang.value = 1
  void napLai()
}
function sangTrang(p: number) {
  trang.value = p
  void napLai()
}

// ---------------------------------------------------------------- bảng
const cot = computed<CotSua[]>(() => {
  if (!so.value) return []
  return [
    // cột Xem hồ sơ (hồ sơ nằm trong kho tệp của máy chủ — xem PDF)
    { khoa: MO, nhan: XEM, rieng: true, ghim: true, rong: 78, goiY: 'Bấm để xem hồ sơ của dòng' },
    { khoa: LS, nhan: LS, rieng: true, rong: 66, goiY: 'Ai sửa ô nào của thửa, lúc nào' },
    // cột STT của file sổ không hiện: bảng có cột STT riêng (số dòng đang hiện — 13/11/2026), file giữ nguyên
    ...so.value.cot.filter(c => c.ten !== 'STT').map(c => ({ khoa: c.ten, nhan: c.ten, sua: c.sua, luaChon: c.lua_chon, anSan: c.an_san })),
  ]
})

function sua(khoa: string, c: string, moi: string, dong: Record<string, unknown>) {
  if (khoa === '') return                          // dòng không có Mã tờ-thửa: lưới đã khóa ô, không nhận sửa (11/11/2026)
  datO(dem.value, khoa, dong, c, moi)
  ketQua.value = null                              // kết quả lần lưu trước ở lại tới khi sửa tiếp (D.196)
  loiLuu.value = null
}

// lịch sử của một thửa (chỉ xem): khung Lịch sử dùng chung
const lichSuThua = ref<{ ten: string; phamVi: PhamVi[] } | null>(null)
const moLichSu = ref(false)
function xemLichSu(d: Dong) {
  const ma = String(d[KHOA] ?? ''), id = db.tt.diaBanId
  if (!ma || id === null) return
  lichSuThua.value = { ten: ma, phamVi: phamViDiaBan(id, { loai: 'theo_doi', ma, tab: sheetHien.value }) }
  moLichSu.value = true
}

// ---------------------------------------------------------------- lưu
const dsChuaLuu = computed(() => Object.keys(dem.value))
const canhBaoQuyTac = computed(() => Object.entries(dem.value).map(([k, d]) => [k, kiemQuyTac(dongPhu(d))] as const).filter(x => x[1]))
const loiGiaTri = computed(() => {
  const ds: string[] = []
  const theoTen = Object.fromEntries((so.value?.cot ?? []).map(c => [c.ten, c]))
  for (const [k, d] of Object.entries(dem.value)) {
    for (const [c, o] of Object.entries(d.o)) {
      const cm = theoTen[c]
      if (!cm?.sua) ds.push(`${k}: cột "${c}" không được sửa trên web`)
      else if (cm.lua_chon && o.moi && !cm.lua_chon.includes(o.moi)) ds.push(`${k}: "${c}" phải là một trong [${cm.lua_chon.map(x => `'${x}'`).join(', ')}]`)
    }
  }
  return ds
})

const luu = useHanhDong(async () => {
  const sheet = sheetHien.value
  // chụp lúc bấm: ô sửa tiếp trong lúc chờ (lưu sổ lớn 10–20 s) không bị bỏ
  const chup: DemSua = Object.fromEntries(Object.entries(dem.value).map(([k, d]) => [k, { dong: d.dong, o: { ...d.o } }]))
  const daGui = thanGui(chup)
  loiLuu.value = null
  try {
    const kq = await nguon.luu(sheet, chup)
    xongLuu(demTheoSheet[sheet] ??= {}, daGui, new Set(kq.ghi.map(([k, c]) => `${k}|${c}`)))
    ketQua.value = kq
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi' && e.ma !== 'dang_gui') loiLuu.value = e
    throw e
  }
  await napLai()
}, { imLang: true })
// ô bị ghi ngoài (409 doi_ngoai) tô đỏ trên bảng
const oLoi = computed(() => new Set(((loiLuu.value?.than.doi_ngoai as [string, string][] | undefined) ?? []).map(([k, c]) => `${k}|${c}`)))

// 12/11/2026: sheet còn ô chưa lưu thì bấm ↻ chỉ mở hộp hỏi lại — trước đó đệm bị bỏ ngay, cảnh báo chỉ nằm trong tooltip
const moDocLai = ref(false)
function bamDocLai(mo: boolean) {
  if (mo && !soChuaLuu.value) void docLai.chay()   // không có gì để mất: đọc lại ngay như cũ
  else moDocLai.value = mo
}
const docLai = useHanhDong(async () => {
  moDocLai.value = false
  await nguon.docLai()
  demTheoSheet[sheetHien.value] = {}
  ketQua.value = null
  await napLai()
})

// Tải lại / đóng tab khi còn ô chưa lưu: trình duyệt hỏi lại (F5 thì đệm khôi phục từ bản nhớ của tab; đóng tab thì mất)
const conDem = () => Object.values(demTheoSheet).reduce((n, d) => n + Object.keys(d).length, 0)
function canhBaoRoi(e: BeforeUnloadEvent) {
  if (conDem()) e.preventDefault()
}
// chuyển trang trong ứng dụng khi còn ô chưa lưu: từ 18/11/2026 đệm nhớ trong phiên của tab, quay lại trang là khôi phục — chỉ hỏi lại
// khi trình duyệt chặn lưu (đệm sẽ mất)
useHoiRoiTrang(() => {
  const n = conDem()
  return n && !nhoDuoc.value ? `Còn ${n} thửa chưa lưu ở Sổ theo dõi — trình duyệt không cho nhớ, rời trang thì các ô này mất.` : ''
})
// 12/11/2026: Ctrl+Enter (⌘+Enter) = Lưu vào sổ theo dõi như trang Rà soát OCR; 18/11/2026 thêm Ctrl/⌘ S (sổ phím chung). Nhả ô đang
// gõ trước để giá trị của nó vào đệm (ô lưới chỉ ghi khi rời ô).
function nhaO() {
  const o = document.activeElement
  if (o instanceof HTMLElement && o.closest('.gtdd-luoi')) o.blur()
}
function phim(e: KeyboardEvent) {
  if (!khop(e, KS.luu_enter)) return
  nhaO()
  if (!soChuaLuu.value || loiGiaTri.value.length) return
  e.preventDefault()
  void luu.chay()
}
function luuPhim() {
  nhaO()
  if (loiGiaTri.value.length) thongBao('Còn ô sai giá trị — sửa xong mới lưu được.', 'warning')
  else if (soChuaLuu.value) void luu.chay()
  else thongBao('Không có ô nào chưa lưu ở sheet này.', 'info', 3)
}
usePhimTrang(() => [
  { nhan: 'Lưu vào sổ theo dõi', kbds: KS.luu, luu: true, chay: luuPhim, icon: bieuTuong('save') },
  { nhan: 'Lưu vào sổ theo dõi (cũng được)', kbds: KS.luu_enter },
  { nhan: 'Xuống ô cùng cột ở dòng dưới (hoặc ↓)', kbds: KB.xuong, nhom: 'Bảng' },
  { nhan: 'Lên ô cùng cột ở dòng trên (hoặc ↑)', kbds: KB.len, nhom: 'Bảng' },
  { nhan: 'Sang ô bên trái (con trỏ ở đầu ô)', kbds: KB.trai, nhom: 'Bảng' },
  { nhan: 'Sang ô bên phải (con trỏ ở cuối ô)', kbds: KB.phai, nhom: 'Bảng' },
  { nhan: 'Chép ô phía trên xuống ô đang gõ', kbds: KB.chep_tren, nhom: 'Bảng' },
  { nhan: 'Dán khối ô chép từ Excel (trải sang phải, xuống dưới)', kbds: KB.dan, nhom: 'Bảng' },
])
useBatPhim(phim)
onMounted(() => { window.addEventListener('beforeunload', canhBaoRoi) })
onBeforeUnmount(() => { window.removeEventListener('beforeunload', canhBaoRoi); clearTimeout(hen); tatNghe() })

const luaChonSheet = computed(() => (so.value?.sheets ?? []).map(s => ({ label: s.nhan, value: s.ma })))

// ---------------------------------------------------------------- xem theo thôn, Google Sheet (20/11/2026, máy chủ trung tâm)
const CA_XA = 'ca_xa'                              // ô chọn không nhận giá trị rỗng: "Cả xã" = không xem theo thôn
const TAT_CA_THON = LOC_NOP[0]!
const thon = computed(() => chuThon(capXaDangChon()))           // 'Thôn' / 'TDP' theo cấp địa bàn (27/11/2026)
const thonNho = computed(() => chuThonNho(capXaDangChon()))
const caXa = computed(() => chuCaXa(capXaDangChon()))                   // 'cả xã' / 'cả phường'
const luaChonTheo = computed(() => [{ label: caXa.value[0]!.toUpperCase() + caXa.value.slice(1), value: CA_XA }, { label: thon.value, value: 'thon' },
  ...(so.value?.co_thon_cu ? [{ label: 'Thôn cũ', value: 'thon_cu' }] : [])])
const theoChon = computed({
  get: () => loc.theo || CA_XA,
  set: (v: string) => { loc.theo = v === CA_XA ? '' : v; loc.thon = '' },
})
const luaChonThon = computed(() => [TAT_CA_THON, ...(so.value?.nhom_thon ?? []).map(n => n.ten)])
const thonChon = computed({ get: () => loc.thon || TAT_CA_THON, set: (v: string) => { loc.thon = v === TAT_CA_THON ? '' : v } })
/** Bấm số Còn thiếu của một thôn: chỉ thửa của thôn đó chưa nộp hồ sơ GCN/GT và chưa nộp đơn ĐKĐĐ. */
function xemThieu(ten: string) {
  loc.thon = ten
  loc.gcn = 'Chưa nộp'
  loc.don = 'Chưa nộp'
  loc.hoac = false
}
const hopChiaSe = ref(false)
const moSheet = useHanhDong(async () => {
  const id = db.tt.diaBanId
  if (id === null) return
  const tab = window.open('', '_blank')                  // mở thẻ ngay lúc bấm (sau await trình duyệt chặn cửa sổ bật lên)
  try {
    const { url } = await sheetSo(id).mo()
    if (tab) tab.location.href = url
    else window.open(url, '_blank', 'noopener')
  } catch (e) {
    tab?.close()
    throw e
  }
})
</script>

<template>
  <div class="flex flex-col gap-4">

    <HangDiaBanTt :co-loi="!!loi" @doi="sauDoiDiaBan" @thu-lai="thuLai">
      <UBadge v-if="db.tt.diaBanId !== null && matTrucTiep" label="Mất kết nối — đang nối lại" :icon="bieuTuong('doc_lai')"
              color="warning" variant="subtle" />
    </HangDiaBanTt>
    <HopThongBao v-if="loi" :muc="loi.startsWith('Chưa có sổ') ? 'warning' : 'error'" :cau="loi" />
    <KhungCho v-else-if="!so && dangTai" loc :dong="12" cau="Đang đọc sổ…" />

    <template v-if="so">
      <UAlert v-if="so.canh_bao_cau_truc" color="warning" variant="subtle" :icon="bieuTuong('warning')" :description="so.canh_bao_cau_truc" />

      <!-- kết quả lần lưu trước: ở lại tới khi sửa tiếp -->
      <div v-if="ketQua" class="flex flex-col gap-2">
        <UAlert v-if="ketQua.cau" color="success" variant="subtle" :icon="bieuTuong('check_circle')" :description="ketQua.cau" />
        <UAlert v-for="(x, i) in ketQua.xung_dot" :key="`xd${i}`" color="warning" variant="subtle"
                :description="`${x.khoa} — &quot;${x.cot}&quot;: ${x.ly_do}${x.hien_tai !== undefined ? ` (giờ là &quot;${x.hien_tai}&quot;)` : ''} — không ghi đè, xem lại rồi sửa.`" />
        <UAlert v-if="ketQua.khong_co.length" color="error" variant="subtle"
                :description="`Không còn trong sổ (ai đó đã xóa dòng?): ${ketQua.khong_co.join(', ')}`" />
        <UAlert v-for="(c, i) in ketQua.canh_bao" :key="`cb${i}`" color="warning" variant="subtle" :description="c" />
      </div>

      <!-- hàng lọc -->
      <div class="flex flex-wrap items-end gap-3">
        <UFormField v-if="so.sheets.length > 1" class="w-56 max-sm:w-[calc(var(--gtdd-khoang-50-phan-tram)-var(--gtdd-khoang-0-375-rem))]">
          <template #label>
            <UTooltip text="Hồ sơ OCR: thửa có hồ sơ mà bảng phân loại không có">
              <span>Sheet</span>
            </UTooltip>
          </template>
          <USelect v-model="loc.sheet" :items="luaChonSheet" class="w-full" />
        </UFormField>
        <UFormField v-if="so.co_thon" class="w-40 max-sm:w-[calc(var(--gtdd-khoang-50-phan-tram)-var(--gtdd-khoang-0-375-rem))]">
          <template #label>
            <UTooltip :text="`Chia thửa theo tờ bản đồ của ${thonNho} như Bước 1 Tách theo thôn`"><span>Xem theo</span></UTooltip>
          </template>
          <USelect v-model="theoChon" :items="luaChonTheo" class="w-full" />
        </UFormField>
        <UFormField v-if="loc.theo && so.nhom_thon" :label="loc.theo === 'thon_cu' ? 'Thôn cũ' : thon" class="w-56 max-sm:w-[calc(var(--gtdd-khoang-50-phan-tram)-var(--gtdd-khoang-0-375-rem))]">
          <USelect v-model="thonChon" :items="luaChonThon" class="w-full" />
        </UFormField>
        <UFormField class="w-56 max-sm:w-[calc(var(--gtdd-khoang-50-phan-tram)-var(--gtdd-khoang-0-375-rem))]">
          <template #label>
            <UTooltip text="Đã nộp: có mã hồ sơ hoặc đã thu GCN"><span>Hồ sơ GCN/GT</span></UTooltip>
          </template>
          <USelect v-model="loc.gcn" :items="LOC_NOP" class="w-full" />
        </UFormField>
        <UFormField class="w-56 max-sm:w-[calc(var(--gtdd-khoang-50-phan-tram)-var(--gtdd-khoang-0-375-rem))]">
          <template #label>
            <UTooltip text="Đã nộp: có mã đơn hoặc đã thu CCCD"><span>Đơn ĐKĐĐ</span></UTooltip>
          </template>
          <USelect v-model="loc.don" :items="LOC_NOP" class="w-full" />
        </UFormField>
        <UTooltip v-if="haiOLoc" text="Khớp ô Hồ sơ GCN/GT hoặc ô Đơn ĐKĐĐ (không cần cả hai)">
          <UCheckbox v-model="loc.hoac" label="Một trong hai" class="pb-2" />
        </UTooltip>
        <UFormField class="min-w-[var(--gtdd-o-tim-so-theo-doi-rong-toi-thieu)] flex-1">
          <template #label>
            <UTooltip text="Không cần gõ dấu">
              <span>Tìm Mã tờ-thửa / chủ / mã hồ sơ</span>
            </UTooltip>
          </template>
          <UInput v-model="loc.tim" class="w-full" />
        </UFormField>
        <UCheckbox v-model="loc.canhBao" label="Chỉ dòng có cảnh báo" class="pb-2" />
        <div class="ml-auto flex items-center gap-1">
          <template v-if="so.google_sheet">
            <UTooltip :text="`Mở sổ theo ${thonNho} trên Google Sheets`">
              <UButton :icon="bieuTuong('table_chart')" color="neutral" variant="ghost" :loading="moSheet.dang.value"
                       class="pointer-coarse:size-10 pointer-coarse:justify-center" aria-label="Mở sổ theo thôn trên Google Sheets" @click="moSheet.chay()" />
            </UTooltip>
            <UTooltip v-if="so.duoc_sua" :text="`Chia sẻ Google Sheet sổ theo ${thonNho}`">
              <UButton :icon="bieuTuong('share')" color="neutral" variant="ghost" class="pointer-coarse:size-10 pointer-coarse:justify-center" aria-label="Chia sẻ Google Sheet" @click="hopChiaSe = true" />
            </UTooltip>
          </template>
          <UPopover :open="moDocLai" @update:open="bamDocLai">
            <UTooltip text="Đọc lại sổ (bỏ ô chưa lưu)">
              <UButton :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" :loading="docLai.dang.value" class="pointer-coarse:size-10 pointer-coarse:justify-center" aria-label="Đọc lại sổ" />
            </UTooltip>
            <template #content>
              <div class="flex max-w-sm flex-col gap-3 p-4">
                <p class="text-sm text-[var(--gtdd-chu-phu)]">Sheet này còn {{ soChuaLuu }} thửa chưa lưu — đọc lại thì các ô đó mất.</p>
                <UButton :label="`Bỏ ${soChuaLuu} thửa chưa lưu và đọc lại`" color="primary" :loading="docLai.dang.value" @click="docLai.chay()" />
              </div>
            </template>
          </UPopover>
        </div>
      </div>

      <TongHopThon v-if="loc.theo && so.nhom_thon" :nhom="so.nhom_thon" :theo="loc.theo" :chon="loc.thon" :dang-tai="dangTai"
                   @chon="t => (loc.thon = t)" @thieu="xemThieu" />
      <ChiaSeSheet v-if="so.duoc_sua && db.tt.diaBanId !== null && hopChiaSe" v-model:open="hopChiaSe" :dia-ban-id="db.tt.diaBanId" />

      <!-- khối lưu, chỉ khi còn ô chưa lưu: dải báo + nút Lưu ngay trên bảng (12/11/2026 — trước đó nút nằm dưới bảng và thanh phân
           trang, thường ngoài khung nhìn, và cùng một ý "còn N thửa chưa lưu" hiện hai lần), rồi cảnh báo quy tắc, lỗi giá trị -->
      <template v-if="soChuaLuu">
        <UAlert color="warning" variant="subtle" orientation="horizontal"
                :description="`Còn ${soChuaLuu} thửa chưa lưu: ${dsChuaLuu.slice(0, 10).join(', ')}${dsChuaLuu.length > 10 ? ' …' : ''}`">
          <template #actions>
            <UTooltip text="Lưu mọi thửa chưa lưu (Ctrl + Enter cũng được)" :kbds="hienPhim(KS.luu)">
              <UButton label="Lưu vào sổ theo dõi" color="primary" :loading="luu.dang.value" :disabled="!!loiGiaTri.length" @click="luu.chay()" />
            </UTooltip>
          </template>
        </UAlert>
        <UAlert v-for="[k, c] in canhBaoQuyTac" :key="`qt${k}`" color="warning" variant="subtle" :description="`${k}: ${c}`" />
        <UAlert v-for="(e, i) in loiGiaTri" :key="`lg${i}`" color="error" variant="subtle" :description="e" />
      </template>

      <UAlert v-if="loiLuu" :color="loiLuu.status === 423 ? 'warning' : 'error'" variant="subtle" :icon="bieuTuong('error')" :description="loiLuu.loi" />
      <EditableGrid :cot="cot" :dong="so.dong" :khoa-dong="KHOA" :dem="dem" :o-loi="oLoi" nho-cot="gtdd_so_cot" :dang-tai="dangTai"
                    :stt-dau="(so.trang - 1) * so.moi_trang" :sap-theo="sapTheo" trong="Không có dòng nào khớp bộ lọc." @sua="sua" @sap="sap">
        <template #[`o-${MO}`]="{ dong }">
          <template v-if="(dong as Dong)._mo">
            <UButton v-if="(dong as Dong)._mo!.co" label="Xem" size="xs" color="neutral" variant="outline" class="mx-auto flex"
                     @click="xemHoSo = Number((dong as Dong).id)" />
            <UButton v-else label="Xem" size="xs" color="neutral" variant="outline" disabled class="mx-auto flex"
                     :title="`Chưa có hồ sơ ${(dong as Dong)._mo!.ma} (chưa OCR hoặc mã sai)`" />
          </template>
        </template>
        <template #[`o-${LS}`]="{ dong }">
          <UButton v-if="(dong as Dong)[KHOA]" :icon="bieuTuong('lich_su')" color="neutral" variant="ghost" size="xs" class="mx-auto flex"
                   :aria-label="`Lịch sử ${(dong as Dong)[KHOA]}`" @click="xemLichSu(dong as Dong)" />
        </template>
      </EditableGrid>
      <Paginator :trang="so.trang" :so-trang="so.so_trang" :cau="so.cau_dong" @update:trang="sangTrang" />
      <LichSu v-if="lichSuThua" v-model:open="moLichSu" :tieu-de="`Lịch sử — thửa ${lichSuThua.ten}`" :pham-vi="lichSuThua.phamVi" />
      <XemHoSo :dong-id="xemHoSo" @dong="xemHoSo = null" />
    </template>
  </div>
</template>
