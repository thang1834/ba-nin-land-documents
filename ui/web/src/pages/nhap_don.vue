<script setup lang="ts">
// Trang Nhập đơn đăng ký — máy chủ trung tâm: trung_tam/routers/nhap_don.py (giấy dựng trên máy chủ — don-tt.ts: goiWeb, dungDon,
// napAnhDon). Form là trạng thái của trình duyệt, logic form ở components/nhap_don/don.ts (bản xem trước 250 ms, bản nháp, Hoàn tác
// bỏ đơn); cột Theo ngày = DonTrungTam.vue; lưới nhiều thửa = luoi-thua.ts; nhịp hỏi phiên đơn = hoi-phien-don.ts; khung xem PDF =
// xem-pdf.ts; điện thoại tripod = tiep_nhan/dung-tripod.ts. Hành vi từng phần và lịch sử các đợt yêu cầu: docs/giao-dien.md mục 3c
// (Trang Nhập đơn đăng ký) — chú thích lịch sử đầu tệp chuyển sang đó 29/11/2026 (UX-5).
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { CHIA_DEU } from '../kich-thuoc'
import { DONG_DIEN_NHANH, DONG_GHI_CHU, DONG_NGAN } from '../gioi-han'
import { TRE_TOOLTIP_MS } from '../thoi-gian'
import { useRoute, useRouter } from 'vue-router'
import { defineShortcuts } from '@nuxt/ui/composables'
import { useHoiRoiTrang } from '../components/chung/hoi-roi-trang'
import { LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { useBatPhim, usePhimTrang } from '../api/phim-trang'
import { PHIM_CHUNG_K, PHIM_NHAP_DON as KN, PHIM_NHAP_DON_FORM as KF, PHIM_NHAP_DON_LUOI as KL, PHIM_NHAP_DON_XEM as KX } from '../api/bang-phim'
import { baoLoi, thongBao } from '../api/thong-bao'
import { cauKhaiDiaBan, trangThai } from '../api/trang-thai'
import { bieuTuong } from '../bieu-tuong'
import { chuThon } from '../components/chung/cap-don-vi'
import { useDiaBanTt } from '../api/dia-ban-tt'
import HangDiaBanTt from '../components/chung/HangDiaBanTt.vue'
import CanhBaoTrung from '../components/chung/CanhBaoTrung.vue'
import DonTrungTam from '../components/nhap_don/DonTrungTam.vue'
import ChiInCccd from '../components/nhap_don/ChiInCccd.vue'
import {
  boSungCccdTt, cauDaCo, type DaCoTt, type DungDon, dungDon, ghiVaoHoSoTt, goiWeb, type KiemLuu, kiemTuDungDon, kyBuDonTt, luuVaoHoSoTt,
  napAnhDon, nhanCanhBaoDon, nhanThieuDon, taiTepLen, thanLuuDon, thieuTuLoi, thonChonSan,
} from '../components/nhap_don/don-tt'
import { layPhien, type PhienTrungTam, trungTam } from '../api/trung-tam'
import { web } from '../api/web'
import HopThongBao from '../components/chung/HopThongBao.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import OChon, { type MucChon } from '../components/chung/OChon.vue'
import PrintFrame from '../components/chung/PrintFrame.vue'
import SplitPane from '../components/chung/SplitPane.vue'
import { NUT_CHAM } from '../components/chung/man-hep'
import { cotThuaMacDinh, huongLat, KHOA_DOI, KHOA_TRAI, laPhimIn, trongVung } from '../components/nhap_don/bo-cuc'
import DauPhanLoai from '../components/nhap_don/DauPhanLoai.vue'
import PhieuKeThua from '../components/nhap_don/PhieuKeThua.vue'
import { apDungPhieu, cauDeThua, type DongPhieu, tieuDePhieu } from '../components/nhap_don/phieu-ke-thua'
import { docDienNhanh, GOI_Y_DIEN_NHANH, NUT_DIEN_NHANH } from '../components/nhap_don/dien-nhanh'
import KhungKy from '../components/nhap_don/KhungKy.vue'
import { cauLechChu } from '../components/nhap_don/doi-chieu'
import { mucNguonGoc, mucThoiHan } from '../components/nhap_don/nhan-thoi-han-nguon-goc'
import { nhanGoiYTo, nhanLoaiDat } from '../components/nhap_don/nhan-mac-dinh'
import { anhDonRust } from '../api/anh-don'
import { anhDeGui } from '../components/chup/cat_anh/gui_anh'
import { nhanCanhBaoAnhThe } from '../components/chup/chup'
import { matKeTiep, taoHangDoiNen, type MatCccd } from '../components/chup/chup-cccd'
import {
  type BanBo, CAU_KHOA_MAU, CAU_SO_LAI, cauChuaDoc, CHI_NAM, dongDonKhiRoi, dsNam, type Giay, type MaMau,
  mucMau, NGAY_THANG_NAM,
  SO_DONG_THEM_MAX, taoDon, type ThanhVien, tvTrong, SO_THANH_VIEN_TOI_DA, themDuocNguoi,
} from '../components/nhap_don/don'
import { useHoiPhienDon } from '../components/nhap_don/hoi-phien-don'
import {
  GOI_Y_SAP, GOI_Y_STT, GOI_Y_THOI_HAN, GOI_Y_VUNG, MUC_XOA_DONG, NAM_DONG, NAM_O, NHAN_SO_THEM, NUT_COT_MAC_DINH, useLuoiThua,
} from '../components/nhap_don/luoi-thua'
import { NUT_DONG_PDF, useXemPdf } from '../components/nhap_don/xem-pdf'
import { enterSangO } from '../components/nhap_don/phim-nhap'
import { chu, dinhDangNgayGio } from '../ngon-ngu'
import { cauDaChup, KHOA_CHUA_CO_TRIPOD, phimTripod } from '../components/tiep_nhan/tripod'
import { useTripodTt } from '../components/tiep_nhan/dung-tripod'
import { TRE_LUU_NHAP_MS } from '../thoi-gian'

// Tên các nút chỉ có biểu tượng (đầu tooltip; tài liệu gọi nút theo tên này) — như TEN_NUT của trang Streamlit
// 18/11/2026 (người dùng: "hover vào chỉ hiện là lưu thôi", "hover vào thì hiện đơn mới thôi"): tooltip hàng nút chỉ còn tên nút, phím
// tắt ở kbds; nút Xuất file (Word / PDF) đã bỏ — xuất từng đơn ở menu chuột phải của cột Theo ngày ("chuột phải vào từng đơn để xuất
// file thủ công, bỏ nút xuất file ở trên này đi").
const NUT_IN = computed(() => chu('nd.nut_in'))
const PHIM_IN = KN.in
const NUT_LUU = computed(() => chu('nd.nut_luu'))
const NUT_LUU_HO_SO = computed(() => chu('nd.nut_luu_ho_so'))               // hộp Lưu vào hồ sơ đơn ĐKĐĐ (ghi thẳng phiên ddk_<thôn> trên máy chủ)
const NUT_MOI = computed(() => chu('nd.nut_moi'))
const NUT_CHUP_SAU = computed(() => chu('nd.nut_chup_sau'))
const NUT_CHUP_CCCD = computed(() => chu('nd.nut_chup_cccd'))
const NUT_DOI = computed(() => chu('nd.nut_doi'))
const NUT_GHEP_TEN = computed(() => chu('nd.nut_ghep'))
// 16/11/2026 (Phụ lục 01): khung xem trước chuyển giữa đơn và Thông báo kết quả đăng ký đất đai — In / Xuất file theo giấy đang xem
// 29/12/2026: tab thứ ba Chỉ in CCCD cạnh Đơn đăng ký / Thông báo kết quả — chế độ riêng (ChiInCccd.vue), không phải giấy
// của form nên giay (don/tb gửi máy chủ dựng xem trước) giữ nguyên khi đang ở chế độ này.
const GIAY_CHON = computed<{ label: string; value: Giay | 'cccd' }[]>(() => [
  { label: chu('nd.giay_don'), value: 'don' }, { label: chu('nd.giay_tb'), value: 'tb' }, { label: chu('nd.giay_cccd'), value: 'cccd' }])
const NUT_GIAY = computed(() => chu('nd.giay_dang_xem'))
const GOI_Y_XAC_NHAN = computed(() => chu('nd.goi_y_xac_nhan'))
const GOI_Y_NOI_NHAN = computed(() => chu('nd.goi_y_noi_nhan'))

const { md, baoDoi, loiNap, f, giay, html, tenFile, loiMau, loiXem, duLieu, napMacDinh, chuanBiIn, donMoi, don, hoiPhien, dienDiaChiDong, themDong,
  chenDong, xoaDong, phanLoai, dauThua, sua, chupForm, moDaLuu, daGo, canSoLai, daSoLai, luuNhap, chupBo, hoanTacBo, batChungQuyen, sapBang, sapKhiLuu } = taoDon(goiWeb(() => db.tt.diaBanId, () => trangThai.nguCanh?.tdp ?? ''), {
  baoDien: cau => thongBao(cau, 'success'),
  baoNhap: luc => thongBao(chu('nd.bao_nhap', { luc: gioPhut(luc) }), 'info'),
  baoNhapSua: luc => thongBao(chu('nd.bao_nhap_sua', { luc: gioPhut(luc) }), 'info'),
  luonPhien: () => true,
  nguoi: () => web.email,
})
function gioPhut(luc: number) { return dinhDangNgayGio(new Date(luc), { hour: '2-digit', minute: '2-digit' }) }
// Bản nháp: form / phiên đổi → ghi lại sau một nhịp (don.ts: luuNhap — đơn mới đang gõ; đơn đã lưu đang sửa ghi nháp riêng theo id)
let henNhap: ReturnType<typeof setTimeout> | undefined
watch(() => JSON.stringify(f) + '|' + don.id, () => { clearTimeout(henNhap); henNhap = setTimeout(luuNhap, TRE_LUU_NHAP_MS) })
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
    loiTt.value = e instanceof LoiApi ? e.loi : chu('nd.loi_doc_dia_ban')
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
// 14/12/2026 — Điền nhanh tờ thửa (components/nhap_don/dien-nhanh.ts): như bản mobile, mỗi dòng một thửa "tờ thửa"
// ("1 2" hay "1_2" là tờ 1 thửa 2, thêm diện tích nếu có) gõ/dán vào hộp dưới lưới rồi áp vào bảng như phiếu kê thửa.
const moDienNhanh = ref(false)
const chuDienNhanh = ref('')
const dongDienNhanh = computed(() => docDienNhanh(chuDienNhanh.value))
function apDienNhanh() {
  try {
    thongBao(apDungPhieu({ f, dangSua: !!sua.value, themDong: () => themDong(), dienDiaChiDong }, dongDienNhanh.value).cau, 'success')
    chuDienNhanh.value = ''
    moDienNhanh.value = false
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
const TIEU_DE_LUU_TT = computed(() => chu('nd.tieu_de_luu_tt'))
const TIEU_DE_LUU_SUA_TT = computed(() => chu('nd.tieu_de_luu_sua_tt'))
// tiêu đề hộp Lưu vào hồ sơ (hằng để bộ quét nhãn của tests/test_tai_lieu_khop_ma.py thấy — không đọc :title="biểu thức")
const TIEU_DE_LUU_HS = computed(() => chu('nd.tieu_de_luu_hs'))
const TIEU_DE_LUU_HS_SUA = computed(() => chu('nd.tieu_de_luu_hs_sua'))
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
  thongBao(chu(dangSua ? 'nd.da_luu_sua_tt' : 'nd.da_luu_tt'), 'success')
  for (const c of d.canh_bao) thongBao(nhanCanhBaoDon(c), 'warning', 8)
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
  thongBao(chu('nd.da_bo_sung_cccd', { ma }), 'success')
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
const NUT_BO = computed(() => chu('nd.nut_bo'))
const NUT_O_LAI = computed(() => chu('nd.nut_o_lai'))
const NUT_HOAN_TAC = computed(() => chu('nd.hoan_tac'))
const CAU_HOAN_TAC_DANG_GO = computed(() => chu('nd.cau_hoan_tac_dang_go'))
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
  thongBao(ten ? chu('nd.da_bo_don_ten', { ten }) : chu('nd.da_bo_don'), 'info', 8, [{ label: NUT_HOAN_TAC.value, onClick: () => hoanTac(so) }])
}
function hoanTac(so: number) {
  if (banBo?.so !== so) { thongBao(chu('nd.chi_hoan_tac_gan_nhat'), 'warning'); return }
  if (daGo()) { thongBao(CAU_HOAN_TAC_DANG_GO.value, 'warning'); return }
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
useHoiRoiTrang(() => conDoKhiRoi() ? chu('nd.cau_roi_trang') : '')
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
// 01/12/2026 (UX-6): cửa sổ dưới 1536 px, hàng tab không đủ chỗ (1024 px, ba cột) thì cuộn ngang trong khung, tên tab giữ đủ chữ (trước
// bị cắt "Đấ…"); màn cảm ứng tab cao 40 px — như hàng tab Tiến độ
const UI_TAB_MAU = { list: 'w-fit max-w-full self-center max-2xl:overflow-x-auto max-2xl:overflow-y-hidden max-2xl:[scrollbar-width:thin]',
  trigger: 'max-2xl:shrink-0 pointer-coarse:min-h-10', indicator: 'max-2xl:bottom-0' }
const NHAN_HOI_TO = computed(() => chu('nd.hoi_to'))
const GOI_Y_DT_CHUNG = computed(() => chu('nd.goi_y_dt_chung'))
// hai nấc của nút gạt kiểu thời điểm (UToggleGroup): chữ ngắn trên nút, tên đầy đủ (giá trị gửi máy chủ) ở aria-label
const KIEU_THOI_DIEM = computed(() => [{ value: CHI_NAM, label: chu('nd.nam'), 'aria-label': chu('nd.chi_nam') }, { value: NGAY_THANG_NAM, label: chu('nd.ngay'), 'aria-label': chu('nd.ngay_thang_nam') }])
/** UToggleGroup chọn một cho bấm lại mục đang chọn để bỏ chọn (giá trị null): ở đây luôn phải có một kiểu → bỏ qua null. */
function doiKieuThoiDiem(v: unknown) { if (typeof v === 'string' && v) f.thoi_diem_kieu = v }
const cacNam = computed(() => md.value ? dsNam(md.value.hom_nay) : [])
let lanNguCanh = -1
watch(() => trangThai.lanDoiNguCanh, n => { void napMacDinh(lanNguCanh >= 0 && n !== lanNguCanh); lanNguCanh = n }, { immediate: true })
// mặc định theo địa bàn trên máy chủ trung tâm — id địa bàn có sau khi trang đọc danh sách địa bàn (napDiaBanTt)
watch(() => db.tt.diaBanId, (id, cu) => { if (id != null) void napMacDinh(cu != null && id !== cu) })

// Phiên đơn điện thoại: hỏi theo nhịp khi tab đang hiện, hỏi ngay khi có tiêu điểm / hiện lại — nhap_don/hoi-phien-don.ts
useHoiPhienDon({ don, hoiPhien })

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
const tenLoai = computed(() => Object.fromEntries((md.value?.loai_dat[f.mau] ?? []).map(([m, t]) => [m, nhanLoaiDat(m, t)])))
const dsThon = computed(() => md.value?.dia_chi_thon ?? [])
// mã loại đất: ô và thẻ chỉ ghi mã, tên loại đất là chữ phụ trong danh sách (người dùng 11/11/2026: "ko để dấu -")
const dsLoai = computed<MucChon[]>(() => (md.value?.loai_dat[f.mau] ?? []).map(([m, t]) => ({ value: m, label: m, phu: nhanLoaiDat(m, t) })))
const thonNgan = computed<MucChon[]>(() => dsThon.value.map(a => ({ value: a, label: a.split(',')[0]! })))
// nhãn gợi ý Thời hạn / Nguồn gốc theo ngôn ngữ, giá trị gửi máy chủ/in trên đơn giữ nguyên (#1046 đợt 116)
const dsThoiHan = computed<MucChon[]>(() => mucThoiHan(md.value?.thoi_han ?? []))
const dsNguonGoc = computed<MucChon[]>(() => mucNguonGoc(md.value?.nguon_goc ?? []))
const MAU_CHON = computed(() => mucMau(md.value?.mau ?? [], f.mau, !!sua.value))      // đang sửa đơn đã lưu: tab loại khác khóa

// ---- lưới nhiều thửa (mẫu nnN): cột kéo đổi chỗ / sắp, gõ như Excel, bôi đen khối, menu chuột phải ô STT — nhap_don/luoi-thua.ts
const bangThua = ref<HTMLTableElement | null>(null)
const {
  cotThua, thuTuCot, keoCot, thaCot, batDauKeoCot, keoQuaCot, thaVaoCot, thoiKeoCot, sapCot, laCotSap, sapTheo, cotVeMacDinh,
  oDang, dien, roiLuoi, seDien, batDauDien, phimO, danO, vung, batDauVung, chepKhoi, mucDong, soThem, themNDong,
} = useLuoiThua({ f, md, phanLoai, themDong, chenDong, xoaDong, dienDiaChiDong, sapBang }, bangThua)
// ---- chung quyền (Mẫu số 15a, 27/11/2026, người dùng: form có ô tick "Có chung quyền", tick thì nhập danh sách thành viên, đơn in kèm
// trang 15a): lưới gõ đơn giản cột (2)–(8) của mẫu; chuột phải vào ô STT → Xóa dòng; Enter sang ô kế như các ô khác của form.
const NHAN_CHUNG_QUYEN = computed(() => chu('nd.chung_quyen'))
const GOI_Y_CHUNG_QUYEN = computed(() => chu('nd.goi_y_chung_quyen'))
const COT_CQ = computed<{ khoa: keyof ThanhVien; nhan: string; rong?: string }[]>(() => [
  { khoa: 'ho_ten', nhan: chu('nd.cq_ho_ten'), rong: 'var(--gtdd-khoang-20-phan-tram)' }, { khoa: 'nam_sinh', nhan: chu('nd.cq_nam_sinh'), rong: 'var(--gtdd-khoang-9-phan-tram)' },
  { khoa: 'loai_giay_to', nhan: chu('nd.cq_loai_giay_to'), rong: 'var(--gtdd-khoang-10-phan-tram)' }, { khoa: 'so_giay_to', nhan: chu('nd.cq_so_giay_to'), rong: 'var(--gtdd-khoang-15-phan-tram)' },
  { khoa: 'ngay_cap', nhan: chu('nd.cq_ngay_cap'), rong: 'var(--gtdd-khoang-12-phan-tram)' }, { khoa: 'noi_cap', nhan: chu('nd.cq_noi_cap') }, { khoa: 'dia_chi', nhan: chu('nd.cq_dia_chi') },
])
const mucDongCq = (i: number) => [
  { label: chu(MUC_XOA_DONG), icon: bieuTuong('delete'), color: 'error' as const, onSelect: () => { f.cq.splice(i, 1) } },
]
// Chữ "Thôn" của hộp Lưu theo cấp địa bàn (xã → Thôn, phường → TDP — cap-don-vi.ts)
const capXa = computed(() => db.tt.dsDiaBan.find(d => d.id === db.tt.diaBanId)?.cap_xa ?? '')
const nhanThon = computed(() => chuThon(capXa.value))
const chuThonNho = computed(() => nhanThon.value.replace(/^Thôn/, 'thôn'))
const NUT_THEM_NGUOI = computed(() => chu('nd.them_nguoi'))
const CAU_DU_NGUOI = computed(() => chu('nd.du_nguoi', { so: SO_THANH_VIEN_TOI_DA }))
function themNguoiCq() { if (themDuocNguoi(f.cq)) f.cq.push({ ...tvTrong(), loai_giay_to: 'CCCD' }) }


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
useBatPhim(chuyenPhim)

// ---- Xem PDF trong khung bên phải (đơn đã lưu: chuột phải → Xem PDF đơn / CCCD) — nhap_don/xem-pdf.ts
const khungPdf = ref<HTMLIFrameElement | null>(null)
const { xemPdf, dongPdf, hienPdf, inPdf } = useXemPdf(khungPdf)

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
  if (cheDoCccd.value && laPhimIn(e, !!document.querySelector('[role="dialog"], [role="alertdialog"]'))) {
    e.preventDefault()
    void chiIn.value?.inCccd()
    return
  }
  if (xemPdf.value && laPhimIn(e, !!document.querySelector('[role="dialog"], [role="alertdialog"]'))) {
    e.preventDefault()
    inPdf()
    return
  }
  if (!laPhimIn(e, !!document.querySelector('[role="dialog"], [role="alertdialog"]'), !!html.value)) return
  e.preventDefault()
  void inDon.chay()
}
useBatPhim(phimIn)

// ---- chế độ tripod (16/11/2026): điện thoại Bá Nin Quét cùng tài khoản ở chế độ tripod (trung_tam/routers/tripod.py); bấm một nút
// Chụp CCCD duy nhất (29/12/2026 — Walter: hai nút mặt trước / mặt sau hơi thừa, chụp xong phải chờ load mới chụp tiếp được) thì nó
// chụp mặt kế tiếp còn thiếu vào đơn đang mở trên máy chủ (phiên đơn của tab). Nút chỉ hiện khi máy chủ báo có điện thoại tripod sẵn
// sàng (hỏi mỗi 4 giây — tiep_nhan/dung-tripod.ts). F8 = nút chính (mặt kế tiếp; đủ hai mặt thì chụp lại mặt trước), F9 = chụp
// (lại) mặt sau. Điện thoại tripod chỉ chụp một lệnh một lúc và phải lật thẻ giữa hai mặt: "liên tiếp" là ấn cùng một nút lần hai
// ngay khi lật xong, không tự chụp mặt sau.
// Chụp xong mặt trước là chụp tiếp mặt sau ngay — không chờ cắt thẻ/đọc QR/chữ in: hỏi phiên (máy chủ xử lý ảnh + OCR) chạy
// nền qua hàng đợi tuần tự, xong thì xem trước tự cập nhật, cảnh báo chụp lại hiện khi có kết quả nền (#1767/#1768).
const { tripod } = useTripodTt(() => db.tt.diaBanId)
const matDangChup = ref<'' | MatCccd>('')
/** Mặt đã chụp, ảnh gốc đã ghi trên máy chủ, đang chờ cắt/đọc thẻ nền (hoiPhien) — tính là đã có để nút sang mặt kế tiếp ngay. */
const matChoXuLy = reactive<Record<MatCccd, boolean>>({ truoc: false, sau: false })
const hangXuLyNen = taoHangDoiNen()                // hoiPhien nền tuần tự: lượt sau không đè kết quả/cảnh báo của lượt trước
watch(() => don.id, () => { matChoXuLy.truoc = false; matChoXuLy.sau = false })
const TEN_MAT = computed(() => ({ truoc: chu('nd.mat_truoc'), sau: chu('nd.mat_sau') }))
/** Mặt nút chính chụp kế tiếp; đủ hai mặt → chụp lại mặt trước (F9 chụp lại mặt sau). */
const matKe = computed<MatCccd | null>(() => matKeTiep({
  truoc: !!don.tt?.anh.truoc || matChoXuLy.truoc,
  sau: !!don.tt?.anh.sau || matChoXuLy.sau,
}))
const duHaiMat = computed(() => matKe.value === null)
/** Mặt nút chính chụp khi bấm: mặt kế tiếp, đủ hai mặt thì chụp lại mặt trước. */
const matChup = computed<MatCccd>(() => matKe.value ?? 'truoc')
const NUT_CHUP_MAT_KE = computed(() => chu(duHaiMat.value ? 'nd.chup_lai_cccd_mat' : 'nd.chup_cccd_mat', { mat: TEN_MAT.value[matChup.value] }))
const chupMat = useHanhDong(async (mat: MatCccd) => {
  if (!don.id) return
  matDangChup.value = mat
  try {
    const r = await trungTam.post<{ anh_goc: { rong: number; cao: number; kieu: string } }>(`/api/v1/dia-ban/${db.tt.diaBanId}/tripod/chup`,
      { kieu: 'don', don_mo_id: Number(don.id), loai: mat })
    // ảnh gốc đã ghi: mở nút chụp mặt kế tiếp ngay, cắt thẻ/đọc QR/OCR chạy nền qua hoiPhien (trước đây await hoiPhien trong
    // thân khóa nút nên phải chờ xử lý mặt trước xong mới ấn chụp mặt sau được)
    matChoXuLy[mat] = true
    thongBao(cauDaChup(TEN_MAT.value[mat], { ...r.anh_goc, canh_bao: '' }), 'success', 3)
    void hangXuLyNen.them(async () => {
      try {
        await hoiPhien()                           // phiên = đơn đang mở, máy chủ xử lý ảnh vừa chụp khi hỏi
        const a = don.tt?.anh[mat]
        const chua_dat = [...(a && !a.cat ? [chu('nd.khong_thay_vien')] : []), ...(a?.canh_bao ?? []).map(nhanCanhBaoAnhThe)]
        if (chua_dat.length) thongBao(chu('nd.da_chup_chua_dat', { mat: TEN_MAT.value[mat], ly_do: chua_dat.join(', ') }), 'warning', 8)
      } finally { matChoXuLy[mat] = false }
    }).catch(() => undefined)
  } finally { matDangChup.value = '' }
})
// chế độ Chỉ in CCCD: tab thứ ba cạnh hai tab giấy; quay lại Đơn/Thông báo thì đặt lại phiên form là đơn đang mở mới nhất
// (phiên người Chỉ in CCCD vừa là mới nhất — điện thoại ghép phải gửi ảnh vào đúng đơn đang nhập)
const cheDoCccd = ref(false)
const chiIn = ref<InstanceType<typeof ChiInCccd> | null>(null)
const giayTab = computed<Giay | 'cccd'>({
  get: () => (cheDoCccd.value ? 'cccd' : giay.value),
  set: v => {
    if (v === 'cccd') { cheDoCccd.value = true; return }
    if (cheDoCccd.value) { cheDoCccd.value = false; void hoiPhien(true) }
    giay.value = v
  },
})
function phimChup(e: KeyboardEvent) {
  const p = phimTripod(e, !!document.querySelector('[role="dialog"], [role="alertdialog"]'))
  if (!p) return
  e.preventDefault()
  if (cheDoCccd.value) void chiIn.value?.chup()          // Chỉ in CCCD: F8/F9 đều chụp mặt tiếp theo (không tripod: mở camera máy tính)
  else if (!tripod.value) thongBao(chu(KHOA_CHUA_CO_TRIPOD), 'warning')
  else void chupMat.chay(p === 'F8' ? matChup.value : 'sau')
}
useBatPhim(phimChup)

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
const NHAN_ANH = computed(() => ({ chu_ky: chu('nd.nhan_chu_ky'), truoc: chu('nd.nhan_mat_truoc'), sau: chu('nd.nhan_mat_sau') }))
// nhãn nút hộp thoại (hằng để test khớp nhãn tài liệu quét được — tests/quet_nhan_vue không đọc :label="biểu thức")
const NUT_BO_SUNG = computed(() => chu('nd.nut_bo_sung'))
const NUT_LUU_HOP = computed(() => chu('nd.nut_luu'))
const NUT_LUU_SUA = computed(() => chu('nd.nut_luu_sua'))
const NUT_CHON_TEP = computed(() => chu('nd.nut_chon_tep'))
const NUT_THAY_TEP = computed(() => chu('nd.nut_thay_tep'))
const NUT_ANH_CHU_KY = computed(() => chu('nd.nut_anh_chu_ky'))
const NUT_KY_MAN_HINH = computed(() => chu('nd.nut_ky_man_hinh'))
// Chọn file ảnh / PDF thẻ từ máy → POST multipart vào phiên đơn (cắt thẻ, đọc QR như ảnh điện thoại); xong hỏi lại phiên + kiểm lại hộp.
// 16/11/2026 (bỏ máy chủ 8510): chữ ký của đơn MỚI cũng nạp ở hộp Lưu — chọn ảnh chữ ký, hoặc Ký trên màn hình
// (components/nhap_don/KhungKy.vue: chuột / bút cảm ứng / ngón tay → PNG nền trong suốt) — vào đúng chỗ chữ ký điện thoại gửi trước đây.
/** Số việc nạp nền đang chờ của từng loại ảnh (> 0 = loại đó đang xử lý; loại kia vẫn nạp được, không bị bỏ lặng lẽ). */
const dangNap = reactive<Record<'truoc' | 'sau' | 'chu_ky', number>>({ truoc: 0, sau: 0, chu_ky: 0 })
const hangNapNen = taoHangDoiNen()
/** Gửi một ảnh vào phiên đơn rồi hỏi lại phiên/kiểm lại hộp — thân của một việc trong hàng đợi nền. */
async function guiNap(loai: 'truoc' | 'sau' | 'chu_ky', donId: string, anh: Blob, ten: string, nguon: string, qr: Blob[] = []) {
  const form = new FormData()
  form.append('don_id', donId)
  form.append('loai', loai)
  form.append('tep', anh, ten)
  for (const v of qr) form.append('qr', v, 'qr.jpg')        // vùng mã QR cắt từ ảnh gốc (cat_trang.ts vungQr)
  await napAnhDon(db.tt.diaBanId, form)
  await hoiPhien()
  if (moLuu.value) await kiemLai()                         // chữ ký nạp từ dải báo Ký bù: hộp Lưu không mở
  if (moLuuTt.value) await kiemTtLai()
  thongBao(chu('nd.da_nap_anh', { anh: NHAN_ANH.value[loai].toLowerCase(), nguon }), 'success', 3)
}
/** Xếp một việc nạp nền: trả lời ngay để nạp mặt kế tiếp; lỗi hiện qua thông báo như trước, không chặn mặt kia. */
function napNen(loai: 'truoc' | 'sau' | 'chu_ky', viec: (donId: string) => Promise<void>) {
  const donId = don.id
  if (!donId) return
  dangNap[loai]++
  void hangNapNen.them(async () => {
    try {
      await viec(donId)
    } catch (e) {
      baoLoi(e instanceof LoiApi ? e : new LoiApi(0, 'loi_trinh_duyet', chu('chung.loi_trinh_duyet_tai_lai')))
    } finally { dangNap[loai]-- }
  }).catch(() => undefined)
}
/** Nạp một ảnh sẵn có (chữ ký khung ký) theo hàng đợi nền tuần tự (29/12/2026). */
function napAnh(loai: 'truoc' | 'sau' | 'chu_ky', anh: Blob, ten: string, nguon: string, qr: Blob[] = []) {
  napNen(loai, donId => guiNap(loai, donId, anh, ten, nguon, qr))
}
function napTep(loai: 'truoc' | 'sau' | 'chu_ky', e: Event) {
  const o = e.target as HTMLInputElement
  const f = o.files?.[0]
  o.value = ''
  if (!f) return
  // chọn file mặt trước xong chọn tiếp mặt sau được ngay: cắt + gửi mặt trước chạy nền trong hàng đợi
  napNen(loai, async donId => {
    // 02/12/2026 (GĐ5 F): máy chủ chạy bản Rust của nạp ảnh (api/anh-don.ts) → mặt thẻ cắt ngay trên trình duyệt kèm vùng mã QR gốc
    // (cat_anh/gui_anh.ts); không thì gửi tệp gốc như trước (máy chủ tự cắt). PDF / ảnh không thấy thẻ gửi nguyên
    const g = loai === 'chu_ky' || !anhDonRust() ? { anh: f, ten: f.name, qr: [] as Blob[] } : await anhDeGui(f, 'GT', true)
    await guiNap(loai, donId, g.anh, g.ten, chu('nd.nguon_tu_file', { ten: f.name }), g.qr)
  })
}
const moKy = ref(false)
const kyManHinh = useHanhDong(async (anh: Blob) => {
  napAnh('chu_ky', anh, 'chu_ky.png', chu('nd.nguon_khung_ky'))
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
  thongBao(chu('nd.da_ky_bu', { ma: k.ma, cua: k.ho_ten ? chu('nd.cua_chu', { ten: k.ho_ten }) : '', ngay: k.ngay.split('-').reverse().join('/') }), 'success')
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
      thongBao(e instanceof LoiApi ? e.loi : chu('nd.chua_tai_gop'), 'warning', 8)
    }
  }
  veDonMoi()
  void cotTt.value?.nap()
  if (loiPhien) thongBao(loiPhien, 'warning', 10)
  else thongBao(chu('nd.da_luu'), 'success')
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
  [KN.luu.join('_')]: { usingInput: true, handler: () => moLuuNhanh() },
  [KN.moi.join('_')]: { usingInput: true, handler: () => donMoiNhanh() },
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
const PHIM_LUU = PHIM_CHUNG_K.luu
const PHIM_MOI = KN.moi
usePhimTrang(() => [
  // Ctrl / ⌘ + S của vỏ ứng dụng gọi `chay` của mục luu (cả khi đang gõ trong ô); Ctrl K cũng chạy mục này
  ...(coLuu.value ? [{ nhan: chu('nd.phim_luu'), kbds: KN.luu, luu: true, chay: () => moLuuNhanh(false), icon: bieuTuong('save') }] : []),
  ...(coForm.value ? [
    { nhan: NUT_IN.value, kbds: PHIM_IN, chay: () => { if (html.value) void inDon.chay() }, icon: bieuTuong('print') },
    { nhan: NUT_MOI.value, kbds: PHIM_MOI, chay: () => donMoiNhanh(false), icon: bieuTuong('note_add') },
  ] : []),
  ...(tripod.value ? [
    { nhan: cheDoCccd.value ? NUT_CHUP_CCCD.value : NUT_CHUP_MAT_KE.value, kbds: KN.chup_cccd,
      chay: () => { if (cheDoCccd.value) void chiIn.value?.chup(); else void chupMat.chay(matChup.value) }, icon: bieuTuong('photo_camera') },
    ...(cheDoCccd.value ? [] : [{ nhan: NUT_CHUP_SAU.value, kbds: KN.chup_sau, chay: () => { void chupMat.chay('sau') }, icon: bieuTuong('photo_camera') }]),
  ] : []),
  { nhan: chu('nd.phim_o_ke'), kbds: KF.o_ke, nhom: chu('nd.nhom_form') },
  { nhan: chu('nd.phim_o_truoc'), kbds: KF.o_truoc, nhom: chu('nd.nhom_form') },
  { nhan: chu('nd.phim_dong_duoi'), kbds: KL.xuong, nhom: chu('nd.nhom_luoi') },
  { nhan: chu('nd.phim_dong_tren'), kbds: KL.len, nhom: chu('nd.nhom_luoi') },
  { nhan: chu('nd.phim_o_ben'), kbds: KL.ben, nhom: chu('nd.nhom_luoi') },
  { nhan: chu('nd.phim_chep_tren'), kbds: KL.chep_tren, nhom: chu('nd.nhom_luoi') },
  { nhan: chu('nd.phim_dan_khoi'), kbds: KL.dan, nhom: chu('nd.nhom_luoi') },
  { nhan: chu('nd.phim_them_dong'), kbds: KL.them_dong, nhom: chu('nd.nhom_luoi') },
  { nhan: chu('nd.phim_boi_den'), kbds: KL.boi_den, nhom: chu('nd.nhom_luoi') },
  { nhan: chu('nd.phim_xoa_vung'), kbds: KL.xoa_vung, nhom: chu('nd.nhom_luoi') },
  { nhan: chu('nd.phim_chep_vung'), kbds: KL.chep_vung, nhom: chu('nd.nhom_luoi') },
  { nhan: chu('nd.phim_lat_trang'), kbds: KX.lat, nhom: chu('nd.nhom_xem_truoc') },
  { nhan: chu('nd.phim_lat_trang'), kbds: KX.lat_trang, nhom: chu('nd.nhom_xem_truoc') },
])
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- không có tiêu đề h1 (11/11/2026, người dùng: bỏ để form lên sát mép trên) -->
    <HangDiaBanTt :co-loi="!!loiTt" @doi="napDiaBanTt" @thu-lai="thuLaiTt" />
    <template v-if="loiTt || db.tt.diaBanId == null">
      <HopThongBao v-if="loiTt" muc="error" :cau="loiTt" />
      <KhungCho v-else kieu="chia" :cau="chu('nd.dang_doc_dia_ban')" />
    </template>
    <HopThongBao v-else-if="loiNap && !md" muc="error" :cau="''">{{ loiNap }}</HopThongBao>
    <template v-else-if="md">
      <HopThongBao v-if="baoDoi" muc="warning" :cau="baoDoi" />
      <HopThongBao v-if="loiXem" muc="error" :cau="''">{{ loiXem }}</HopThongBao>

      <div class="nd-khung" :style="{ '--nd-thua-thu': `'${chu('nd.thua_thu')}'`, '--nd-nguoi-thu': `'${chu('nd.nguoi_thu')}'` }">
      <!-- cột trái là đơn đã lưu trên máy chủ theo ngày, Ghép điện thoại, In cả ngày, Chuyển vào OCR, ghép chữ ký ký bù chờ (16/11/2026) -->
      <DonTrungTam ref="cotTt" :db="db" sua-duoc :dang-sua="suaTt?.id ?? ''"
                   xem-trong-trang @loi="(c: string) => loiTt = c" @mo="id => truocKhiBo(() => moDon.chay(id))" @da-xoa="khiXoaDon"
                   @xem="hienPdf">
        <!-- đích Teleport danh sách người Chỉ in CCCD: trong thanh bên, trên danh sách đơn (Walter 30/12/2026) -->
        <template #truoc-ds><div v-show="cheDoCccd" id="nd-cccd-ds" /></template>
      </DonTrungTam>
      <ChiInCccd v-if="db.tt.diaBanId != null" v-show="cheDoCccd" ref="chiIn" :active="cheDoCccd" :dia-ban-id="db.tt.diaBanId" :tripod="!!tripod"
                 :don-form-id="don.id" :muc-giay="GIAY_CHON" @doi-giay="v => { giayTab = v }" @da-gan="() => void hoiPhien()" />
      <SplitPane v-if="!cheDoCccd" ref="chia" class="min-w-0 flex-1" :nho-trai="KHOA_TRAI" :nho-doi="KHOA_DOI" :mac-dinh="CHIA_DEU" xep>
        <!-- ============ khung form (bên trái, bên phải khi đã đổi chỗ) -->
        <template #trai>
        <form class="nd-form flex flex-col gap-3" autocomplete="off" @submit.prevent>
          <!-- Ba tab mẫu đơn (11/11/2026 — tab thay ô chọn xổ; chữ "Mẫu đơn" đứng trước đã bỏ, tên chỉ còn ở aria-label), căn giữa hàng
               (người dùng chọn hàng tab: "center đi"); đường gạch chân chỉ dài bằng cụm tab, không kéo hết hàng ("cho phần gạch chân
               fit theo đi") — list rộng theo nội dung, tự căn giữa; hàng hẹp thì không tràn. Hàng cao bằng hàng nút của khung xem trước. -->
          <UTooltip :text="chu(CAU_KHOA_MAU)" :disabled="!sua">
            <UTabs v-model="mauTab" :items="MAU_CHON" :content="false" variant="link" size="sm" class="w-full"
                   :ui="UI_TAB_MAU" :aria-label="chu('nd.mau_don')" />
          </UTooltip>
          <!-- Các ô trong một khung viền, tự cuộn, mép trên / dưới ngang khung xem trước (11/11/2026, người dùng: "đóng khung lại") -->
          <!-- Enter ở ô gõ sang ô kế, Shift + Enter ô trước (18/11/2026 — phim-nhap.ts: ô chọn và lưới nhiều thửa giữ phím của chúng) -->
          <div class="nd-than flex min-h-0 flex-1 flex-col gap-3 overflow-auto" @keydown="khiPhimForm">
          <!-- 20/11/2026 (người dùng chọn dải "Đơn đã lưu … sửa ô, chọn lại ảnh … Thôi sửa": "bỏ đi", rồi "nhớ chuyển các nút ra chỗ khác và
               chỉ sử dụng icon thôi"): bỏ câu giải thích + Thôi sửa (= nút Đơn mới); nút ký của đơn chưa ký lên thanh nút khung xem trước.
               Còn lại: cảnh báo của đơn điện thoại gửi (17/11/2026, lượt ba: phần khác đơn máy tính / không đưa được vào form). -->
          <ul v-if="sua && suaTt?.canh_bao?.length" class="list-disc pl-5 text-[length:var(--gtdd-co-chu-13)] text-[var(--gtdd-chu-phu)]">
            <li v-for="c in suaTt.canh_bao" :key="c">{{ nhanCanhBaoDon(c) }}</li>
          </ul>
          <p v-if="don.tt?.chua_doc" class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu(cauChuaDoc(don.tt)) }}</p>

          <p class="mt-2 font-semibold">{{ chu('nd.muc_nguoi') }}</p>
          <div class="nd-hang-nguoi grid grid-cols-6 gap-3">
            <UFormField :id="ID_HO_TEN" :label="chu('nd.ho_ten')" class="col-span-3"><UInput v-model="f.ho_ten" class="w-full" :class="{ 'nd-so-lai': canSoLai('ho_ten') }" /></UFormField>
            <!-- Năm sinh (16/11/2026, PL01 (2): "họ và tên bằng chữ in hoa, năm sinh theo giấy tờ nhân thân") — đọc thẻ có mã QR thì tự điền -->
            <UFormField :label="chu('nd.nam_sinh')" class="col-span-1"><UInput v-model="f.nam_sinh" class="w-full" inputmode="numeric" /></UFormField>
            <UFormField :label="chu('nd.so_cccd')" class="col-span-2"><UInput v-model="f.cccd" class="w-full" :class="{ 'nd-so-lai': canSoLai('cccd') }" />
              <template #hint><CanhBaoTrung :dia-ban-id="db.tt.diaBanId" :cccd="f.cccd" :bo-qua-don="sua?.id" /></template></UFormField>
          </div>
          <p v-if="canSoLai('ho_ten') || canSoLai('cccd')" class="flex items-center gap-2 text-sm text-[var(--gtdd-chu-phu)]">
            {{ chu(CAU_SO_LAI) }}
            <UButton :label="chu('nd.da_so_khop')" color="neutral" variant="outline" size="xs" @click="daSoLai()" />
          </p>
          <UFormField :label="chu('nd.dia_chi')"><OChon v-model="f.dia_chi" :items="dsThon" :aria-label="chu('nd.dia_chi')" /></UFormField>
          <div class="grid grid-cols-2 gap-3">
            <UFormField :label="chu('nd.dien_thoai')"><UInput v-model="f.dien_thoai" class="w-full" /></UFormField>
            <UFormField :label="chu('nd.email')"><UInput v-model="f.email" class="w-full" /></UFormField>
          </div>
          <UTooltip :text="GOI_Y_CHUNG_QUYEN">
            <UCheckbox :model-value="f.chung_quyen" :label="NHAN_CHUNG_QUYEN" @update:model-value="(v: boolean | 'indeterminate') => batChungQuyen(v === true)" />
          </UTooltip>
          <template v-if="f.chung_quyen">
            <table class="nd-bang-cq" :aria-label="chu('nd.bang_chung_quyen')">
              <colgroup><col class="nd-col-stt"><col v-for="c in COT_CQ" :key="c.khoa" :style="c.rong ? { width: c.rong } : undefined"></colgroup>
              <thead><tr><th class="nd-stt">{{ chu('bang.stt') }}</th><th v-for="c in COT_CQ" :key="c.khoa">{{ c.nhan }}</th></tr></thead>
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

          <p class="mt-2 font-semibold">{{ chu('nd.muc_thua') }}</p>
          <template v-if="f.mau === 'nnN'">
            <!-- Lưới kiểu sheet Excel (11/11/2026, người dùng: "làm giống excel sheet đi"): ô liền nhau, viền mảnh, cột số dòng, ô đang gõ
                 viền đậm; ô nhập không viền riêng. Cột rộng theo % nên lưới co theo khung; tiêu đề kéo được để đổi vị trí cột (nhớ theo
                 trình duyệt — "cho phép đổi vị trí cột đi, làm responsive đi"); khung rất hẹp thì mỗi thửa thành một thẻ (CSS).
                 Ô Địa chỉ của mọi dòng điền sẵn theo thôn đang chọn ở thanh bên (don.ts: dienDiaChiMacDinh, themDong; dòng chỉ có
                 địa chỉ máy chủ coi là chưa nhập); gõ Thửa / Tờ của dòng còn trống địa chỉ thì điền nốt (dienDiaChiDong). -->
            <table ref="bangThua" class="gtdd-bang-thua" :class="{ 'gtdd-bang-thua--keo': keoCot, 'gtdd-bang-thua--dien': dien }" :title="chu(GOI_Y_VUNG)"
                   @focusout="roiLuoi" @copy="chepKhoi">
              <colgroup>
                <col class="nd-col-stt"><col v-for="c in cotThua" :key="c.khoa" :style="c.rong ? { width: c.rong } : undefined">
              </colgroup>
              <thead>
                <tr>
                  <th class="nd-stt" :title="chu('nd.stt_title')">{{ chu('bang.stt') }}</th>
                  <th v-for="c in cotThua" :key="c.khoa" :title="laCotSap(c.khoa) ? `${c.goi_y ? c.goi_y + ' — ' : ''}${chu(GOI_Y_SAP)}` : c.goi_y" draggable="true"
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
                    <td class="nd-stt" :class="{ 'nd-se-dien': seDien(i, '*') }" :title="chu(GOI_Y_STT)">{{ i + 1 }}<span class="nd-nam nd-nam--dong" :title="chu(NAM_DONG)"
                                                                                                                @pointerdown.prevent="batDauDien(i, '*', $event)" /></td>
                  </UContextMenu>
                  <td v-for="c in cotThua" :key="c.khoa" :data-nhan="c.nhan" :data-cot="c.khoa"
                      :class="{ 'nd-cot-pl': c.khoa === 'pl', 'nd-se-dien': seDien(i, c.khoa), 'nd-o-dang': oDang?.dong === i && oDang.cot === c.khoa,
                               'nd-vung': trongVung(vung, thuTuCot, i, c.khoa) }"
                      @focusin="oDang = { dong: i, cot: c.khoa }" @keydown="phimO($event, i, c.khoa)" @paste="danO($event, i, c.khoa)"
                      @pointerdown="batDauVung(i, c.khoa, $event)">
                    <UInput v-if="c.khoa === 'thua'" v-model="r.thua" variant="none" class="nd-o" :aria-label="chu('nd.thua_so')" @update:model-value="dienDiaChiDong(r)" />
                    <UInput v-else-if="c.khoa === 'to'" v-model="r.to" variant="none" class="nd-o" :aria-label="chu('nd.to_so')" @update:model-value="dienDiaChiDong(r)" />
                    <DauPhanLoai v-else-if="c.khoa === 'pl'" :kq="dauThua(r.to, r.thua)" />
                    <template v-else-if="c.khoa === 'dia_chi'">
                      <OChon v-if="dsThon.length" v-model="r.dia_chi" :items="thonNgan" khong-tab nhe variant="none" :aria-label="chu('nd.dia_chi_thua_chon')" />
                      <UInput v-else v-model="r.dia_chi" variant="none" class="nd-o" tabindex="-1" :aria-label="chu('nd.dia_chi_thua')" />
                    </template>
                    <UInput v-else-if="c.khoa === 'dien_tich'" v-model="r.dien_tich" variant="none" class="nd-o" :aria-label="chu('nd.dien_tich')" />
                    <OChon v-else-if="c.khoa === 'loai_dat'" v-model="r.loai_dat" :items="dsLoai" khong-tab nhe variant="none" :aria-label="chu('nd.muc_dich')" />
                    <!-- Thời hạn / Nguồn gốc: ô chọn gõ được như mẫu một thửa — chữ ngoài danh sách gõ thẳng vào ô -->
                    <template v-else-if="c.khoa === 'thoi_han'">
                      <OChon v-model="r.thoi_han" :items="dsThoiHan" khong-tab nhe variant="none" :aria-label="chu('nd.thoi_han')" />
                    </template>
                    <template v-else>
                      <OChon v-model="r.nguon_goc" :items="dsNguonGoc" khong-tab nhe variant="none" :aria-label="chu('nd.nguon_goc')" />
                    </template>
                    <span v-if="oDang?.dong === i && oDang.cot === c.khoa && c.khoa !== 'pl'" class="nd-nam" :title="chu(NAM_O)"
                          @pointerdown.prevent="batDauDien(i, c.khoa, $event)" />
                  </td>
                </tr>
              </tbody>
            </table>
            <div class="flex flex-wrap items-center gap-1">
              <UButton :label="chu('nd.them_dong')" color="neutral" variant="ghost" size="sm" @click="themNDong" />
              <UInput v-model="soThem" type="number" min="1" :max="SO_DONG_THEM_MAX" size="sm" class="w-16" :aria-label="chu(NHAN_SO_THEM, { max: SO_DONG_THEM_MAX })"
                      :title="chu(NHAN_SO_THEM, { max: SO_DONG_THEM_MAX })" @keydown.enter.prevent="themNDong" />
              <UButton v-if="!cotThuaMacDinh(thuTuCot)" :label="chu('nd.cot_mac_dinh')" :icon="bieuTuong('undo')" color="neutral" variant="ghost" size="sm"
                       :title="chu(NUT_COT_MAC_DINH)" @click="cotVeMacDinh" />
              <UButton :label="chu(NUT_DIEN_NHANH)" color="neutral" variant="ghost" size="sm" :title="chu(GOI_Y_DIEN_NHANH)"
                       @click="moDienNhanh = !moDienNhanh" />
            </div>
            <div v-if="moDienNhanh" class="mt-1">
              <UTextarea v-model="chuDienNhanh" :rows="DONG_DIEN_NHANH" autoresize class="w-full" :placeholder="chu(GOI_Y_DIEN_NHANH)"
                         :aria-label="chu(NUT_DIEN_NHANH)" />
              <div class="mt-1 flex items-center gap-2">
                <UButton :label="chu('nd.dua_thua_bang', { so: dongDienNhanh.length })" size="sm" :disabled="!dongDienNhanh.length"
                         @click="apDienNhanh" />
                <span class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu(GOI_Y_DIEN_NHANH) }}</span>
              </div>
            </div>
          </template>
          <template v-else>
            <div class="nd-hang-thua grid grid-cols-4 gap-3">
              <UFormField>
                <template #label><span class="flex items-center gap-1">{{ chu('nd.thua_so') }}<DauPhanLoai :kq="dauThua(f.to, f.thua)" /></span></template>
                <template #hint><CanhBaoTrung :dia-ban-id="db.tt.diaBanId" :to="f.to" :thua="f.thua" :bo-qua-don="sua?.id" /></template>
                <UInput v-model="f.thua" class="w-full" />
              </UFormField>
              <UFormField>
                <!-- dấu ? (11/11/2026): ô ghi tờ cấp 2 — rê chuột xem cách quy đổi số tờ của địa bàn (md.goi_y_to, nhiều dòng) -->
                <template #label><span class="inline-flex items-center gap-1">{{ chu('nd.to_so') }}
                  <!-- :ui content h-auto: hộp tooltip của Nuxt UI cao cố định một dòng (h-6), câu nhiều dòng sẽ tràn ra ngoài -->
                  <UTooltip :content="{ side: 'top' }" :delay-duration="TRE_TOOLTIP_MS" :ui="{ content: 'h-auto items-start' }">
                    <template #content><p class="nd-goi-y">{{ nhanGoiYTo(md.goi_y_to) }}</p></template>
                    <!-- tabindex -1: Chrome coi <svg> có trình nghe focus (của UTooltip) là điểm dừng Tab — Tab từ Thửa đất số phải vào thẳng ô Tờ -->
                    <UIcon :name="bieuTuong('help')" class="size-4 cursor-help text-[var(--gtdd-chu-phu)]" role="img" tabindex="-1" :aria-label="NHAN_HOI_TO" />
                  </UTooltip>
                </span></template>
                <UInput v-model="f.to" class="w-full" />
              </UFormField>
              <UFormField :label="chu('nd.dien_tich')"><UInput v-model="f.dien_tich" class="w-full" /></UFormField>
              <!-- PL01: "Diện tích: … m²: sử dụng chung: … m²; sử dụng riêng: … m²" — riêng = tổng − chung, trống: riêng = cả thửa -->
              <UFormField>
                <template #label><UTooltip :text="GOI_Y_DT_CHUNG"><span>{{ chu('nd.dt_chung') }}</span></UTooltip></template>
                <UInput v-model="f.dt_chung" class="w-full" />
              </UFormField>
            </div>
            <UFormField :label="chu('nd.dia_chi_thua')"><OChon v-model="f.dia_chi_thua" :items="dsThon" :aria-label="chu('nd.dia_chi_thua')" /></UFormField>
            <div class="nd-hang-muc grid grid-cols-2 gap-3">
              <div class="flex flex-col gap-1 text-sm">
                <!-- Thẻ mã đã chọn nằm TRONG khung ô, chỗ gõ ngay sau thẻ cuối (người dùng 11/11/2026, thấy thẻ rơi xuống dưới ô: "sao cứ
                     cho ra ngoài vậy"); Backspace khi chỗ gõ trống bỏ thẻ cuối. Nhãn không bọc khung: bấm × của thẻ không nhảy vào ô. -->
                <span class="font-medium">{{ chu('nd.muc_dich_loai') }}</span>
                <div class="nd-nhieu" @keydown="phimLoai" @click="vaoOLoai">
                  <UTooltip v-for="m in f.loai[f.mau]" :key="m" :text="tenLoai[m]" :disabled="!tenLoai[m]">
                    <span class="nd-the">{{ m }}
                      <UButton :icon="bieuTuong('dong')" color="neutral" variant="link" size="xs" tabindex="-1" :aria-label="chu('nd.bo_ma', { ma: m })"
                               class="nd-the__bo" @click.stop="boLoai(m)" /></span>
                  </UTooltip>
                  <OChon v-model="themLoai" :items="dsLoai" variant="none" :aria-label="chu('nd.muc_dich_loai')" />
                </div>
              </div>
              <!-- Nút gạt Năm | Ngày ở cuối dòng nhãn (11/11/2026, người dùng: "gộp vào 1 line" — trước là hàng radio riêng dưới ô).
                   Nút gạt đứng SAU ô trong DOM (Tab: ô → nút gạt → ô kế), CSS đặt nó lên góc phải dòng nhãn. -->
              <div class="nd-thoi-diem">
                <UFormField :label="chu('nd.su_dung_tu')" :ui="{ label: 'pr-24' }">
                <!-- Kiểu Năm là ô chọn năm (12/11/2026, người dùng: "là năm thì cho select năm"): xổ các năm từ năm nay lùi về 1900,
                     gõ vài số để lọc; chữ ngoài danh sách ("trước 1980") vẫn gõ thẳng vào ô như các ô chọn khác của trang. -->
                <OChon v-if="f.thoi_diem_kieu === CHI_NAM" v-model="f.thoi_diem" :items="cacNam" :aria-label="chu('nd.su_dung_tu_nam')" />
                <UInput v-else v-model="f.thoi_diem_ngay" type="date" min="1900-01-01" :max="md.hom_nay" class="w-full" />
                </UFormField>
                <!-- Nút gạt Năm | Ngày: UToggleGroup chọn một (bấm lại mục đang chọn không bỏ chọn — doiKieuThoiDiem chặn null) -->
                <UToggleGroup :model-value="f.thoi_diem_kieu" :items="KIEU_THOI_DIEM" type="single" size="xs" color="neutral" variant="ghost"
                              active-color="neutral" active-variant="solid" class="nd-gat" :aria-label="chu('nd.kieu_thoi_diem')"
                              @update:model-value="doiKieuThoiDiem" />
              </div>
            </div>
            <div class="nd-hang-han grid grid-cols-5 gap-3">
              <div class="col-span-2 flex flex-col gap-3">
                <UFormField>
                  <template #label><UTooltip :text="chu(GOI_Y_THOI_HAN)"><span>{{ chu('nd.thoi_han') }}</span></UTooltip></template>
                  <OChon v-model="f.thoi_han" :items="dsThoiHan" :aria-label="chu('nd.thoi_han')" />
                </UFormField>
              </div>
              <div class="col-span-3 flex flex-col gap-3">
                <UFormField :label="chu('nd.nguon_goc')"><OChon v-model="f.nguon_goc" :items="dsNguonGoc" :aria-label="chu('nd.nguon_goc')" /></UFormField>
              </div>
            </div>
          </template>
          <p v-if="!dsThon.length" class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('nd.chua_ds_thon', { cau: cauKhaiDiaBan('thon', chuThonNho) }) }}</p>

          <p class="mt-2 font-semibold">{{ chu('nd.muc_giay_to') }}</p>
          <!-- Một dòng: nhãn (1) (2) (3) đứng trước ô (PR #158); khung hẹp thì mỗi ô một dòng -->
          <div class="nd-giay-to">
            <UFormField v-for="i in [0, 1, 2]" :key="i" :label="`(${i + 1})`" orientation="horizontal" class="min-w-0 items-center"
                        :ui="{ wrapper: 'shrink-0', container: 'min-w-0 flex-1 mt-0' }">
              <UInput v-model="f.gt[i]" class="w-full" :aria-label="`(${i + 1})`" />
            </UFormField>
          </div>

          <!-- Ô riêng của Thông báo kết quả đăng ký đất đai (16/11/2026) — chỉ hiện khi khung xem trước đang ở Thông báo kết quả -->
          <template v-if="giay === 'tb'">
            <p class="mt-2 font-semibold">{{ chu('nd.tb_muc') }}</p>
            <div class="grid grid-cols-2 gap-3">
              <UFormField :label="chu('nd.tb_so')"><UInput v-model="f.tb.so" class="w-full" :placeholder="chu('nd.tb_so_goi_y')" /></UFormField>
              <UFormField :label="chu('nd.tb_ngay')"><UInput v-model="f.tb.ngay" type="date" class="w-full" /></UFormField>
            </div>
            <UFormField :label="chu('nd.tb_xac_nhan')"><UTextarea v-model="f.tb.xac_nhan" :rows="DONG_GHI_CHU" autoresize class="w-full" :placeholder="GOI_Y_XAC_NHAN" /></UFormField>
            <UFormField :label="chu('nd.noi_nhan')"><UTextarea v-model="f.tb.noi_nhan" :rows="DONG_NGAN" autoresize class="w-full" :placeholder="GOI_Y_NOI_NHAN" /></UFormField>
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
              <UButton :class="NUT_CHAM" :icon="bieuTuong('print')" color="primary" :aria-label="NUT_IN" @click="inPdf" />
            </UTooltip>
            <UTooltip :text="chu(NUT_DONG_PDF)">
              <UButton :class="NUT_CHAM" :icon="bieuTuong('dong')" color="neutral" variant="ghost" :aria-label="chu(NUT_DONG_PDF)" @click="dongPdf" />
            </UTooltip>
          </div>
          <iframe ref="khungPdf" :src="xemPdf.url" :title="xemPdf.tieu_de" class="nd-pdf min-h-0 w-full flex-1" />
        </div>
        <div v-else class="nd-xem flex h-full flex-col gap-3">
          <HopThongBao v-if="loiMau" muc="error" :cau="''">{{ loiMau }}</HopThongBao>
          <template v-else>
            <div class="nd-nut">
              <UTooltip :text="NUT_GIAY">
                <UTabs v-model="giayTab" :items="GIAY_CHON" :content="false" variant="pill" size="xs" :aria-label="NUT_GIAY" />
              </UTooltip>
              <!-- một nút Chụp CCCD duy nhất: nhãn ghi mặt sắp chụp; mặt trước đang xử lý nền không khóa nút chụp mặt sau
                   (chỉ khóa trong lúc điện thoại đang chụp lệnh hiện tại) -->
              <template v-if="tripod">
                <UTooltip :text="NUT_CHUP_MAT_KE" :kbds="KN.chup_cccd">
                  <UButton :label="NUT_CHUP_MAT_KE" :icon="bieuTuong('photo_camera')" size="xs" :color="duHaiMat ? 'neutral' : 'primary'"
                           :variant="duHaiMat ? 'outline' : 'solid'" :loading="!!matDangChup" :disabled="chupMat.dang.value"
                           @click="chupMat.chay(matChup)" />
                </UTooltip>
                <span v-if="matChoXuLy.truoc || matChoXuLy.sau" class="text-xs text-[var(--ui-text-muted)]">
                  {{ chu('nd.mat_dang_xu_ly', { mat: TEN_MAT[matChoXuLy.truoc ? 'truoc' : 'sau'] }) }}
                </span>
              </template>
              <span class="flex-1" />
              <!-- đang sửa đơn đã lưu CHƯA KÝ (20/11/2026 — trước ở dải "Đơn đã lưu …" trên form, có chữ): ký trên màn hình, chọn ảnh chữ ký,
                   Ký bù (đơn trên máy; đơn điện thoại gửi thì Lưu lên máy chủ) — chỉ biểu tượng, tên ở chú thích rê chuột -->
              <template v-if="sua && !sua.co_chu_ky">
                <UTooltip :text="chu('nd.ky_chua_ky', { nut: NUT_KY_MAN_HINH })">
                  <UButton :class="NUT_CHAM" :icon="bieuTuong('ky')" color="neutral" variant="ghost" :aria-label="NUT_KY_MAN_HINH" :disabled="dangNap.chu_ky > 0" @click="moKy = true" />
                </UTooltip>
                <UTooltip :text="chu('nd.anh_ck_goi_y', { nut: NUT_ANH_CHU_KY })">
                  <label class="nd-chon-tep">
                    <UButton :class="NUT_CHAM" :icon="bieuTuong('anh_chu_ky')" color="neutral" variant="ghost" :aria-label="NUT_ANH_CHU_KY" :loading="dangNap.chu_ky > 0 && !moKy"
                             as="span" />
                    <input type="file" accept="image/jpeg,image/png" :aria-label="chu('nd.chu_ky_tu_file')" @change="napTep('chu_ky', $event)">
                  </label>
                </UTooltip>
                <UTooltip v-if="!suaTt?.tu_dien_thoai"
                          :text="coChuKyMoi ? chu('nd.ky_bu_co', { ngay: sua.ngay_don }) : chu('nd.ky_bu_chua')">
                  <UButton :class="NUT_CHAM" :icon="bieuTuong('ky_bu')" :color="coChuKyMoi ? 'primary' : 'neutral'" :variant="coChuKyMoi ? 'solid' : 'ghost'" :aria-label="chu('nd.ky_bu')"
                           :disabled="!coChuKyMoi" :loading="kyBu.dang.value" @click="kyBu.chay()" />
                </UTooltip>
                <USeparator orientation="vertical" class="mx-1 h-5" />
              </template>
              <!-- 17/11/2026: nút Ghép điện thoại ở đây (trước đó nằm dưới ô tìm của cột đơn — người dùng: "chuyển sang góc phải gần nút
                   đổi chỗ 2 khung"); hộp mã QR vẫn của DonTrungTam -->
              <UTooltip :text="NUT_GHEP_TEN">
                <UButton :class="NUT_CHAM" :icon="bieuTuong('smartphone')" color="neutral" variant="ghost" :aria-label="NUT_GHEP_TEN" @click="cotTt?.moGhep()" />
              </UTooltip>
              <UTooltip :text="NUT_DOI">
                <UButton :class="NUT_CHAM" :icon="bieuTuong('swap_horiz')" color="neutral" variant="ghost" class="nd-doi" :aria-label="NUT_DOI" @click="chia?.doiBen()" />
              </UTooltip>
              <UTooltip :text="tieuDePhieu()">
                <UButton :class="NUT_CHAM" :icon="bieuTuong('table_rows')" color="neutral" variant="ghost" :aria-label="tieuDePhieu()" @click="moPhieu = true" />
              </UTooltip>
              <UTooltip :text="NUT_IN" :kbds="PHIM_IN">
                <UButton :class="NUT_CHAM" :icon="bieuTuong('print')" color="primary" :aria-label="NUT_IN" :loading="inDon.dang.value" :disabled="!html" @click="inDon.chay()" />
              </UTooltip>
              <UTooltip :text="NUT_LUU" :kbds="PHIM_LUU">
                <UButton :class="NUT_CHAM" :icon="bieuTuong('tai_len')" color="neutral" variant="ghost" :aria-label="NUT_LUU" :loading="moHopLuuTt.dang.value"
                         @click="moHopLuuTt.chay()" />
              </UTooltip>
              <UTooltip :text="NUT_LUU_HO_SO">
                <UButton :class="NUT_CHAM" :icon="bieuTuong('drive_file_move')" color="neutral" variant="ghost" :aria-label="NUT_LUU_HO_SO" :loading="moHopLuu.dang.value"
                         @click="moHopLuu.chay()" />
              </UTooltip>
              <UTooltip :text="sua ? chu('nd.moi_thoi_sua', { nut: NUT_MOI }) : NUT_MOI" :kbds="PHIM_MOI">
                <UButton :class="NUT_CHAM" :icon="bieuTuong('note_add')" color="neutral" variant="ghost" :aria-label="NUT_MOI" @click="truocKhiBo(veDonMoi)" />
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
            <p v-if="suaTt">{{ chu('nd.thay_don_luu', { ma: suaTt.ma, cap: chuThonNho, thon: suaTt.thon }) }}<template v-if="suaTt.ma !== kiemTt.ma || suaTt.thon !== thonTt">{{ chu('nd.thay_don_luu_bang', { ma: kiemTt.ma, cap: chuThonNho, thon: thonTt }) }}</template>{{ chu('nd.thay_don_luu_duoi') }}</p>
            <p v-else>{{ chu('nd.ma_ho_so_luu_tt', { ma: kiemTt.ma }) }}</p>
            <UFormField :label="nhanThon"><USelect v-model="thonTt" :items="kiemTt.thon_ds" class="w-full" :disabled="boSungTt" /></UFormField>
            <!-- ảnh của phiên đơn (đơn đang mở trên máy chủ) — điện thoại gửi, hoặc chọn file (thẻ: ảnh / PDF quét) / Ký trên màn hình
                 ở đây -->
            <ul class="nd-anh">
              <li v-for="l in (['chu_ky', 'truoc', 'sau'] as const)" :key="l">
                <UIcon :name="bieuTuong(don.tt?.anh[l] ? 'check_circle' : 'cancel')" :class="don.tt?.anh[l] ? 'text-success' : 'text-dimmed'" class="size-4" />
                <span class="flex-1">{{ NHAN_ANH[l] }}{{ don.tt?.anh[l] ? '' : chu('nd.chua_co_anh') }}</span>
                <label v-if="l !== 'chu_ky'" class="nd-chon-tep">
                  <UButton :label="don.tt?.anh[l] ? NUT_THAY_TEP : NUT_CHON_TEP" color="neutral" variant="outline" size="xs" :loading="dangNap[l] > 0" as="span" />
                  <input type="file" accept="image/jpeg,image/png,application/pdf" :aria-label="chu('nd.anh_tu_file', { anh: NHAN_ANH[l] })" @change="napTep(l, $event)">
                </label>
                <template v-else>
                  <UButton :label="NUT_KY_MAN_HINH" color="neutral" variant="outline" size="xs" :disabled="dangNap.chu_ky > 0" @click="moKy = true" />
                  <label class="nd-chon-tep" :title="chu('nd.anh_chu_ky_goi_y')">
                    <UButton :label="NUT_ANH_CHU_KY" color="neutral" variant="ghost" size="xs" :loading="dangNap.chu_ky > 0 && !moKy" as="span" />
                    <input type="file" accept="image/jpeg,image/png" :aria-label="chu('nd.chu_ky_tu_file')" @change="napTep('chu_ky', $event)">
                  </label>
                </template>
              </li>
            </ul>
            <p v-for="c in kiemTt.canh_bao" :key="c" class="text-[var(--gtdd-chu-phu)]">{{ nhanCanhBaoDon(c.replaceAll('<Mã>', kiemTt.ma)) }}</p>
            <!-- mã đã có đơn lưu trên máy chủ: Lưu bị từ chối; đơn đó thiếu CCCD + phiên có ảnh thẻ → Bổ sung CCCD (17/11/2026) -->
            <p v-if="daCoTt" class="text-xs" :class="boSungTt ? '' : 'text-error'">{{ cauDaCo(kiemTt.ma, daCoTt, boSungTt) }}</p>
          </div>
        </template>
        <template #footer>
          <div class="flex w-full gap-2">
            <UButton :label="chu('chung.huy')" color="neutral" variant="outline" class="flex-1 justify-center" @click="moLuuTt = false" />
            <UButton :id="ID_NUT_LUU_TT" :label="boSungTt ? NUT_BO_SUNG : suaTt ? NUT_LUU_SUA : NUT_LUU_HOP" color="primary" class="flex-1 justify-center"
                     :loading="luuTt.dang.value || boSungCccd.dang.value" :disabled="!thonTt || (!!daCoTt && !boSungTt)"
                     @click="boSungTt ? boSungCccd.chay() : luuTt.chay()" />
          </div>
        </template>
      </UModal>

      <!-- Hỏi lại trước khi bỏ đơn đã lưu đang sửa dở (bấm đơn khác ở cột Theo ngày, Đơn mới, Thôi sửa) — 12/11/2026; từ 18/11/2026 đơn
           mới đang gõ không qua hộp này nữa (bỏ ngay, thông báo có nút Hoàn tác — truocKhiBo) -->
      <UModal :open="!!hoiBo" :title="chu('nd.bo_don_tieu_de')" :ui="{ content: 'max-w-md' }" :content="{ onCloseAutoFocus: khiHopDong }"
              @update:open="(v: boolean) => { if (!v) hoiBo = null }">
        <template #body>
          <div class="flex flex-col gap-2 text-sm">
            <p v-if="suaTt">{{ chu('nd.bo_don_sua_tt', { ma: suaTt.ma, nut: chu('nd.luu_len_may_chu') }) }}</p>
            <p v-else-if="sua">{{ chu('nd.bo_don_sua_hs', { ma: sua.ma, nut: chu('nd.nut_luu_ho_so') }) }}</p>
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
      <UModal v-model:open="moLuu" :title="kiem?.sua ? TIEU_DE_LUU_HS_SUA : TIEU_DE_LUU_HS" :ui="{ content: 'max-w-md' }"
              :content="{ onCloseAutoFocus: khiHopDong, onOpenAutoFocus: (e: Event) => vaoNut(ID_NUT_LUU, e) }">
        <template #body>
          <div v-if="kiem" class="flex flex-col gap-3 text-sm">
            <template v-if="kiem.thieu.length">
              <p>{{ chu('nd.chua_luu_duoc') }}</p>
              <ul class="list-disc pl-5"><li v-for="x in kiem.thieu" :key="x">{{ nhanThieuDon(x) }}</li></ul>
            </template>
            <template v-else>
              <p>{{ chu('nd.ma_ho_so', { ma: kiem.ma }) }}</p>
              <UFormField :label="nhanThon"><USelect v-model="thonLuu" :items="kiem.thon" class="w-full" :aria-label="nhanThon" :disabled="boSung" /></UFormField>
              <!-- ảnh của phiên đơn: chọn file máy (mặt thẻ), ảnh điện thoại gửi máy chủ -->
              <ul class="nd-anh">
                <li v-for="l in (['chu_ky', 'truoc', 'sau'] as const)" :key="l">
                  <UIcon :name="bieuTuong(kiem.anh[l] ? 'check_circle' : 'cancel')" :class="kiem.anh[l] ? 'text-success' : 'text-dimmed'" class="size-4" />
                  <span class="flex-1">{{ NHAN_ANH[l] }}{{ kiem.anh[l] ? '' : chu('nd.chua_co_anh') }}</span>
                  <label v-if="l !== 'chu_ky'" class="nd-chon-tep">
                    <UButton :label="kiem.anh[l] ? NUT_THAY_TEP : NUT_CHON_TEP" color="neutral" variant="outline" size="xs" :loading="dangNap[l] > 0" as="span" />
                    <input type="file" accept="image/jpeg,image/png,application/pdf" :aria-label="chu('nd.anh_tu_file', { anh: NHAN_ANH[l] })" @change="napTep(l, $event)">
                  </label>
                  <template v-else>
                    <UButton :label="NUT_KY_MAN_HINH" color="neutral" variant="outline" size="xs" :disabled="dangNap.chu_ky > 0" @click="moKy = true" />
                    <label class="nd-chon-tep" :title="chu('nd.anh_chu_ky_goi_y')">
                      <UButton :label="NUT_ANH_CHU_KY" color="neutral" variant="ghost" size="xs" :loading="dangNap.chu_ky > 0 && !moKy" as="span" />
                      <input type="file" accept="image/jpeg,image/png" :aria-label="chu('nd.chu_ky_tu_file')" @change="napTep('chu_ky', $event)">
                    </label>
                  </template>
                </li>
              </ul>
              <ul v-if="kiem.canh_bao.length" class="list-disc pl-5 text-xs text-[var(--gtdd-chu-phu)]"><li v-for="x in kiem.canh_bao" :key="x">{{ nhanCanhBaoDon(x.replaceAll('<Mã>', kiem.ma)) }}</li></ul>
              <p v-if="kiem.sua" class="text-xs text-[var(--gtdd-chu-phu)]">
                {{ chu('nd.thay_ho_so_luu', { ma: kiem.sua.ma, cap: chuThonNho, thon: kiem.sua.thon }) }}<template v-if="kiem.sua.ma !== kiem.ma || kiem.sua.thon !== thonLuu">{{ chu('nd.thay_ho_so_bang', { ma: kiem.ma, cap: chuThonNho, thon: thonLuu }) }}</template>{{ chu('nd.thay_ho_so_duoi') }}
              </p>
              <!-- bản web: câu của hộp Lưu lên máy chủ (đơn của người khác, mã đã OCR, đơn đã chuyển…) -->
              <p v-if="daCoWeb" class="text-xs" :class="boSung ? '' : 'text-error'">{{ cauDaCo(kiem.ma, daCoWeb, boSung) }}</p>
              <p v-else-if="kiem.da_co" class="text-xs" :class="boSung ? '' : 'text-error'">
                {{ chu('nd.ho_so_da_luu', { ma: kiem.ma, cap: chuThonNho, thon: kiem.da_co.thon }) }}{{ chu(kiem.da_co.co_gt ? 'nd.da_co_du_cccd' : boSung ? 'nd.da_co_bo_sung' : 'nd.da_co_nap_anh') }}
              </p>
              <p v-else-if="!kiem.sua" class="text-xs text-[var(--gtdd-chu-phu)]">{{ chu('nd.luu_vao_ho_so_thon', { cccd: kiem.anh.truoc || kiem.anh.sau ? chu('nd.luu_va_cccd') : '', thon: thonLuu }) }}</p>
              <UCheckbox v-model="taiGop" :label="chu('nd.tai_ban_in_gop')" />
            </template>
          </div>
        </template>
        <template v-if="kiem && !kiem.thieu.length" #footer>
          <div class="flex w-full gap-2">
            <UButton :label="chu('chung.huy')" color="neutral" variant="outline" class="flex-1 justify-center" @click="moLuu = false" />
            <UButton :id="ID_NUT_LUU" :label="boSung ? NUT_BO_SUNG : kiem.sua ? NUT_LUU_SUA : NUT_LUU_HOP" color="primary" class="flex-1 justify-center" :loading="luu.dang.value"
                     :disabled="!thonLuu || (!!kiem.da_co && !boSung)" @click="luu.chay()" />
          </div>
        </template>
      </UModal>
    </template>
    <KhungCho v-else kieu="chia" :cau="chu('nd.dang_mo_mau')" />
  </div>
</template>

<style scoped>
/* Lưới nhiều thửa kiểu sheet Excel: ô liền nhau viền mảnh, tiêu đề + cột số dòng nền xám, ô nhập không viền riêng, ô đang gõ viền đậm
   (như ô được chọn của Excel). Cột rộng theo % (colgroup, table-layout: fixed) → lưới co theo khung, không cuộn ngang; tiêu đề dài hơn
   cột thì xuống dòng thay vì bị cắt "…". Không bọc khung cuộn riêng: overflow sẽ cắt danh sách xổ của ô chọn.
   border-collapse: separate + viền phải / dưới ở ô, viền trên / trái ở bảng → bo được bốn góc. */
.gtdd-bang-thua { width: var(--gtdd-khoang-100-phan-tram); table-layout: fixed; border-collapse: separate; border-spacing: var(--gtdd-khoang-0); font-size: var(--gtdd-co-chu-13);
  border: solid var(--gtdd-vien-luoi-dam); border-width: var(--gtdd-khoang-1) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-1); border-radius: var(--gtdd-bo-goc); }
.gtdd-bang-thua .nd-col-stt { width: var(--gtdd-khoang-34); }                 /* vừa chữ STT của tiêu đề (người dùng 11/11/2026: "thêm text STT") */
.gtdd-bang-thua th, .gtdd-bang-thua td { border: solid var(--gtdd-vien-luoi); border-width: var(--gtdd-khoang-0) var(--gtdd-khoang-1) var(--gtdd-khoang-1) var(--gtdd-khoang-0); }
.gtdd-bang-thua tr > :last-child { border-right-color: var(--gtdd-vien-luoi-dam); }
.gtdd-bang-thua tbody tr:last-child td { border-bottom-color: var(--gtdd-vien-luoi-dam); }
.gtdd-bang-thua thead th:first-child { border-top-left-radius: var(--gtdd-bo-goc-7); }
.gtdd-bang-thua thead th:last-child { border-top-right-radius: var(--gtdd-bo-goc-7); }
.gtdd-bang-thua tbody tr:last-child td:first-child { border-bottom-left-radius: var(--gtdd-bo-goc-7); }
.gtdd-bang-thua tbody tr:last-child td:last-child { border-bottom-right-radius: var(--gtdd-bo-goc-7); }
.gtdd-bang-thua th { height: var(--gtdd-khoang-30); padding: var(--gtdd-khoang-3) var(--gtdd-khoang-5); background: var(--gtdd-nen-phu); text-align: left; font-weight: var(--gtdd-dam-500); font-size: var(--gtdd-co-chu-12);
  line-height: var(--gtdd-dong-1-2); overflow-wrap: anywhere; cursor: grab; user-select: none; }
.gtdd-bang-thua th.nd-stt { cursor: default; }
.gtdd-bang-thua .nd-mui-sap { width: var(--gtdd-khoang-12); height: var(--gtdd-khoang-12); margin-left: var(--gtdd-khoang-2); vertical-align: var(--gtdd-khoang-am-1); }
.gtdd-bang-thua th.nd-stt { color: inherit; font-weight: var(--gtdd-dam-500); line-height: var(--gtdd-dong-1-2); }      /* chữ STT như các tiêu đề khác; số dòng bên dưới vẫn xám */
/* kéo đổi vị trí cột: cột đang kéo mờ đi, vạch đậm ở mép cột sẽ thả vào (trước / sau) */
.gtdd-bang-thua th.nd-dang-keo { opacity: var(--gtdd-do-mo-40); }
.gtdd-bang-thua th.nd-tha-truoc { box-shadow: inset var(--gtdd-khoang-3) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-chinh); }
.gtdd-bang-thua th.nd-tha-sau { box-shadow: inset var(--gtdd-khoang-am-3) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-chinh); }
.gtdd-bang-thua--keo th { cursor: grabbing; }
.gtdd-bang-thua td { position: relative; height: var(--gtdd-khoang-32); padding: var(--gtdd-khoang-0); vertical-align: top; background: var(--gtdd-nen); }
/* ô vuông kéo để chép (fill handle của Excel): ở góc phải dưới ô đang gõ; ở cột số dòng (chép cả dòng) hiện khi rê chuột vào dòng */
.gtdd-bang-thua .nd-nam { position: absolute; right: var(--gtdd-khoang-am-4); bottom: var(--gtdd-khoang-am-4); z-index: var(--gtdd-tang-nhap-don-nam); box-sizing: border-box; width: var(--gtdd-khoang-9); height: var(--gtdd-khoang-9);
  border: var(--gtdd-khoang-1-5) solid var(--gtdd-vien-nam-chep); background: var(--gtdd-chinh); cursor: crosshair; touch-action: none; }
.gtdd-bang-thua .nd-nam--dong { opacity: var(--gtdd-do-mo-0); }
.gtdd-bang-thua tr:hover .nd-nam--dong { opacity: var(--gtdd-do-mo-100); }
.gtdd-bang-thua--dien, .gtdd-bang-thua--dien :deep(*) { cursor: crosshair !important; user-select: none; }
.gtdd-bang-thua td.nd-se-dien { background: var(--gtdd-nen-o-se-dien); box-shadow: inset var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-1) var(--gtdd-vien-o-se-dien); }
.gtdd-bang-thua td.nd-o-dang { box-shadow: inset var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-2) var(--gtdd-chinh); }
.gtdd-bang-thua td.nd-vung { background: color-mix(in srgb, var(--gtdd-chinh) var(--gtdd-khoang-12-phan-tram), var(--gtdd-nen)); }      /* khối đang bôi đen */
.gtdd-bang-thua td.nd-vung :deep(input) { background: transparent; }
.gtdd-bang-thua .nd-stt { padding: var(--gtdd-khoang-0); background: var(--gtdd-nen-phu); color: var(--gtdd-chu-phu); text-align: center; font-size: var(--gtdd-co-chu-12);
  line-height: var(--gtdd-khoang-32); font-variant-numeric: tabular-nums; cursor: default; }
.gtdd-bang-thua .nd-cot-pl { padding: var(--gtdd-khoang-0); text-align: center; line-height: var(--gtdd-khoang-32); }
.gtdd-bang-thua th.nd-cot-pl { line-height: var(--gtdd-khoang-24); }
.gtdd-bang-thua :deep(.nd-o) { width: var(--gtdd-khoang-100-phan-tram); }
.gtdd-bang-thua :deep(.nd-o input) { height: var(--gtdd-khoang-31); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-5); border-radius: var(--gtdd-khoang-0); font-size: var(--gtdd-co-chu-13); }
/* ô chọn trong lưới: không viền riêng; mũi tên ▾ chỉ hiện ở ô đang gõ (như ô danh sách của Excel) để cột hẹp không mất chỗ */
.gtdd-bang-thua :deep(.o-chon input) { height: var(--gtdd-khoang-31); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-5); border-radius: var(--gtdd-khoang-0); font-size: var(--gtdd-co-chu-13); }
.gtdd-bang-thua td.nd-o-dang :deep(.o-chon input) { padding-right: var(--gtdd-khoang-20); }
.gtdd-bang-thua :deep(.o-chon [data-slot="trailing"]) { display: none; padding-inline: var(--gtdd-khoang-4); }
.gtdd-bang-thua td.nd-o-dang :deep(.o-chon [data-slot="trailing"]) { display: flex; }
/* Khung form hẹp (cửa sổ nhỏ, hai khung xếp trên dưới, kéo khe sát mép): tám cột không còn đủ chỗ gõ → mỗi thửa thành một thẻ hai cột,
   nhãn cột hiện trên từng ô (data-nhan), số dòng làm tiêu đề thẻ (bấm chuột phải / nhấn giữ vào đó để chèn / xóa dòng — 12/11/2026 bỏ
   nút × ở góc thẻ). Thứ tự ô trong thẻ theo thứ tự cột đã kéo. */
@container nd-form (max-width: 440px) {
  .gtdd-bang-thua, .gtdd-bang-thua tbody { display: block; border: var(--gtdd-khoang-0); border-radius: var(--gtdd-khoang-0); }
  .gtdd-bang-thua colgroup, .gtdd-bang-thua thead { display: none; }
  .gtdd-bang-thua tbody tr { position: relative; display: grid; grid-template-columns: var(--gtdd-luoi-2); margin-bottom: var(--gtdd-khoang-8);
    border: solid var(--gtdd-vien-luoi-dam); border-width: var(--gtdd-khoang-1) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-1); border-radius: var(--gtdd-bo-goc); }
  .gtdd-bang-thua tbody tr:last-child { margin-bottom: var(--gtdd-khoang-0); }
  .gtdd-bang-thua tbody td { display: block; height: auto; border-color: var(--gtdd-vien-luoi) !important; border-radius: var(--gtdd-khoang-0) !important; }
  .gtdd-bang-thua tbody td[data-nhan]::before { content: attr(data-nhan); display: block; padding: var(--gtdd-khoang-4) var(--gtdd-khoang-6) var(--gtdd-khoang-0); font-size: var(--gtdd-co-chu-12); line-height: var(--gtdd-dong-1-2);
    color: var(--gtdd-chu-phu); text-align: left; }
  .gtdd-bang-thua tbody td.nd-stt { grid-column: var(--gtdd-cot-toan-hang); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-8); text-align: left; line-height: var(--gtdd-khoang-26); border-radius: var(--gtdd-bo-goc-7) var(--gtdd-bo-goc-7) var(--gtdd-khoang-0) var(--gtdd-khoang-0) !important; }
  .gtdd-bang-thua tbody td.nd-stt::before { content: var(--nd-thua-thu, "Thửa thứ "); }
  .gtdd-bang-thua tbody td.nd-cot-pl { text-align: left; line-height: var(--gtdd-dong-1-2); }
  .gtdd-bang-thua tbody td.nd-cot-pl > :deep(*) { margin: var(--gtdd-khoang-6) var(--gtdd-khoang-6) var(--gtdd-khoang-7); }
  .gtdd-bang-thua .nd-nam { display: none; }                          /* dạng thẻ: không kéo chép (Ctrl + D vẫn dùng được) */
}
/* Lưới thành viên chung quyền (Mẫu số 15a): như lưới nhiều thửa, gọn hơn; khung hẹp → mỗi người một thẻ hai cột */
.nd-bang-cq { width: var(--gtdd-khoang-100-phan-tram); table-layout: fixed; border-collapse: separate; border-spacing: var(--gtdd-khoang-0); font-size: var(--gtdd-co-chu-13); border: solid var(--gtdd-vien-luoi-dam);
  border-width: var(--gtdd-khoang-1) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-1); border-radius: var(--gtdd-bo-goc); overflow: hidden;
  flex-shrink: var(--gtdd-khong-co); }   /* khung các ô là cột flex tự cuộn: không co thì mẫu nhiều thửa ép bảng về cao 0 (28/11/2026) */
.nd-bang-cq .nd-col-stt { width: var(--gtdd-khoang-34); }
.nd-bang-cq th, .nd-bang-cq td { border: solid var(--gtdd-vien-luoi); border-width: var(--gtdd-khoang-0) var(--gtdd-khoang-1) var(--gtdd-khoang-1) var(--gtdd-khoang-0); }
.nd-bang-cq th { height: var(--gtdd-khoang-30); padding: var(--gtdd-khoang-3) var(--gtdd-khoang-5); background: var(--gtdd-nen-phu); text-align: left; font-weight: var(--gtdd-dam-500); font-size: var(--gtdd-co-chu-12);
  line-height: var(--gtdd-dong-1-2); overflow-wrap: anywhere; }
.nd-bang-cq td { height: var(--gtdd-khoang-32); padding: var(--gtdd-khoang-0); background: var(--gtdd-nen); }
.nd-bang-cq td:focus-within { box-shadow: inset var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-2) var(--gtdd-chinh); }
.nd-bang-cq .nd-stt { padding: var(--gtdd-khoang-0); background: var(--gtdd-nen-phu); color: var(--gtdd-chu-phu); text-align: center; font-size: var(--gtdd-co-chu-12);
  line-height: var(--gtdd-khoang-32); font-variant-numeric: tabular-nums; }
.nd-bang-cq th.nd-stt { color: inherit; }
.nd-bang-cq :deep(.nd-o) { width: var(--gtdd-khoang-100-phan-tram); }
.nd-bang-cq :deep(.nd-o input) { height: var(--gtdd-khoang-31); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-5); border-radius: var(--gtdd-khoang-0); font-size: var(--gtdd-co-chu-13); }
@container nd-form (max-width: 640px) {
  .nd-bang-cq, .nd-bang-cq tbody { display: block; border: var(--gtdd-khoang-0); border-radius: var(--gtdd-khoang-0); }
  .nd-bang-cq colgroup, .nd-bang-cq thead { display: none; }
  .nd-bang-cq tbody tr { display: grid; grid-template-columns: var(--gtdd-luoi-2); margin-bottom: var(--gtdd-khoang-8); overflow: hidden;
    border: solid var(--gtdd-vien-luoi-dam); border-width: var(--gtdd-khoang-1) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-1); border-radius: var(--gtdd-bo-goc); }
  .nd-bang-cq tbody td { display: block; height: auto; }
  .nd-bang-cq tbody td[data-nhan]::before { content: attr(data-nhan); display: block; padding: var(--gtdd-khoang-4) var(--gtdd-khoang-6) var(--gtdd-khoang-0); font-size: var(--gtdd-co-chu-12); line-height: var(--gtdd-dong-1-2);
    color: var(--gtdd-chu-phu); }
  .nd-bang-cq tbody td.nd-stt { grid-column: var(--gtdd-cot-toan-hang); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-8); text-align: left; line-height: var(--gtdd-khoang-26); }
  .nd-bang-cq tbody td.nd-stt::before { content: var(--nd-nguoi-thu, "Người thứ "); }
}
/* Khung các ô của form: viền + bo như khung xem trước, tự cuộn; mép trên ngang khung xem trước (hàng Mẫu đơn cao bằng hàng nút) */
.nd-form { height: var(--gtdd-khoang-100-phan-tram); }
.nd-than { container: nd-form / inline-size; border: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-radius: var(--gtdd-bo-goc-lon); padding: var(--gtdd-khoang-14) var(--gtdd-khoang-14) var(--gtdd-khoang-16); }
.nd-than > :first-child { margin-top: var(--gtdd-khoang-0); }
/* Nhãn ô đậm hơn chữ thường một chút (người dùng 11/11/2026: "in đậm label lên chút xíu"); chữ gõ trong ô vẫn thường */
.nd-than label { font-weight: var(--gtdd-dam-500); }
.nd-than label :deep(:is(input, textarea, li)) { font-weight: var(--gtdd-dam-400); }
/* Ô Sử dụng từ thời điểm: nút gạt Năm | Ngày đặt tuyệt đối ở góc phải dòng nhãn; nhãn chừa chỗ (dài thì xuống dòng, không chui dưới nút) */
.nd-thoi-diem { position: relative; }
.nd-gat { position: absolute; top: var(--gtdd-khoang-am-2); right: var(--gtdd-khoang-0); gap: var(--gtdd-khoang-2); padding: var(--gtdd-khoang-2); border-radius: var(--gtdd-bo-goc); background: var(--gtdd-nen-phu); }
/* Ô Mục đích (chọn nhiều): khung trông như một ô nhập, bên trong là các thẻ mã rồi tới chỗ gõ; danh sách xổ và mũi tên ▾ bám theo khung */
.nd-nhieu { position: relative; display: flex; flex-wrap: wrap; align-items: center; gap: var(--gtdd-khoang-4); min-height: var(--gtdd-o-nhieu-nhap-don-cao-toi-thieu); padding: var(--gtdd-khoang-3) var(--gtdd-khoang-26) var(--gtdd-khoang-3) var(--gtdd-khoang-6);
  border: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-radius: var(--gtdd-bo-goc-o-nhap); cursor: text; }
.nd-nhieu:focus-within { border-color: var(--gtdd-chinh); box-shadow: var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-1) var(--gtdd-chinh); }
.nd-nhieu :deep(.o-chon) { flex: var(--gtdd-gian-56); width: auto; min-width: var(--gtdd-o-nhieu-nhap-don-rong-toi-thieu); }
.nd-nhieu :deep(.o-chon [data-slot="root"]) { position: static; }   /* mũi tên ▾ bám góc phải của khung, không của chỗ gõ */
.nd-nhieu :deep(.o-chon input) { height: var(--gtdd-khoang-24); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-4); border-radius: var(--gtdd-khoang-0); }
.nd-nhieu :deep(.o-chon [data-slot="trailing"]) { padding-inline: var(--gtdd-khoang-9); }
.nd-nhieu .nd-the { font-weight: var(--gtdd-dam-500); }
.nd-the { display: inline-flex; align-items: center; gap: var(--gtdd-khoang-4); padding: var(--gtdd-khoang-1) var(--gtdd-khoang-8); border-radius: var(--gtdd-bo-goc-vien); background: var(--gtdd-nen-phu); font-size: var(--gtdd-co-chu-12); }
.nd-the .nd-the__bo { padding: var(--gtdd-khoang-0); color: var(--gtdd-chu-phu); }
.nd-goi-y { max-width: var(--gtdd-goi-y-nhap-don-rong-toi-da); margin: var(--gtdd-khoang-0); white-space: pre-line; font-size: var(--gtdd-co-chu-12); line-height: var(--gtdd-dong-1-35); }
.nd-anh { display: flex; flex-direction: column; gap: var(--gtdd-khoang-6); margin: var(--gtdd-khoang-0); padding: var(--gtdd-khoang-0); list-style: none; font-size: var(--gtdd-co-chu-13); }
.nd-anh li { display: flex; align-items: center; gap: var(--gtdd-khoang-8); }
.nd-chon-tep { position: relative; display: inline-flex; cursor: pointer; }
.nd-chon-tep input { position: absolute; inset: var(--gtdd-khoang-0); width: var(--gtdd-khoang-100-phan-tram); opacity: var(--gtdd-do-mo-0); cursor: pointer; }
/* cột đơn đã lưu + hai khung form / xem trước: cột cao theo hai khung (SplitPane tự tính cao); cửa sổ hẹp thì xếp trên dưới */
.nd-khung { display: flex; align-items: stretch; gap: var(--gtdd-khoang-12); min-width: var(--gtdd-khoang-0); }
.nd-khung--chi-cot { height: var(--gtdd-khoang-60-vh); }
@media (max-width: 859px) { .nd-khung { flex-direction: column; } }
/* ô Họ và tên / Số CCCD điền từ chữ in trên thẻ: nền vàng nhạt tới khi sửa hoặc bấm Đã so khớp */
.nd-so-lai :deep(input) { background: color-mix(in srgb, var(--gtdd-mau-canh-vang) var(--gtdd-khoang-22-phan-tram), transparent); }
.nd-giay-to { display: grid; grid-template-columns: var(--gtdd-luoi-3); gap: var(--gtdd-khoang-12); }
@container nd-form (max-width: 520px) { .nd-giay-to { grid-template-columns: var(--gtdd-luoi-1); gap: var(--gtdd-khoang-8); } }
/* Khung form hẹp (01/12/2026, UX-6 — cửa sổ 1024 px ba cột, điện thoại): Họ và tên một hàng, Năm sinh + Số CCCD hàng dưới; bốn ô thửa
   thành hai hàng; Mục đích + Thời điểm, Thời hạn + Nguồn gốc mỗi ô một hàng — trước đó ô Năm sinh còn khoảng 40 px */
@container nd-form (max-width: 520px) {
  .nd-hang-nguoi > :nth-child(1) { grid-column: var(--gtdd-cot-span-6); }
  .nd-hang-nguoi > :nth-child(2) { grid-column: var(--gtdd-cot-span-2); }
  .nd-hang-nguoi > :nth-child(3) { grid-column: var(--gtdd-cot-span-4); }
  .nd-hang-thua { grid-template-columns: var(--gtdd-luoi-2); }
  .nd-hang-muc, .nd-hang-han { grid-template-columns: var(--gtdd-luoi-1); }
  .nd-hang-han > * { grid-column: auto; }
}
/* cao 36 px = hàng Mẫu đơn (tab) bên form, để hai hàng đầu hai khung cùng một đường ngang */
.nd-nut { position: sticky; top: var(--gtdd-khoang-0); z-index: var(--gtdd-tang-nhap-don-nut); display: flex; flex-wrap: wrap; align-items: center; gap: var(--gtdd-khoang-4); min-height: var(--gtdd-thanh-nut-nhap-don-cao-toi-thieu); background: var(--gtdd-nen); }
/* flex-wrap (01/12/2026, UX-6): khung xem trước hẹp (cửa sổ 1024 px ba cột, điện thoại) thì nút xuống hàng — trước đó In, Lưu, Lưu vào
   hồ sơ, Đơn mới nằm ngoài mép khung, không bấm được */
.nd-doi { margin-left: var(--gtdd-khoang-6); }
.nd-pdf { border: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-radius: var(--gtdd-bo-goc-lon); background: var(--gtdd-nen-giay); }
/* Màn cảm ứng (#1049 đợt 2 còn thiếu): ô nhập / ô chọn trong hai lưới cao 40 px cho dễ chạm (ô bảng 41 = ô nhập 40 + viền
   dưới 1); dạng thẻ khung hẹp giữ nguyên (luật @container cụ thể hơn nên thắng). */
@media (pointer: coarse) {
  .gtdd-bang-thua td, .nd-bang-cq td { height: var(--gtdd-khoang-41); }
  .gtdd-bang-thua :deep(.nd-o input), .gtdd-bang-thua :deep(.o-chon input), .nd-bang-cq :deep(.nd-o input) { height: var(--gtdd-khoang-40); }
  .gtdd-bang-thua .nd-stt, .gtdd-bang-thua .nd-cot-pl, .nd-bang-cq .nd-stt { line-height: var(--gtdd-khoang-40); }
}
</style>
