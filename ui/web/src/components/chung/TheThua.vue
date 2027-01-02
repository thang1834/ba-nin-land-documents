<script setup lang="ts">
// Thẻ thửa của trang Bản đồ (thành phần dùng chung, quy-uoc.md mục 6; 06-ban-do.md mục 3.1.2 điểm 4, đã xoá 17/12/2026). Ba dạng: chưa chọn thửa; thửa chỉ
// có ở bộ phụ (không tab, không ô nhập); thửa bộ chính — tiêu đề + nhãn trạng thái + 📍, hai tab Thông tin (mở sẵn mỗi khi sang thửa khác)
// → Quy chủ. Tab Quy chủ tự lưu khi rời ô / Enter (không có nút Lưu): gửi giá trị lúc mở thẻ để máy chủ chỉ ghi ô đổi (409 khi tab khác
// vừa sửa cùng ô — ô nạp lại giá trị mới); lưu xong giữ nguyên thửa và tab, ô nạp lại giá trị vừa lưu. Chữ dữ liệu chỉ qua {{ }}.
import { computed, ref, watch } from 'vue'
import { bieuTuong } from '../../bieu-tuong'
import type { BoBd, ThuocTinh } from './ban-do/ban-do-leaflet'
import { IN_LAI, KHOA_IN_LAI, KHOA_TRANG_THAI_DON, TRANG_THAI_DON, useTuLuuQuyChu, type DichQuyChu, type KetQuaDongBo, type KetQuaHangLoat, type SheetDrive } from './ban-do/tu-luu-quy-chu'
import { thongBao } from '../../api/thong-bao'
import { chuTrenMau } from './mau-chip'
import { LoiApi } from '../../api/client'
import { chu as chuNN } from '../../ngon-ngu'
import { DONG_GHI_CHU } from '../../gioi-han'
import { CACH_TU_DONG_BO_DRIVE_MS } from '../../thoi-gian'
import { nhanCanhBaoThua, nhanInLai, nhanLyDoRaSoat, nhanSheetNguon, nhanTrangThaiDon, nhanTrangThaiThua } from './nhan-trang-thai'
import { nhanCauDayDrive, nhanCauHangLoat, nhanCauTheThua, nhanCotDiff, nhanGiaTriDiff, nhanLyDoDiff, nhanLyDoHangLoat } from './nhan-the-thua'
import { nhanLoaiDat } from '../nhap_don/nhan-mac-dinh'
import { capXaDangChon } from '../../api/web'
import { chuThon, chuThonNho } from './cap-don-vi'

// cach: cách xem của trang ('hai_cap' = số tờ trên thẻ là tờ 2 cấp; '' = tờ của bộ chính) — đi kèm lời gọi nạp / lưu thẻ
// chiXem: không có tab Quy chủ (máy chủ trung tâm, người chỉ có quyền xem địa bàn)
// dich: nơi đọc thẻ / lưu ô (máy chủ trung tâm — components/ban_do/nguon.ts)
// coLichSu: nút Lịch sử cuối tab Quy chủ (máy chủ trung tâm, chỉ xem — trang mở khung lich_su/LichSu.vue)
const props = defineProps<{ p: ThuocTinh | null; phuRieng: ThuocTinh | null; bo: { chinh: BoBd; phu: BoBd | null } | null; coBoPhu: boolean; cach?: string
  xuDong?: string; chiXem?: boolean; dich: DichQuyChu; coLichSu?: boolean }>()
const emit = defineEmits<{ daLuu: [ma: string, p: ThuocTinh]; lichSu: [ma: string] }>()

const tab = ref('thong_tin')

function m2(v: unknown) { return v !== null && v !== undefined && v !== '' ? `${v} m²` : '' }
function chu(v: unknown) { return v === null || v === undefined ? '' : String(v).trim() }
function dtGop(...cap: [unknown, unknown][]) { return cap.every(([a, b]) => a !== null && a !== undefined && a !== '' && a === b) }
function googleMaps(p: ThuocTinh) { return `https://www.google.com/maps?q=${p.tam_lat},${p.tam_lon}&t=k` }
// bấm dòng thông tin → chép giá trị (dòng trống không chép)
async function chep(v: unknown) {
  const t = chu(v)
  if (!t || t === '—') return
  try { await navigator.clipboard.writeText(t); thongBao(chuNN('tt.da_chep', { t }), 'success') }
  catch { thongBao(chuNN('tt.khong_chep'), 'error') }
}

const khoaThua = computed(() => (props.p ? `${props.cach ?? ''}|${props.p.to}|${props.p.ma_to_thua || `tam:${props.p.tam_lon},${props.p.tam_lat}`}` : ''))
// tự lưu (tu-luu-quy-chu.ts): phản hồi đến sau khi đã sang thửa khác bị bỏ; ô sửa trong lúc đang lưu được lưu tiếp, không bị đặt lại
const { the, loiThe, o, oDon, canhBao, loiLuu, dangLuu, nap, luu: luuQuyChuGoc, luuDon } = useTuLuuQuyChu(() => khoaThua.value, (ma, p) => emit('daLuu', ma, p),
  () => props.dich)

// mở thửa khác → về tab Thông tin, nạp giá trị lúc mở thẻ (key theo cả tâm cho thửa không số — L14)
watch(khoaThua, () => {
  tab.value = 'thong_tin'
  const p = props.p
  if (p && p.ma_to_thua && p.trang_thai !== 'TDP khác' && !props.chiXem) void nap(String(p.to), p.ma_to_thua, props.cach ?? '')
  else { the.value = null; loiThe.value = '' }
}, { immediate: true })

const dongCuoi = computed(() => {
  const t = the.value
  if (!t) return ''
  const g = t.ghi_nen
  return (g && (g.cho || g.dang) ? chuNN('tt.dang_ghi_phan_loai') : '') + chuNN('tt.tu_luu')
    + (t.sua_luc ? chuNN('tt.sua_lan_cuoi', { luc: t.sua_luc }) + (t.sua_boi ? ` · ${t.sua_boi}` : '') : chuNN('tt.chua_sua_ban_do'))
})
const noi = computed(() => (the.value ? chuNN('tt.noi_ghi', { sheet: nhanSheetNguon(the.value.sheet), phien: the.value.phien }) : ''))
// gợi ý "?" của ô: thửa ngoài danh sách phân loại chỉ ghi nhật ký quy chủ, không ghi file phân loại
const goiY = (cot: string) => (the.value?.ngoai_ds ? chuNN('tt.goi_y_nhat_ky') : chuNN('tt.goi_y_cot', { cot, noi: noi.value }))

// ---- tab Thông tin: Bước 1 + bảng bản vẽ (một cột / hai bộ cạnh nhau, ô khác nền vàng — V:1478–1505)
const buoc1 = computed(() => {
  const p = props.p
  if (!p || !p.sheet_nguon) return null
  return [[chuNN('tt.ma_to_thua'), p.ma_to_thua], [chuNN('tt.chu'), p.chu_gd1], [chuNN('tt.loai_dat'), [p.loai_dat_gd1, p.ten_loai_dat_gd1 ? nhanLoaiDat(String(p.loai_dat_gd1 || ''), String(p.ten_loai_dat_gd1)) : ''].filter(Boolean).join(' | ')],
    [chuNN('tt.dien_tich'), p.dien_tich_gd1 ? `${p.dien_tich_gd1} m²` : ''], [chuNN('tt.dia_chi'), p.dia_chi], [chuNN('tt.sheet'), nhanSheetNguon(p.sheet_nguon)],
    ...(p.tdp ? [[chuThon(capXaDangChon()), p.tdp + (p.trung_tdp ? chuNN('tt.co_ca_o', { tdp: p.trung_tdp }) : '')]] : [])] as [string, unknown][]
})
const banVe = computed(() => {
  const p = props.p
  if (!p || !props.bo) return null
  const d = props.coBoPhu ? p.doi_ung : null
  const gop = dtGop([p.dien_tich, p.dien_tich_tinh], ...(d ? [[d.dien_tich, d.dien_tich_tinh] as [unknown, unknown]] : []))
  const dtChinh: [string, unknown][] = gop ? [[chuNN('tt.dien_tich'), m2(p.dien_tich)]] : [[chuNN('tt.dien_tich_nhan'), m2(p.dien_tich)], [chuNN('tt.dien_tich_tinh'), m2(p.dien_tich_tinh)]]
  const dongChinh: [string, unknown][] = [[chuNN('tt.so_thua'), p.so_thua], [chuNN('tt.chu_ban_do'), p.chu_ban_do], [chuNN('tt.loai_dat'), p.loai_dat], ...dtChinh,
    [chuNN('tt.so_khac'), p.so_khac], [chuNN('tt.canh_bao'), nhanCanhBaoThua(p.canh_bao)], [chuNN('tt.xu_dong'), props.xuDong || '']]
  // 'Xứ đồng' ở cuối để bảng hai bộ vẫn ghép đúng vị trí: dòng này chỉ có ở cột bộ chính (bộ so sánh không tính xứ đồng), trống thì lọc bỏ
  const luon = (n: string) => n === chuNN('tt.chu_ban_do') || n === chuNN('tt.loai_dat')
  if (!props.coBoPhu || !props.bo.phu) {
    return { mot: true, tieuDe: chuNN('tt.ban_do_bo', { bo: props.bo.chinh.ten }), dong: dongChinh.filter(([n, v]) => chu(v) || luon(n)).map(([n, v]) => [n, chu(v)]) }
  }
  const phu = props.bo.phu
  let dongPhu: unknown[]
  let ghep: string, soKhac = -1, khongCo = false
  if (d) {
    const dtPhu = gop ? [m2(d.dien_tich)] : [m2(d.dien_tich), m2(d.dien_tich_tinh)]
    dongPhu = [d.so_thua, d.chu, d.ma_loai_dat, ...dtPhu, d.so_khac, nhanCanhBaoThua(d.canh_bao)]
    ghep = d.cach === 'so' ? chuNN('tt.cung_so_thua') : chuNN('tt.ghep_vi_tri', { so: chu(d.so_thua) || chuNN('tt.khong_so'), bo: phu.ten })
    soKhac = (d.khac || []).length
  } else {
    dongPhu = dongChinh.map(() => '')
    ghep = chuNN('tt.khong_co_o_bo', { bo: phu.ten })
    khongCo = true
  }
  const hang = dongChinh.map(([n, gc], i) => ({ n, a: chu(dongPhu[i]), b: chu(gc) })).filter(h => h.a || h.b || luon(h.n))
  return { mot: false, ghep, soKhac, khongCo, phu, chinh: props.bo.chinh, hang }
})

const phuRieng = computed(() => {
  const t = props.phuRieng
  if (!t) return null
  const gop = dtGop([t.dien_tich, t.dien_tich_tinh])
  return [[chuNN('tt.chu_ban_do'), chu(t.chu_ban_do)], [chuNN('tt.loai_dat'), chu(t.loai_dat)],
    ...(gop ? [[chuNN('tt.dien_tich'), m2(t.dien_tich)]] : [[chuNN('tt.dien_tich_nhan'), m2(t.dien_tich)], [chuNN('tt.dien_tich_tinh'), m2(t.dien_tich_tinh)]]),
    [chuNN('tt.dia_chi'), chu(t.dia_chi)], ...(t.canh_bao ? [[chuNN('tt.canh_bao'), nhanCanhBaoThua(t.canh_bao)]] : [])] as [string, string][]
})
const TAB = computed(() => [{ label: chuNN('tt.tab_thong_tin'), value: 'thong_tin', icon: bieuTuong('info') }, { label: chuNN('tt.tab_quy_chu'), value: 'quy_chu', icon: bieuTuong('edit') },
  { label: chuNN('tt.tab_tien_do'), value: 'tien_do', icon: bieuTuong('checklist') }])
const CHUA = '__chua__'   // USelect không nhận value rỗng
const LC_TRANG_THAI_DON = computed(() => TRANG_THAI_DON.map(v => ({ value: v || CHUA, label: v ? chuNN(KHOA_TRANG_THAI_DON[v]!) : chuNN('tt.chua_danh_dau') })))
const LC_IN_LAI = computed(() => IN_LAI.map(v => ({ value: v || CHUA, label: v ? chuNN(KHOA_IN_LAI[v]!) : chuNN('tt.chua_danh_dau') })))
async function doiDon(o: 'trang_thai' | 'in_lai', v: string) {
  const moi = v === CHUA ? '' : v
  if (oDon.value[o] === moi) return
  oDon.value = { ...oDon.value, [o]: moi }
  await luuDon()
  if (!loiLuu.value) void tuDongBoDrive()
}
const chipDon = computed(() => nhanTrangThaiDon(the.value?.don?.trang_thai || chu(props.p?.trang_thai_don)))
// Quy chủ lưu xong cũng đồng bộ sheet như Tiến độ đơn: Tên chủ DB đẩy sang cột Thông tin chủ sheet nguồn.
async function luu() {
  await luuQuyChuGoc()
  if (!loiLuu.value) void tuDongBoDrive()
}

// ---- nút "Mở Google Sheets" (tab Tiến độ đơn): hỏi máy chủ theo TDP của thửa đang chọn, UI không giữ Drive ID
const sheetDrive = ref<SheetDrive | null>(null)
watch(() => chu(props.p?.tdp), async (tdp) => {
  sheetDrive.value = null
  if (!tdp) return   // quyền xem vẫn nhận link /view (#1675); nút đồng bộ ẩn theo sua_duoc
  try {
    const kq = await props.dich.sheetDrive(tdp)
    if (chu(props.p?.tdp) === tdp) sheetDrive.value = kq
  } catch { /* không lấy được link thì ẩn nút, không chặn tab */ }
}, { immediate: true })

// ---- nút "Đẩy lên Drive" (D2): bấm → xem diff (che_do thu) → xác nhận mới ghi; lỗi/hết quyền hiện rõ trong hộp
const moDongBo = ref(false)
const dangDongBo = ref(false)
const diffDongBo = ref<KetQuaDongBo | null>(null)
const loiDongBo = ref('')
const kqDongBo = ref<KetQuaDongBo | null>(null)
async function moDayDrive() {
  const tdp = chu(props.p?.tdp)
  if (!tdp) return
  moDongBo.value = true
  dangDongBo.value = true
  loiDongBo.value = ''
  diffDongBo.value = null
  kqDongBo.value = null
  try {
    diffDongBo.value = await props.dich.dongBoSheet(tdp, 'thu')
  } catch (e) {
    loiDongBo.value = e instanceof LoiApi ? e.loi : chuNN('tt.loi_diff')
  } finally { dangDongBo.value = false }
}
async function xacNhanDayDrive() {
  const tdp = chu(props.p?.tdp)
  if (!tdp || !diffDongBo.value?.ma_ke_hoach) return
  dangDongBo.value = true
  loiDongBo.value = ''
  try {
    kqDongBo.value = await props.dich.dongBoSheet(tdp, 'ghi', diffDongBo.value.ma_ke_hoach)
    diffDongBo.value = null
    thongBao(nhanCauDayDrive(kqDongBo.value.cau) || chuNN('tt.da_day_drive'))
  } catch (e) {
    loiDongBo.value = e instanceof LoiApi ? e.loi : chuNN('tt.loi_day_drive')
  } finally { dangDongBo.value = false }
}

// ---- Đồng bộ Drive realtime hai chiều (17/12/2026): web lưu xong → tự kéo sửa trên sheet về + đẩy CSDL lên;
// mở tab Tiến độ đơn → kéo sửa trên sheet về (ghìm 60 giây/TDP để không tải file liên tục khi bấm qua thửa).
const dangTuDongBo = ref(false)
async function tuDongBoDrive(bao = true) {
  const tdp = chu(props.p?.tdp)
  if (!tdp || !sheetDrive.value?.url || !sheetDrive.value.sua_duoc || dangTuDongBo.value) return
  dangTuDongBo.value = true
  try {
    const kq = await props.dich.dongBoSheet(tdp, 'tu_dong')
    if (bao && (kq.da_keo?.length || kq.da_ghi || kq.xung_dot_keo?.length)) thongBao(nhanCauTheThua(kq.cau) || chuNN('tt.da_dong_bo'))
    if (kq.da_keo?.length && the.value && kq.da_keo.includes(the.value.ma) && props.p)
      void nap(String(props.p.to), props.p.ma_to_thua, props.cach ?? '')
    return kq
  } catch (e) {
    if (bao) thongBao(e instanceof LoiApi ? e.loi : chuNN('tt.loi_dong_bo'), 'error')
  } finally { dangTuDongBo.value = false }
}
watch(tab, (t) => {
  if (t !== 'tien_do') return
  const tdp = chu(props.p?.tdp)
  if (!tdp || !sheetDrive.value?.url || !sheetDrive.value.sua_duoc) return
  const khoa = `banin-tu-dong-bo-${tdp}`
  const lanTruoc = Number(sessionStorage.getItem(khoa) || 0)
  if (Date.now() - lanTruoc < CACH_TU_DONG_BO_DRIVE_MS) return
  sessionStorage.setItem(khoa, String(Date.now()))
  void tuDongBoDrive()
})

// ---- Thửa của chủ này: hiện tên chủ, tick từng thửa / chọn tất cả, đổi trạng thái đơn + In lại áp thật
interface DongChu { ma: string; to: string; thua: string; chu: string; trang_thai_don?: string; in_lai?: string }
const GIU = '__giu__'   // lựa chọn "giữ nguyên cột này" trong hộp đổi hàng loạt
const LC_DOI_TRANG_THAI = computed(() => [{ value: GIU, label: chuNN('tt.giu_trang_thai') }, ...LC_TRANG_THAI_DON.value])
const LC_DOI_IN_LAI = computed(() => [{ value: GIU, label: chuNN('tt.giu_in_lai') }, ...LC_IN_LAI.value])
const moHangLoat = ref(false)
const dangTimChu = ref(false)
const tenChu = ref('')
const dsChu = ref<DongChu[]>([])
const chonChu = ref<Set<string>>(new Set())
const moiTrangThai = ref(GIU)
const moiInLai = ref(GIU)
const tongChu = ref(0)
const loiHangLoat = ref('')
const kqHangLoat = ref<KetQuaHangLoat | null>(null)
const dangChuyen = ref(false)
const tatCaChon = computed(() => dsChu.value.length > 0 && chonChu.value.size === dsChu.value.length)
const apDuoc = computed(() => chonChu.value.size > 0 && (moiTrangThai.value !== GIU || moiInLai.value !== GIU))
function tichChu(ma: string, v: boolean) {
  const s = new Set(chonChu.value)
  if (v) s.add(ma); else s.delete(ma)
  chonChu.value = s
}
function tichTatCa(v: boolean) { chonChu.value = v ? new Set(dsChu.value.map(d => d.ma)) : new Set() }
async function moThuaCuaChu() {
  const chuTen = chu(the.value?.o.chu) || chu(props.p?.chu) || chu(props.p?.chu_gd1) || chu(props.p?.chu_ban_do)
  if (!chuTen) { thongBao(chuNN('tt.chua_co_ten_chu'), 'error'); return }
  tenChu.value = chuTen
  moHangLoat.value = true
  dangTimChu.value = true
  loiHangLoat.value = ''
  kqHangLoat.value = null
  dsChu.value = []
  chonChu.value = new Set()
  moiTrangThai.value = GIU
  moiInLai.value = GIU
  try {
    const kq = await props.dich.timChu(chuTen)
    dsChu.value = kq.ds.filter(d => chu(d.chu).toLowerCase() === chuTen.toLowerCase())
    tongChu.value = kq.tong
    chonChu.value = new Set(dsChu.value.map(d => d.ma))   // mặc định chọn tất cả, bỏ tick thửa không muốn đổi
  } catch (e) {
    loiHangLoat.value = e instanceof LoiApi ? e.loi : chuNN('tt.loi_tim_chu')
  } finally { dangTimChu.value = false }
}
async function chuyenHangLoat() {
  if (!apDuoc.value || dangChuyen.value) return
  dangChuyen.value = true
  loiHangLoat.value = ''
  const doi: { trang_thai?: string; in_lai?: string } = {}
  if (moiTrangThai.value !== GIU) doi.trang_thai = moiTrangThai.value === CHUA ? '' : moiTrangThai.value
  if (moiInLai.value !== GIU) doi.in_lai = moiInLai.value === CHUA ? '' : moiInLai.value
  try {
    kqHangLoat.value = await props.dich.chuyenHangLoat([...chonChu.value], doi)
    thongBao(nhanCauHangLoat(kqHangLoat.value.cau), kqHangLoat.value.bo_qua.length ? 'error' : 'success')
    const xong = new Set(kqHangLoat.value.da_chuyen)
    dsChu.value = dsChu.value.map(d => (xong.has(d.ma)
      ? { ...d, ...(doi.trang_thai !== undefined ? { trang_thai_don: doi.trang_thai } : {}),
          ...(doi.in_lai !== undefined ? { in_lai: doi.in_lai } : {}) }
      : d))
    if (the.value && xong.has(the.value.ma))
      oDon.value = { ...oDon.value, ...(doi.trang_thai !== undefined ? { trang_thai: doi.trang_thai } : {}),
        ...(doi.in_lai !== undefined ? { in_lai: doi.in_lai } : {}) }
    if (xong.size) void tuDongBoDrive()   // đổi trên web xong tự đẩy sang sheet Drive
  } catch (e) {
    loiHangLoat.value = e instanceof LoiApi ? e.loi : chuNN('tt.loi_doi_chon')
  } finally { dangChuyen.value = false }
}
</script>

<template>
  <div class="the-thua">
    <!-- thửa chỉ có ở bộ phụ -->
    <template v-if="phuRieng && props.phuRieng && bo?.phu">
      <div class="flex items-center justify-between gap-2">
        <h4 class="text-lg font-semibold">{{ chuNN('tt.to_thua', { to: props.phuRieng.to, so: props.phuRieng.so_thua !== '' ? props.phuRieng.so_thua : chuNN('tt.khong_so_ngoac') }) }}
          <span class="tt-chip" :style="{ background: bo.phu.mau, color: chuTrenMau(bo.phu.mau) }">{{ chuNN('tt.chi_co_o', { bo: bo.phu.ten }) }}</span></h4>
        <UTooltip :text="chuNN('tt.mo_google_maps')">
          <UButton :to="googleMaps(props.phuRieng)" target="_blank" :icon="bieuTuong('location_on')" color="neutral" variant="ghost" :aria-label="chuNN('tt.mo_google_maps')" />
        </UTooltip>
      </div>
      <p class="tt-phu">{{ chuNN('tt.khong_ghep', { bo: bo.chinh.ten }) }}</p>
      <div class="tt-khoi">{{ chuNN('tt.ban_do_bo', { bo: bo.phu.ten }) }}</div>
      <div v-for="[n, v] in phuRieng" :key="n" class="tt-dong" :class="{ 'tt-chep': chu(v) }" :title="chu(v) ? chuNN('tt.bam_chep') : undefined" @click="chep(v)"><span>{{ n }}</span><b>{{ v || '—' }}</b></div>
    </template>

    <!-- chưa chọn thửa -->
    <template v-else-if="!p">
      <div class="tt-trong"><UIcon :name="bieuTuong('touch_app')" class="bt" />{{ chuNN('tt.bam_xem') }}{{ chiXem ? '' : chuNN('tt.va_cap_nhat') }}.</div>
      <p v-if="coBoPhu && bo?.phu" class="tt-phu">{{ chuNN('tt.vien_phu', { bo: bo.phu.ten }) }}</p>
    </template>

    <!-- thửa bộ chính -->
    <template v-else>
      <div class="flex items-center justify-between gap-2">
        <h4 class="text-lg font-semibold">{{ chuNN('tt.to_thua', { to: p.to, so: p.so_thua !== '' ? p.so_thua : chuNN('tt.khong_so_ngoac') }) }}
          <span class="tt-chip" :style="{ background: p.mau, color: chuTrenMau(p.mau) }">{{ nhanTrangThaiThua(p.trang_thai) }}</span>
          <span v-if="chipDon" class="tt-chip tt-chip-don">{{ chuNN('tt.don_chip', { trang_thai: chipDon }) }}</span></h4>
        <UTooltip :text="chuNN('tt.mo_google_maps')">
          <UButton :to="googleMaps(p)" target="_blank" :icon="bieuTuong('location_on')" color="neutral" variant="ghost" :aria-label="chuNN('tt.mo_google_maps')" />
        </UTooltip>
      </div>
      <UTabs v-if="!chiXem" v-model="tab" :items="TAB" :content="false" size="sm" variant="link" class="mt-1" />

      <div v-if="tab === 'thong_tin'" class="pt-1">
        <UAlert v-if="p.ly_do_ra_soat" color="warning" variant="subtle" :description="nhanLyDoRaSoat(p.ly_do_ra_soat)" class="mb-2" />
        <div class="tt-khoi">{{ chuNN('tt.buoc_1') }}</div>
        <template v-if="buoc1">
          <div v-for="[n, v] in buoc1" :key="n" class="tt-dong" :class="{ 'tt-chep': chu(v) }" :title="chu(v) ? chuNN('tt.bam_chep') : undefined" @click="chep(v)"><span>{{ n }}</span><b>{{ chu(v) || '—' }}</b></div>
        </template>
        <div v-else class="tt-dong"><span>{{ chuNN('tt.khong_trong_ds') }}</span><b /></div>
        <template v-if="banVe">
          <template v-if="banVe.mot">
            <div class="tt-khoi">{{ banVe.tieuDe }}</div>
            <div v-for="[n, v] in banVe.dong" :key="String(n)" class="tt-dong" :class="{ 'tt-chep': chu(v) }" :title="chu(v) ? chuNN('tt.bam_chep') : undefined" @click="chep(v)"><span>{{ n }}</span><b>{{ v || '—' }}</b></div>
          </template>
          <template v-else>
            <div class="tt-khoi">{{ chuNN('tt.ban_do_bo', { bo: '' }) }}<b v-if="banVe.khongCo" class="kc">{{ banVe.ghep }}</b><template v-else>{{ banVe.ghep }}
              <b v-if="(banVe.soKhac ?? 0) > 0" class="sk">{{ chuNN('tt.khac_so', { so: banVe.soKhac ?? 0 }) }}</b><template v-else>{{ chuNN('tt.giong_nhau') }}</template></template></div>
            <table class="tt-2c">
              <tr><th /><th :style="{ color: banVe.phu!.mau }">{{ banVe.phu!.ten }}</th><th>{{ banVe.chinh!.ten }}</th></tr>
              <tr v-for="h in banVe.hang" :key="h.n">
                <td>{{ h.n }}</td><td :class="{ khac: h.a !== h.b, 'tt-chep': h.a }" :title="h.a ? chuNN('tt.bam_chep') : undefined" @click="chep(h.a)">{{ h.a || '—' }}</td><td :class="{ khac: h.a !== h.b, 'tt-chep': h.b }" :title="h.b ? chuNN('tt.bam_chep') : undefined" @click="chep(h.b)">{{ h.b || '—' }}</td>
              </tr>
            </table>
            <div class="tt-phu">{{ chuNN('tt.chu_ban_ve') }}</div>
          </template>
        </template>
        <!-- quyền xem không có tab Tiến độ: link sheet /view hiện ngay tab Thông tin (#1675) -->
        <UButton v-if="chiXem && sheetDrive?.url" :icon="bieuTuong('open_in_new')" color="neutral" variant="outline" block
                 class="mt-2" :to="sheetDrive.url" target="_blank">{{ chuNN('tt.mo_sheets') }}{{ sheetDrive.ten_file ? ` · ${sheetDrive.ten_file}` : '' }}</UButton>
        <p v-else-if="chiXem && sheetDrive" class="tt-phu">{{ chuNN('tt.chua_co_sheet', { tdp: sheetDrive.tdp }) }}</p>
      </div>

      <div v-else-if="tab === 'quy_chu'" class="flex flex-col gap-2 pt-2">
        <UAlert v-if="!p.ma_to_thua" color="neutral" variant="subtle" :icon="bieuTuong('info')"
                :description="chuNN('tt.khong_so_khoa')" />
        <UAlert v-else-if="p.trang_thai === 'TDP khác'" color="neutral" variant="subtle" :icon="bieuTuong('info')"
                :description="chuNN('tt.tdp_khac', { cap: chuThonNho(capXaDangChon()), tdp: p.tdp })" />
        <UAlert v-else-if="loiThe" color="error" variant="subtle" :description="loiThe" />
        <template v-else-if="the">
          <UAlert v-if="the.ngoai_ds" color="neutral" variant="subtle" :icon="bieuTuong('info')"
                  :description="chuNN('tt.ngoai_ds')" />
          <UAlert v-else-if="!the.chu_b1" color="warning" variant="subtle" :description="chuNN('tt.buoc1_chua_chu')" />
          <p v-else class="tt-phu">{{ chuNN('tt.buoc1_da_chu') }} <b>{{ the.chu_b1 }}</b> (sheet {{ nhanSheetNguon(the.sheet) }}) {{ chuNN('tt.chi_sua_khac') }}</p>
          <UAlert v-for="(c, i) in canhBao" :key="i" color="warning" variant="subtle" :description="c" />
          <UAlert v-if="the.ghi_nen?.loi" color="warning" variant="subtle" :description="the.ghi_nen.loi" />
          <UFormField :label="chuNN('tt.chu_xac_minh')">
            <template v-if="the.che_do === 'may'" #hint>
              <UTooltip :text="goiY(chuNN('tt.cot_ten_chu'))"><span class="tt-hoi">?</span></UTooltip>
            </template>
            <UInput v-model="o.chu" :placeholder="chuNN('tt.go_ten_chu')" class="w-full" :loading="dangLuu" @change="luu" />
          </UFormField>
          <UFormField :label="chuNN('tt.ghi_chu')">
            <template v-if="the.che_do === 'may'" #hint>
              <UTooltip :text="goiY(chuNN('tt.cot_ghi_chu'))"><span class="tt-hoi">?</span></UTooltip>
            </template>
            <UTextarea v-model="o.ghi_chu" :rows="DONG_GHI_CHU" class="w-full" @change="luu" />
          </UFormField>
          <UAlert v-if="loiLuu" color="error" variant="subtle" :description="loiLuu" />
          <div class="flex items-center gap-1">
            <p class="tt-phu min-w-0 flex-1">{{ dongCuoi }}</p>
            <UTooltip v-if="coLichSu" :text="chuNN('tt.lich_su_quy_chu')">
              <UButton :icon="bieuTuong('lich_su')" color="neutral" variant="ghost" size="xs" :aria-label="chuNN('tt.lich_su_quy_chu')"
                       @click="emit('lichSu', the.ma)" />
            </UTooltip>
          </div>
        </template>
      </div>
      <div v-else class="flex flex-col gap-2 pt-2">
        <UAlert v-if="!p.ma_to_thua" color="neutral" variant="subtle" :icon="bieuTuong('info')"
                :description="chuNN('tt.khong_so_khoa')" />
        <UAlert v-else-if="p.trang_thai === 'TDP khác'" color="neutral" variant="subtle" :icon="bieuTuong('info')"
                :description="chuNN('tt.tdp_khac', { cap: chuThonNho(capXaDangChon()), tdp: p.tdp })" />
        <UAlert v-else-if="loiThe" color="error" variant="subtle" :description="loiThe" />
        <template v-else-if="the">
          <UAlert v-for="(c, i) in canhBao" :key="i" color="warning" variant="subtle" :description="c" />
          <UFormField :label="chuNN('tt.trang_thai_don')">
            <USelect :model-value="oDon.trang_thai || CHUA" :items="LC_TRANG_THAI_DON" class="w-full" :loading="dangLuu" @update:model-value="(v: unknown) => doiDon('trang_thai', String(v))" />
          </UFormField>
          <UFormField :label="chuNN('tt.in_lai')">
            <USelect :model-value="oDon.in_lai || CHUA" :items="LC_IN_LAI" class="w-full" :loading="dangLuu" @update:model-value="(v: unknown) => doiDon('in_lai', String(v))" />
          </UFormField>
          <UFormField :label="chuNN('tt.ghi_chu_don')">
            <UTextarea v-model="oDon.ghi_chu_don" :rows="DONG_GHI_CHU" class="w-full" :placeholder="chuNN('tt.ghi_chu_don_goi_y')"
                       @change="luuDon" />
          </UFormField>
          <UAlert v-if="loiLuu" color="error" variant="subtle" :description="loiLuu" />
          <div class="flex items-center gap-1">
            <p class="tt-phu min-w-0 flex-1">{{ dongCuoi }}</p>
            <UTooltip v-if="coLichSu" :text="chuNN('tt.lich_su_thua')">
              <UButton :icon="bieuTuong('lich_su')" color="neutral" variant="ghost" size="xs" :aria-label="chuNN('tt.lich_su_thua')"
                       @click="emit('lichSu', the.ma)" />
            </UTooltip>
          </div>
          <UButton v-if="sheetDrive?.url" :icon="bieuTuong('open_in_new')" color="neutral" variant="outline" block
                   :to="sheetDrive.url" target="_blank">{{ chuNN('tt.mo_sheets') }}{{ sheetDrive.ten_file ? ` · ${sheetDrive.ten_file}` : '' }}</UButton>
          <p v-else-if="sheetDrive" class="tt-phu">{{ chuNN('tt.chua_co_sheet', { tdp: sheetDrive.tdp }) }}</p>
          <UButton v-if="sheetDrive?.url && sheetDrive.sua_duoc" :icon="bieuTuong('upload')" color="neutral" variant="outline" block
                   :loading="dangTuDongBo" @click="moDayDrive">{{ chuNN('tt.day_len_drive') }}</UButton>
          <p v-if="sheetDrive?.url && sheetDrive.sua_duoc" class="tt-phu">{{ chuNN('tt.dong_bo_hai_chieu') }}</p>
          <UButton :icon="bieuTuong('group')" color="neutral" variant="outline" block @click="moThuaCuaChu">{{ chuNN('tt.thua_cua_chu') }}</UButton>
        </template>
      </div>

      <UModal v-model:open="moHangLoat" :title="chuNN('tt.thua_cua', { ten: tenChu })" :dismissible="!dangChuyen"
              :description="chuNN('tt.hang_loat_mo_ta')">
        <template #body>
          <div class="flex flex-col gap-2">
            <p v-if="dangTimChu" class="tt-phu">{{ chuNN('tt.dang_tim_thua', { ten: tenChu }) }}</p>
            <UAlert v-if="loiHangLoat" color="error" variant="subtle" :description="loiHangLoat" />
            <template v-if="!dangTimChu && dsChu.length">
              <p class="text-sm">{{ chuNN('tt.chu') }} <b>{{ tenChu }}</b> {{ chuNN('tt.chu_co_thua') }} <b>{{ dsChu.length }}</b> {{ chuNN('tt.thua_dang_chon') }} <b>{{ chonChu.size }}</b> {{ chuNN('tt.thua_cham') }}</p>
              <p v-if="tongChu > dsChu.length" class="tt-phu">{{ chuNN('tt.gioi_han_tim', { tong: tongChu }) }}</p>
              <div class="grid grid-cols-2 gap-2">
                <UFormField :label="chuNN('tt.trang_thai_moi')">
                  <USelect v-model="moiTrangThai" :items="LC_DOI_TRANG_THAI" class="w-full" />
                </UFormField>
                <UFormField :label="chuNN('tt.in_lai_moi')">
                  <USelect v-model="moiInLai" :items="LC_DOI_IN_LAI" class="w-full" />
                </UFormField>
              </div>
              <UCheckbox :model-value="tatCaChon" :label="chuNN('tt.chon_tat_ca')" @update:model-value="(v: unknown) => tichTatCa(v === true)" />
              <div class="tt-hang-loat">
                <div v-for="d in dsChu" :key="d.ma" class="tt-dong tt-dong-chon">
                  <UCheckbox :model-value="chonChu.has(d.ma)" :aria-label="chuNN('tt.chon_thua', { ma: d.ma })"
                             @update:model-value="(v: unknown) => tichChu(d.ma, v === true)" />
                  <span class="flex-1">{{ d.ma }}</span><b>{{ d.trang_thai_don ? nhanTrangThaiDon(d.trang_thai_don) : chuNN('tt.chua_danh_dau_ngan') }}{{ d.in_lai ? ' · ' + nhanInLai(d.in_lai) : '' }}</b>
                </div>
              </div>
            </template>
            <p v-else-if="!dangTimChu && !loiHangLoat" class="tt-phu">{{ chuNN('tt.khong_thay_thua', { ten: tenChu }) }}</p>
            <UAlert v-if="kqHangLoat" :color="kqHangLoat.bo_qua.length ? 'warning' : 'success'" variant="subtle"
                    :description="nhanCauHangLoat(kqHangLoat.cau) + (kqHangLoat.bo_qua.length
                      ? ' — ' + kqHangLoat.bo_qua.map(b => `${b.ma}: ${nhanLyDoHangLoat(b.ly_do)}`).join('; ') : '')" />
          </div>
        </template>
        <template #footer>
          <div class="flex w-full justify-end gap-2">
            <UButton color="neutral" variant="ghost" :disabled="dangChuyen" @click="moHangLoat = false">{{ chuNN('tt.dong') }}</UButton>
            <UButton :loading="dangChuyen" :disabled="!apDuoc" @click="chuyenHangLoat">
              {{ chuNN('tt.ap_dung', { so: chonChu.size }) }}
            </UButton>
          </div>
        </template>
      </UModal>

      <UModal v-model:open="moDongBo" :title="chuNN('tt.day_trang_thai_drive')" :dismissible="!dangDongBo"
              :description="chuNN('tt.day_drive_mo_ta')">
        <template #body>
          <div class="flex flex-col gap-2">
            <p v-if="dangDongBo && !diffDongBo && !kqDongBo" class="tt-phu">{{ chuNN('tt.dang_doc_sheet') }}</p>
            <UAlert v-if="loiDongBo" color="error" variant="subtle" :description="loiDongBo" />
            <template v-if="diffDongBo">
              <p class="text-sm">{{ chuNN('tt.se_ghi') }} <b>{{ diffDongBo.se_ghi }}</b> {{ chuNN('tt.o') }}<span v-if="diffDongBo.xung_dot">{{ chuNN('tt.o_de', { so: diffDongBo.xung_dot }) }}</span>;
                {{ diffDongBo.giong_nhau }} {{ chuNN('tt.o_khop') }} {{ diffDongBo.bo_qua }} {{ chuNN('tt.muc_cham') }}</p>
              <div v-if="diffDongBo.chi_tiet_ghi.length" class="tt-hang-loat">
                <div v-for="(x, i) in diffDongBo.chi_tiet_ghi" :key="i" class="tt-dong">
                  <span>{{ x.ma }} · {{ nhanCotDiff(x.cot) }}</span><b>{{ nhanGiaTriDiff(x.cot, x.tren_sheet) || chuNN('tt.trong') }} → {{ nhanGiaTriDiff(x.cot, x.phia_csdl) || chuNN('tt.trong') }}</b>
                </div>
              </div>
              <p v-if="diffDongBo.se_ghi > diffDongBo.chi_tiet_ghi.length" class="tt-phu">
                {{ chuNN('tt.con_o', { so: diffDongBo.se_ghi - diffDongBo.chi_tiet_ghi.length }) }}</p>
              <UAlert v-for="(x, i) in diffDongBo.chi_tiet_bo_qua" :key="'b' + i" color="warning" variant="subtle"
                      :description="`${x.ma}: ${nhanLyDoDiff(x.ly_do)}`" />
            </template>
            <UAlert v-if="kqDongBo" color="success" variant="subtle" :description="nhanCauDayDrive(kqDongBo.cau) || chuNN('tt.da_day_drive')" />
          </div>
        </template>
        <template #footer>
          <div class="flex w-full justify-end gap-2">
            <UButton color="neutral" variant="ghost" :disabled="dangDongBo" @click="moDongBo = false">{{ chuNN('tt.dong') }}</UButton>
            <UButton v-if="diffDongBo" :loading="dangDongBo" :disabled="!diffDongBo.se_ghi" @click="xacNhanDayDrive">
              {{ chuNN('tt.ghi_o_drive', { so: diffDongBo.se_ghi }) }}
            </UButton>
          </div>
        </template>
      </UModal>
    </template>
  </div>
</template>

<style scoped>
.tt-chip-don { background: var(--gtdd-nen-chip-don); }
.tt-hang-loat { max-height: var(--gtdd-hang-loat-cao-toi-da); overflow-y: auto; }
.tt-dong-chon { align-items: center; }
.tt-chip { display: inline-block; padding: var(--gtdd-khoang-2) var(--gtdd-khoang-10); border-radius: var(--gtdd-bo-goc-vien); color: var(--gtdd-chu-tren-mau); font-size: var(--gtdd-co-chu-12); font-weight: var(--gtdd-dam-500); vertical-align: middle; }
.tt-dong { display: flex; justify-content: space-between; gap: var(--gtdd-khoang-10); padding: var(--gtdd-khoang-5) var(--gtdd-khoang-0); border-bottom: var(--gtdd-khoang-1) solid var(--gtdd-vien-nhat); font-size: var(--gtdd-co-chu-13); }
.tt-dong:last-child { border-bottom: none; }
.tt-dong span { color: var(--gtdd-chu-phu); flex: var(--gtdd-khong-gian); }
.tt-chep { cursor: pointer; }
.tt-chep:hover { background: var(--ui-bg-muted, var(--gtdd-nen-phu)); }
.tt-dong b { font-weight: var(--gtdd-dam-500); color: var(--gtdd-chu); text-align: right; word-break: break-word; }
.tt-khoi { font-size: var(--gtdd-co-chu-12); font-weight: var(--gtdd-dam-600); color: var(--gtdd-chu-phu); text-transform: uppercase; letter-spacing: var(--gtdd-khoang-0-06-em); margin: var(--gtdd-khoang-14) var(--gtdd-khoang-0) var(--gtdd-khoang-4); }
.tt-khoi .kc { color: var(--gtdd-do-loi); }
.tt-khoi .sk { color: var(--gtdd-chu-canh-vang); }
.tt-2c { width: var(--gtdd-khoang-100-phan-tram); border-collapse: collapse; font-size: var(--gtdd-co-chu-13); }
.tt-2c th { text-align: right; font-weight: var(--gtdd-dam-600); padding: var(--gtdd-khoang-5) var(--gtdd-khoang-4); border-bottom: var(--gtdd-khoang-1) solid var(--gtdd-vien); }
.tt-2c td { padding: var(--gtdd-khoang-5) var(--gtdd-khoang-4); border-bottom: var(--gtdd-khoang-1) solid var(--gtdd-vien-nhat); text-align: right; word-break: break-word; }
.tt-2c td:first-child { color: var(--gtdd-chu-phu); text-align: left; }
.tt-2c td.khac { background: var(--gtdd-nen-khac); font-weight: var(--gtdd-dam-600); }
.tt-trong { text-align: center; color: var(--gtdd-chu-phu); font-size: var(--gtdd-co-chu-14); padding: var(--gtdd-khoang-22) var(--gtdd-khoang-8); }
.tt-trong .bt { display: block; margin: var(--gtdd-khoang-0) auto var(--gtdd-khoang-8); width: var(--gtdd-khoang-34); height: var(--gtdd-khoang-34); color: var(--ui-text-dimmed); }
.tt-phu { font-size: var(--gtdd-co-chu-12); color: var(--gtdd-chu-phu); margin-top: var(--gtdd-khoang-4); }
.tt-hoi { display: inline-flex; width: var(--gtdd-khoang-16); height: var(--gtdd-khoang-16); border-radius: var(--gtdd-bo-goc-tron); border: var(--gtdd-khoang-1) solid var(--gtdd-vien-nhan); color: var(--gtdd-chu-phu); font-size: var(--gtdd-co-chu-12);
  align-items: center; justify-content: center; cursor: help; }
</style>
