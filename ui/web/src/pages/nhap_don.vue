<script setup lang="ts">
// Trang Nhập đơn đăng ký — máy chủ: ui/api/routers/nhap_don.py. Form là trạng thái của trình duyệt (F5 = form trống); mỗi lần đổi ô,
// sau 250 ms gửi cả form lấy bản xem trước (HTML của don_dang_ky.html_don dựng từ chính file Word đã điền), bỏ kết quả của lời gọi cũ về
// muộn — logic ở components/nhap_don/don.ts. In đơn: lấy bản xem trước của ĐÚNG trạng thái form lúc bấm rồi mới gọi hộp in trên khung
// (ND-02). Đổi mẫu giữ ô đã gõ (Q9); đổi địa bàn → đặt lại địa chỉ thôn / mã loại đất theo địa bàn mới và báo (Q9, ND-04).
// PR #158: Kính gửi / địa danh / ngày theo địa bàn (không ô); ô chọn Mẫu đơn một dòng; giấy tờ (1)(2)(3) một dòng; hàng nút chỉ có biểu
// tượng (tên ở tooltip): mã QR (góc trái, chế độ máy) · In đơn · Xuất file (Word / PDF) · Lưu vào hồ sơ (khi đủ chữ ký + hai mặt thẻ) ·
// Mở thư mục (chế độ máy: hồ sơ của đơn đang nhập / các đơn đã lưu) · Đơn mới. Ảnh CCCD + chữ ký điện thoại gửi chỉ hiện trong bản xem trước (máy chủ chèn theo don_id của thân).
// Bố cục hai khung (port KEO_DOI_JS của PR #158): SplitPane — kéo khe đổi độ rộng, nhấp đúp về chia đôi, nút Đổi chỗ hai khung; cụm
// − % + phóng bản xem trước (components/nhap_don/bo-cuc.ts), chỉ đổi hiển thị.
// 11/11/2026: cột "Theo ngày" bên trái (components/nhap_don/DonDaLuu.vue — chế độ máy): ngày + số đơn đã Lưu vào hồ sơ, đơn của ngày;
// bấm một đơn → nạp vào form (don.moDaLuu) để sửa, chụp lại CCCD / ký lại rồi Lưu vào hồ sơ = thay hồ sơ đó (thân mang sua_id); đơn vừa
// lưu cũng thành đơn đang sửa — sửa tiếp không bị báo trùng, Đơn mới để sang người kế tiếp.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { thongBao } from '../api/thong-bao'
import { trangThai } from '../api/trang-thai'
import { bieuTuong } from '../bieu-tuong'
import BlockedPageNotice from '../components/chung/BlockedPageNotice.vue'
import HopThongBao from '../components/chung/HopThongBao.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import MarkdownNhe from '../components/chung/MarkdownNhe.vue'
import OChon, { type MucChon } from '../components/chung/OChon.vue'
import PrintFrame from '../components/chung/PrintFrame.vue'
import SplitPane from '../components/chung/SplitPane.vue'
import { docZoom, ghiZoom, huongLat, kepZoom, KHOA_DOI, KHOA_TRAI, nhanZoom, zoomNho, zoomTo } from '../components/nhap_don/bo-cuc'
import DauPhanLoai from '../components/nhap_don/DauPhanLoai.vue'
import DonDaLuu from '../components/nhap_don/DonDaLuu.vue'
import { CAU_CHUA_DOC, CHI_NAM, dongTrong, KHAC, type MaMau, NGAY_THANG_NAM, taoDon } from '../components/nhap_don/don'

// Tên các nút chỉ có biểu tượng (đầu tooltip; tài liệu gọi nút theo tên này) — như TEN_NUT của trang Streamlit
const NUT_IN = 'In đơn — mở hộp in của trình duyệt (khổ A4) với đúng bản xem trước bên dưới'
const NUT_XUAT = 'Xuất file — Word hoặc PDF'
const NUT_LUU = 'Lưu vào hồ sơ — đơn (+ CCCD nếu có) thành hồ sơ đơn ĐKĐĐ chưa có GCN trong dau_vao/bieu_mau_da_ky/<thôn>/ và dòng báo cáo Đã kiểm trong phiên ddk_<thôn>'
const NUT_THU_MUC = 'Mở thư mục — hồ sơ của đơn đang nhập, hoặc thư mục các đơn đã lưu để gửi đi in'
const MUC_HO_SO = 'Hồ sơ của đơn đang nhập'
const MUC_CAC_DON = 'Các đơn đã lưu'
const NUT_MOI = 'Đơn mới —xóa thông tin người, thửa, giấy tờ, ảnh CCCD và chữ ký để nhập đơn tiếp theo; giữ mẫu và địa chỉ thôn'
const NUT_QR = 'Chụp CCCD hai mặt và ký trên điện thoại — mã QR'
const MUC_WORD = 'Word (.docx)'
const MUC_PDF = 'PDF'
const MUC_PDF_CCCD = 'PDF (đơn + CCCD)'
const NUT_NHO = 'Thu nhỏ bản xem trước'
const NUT_VUA = 'Vừa khung (100%)'
const NUT_TO = 'Phóng to bản xem trước'
const NUT_DOI = 'Đổi chỗ hai khung'

const { cong, md, baoDoi, loiNap, f, html, tenFile, loiMau, loiXem, duLieu, napMacDinh, chuanBiIn, donMoi, don, moPhien, hoiPhien,
  phanLoai, dauThua, sua, chupForm, moDaLuu } = taoDon(api, { baoDien: cau => thongBao(cau, 'success') })
// ---- đơn đã lưu theo ngày (cột trái): bấm một đơn → nạp vào form để sửa; đơn đang sửa bị xóa → về Đơn mới
const cotDaLuu = ref<InstanceType<typeof DonDaLuu> | null>(null)
const moDon = useHanhDong(async (id: string) => {
  if (await moDaLuu(id)) thongBao('Đã nạp đơn đã lưu vào form — sửa rồi bấm Lưu vào hồ sơ để thay', 'success', 3)
})
function khiXoaDon(id: string) { if (sua.value?.id === id) donMoi() }
// Mẫu đơn là ba tab (11/11/2026, người dùng: "dùng tab thay vì dropdown cho thuận tiện"); UTabs nhận chuỗi
const mauTab = computed({ get: () => f.mau as string, set: v => { f.mau = v as MaMau } })
const CAU_PHAN_LOAI = 'Có trong danh sách phân loại Bước 1? ✓ có (tự điền Diện tích, Mục đích từ danh sách — sửa tay được), ✗ không — thửa còn phải xử lý'
const NHAN_HOI_TO = 'Cách quy đổi số tờ bản đồ của địa bàn'
const CAU_CHUA_BUOC1 = 'Địa bàn chưa có kết quả Bước 1 (danh sách phân loại) — không kiểm được thửa có trong danh sách hay không.'
let lanNguCanh = -1
watch(() => trangThai.lanDoiNguCanh, n => { void napMacDinh(lanNguCanh >= 0 && n !== lanNguCanh); lanNguCanh = n }, { immediate: true })

// Phiên đơn điện thoại: hỏi mỗi 2 giây khi tab đang hiện (rev đổi → bản xem trước tự lấy lại); tab được bấm vào → lấy lại quyền đơn
// đang mở của máy nếu tab khác đã giữ.
let hen: ReturnType<typeof setInterval> | undefined
const khiTieuDiem = () => { void hoiPhien(true) }
onMounted(() => {
  hen = setInterval(() => { if (document.visibilityState === 'visible') void hoiPhien(document.hasFocus()) }, 2000)
  window.addEventListener('focus', khiTieuDiem)
})
onBeforeUnmount(() => { clearInterval(hen); window.removeEventListener('focus', khiTieuDiem) })

// Mục đích sử dụng của mẫu một thửa (PR #138): nhiều mã theo thứ tự chọn ("ODT+CLN"), mục Khác mở ô gõ mã ngoài danh sách
const themLoai = ref('')
watch(themLoai, v => {
  if (v && !f.loai[f.mau].includes(v)) f.loai[f.mau] = [...f.loai[f.mau], v]
  if (v) setTimeout(() => { themLoai.value = '' })
})
function boLoai(m: string) { f.loai[f.mau] = f.loai[f.mau].filter(x => x !== m) }
const tenLoai = computed(() => Object.fromEntries(md.value?.loai_dat[f.mau] ?? []))
const dsThon = computed(() => md.value?.dia_chi_thon ?? [])
const dsLoai = computed<MucChon[]>(() => (md.value?.loai_dat[f.mau] ?? []).map(([m, t]) => ({ value: m, label: `${m} — ${t}` })))
const thonNgan = computed<MucChon[]>(() => dsThon.value.map(a => ({ value: a, label: a.split(',')[0]! })))
const goiYLoai = computed(() => 'Mã loại đất: ' + (md.value?.loai_dat.nnN ?? []).map(([m, t]) => `${m} — ${t}`).join(', '))
const MAU_CHON = computed(() => (md.value?.mau ?? []).map(m => ({ label: m.nhan, value: m.ma })))

// ---- Hai khung, phóng bản xem trước: mức nhớ ở localStorage, khung nạp lại tự đọc; lăn chuột trong khung báo lại qua __ndZoomNhan
const chia = ref<InstanceType<typeof SplitPane> | null>(null)
const khung = ref<InstanceType<typeof PrintFrame> | null>(null)
const zoom = ref(docZoom())
function datZoom(z: number) {
  zoom.value = ghiZoom(z)
  const w = khung.value?.cuaSo() as (Window & { ndZoom?: (z: number) => void }) | null | undefined
  try { w?.ndZoom?.(zoom.value) } catch { /* khung đang nạp lại: tự đọc mức đã nhớ */ }
}
type CuaSoNd = Window & { __ndZoomNhan?: (z: number) => void }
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
onMounted(() => {
  (window as CuaSoNd).__ndZoomNhan = z => { zoom.value = kepZoom(z) }
  window.addEventListener('keydown', chuyenPhim)
})
onBeforeUnmount(() => {
  delete (window as CuaSoNd).__ndZoomNhan
  window.removeEventListener('keydown', chuyenPhim)
})

// ---- In đơn, Xuất file
const inDon = useHanhDong(async () => {
  if (!(await chuanBiIn())) return                // chỉ in bản xem trước của đúng trạng thái form lúc bấm (ND-02)
  await nextTick()
  await khung.value?.inKhung()
})
const moXuat = ref(false)
const coCccd = computed(() => !!don.tt?.co_cccd)
const taiWord = useHanhDong(async () => {
  moXuat.value = false
  await api.taiFilePost('/api/nhap-don/word', duLieu.value, tenFile.value || 'Don_dang_ky.docx')
})
const taiPdf = useHanhDong(async () => {
  moXuat.value = false
  await api.taiFilePost('/api/nhap-don/pdf', duLieu.value, (tenFile.value || 'Don_dang_ky.docx').replace(/\.docx$/, '.pdf'))
})

// ---- Mở thư mục (chế độ máy, mở trên máy chạy máy chủ): hồ sơ của đơn đang nhập (gửi cả form — máy chủ tính mã từ tờ / thửa như lúc
// lưu) hoặc thư mục gốc các đơn đã lưu dau_vao/bieu_mau_da_ky/ (thân không có `don`) để gửi đi in
const moThuMuc = ref(false)
const moTm = useHanhDong(async (hoSo: boolean) => {
  moThuMuc.value = false
  const r = await api.post<{ cau: string }>('/api/nhap-don/mo-thu-muc', hoSo ? { don: duLieu.value } : {})
  thongBao(r.cau, 'success')
})

// ---- nút mã QR (ghép điện thoại qua máy chủ tiếp nhận; Mở / Dừng nhận dùng chung tuyến của trang Tiếp nhận)
interface KetNoi { mo: boolean; cau: string; pin?: string; url?: string; qr?: string; loi_qr?: string }
const moQr = ref(false)
const ketNoi = ref<KetNoi | null>(null)
const loiMo = ref('')
const hoiDung = ref(false)
async function napKetNoi() {
  try { ketNoi.value = await api.get<KetNoi>('/api/nhap-don/dien-thoai/ket-noi') } catch (e) {
    ketNoi.value = null
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') loiMo.value = e.loi
  }
}
// Mở bảng → nạp PIN / mã QR mới (không nhớ PIN ở trình duyệt); đang mở thì nạp lại mỗi 30 giây (bỏ qua khi tab ẩn) để thấy trạng thái
// mới: máy chủ tiếp nhận tạm ngừng nhận ghép vì nhập sai PIN nhiều lần (khoa_vi_sai_pin — PR #164), tab khác vừa bấm Mở / Dừng nhận.
let henQr: ReturnType<typeof setInterval> | undefined
watch(moQr, v => {
  hoiDung.value = false
  loiMo.value = ''
  clearInterval(henQr)
  if (!v) return
  if (don.id) void moPhien(don.id)               // điện thoại gửi vào đơn của tab này
  void napKetNoi()
  henQr = setInterval(() => { if (!hoiDung.value && document.visibilityState !== 'hidden') void napKetNoi() }, 30_000)
})
onBeforeUnmount(() => clearInterval(henQr))
const moNhan = useHanhDong(async () => {
  const d = await api.post<{ buoc: { buoc: string; ok: boolean; cau: string }[] }>('/api/tiep-nhan/mo-nhan')
  loiMo.value = d.buoc.filter(b => !b.ok).map(b => b.cau).join(' · ')
  await napKetNoi()
})
const dungNhan = useHanhDong(async () => {
  await api.post('/api/tiep-nhan/dong-nhan')
  hoiDung.value = false
  await napKetNoi()
})
async function chepLienKet() {
  try { await navigator.clipboard.writeText(ketNoi.value?.url ?? ''); thongBao('Đã chép', 'success', 2) } catch { /* trình duyệt chặn */ }
}

// ---- Lưu vào hồ sơ: hộp thoại kiểm trên đúng thân lúc mở (mã / thôn khớp với điều đang hiện), Lưu gửi lại thân đó + thôn.
// 11/11/2026 (người dùng): thiếu chữ ký / thẻ không chặn — chỉ cảnh báo; thẻ chọn được từ file máy (ảnh / PDF, nạp vào phiên đơn như
// điện thoại gửi); hồ sơ đã lưu thiếu CCCD → nút Bổ sung CCCD; ô tích tải luôn bản in gộp đơn + CCCD (PDF) sau khi lưu.
interface KiemLuu {
  ma: string; thon: string[]; thon_mac_dinh: string; thieu: string[]
  anh: { chu_ky: boolean; truoc: boolean; sau: boolean }; canh_bao: string[]; da_co: { thon: string; co_gt: boolean } | null
  sua: { id: string; ma: string; thon: string } | null          // đang sửa đơn đã lưu này: Lưu = thay hồ sơ của nó
}
const moLuu = ref(false)
const kiem = ref<KiemLuu | null>(null)
const thonLuu = ref('')
const taiGop = ref(false)
let thanLuu: (typeof duLieu.value & { sua_id: string; form: Record<string, unknown> }) | null = null
async function kiemLai() {
  const k = await api.post<KiemLuu>('/api/nhap-don/luu-ho-so/kiem', thanLuu)
  kiem.value = k
  return k
}
const moHopLuu = useHanhDong(async () => {
  thanLuu = { ...duLieu.value, sua_id: sua.value?.id ?? '', form: chupForm() }
  kiem.value = null
  const k = await kiemLai()
  thonLuu.value = k.sua?.thon && k.thon.includes(k.sua.thon) ? k.sua.thon
    : k.da_co?.thon && k.thon.includes(k.da_co.thon) ? k.da_co.thon
      : k.thon.includes(k.thon_mac_dinh) ? k.thon_mac_dinh : (k.thon[0] ?? '')
  moLuu.value = true
})
// Hồ sơ đã lưu thiếu CCCD và phiên đã có ảnh thẻ → nút chính là Bổ sung CCCD (chỉ thêm "<Mã> - GT.pdf" + cập nhật phiên)
const boSung = computed(() => !kiem.value?.sua && !!kiem.value?.da_co && !kiem.value.da_co.co_gt && (kiem.value.anh.truoc || kiem.value.anh.sau))
const NHAN_ANH = { chu_ky: 'Chữ ký', truoc: 'Mặt trước CCCD', sau: 'Mặt sau CCCD' } as const
// nhãn nút hộp thoại (hằng để test khớp nhãn tài liệu quét được — tests/quet_nhan_vue không đọc :label="biểu thức")
const NUT_BO_SUNG = 'Bổ sung CCCD'
const NUT_LUU_HOP = 'Lưu'
const NUT_LUU_SUA = 'Lưu thay đổi'
const NUT_CHON_TEP = 'Chọn file…'
const NUT_THAY_TEP = 'Thay bằng file…'
// Chọn file ảnh / PDF thẻ từ máy → POST multipart vào phiên đơn (cắt thẻ, đọc QR như ảnh điện thoại); xong hỏi lại phiên + kiểm lại hộp
const dangNap = ref('')
const napTep = useHanhDong(async (loai: 'truoc' | 'sau', e: Event) => {
  const o = e.target as HTMLInputElement
  const f = o.files?.[0]
  o.value = ''
  if (!f || !don.id) return
  const form = new FormData()
  form.append('don_id', don.id)
  form.append('loai', loai)
  form.append('tep', f, f.name)
  dangNap.value = loai
  try {
    await api.taiLen('/api/nhap-don/dien-thoai/anh', form)
    await hoiPhien()
    await kiemLai()
    thongBao(`Đã nạp ${NHAN_ANH[loai].toLowerCase()} từ file ${f.name}`, 'success', 3)
  } finally { dangNap.value = '' }
})
// Lưu xong máy chủ còn ghi thẳng kết quả vào phiên ddk_<thôn> (dòng Biểu 01 Đã kiểm, không OCR / rà soát — 11/11/2026); không ghi
// được thì câu loi_phien (PDF vẫn đã lưu, Bước 4 chế độ OCR đơn ĐKĐĐ sẽ OCR)
interface KetQuaLuu {
  ma: string; thon: string; duong_dan: string; phien: { phien: string; so_dong: number } | null; loi_phien: string; bo_sung: boolean
  canh_bao: string[]; da_luu_id?: string; sua?: boolean
}
const luu = useHanhDong(async () => {
  const r = await api.post<KetQuaLuu>('/api/nhap-don/luu-ho-so', { ...thanLuu, thon: thonLuu.value, bo_sung: boSung.value })
  moLuu.value = false
  const viec = r.bo_sung ? `Đã bổ sung CCCD vào hồ sơ ${r.duong_dan}` : r.sua ? `Đã lưu thay đổi vào hồ sơ ${r.duong_dan}` : `Đã lưu hồ sơ ${r.duong_dan}`
  // đơn vừa lưu thành đơn đang sửa: sửa tiếp rồi Lưu là thay hồ sơ đó (không báo trùng); Đơn mới để nhập người kế tiếp
  if (r.da_luu_id && !r.bo_sung) sua.value = { id: r.da_luu_id, ma: r.ma, thon: r.thon, luu_luc: sua.value?.id === r.da_luu_id ? sua.value.luu_luc : 'vừa xong' }
  void cotDaLuu.value?.nap()
  if (r.phien) thongBao(`${viec} và ghi ${r.phien.so_dong} dòng vào phiên ${r.phien.phien} (Đã kiểm — Bước 5 xuất được ngay).`, 'success')
  else thongBao(`${viec}. ${r.loi_phien}`, 'warning')
  if (taiGop.value && thanLuu) {
    await api.taiFilePost('/api/nhap-don/pdf', thanLuu, (tenFile.value || 'Don_dang_ky.docx').replace(/\.docx$/, '.pdf'))
  }
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- không có tiêu đề h1 (11/11/2026, người dùng: bỏ để form lên sát mép trên) -->
    <BlockedPageNotice v-if="cong" :loi="cong" />
    <HopThongBao v-else-if="loiNap && !md" muc="error" :cau="''">{{ loiNap }}</HopThongBao>
    <template v-else-if="md">
      <HopThongBao v-if="baoDoi" muc="warning" :cau="baoDoi" />
      <HopThongBao v-if="loiXem" muc="error" :cau="''">{{ loiXem }}</HopThongBao>

      <div class="nd-khung">
      <DonDaLuu v-if="md.dien_thoai" ref="cotDaLuu" :dang-sua="sua?.id ?? ''" @mo="moDon.chay($event)" @da-xoa="khiXoaDon" />
      <SplitPane ref="chia" class="min-w-0 flex-1" :nho-trai="KHOA_TRAI" :nho-doi="KHOA_DOI" :mac-dinh="50" xep>
        <!-- ============ khung form (bên trái, bên phải khi đã đổi chỗ) -->
        <template #trai>
        <form class="nd-form flex flex-col gap-3 overflow-auto" autocomplete="off" @submit.prevent>
          <!-- Một dòng: nhãn đứng trước ba tab mẫu (11/11/2026 — tab thay ô chọn xổ) -->
          <div class="flex items-center gap-3">
            <span class="nd-nhan whitespace-nowrap">Mẫu đơn</span>
            <UTabs v-model="mauTab" :items="MAU_CHON" :content="false" variant="link" size="sm" class="flex-1" aria-label="Mẫu đơn" />
          </div>
          <div v-if="sua" class="nd-dang-sua">
            <UIcon :name="bieuTuong('edit')" class="size-4 shrink-0" />
            <span class="min-w-0 flex-1">Đơn đã lưu <code>{{ sua.ma }}</code> (thôn {{ sua.thon }}, lưu {{ sua.luu_luc }}): sửa ô, chụp lại CCCD / ký lại (nút mã QR, hoặc chọn file trong hộp Lưu) rồi bấm <b>Lưu vào hồ sơ</b> để thay hồ sơ cũ.</span>
            <UButton label="Thôi sửa" color="neutral" variant="outline" size="xs" title="Bỏ các thay đổi chưa lưu và về form trống (như Đơn mới)" @click="donMoi" />
          </div>
          <p v-if="don.tt?.chua_doc" class="text-sm text-[var(--gtdd-chu-phu)]">{{ CAU_CHUA_DOC }}</p>

          <p class="mt-2 font-semibold">1. Người sử dụng đất</p>
          <div class="grid grid-cols-5 gap-3">
            <label class="col-span-3 flex flex-col gap-1 text-sm">Họ và tên<UInput v-model="f.ho_ten" class="w-full" /></label>
            <label class="col-span-2 flex flex-col gap-1 text-sm">Số CCCD<UInput v-model="f.cccd" class="w-full" /></label>
          </div>
          <label class="flex flex-col gap-1 text-sm">Địa chỉ<OChon v-model="f.dia_chi" :items="dsThon" :khac="KHAC" aria-label="Địa chỉ" /></label>
          <label v-if="f.dia_chi === KHAC" class="flex flex-col gap-1 text-sm">Địa chỉ (gõ tay)<UInput v-model="f.dia_chi_go" class="w-full" /></label>
          <div class="grid grid-cols-2 gap-3">
            <label class="flex flex-col gap-1 text-sm">Điện thoại<UInput v-model="f.dien_thoai" class="w-full" /></label>
            <label class="flex flex-col gap-1 text-sm">Hộp thư điện tử<UInput v-model="f.email" class="w-full" /></label>
          </div>

          <p class="mt-2 font-semibold">2. Thửa đất đăng ký</p>
          <template v-if="f.mau === 'nnN'">
            <table class="gtdd-bang-thua">
              <thead>
                <tr>
                  <th title="Thửa đất số">Thửa</th>
                  <th :title="`Tờ bản đồ số (tờ hiện hành, cấp 2)\n${md.goi_y_to}`"><span class="inline-flex items-center gap-1">Tờ <UIcon :name="bieuTuong('help')" class="size-3.5 text-[var(--gtdd-chu-phu)]" /></span></th>
                  <th :title="CAU_PHAN_LOAI" class="nd-cot-pl">PL</th>
                  <th title="Địa chỉ thửa đất (chọn thôn)">Địa chỉ</th>
                  <th title="Diện tích (m²)">DT (m²)</th><th :title="goiYLoai">Mục đích</th>
                  <th title="Thời hạn đề nghị, ví dụ: Lâu dài, 50 năm">Thời hạn</th><th title="Nguồn gốc sử dụng">Nguồn gốc</th><th />
                </tr>
              </thead>
              <tbody>
                <tr v-for="(r, i) in f.bang" :key="i">
                  <td class="w-16"><UInput v-model="r.thua" size="sm" class="w-full" aria-label="Thửa đất số" /></td>
                  <td class="w-14"><UInput v-model="r.to" size="sm" class="w-full" aria-label="Tờ bản đồ số" /></td>
                  <td class="nd-cot-pl"><DauPhanLoai :kq="dauThua(r.to, r.thua)" /></td>
                  <td class="w-36">
                    <OChon v-if="dsThon.length" v-model="r.dia_chi" :items="thonNgan" aria-label="Địa chỉ thửa đất (chọn thôn)" />
                    <UInput v-else v-model="r.dia_chi" size="sm" class="w-full" aria-label="Địa chỉ thửa đất" />
                  </td>
                  <td class="w-20"><UInput v-model="r.dien_tich" size="sm" class="w-full" aria-label="Diện tích (m²)" /></td>
                  <td class="w-28"><OChon v-model="r.loai_dat" :items="dsLoai.map(x => ({ value: x.value, label: x.value }))" aria-label="Mục đích" /></td>
                  <!-- Thời hạn / Nguồn gốc: ô chọn + Khác — gõ tay… như mẫu một thửa (11/11/2026) -->
                  <td class="w-28">
                    <OChon v-model="r.thoi_han" :items="md.thoi_han" :khac="KHAC" aria-label="Thời hạn đề nghị" />
                    <UInput v-if="r.thoi_han === KHAC" v-model="r.thoi_han_go" size="sm" class="mt-1 w-full" aria-label="Thời hạn đề nghị (gõ tay)" />
                  </td>
                  <td>
                    <OChon v-model="r.nguon_goc" :items="md.nguon_goc" :khac="KHAC" aria-label="Nguồn gốc sử dụng" />
                    <UInput v-if="r.nguon_goc === KHAC" v-model="r.nguon_goc_go" size="sm" class="mt-1 w-full" aria-label="Nguồn gốc sử dụng (gõ tay)" />
                  </td>
                  <td class="w-8"><UButton icon="material-symbols-light:close" color="neutral" variant="ghost" size="xs" tabindex="-1"
                                           aria-label="Xóa dòng" @click="f.bang.splice(i, 1)" /></td>
                </tr>
              </tbody>
            </table>
            <div><UButton label="＋ Thêm dòng" color="neutral" variant="outline" size="sm" @click="f.bang.push(dongTrong())" /></div>
            <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe cau="Mỗi dòng một thửa; thêm dòng ở cuối bảng. Thửa ghi ở trang **Danh sách các thửa đất** của đơn, tổng số thửa tự đếm. Cột **PL**: ✓ thửa có trong danh sách phân loại Bước 1 (máy điền sẵn DT, Mục đích từ danh sách — sửa tay được), ✗ không có — còn phải xử lý." /></p>
          </template>
          <template v-else>
            <div class="grid grid-cols-3 gap-3">
              <label class="flex flex-col gap-1 text-sm">
                <span class="flex items-center gap-1">Thửa đất số<DauPhanLoai :kq="dauThua(f.to, f.thua)" /></span>
                <UInput v-model="f.thua" class="w-full" />
              </label>
              <label class="flex flex-col gap-1 text-sm">
                <!-- dấu ? (11/11/2026): ô ghi tờ cấp 2 — rê chuột xem cách quy đổi số tờ của địa bàn (md.goi_y_to, nhiều dòng) -->
                <span class="inline-flex items-center gap-1">Tờ bản đồ số
                  <!-- :ui content h-auto: hộp tooltip của Nuxt UI cao cố định một dòng (h-6), câu nhiều dòng sẽ tràn ra ngoài -->
                  <UTooltip :content="{ side: 'top' }" :delay-duration="150" :ui="{ content: 'h-auto items-start' }">
                    <template #content><p class="nd-goi-y">{{ md.goi_y_to }}</p></template>
                    <!-- tabindex -1: Chrome coi <svg> có trình nghe focus (của UTooltip) là điểm dừng Tab — Tab từ Thửa đất số phải vào thẳng ô Tờ -->
                    <UIcon :name="bieuTuong('help')" class="size-4 cursor-help text-[var(--gtdd-chu-phu)]" role="img" tabindex="-1" :aria-label="NHAN_HOI_TO" :title="md.goi_y_to" />
                  </UTooltip>
                </span>
                <UInput v-model="f.to" class="w-full" />
              </label>
              <label class="flex flex-col gap-1 text-sm">Diện tích (m²)<UInput v-model="f.dien_tich" class="w-full" /></label>
            </div>
            <label class="flex flex-col gap-1 text-sm">Địa chỉ thửa đất<OChon v-model="f.dia_chi_thua" :items="dsThon" :khac="KHAC" aria-label="Địa chỉ thửa đất" /></label>
            <label v-if="f.dia_chi_thua === KHAC" class="flex flex-col gap-1 text-sm">Địa chỉ thửa đất (gõ tay)<UInput v-model="f.dia_chi_thua_go" class="w-full" /></label>
            <div class="grid grid-cols-2 gap-3">
              <div class="flex flex-col gap-1 text-sm">
                <label class="flex flex-col gap-1">Mục đích sử dụng (loại đất)
                  <OChon v-model="themLoai" :items="dsLoai" :khac="KHAC" aria-label="Mục đích sử dụng (loại đất)" />
                </label>
                <div v-if="f.loai[f.mau].length" class="flex flex-wrap gap-1">
                  <span v-for="m in f.loai[f.mau]" :key="m" class="nd-the">{{ tenLoai[m] ? `${m} — ${tenLoai[m]}` : m }}
                    <button type="button" tabindex="-1" :aria-label="`Bỏ ${m}`" @click="boLoai(m)">×</button></span>
                </div>
                <label v-if="f.loai[f.mau].includes(KHAC)" class="flex flex-col gap-1">Mã loại đất khác (gõ tay)
                  <UInput v-model="f.loaiGo[f.mau]" class="w-full" /></label>
              </div>
              <div class="flex flex-col gap-1 text-sm">
                <label v-if="f.thoi_diem_kieu === CHI_NAM" class="flex flex-col gap-1">Sử dụng từ thời điểm<UInput v-model="f.thoi_diem" class="w-full" /></label>
                <label v-else class="flex flex-col gap-1">Sử dụng từ thời điểm<UInput v-model="f.thoi_diem_ngay" type="date" min="1900-01-01" :max="md.hom_nay" class="w-full" /></label>
                <URadioGroup v-model="f.thoi_diem_kieu" :items="[CHI_NAM, NGAY_THANG_NAM]" orientation="horizontal" size="sm" aria-label="Kiểu thời điểm" />
              </div>
            </div>
            <div class="grid grid-cols-5 gap-3">
              <div class="col-span-2 flex flex-col gap-3">
                <label class="flex flex-col gap-1 text-sm">Thời hạn đề nghị<OChon v-model="f.thoi_han" :items="md.thoi_han" :khac="KHAC" aria-label="Thời hạn đề nghị" /></label>
                <label v-if="f.thoi_han === KHAC" class="flex flex-col gap-1 text-sm">Thời hạn đề nghị (gõ tay)<UInput v-model="f.thoi_han_go" class="w-full" /></label>
              </div>
              <div class="col-span-3 flex flex-col gap-3">
                <label class="flex flex-col gap-1 text-sm">Nguồn gốc sử dụng<OChon v-model="f.nguon_goc" :items="md.nguon_goc" :khac="KHAC" aria-label="Nguồn gốc sử dụng" /></label>
                <label v-if="f.nguon_goc === KHAC" class="flex flex-col gap-1 text-sm">Nguồn gốc sử dụng (gõ tay)<UInput v-model="f.nguon_goc_go" class="w-full" /></label>
              </div>
            </div>
          </template>
          <p v-if="!phanLoai.co_buoc1" class="text-sm text-[var(--gtdd-chu-phu)]">{{ phanLoai.loi || CAU_CHUA_BUOC1 }}</p>
          <p v-if="!dsThon.length" class="text-sm text-[var(--gtdd-chu-phu)]">Địa bàn chưa có danh sách thôn — khai ở thanh bên (ô Thôn / TDP → ✎ Danh sách) để chọn địa chỉ theo thôn.</p>

          <p class="mt-2 font-semibold">3. Giấy tờ nộp kèm</p>
          <!-- Một dòng: nhãn (1) (2) (3) đứng trước ô (PR #158); khung hẹp thì mỗi ô một dòng -->
          <div class="nd-giay-to">
            <label v-for="i in [0, 1, 2]" :key="i" class="flex min-w-0 items-center gap-2 text-sm">
              <span class="nd-nhan">({{ i + 1 }})</span><UInput v-model="f.gt[i]" class="min-w-0 flex-1" :aria-label="`(${i + 1})`" />
            </label>
          </div>
        </form>
        </template>

        <!-- ============ khung xem trước: hàng nút biểu tượng + bản xem trước (cao kín khung) -->
        <template #phai>
        <div class="nd-xem flex h-full flex-col gap-3">
          <HopThongBao v-if="loiMau" muc="error" :cau="''">{{ loiMau }}</HopThongBao>
          <template v-else>
            <div class="nd-nut">
              <UPopover v-if="md.dien_thoai" v-model:open="moQr">
                <UTooltip :text="NUT_QR">
                  <UButton :icon="bieuTuong('qr_code_2')" color="neutral" variant="ghost" :aria-label="NUT_QR" />
                </UTooltip>
                <template #content>
                  <div class="flex w-[296px] flex-col items-center gap-2 p-4">
                    <template v-if="ketNoi?.mo">
                      <img v-if="ketNoi.qr" :src="ketNoi.qr" alt="Mã QR ghép điện thoại" class="nd-qr">
                      <p v-else class="text-xs text-[var(--gtdd-chu-phu)]">{{ ketNoi.loi_qr }}</p>
                      <p class="nd-qr-url">{{ ketNoi.url }}</p>
                      <p class="text-xs leading-snug text-[var(--gtdd-chu-phu)]">Điện thoại cùng Wi-Fi với máy này: mở Camera, quét mã (PIN {{ ketNoi.pin }} điền sẵn), chụp CCCD hai mặt rồi ký. Bấm Đơn mới thì điện thoại tự sang người kế tiếp.</p>
                      <div v-if="!hoiDung" class="grid w-full grid-cols-2 gap-2">
                        <UButton label="Chép liên kết" :icon="bieuTuong('content_copy')" color="neutral" variant="outline" size="sm" block @click="chepLienKet" />
                        <UButton label="Dừng nhận" :icon="bieuTuong('stop_circle')" color="neutral" variant="outline" size="sm" block
                                 title="Thu hồi mọi điện thoại đang ghép nối và hủy PIN dùng chung" @click="hoiDung = true" />
                      </div>
                      <template v-else>
                        <p class="text-xs text-[var(--gtdd-chu-phu)]">Dừng sẽ thu hồi mọi điện thoại đang ghép nối và hủy PIN dùng chung; ảnh đã gửi vẫn còn. Muốn chụp tiếp phải mở nhận lại và quét mã mới.</p>
                        <div class="grid w-full grid-cols-2 gap-2">
                          <UButton label="Hủy" color="neutral" variant="outline" size="sm" block @click="hoiDung = false" />
                          <UButton label="Xác nhận dừng" color="primary" size="sm" block :loading="dungNhan.dang.value" @click="dungNhan.chay()" />
                        </div>
                      </template>
                    </template>
                    <template v-else>
                      <p v-if="ketNoi" class="self-start text-sm">{{ ketNoi.cau }}</p>
                      <UButton label="Mở nhận từ điện thoại" color="primary" block :loading="moNhan.dang.value" @click="moNhan.chay()" />
                    </template>
                    <p v-if="loiMo" class="text-xs text-error">{{ loiMo }}</p>
                  </div>
                </template>
              </UPopover>
              <span class="flex-1" />
              <UTooltip :text="NUT_NHO">
                <UButton :icon="bieuTuong('zoom_out')" color="neutral" variant="ghost" class="nd-zoom" :aria-label="NUT_NHO" @click="datZoom(zoomNho(zoom))" />
              </UTooltip>
              <UTooltip :text="NUT_VUA">
                <UButton :label="nhanZoom(zoom)" color="neutral" variant="ghost" class="nd-zoom nd-zoom-muc" :aria-label="NUT_VUA" @click="datZoom(1)" />
              </UTooltip>
              <UTooltip :text="NUT_TO">
                <UButton :icon="bieuTuong('zoom_in')" color="neutral" variant="ghost" class="nd-zoom" :aria-label="NUT_TO" @click="datZoom(zoomTo(zoom))" />
              </UTooltip>
              <UTooltip :text="NUT_DOI">
                <UButton :icon="bieuTuong('swap_horiz')" color="neutral" variant="ghost" class="nd-doi" :aria-label="NUT_DOI" @click="chia?.doiBen()" />
              </UTooltip>
              <UTooltip :text="NUT_IN">
                <UButton :icon="bieuTuong('print')" color="primary" :aria-label="NUT_IN" :loading="inDon.dang.value" :disabled="!html" @click="inDon.chay()" />
              </UTooltip>
              <UPopover v-model:open="moXuat">
                <UTooltip :text="NUT_XUAT">
                  <UButton :icon="bieuTuong('tai')" color="neutral" variant="ghost" :aria-label="NUT_XUAT" :disabled="!html"
                           :loading="taiWord.dang.value || taiPdf.dang.value" />
                </UTooltip>
                <template #content>
                  <div class="flex w-[220px] flex-col gap-1 p-2">
                    <UButton :label="MUC_WORD" :icon="bieuTuong('description')" color="neutral" variant="ghost" block class="justify-start"
                             :title="coCccd ? 'File .docx để sửa thêm trong Word — kèm chữ ký và trang CCCD' : 'File .docx để sửa thêm trong Word'"
                             @click="taiWord.chay()" />
                    <UButton :label="coCccd ? MUC_PDF_CCCD : MUC_PDF" :icon="bieuTuong('picture_as_pdf')" color="neutral" variant="ghost" block
                             class="justify-start" :title="coCccd ? 'Một file PDF khổ A4, giống hệt bản in — đơn + trang CCCD hai mặt' : 'Một file PDF khổ A4, giống hệt bản in'"
                             @click="taiPdf.chay()" />
                  </div>
                </template>
              </UPopover>
              <UTooltip v-if="md.dien_thoai" :text="NUT_LUU">
                <UButton :icon="bieuTuong('drive_file_move')" color="neutral" variant="ghost" :aria-label="NUT_LUU" :loading="moHopLuu.dang.value"
                         @click="moHopLuu.chay()" />
              </UTooltip>
              <UPopover v-if="md.dien_thoai" v-model:open="moThuMuc">
                <UTooltip :text="NUT_THU_MUC">
                  <UButton :icon="bieuTuong('folder_open')" color="neutral" variant="ghost" :aria-label="NUT_THU_MUC" :loading="moTm.dang.value" />
                </UTooltip>
                <template #content>
                  <div class="flex w-[250px] flex-col gap-1 p-2">
                    <UButton :label="MUC_HO_SO" :icon="bieuTuong('folder_open')" color="neutral" variant="ghost" block class="justify-start"
                             title="Thư mục hồ sơ đã lưu của đơn này (theo tờ / thửa đang gõ): file đơn «… - GCN.pdf» và CCCD «… - GT.pdf»"
                             @click="moTm.chay(true)" />
                    <UButton :label="MUC_CAC_DON" :icon="bieuTuong('print')" color="neutral" variant="ghost" block class="justify-start"
                             title="Thư mục chứa mọi đơn đã lưu (dau_vao/bieu_mau_da_ky/, mỗi thôn một thư mục) — lấy file đơn «… - GCN.pdf» để gửi đi in"
                             @click="moTm.chay(false)" />
                  </div>
                </template>
              </UPopover>
              <UTooltip :text="NUT_MOI">
                <UButton :icon="bieuTuong('note_add')" color="neutral" variant="ghost" :aria-label="NUT_MOI" @click="donMoi" />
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

      <UModal v-model:open="moLuu" :title="kiem?.sua ? 'Lưu thay đổi vào hồ sơ đơn ĐKĐĐ' : 'Lưu vào hồ sơ đơn ĐKĐĐ'" :ui="{ content: 'max-w-md' }">
        <template #body>
          <div v-if="kiem" class="flex flex-col gap-3 text-sm">
            <template v-if="kiem.thieu.length">
              <p>Chưa lưu được:</p>
              <ul class="list-disc pl-5"><li v-for="x in kiem.thieu" :key="x">{{ x }}</li></ul>
            </template>
            <template v-else>
              <p>Mã hồ sơ <code>{{ kiem.ma }}</code></p>
              <label class="flex flex-col gap-1">Thôn<USelect v-model="thonLuu" :items="kiem.thon" class="w-full" aria-label="Thôn" :disabled="boSung" /></label>
              <!-- ảnh của phiên đơn: từ điện thoại hoặc chọn file máy (mặt thẻ); chữ ký chỉ từ điện thoại -->
              <ul class="nd-anh">
                <li v-for="l in (['chu_ky', 'truoc', 'sau'] as const)" :key="l">
                  <UIcon :name="kiem.anh[l] ? 'lucide:circle-check' : 'lucide:circle-x'" :class="kiem.anh[l] ? 'text-success' : 'text-dimmed'" class="size-4" />
                  <span class="flex-1">{{ NHAN_ANH[l] }}{{ kiem.anh[l] ? '' : ' — chưa có' }}</span>
                  <label v-if="l !== 'chu_ky'" class="nd-chon-tep">
                    <UButton :label="kiem.anh[l] ? NUT_THAY_TEP : NUT_CHON_TEP" color="neutral" variant="outline" size="xs" :loading="dangNap === l" as="span" />
                    <input type="file" accept="image/jpeg,image/png,application/pdf" :aria-label="`${NHAN_ANH[l]} từ file`" @change="napTep.chay(l, $event)">
                  </label>
                </li>
              </ul>
              <ul v-if="kiem.canh_bao.length" class="list-disc pl-5 text-xs text-[var(--gtdd-chu-phu)]"><li v-for="x in kiem.canh_bao" :key="x">{{ x.replaceAll('<Mã>', kiem.ma) }}</li></ul>
              <p v-if="kiem.sua" class="text-xs text-[var(--gtdd-chu-phu)]">
                Thay hồ sơ đã lưu «{{ kiem.sua.ma }}» (thôn {{ kiem.sua.thon }})<template v-if="kiem.sua.ma !== kiem.ma || kiem.sua.thon !== thonLuu"> bằng «{{ kiem.ma }}» ở thôn {{ thonLuu }}</template>: ghi lại «{{ kiem.ma }} - GCN.pdf»{{ kiem.anh.truoc || kiem.anh.sau ? ` và «${kiem.ma} - GT.pdf»` : '' }}, dòng báo cáo mới (Đã kiểm) vào phiên ddk_&lt;thôn&gt;. Không xóa gì: file cũ dời vào thư mục _cu_ của đơn, dòng báo cáo cũ đặt Loại bỏ.
              </p>
              <p v-if="kiem.da_co" class="text-xs" :class="boSung ? '' : 'text-error'">
                Hồ sơ {{ kiem.ma }} đã lưu ở thôn {{ kiem.da_co.thon }}{{ kiem.da_co.co_gt ? ' (đủ CCCD) — Lưu sẽ bị từ chối, không đè.' : boSung ? ' nhưng chưa có CCCD — bấm Bổ sung CCCD để thêm «' + kiem.ma + ' - GT.pdf» và cập nhật dòng báo cáo.' : ' nhưng chưa có CCCD — nạp ảnh thẻ (điện thoại hoặc file) rồi bấm Bổ sung CCCD.' }}
              </p>
              <p v-else-if="!kiem.sua" class="text-xs text-[var(--gtdd-chu-phu)]">Ghi «{{ kiem.ma }} - GCN.pdf» (đơn){{ kiem.anh.truoc || kiem.anh.sau ? ` và «${kiem.ma} - GT.pdf» (CCCD)` : '' }} vào dau_vao/bieu_mau_da_ky/{{ thonLuu }}/{{ kiem.ma }}/ và ghi luôn dòng báo cáo (Đã kiểm) vào phiên ddk_&lt;thôn&gt; — không OCR lại, không phải rà soát.</p>
              <UCheckbox v-model="taiGop" label="Tải luôn bản in gộp đơn + CCCD (một file PDF) sau khi lưu" />
            </template>
          </div>
        </template>
        <template v-if="kiem && !kiem.thieu.length" #footer>
          <div class="flex w-full gap-2">
            <UButton label="Thôi" color="neutral" variant="outline" class="flex-1 justify-center" @click="moLuu = false" />
            <UButton :label="boSung ? NUT_BO_SUNG : kiem.sua ? NUT_LUU_SUA : NUT_LUU_HOP" color="primary" class="flex-1 justify-center" :loading="luu.dang.value"
                     :disabled="!thonLuu || (!!kiem.da_co && !boSung)" @click="luu.chay()" />
          </div>
        </template>
      </UModal>
    </template>
    <KhungCho v-else kieu="chia" cau="Đang mở mẫu đơn…" />
  </div>
</template>

<style scoped>
.gtdd-bang-thua { width: 100%; border-collapse: collapse; font-size: 13px; }
.nd-the { display: inline-flex; align-items: center; gap: 4px; padding: 1px 8px; border-radius: 999px; background: var(--gtdd-nen-phu); font-size: 12px; }
.nd-the button { color: var(--gtdd-chu-phu); }
.gtdd-bang-thua th { text-align: left; font-weight: 500; padding: 4px; border-bottom: 1px solid var(--gtdd-vien); cursor: help; }
.gtdd-bang-thua td { padding: 2px; vertical-align: top; }
.gtdd-bang-thua .nd-cot-pl { width: 28px; text-align: center; padding-top: 7px; }
.nd-goi-y { max-width: 420px; margin: 0; white-space: pre-line; font-size: 12px; line-height: 1.35; }
.nd-anh { display: flex; flex-direction: column; gap: 6px; margin: 0; padding: 0; list-style: none; font-size: 13px; }
.nd-anh li { display: flex; align-items: center; gap: 8px; }
.nd-chon-tep { position: relative; display: inline-flex; cursor: pointer; }
.nd-chon-tep input { position: absolute; inset: 0; width: 100%; opacity: 0; cursor: pointer; }
.nd-nhan { font-size: 14px; font-weight: 500; }
/* cột đơn đã lưu + hai khung form / xem trước: cột cao theo hai khung (SplitPane tự tính cao); cửa sổ hẹp thì xếp trên dưới */
.nd-khung { display: flex; align-items: stretch; gap: 12px; min-width: 0; }
@media (max-width: 859px) { .nd-khung { flex-direction: column; } }
.nd-dang-sua { display: flex; align-items: center; gap: 8px; padding: 8px 10px; border-radius: 10px; background: var(--gtdd-nen-phu); font-size: 13px;
  line-height: 1.35; }
.nd-form { container: nd-form / inline-size; }
/* Đệm 4 px cho viền tiêu điểm của ô không bị overflow cắt, bù lề âm để ô thẳng hàng với tiêu đề trang và mép trên khung xem trước;
   phải chừa 12 px cho thanh cuộn */
.nd-form { margin: -4px 0 0 -4px; padding: 4px 12px 4px 4px; height: calc(100% + 4px); }
.nd-giay-to { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
@container nd-form (max-width: 520px) { .nd-giay-to { grid-template-columns: minmax(0, 1fr); gap: 8px; } }
/* cao 36 px = hàng Mẫu đơn (tab) bên form, để hai hàng đầu hai khung cùng một đường ngang */
.nd-nut { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 4px; min-height: 36px; background: var(--gtdd-nen); }
.nd-xem { container: nd-xem / inline-size; }
.nd-zoom-muc { min-width: 46px; justify-content: center; font-size: 12px; font-variant-numeric: tabular-nums; }
.nd-doi { margin-left: 6px; }
/* khung xem trước hẹp: ẩn cụm − % + (Ctrl / ⌘ + lăn chuột trên tờ vẫn phóng), như trang Streamlit */
@container nd-xem (max-width: 470px) { .nd-zoom { display: none; } }
.nd-qr { width: 176px; height: 176px; border-radius: 10px; }
.nd-qr-url { margin: 0; font-family: ui-monospace, monospace; font-size: 11.5px; text-align: center; word-break: break-all; }
</style>
