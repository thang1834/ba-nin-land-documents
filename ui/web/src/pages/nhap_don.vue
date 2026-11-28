<script setup lang="ts">
// Trang Nhập đơn đăng ký — máy chủ trung tâm: trung_tam/routers/nhap_don.py (giấy dựng trên máy chủ — don-tt.ts: goiWeb, dungDon,
// napAnhDon; GĐ9-3). Form là trạng thái của trình duyệt (F5 = form trống); mỗi lần đổi ô,
// sau 250 ms gửi cả form lấy bản xem trước (HTML của don_dang_ky.html_don dựng từ chính file Word đã điền), bỏ kết quả của lời gọi cũ về
// muộn — logic ở components/nhap_don/don.ts. In đơn: lấy bản xem trước của ĐÚNG trạng thái form lúc bấm rồi mới gọi hộp in trên khung
// (ND-02). Đổi mẫu giữ ô đã gõ (Q9); đổi địa bàn → đặt lại địa chỉ thôn / mã loại đất theo địa bàn mới và báo (Q9, ND-04).
// PR #158: Kính gửi / địa danh / ngày theo địa bàn (không ô); ô chọn Mẫu đơn một dòng; giấy tờ (1)(2)(3) một dòng; hàng nút chỉ có biểu
// tượng (tên ở tooltip): In đơn · Xuất file (Word / PDF — bỏ 18/11/2026, nay ở menu chuột phải từng đơn) · Lưu · Lưu vào hồ sơ · Đơn
// mới. Ảnh CCCD + chữ ký điện thoại gửi chỉ hiện trong bản xem trước (máy chủ chèn theo don_id của thân).
// Bố cục hai khung (port KEO_DOI_JS của PR #158): SplitPane — kéo khe đổi độ rộng, nhấp đúp về chia đôi, nút Đổi chỗ hai khung; lăn
// chuột trong bản xem trước để phóng to / thu nhỏ (script của don_dang_ky, chỉ đổi hiển thị). 18/11/2026 bỏ cụm nút − % + (người dùng:
// "không cần hiển thị cái thu nhỏ phóng to này, lăn chuột là được rồi").
// Cột "Theo ngày" bên trái (components/nhap_don/DonTrungTam.vue — đơn đã lưu trên máy chủ theo ngày, Ghép điện thoại, In cả ngày,
// Chuyển vào OCR, ghép chữ ký ký bù chờ): bấm một đơn → nạp vào form (don.moDaLuu) để sửa. Ký bù (12/11/2026): đơn đã lưu chưa ký đang
// mở → nút Ký bù (sáng khi phiên đơn đã có chữ ký: người dân ký trên điện thoại, ký trên màn hình hoặc chọn file ảnh chữ ký) chỉ thêm chữ
// ký vào đơn đã lưu (giữ ngày lưu đơn); xong về Đơn mới.
// 12/11/2026: lưu xong form tự về Đơn mới (trước đó đơn vừa lưu thành đơn đang sửa) — sửa lại thì bấm đơn ở cột Theo ngày.
// 12/11/2026: form đã có chữ / ảnh mà chưa lưu, chưa in thì bấm đơn khác, Đơn mới, Thôi sửa hay rời trang đều hỏi lại (truocKhiBo).
// 12/11/2026: đang sửa đơn đã lưu thì không chuyển được loại đơn — hai tab mẫu kia khóa (don.mucMau), máy chủ cũng từ chối.
// 12/11/2026: lưới nhiều thửa bỏ cột × cuối dòng (bấm trúng là mất dòng) — bấm chuột phải vào ô STT: Chèn dòng phía trên / Xóa dòng;
// form về Đơn mới thì tiêu điểm vào ô Họ và tên (veDonMoi); Ctrl + P (⌘ + P) = nút In đơn (phimIn).
// 16/11/2026 (thay máy chủ 8510): phiên đơn = đơn đang mở trên máy chủ — điện thoại ghép (Bá Nin Quét cùng tài khoản) gửi ảnh CCCD + chữ
// ký, tripod chụp, ảnh chọn từ file / Ký trên màn hình đều vào đó, máy chủ xử lý ảnh. Nút Lưu (hộp Lưu lên máy chủ trung tâm) dựng đơn
// trên máy chủ rồi tải tệp + bản ghi đơn lên; nút Lưu vào hồ sơ (18/11/2026, hộp "Lưu vào hồ sơ đơn ĐKĐĐ") lưu lên máy chủ rồi ghi thẳng
// vào phiên ddk_<thôn>, dòng Biểu 01 Đã kiểm, không OCR (don-tt.ts: luuVaoHoSoTt); ô tích bản in gộp tải PDF từ máy chủ.
// 17/11/2026 — sửa được đơn đã lưu trên máy chủ: bấm một đơn ở cột trái (DonTrungTam phát
// `mo`) → don.moDaLuu qua goiWeb (POST …/nhap-don/mo-da-luu: ô nhập đã lưu + đơn đang mở mới chép sẵn chữ ký, hai mặt thẻ) → form ở chế
// độ sửa (dải Đơn đã lưu …, Thôi sửa, tab loại đơn khác khóa); hộp Lưu lên máy chủ thành Lưu thay đổi: gửi lại ma_khach + phien_ban của
// đơn (don-tt.ts: thanLuuDon) → máy chủ CẬP NHẬT đúng đơn đó, giữ ngày lưu; đơn đã chuyển vào OCR / người khác vừa sửa → câu của máy chủ.
// Rời một đơn (Đơn mới, Thôi sửa, lưu xong, mở đơn đã lưu khác) thì đóng đơn đang mở cũ trên máy chủ (dongDonMo); 18/11/2026
// cả lúc rời / tải lại trang (pagehide → don.dongDonKhiRoi) trừ khi bản nháp giữ đơn đó — máy chủ tự hết hạn đơn không đổi quá 24 giờ.
// 17/11/2026 (lượt hai) — ký bù và bổ sung CCCD ngay tại máy tính: đơn đã lưu chưa ký đang sửa → Ký trên màn hình… /
// Chọn ảnh chữ ký… / Ký bù (don-tt.ts: kyBuDonTt — dựng lại bằng dữ liệu đã lưu, giữ ngày); hộp Lưu lên máy chủ: thẻ
// CCCD chọn được từ file PDF quét, mã đã có đơn lưu thiếu CCCD → nút Bổ sung CCCD (boSungCccdTt → POST /don/{id}/bo-sung-cccd).
// 17/11/2026 (lượt ba) — đơn điện thoại gửi cũng sửa được: máy chủ đổi bản ghi của app sang ô nhập (tu_dien_thoai), dải Đơn đã lưu liệt
// kê câu máy chủ báo (canh_bao); đơn đó chưa ký thì không có Ký bù (chưa có dữ liệu form đã lưu để dựng lại) — ký rồi Lưu lên máy chủ.
// 18/11/2026 — phím tắt / nhập nhanh (người dùng: "gợi ý cải thiện để công việc thực hiện trơn chu hơn, ví dụ như thêm các Kbd…" → làm
// cả ba đợt): Ctrl / ⌘ + S hoặc Ctrl / ⌘ + Enter mở hộp Lưu (vẫn qua hộp — nút chính của hộp có sẵn tiêu điểm, Enter là lưu); Alt + N =
// Đơn mới; Enter ở ô gõ của form sang ô kế (Shift + Enter ô trước — components/nhap_don/phim-nhap.ts); phím của trang khai ở hộp Phím
// tắt (`?`, api/phim-trang.ts) gồm cả nhóm Lưới thửa và Bản xem trước. Bỏ đơn MỚI đang gõ (Đơn mới, bấm một đơn đã lưu) không còn hộp
// "Bỏ đơn đang nhập?": bỏ ngay, thông báo có nút Hoàn tác trả lại form + phiên đơn (don.ts: chupBo / hoanTacBo); đơn đã lưu đang sửa
// vẫn hỏi. Đơn đã lưu đang sửa cũng có bản nháp (don.ts: KHOA_NHAP_SUA) — F5 rồi bấm lại đúng đơn đó thì các ô sửa dở về lại.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { defineShortcuts } from '@nuxt/ui/composables'
import { useHoiRoiTrang } from '../components/chung/hoi-roi-trang'
import { LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { usePhimTrang } from '../api/phim-trang'
import { thongBao } from '../api/thong-bao'
import { cauKhaiDiaBan, trangThai } from '../api/trang-thai'
import { bieuTuong } from '../bieu-tuong'
import { chuThon } from '../components/chung/cap-don-vi'
import { useDiaBanTt } from '../api/dia-ban-tt'
import HangDiaBanTt from '../components/chung/HangDiaBanTt.vue'
import DonTrungTam from '../components/nhap_don/DonTrungTam.vue'
import {
  boSungCccdTt, cauDaCo, type DaCoTt, type DungDon, dungDon, ghiVaoHoSoTt, goiWeb, type KiemLuu, kiemTuDungDon, kyBuDonTt, luuVaoHoSoTt,
  napAnhDon, taiTepLen, thanLuuDon, thieuTuLoi, thonChonSan,
} from '../components/nhap_don/don-tt'
import { layPhien, type PhienTrungTam, trungTam } from '../api/trung-tam'
import { web } from '../api/web'
import HopThongBao from '../components/chung/HopThongBao.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import OChon, { type MucChon } from '../components/chung/OChon.vue'
import PrintFrame from '../components/chung/PrintFrame.vue'
import SplitPane from '../components/chung/SplitPane.vue'
import {
  chepVung, ghiVung, laNhieuO, moRongVung, TRUONG_COT, trongVung, type ViTriO, type VungO,
  type CotDien, cotKe, cotThuaMacDinh, COT_THUA, danKhoi, dienDong, docCotThua, laKhoiDan, tachDan, doiCho, dongTaiY, ghiCotThua, huongLat, huongRoiO,
  type KhoaCotThua, KHOA_DOI, KHOA_TRAI, laPhimIn,
} from '../components/nhap_don/bo-cuc'
import DauPhanLoai from '../components/nhap_don/DauPhanLoai.vue'
import PhieuKeThua from '../components/nhap_don/PhieuKeThua.vue'
import { apDungPhieu, cauDeThua, type DongPhieu, TIEU_DE_PHIEU } from '../components/nhap_don/phieu-ke-thua'
import type { XemPdf } from '../components/nhap_don/da-luu'
import KhungKy from '../components/nhap_don/KhungKy.vue'
import { cauLechChu } from '../components/nhap_don/doi-chieu'
import {
  type BanBo, CAU_CHUA_DOC, CAU_KHOA_MAU, CAU_SO_LAI, CHI_NAM, dongDonKhiRoi, dsNam, type Giay, HOI_DAY_MS, type MaMau, mucMau, NGAY_THANG_NAM,
  nhipHoiPhien, SO_DONG_THEM_MAX, soDongThem, taoDon, type ThanhVien, tvTrong, SO_THANH_VIEN_TOI_DA, themDuocNguoi, COT_SAP, type CotSap,
} from '../components/nhap_don/don'
import { enterSangO } from '../components/nhap_don/phim-nhap'
import { cauDaChup, CAU_CHUA_CO_TRIPOD, phimTripod } from '../components/tiep_nhan/tripod'
import { docTripodTt, type TripodTt, tripodTuMayChu } from '../components/tiep_nhan/trung-tam'

// Tên các nút chỉ có biểu tượng (đầu tooltip; tài liệu gọi nút theo tên này) — như TEN_NUT của trang Streamlit
// 18/11/2026 (người dùng: "hover vào chỉ hiện là lưu thôi", "hover vào thì hiện đơn mới thôi"): tooltip hàng nút chỉ còn tên nút, phím
// tắt ở kbds; nút Xuất file (Word / PDF) đã bỏ — xuất từng đơn ở menu chuột phải của cột Theo ngày ("chuột phải vào từng đơn để xuất
// file thủ công, bỏ nút xuất file ở trên này đi").
const NUT_IN = 'In đơn'
const PHIM_IN = ['meta', 'P']
const NUT_LUU = 'Lưu'
const NUT_LUU_HO_SO = 'Lưu vào hồ sơ'               // hộp Lưu vào hồ sơ đơn ĐKĐĐ (ghi thẳng phiên ddk_<thôn> trên máy chủ)
const NUT_MOI = 'Đơn mới'
const NUT_CHUP_TRUOC = 'Chụp mặt trước'
const NUT_CHUP_SAU = 'Chụp mặt sau'
const NUT_DOI = 'Đổi chỗ hai khung'
const NUT_GHEP_TEN = 'Ghép điện thoại'
// 16/11/2026 (Phụ lục 01): khung xem trước chuyển giữa đơn và Thông báo kết quả đăng ký đất đai — In / Xuất file theo giấy đang xem
const GIAY_CHON: { label: string; value: Giay }[] = [{ label: 'Đơn đăng ký', value: 'don' }, { label: 'Thông báo kết quả', value: 'tb' }]
const NUT_GIAY = 'Giấy đang xem'
const GOI_Y_XAC_NHAN = 'Để trống: thời điểm đăng ký (ngày đơn), thành phần hồ sơ (đơn + giấy tờ nộp kèm), tình trạng tranh chấp: không có — mỗi dòng một ý'
const GOI_Y_NOI_NHAN = 'Để trống: - Người sử dụng đất; - Lưu: VT.'

const { md, baoDoi, loiNap, f, giay, html, tenFile, loiMau, loiXem, duLieu, napMacDinh, chuanBiIn, donMoi, don, hoiPhien, dienDiaChiDong, themDong,
  chenDong, xoaDong, phanLoai, dauThua, sua, chupForm, moDaLuu, daGo, canSoLai, daSoLai, luuNhap, chupBo, hoanTacBo, batChungQuyen, sapBang, sapKhiLuu } = taoDon(goiWeb(() => db.tt.diaBanId, () => trangThai.nguCanh?.tdp ?? ''), {
  baoDien: cau => thongBao(cau, 'success'),
  baoNhap: luc => thongBao(`Đã mở lại đơn đang nhập dở (lưu tạm lúc ${gioPhut(luc)}) — bấm Đơn mới nếu muốn bỏ.`, 'info'),
  baoNhapSua: luc => thongBao(`Đã mở lại các ô đang sửa dở của đơn này (lưu tạm lúc ${gioPhut(luc)}) — bấm Đơn mới nếu muốn bỏ.`, 'info'),
  luonPhien: () => true,
  nguoi: () => web.email,
})
function gioPhut(luc: number) { return new Date(luc).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }) }
// Bản nháp: form / phiên đổi → ghi lại sau một nhịp (don.ts: luuNhap — đơn mới đang gõ; đơn đã lưu đang sửa ghi nháp riêng theo id)
let henNhap: ReturnType<typeof setTimeout> | undefined
watch(() => JSON.stringify(f) + '|' + don.id, () => { clearTimeout(henNhap); henNhap = setTimeout(luuNhap, 600) })
onBeforeUnmount(() => { clearTimeout(henNhap); luuNhap() })
// 12/11/2026: form về Đơn mới (lưu xong, ký bù xong, bấm Đơn mới, Thôi sửa) → tiêu điểm vào ô Họ và tên để gõ người kế tiếp ngay,
// không phải bấm chuột vào ô. Chờ nextTick (hộp thoại vừa đóng đã thôi giữ tiêu điểm). Hộp thoại của trang (Lưu vào hồ sơ, Bỏ đơn đang
// nhập?) khi đóng hẳn — sau hiệu ứng, muộn hơn nextTick — còn trả tiêu điểm về nút đang giữ tiêu điểm lúc mở hộp: khiHopDong
// (closeAutoFocus của hai hộp) chặn việc đó khi form vừa về Đơn mới còn trống; đóng hộp mà form còn chữ (Thôi, Ở lại) thì như thường.
const ID_HO_TEN = 'nd-ho-ten'
const vaoHoTen = () => document.querySelector<HTMLElement>(`#${ID_HO_TEN} input`)?.focus()
let banBo: { b: BanBo; so: number } | null = null              // đơn mới vừa bỏ, chờ nút Hoàn tác (truocKhiBo)
/** Phiên đơn = đơn đang mở trên máy chủ — rời đơn đó (Đơn mới, Thôi sửa, lưu xong, mở một đơn đã lưu) thì đóng nó; trừ đơn
 *  của bản chụp đang chờ Hoàn tác (banBo — đóng khi bản chụp bị bỏ). */
function dongDonMo(id: string) {
  if (id && id !== banBo?.b.don_id) void trungTam.post(`/api/v1/don-mo/${id}/dong`).catch(() => undefined)
}
function veDonMoi() {
  dongPdf()
  const cu = don.id
  donMoi()
  dongDonMo(cu)
  void nextTick(vaoHoTen)
}
function khiHopDong(e: Event) {
  if (sua.value || daGo()) return
  e.preventDefault()
  vaoHoTen()
}
// ---- đơn đã lưu theo ngày (cột trái): bấm một đơn → nạp vào form để sửa; đơn đang sửa bị xóa → về Đơn mới
const cotTt = ref<InstanceType<typeof DonTrungTam> | null>(null)

// địa bàn trên máy chủ trung tâm (api/dia-ban-tt.ts)
const db = useDiaBanTt()
const loiTt = ref('')
async function napDiaBanTt() {
  try {
    await db.napDiaBan()
    loiTt.value = ''
  } catch (e) {
    loiTt.value = e instanceof LoiApi ? e.loi : 'Không đọc được địa bàn trên máy chủ trung tâm.'
  }
}
void napDiaBanTt()
async function thuLaiTt() {
  await db.hoiLaiApp()
  await napDiaBanTt()
}
// Máy chủ từ chối (đơn vừa chuyển vào OCR, vừa hủy…) → câu của máy chủ (useHanhDong báo), form giữ nguyên, cột nạp lại
const moDon = useHanhDong(async (id: string) => {
  dongPdf()
  const cu = don.id
  try {
    if (await moDaLuu(id) && cu !== don.id) dongDonMo(cu)
  } catch (e) {
    void cotTt.value?.nap()
    throw e
  }
})
// 28/11/2026 (Ctrl K — tìm toàn cục): ?mo=<id đơn> nạp đúng đơn đã lưu vào form như bấm đơn đó ở cột Theo ngày (form đang có chữ thì hỏi
// / có Hoàn tác như thường) — sau khi trang đã nạp mặc định của địa bàn; đọc xong thì bỏ khỏi địa chỉ.
const route = useRoute()
const router = useRouter()
watch([() => route.query.mo, md], () => {
  const id = route.query.mo
  if (!md.value || typeof id !== 'string' || !/^\d+$/.test(id)) return
  const con = { ...route.query }
  delete con.mo
  void router.replace({ query: con })
  void truocKhiBo(() => moDon.chay(id))
}, { immediate: true })

const moLuuTt = ref(false)
// 24/11/2026 — Phiếu kê thửa (components/nhap_don/PhieuKeThua.vue): in phiếu trắng cho bà con tự ghi các thửa, đọc phiếu đã ghi rồi
// áp Tờ / Thửa vào đơn (phieu-ke-thua.ts: apDungPhieu — nhiều dòng thì đơn thành Nông nghiệp nhiều thửa); diện tích, địa chỉ thửa tự
// điền như khi gõ tay (tra danh sách phân loại, địa chỉ thôn).
const moPhieu = ref(false)
function apPhieu(dong: DongPhieu[]) {
  try {
    thongBao(apDungPhieu({ f, dangSua: !!sua.value, themDong: () => themDong(), dienDiaChiDong }, dong).cau, 'success')
    moPhieu.value = false
  } catch (e) {
    if (!(e instanceof LoiApi)) throw e
    thongBao(e.loi, 'warning')
  }
}
const kiemTt = ref<Pick<DungDon, 'ma' | 'thon' | 'thon_ds' | 'canh_bao' | 'da_co'> | null>(null)
const thonTt = ref('')
let thanTt: typeof duLieu.value | null = null
async function kiemTtLai() {
  sapKhiLuu()                                                      // đơn nhiều thửa: lưu theo Tờ rồi Thửa (27/11/2026)
  thanTt = { ...duLieu.value, giay: 'don' }                       // lưu luôn là đơn, kể cả khi đang xem Thông báo
  const id = db.tt.diaBanId
  if (id == null) return false
  // sua_id: đơn đã lưu đang sửa không tính là đơn trùng mã (da_co)
  const k = await dungDon(id, { ...thanTt, chi_kiem: true, ...(suaTt.value ? { sua_id: suaTt.value.id } : {}) })
  kiemTt.value = k
  if (k.da_co && !suaTt.value && k.thon_ds.includes(k.da_co.thon)) thonTt.value = k.da_co.thon      // bổ sung CCCD: thôn của đơn đã lưu
  else if (!thonTt.value || !k.thon_ds.includes(thonTt.value)) thonTt.value = thonChonSan(k.thon_ds, k.thon, sua.value?.thon)
  return true
}
const moHopLuuTt = useHanhDong(async () => {
  thonTt.value = ''                                               // mở hộp: chọn lại theo địa chỉ thửa đang hiện (kiemTtLai — thonChonSan)
  if (await kiemTtLai()) moLuuTt.value = true
})
// Đơn đã lưu TRÊN MÁY CHỦ đang sửa (có ma_khach): hộp Lưu lên máy chủ thành Lưu thay đổi, lưu = cập nhật đúng đơn đó
const suaTt = computed(() => (sua.value?.ma_khach ? sua.value : null))
const TIEU_DE_LUU_TT = 'Lưu lên máy chủ trung tâm'
const TIEU_DE_LUU_SUA_TT = 'Lưu thay đổi lên máy chủ trung tâm'
const luuTt = useHanhDong(async () => {
  const id = db.tt.diaBanId
  if (!thanTt || id == null) return
  const dangSua = suaTt.value
  // sua_id: đơn đã lưu đang sửa — máy chủ bỏ câu "chưa có ảnh CCCD" khi đơn đó đã có GT.pdf (lưu không gửi GT mới thì GT cũ giữ nguyên)
  const d = await dungDon(id, { ...thanTt, thon: thonTt.value, ...(dangSua ? { sua_id: dangSua.id } : {}) })
  const sha = await taiTepLen(id, d.tep)
  let kq: { lech_chu?: number }
  try {
    kq = await trungTam.post<{ lech_chu?: number }>(`/api/v1/dia-ban/${id}/don`, thanLuuDon(d, thanTt, chupForm(), sha, dangSua, true))
  } catch (e) {
    // đơn đang sửa vừa chuyển vào OCR / hủy, hoặc người khác vừa sửa: máy chủ không ghi — đóng hộp, cột nạp lại, câu của máy chủ hiện
    if (dangSua && e instanceof LoiApi && e.status === 409 && (e.ma === 'da_chuyen' || e.ma === 'du_lieu_doi')) {
      moLuuTt.value = false
      void cotTt.value?.nap()
    }
    throw e
  }
  moLuuTt.value = false
  veDonMoi()                                                      // đóng luôn đơn đang mở vừa lưu (dongDonMo)
  thongBao(dangSua ? 'Đã lưu thay đổi lên máy chủ' : 'Đã lưu lên máy chủ', 'success')
  for (const c of d.canh_bao) thongBao(c, 'warning', 8)
  // 17/11/2026: máy chủ tự điền Thông tin chủ còn trống (như Lưu vào hồ sơ trên máy) và báo số thửa khác tên — bảng Đối chiếu chủ ở cột trái
  if (kq.lech_chu) thongBao(cauLechChu(kq.lech_chu), 'info', 8)
})
// 17/11/2026: mã đang nhập đã có đơn lưu trên máy chủ (da_co) — lưu đơn mới sẽ bị từ chối; đơn đó thiếu CCCD, còn sửa được và
// phiên đã có ảnh thẻ → nút chính của hộp là Bổ sung CCCD (chỉ thêm trang CCCD + ảnh thẻ vào đơn đã lưu, như hộp Lưu vào hồ sơ trên máy)
const daCoTt = computed(() => kiemTt.value?.da_co ?? null)
const boSungTt = computed(() => !suaTt.value && !!daCoTt.value && !daCoTt.value.co_gt && daCoTt.value.trang_thai === 'da_luu'
  && !!(don.tt?.anh.truoc || don.tt?.anh.sau))
const boSungCccd = useHanhDong(async () => {
  const id = db.tt.diaBanId
  const dc = daCoTt.value
  const ma = kiemTt.value?.ma ?? ''
  if (!thanTt || id == null || !dc) return
  try {
    await boSungCccdTt(id, dc, thanTt)
  } catch (e) {
    // đơn vừa có CCCD / vừa chuyển vào OCR / người khác vừa sửa: máy chủ không ghi — hộp lấy lại tình trạng mới, câu của máy chủ hiện
    if (e instanceof LoiApi && e.status === 409) { void cotTt.value?.nap(); await kiemTtLai().catch(() => undefined) }
    throw e
  }
  moLuuTt.value = false
  veDonMoi()
  void cotTt.value?.nap()
  thongBao(`Đã bổ sung CCCD cho đơn ${ma}`, 'success')
})
function khiXoaDon(id: string) {
  if (sua.value?.id !== id) return
  const cu = don.id
  donMoi()
  dongDonMo(cu)
}
// ---- hỏi lại trước khi bỏ form đang nhập (12/11/2026): bấm một đơn ở cột Theo ngày, Đơn mới, Thôi sửa đều thay cả form — form đã có
// chữ / ảnh (don.daGo) mà chưa in, chưa xuất file bản đang hiện thì hỏi trước; rời trang / tải lại cũng hỏi (như Rà soát OCR, Sổ theo
// dõi). Lưu vào hồ sơ xong tự về Đơn mới không qua đây. Đã In đơn / Xuất file đúng bản đang hiện (daXuat) thì coi như xong, không hỏi —
// luồng gõ → in → Đơn mới không thêm bước.
// 18/11/2026: đơn MỚI đang gõ thì không hỏi nữa — bỏ ngay, thông báo "Đã bỏ đơn đang nhập…" có nút Hoàn tác (thông báo có nút không tự
// tắt; bản chụp chỉ giữ lần bỏ gần nhất). Hoàn tác khi form đang có chữ của đơn khác thì không đè, báo trước. Đơn đã lưu đang sửa vẫn
// qua hộp hỏi (trả lại phải nạp lại đơn từ máy chủ).
const daXuat = ref(false)
watch(duLieu, () => { daXuat.value = false })
const conDo = () => daGo() && !daXuat.value
const NUT_BO = 'Bỏ đơn đang nhập'
const NUT_O_LAI = 'Ở lại'
const NUT_HOAN_TAC = 'Hoàn tác'
const CAU_HOAN_TAC_DANG_GO = 'Form đang có đơn khác chưa lưu — bấm Đơn mới (hoặc lưu đơn này) rồi mới Hoàn tác.'
const hoiBo = ref<(() => void) | null>(null)
let soBo = 0
/** Bỏ bản chụp đang chờ Hoàn tác; đóng đơn đang mở của nó trên máy chủ (trừ khi đó lại là đơn đang hiện). */
function boBanBo() {
  const cu = banBo
  banBo = null
  if (cu && cu.b.don_id !== don.id) dongDonMo(cu.b.don_id)
}
async function truocKhiBo(viec: () => unknown) {
  if (!conDo()) { await viec(); return }
  if (sua.value) { hoiBo.value = () => { void viec() }; return }
  boBanBo()
  const b = chupBo()
  const so = ++soBo
  banBo = { b, so }
  const ten = f.ho_ten.trim()
  await viec()
  // việc không đổi form (mở đơn đã lưu bị máy chủ từ chối): không có gì để hoàn tác
  if (don.id === b.don_id && JSON.stringify(chupForm()) === JSON.stringify(b.form)) {
    if (banBo?.so === so) banBo = null
    return
  }
  thongBao(ten ? `Đã bỏ đơn đang nhập của ${ten}` : 'Đã bỏ đơn đang nhập', 'info', 8, [{ label: NUT_HOAN_TAC, onClick: () => hoanTac(so) }])
}
function hoanTac(so: number) {
  if (banBo?.so !== so) { thongBao('Chỉ hoàn tác được lần bỏ đơn gần nhất.', 'warning'); return }
  if (daGo()) { thongBao(CAU_HOAN_TAC_DANG_GO, 'warning'); return }
  const b = banBo.b
  banBo = null
  dongPdf()
  const cu = don.id
  hoanTacBo(b)
  if (cu !== b.don_id) dongDonMo(cu)                 // đơn đang mở của đơn vừa thay (đơn mới trống / đơn đã lưu vừa mở)
  void nextTick(vaoHoTen)
}
onBeforeUnmount(boBanBo)
function xacNhanBo() {
  const viec = hoiBo.value
  hoiBo.value = null
  viec?.()
}
// Rời trang / tải lại: đơn MỚI đang gõ đã có bản nháp (luuNhap — quay lại trang là mở lại) nên không hỏi (14/11/2026); chỉ hỏi khi đang
// sửa đơn đã lưu (thay đổi chưa Lưu thay đổi thì mất).
const conDoKhiRoi = () => !!sua.value && conDo()
function canhBaoRoi(e: BeforeUnloadEvent) {
  luuNhap()
  if (conDoKhiRoi()) e.preventDefault()
}
useHoiRoiTrang(() => conDoKhiRoi() ? 'Đơn đang sửa chưa Lưu thay đổi — rời trang thì các thay đổi mất.' : '')
onMounted(() => window.addEventListener('beforeunload', canhBaoRoi))
onBeforeUnmount(() => window.removeEventListener('beforeunload', canhBaoRoi))
// Rời / tải lại trang thật (pagehide — chuyển trang trong SPA không tính: quay lại gắn lại đơn nhớ, don.ts donNho): đóng đơn
// đang mở trên máy chủ, trừ khi bản nháp giữ nó (đơn mới đã gõ / có ảnh — luuNhap ghi id đơn, F5 mở lại kèm ảnh). Phiên đăng nhập đọc
// sẵn mỗi lần đổi đơn vì lúc pagehide không chờ được lời hỏi nào.
let phienRoi: PhienTrungTam | null = null
watch(() => don.id, () => { void layPhien().then(p => { phienRoi = p }) }, { immediate: true })
function khiRoiTrang(e: PageTransitionEvent) {
  luuNhap()
  dongDonKhiRoi({ id: don.id, persisted: e.persisted, giu: !sua.value && daGo(), phien: phienRoi })
  // đơn mới vừa bỏ còn chờ Hoàn tác: rời trang là hết hoàn tác được → đóng luôn đơn đang mở của nó
  if (banBo && banBo.b.don_id !== don.id) dongDonKhiRoi({ id: banBo.b.don_id, persisted: e.persisted, giu: false, phien: phienRoi })
}
onMounted(() => window.addEventListener('pagehide', khiRoiTrang))
onBeforeUnmount(() => window.removeEventListener('pagehide', khiRoiTrang))
// Mẫu đơn là ba tab (11/11/2026, người dùng: "dùng tab thay vì dropdown cho thuận tiện"); UTabs nhận chuỗi
const mauTab = computed({ get: () => f.mau as string, set: v => { f.mau = v as MaMau } })
const CAU_PHAN_LOAI = 'Có trong danh sách phân loại Bước 1? ✓ có (tự điền Diện tích, Mục đích từ danh sách — sửa tay được), ✗ không — thửa còn phải xử lý'
const NHAN_HOI_TO = 'Cách quy đổi số tờ bản đồ của địa bàn'
const CAU_CHUA_BUOC1 = 'Địa bàn chưa có kết quả Bước 1 (danh sách phân loại) — không kiểm được thửa có trong danh sách hay không.'
const GOI_Y_DT_CHUNG = 'Diện tích sử dụng chung (m²) — để trống nếu cả thửa sử dụng riêng; sử dụng riêng = diện tích − sử dụng chung'
// hai nấc của nút gạt kiểu thời điểm (UToggleGroup): chữ ngắn trên nút, tên đầy đủ (giá trị gửi máy chủ) ở aria-label
const KIEU_THOI_DIEM = [{ value: CHI_NAM, label: 'Năm', 'aria-label': CHI_NAM }, { value: NGAY_THANG_NAM, label: 'Ngày', 'aria-label': NGAY_THANG_NAM }]
/** UToggleGroup chọn một cho bấm lại mục đang chọn để bỏ chọn (giá trị null): ở đây luôn phải có một kiểu → bỏ qua null. */
function doiKieuThoiDiem(v: unknown) { if (typeof v === 'string' && v) f.thoi_diem_kieu = v }
const cacNam = computed(() => md.value ? dsNam(md.value.hom_nay) : [])
let lanNguCanh = -1
watch(() => trangThai.lanDoiNguCanh, n => { void napMacDinh(lanNguCanh >= 0 && n !== lanNguCanh); lanNguCanh = n }, { immediate: true })
// mặc định theo địa bàn trên máy chủ trung tâm — id địa bàn có sau khi trang đọc danh sách địa bàn (napDiaBanTt)
watch(() => db.tt.diaBanId, (id, cu) => { if (id != null) void napMacDinh(cu != null && id !== cu) })

// Phiên đơn điện thoại: hỏi khi tab đang hiện (rev đổi → bản xem trước tự lấy lại); tab được bấm vào → lấy lại quyền đơn đang mở của
// máy nếu tab khác đã giữ. 18/11/2026: nhịp theo don.nhipHoiPhien — 2 giây khi đang chờ ảnh (có tiêu điểm, phiên chưa đủ ảnh, vừa có
// động: đơn / rev đổi, gõ, bấm, quay lại tab), còn lại 20 giây, tab ẩn thì thôi; hiện lại / có tiêu điểm → hỏi ngay. Mỗi lượt hẹn sau
// khi lượt trước xong (không chồng lời hỏi).
let hen: ReturnType<typeof setTimeout> | undefined
let henDen = 0
let dangHoi = false
let thoiHoi = false
let lanDong = Date.now()
function henHoi(ngay = false) {
  clearTimeout(hen)
  hen = undefined
  const cho = nhipHoiPhien({ an: document.visibilityState !== 'visible', tieuDiem: document.hasFocus(), du: !!don.tt?.du,
    tuLanDong: Date.now() - lanDong })
  if (thoiHoi || cho == null) return
  const tre = ngay ? 0 : cho
  henDen = Date.now() + tre
  hen = setTimeout(() => {
    hen = undefined
    dangHoi = true
    void hoiPhien(document.hasFocus()).finally(() => { dangHoi = false; henHoi() })
  }, tre)
}
/** Có động trên trang: đang hẹn thưa thì hẹn lại theo nhịp dày (không hỏi ngay mỗi phím gõ). */
function coDong() {
  lanDong = Date.now()
  if (!dangHoi && hen !== undefined && henDen - Date.now() > HOI_DAY_MS) henHoi()
}
watch(() => [don.id, don.rev], coDong)
const khiTieuDiem = () => { lanDong = Date.now(); if (!dangHoi) henHoi(true) }
const khiHienAn = () => { if (!dangHoi) henHoi(document.visibilityState === 'visible') }
onMounted(() => {
  henHoi()
  window.addEventListener('focus', khiTieuDiem)
  document.addEventListener('visibilitychange', khiHienAn)
  window.addEventListener('keydown', coDong, { passive: true })
  window.addEventListener('pointerdown', coDong, { passive: true })
})
onBeforeUnmount(() => {
  thoiHoi = true
  clearTimeout(hen)
  window.removeEventListener('focus', khiTieuDiem)
  document.removeEventListener('visibilitychange', khiHienAn)
  window.removeEventListener('keydown', coDong)
  window.removeEventListener('pointerdown', coDong)
})

// Mục đích sử dụng của mẫu một thửa (PR #138): nhiều mã theo thứ tự chọn ("ODT+CLN"). Ô chọn là ô "thêm mã": chọn một mã (hoặc gõ
// mã / chữ ngoài danh sách rồi Enter) → thành một thẻ nằm trong khung ô (.nd-nhieu), chỗ gõ về trống ngay để chọn mã kế.
const themLoai = ref('')
watch(themLoai, v => {
  const ma = v.trim()
  if (ma && !f.loai[f.mau].includes(ma)) f.loai[f.mau] = [...f.loai[f.mau], ma]
  if (v) setTimeout(() => { themLoai.value = '' })
})
function boLoai(m: string) { f.loai[f.mau] = f.loai[f.mau].filter(x => x !== m) }
/** Backspace khi chỗ gõ của ô Mục đích đang trống: bỏ thẻ mã cuối (như ô chọn nhiều thường gặp). */
function phimLoai(e: KeyboardEvent) {
  const o = e.target as HTMLInputElement
  if (e.key === 'Backspace' && o.tagName === 'INPUT' && o.value === '' && f.loai[f.mau].length) f.loai[f.mau] = f.loai[f.mau].slice(0, -1)
}
/** Bấm vào khoảng trống của khung (cạnh các thẻ) → vào chỗ gõ. */
function vaoOLoai(e: MouseEvent) {
  const khung = e.currentTarget as HTMLElement
  if (e.target === khung) khung.querySelector('input')?.focus()
}
const tenLoai = computed(() => Object.fromEntries(md.value?.loai_dat[f.mau] ?? []))
const dsThon = computed(() => md.value?.dia_chi_thon ?? [])
// mã loại đất: ô và thẻ chỉ ghi mã, tên loại đất là chữ phụ trong danh sách (người dùng 11/11/2026: "ko để dấu -")
const dsLoai = computed<MucChon[]>(() => (md.value?.loai_dat[f.mau] ?? []).map(([m, t]) => ({ value: m, label: m, phu: t })))
const thonNgan = computed<MucChon[]>(() => dsThon.value.map(a => ({ value: a, label: a.split(',')[0]! })))
const goiYLoai = computed(() => 'Mã loại đất: ' + (md.value?.loai_dat.nnN ?? []).map(([m, t]) => `${m} (${t})`).join(', '))
const MAU_CHON = computed(() => mucMau(md.value?.mau ?? [], f.mau, !!sua.value))      // đang sửa đơn đã lưu: tab loại khác khóa

// ---- lưới nhiều thửa: cột theo thứ tự đã nhớ, kéo tiêu đề để đổi chỗ (bo-cuc.ts); độ rộng theo % để lưới co theo khung
const KEO_COT = ' — kéo tiêu đề để đổi vị trí cột'
const NUT_COT_MAC_DINH = 'Đưa các cột về thứ tự ban đầu'
// Hướng dẫn (8) của mẫu đơn PL01: "đến ngày …/…/…", "Lâu dài" hoặc "-/-" — gõ ngày thì đơn in "đến ngày …"
const GOI_Y_THOI_HAN = 'Thời hạn đề nghị: Lâu dài, 50 năm, -/- (không xác định được), hoặc gõ ngày hết hạn 31/12/2073 — đơn in «đến ngày 31/12/2073»'
const cotThua = computed(() => {
  const dn: Record<KhoaCotThua, { nhan: string; goi_y: string; rong: string }> = {
    thua: { nhan: 'Thửa', goi_y: 'Thửa đất số', rong: '9%' },
    to: { nhan: 'Tờ', goi_y: `Tờ bản đồ số (tờ hiện hành, cấp 2)\n${md.value?.goi_y_to ?? ''}`, rong: '7.5%' },
    // 27/11/2026 (người dùng: bỏ chữ xám dưới lưới): ý nghĩa cột PL và câu địa bàn chưa có Bước 1 chỉ còn ở tooltip tiêu đề cột này
    pl: { nhan: 'PL', goi_y: phanLoai.co_buoc1 ? CAU_PHAN_LOAI : `${CAU_PHAN_LOAI}\n${phanLoai.loi || CAU_CHUA_BUOC1}`, rong: '26px' },
    dia_chi: { nhan: 'Địa chỉ', goi_y: 'Địa chỉ thửa đất (chọn thôn)', rong: '17%' },
    dien_tich: { nhan: 'DT (m²)', goi_y: 'Diện tích (m²)', rong: '11.5%' },
    loai_dat: { nhan: 'Mục đích', goi_y: goiYLoai.value, rong: '13%' },
    thoi_han: { nhan: 'Thời hạn', goi_y: GOI_Y_THOI_HAN, rong: '13%' },
    nguon_goc: { nhan: 'Nguồn gốc', goi_y: 'Nguồn gốc sử dụng', rong: '' },                    // phần còn lại
  }
  return thuTuCot.value.map(k => ({ khoa: k, ...dn[k], goi_y: dn[k].goi_y + KEO_COT }))
})
const thuTuCot = ref<KhoaCotThua[]>(docCotThua())
const keoCot = ref<KhoaCotThua | null>(null)
const thaCot = ref<{ khoa: KhoaCotThua; sau: boolean } | null>(null)
function batDauKeoCot(k: KhoaCotThua, e: DragEvent) {
  keoCot.value = k
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', k)             // Firefox chỉ bắt đầu kéo khi có dữ liệu
  }
}
function keoQuaCot(k: KhoaCotThua, e: DragEvent) {
  if (!keoCot.value) return
  e.preventDefault()                                    // cho thả
  const o = (e.currentTarget as HTMLElement).getBoundingClientRect()
  thaCot.value = keoCot.value === k ? null : { khoa: k, sau: e.clientX > o.left + o.width / 2 }
}
function thaVaoCot() {
  const tu = keoCot.value
  const den = thaCot.value
  thoiKeoCot()
  if (!tu || !den) return
  thuTuCot.value = doiCho(thuTuCot.value, tu, den.khoa, den.sau)
  ghiCotThua(thuTuCot.value)
}
// Bấm tiêu đề cột Thửa / Tờ / Địa chỉ / DT / Mục đích: sắp lưới theo cột đó, bấm lại giảm dần (27/11/2026); kéo tiêu đề vẫn là đổi chỗ cột
const sapCot = ref<{ khoa: CotSap; giam: boolean } | null>(null)
const laCotSap = (k: KhoaCotThua): k is CotSap => (COT_SAP as readonly string[]).includes(k)
const GOI_Y_SAP = 'Bấm để sắp theo cột này (bấm lại: giảm dần) — Lưu tự sắp theo Tờ rồi Thửa'
function sapTheo(k: KhoaCotThua) {
  if (!laCotSap(k)) return
  vung.value = null
  const giam = sapCot.value?.khoa === k && !sapCot.value.giam
  sapCot.value = { khoa: k, giam }
  oDang.value = null
  sapBang(k, giam)
}
function thoiKeoCot() {
  keoCot.value = null
  thaCot.value = null
}
function cotVeMacDinh() {
  thuTuCot.value = [...COT_THUA]
  ghiCotThua(thuTuCot.value)
}

// ---- lưới nhiều thửa như Excel: chép ô / cả dòng bằng ô vuông ở góc (kéo), Ctrl + D, Enter / ↓ ↑ sang dòng kế (bo-cuc.ts: dienDong)
const NAM_O = 'Kéo xuống (hoặc lên) để chép ô này sang các dòng khác; Ctrl + D chép ô phía trên'
const NAM_DONG = 'Kéo xuống (hoặc lên) để chép cả dòng này sang các dòng khác'
const bangThua = ref<HTMLTableElement | null>(null)
const oDang = ref<{ dong: number; cot: KhoaCotThua } | null>(null)             // ô đang gõ: nơi hiện ô vuông để kéo
const dien = ref<{ tu: number; den: number; cot: CotDien } | null>(null)      // đang kéo: dòng nguồn → dòng dưới con trỏ
const dongLuoi = () => [...(bangThua.value?.tBodies[0]?.rows ?? [])]
function roiLuoi(e: FocusEvent) {
  if (!dien.value && !bangThua.value?.contains(e.relatedTarget as Node | null)) oDang.value = null
}
/** Ô (dòng i, cột) có nằm trong vùng sắp được chép không — tô nền khi đang kéo. */
function seDien(i: number, cot: CotDien): boolean {
  const d = dien.value
  if (!d || i === d.tu || i < Math.min(d.tu, d.den) || i > Math.max(d.tu, d.den)) return false
  return d.cot === '*' ? cot !== 'pl' : d.cot === cot
}
function chepDong(tu: number, den: number, cot: CotDien) {
  const nhan = dienDong(f.bang, tu, den, cot)
  if (cot === '*' || cot === 'thua' || cot === 'to') for (const i of nhan) dienDiaChiDong(f.bang[i]!)      // như khi tự gõ Thửa / Tờ
}
function batDauDien(i: number, cot: CotDien, e: PointerEvent) {
  if (e.button !== 0) return                            // 12/11/2026: chuột phải vào ô vuông của cột STT là mở menu chèn / xóa dòng, không kéo chép
  const nam = e.currentTarget as HTMLElement
  nam.setPointerCapture?.(e.pointerId)                  // kéo ra ngoài ô vuông vẫn nhận pointermove
  dien.value = { tu: i, den: i, cot }
  const di = (ev: PointerEvent) => {
    if (dien.value) dien.value = { ...dien.value, den: dongTaiY(dongLuoi().map(r => r.getBoundingClientRect().bottom), ev.clientY) }
  }
  const xong = (ev: PointerEvent) => {
    nam.removeEventListener('pointermove', di)
    nam.removeEventListener('pointerup', xong)
    nam.removeEventListener('pointercancel', xong)
    const d = dien.value
    dien.value = null
    if (d && ev.type === 'pointerup') chepDong(d.tu, d.den, d.cot)
  }
  nam.addEventListener('pointermove', di)
  nam.addEventListener('pointerup', xong)
  nam.addEventListener('pointercancel', xong)
}
function phimO(e: KeyboardEvent, i: number, cot: KhoaCotThua) {
  if (e.isComposing) return                             // đang gõ dấu tiếng Việt: Enter là chốt chữ
  if (phimVung(e, i, cot)) return
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'd') {
    e.preventDefault()                                  // trình duyệt: Ctrl / ⌘ + D = đánh dấu trang
    if (i > 0) chepDong(i - 1, i, cot)
    return
  }
  if (e.ctrlKey || e.metaKey || e.altKey) return
  const o = e.target as HTMLInputElement
  if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && !e.shiftKey && o.tagName === 'INPUT') {
    // ← →: sang ô bên cạnh (cả ô chọn) khi con trỏ chữ đã ở mép ô hoặc cả ô đang bôi đen — còn lại là phím của con trỏ chữ
    const ngang = huongRoiO(e.key, o.selectionStart, o.selectionEnd, o.value.length)
    const ke = ngang ? cotKe(thuTuCot.value, cot, ngang) : null
    if (!ke) return
    e.preventDefault()
    vung.value = null
    vaoO(i, ke)
    return
  }
  if (o.getAttribute('role') === 'combobox') return     // ô chọn tự dùng ↑ ↓ Enter
  const huong = e.key === 'ArrowDown' || (e.key === 'Enter' && !e.shiftKey) ? 1 : e.key === 'ArrowUp' || (e.key === 'Enter' && e.shiftKey) ? -1 : 0
  const j = i + huong
  if (!huong || j < 0) return
  e.preventDefault()
  vung.value = null                                     // sang ô khác: thôi khối (giá trị gõ đã vào cả khối)
  if (j >= f.bang.length) {
    if (e.key !== 'Enter') return
    themDong()                                          // Enter ở dòng cuối: thêm dòng rồi xuống
  }
  vaoO(j, cot)
}
/** Ctrl / ⌘ + V một khối ô chép từ Excel (nhiều ô — có Tab / xuống dòng): trải từ ô này sang phải theo thứ tự cột đang bày (bỏ PL) và
 *  xuống dưới, thiếu dòng thì thêm (14/11/2026, học từ CamScan_v2). Một ô thì để ô nhập tự dán như thường. */
const SO_DONG_DAN_MAX = 1000
function danO(e: ClipboardEvent, i: number, cot: KhoaCotThua) {
  const khoi = tachDan(e.clipboardData?.getData('text/plain') ?? '')
  if (!laKhoiDan(khoi)) {
    if (laNhieuO(vung.value)) {                         // một ô dán vào khối đang bôi đen: mọi ô của khối nhận giá trị đó
      e.preventDefault()
      ghiKhoi(khoi[0]?.[0] ?? '')
    }
    return
  }
  e.preventDefault()
  const can = Math.min(i + khoi.length, SO_DONG_DAN_MAX)
  while (f.bang.length < can) themDong(Math.min(SO_DONG_THEM_MAX, can - f.bang.length))
  const ghi = danKhoi(f.bang, i, cot, khoi.slice(0, can - i), thuTuCot.value)
  for (const j of ghi) dienDiaChiDong(f.bang[j]!)                                // như khi tự gõ Thửa / Tờ
  if (i + khoi.length > can) thongBao(`Chỉ dán ${can - i} dòng đầu — lưới tối đa ${SO_DONG_DAN_MAX} dòng.`, 'warning')
}
// ---- bôi đen khối ô để sửa nhiều dòng (27/11/2026, người dùng: "cho phép bôi đen để edit nhiều dòng" — bo-cuc.ts: VungO, ghiVung,
// chepVung, moRongVung): kéo chuột từ ô này sang ô khác, Shift + bấm hay Shift + mũi tên mở rộng từ ô đang gõ (ô neo). Gõ / chọn giá trị
// ở ô neo thì mọi ô của khối nhận ngay giá trị đó (dòng có Thửa / Tờ tự điền địa chỉ như khi gõ tay); Delete / Backspace xóa cả khối; dán
// một ô → cả khối; Ctrl + C chép khối dạng bảng (dán sang Excel được). Bấm ô khác, mũi tên / Enter không Shift, Esc, bấm ra ngoài lưới →
// thôi khối. Sắp / chèn / xóa dòng, nạp đơn khác → thôi khối.
const vung = ref<VungO | null>(null)
const GOI_Y_VUNG = 'Kéo chuột qua nhiều ô (hoặc Shift + bấm, Shift + mũi tên) để bôi đen, gõ hay chọn giá trị là điền cả vùng'
function ghiKhoi(gt: string) {
  const v = vung.value
  if (!laNhieuO(v)) return
  const ghi = ghiVung(f.bang, v, thuTuCot.value, gt)
  for (const j of ghi) dienDiaChiDong(f.bang[j]!)                                // như khi tự gõ Thửa / Tờ
}
// giá trị ô neo đổi trong lúc có khối (gõ, chọn ở ô chọn) → cả khối nhận; khối mới / đổi khối thì chưa ghi gì
const giaTriNeo = computed(() => {
  const v = vung.value
  if (!laNhieuO(v)) return null
  const t = TRUONG_COT[v.dau.cot][0]
  const r = f.bang[v.dau.dong]
  return t && r ? { khoa: `${v.dau.dong}|${v.dau.cot}|${v.cuoi.dong}|${v.cuoi.cot}`, gt: r[t] } : null
})
watch(giaTriNeo, (moi, cu) => {
  if (moi && cu && moi.khoa === cu.khoa && moi.gt !== cu.gt) ghiKhoi(moi.gt)
})
watch(() => f.bang, () => { vung.value = null })                                // nạp đơn khác, sắp lại
/** Ô của lưới dưới điểm (x, y) — kéo chuột chọn khối. */
function oTaiDiem(x: number, y: number): ViTriO | null {
  const td = document.elementFromPoint(x, y)?.closest<HTMLTableCellElement>('td[data-cot]')
  if (!td || !bangThua.value?.contains(td)) return null
  return { dong: (td.parentElement as HTMLTableRowElement).sectionRowIndex, cot: td.dataset.cot as KhoaCotThua }
}
function vaoNeo() {
  const v = vung.value
  if (v) vaoO(v.dau.dong, v.dau.cot)
}
function batDauVung(i: number, cot: KhoaCotThua, e: PointerEvent) {
  if (e.button !== 0 || (e.target as Element | null)?.closest('.nd-nam')) return   // ô vuông kéo chép: việc riêng (danh sách xổ vẽ ở cuối trang)
  const neo = vung.value?.dau ?? oDang.value
  // bấm lại vào ô neo khi đang có khối (mở danh sách của ô chọn, sửa chữ): giữ khối — giá trị chọn / gõ vào cả khối
  if (!e.shiftKey && laNhieuO(vung.value) && vung.value.dau.dong === i && vung.value.dau.cot === cot) return
  if (e.shiftKey && neo) {
    e.preventDefault()                                  // giữ tiêu điểm ở ô neo
    vung.value = { dau: neo, cuoi: { dong: i, cot } }
    if (!laNhieuO(vung.value)) vung.value = null
    vaoNeo()
    return
  }
  vung.value = null
  if (e.pointerType === 'touch') return                 // cảm ứng: kéo là cuộn
  const dau = { dong: i, cot }
  const di = (ev: PointerEvent) => {
    const o = oTaiDiem(ev.clientX, ev.clientY)
    if (!o || (!vung.value && o.dong === dau.dong && o.cot === dau.cot)) return
    vung.value = { dau, cuoi: o }
    window.getSelection()?.removeAllRanges()
  }
  const xong = () => {
    document.removeEventListener('pointermove', di)
    document.removeEventListener('pointerup', xong)
    document.removeEventListener('pointercancel', xong)
    if (laNhieuO(vung.value)) vaoNeo()
    else vung.value = null
  }
  document.addEventListener('pointermove', di)
  document.addEventListener('pointerup', xong)
  document.addEventListener('pointercancel', xong)
}
/** Phím khi đang ở ô (dòng i, cột): Shift + mũi tên mở rộng khối; có khối thì Delete / Backspace xóa cả khối, Esc thôi khối. true khi đã xử lý. */
function phimVung(e: KeyboardEvent, i: number, cot: KhoaCotThua): boolean {
  if (e.ctrlKey || e.metaKey || e.altKey) return false
  const doc = e.key === 'ArrowUp' ? -1 : e.key === 'ArrowDown' ? 1 : 0
  const ngang = e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowRight' ? 1 : 0
  if (e.shiftKey && (doc || ngang)) {
    const o = e.target as HTMLInputElement
    // Shift + ← → trong ô đang có chữ, chưa có khối: bôi đen chữ trong ô như thường (trừ khi cả ô đã bôi đen)
    if (ngang && !laNhieuO(vung.value) && o.tagName === 'INPUT' && o.value && !(o.selectionStart === 0 && o.selectionEnd === o.value.length)) {
      return false
    }
    e.preventDefault()
    vung.value = moRongVung(vung.value, { dong: i, cot }, thuTuCot.value, f.bang.length, doc as -1 | 0 | 1, ngang as -1 | 0 | 1)
    if (!laNhieuO(vung.value)) vung.value = null
    return true
  }
  if (!laNhieuO(vung.value)) return false
  if (e.key === 'Delete' || e.key === 'Backspace') {
    e.preventDefault()
    ghiKhoi('')
    return true
  }
  if (e.key === 'Escape') {
    vung.value = null
    return true
  }
  return false
}
/** Ctrl / ⌘ + C khi có khối: chép cả khối dạng bảng thay cho chữ trong ô. */
function chepKhoi(e: ClipboardEvent) {
  const v = vung.value
  if (!laNhieuO(v) || !e.clipboardData) return
  e.preventDefault()
  e.clipboardData.setData('text/plain', chepVung(f.bang, v, thuTuCot.value))
}
function ngoaiLuoi(e: PointerEvent) {
  if (!bangThua.value?.contains(e.target as Node | null)) vung.value = null
}
watch(() => laNhieuO(vung.value), co => {
  if (co) document.addEventListener('pointerdown', ngoaiLuoi, true)
  else document.removeEventListener('pointerdown', ngoaiLuoi, true)
})
onBeforeUnmount(() => document.removeEventListener('pointerdown', ngoaiLuoi, true))
/** Đưa tiêu điểm vào ô (dòng, cột) của lưới và bôi đen cả ô — như Excel: gõ là thay, ← → kế tiếp đi tiếp sang ô bên cạnh. */
function vaoO(dong: number, cot: KhoaCotThua) {
  void nextTick(() => {
    const o = dongLuoi()[dong]?.querySelector<HTMLInputElement>(`td[data-cot="${cot}"] input`)
    o?.focus()
    o?.select()
  })
}
// ---- menu chuột phải ở ô STT của một dòng (12/11/2026 — như Excel; thay nút × cuối dòng: bấm trúng là mất cả dòng, không hỏi)
const MUC_CHEN_DONG = 'Chèn dòng phía trên'
const MUC_XOA_DONG = 'Xóa dòng'
const GOI_Y_STT = 'Bấm chuột phải để chèn / xóa dòng'
// ---- chung quyền (Mẫu số 15a, 27/11/2026, người dùng: form có ô tick "Có chung quyền", tick thì nhập danh sách thành viên, đơn in kèm
// trang 15a): lưới gõ đơn giản cột (2)–(8) của mẫu; chuột phải vào ô STT → Xóa dòng; Enter sang ô kế như các ô khác của form.
const NHAN_CHUNG_QUYEN = 'Có chung quyền'
const GOI_Y_CHUNG_QUYEN = 'Đơn in kèm trang Mẫu số 15a — Danh sách những người sử dụng chung thửa đất (khổ ngang, sau đơn, trước trang CCCD)'
const COT_CQ: { khoa: keyof ThanhVien; nhan: string; rong?: string }[] = [
  { khoa: 'ho_ten', nhan: 'Họ và tên', rong: '20%' }, { khoa: 'nam_sinh', nhan: 'Năm sinh', rong: '9%' },
  { khoa: 'loai_giay_to', nhan: 'Loại giấy tờ', rong: '10%' }, { khoa: 'so_giay_to', nhan: 'Số giấy tờ', rong: '15%' },
  { khoa: 'ngay_cap', nhan: 'Ngày cấp', rong: '12%' }, { khoa: 'noi_cap', nhan: 'Cơ quan cấp' }, { khoa: 'dia_chi', nhan: 'Địa chỉ' },
]
const mucDongCq = (i: number) => [
  { label: MUC_XOA_DONG, icon: bieuTuong('delete'), color: 'error' as const, onSelect: () => { f.cq.splice(i, 1) } },
]
// Chữ "Thôn" của hộp Lưu theo cấp địa bàn (xã → Thôn, phường → TDP — cap-don-vi.ts)
const capXa = computed(() => db.tt.dsDiaBan.find(d => d.id === db.tt.diaBanId)?.cap_xa ?? '')
const nhanThon = computed(() => chuThon(capXa.value))
const chuThonNho = computed(() => nhanThon.value.replace(/^Thôn/, 'thôn'))
const NUT_THEM_NGUOI = '＋ Thêm người'
const CAU_DU_NGUOI = `Tối đa ${SO_THANH_VIEN_TOI_DA} người`
function themNguoiCq() { if (themDuocNguoi(f.cq)) f.cq.push({ ...tvTrong(), loai_giay_to: 'CCCD' }) }

const mucDong = (i: number) => [
  { label: MUC_CHEN_DONG, icon: bieuTuong('add'), onSelect: () => { vung.value = null; chenDong(i) } },
  { label: MUC_XOA_DONG, icon: bieuTuong('delete'), color: 'error' as const, onSelect: () => { vung.value = null; xoaDong(i) } },
]
// ---- nút ＋ Thêm dòng + ô số dòng cạnh nút (mặc định 1): thêm ngần ấy dòng một lần; số ngoài 1–SO_DONG_THEM_MAX được kẹp lại và hiện lại
const NHAN_SO_THEM = `Số dòng thêm mỗi lần bấm ＋ Thêm dòng (1–${SO_DONG_THEM_MAX})`
const soThem = ref('1')
function themNDong() {
  const n = soDongThem(soThem.value)
  soThem.value = String(n)
  themDong(n)
}

// ---- Hai khung; phóng bản xem trước bằng lăn chuột trong khung (script của bản xem trước tự nhớ mức ở localStorage)
const chia = ref<InstanceType<typeof SplitPane> | null>(null)
const khung = ref<InstanceType<typeof PrintFrame> | null>(null)
// ← → PageUp PageDown ở trang chính lật trang bản xem trước (ndTrang của script trong khung) — huongLat bỏ qua khi đang gõ / chọn hay
// có hộp thoại, bảng nổi đang mở; nghe ở pha nổi bọt để ô nào tự xử lý phím (preventDefault) thì thôi.
function chuyenPhim(e: KeyboardEvent) {
  const d = huongLat(e, !!document.querySelector('[role="dialog"], [role="alertdialog"]'))
  if (!d) return
  const w = khung.value?.cuaSo() as (Window & { ndTrang?: (d: number) => void }) | null | undefined
  try {
    if (!w?.ndTrang) return
    e.preventDefault()
    w.ndTrang(d)
  } catch { /* khung đang nạp lại */ }
}
onMounted(() => window.addEventListener('keydown', chuyenPhim))
onBeforeUnmount(() => window.removeEventListener('keydown', chuyenPhim))

// ---- Xem PDF trong khung bên phải (18/11/2026 — người dùng: "click vào đơn thì hiển thị nội dung đơn chứ sao lại mở trang mới xem pdf
// ?"): đơn đã lưu (chuột phải → Xem PDF đơn / CCCD; đơn trên máy chủ không sửa được thì bấm) hiện ở khung xem trước, URL blob
// thu lại khi đóng / đổi; In = hộp in của trình xem PDF trong khung.
const NUT_DONG_PDF = 'Đóng'
const xemPdf = ref<{ tieu_de: string; url: string } | null>(null)
const khungPdf = ref<HTMLIFrameElement | null>(null)
let lanXem = 0
function dongPdf() {
  lanXem++
  if (xemPdf.value) URL.revokeObjectURL(xemPdf.value.url)
  xemPdf.value = null
}
async function hienPdf(x: XemPdf) {
  dongPdf()
  const l = lanXem
  try {
    const url = URL.createObjectURL(await x.lay())
    if (l !== lanXem) { URL.revokeObjectURL(url); return }
    xemPdf.value = { tieu_de: x.tieu_de, url }
  } catch (e) {
    if (l === lanXem) thongBao(e instanceof LoiApi ? e.loi : 'Không mở được file.', 'error')
  }
}
function inPdf() {
  try {
    khungPdf.value?.contentWindow?.focus()
    khungPdf.value?.contentWindow?.print()
  } catch {
    thongBao('Trình duyệt không in được khung PDF — chuột phải vào đơn → Xuất PDF rồi in file.', 'warning')
  }
}
onBeforeUnmount(dongPdf)

// ---- In đơn
const inDon = useHanhDong(async () => {
  if (!(await chuanBiIn())) return                // chỉ in bản xem trước của đúng trạng thái form lúc bấm (ND-02)
  await nextTick()
  await khung.value?.inKhung()
  daXuat.value = true
})
// 12/11/2026: Ctrl + P (⌘ + P) = nút In đơn — hộp in của trình duyệt mở từ trang chính in cả trang ứng dụng, không phải tờ đơn. Có hộp
// thoại đang mở hoặc chưa có bản xem trước (nút In đơn đang khóa) thì không nhận, phím về trình duyệt (bo-cuc.ts: laPhimIn).
function phimIn(e: KeyboardEvent) {
  if (xemPdf.value && laPhimIn(e, !!document.querySelector('[role="dialog"], [role="alertdialog"]'))) {
    e.preventDefault()
    inPdf()
    return
  }
  if (!laPhimIn(e, !!document.querySelector('[role="dialog"], [role="alertdialog"]'), !!html.value)) return
  e.preventDefault()
  void inDon.chay()
}
onMounted(() => window.addEventListener('keydown', phimIn))
onBeforeUnmount(() => window.removeEventListener('keydown', phimIn))

// ---- chế độ tripod (16/11/2026): điện thoại Bá Nin Quét cùng tài khoản ở chế độ tripod (trung_tam/routers/tripod.py); bấm Chụp mặt
// trước / mặt sau (F8 / F9) ở đây thì nó chụp vào đơn đang mở trên máy chủ (phiên đơn của tab), máy chủ xử lý ảnh khi trang hỏi. Hai nút chỉ hiện khi máy chủ báo có điện thoại tripod sẵn sàng (hỏi mỗi 4 giây).
const tripodTt = ref<TripodTt | null>(null)
let henTripod: ReturnType<typeof setInterval> | undefined
async function napTripodTt() {
  if (db.tt.diaBanId == null || document.visibilityState === 'hidden') return
  try { tripodTt.value = await docTripodTt(db.tt.diaBanId) } catch { tripodTt.value = null }
}
onMounted(() => { henTripod = setInterval(() => { void napTripodTt() }, 4000) })
onBeforeUnmount(() => clearInterval(henTripod))
const tripod = computed(() => tripodTuMayChu(tripodTt.value))
const matDangChup = ref<'' | 'truoc' | 'sau'>('')
const TEN_MAT = { truoc: 'mặt trước', sau: 'mặt sau' } as const
const chupMat = useHanhDong(async (mat: 'truoc' | 'sau') => {
  if (!don.id) return
  matDangChup.value = mat
  try {
    const r = await trungTam.post<{ anh_goc: { rong: number; cao: number; kieu: string } }>(`/api/v1/dia-ban/${db.tt.diaBanId}/tripod/chup`,
      { kieu: 'don', don_mo_id: Number(don.id), loai: mat })
    await hoiPhien()                               // phiên = đơn đang mở, máy chủ xử lý ảnh vừa chụp khi hỏi
    const a = don.tt?.anh[mat]
    const chua_dat = [...(a && !a.cat ? ['không thấy viền thẻ'] : []), ...(a?.canh_bao ?? [])]
    if (chua_dat.length) thongBao(`Đã chụp ${TEN_MAT[mat]} nhưng nên chụp lại — ${chua_dat.join(', ')}`, 'warning', 8)
    else thongBao(cauDaChup(TEN_MAT[mat], { ...r.anh_goc, canh_bao: '' }), 'success', 3)
  } finally { matDangChup.value = '' }
})
function phimChup(e: KeyboardEvent) {
  const p = phimTripod(e, !!document.querySelector('[role="dialog"], [role="alertdialog"]'))
  if (!p) return
  e.preventDefault()
  if (!tripod.value) thongBao(CAU_CHUA_CO_TRIPOD, 'warning')
  else void chupMat.chay(p === 'F8' ? 'truoc' : 'sau')
}
onMounted(() => window.addEventListener('keydown', phimChup))
onBeforeUnmount(() => window.removeEventListener('keydown', phimChup))

// ---- Lưu vào hồ sơ: hộp thoại kiểm trên đúng thân lúc mở (mã / thôn khớp với điều đang hiện), Lưu gửi lại thân đó + thôn.
// 11/11/2026 (người dùng): thiếu chữ ký / thẻ không chặn — chỉ cảnh báo; thẻ chọn được từ file máy (ảnh / PDF, nạp vào phiên đơn như
// điện thoại gửi); hồ sơ đã lưu thiếu CCCD → nút Bổ sung CCCD; ô tích tải luôn bản in gộp đơn + CCCD (PDF) sau khi lưu.
// 18/11/2026: kiểm bằng dung-don chi_kiem của máy chủ trung tâm (kiemTuDungDon; thiếu mã xã / tờ / thửa → danh
// sách "Chưa lưu được"), da_co đầy đủ của máy chủ ở daCoWeb (câu cauDaCo, nút Bổ sung CCCD), Lưu = luuWeb.
const moLuu = ref(false)
const daCoWeb = ref<DaCoTt | null>(null)
const kiem = ref<KiemLuu | null>(null)
const thonLuu = ref('')
const taiGop = ref(false)
let thanLuu: (typeof duLieu.value & { sua_id: string; form: Record<string, unknown> }) | null = null
/** Thân gửi máy chủ trung tâm (bỏ sua_id / form chỉ dùng ở trang). */
function thanWeb() {
  const { sua_id: _s, form: _f, ...w } = thanLuu!
  return w
}
async function kiemLai(): Promise<KiemLuu | null> {
  const id = db.tt.diaBanId
  if (id == null || !thanLuu) return null
  const s = suaTt.value
  try {
    const k = await dungDon(id, { ...thanWeb(), chi_kiem: true, ...(s ? { sua_id: s.id } : {}) })
    daCoWeb.value = k.da_co ?? null
    kiem.value = kiemTuDungDon(k, don.tt?.anh, s ? { id: s.id, ma: s.ma, thon: s.thon } : null)
  } catch (e) {
    const thieu = thieuTuLoi(e)
    if (!thieu) throw e
    daCoWeb.value = null
    kiem.value = { ...kiemTuDungDon({ ma: '', thon: '', thon_ds: [], canh_bao: [], da_co: null }, undefined, null), thieu }
  }
  return kiem.value
}
const moHopLuu = useHanhDong(async () => {
  sapKhiLuu()
  thanLuu = { ...duLieu.value, giay: 'don', sua_id: sua.value?.id ?? '', form: chupForm() }      // lưu luôn là đơn
  kiem.value = null
  const k = await kiemLai()
  if (!k) return
  // bổ sung CCCD (đơn mới trùng mã đã lưu): thôn của đơn đó; còn lại theo địa chỉ thửa đang hiện, cả khi sửa đơn đã lưu
  thonLuu.value = !k.sua && k.da_co?.thon && k.thon.includes(k.da_co.thon) ? k.da_co.thon : thonChonSan(k.thon, k.thon_mac_dinh, k.sua?.thon)
  moLuu.value = true
})
// Hồ sơ đã lưu thiếu CCCD và phiên đã có ảnh thẻ → nút chính là Bổ sung CCCD (chỉ thêm "<Mã> - GT.pdf" + cập nhật phiên)
// như boSungTt — đơn đó còn Đã lưu (chưa chuyển vào OCR); của ai trong địa bàn cũng được (24/11/2026)
const boSung = computed(() => !kiem.value?.sua && !!kiem.value?.da_co && !kiem.value.da_co.co_gt && (kiem.value.anh.truoc || kiem.value.anh.sau)
  && daCoWeb.value?.trang_thai === 'da_luu')
const NHAN_ANH = { chu_ky: 'Chữ ký', truoc: 'Mặt trước CCCD', sau: 'Mặt sau CCCD' } as const
// nhãn nút hộp thoại (hằng để test khớp nhãn tài liệu quét được — tests/quet_nhan_vue không đọc :label="biểu thức")
const NUT_BO_SUNG = 'Bổ sung CCCD'
const NUT_LUU_HOP = 'Lưu'
const NUT_LUU_SUA = 'Lưu thay đổi'
const NUT_CHON_TEP = 'Chọn file…'
const NUT_THAY_TEP = 'Thay bằng file…'
const NUT_ANH_CHU_KY = 'Chọn ảnh chữ ký…'
const NUT_KY_MAN_HINH = 'Ký trên màn hình…'
// Chọn file ảnh / PDF thẻ từ máy → POST multipart vào phiên đơn (cắt thẻ, đọc QR như ảnh điện thoại); xong hỏi lại phiên + kiểm lại hộp.
// 16/11/2026 (bỏ máy chủ 8510): chữ ký của đơn MỚI cũng nạp ở hộp Lưu — chọn ảnh chữ ký, hoặc Ký trên màn hình
// (components/nhap_don/KhungKy.vue: chuột / bút cảm ứng / ngón tay → PNG nền trong suốt) — vào đúng chỗ chữ ký điện thoại gửi trước đây.
const dangNap = ref('')
async function napAnh(loai: 'truoc' | 'sau' | 'chu_ky', anh: Blob, ten: string, nguon: string) {
  if (!don.id) return
  const form = new FormData()
  form.append('don_id', don.id)
  form.append('loai', loai)
  form.append('tep', anh, ten)
  dangNap.value = loai
  try {
    await napAnhDon(db.tt.diaBanId, form)
    await hoiPhien()
    if (moLuu.value) await kiemLai()                         // chữ ký nạp từ dải báo Ký bù: hộp Lưu không mở
    if (moLuuTt.value) await kiemTtLai()
    thongBao(`Đã nạp ${NHAN_ANH[loai].toLowerCase()} ${nguon}`, 'success', 3)
  } finally { dangNap.value = '' }
}
const napTep = useHanhDong(async (loai: 'truoc' | 'sau' | 'chu_ky', e: Event) => {
  const o = e.target as HTMLInputElement
  const f = o.files?.[0]
  o.value = ''
  if (f) await napAnh(loai, f, f.name, `từ file ${f.name}`)
})
const moKy = ref(false)
const kyManHinh = useHanhDong(async (anh: Blob) => {
  await napAnh('chu_ky', anh, 'chu_ky.png', 'từ khung ký trên màn hình')
  moKy.value = false
})
// Ký bù (12/11/2026): chỉ thêm chữ ký của phiên đơn vào đơn đã lưu đang mở — máy chủ dựng lại đơn từ dữ liệu ĐÃ LƯU, giữ ngày lưu đơn
const coChuKyMoi = computed(() => !!don.tt?.anh.chu_ky)
const kyBu = useHanhDong(async () => {
  // 17/11/2026: đơn đã lưu trên máy chủ — dựng lại bằng dữ liệu đã lưu kèm chữ ký của phiên đơn, giữ ngày (don-tt.ts)
  const id = db.tt.diaBanId
  if (!suaTt.value || !don.id || id == null) return
  const k = await kyBuDonTt(id, suaTt.value.id, { don_id: don.id })
  veDonMoi()
  void cotTt.value?.nap()
  thongBao(`Đã ký bù đơn ${k.ma}${k.ho_ten ? ` của ${k.ho_ten}` : ''} — đơn giữ ngày ${k.ngay.split('-').reverse().join('/')}.`, 'success')
})
const luu = useHanhDong(() => luuWeb())

// 18/11/2026: Lưu / Lưu thay đổi = lưu lên máy chủ rồi ghi thẳng vào phiên ddk_<thôn> (luuVaoHoSoTt); Bổ sung CCCD = như hộp
// Lưu lên máy chủ rồi ghi đơn vào phiên. Bản in gộp tải TRƯỚC khi đóng đơn đang mở (máy chủ chèn ảnh của đơn đang mở vào PDF).
async function luuWeb() {
  const id = db.tt.diaBanId
  if (!thanLuu || id == null) return
  const w = thanWeb()
  const dangSua = suaTt.value
  let loiPhien = ''
  let lech = 0
  try {
    if (boSung.value && daCoWeb.value) {
      loiPhien = await ghiVaoHoSoTt(id, await boSungCccdTt(id, daCoWeb.value, w), don.id)
    } else {
      const r = await luuVaoHoSoTt(id, w, thonLuu.value, thanLuu.form, dangSua)
      loiPhien = r.loiPhien
      lech = r.don.lech_chu ?? 0
    }
  } catch (e) {
    // máy chủ không ghi (đơn đang sửa vừa chuyển / người khác vừa sửa, mã vừa có đơn…): cột nạp lại, hộp lấy lại tình trạng mới
    if (e instanceof LoiApi && e.status === 409) {
      void cotTt.value?.nap()
      if (dangSua && (e.ma === 'da_chuyen' || e.ma === 'du_lieu_doi')) moLuu.value = false
      else await kiemLai().catch(() => undefined)
    }
    throw e
  }
  moLuu.value = false
  if (taiGop.value) {
    try {
      await trungTam.taiFilePost(`/api/v1/dia-ban/${id}/nhap-don/pdf`, w, (tenFile.value || 'Don_dang_ky.docx').replace(/\.docx$/, '.pdf'))
    } catch (e) {
      thongBao(e instanceof LoiApi ? e.loi : 'Chưa tải được bản in gộp — đơn đã lưu, mở đơn ở cột Theo ngày để in.', 'warning', 8)
    }
  }
  veDonMoi()
  void cotTt.value?.nap()
  if (loiPhien) thongBao(loiPhien, 'warning', 10)
  else thongBao('Đã lưu', 'success')
  if (lech) thongBao(cauLechChu(lech), 'info', 8)
}

// ---- phím tắt (18/11/2026). Ctrl / ⌘ + S (vỏ ứng dụng gọi lệnh `luu` của trang) và Ctrl / ⌘ + Enter mở hộp Lưu như bấm nút Lưu — vẫn
// qua hộp (chọn thôn, xem cảnh báo), nhưng nút chính của hộp có sẵn tiêu điểm nên Enter là lưu. Alt + N = Đơn mới (cả khi đang gõ trong
// ô). Có hộp thoại đang mở thì các phím này thôi.
const hopMo = () => !!document.querySelector('[role="dialog"], [role="alertdialog"]')
const coForm = computed(() => !!md.value && db.tt.diaBanId != null && !loiTt.value)
const coLuu = coForm
function khiPhimForm(e: KeyboardEvent) { enterSangO(e, e.currentTarget as HTMLElement) }
// coHop: phím của trang thì thôi khi có hộp thoại nào đang mở; lệnh chạy từ vỏ ứng dụng (Ctrl K — hộp Tìm trang còn đang đóng dần,
// Ctrl / ⌘ + S) chỉ xét hộp của chính trang (hộp Lưu đã mở thì không mở lại)
const hopTrangMo = () => moLuu.value || moLuuTt.value || !!hoiBo.value || moKy.value
function moLuuNhanh(coHop = true) {
  if (!coLuu.value || (coHop ? hopMo() : hopTrangMo())) return
  void moHopLuuTt.chay()
}
function donMoiNhanh(coHop = true) {
  if (coForm.value && !(coHop ? hopMo() : hopTrangMo())) void truocKhiBo(veDonMoi)
}
defineShortcuts({
  meta_enter: { usingInput: true, handler: () => moLuuNhanh() },
  alt_n: { usingInput: true, handler: () => donMoiNhanh() },
})
// nút chính của hộp Lưu có tiêu điểm khi hộp mở (Enter = Lưu); nút đang khóa (chưa có thôn, mã đã có đơn lưu) → như thường
const ID_NUT_LUU = 'nd-nut-luu'
const ID_NUT_LUU_TT = 'nd-nut-luu-tt'
function vaoNut(id: string, e: Event) {
  const n = document.getElementById(id) as HTMLButtonElement | null
  if (!n || n.disabled) return
  e.preventDefault()
  n.focus()
}
const PHIM_LUU = ['meta', 's']
const PHIM_MOI = ['alt', 'n']
usePhimTrang(() => [
  // Ctrl / ⌘ + S của vỏ ứng dụng gọi `chay` của mục luu (cả khi đang gõ trong ô); Ctrl K cũng chạy mục này
  ...(coLuu.value ? [{ nhan: 'Lưu (mở hộp Lưu, Enter để lưu)', kbds: ['meta', 'enter'], luu: true, chay: () => moLuuNhanh(false), icon: bieuTuong('save') }] : []),
  ...(coForm.value ? [
    { nhan: NUT_IN, kbds: PHIM_IN, chay: () => { if (html.value) void inDon.chay() }, icon: bieuTuong('print') },
    { nhan: NUT_MOI, kbds: PHIM_MOI, chay: () => donMoiNhanh(false), icon: bieuTuong('note_add') },
  ] : []),
  ...(tripod.value ? [
    { nhan: NUT_CHUP_TRUOC, kbds: ['F8'], chay: () => { void chupMat.chay('truoc') }, icon: bieuTuong('photo_camera') },
    { nhan: NUT_CHUP_SAU, kbds: ['F9'], chay: () => { void chupMat.chay('sau') }, icon: bieuTuong('photo_camera') },
  ] : []),
  { nhan: 'Ô kế tiếp của form', kbds: ['enter'], nhom: 'Form' },
  { nhan: 'Ô trước của form', kbds: ['shift', 'enter'], nhom: 'Form' },
  { nhan: 'Dòng dưới, cùng cột (hoặc ↓)', kbds: ['enter'], nhom: 'Lưới thửa' },
  { nhan: 'Dòng trên, cùng cột (hoặc ↑)', kbds: ['shift', 'enter'], nhom: 'Lưới thửa' },
  { nhan: 'Ô bên cạnh (con trỏ chữ ở mép ô)', kbds: ['arrowleft', 'arrowright'], nhom: 'Lưới thửa' },
  { nhan: 'Chép ô phía trên', kbds: ['meta', 'd'], nhom: 'Lưới thửa' },
  { nhan: 'Dán khối ô chép từ Excel', kbds: ['meta', 'v'], nhom: 'Lưới thửa' },
  { nhan: 'Enter ở dòng cuối: thêm dòng', kbds: ['enter'], nhom: 'Lưới thửa' },
  { nhan: 'Bôi đen nhiều ô (hoặc kéo chuột, Shift + bấm)', kbds: ['shift', 'arrowdown'], nhom: 'Lưới thửa' },
  { nhan: 'Xóa cả vùng đang bôi đen', kbds: ['delete'], nhom: 'Lưới thửa' },
  { nhan: 'Chép vùng đang bôi đen (dán sang Excel được)', kbds: ['meta', 'c'], nhom: 'Lưới thửa' },
  { nhan: 'Trang trước / trang sau', kbds: ['arrowleft', 'arrowright'], nhom: 'Bản xem trước' },
  { nhan: 'Trang trước / trang sau', kbds: ['pageup', 'pagedown'], nhom: 'Bản xem trước' },
])
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- không có tiêu đề h1 (11/11/2026, người dùng: bỏ để form lên sát mép trên) -->
    <HangDiaBanTt :co-loi="!!loiTt" @doi="napDiaBanTt" @thu-lai="thuLaiTt" />
    <template v-if="loiTt || db.tt.diaBanId == null">
      <HopThongBao v-if="loiTt" muc="error" :cau="loiTt" />
      <KhungCho v-else kieu="chia" cau="Đang đọc địa bàn trên máy chủ trung tâm…" />
    </template>
    <HopThongBao v-else-if="loiNap && !md" muc="error" :cau="''">{{ loiNap }}</HopThongBao>
    <template v-else-if="md">
      <HopThongBao v-if="baoDoi" muc="warning" :cau="baoDoi" />
      <HopThongBao v-if="loiXem" muc="error" :cau="''">{{ loiXem }}</HopThongBao>

      <div class="nd-khung">
      <!-- cột trái là đơn đã lưu trên máy chủ theo ngày, Ghép điện thoại, In cả ngày, Chuyển vào OCR, ghép chữ ký ký bù chờ (16/11/2026) -->
      <DonTrungTam ref="cotTt" :db="db" sua-duoc :dang-sua="suaTt?.id ?? ''"
                   xem-trong-trang @loi="(c: string) => loiTt = c" @mo="id => truocKhiBo(() => moDon.chay(id))" @da-xoa="khiXoaDon"
                   @xem="hienPdf" />
      <SplitPane ref="chia" class="min-w-0 flex-1" :nho-trai="KHOA_TRAI" :nho-doi="KHOA_DOI" :mac-dinh="50" xep>
        <!-- ============ khung form (bên trái, bên phải khi đã đổi chỗ) -->
        <template #trai>
        <form class="nd-form flex flex-col gap-3" autocomplete="off" @submit.prevent>
          <!-- Ba tab mẫu đơn (11/11/2026 — tab thay ô chọn xổ; chữ "Mẫu đơn" đứng trước đã bỏ, tên chỉ còn ở aria-label), căn giữa hàng
               (người dùng chọn hàng tab: "center đi"); đường gạch chân chỉ dài bằng cụm tab, không kéo hết hàng ("cho phần gạch chân
               fit theo đi") — list rộng theo nội dung, tự căn giữa; hàng hẹp thì không tràn. Hàng cao bằng hàng nút của khung xem trước. -->
          <UTooltip :text="CAU_KHOA_MAU" :disabled="!sua">
            <UTabs v-model="mauTab" :items="MAU_CHON" :content="false" variant="link" size="sm" class="w-full"
                   :ui="{ list: 'w-fit max-w-full self-center' }" aria-label="Mẫu đơn" />
          </UTooltip>
          <!-- Các ô trong một khung viền, tự cuộn, mép trên / dưới ngang khung xem trước (11/11/2026, người dùng: "đóng khung lại") -->
          <!-- Enter ở ô gõ sang ô kế, Shift + Enter ô trước (18/11/2026 — phim-nhap.ts: ô chọn và lưới nhiều thửa giữ phím của chúng) -->
          <div class="nd-than flex min-h-0 flex-1 flex-col gap-3 overflow-auto" @keydown="khiPhimForm">
          <!-- 20/11/2026 (người dùng chọn dải "Đơn đã lưu … sửa ô, chọn lại ảnh … Thôi sửa": "bỏ đi", rồi "nhớ chuyển các nút ra chỗ khác và
               chỉ sử dụng icon thôi"): bỏ câu giải thích + Thôi sửa (= nút Đơn mới); nút ký của đơn chưa ký lên thanh nút khung xem trước.
               Còn lại: cảnh báo của đơn điện thoại gửi (17/11/2026, lượt ba: phần khác đơn máy tính / không đưa được vào form). -->
          <ul v-if="sua && suaTt?.canh_bao?.length" class="list-disc pl-5 text-[13px] text-[var(--gtdd-chu-phu)]">
            <li v-for="c in suaTt.canh_bao" :key="c">{{ c }}</li>
          </ul>
          <p v-if="don.tt?.chua_doc" class="text-sm text-[var(--gtdd-chu-phu)]">{{ CAU_CHUA_DOC }}</p>

          <p class="mt-2 font-semibold">1. Người sử dụng đất</p>
          <div class="grid grid-cols-6 gap-3">
            <UFormField :id="ID_HO_TEN" label="Họ và tên" class="col-span-3"><UInput v-model="f.ho_ten" class="w-full" :class="{ 'nd-so-lai': canSoLai('ho_ten') }" /></UFormField>
            <!-- Năm sinh (16/11/2026, PL01 (2): "họ và tên bằng chữ in hoa, năm sinh theo giấy tờ nhân thân") — đọc thẻ có mã QR thì tự điền -->
            <UFormField label="Năm sinh" class="col-span-1"><UInput v-model="f.nam_sinh" class="w-full" inputmode="numeric" /></UFormField>
            <UFormField label="Số CCCD" class="col-span-2"><UInput v-model="f.cccd" class="w-full" :class="{ 'nd-so-lai': canSoLai('cccd') }" /></UFormField>
          </div>
          <p v-if="canSoLai('ho_ten') || canSoLai('cccd')" class="flex items-center gap-2 text-sm text-[var(--gtdd-chu-phu)]">
            {{ CAU_SO_LAI }}
            <UButton label="Đã so khớp" color="neutral" variant="outline" size="xs" @click="daSoLai()" />
          </p>
          <UFormField label="Địa chỉ"><OChon v-model="f.dia_chi" :items="dsThon" aria-label="Địa chỉ" /></UFormField>
          <div class="grid grid-cols-2 gap-3">
            <UFormField label="Điện thoại"><UInput v-model="f.dien_thoai" class="w-full" /></UFormField>
            <UFormField label="Hộp thư điện tử"><UInput v-model="f.email" class="w-full" /></UFormField>
          </div>
          <UTooltip :text="GOI_Y_CHUNG_QUYEN">
            <UCheckbox :model-value="f.chung_quyen" :label="NHAN_CHUNG_QUYEN" @update:model-value="(v: boolean | 'indeterminate') => batChungQuyen(v === true)" />
          </UTooltip>
          <template v-if="f.chung_quyen">
            <table class="nd-bang-cq" aria-label="Những người sử dụng chung thửa đất">
              <colgroup><col class="nd-col-stt"><col v-for="c in COT_CQ" :key="c.khoa" :style="c.rong ? { width: c.rong } : undefined"></colgroup>
              <thead><tr><th class="nd-stt">STT</th><th v-for="c in COT_CQ" :key="c.khoa">{{ c.nhan }}</th></tr></thead>
              <tbody>
                <tr v-for="(t, i) in f.cq" :key="i">
                  <UContextMenu :items="mucDongCq(i)"><td class="nd-stt">{{ i + 1 }}</td></UContextMenu>
                  <td v-for="c in COT_CQ" :key="c.khoa" :data-nhan="c.nhan">
                    <UInput v-model="t[c.khoa]" variant="none" class="nd-o" :aria-label="c.nhan" />
                  </td>
                </tr>
              </tbody>
            </table>
            <div><UButton :label="themDuocNguoi(f.cq) ? NUT_THEM_NGUOI : CAU_DU_NGUOI" color="neutral" variant="ghost" size="sm"
                         :disabled="!themDuocNguoi(f.cq)" @click="themNguoiCq" /></div>
          </template>

          <p class="mt-2 font-semibold">2. Thửa đất đăng ký</p>
          <template v-if="f.mau === 'nnN'">
            <!-- Lưới kiểu sheet Excel (11/11/2026, người dùng: "làm giống excel sheet đi"): ô liền nhau, viền mảnh, cột số dòng, ô đang gõ
                 viền đậm; ô nhập không viền riêng. Cột rộng theo % nên lưới co theo khung; tiêu đề kéo được để đổi vị trí cột (nhớ theo
                 trình duyệt — "cho phép đổi vị trí cột đi, làm responsive đi"); khung rất hẹp thì mỗi thửa thành một thẻ (CSS).
                 Ô Địa chỉ của mọi dòng điền sẵn theo thôn đang chọn ở thanh bên (don.ts: dienDiaChiMacDinh, themDong; dòng chỉ có
                 địa chỉ máy chủ coi là chưa nhập); gõ Thửa / Tờ của dòng còn trống địa chỉ thì điền nốt (dienDiaChiDong). -->
            <table ref="bangThua" class="gtdd-bang-thua" :class="{ 'gtdd-bang-thua--keo': keoCot, 'gtdd-bang-thua--dien': dien }" :title="GOI_Y_VUNG"
                   @focusout="roiLuoi" @copy="chepKhoi">
              <colgroup>
                <col class="nd-col-stt"><col v-for="c in cotThua" :key="c.khoa" :style="c.rong ? { width: c.rong } : undefined">
              </colgroup>
              <thead>
                <tr>
                  <th class="nd-stt" title="Số thứ tự dòng">STT</th>
                  <th v-for="c in cotThua" :key="c.khoa" :title="laCotSap(c.khoa) ? `${c.goi_y ? c.goi_y + ' — ' : ''}${GOI_Y_SAP}` : c.goi_y" draggable="true"
                      :class="{ 'nd-cot-pl': c.khoa === 'pl', 'nd-dang-keo': keoCot === c.khoa,
                                'nd-tha-truoc': thaCot?.khoa === c.khoa && !thaCot.sau, 'nd-tha-sau': thaCot?.khoa === c.khoa && thaCot.sau }"
                      @dragstart="batDauKeoCot(c.khoa, $event)" @dragover="keoQuaCot(c.khoa, $event)" @drop.prevent="thaVaoCot"
                      @dragend="thoiKeoCot" @click="sapTheo(c.khoa)">{{ c.nhan }}<UIcon v-if="sapCot?.khoa === c.khoa"
                      :name="bieuTuong(sapCot.giam ? 'sap_giam' : 'sap_tang')" class="nd-mui-sap" /></th>
                </tr>
              </thead>
              <tbody>
                <!-- Như Excel (người dùng: "kéo từ dòng 1 xuống dưới thì các dòng giống nhau luôn"): ô đang gõ có ô vuông ở góc phải dưới —
                     kéo xuống / lên để chép giá trị ô đó sang các dòng khác; ô vuông ở cột số dòng chép cả dòng; Ctrl + D chép ô phía
                     trên; Enter / ↓ ↑ sang dòng kế cùng cột (ô chọn giữ ↑ ↓ Enter cho danh sách xổ); ← → sang ô bên cạnh cùng dòng khi
                     con trỏ chữ đã ở mép ô hoặc cả ô đang bôi đen (ô vào bằng phím được bôi đen cả ô). Phím Tab chỉ dừng ở ba cột
                     gõ nhiều — Tờ, Thửa, Diện tích ("tôi muốn phím tab chỉ tab 3 cột tờ thửa diện tích thôi"); các ô chọn khong-tab,
                     vào bằng chuột. Ô đang gõ đánh dấu bằng lớp nd-o-dang theo oDang, KHÔNG dùng :focus-within: Chrome giữ
                     :focus-within ở các ô chọn đã Tab qua (nhiều ô cùng viền đen — "sao cái này cứ hiện đen lên vậy").
                     12/11/2026: không còn nút × cuối dòng (bấm trúng là mất cả dòng, không hỏi) — bấm chuột phải vào ô STT của dòng mở
                     menu Chèn dòng phía trên / Xóa dòng như Excel. Ô vuông kéo chép cả dòng vẫn ở ô STT: pointerdown của nó đã
                     preventDefault nên menu (chỉ nghe chuột phải / nhấn giữ trên màn cảm ứng) không chen vào thao tác kéo. -->
                <tr v-for="(r, i) in f.bang" :key="i">
                  <UContextMenu :items="mucDong(i)">
                    <td class="nd-stt" :class="{ 'nd-se-dien': seDien(i, '*') }" :title="GOI_Y_STT">{{ i + 1 }}<span class="nd-nam nd-nam--dong" :title="NAM_DONG"
                                                                                                                @pointerdown.prevent="batDauDien(i, '*', $event)" /></td>
                  </UContextMenu>
                  <td v-for="c in cotThua" :key="c.khoa" :data-nhan="c.nhan" :data-cot="c.khoa"
                      :class="{ 'nd-cot-pl': c.khoa === 'pl', 'nd-se-dien': seDien(i, c.khoa), 'nd-o-dang': oDang?.dong === i && oDang.cot === c.khoa,
                               'nd-vung': trongVung(vung, thuTuCot, i, c.khoa) }"
                      @focusin="oDang = { dong: i, cot: c.khoa }" @keydown="phimO($event, i, c.khoa)" @paste="danO($event, i, c.khoa)"
                      @pointerdown="batDauVung(i, c.khoa, $event)">
                    <UInput v-if="c.khoa === 'thua'" v-model="r.thua" variant="none" class="nd-o" aria-label="Thửa đất số" @update:model-value="dienDiaChiDong(r)" />
                    <UInput v-else-if="c.khoa === 'to'" v-model="r.to" variant="none" class="nd-o" aria-label="Tờ bản đồ số" @update:model-value="dienDiaChiDong(r)" />
                    <DauPhanLoai v-else-if="c.khoa === 'pl'" :kq="dauThua(r.to, r.thua)" />
                    <template v-else-if="c.khoa === 'dia_chi'">
                      <OChon v-if="dsThon.length" v-model="r.dia_chi" :items="thonNgan" khong-tab nhe variant="none" aria-label="Địa chỉ thửa đất (chọn thôn)" />
                      <UInput v-else v-model="r.dia_chi" variant="none" class="nd-o" tabindex="-1" aria-label="Địa chỉ thửa đất" />
                    </template>
                    <UInput v-else-if="c.khoa === 'dien_tich'" v-model="r.dien_tich" variant="none" class="nd-o" aria-label="Diện tích (m²)" />
                    <OChon v-else-if="c.khoa === 'loai_dat'" v-model="r.loai_dat" :items="dsLoai" khong-tab nhe variant="none" aria-label="Mục đích" />
                    <!-- Thời hạn / Nguồn gốc: ô chọn gõ được như mẫu một thửa — chữ ngoài danh sách gõ thẳng vào ô -->
                    <template v-else-if="c.khoa === 'thoi_han'">
                      <OChon v-model="r.thoi_han" :items="md.thoi_han" khong-tab nhe variant="none" aria-label="Thời hạn đề nghị" />
                    </template>
                    <template v-else>
                      <OChon v-model="r.nguon_goc" :items="md.nguon_goc" khong-tab nhe variant="none" aria-label="Nguồn gốc sử dụng" />
                    </template>
                    <span v-if="oDang?.dong === i && oDang.cot === c.khoa && c.khoa !== 'pl'" class="nd-nam" :title="NAM_O"
                          @pointerdown.prevent="batDauDien(i, c.khoa, $event)" />
                  </td>
                </tr>
              </tbody>
            </table>
            <div class="flex flex-wrap items-center gap-1">
              <UButton label="＋ Thêm dòng" color="neutral" variant="ghost" size="sm" @click="themNDong" />
              <UInput v-model="soThem" type="number" min="1" :max="SO_DONG_THEM_MAX" size="sm" class="w-16" :aria-label="NHAN_SO_THEM"
                      :title="NHAN_SO_THEM" @keydown.enter.prevent="themNDong" />
              <UButton v-if="!cotThuaMacDinh(thuTuCot)" label="Thứ tự cột mặc định" :icon="bieuTuong('undo')" color="neutral" variant="ghost" size="sm"
                       :title="NUT_COT_MAC_DINH" @click="cotVeMacDinh" />
            </div>
          </template>
          <template v-else>
            <div class="grid grid-cols-4 gap-3">
              <UFormField>
                <template #label><span class="flex items-center gap-1">Thửa đất số<DauPhanLoai :kq="dauThua(f.to, f.thua)" /></span></template>
                <UInput v-model="f.thua" class="w-full" />
              </UFormField>
              <UFormField>
                <!-- dấu ? (11/11/2026): ô ghi tờ cấp 2 — rê chuột xem cách quy đổi số tờ của địa bàn (md.goi_y_to, nhiều dòng) -->
                <template #label><span class="inline-flex items-center gap-1">Tờ bản đồ số
                  <!-- :ui content h-auto: hộp tooltip của Nuxt UI cao cố định một dòng (h-6), câu nhiều dòng sẽ tràn ra ngoài -->
                  <UTooltip :content="{ side: 'top' }" :delay-duration="150" :ui="{ content: 'h-auto items-start' }">
                    <template #content><p class="nd-goi-y">{{ md.goi_y_to }}</p></template>
                    <!-- tabindex -1: Chrome coi <svg> có trình nghe focus (của UTooltip) là điểm dừng Tab — Tab từ Thửa đất số phải vào thẳng ô Tờ -->
                    <UIcon :name="bieuTuong('help')" class="size-4 cursor-help text-[var(--gtdd-chu-phu)]" role="img" tabindex="-1" :aria-label="NHAN_HOI_TO" />
                  </UTooltip>
                </span></template>
                <UInput v-model="f.to" class="w-full" />
              </UFormField>
              <UFormField label="Diện tích (m²)"><UInput v-model="f.dien_tich" class="w-full" /></UFormField>
              <!-- PL01: "Diện tích: … m²: sử dụng chung: … m²; sử dụng riêng: … m²" — riêng = tổng − chung, trống: riêng = cả thửa -->
              <UFormField>
                <template #label><UTooltip :text="GOI_Y_DT_CHUNG"><span>Sử dụng chung (m²)</span></UTooltip></template>
                <UInput v-model="f.dt_chung" class="w-full" />
              </UFormField>
            </div>
            <UFormField label="Địa chỉ thửa đất"><OChon v-model="f.dia_chi_thua" :items="dsThon" aria-label="Địa chỉ thửa đất" /></UFormField>
            <div class="grid grid-cols-2 gap-3">
              <div class="flex flex-col gap-1 text-sm">
                <!-- Thẻ mã đã chọn nằm TRONG khung ô, chỗ gõ ngay sau thẻ cuối (người dùng 11/11/2026, thấy thẻ rơi xuống dưới ô: "sao cứ
                     cho ra ngoài vậy"); Backspace khi chỗ gõ trống bỏ thẻ cuối. Nhãn không bọc khung: bấm × của thẻ không nhảy vào ô. -->
                <span class="font-medium">Mục đích sử dụng (loại đất)</span>
                <div class="nd-nhieu" @keydown="phimLoai" @click="vaoOLoai">
                  <UTooltip v-for="m in f.loai[f.mau]" :key="m" :text="tenLoai[m]" :disabled="!tenLoai[m]">
                    <span class="nd-the">{{ m }}
                      <UButton :icon="bieuTuong('dong')" color="neutral" variant="link" size="xs" tabindex="-1" :aria-label="`Bỏ ${m}`"
                               class="nd-the__bo" @click.stop="boLoai(m)" /></span>
                  </UTooltip>
                  <OChon v-model="themLoai" :items="dsLoai" variant="none" aria-label="Mục đích sử dụng (loại đất)" />
                </div>
              </div>
              <!-- Nút gạt Năm | Ngày ở cuối dòng nhãn (11/11/2026, người dùng: "gộp vào 1 line" — trước là hàng radio riêng dưới ô).
                   Nút gạt đứng SAU ô trong DOM (Tab: ô → nút gạt → ô kế), CSS đặt nó lên góc phải dòng nhãn. -->
              <div class="nd-thoi-diem">
                <UFormField label="Sử dụng từ thời điểm" :ui="{ label: 'pr-24' }">
                <!-- Kiểu Năm là ô chọn năm (12/11/2026, người dùng: "là năm thì cho select năm"): xổ các năm từ năm nay lùi về 1900,
                     gõ vài số để lọc; chữ ngoài danh sách ("trước 1980") vẫn gõ thẳng vào ô như các ô chọn khác của trang. -->
                <OChon v-if="f.thoi_diem_kieu === CHI_NAM" v-model="f.thoi_diem" :items="cacNam" aria-label="Sử dụng từ thời điểm (năm)" />
                <UInput v-else v-model="f.thoi_diem_ngay" type="date" min="1900-01-01" :max="md.hom_nay" class="w-full" />
                </UFormField>
                <!-- Nút gạt Năm | Ngày: UToggleGroup chọn một (bấm lại mục đang chọn không bỏ chọn — doiKieuThoiDiem chặn null) -->
                <UToggleGroup :model-value="f.thoi_diem_kieu" :items="KIEU_THOI_DIEM" type="single" size="xs" color="neutral" variant="ghost"
                              active-color="neutral" active-variant="solid" class="nd-gat" aria-label="Kiểu thời điểm"
                              @update:model-value="doiKieuThoiDiem" />
              </div>
            </div>
            <div class="grid grid-cols-5 gap-3">
              <div class="col-span-2 flex flex-col gap-3">
                <UFormField>
                  <template #label><UTooltip :text="GOI_Y_THOI_HAN"><span>Thời hạn đề nghị</span></UTooltip></template>
                  <OChon v-model="f.thoi_han" :items="md.thoi_han" aria-label="Thời hạn đề nghị" />
                </UFormField>
              </div>
              <div class="col-span-3 flex flex-col gap-3">
                <UFormField label="Nguồn gốc sử dụng"><OChon v-model="f.nguon_goc" :items="md.nguon_goc" aria-label="Nguồn gốc sử dụng" /></UFormField>
              </div>
            </div>
          </template>
          <p v-if="!dsThon.length" class="text-sm text-[var(--gtdd-chu-phu)]">Địa bàn chưa có danh sách thôn — {{ cauKhaiDiaBan('thon') }} để chọn địa chỉ theo thôn.</p>

          <p class="mt-2 font-semibold">3. Giấy tờ nộp kèm</p>
          <!-- Một dòng: nhãn (1) (2) (3) đứng trước ô (PR #158); khung hẹp thì mỗi ô một dòng -->
          <div class="nd-giay-to">
            <UFormField v-for="i in [0, 1, 2]" :key="i" :label="`(${i + 1})`" orientation="horizontal" class="min-w-0 items-center"
                        :ui="{ wrapper: 'shrink-0', container: 'min-w-0 flex-1 mt-0' }">
              <UInput v-model="f.gt[i]" class="w-full" :aria-label="`(${i + 1})`" />
            </UFormField>
          </div>

          <!-- Ô riêng của Thông báo kết quả đăng ký đất đai (16/11/2026) — chỉ hiện khi khung xem trước đang ở Thông báo kết quả -->
          <template v-if="giay === 'tb'">
            <p class="mt-2 font-semibold">Thông báo kết quả đăng ký</p>
            <div class="grid grid-cols-2 gap-3">
              <UFormField label="Số thông báo"><UInput v-model="f.tb.so" class="w-full" placeholder="để trống: viết tay" /></UFormField>
              <UFormField label="Ngày thông báo"><UInput v-model="f.tb.ngay" type="date" class="w-full" /></UFormField>
            </div>
            <UFormField label="Nội dung xác nhận của UBND xã"><UTextarea v-model="f.tb.xac_nhan" :rows="3" autoresize class="w-full" :placeholder="GOI_Y_XAC_NHAN" /></UFormField>
            <UFormField label="Nơi nhận"><UTextarea v-model="f.tb.noi_nhan" :rows="2" autoresize class="w-full" :placeholder="GOI_Y_NOI_NHAN" /></UFormField>
          </template>
          </div>
        </form>
        </template>

        <!-- ============ khung xem trước: hàng nút biểu tượng + bản xem trước (cao kín khung) -->
        <template #phai>
        <!-- 18/11/2026: PDF của một đơn đã lưu (bấm ở cột Theo ngày, hoặc chuột phải → Xem PDF …) hiện ngay ở khung này thay
             bản xem trước của form; Đóng (hay mở đơn khác, Đơn mới) → về bản xem trước -->
        <div v-if="xemPdf" class="nd-xem flex h-full flex-col gap-3">
          <div class="nd-nut">
            <UIcon :name="bieuTuong('picture_as_pdf')" class="size-4 shrink-0" />
            <span class="min-w-0 flex-1 truncate text-sm" :title="xemPdf.tieu_de">{{ xemPdf.tieu_de }}</span>
            <UTooltip :text="NUT_IN" :kbds="PHIM_IN">
              <UButton :icon="bieuTuong('print')" color="primary" :aria-label="NUT_IN" @click="inPdf" />
            </UTooltip>
            <UTooltip :text="NUT_DONG_PDF">
              <UButton :icon="bieuTuong('dong')" color="neutral" variant="ghost" :aria-label="NUT_DONG_PDF" @click="dongPdf" />
            </UTooltip>
          </div>
          <iframe ref="khungPdf" :src="xemPdf.url" :title="xemPdf.tieu_de" class="nd-pdf min-h-0 w-full flex-1" />
        </div>
        <div v-else class="nd-xem flex h-full flex-col gap-3">
          <HopThongBao v-if="loiMau" muc="error" :cau="''">{{ loiMau }}</HopThongBao>
          <template v-else>
            <div class="nd-nut">
              <UTooltip :text="NUT_GIAY">
                <UTabs v-model="giay" :items="GIAY_CHON" :content="false" variant="pill" size="xs" aria-label="Giấy đang xem" />
              </UTooltip>
              <template v-if="tripod">
                <UTooltip :text="NUT_CHUP_TRUOC" :kbds="['F8']">
                  <UButton label="Chụp mặt trước" :icon="bieuTuong('photo_camera')" size="xs" :color="don.tt?.anh.truoc ? 'neutral' : 'primary'"
                           :variant="don.tt?.anh.truoc ? 'outline' : 'solid'" :loading="matDangChup === 'truoc'" :disabled="chupMat.dang.value"
                           @click="chupMat.chay('truoc')" />
                </UTooltip>
                <UTooltip :text="NUT_CHUP_SAU" :kbds="['F9']">
                  <UButton label="Chụp mặt sau" :icon="bieuTuong('photo_camera')" size="xs" :color="don.tt?.anh.sau ? 'neutral' : 'primary'"
                           :variant="don.tt?.anh.sau ? 'outline' : 'solid'" :loading="matDangChup === 'sau'" :disabled="chupMat.dang.value"
                           @click="chupMat.chay('sau')" />
                </UTooltip>
              </template>
              <span class="flex-1" />
              <!-- đang sửa đơn đã lưu CHƯA KÝ (20/11/2026 — trước ở dải "Đơn đã lưu …" trên form, có chữ): ký trên màn hình, chọn ảnh chữ ký,
                   Ký bù (đơn trên máy; đơn điện thoại gửi thì Lưu lên máy chủ) — chỉ biểu tượng, tên ở chú thích rê chuột -->
              <template v-if="sua && !sua.co_chu_ky">
                <UTooltip :text="`${NUT_KY_MAN_HINH} — đơn này chưa ký`">
                  <UButton :icon="bieuTuong('ky')" color="neutral" variant="ghost" :aria-label="NUT_KY_MAN_HINH" :disabled="!!dangNap" @click="moKy = true" />
                </UTooltip>
                <UTooltip :text="`${NUT_ANH_CHU_KY} — ảnh JPG / PNG chỉ có chữ ký trên nền trắng`">
                  <label class="nd-chon-tep">
                    <UButton :icon="bieuTuong('anh_chu_ky')" color="neutral" variant="ghost" :aria-label="NUT_ANH_CHU_KY" :loading="dangNap === 'chu_ky' && !moKy"
                             as="span" />
                    <input type="file" accept="image/jpeg,image/png" aria-label="Chữ ký từ file" @change="napTep.chay('chu_ky', $event)">
                  </label>
                </UTooltip>
                <UTooltip v-if="!suaTt?.tu_dien_thoai"
                          :text="coChuKyMoi ? `Ký bù — thêm chữ ký vừa có vào đơn đã lưu, đơn giữ ngày ${sua.ngay_don} (không lưu các ô đang sửa)` : 'Ký bù — chưa có chữ ký: ký trên màn hình hoặc chọn ảnh chữ ký trước'">
                  <UButton :icon="bieuTuong('ky_bu')" :color="coChuKyMoi ? 'primary' : 'neutral'" :variant="coChuKyMoi ? 'solid' : 'ghost'" aria-label="Ký bù"
                           :disabled="!coChuKyMoi" :loading="kyBu.dang.value" @click="kyBu.chay()" />
                </UTooltip>
                <USeparator orientation="vertical" class="mx-1 h-5" />
              </template>
              <!-- 17/11/2026: nút Ghép điện thoại ở đây (trước đó nằm dưới ô tìm của cột đơn — người dùng: "chuyển sang góc phải gần nút
                   đổi chỗ 2 khung"); hộp mã QR vẫn của DonTrungTam -->
              <UTooltip :text="NUT_GHEP_TEN">
                <UButton :icon="bieuTuong('smartphone')" color="neutral" variant="ghost" :aria-label="NUT_GHEP_TEN" @click="cotTt?.moGhep()" />
              </UTooltip>
              <UTooltip :text="NUT_DOI">
                <UButton :icon="bieuTuong('swap_horiz')" color="neutral" variant="ghost" class="nd-doi" :aria-label="NUT_DOI" @click="chia?.doiBen()" />
              </UTooltip>
              <UTooltip :text="TIEU_DE_PHIEU">
                <UButton :icon="bieuTuong('table_rows')" color="neutral" variant="ghost" :aria-label="TIEU_DE_PHIEU" @click="moPhieu = true" />
              </UTooltip>
              <UTooltip :text="NUT_IN" :kbds="PHIM_IN">
                <UButton :icon="bieuTuong('print')" color="primary" :aria-label="NUT_IN" :loading="inDon.dang.value" :disabled="!html" @click="inDon.chay()" />
              </UTooltip>
              <UTooltip :text="NUT_LUU" :kbds="PHIM_LUU">
                <UButton :icon="bieuTuong('tai_len')" color="neutral" variant="ghost" :aria-label="NUT_LUU" :loading="moHopLuuTt.dang.value"
                         @click="moHopLuuTt.chay()" />
              </UTooltip>
              <UTooltip :text="NUT_LUU_HO_SO">
                <UButton :icon="bieuTuong('drive_file_move')" color="neutral" variant="ghost" :aria-label="NUT_LUU_HO_SO" :loading="moHopLuu.dang.value"
                         @click="moHopLuu.chay()" />
              </UTooltip>
              <UTooltip :text="sua ? `${NUT_MOI} — thôi sửa đơn đã lưu, bỏ các thay đổi chưa lưu` : NUT_MOI" :kbds="PHIM_MOI">
                <UButton :icon="bieuTuong('note_add')" color="neutral" variant="ghost" :aria-label="NUT_MOI" @click="truocKhiBo(veDonMoi)" />
              </UTooltip>
            </div>
            <div class="min-h-0 flex-1">
              <PrintFrame v-if="html" ref="khung" :html="html" :tieu-de="tenFile.replace(/\.docx$/, '')" vua-khung />
            </div>
          </template>
        </div>
        </template>
      </SplitPane>
      </div>

      <PhieuKeThua v-model:open="moPhieu" :dia-ban="db.tt.diaBanId ?? null" :ho-ten="f.ho_ten"
                   :hoi-de="d => cauDeThua({ f, dangSua: !!sua }, d)" @ap="apPhieu" />
      <UModal v-model:open="moLuuTt" :title="suaTt ? TIEU_DE_LUU_SUA_TT : TIEU_DE_LUU_TT" :ui="{ content: 'max-w-md' }"
              :content="{ onCloseAutoFocus: khiHopDong, onOpenAutoFocus: (e: Event) => vaoNut(ID_NUT_LUU_TT, e) }">
        <template #body>
          <div v-if="kiemTt" class="flex flex-col gap-3 text-sm">
            <p v-if="suaTt">Thay đơn đã lưu <code>{{ suaTt.ma }}</code> ({{ chuThonNho }} {{ suaTt.thon }})<template v-if="suaTt.ma !== kiemTt.ma || suaTt.thon !== thonTt"> bằng <code>{{ kiemTt.ma }}</code> ở {{ chuThonNho }} {{ thonTt }}</template> — đơn (+ trang CCCD nếu có) dựng lại theo các ô đang hiện, vẫn nằm ở ngày đã lưu trong cột Theo ngày.</p>
            <p v-else>Mã hồ sơ <code>{{ kiemTt.ma }}</code> — đơn (+ trang CCCD nếu có) lưu lên máy chủ trung tâm; người khác thấy ngay ở cột Theo ngày.</p>
            <UFormField :label="nhanThon"><USelect v-model="thonTt" :items="kiemTt.thon_ds" class="w-full" :disabled="boSungTt" /></UFormField>
            <!-- ảnh của phiên đơn (đơn đang mở trên máy chủ) — điện thoại gửi, hoặc chọn file (thẻ: ảnh / PDF quét) / Ký trên màn hình
                 ở đây -->
            <ul class="nd-anh">
              <li v-for="l in (['chu_ky', 'truoc', 'sau'] as const)" :key="l">
                <UIcon :name="bieuTuong(don.tt?.anh[l] ? 'check_circle' : 'cancel')" :class="don.tt?.anh[l] ? 'text-success' : 'text-dimmed'" class="size-4" />
                <span class="flex-1">{{ NHAN_ANH[l] }}{{ don.tt?.anh[l] ? '' : ' — chưa có' }}</span>
                <label v-if="l !== 'chu_ky'" class="nd-chon-tep">
                  <UButton :label="don.tt?.anh[l] ? NUT_THAY_TEP : NUT_CHON_TEP" color="neutral" variant="outline" size="xs" :loading="dangNap === l" as="span" />
                  <input type="file" accept="image/jpeg,image/png,application/pdf" :aria-label="`${NHAN_ANH[l]} từ file`" @change="napTep.chay(l, $event)">
                </label>
                <template v-else>
                  <UButton :label="NUT_KY_MAN_HINH" color="neutral" variant="outline" size="xs" :disabled="!!dangNap" @click="moKy = true" />
                  <label class="nd-chon-tep" title="Ảnh JPG / PNG chỉ có chữ ký trên nền sáng (chụp chữ ký trên giấy)">
                    <UButton :label="NUT_ANH_CHU_KY" color="neutral" variant="ghost" size="xs" :loading="dangNap === 'chu_ky' && !moKy" as="span" />
                    <input type="file" accept="image/jpeg,image/png" aria-label="Chữ ký từ file" @change="napTep.chay('chu_ky', $event)">
                  </label>
                </template>
              </li>
            </ul>
            <p v-for="c in kiemTt.canh_bao" :key="c" class="text-[var(--gtdd-chu-phu)]">{{ c.replaceAll('<Mã>', kiemTt.ma) }}</p>
            <!-- mã đã có đơn lưu trên máy chủ: Lưu bị từ chối; đơn đó thiếu CCCD + phiên có ảnh thẻ → Bổ sung CCCD (17/11/2026) -->
            <p v-if="daCoTt" class="text-xs" :class="boSungTt ? '' : 'text-error'">{{ cauDaCo(kiemTt.ma, daCoTt, boSungTt) }}</p>
          </div>
        </template>
        <template #footer>
          <div class="flex w-full gap-2">
            <UButton label="Thôi" color="neutral" variant="outline" class="flex-1 justify-center" @click="moLuuTt = false" />
            <UButton :id="ID_NUT_LUU_TT" :label="boSungTt ? NUT_BO_SUNG : suaTt ? NUT_LUU_SUA : NUT_LUU_HOP" color="primary" class="flex-1 justify-center"
                     :loading="luuTt.dang.value || boSungCccd.dang.value" :disabled="!thonTt || (!!daCoTt && !boSungTt)"
                     @click="boSungTt ? boSungCccd.chay() : luuTt.chay()" />
          </div>
        </template>
      </UModal>

      <!-- Hỏi lại trước khi bỏ đơn đã lưu đang sửa dở (bấm đơn khác ở cột Theo ngày, Đơn mới, Thôi sửa) — 12/11/2026; từ 18/11/2026 đơn
           mới đang gõ không qua hộp này nữa (bỏ ngay, thông báo có nút Hoàn tác — truocKhiBo) -->
      <UModal :open="!!hoiBo" title="Bỏ đơn đang nhập?" :ui="{ content: 'max-w-md' }" :content="{ onCloseAutoFocus: khiHopDong }"
              @update:open="(v: boolean) => { if (!v) hoiBo = null }">
        <template #body>
          <div class="flex flex-col gap-2 text-sm">
            <p v-if="suaTt">Đơn đã lưu <code>{{ suaTt.ma }}</code> đang sửa dở — các thay đổi chưa bấm <b>Lưu lên máy chủ</b> sẽ mất, đơn đã lưu giữ nguyên như trước.</p>
            <p v-else-if="sua">Đơn đã lưu <code>{{ sua.ma }}</code> đang sửa dở — các thay đổi chưa bấm <b>Lưu vào hồ sơ</b> sẽ mất, hồ sơ đã lưu giữ nguyên như trước.</p>
          </div>
        </template>
        <template #footer>
          <div class="flex w-full gap-2">
            <UButton :label="NUT_O_LAI" color="neutral" variant="outline" class="flex-1 justify-center" @click="hoiBo = null" />
            <UButton :label="NUT_BO" color="error" class="flex-1 justify-center" @click="xacNhanBo" />
          </div>
        </template>
      </UModal>

      <KhungKy v-model:open="moKy" :dang="kyManHinh.dang.value" @xong="anh => kyManHinh.chay(anh)" />
      <UModal v-model:open="moLuu" :title="kiem?.sua ?'Lưu thay đổi vào hồ sơ đơn ĐKĐĐ' : 'Lưu vào hồ sơ đơn ĐKĐĐ'" :ui="{ content: 'max-w-md' }"
              :content="{ onCloseAutoFocus: khiHopDong, onOpenAutoFocus: (e: Event) => vaoNut(ID_NUT_LUU, e) }">
        <template #body>
          <div v-if="kiem" class="flex flex-col gap-3 text-sm">
            <template v-if="kiem.thieu.length">
              <p>Chưa lưu được:</p>
              <ul class="list-disc pl-5"><li v-for="x in kiem.thieu" :key="x">{{ x }}</li></ul>
            </template>
            <template v-else>
              <p>Mã hồ sơ <code>{{ kiem.ma }}</code></p>
              <UFormField :label="nhanThon"><USelect v-model="thonLuu" :items="kiem.thon" class="w-full" :aria-label="nhanThon" :disabled="boSung" /></UFormField>
              <!-- ảnh của phiên đơn: chọn file máy (mặt thẻ), ảnh điện thoại gửi máy chủ -->
              <ul class="nd-anh">
                <li v-for="l in (['chu_ky', 'truoc', 'sau'] as const)" :key="l">
                  <UIcon :name="bieuTuong(kiem.anh[l] ? 'check_circle' : 'cancel')" :class="kiem.anh[l] ? 'text-success' : 'text-dimmed'" class="size-4" />
                  <span class="flex-1">{{ NHAN_ANH[l] }}{{ kiem.anh[l] ? '' : ' — chưa có' }}</span>
                  <label v-if="l !== 'chu_ky'" class="nd-chon-tep">
                    <UButton :label="kiem.anh[l] ? NUT_THAY_TEP : NUT_CHON_TEP" color="neutral" variant="outline" size="xs" :loading="dangNap === l" as="span" />
                    <input type="file" accept="image/jpeg,image/png,application/pdf" :aria-label="`${NHAN_ANH[l]} từ file`" @change="napTep.chay(l, $event)">
                  </label>
                  <template v-else>
                    <UButton :label="NUT_KY_MAN_HINH" color="neutral" variant="outline" size="xs" :disabled="!!dangNap" @click="moKy = true" />
                    <label class="nd-chon-tep" title="Ảnh JPG / PNG chỉ có chữ ký trên nền sáng (chụp chữ ký trên giấy)">
                      <UButton :label="NUT_ANH_CHU_KY" color="neutral" variant="ghost" size="xs" :loading="dangNap === 'chu_ky' && !moKy" as="span" />
                      <input type="file" accept="image/jpeg,image/png" aria-label="Chữ ký từ file" @change="napTep.chay('chu_ky', $event)">
                    </label>
                  </template>
                </li>
              </ul>
              <ul v-if="kiem.canh_bao.length" class="list-disc pl-5 text-xs text-[var(--gtdd-chu-phu)]"><li v-for="x in kiem.canh_bao" :key="x">{{ x.replaceAll('<Mã>', kiem.ma) }}</li></ul>
              <p v-if="kiem.sua" class="text-xs text-[var(--gtdd-chu-phu)]">
                Thay hồ sơ đã lưu «{{ kiem.sua.ma }}» ({{ chuThonNho }} {{ kiem.sua.thon }})<template v-if="kiem.sua.ma !== kiem.ma || kiem.sua.thon !== thonLuu"> bằng «{{ kiem.ma }}» ở {{ chuThonNho }} {{ thonLuu }}</template>: ghi lại «{{ kiem.ma }} - GCN.pdf»{{ kiem.anh.truoc || kiem.anh.sau ? ` và «${kiem.ma} - GT.pdf»` : '' }}, dòng báo cáo mới (Đã kiểm) vào phiên ddk_&lt;thôn&gt;. Không xóa gì: dòng báo cáo cũ (nếu có) đặt Loại bỏ.
              </p>
              <!-- bản web: câu của hộp Lưu lên máy chủ (đơn của người khác, mã đã OCR, đơn đã chuyển…) -->
              <p v-if="daCoWeb" class="text-xs" :class="boSung ? '' : 'text-error'">{{ cauDaCo(kiem.ma, daCoWeb, boSung) }}</p>
              <p v-else-if="kiem.da_co" class="text-xs" :class="boSung ? '' : 'text-error'">
                Hồ sơ {{ kiem.ma }} đã lưu ở {{ chuThonNho }} {{ kiem.da_co.thon }}{{ kiem.da_co.co_gt ? ' (đủ CCCD) — Lưu sẽ bị từ chối, không đè.' : boSung ? ' nhưng chưa có CCCD — bấm Bổ sung CCCD để thêm «' + kiem.ma + ' - GT.pdf» và cập nhật dòng báo cáo.' : ' nhưng chưa có CCCD — nạp ảnh thẻ (điện thoại hoặc file) rồi bấm Bổ sung CCCD.' }}
              </p>
              <p v-else-if="!kiem.sua" class="text-xs text-[var(--gtdd-chu-phu)]">Ghi «{{ kiem.ma }} - GCN.pdf» (đơn){{ kiem.anh.truoc || kiem.anh.sau ? ` và «${kiem.ma} - GT.pdf» (CCCD)` : '' }} lên máy chủ vào hồ sơ đơn ĐKĐĐ của thôn {{ thonLuu }} và ghi luôn dòng báo cáo (Đã kiểm) vào phiên ddk_&lt;thôn&gt; — không OCR lại, không phải rà soát.</p>
              <UCheckbox v-model="taiGop" label="Tải luôn bản in gộp đơn + CCCD (một file PDF) sau khi lưu" />
            </template>
          </div>
        </template>
        <template v-if="kiem && !kiem.thieu.length" #footer>
          <div class="flex w-full gap-2">
            <UButton label="Thôi" color="neutral" variant="outline" class="flex-1 justify-center" @click="moLuu = false" />
            <UButton :id="ID_NUT_LUU" :label="boSung ? NUT_BO_SUNG : kiem.sua ? NUT_LUU_SUA : NUT_LUU_HOP" color="primary" class="flex-1 justify-center" :loading="luu.dang.value"
                     :disabled="!thonLuu || (!!kiem.da_co && !boSung)" @click="luu.chay()" />
          </div>
        </template>
      </UModal>
    </template>
    <KhungCho v-else kieu="chia" cau="Đang mở mẫu đơn…" />
  </div>
</template>

<style scoped>
/* Lưới nhiều thửa kiểu sheet Excel: ô liền nhau viền mảnh, tiêu đề + cột số dòng nền xám, ô nhập không viền riêng, ô đang gõ viền đậm
   (như ô được chọn của Excel). Cột rộng theo % (colgroup, table-layout: fixed) → lưới co theo khung, không cuộn ngang; tiêu đề dài hơn
   cột thì xuống dòng thay vì bị cắt "…". Không bọc khung cuộn riêng: overflow sẽ cắt danh sách xổ của ô chọn.
   border-collapse: separate + viền phải / dưới ở ô, viền trên / trái ở bảng → bo được bốn góc. */
.gtdd-bang-thua { width: 100%; table-layout: fixed; border-collapse: separate; border-spacing: 0; font-size: 13px;
  border: solid #d4d4d4; border-width: 1px 0 0 1px; border-radius: 8px; }
.gtdd-bang-thua .nd-col-stt { width: 34px; }                 /* vừa chữ STT của tiêu đề (người dùng 11/11/2026: "thêm text STT") */
.gtdd-bang-thua th, .gtdd-bang-thua td { border: solid #e0e0e0; border-width: 0 1px 1px 0; }
.gtdd-bang-thua tr > :last-child { border-right-color: #d4d4d4; }
.gtdd-bang-thua tbody tr:last-child td { border-bottom-color: #d4d4d4; }
.gtdd-bang-thua thead th:first-child { border-top-left-radius: 7px; }
.gtdd-bang-thua thead th:last-child { border-top-right-radius: 7px; }
.gtdd-bang-thua tbody tr:last-child td:first-child { border-bottom-left-radius: 7px; }
.gtdd-bang-thua tbody tr:last-child td:last-child { border-bottom-right-radius: 7px; }
.gtdd-bang-thua th { height: 30px; padding: 3px 5px; background: var(--gtdd-nen-phu); text-align: left; font-weight: 500; font-size: 12px;
  line-height: 1.2; overflow-wrap: anywhere; cursor: grab; user-select: none; }
.gtdd-bang-thua th.nd-stt { cursor: default; }
.gtdd-bang-thua .nd-mui-sap { width: 12px; height: 12px; margin-left: 2px; vertical-align: -1px; }
.gtdd-bang-thua th.nd-stt { color: inherit; font-weight: 500; line-height: 1.2; }      /* chữ STT như các tiêu đề khác; số dòng bên dưới vẫn xám */
/* kéo đổi vị trí cột: cột đang kéo mờ đi, vạch đậm ở mép cột sẽ thả vào (trước / sau) */
.gtdd-bang-thua th.nd-dang-keo { opacity: .4; }
.gtdd-bang-thua th.nd-tha-truoc { box-shadow: inset 3px 0 0 var(--gtdd-chinh); }
.gtdd-bang-thua th.nd-tha-sau { box-shadow: inset -3px 0 0 var(--gtdd-chinh); }
.gtdd-bang-thua--keo th { cursor: grabbing; }
.gtdd-bang-thua td { position: relative; height: 32px; padding: 0; vertical-align: top; background: #fff; }
/* ô vuông kéo để chép (fill handle của Excel): ở góc phải dưới ô đang gõ; ở cột số dòng (chép cả dòng) hiện khi rê chuột vào dòng */
.gtdd-bang-thua .nd-nam { position: absolute; right: -4px; bottom: -4px; z-index: 3; box-sizing: border-box; width: 9px; height: 9px;
  border: 1.5px solid #fff; background: var(--gtdd-chinh); cursor: crosshair; touch-action: none; }
.gtdd-bang-thua .nd-nam--dong { opacity: 0; }
.gtdd-bang-thua tr:hover .nd-nam--dong { opacity: 1; }
.gtdd-bang-thua--dien, .gtdd-bang-thua--dien :deep(*) { cursor: crosshair !important; user-select: none; }
.gtdd-bang-thua td.nd-se-dien { background: #ededed; box-shadow: inset 0 0 0 1px #8f8f8f; }
.gtdd-bang-thua td.nd-o-dang { box-shadow: inset 0 0 0 2px var(--gtdd-chinh); }
.gtdd-bang-thua td.nd-vung { background: color-mix(in srgb, var(--gtdd-chinh) 12%, #fff); }      /* khối đang bôi đen */
.gtdd-bang-thua td.nd-vung :deep(input) { background: transparent; }
.gtdd-bang-thua .nd-stt { padding: 0; background: var(--gtdd-nen-phu); color: var(--gtdd-chu-phu); text-align: center; font-size: 12px;
  line-height: 32px; font-variant-numeric: tabular-nums; cursor: default; }
.gtdd-bang-thua .nd-cot-pl { padding: 0; text-align: center; line-height: 32px; }
.gtdd-bang-thua th.nd-cot-pl { line-height: 24px; }
.gtdd-bang-thua :deep(.nd-o) { width: 100%; }
.gtdd-bang-thua :deep(.nd-o input) { height: 31px; padding: 0 5px; border-radius: 0; font-size: 13px; }
/* ô chọn trong lưới: không viền riêng; mũi tên ▾ chỉ hiện ở ô đang gõ (như ô danh sách của Excel) để cột hẹp không mất chỗ */
.gtdd-bang-thua :deep(.o-chon input) { height: 31px; padding: 0 5px; border-radius: 0; font-size: 13px; }
.gtdd-bang-thua td.nd-o-dang :deep(.o-chon input) { padding-right: 20px; }
.gtdd-bang-thua :deep(.o-chon [data-slot="trailing"]) { display: none; padding-inline: 4px; }
.gtdd-bang-thua td.nd-o-dang :deep(.o-chon [data-slot="trailing"]) { display: flex; }
/* Khung form hẹp (cửa sổ nhỏ, hai khung xếp trên dưới, kéo khe sát mép): tám cột không còn đủ chỗ gõ → mỗi thửa thành một thẻ hai cột,
   nhãn cột hiện trên từng ô (data-nhan), số dòng làm tiêu đề thẻ (bấm chuột phải / nhấn giữ vào đó để chèn / xóa dòng — 12/11/2026 bỏ
   nút × ở góc thẻ). Thứ tự ô trong thẻ theo thứ tự cột đã kéo. */
@container nd-form (max-width: 440px) {
  .gtdd-bang-thua, .gtdd-bang-thua tbody { display: block; border: 0; border-radius: 0; }
  .gtdd-bang-thua colgroup, .gtdd-bang-thua thead { display: none; }
  .gtdd-bang-thua tbody tr { position: relative; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); margin-bottom: 8px;
    border: solid #d4d4d4; border-width: 1px 0 0 1px; border-radius: 8px; }
  .gtdd-bang-thua tbody tr:last-child { margin-bottom: 0; }
  .gtdd-bang-thua tbody td { display: block; height: auto; border-color: #e0e0e0 !important; border-radius: 0 !important; }
  .gtdd-bang-thua tbody td[data-nhan]::before { content: attr(data-nhan); display: block; padding: 4px 6px 0; font-size: 12px; line-height: 1.2;
    color: var(--gtdd-chu-phu); text-align: left; }
  .gtdd-bang-thua tbody td.nd-stt { grid-column: 1 / -1; padding: 0 8px; text-align: left; line-height: 26px; border-radius: 7px 7px 0 0 !important; }
  .gtdd-bang-thua tbody td.nd-stt::before { content: "Thửa thứ "; }
  .gtdd-bang-thua tbody td.nd-cot-pl { text-align: left; line-height: 1.2; }
  .gtdd-bang-thua tbody td.nd-cot-pl > :deep(*) { margin: 6px 6px 7px; }
  .gtdd-bang-thua .nd-nam { display: none; }                          /* dạng thẻ: không kéo chép (Ctrl + D vẫn dùng được) */
}
/* Lưới thành viên chung quyền (Mẫu số 15a): như lưới nhiều thửa, gọn hơn; khung hẹp → mỗi người một thẻ hai cột */
.nd-bang-cq { width: 100%; table-layout: fixed; border-collapse: separate; border-spacing: 0; font-size: 13px; border: solid #d4d4d4;
  border-width: 1px 0 0 1px; border-radius: 8px; overflow: hidden;
  flex-shrink: 0; }   /* khung các ô là cột flex tự cuộn: không co thì mẫu nhiều thửa ép bảng về cao 0 (28/11/2026) */
.nd-bang-cq .nd-col-stt { width: 34px; }
.nd-bang-cq th, .nd-bang-cq td { border: solid #e0e0e0; border-width: 0 1px 1px 0; }
.nd-bang-cq th { height: 30px; padding: 3px 5px; background: var(--gtdd-nen-phu); text-align: left; font-weight: 500; font-size: 12px;
  line-height: 1.2; overflow-wrap: anywhere; }
.nd-bang-cq td { height: 32px; padding: 0; background: #fff; }
.nd-bang-cq td:focus-within { box-shadow: inset 0 0 0 2px var(--gtdd-chinh); }
.nd-bang-cq .nd-stt { padding: 0; background: var(--gtdd-nen-phu); color: var(--gtdd-chu-phu); text-align: center; font-size: 12px;
  line-height: 32px; font-variant-numeric: tabular-nums; }
.nd-bang-cq th.nd-stt { color: inherit; }
.nd-bang-cq :deep(.nd-o) { width: 100%; }
.nd-bang-cq :deep(.nd-o input) { height: 31px; padding: 0 5px; border-radius: 0; font-size: 13px; }
@container nd-form (max-width: 640px) {
  .nd-bang-cq, .nd-bang-cq tbody { display: block; border: 0; border-radius: 0; }
  .nd-bang-cq colgroup, .nd-bang-cq thead { display: none; }
  .nd-bang-cq tbody tr { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); margin-bottom: 8px; overflow: hidden;
    border: solid #d4d4d4; border-width: 1px 0 0 1px; border-radius: 8px; }
  .nd-bang-cq tbody td { display: block; height: auto; }
  .nd-bang-cq tbody td[data-nhan]::before { content: attr(data-nhan); display: block; padding: 4px 6px 0; font-size: 12px; line-height: 1.2;
    color: var(--gtdd-chu-phu); }
  .nd-bang-cq tbody td.nd-stt { grid-column: 1 / -1; padding: 0 8px; text-align: left; line-height: 26px; }
  .nd-bang-cq tbody td.nd-stt::before { content: "Người thứ "; }
}
/* Khung các ô của form: viền + bo như khung xem trước, tự cuộn; mép trên ngang khung xem trước (hàng Mẫu đơn cao bằng hàng nút) */
.nd-form { height: 100%; }
.nd-than { container: nd-form / inline-size; border: 1px solid var(--gtdd-vien); border-radius: 12px; padding: 14px 14px 16px; }
.nd-than > :first-child { margin-top: 0; }
/* Nhãn ô đậm hơn chữ thường một chút (người dùng 11/11/2026: "in đậm label lên chút xíu"); chữ gõ trong ô vẫn thường */
.nd-than label { font-weight: 500; }
.nd-than label :deep(:is(input, textarea, li)) { font-weight: 400; }
/* Ô Sử dụng từ thời điểm: nút gạt Năm | Ngày đặt tuyệt đối ở góc phải dòng nhãn; nhãn chừa chỗ (dài thì xuống dòng, không chui dưới nút) */
.nd-thoi-diem { position: relative; }
.nd-gat { position: absolute; top: -2px; right: 0; gap: 2px; padding: 2px; border-radius: 8px; background: var(--gtdd-nen-phu); }
/* Ô Mục đích (chọn nhiều): khung trông như một ô nhập, bên trong là các thẻ mã rồi tới chỗ gõ; danh sách xổ và mũi tên ▾ bám theo khung */
.nd-nhieu { position: relative; display: flex; flex-wrap: wrap; align-items: center; gap: 4px; min-height: 32px; padding: 3px 26px 3px 6px;
  border: 1px solid var(--gtdd-vien); border-radius: calc(var(--ui-radius) * 1.5); cursor: text; }
.nd-nhieu:focus-within { border-color: #0d0d0d; box-shadow: 0 0 0 1px #0d0d0d; }
.nd-nhieu :deep(.o-chon) { flex: 1 1 56px; width: auto; min-width: 56px; }
.nd-nhieu :deep(.o-chon [data-slot="root"]) { position: static; }   /* mũi tên ▾ bám góc phải của khung, không của chỗ gõ */
.nd-nhieu :deep(.o-chon input) { height: 24px; padding: 0 4px; border-radius: 0; }
.nd-nhieu :deep(.o-chon [data-slot="trailing"]) { padding-inline: 9px; }
.nd-nhieu .nd-the { font-weight: 500; }
.nd-the { display: inline-flex; align-items: center; gap: 4px; padding: 1px 8px; border-radius: 999px; background: var(--gtdd-nen-phu); font-size: 12px; }
.nd-the .nd-the__bo { padding: 0; color: var(--gtdd-chu-phu); }
.nd-goi-y { max-width: 420px; margin: 0; white-space: pre-line; font-size: 12px; line-height: 1.35; }
.nd-anh { display: flex; flex-direction: column; gap: 6px; margin: 0; padding: 0; list-style: none; font-size: 13px; }
.nd-anh li { display: flex; align-items: center; gap: 8px; }
.nd-chon-tep { position: relative; display: inline-flex; cursor: pointer; }
.nd-chon-tep input { position: absolute; inset: 0; width: 100%; opacity: 0; cursor: pointer; }
/* cột đơn đã lưu + hai khung form / xem trước: cột cao theo hai khung (SplitPane tự tính cao); cửa sổ hẹp thì xếp trên dưới */
.nd-khung { display: flex; align-items: stretch; gap: 12px; min-width: 0; }
.nd-khung--chi-cot { height: 60vh; }
@media (max-width: 859px) { .nd-khung { flex-direction: column; } }
/* ô Họ và tên / Số CCCD điền từ chữ in trên thẻ: nền vàng nhạt tới khi sửa hoặc bấm Đã so khớp */
.nd-so-lai :deep(input) { background: color-mix(in srgb, #f59e0b 22%, transparent); }
.nd-giay-to { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
@container nd-form (max-width: 520px) { .nd-giay-to { grid-template-columns: minmax(0, 1fr); gap: 8px; } }
/* cao 36 px = hàng Mẫu đơn (tab) bên form, để hai hàng đầu hai khung cùng một đường ngang */
.nd-nut { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 4px; min-height: 36px; background: var(--gtdd-nen); }
.nd-doi { margin-left: 6px; }
.nd-pdf { border: 1px solid var(--gtdd-vien); border-radius: 12px; background: #fff; }
</style>
