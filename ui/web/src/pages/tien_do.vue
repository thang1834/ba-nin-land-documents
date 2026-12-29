<script setup lang="ts">
// Trang Tiến độ — máy chủ trung tâm: trung_tam/routers/tien_do.py qua components/tien_do/nguon.ts (số liệu, chuỗi, phần trăm, màu biểu
// đồ đều tính sẵn ở đó). Thứ tự tải: địa bàn
// đang chọn trước (ô số, thanh, tab Quy chủ, tab Hồ sơ OCR), bảng Mọi địa bàn sau (địa bàn lớn không chặn cả trang — 07 mục 6), rồi
// chụp mốc hôm nay một lần mỗi phiên trình duyệt (07 A.5). Tab Theo thời gian chỉ tải khi mở / đổi kỳ. Tab Báo cáo ngày (trang riêng
// đến 11/11/2026 — components/tien_do/BaoCaoNgay.vue) chỉ dựng khi mở lần đầu (file báo cáo tự tạo lúc đó), rồi giữ nguyên khi đổi tab;
// url ?tab=bao_cao_ngay mở thẳng tab này (url cũ /bao_cao_ngay chuyển về đây — main.ts); tab đang xem luôn ghi vào ?tab= nên F5 /
// mở lại giữ tab (components/tien_do/tab.ts — 12/11/2026). ↻ Đọc lại: đọc lại cả hai khối, không chụp lại mốc (07 D.72; máy chủ trung
// tâm tính từ CSDL mỗi lần, không nhớ đệm). Mốc chụp và file báo cáo ngày nằm trên máy chủ; tab Quy chủ chưa có Bước 1 có nút "Mở Chạy
// bước Excel" (18/11/2026). Lượt ba: trang nghe luồng sự kiện của địa bàn đang xem (nguon.ts: tuNapLai, từ
// su_kien_id của lần đọc địa bàn) — việc máy thợ xong, báo cáo, bàn giao, Bước 1, quy chủ… thì nạp lại ngầm (napLaiNgam: không khung
// chờ, không chụp mốc), gom sự kiện dồn dập; rời trang / đổi địa bàn thì thôi nghe.
// Thành phần Nuxt UI: USkeleton (KhungCho) lúc nạp lần đầu và lúc tính tab Theo thời gian, UBadge ở dòng phụ của ô số, UProgressGroup
// "Rà soát cả địa bàn" (đã kiểm / loại bỏ / chưa kiểm cộng từ bảng theo thôn), UEmpty cho
// phần chưa có dữ liệu.
// 28/11/2026 (CN-4): quản trị viên có nút Đẩy dữ liệu từ máy quản trị cạnh ↻ (components/tien_do/DayDuLieu.vue).
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { cauKhaiDiaBan, trangThai } from '../api/trang-thai'
import { capXaDangChon, web } from '../api/web'
import BangChiDoc from '../components/chung/BangChiDoc.vue'
import type { Cot } from '../components/chung/bang'
import { capXaChung, chuThon, chuThonNho } from '../components/chung/cap-don-vi'
import BieuDo from '../components/chung/BieuDo.vue'
import type { DuLieuBieuDo } from '../components/chung/bieu-do'
import HopThongBao from '../components/chung/HopThongBao.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import BangTinh from '../components/tien_do/BangTinh.vue'
import BaoCaoNgay from '../components/tien_do/BaoCaoNgay.vue'
import DayDuLieu from '../components/tien_do/DayDuLieu.vue'
import { boDanhDau, canChupMoc } from '../components/tien_do/moc'
import { dangToi } from '../sang-toi'
import { MAU_CHUA_KIEM_SANG, MAU_CHUA_KIEM_TOI, MAU_CHUOI_DEN, MAU_LOAI_BO_TIEN_DO } from '../mau-du-lieu'
import { chu } from '../ngon-ngu'
import { DONG_CHO_5 } from '../gioi-han'
import { idDiaBan, tienDo, tuNapLai } from '../components/tien_do/nguon'
import { nhanBieuDoTienDo, nhanCanhBaoBanGiao, nhanCauMotMoc, nhanCauTienDo, nhanChuThanh, nhanChuThichKy, nhanChuThichThanh, nhanCotKy, nhanDongDiaBan, nhanDongPhanLoai, nhanDongTheoTo, nhanDongThon, nhanDonVi, nhanGoiYOSo, nhanLoiTienDo, nhanOSo, nhanPhuOSo, nhanSuKien, nhanTrucSo } from '../components/tien_do/nhan-tien-do'
import { tabTuUrl } from '../components/tien_do/tab'

interface OSo { nhan: string; gia_tri: string; phu: string; mau_phu: '' | 'do' | 'xam'; goi_y: string }
interface Thanh { chu: string; ty_le: number; chu_thich: string }
interface DiaBan {
  dia_ban: string; ten: string; co_du_lieu: boolean; cau?: string
  o_so?: OSo[]; thanh?: (Thanh | null)[]
  phan_loai?: { bang: Record<string, unknown>[]; bieu_do: DuLieuBieuDo } | null
  theo_to?: { chua_gan_to: boolean; co_thon_cu?: boolean; bang: Record<string, unknown>[]; bieu_do: DuLieuBieuDo } | null
  thon?: { bang: Record<string, unknown>[]; bieu_do_ocr: DuLieuBieuDo | null; bieu_do_ra_soat: DuLieuBieuDo | null
    viec: { thon: string; cau: string }[]; chua_ho_so: string[] } | null
  phien?: Record<string, unknown>[]; bao_cao_gom?: { file: string; luc: string }[]
  canh_bao_ban_giao?: string                  // sổ bàn giao hỏng (14/11/2026)
  su_kien_id?: number                         // bản web: con trỏ luồng sự kiện lúc đọc (tự nạp lại)
}
interface TongQuan { dong: Record<string, unknown>[]; loi: { dia_ban: string; cau: string }[] }
interface SuKien { loai: string; nhan: string; don_vi: string; cong_don_cuoi: number; cot: DuLieuBieuDo
  cong_don: { truc_so: string; thu_tu: string[]; dong: { ky: string; so: number }[] } }
interface TheoThoiGian {
  ky: string; su_kien: SuKien[]; so_moc: number; cau_mot_moc: string; chu_thich_ky: string
  duong: { chi_so: string[]; mau: string[]; dong: { ngay: string; chi_so: string; so: number }[] } | null
  cot_ky: Cot[]; bang_ky: Record<string, unknown>[]; loi_moc: string
}

const daNap = ref(false)                           // lượt nạp đầu đã về (trước đó: khung chờ)
const db = ref<DiaBan | null>(null)
const loiDb = ref('')
const tq = ref<TongQuan | null>(null)
const thon = computed(() => chuThon(capXaDangChon()))          // 'Thôn' / 'TDP' theo cấp địa bàn đang chọn (27/11/2026)
const thonNho = computed(() => chuThonNho(capXaDangChon()))
const TABS = computed(() => [
  { label: chu('td.tab_quy_chu'), value: 'quy_chu', slot: 'quy_chu' as const },
  { label: chu('td.tab_to'), value: 'to_ban_do', slot: 'to_ban_do' as const },
  { label: chu('td.tab_ocr', { thon: thonNho.value }), value: 'ocr', slot: 'ocr' as const },
  { label: chu('td.tab_thoi_gian'), value: 'thoi_gian', slot: 'thoi_gian' as const },
  { label: chu('td.tab_bao_cao_ngay'), value: 'bao_cao_ngay', slot: 'bao_cao_ngay' as const },
])
// 12/11/2026: tab đang xem nằm ở ?tab= của địa chỉ — đọc đủ mọi tab lúc mở trang (giá trị lạ → tab đầu), đổi tab thì ghi lại bằng
// router.replace (không thêm mục lịch sử); địa chỉ đổi khi vẫn ở trang (bấm mục Tiến độ ở thanh bên, liên kết ?tab=…) thì tab theo
// địa chỉ. So route.path: lúc rời trang địa chỉ đã là của trang khác, không ghi ?tab= sang đó.
const DS_TAB = TABS.value.map(t => t.value)
const route = useRoute()
const router = useRouter()
const duongTrang = route.path
const tab = ref(tabTuUrl(route.query.tab, DS_TAB))
watch(tab, t => { if (route.path === duongTrang && route.query.tab !== t) void router.replace({ query: { ...route.query, tab: t } }) })
watch(() => route.query.tab, q => { if (route.path === duongTrang) tab.value = tabTuUrl(q, DS_TAB) })
// 29/11/2026 (UX-6, màn hẹp): dưới 1024 px hàng tab cuộn ngang trong khung, tên tab giữ đủ chữ (trước bị cắt "Qu…"); vạch tab đang mở
// nằm trong khung cuộn; màn cảm ứng tab cao 40 px
const UI_TAB = { list: 'max-lg:overflow-x-auto max-lg:overflow-y-hidden', trigger: 'max-lg:shrink-0 pointer-coarse:min-h-10',
  indicator: 'max-lg:bottom-0' }
const daMoBaoCao = ref(tab.value === 'bao_cao_ngay')     // tab Báo cáo ngày đã mở lần nào chưa (chưa mở: không gọi máy chủ, không tạo file)
const ky =ref<'tuan' | 'thang'>('tuan')
const tg = ref<TheoThoiGian | null>(null)
const loiTg = ref('')

async function napDiaBan() {
  try {
    db.value = await tienDo.diaBan<DiaBan>()
    loiDb.value = ''
    batTuNap(db.value.su_kien_id)
  } catch (e) {
    db.value = null
    // khớp câu gốc tiếng Việt (loiGoc): e.loi đã dịch chung theo mã ở English (#1046 đợt 140)
    loiDb.value = e instanceof LoiApi ? (nhanLoiTienDo(e.loiGoc) === e.loiGoc ? e.loi : nhanLoiTienDo(e.loiGoc)) : ''
  }
  daNap.value = true
}

async function napTongQuan() {
  try {
    tq.value = await tienDo.tongQuan<TongQuan>()
  } catch {                                        // bảng Mọi địa bàn là phần phụ: lỗi thì ẩn bảng — lỗi mạng đã hiện ở loiDb (napDiaBan)
    tq.value = null
  }
}

let lanTg = 0
async function napTheoThoiGian() {
  if (!db.value?.co_du_lieu) return
  const so = ++lanTg                               // bấm Tuần → Tháng nhanh: bỏ phản hồi của lượt cũ về muộn
  try {
    const d = await tienDo.theoThoiGian<TheoThoiGian>(ky.value)
    if (so !== lanTg) return
    tg.value = d
    loiTg.value = ''
  } catch (e) {
    if (so !== lanTg) return
    tg.value = null
    loiTg.value = e instanceof LoiApi ? (nhanLoiTienDo(e.loiGoc) === e.loiGoc ? e.loi : nhanLoiTienDo(e.loiGoc)) : ''
  }
}

async function chupMoc() {
  if (!canChupMoc()) return
  try {
    await tienDo.chupMoc()
  } catch {
    boDanhDau()                                    // lỗi ghi / mạng: lần mở sau thử lại; trang vẫn hiện số
  }
}

async function napLai(laDocLai = false) {
  await napDiaBan()
  await napTongQuan()
  if (!laDocLai) await chupMoc()
  tg.value = null
  if (tab.value === 'thoi_gian') await napTheoThoiGian()
}
watch(() => trangThai.lanDoiNguCanh, () => { void napLai() }, { immediate: true })

// ---- lượt ba (17/11/2026): nghe luồng sự kiện của địa bàn đang xem; nạp lại ngầm khi số có thể đã đổi
let tuNapCua: number | null = null                 // id địa bàn đang nghe
let dungTuNap: (() => void) | null = null
function thoiTuNap() {
  dungTuNap?.()
  dungTuNap = null
  tuNapCua = null
}
/** Sau mỗi lần đọc địa bàn thành công: đang nghe đúng địa bàn đó thì thôi; đổi địa bàn → nghe lại từ su_kien_id của lần đọc này. */
function batTuNap(suKienId: number | undefined) {
  if (typeof suKienId !== 'number') return
  let id: number
  try { id = idDiaBan() } catch { return }         // địa bàn đang chọn không có trên máy chủ: không có gì để nghe
  if (tuNapCua === id) return
  thoiTuNap()
  tuNapCua = id
  dungTuNap = tuNapLai(suKienId, id, napLaiNgam)
}
/** Nạp lại không khung chờ, không chụp mốc: ô số + các tab, bảng Mọi địa bàn, tab Theo thời gian khi đang mở. */
async function napLaiNgam() {
  await napDiaBan()
  await napTongQuan()
  if (tab.value === 'thoi_gian') await napTheoThoiGian()
}
onBeforeUnmount(thoiTuNap)
watch([tab, ky], () => { if (tab.value === 'thoi_gian') void napTheoThoiGian() })
watch(tab, () => { if (tab.value === 'bao_cao_ngay') daMoBaoCao.value = true })

const docLai = useHanhDong(() => napLai(true))

const COT_DIA_BAN = computed<Cot[]>(() => [
  { khoa: 'ten', nhan: chu('td.cot_dia_ban') }, { khoa: 'thua_buoc1', nhan: chu('td.cot_thua_buoc1') },
  { khoa: 'ho_so', nhan: chu('td.cot_ho_so_quet'), so: true },
  { khoa: 'da_ocr', nhan: chu('td.cot_da_ocr'), so: true }, { khoa: 'dong_da_kiem', nhan: chu('td.cot_dong_da_kiem') },
  { khoa: 'thon_co_bao_cao', nhan: chu('td.cot_thon_co_bao_cao', { thon: chuThon(capXaChung(web.dsDiaBan.map(d => d.cap_xa))) }) },
  { khoa: 'da_thu_gcn', nhan: chu('td.cot_da_thu_gcn_so') },
  { khoa: 'ngoai_phan_loai', nhan: chu('td.cot_ngoai_phan_loai') }, { khoa: 'cap_nhat', nhan: chu('td.cot_cap_nhat') },
])
const COT_PHAN_LOAI = computed<Cot[]>(() => [
  { khoa: 'nhom', nhan: chu('td.cot_nhom') }, { khoa: 'so_thua', nhan: chu('td.cot_thua'), so: true },
  { khoa: 'co_chu', nhan: chu('td.cot_co_chu'), so: true },
  { khoa: 'can_quy_chu', nhan: chu('td.cot_can_quy_chu'), so: true }, { khoa: 'da_quy_chu', nhan: chu('td.cot_da_quy_chu'), so: true },
  { khoa: 'chua_quy_chu', nhan: chu('td.cot_chua_quy_chu'), so: true },
])
const COT_THEO_TO = computed<Cot[]>(() => [
  { khoa: 'thon', nhan: thon.value }, { khoa: 'so_thua', nhan: chu('td.cot_thua'), so: true },
  { khoa: 'con_quy_chu', nhan: chu('td.cot_chua_quy_chu'), so: true },
  { khoa: 'da_thu_gcn', nhan: chu('td.cot_da_thu_gcn'), so: true }, { khoa: 'da_nop_don', nhan: chu('td.cot_da_nop_don'), so: true },
  { khoa: 'con_ho_so', nhan: chu('td.cot_con_thu'), so: true },
])
// 18/11/2026 (người dùng: "tờ bản đồ để 1 tab"): cột tờ của từng thôn sang tab Tờ bản đồ, tab Quy chủ chỉ giữ số liệu theo thôn
const COT_TO = computed<Cot[]>(() => [
  { khoa: 'thon', nhan: thon.value }, { khoa: 'to_2_cap', nhan: chu('td.cot_to_2_cap') },
  { khoa: 'to_3_cap', nhan: chu('td.cot_to_3_cap') },
])
// cột thôn cũ chỉ hiện khi địa bàn có khai thon.json "thon_cu" (11/11/2026)
const cotTo = computed<Cot[]>(() => db.value?.theo_to?.co_thon_cu
  ? [...COT_TO.value, { khoa: 'thon_cu', nhan: chu('td.cot_thon_cu') }] : COT_TO.value)
const COT_THON = computed<Cot[]>(() => [
  { khoa: 'thon', nhan: thon.value }, { khoa: 'ho_so', nhan: chu('td.cot_ho_so_quet'), so: true },
  { khoa: 'da_ocr', nhan: chu('td.cot_da_ocr'), so: true },
  { khoa: 'dong', nhan: chu('td.cot_dong'), so: true }, { khoa: 'da_kiem', nhan: chu('td.cot_da_kiem'), so: true },
  { khoa: 'loai_bo', nhan: chu('td.cot_loai_bo'), so: true },
  { khoa: 'chua_kiem', nhan: chu('td.cot_chua_kiem'), so: true }, { khoa: 'don', nhan: chu('td.cot_don_dkdd') },
  { khoa: 'bao_cao_gan_nhat', nhan: chu('td.cot_bao_cao_gan_nhat') }, { khoa: 'ocr_gan_nhat', nhan: chu('td.cot_ocr_gan_nhat') },
  { khoa: 'viec', nhan: chu('td.cot_viec_tiep') },
])
// 14/11/2026: địa bàn đã có sổ bàn giao thì thêm hai cột (trước Báo cáo gần nhất)
const COT_BAN_GIAO = computed<Cot[]>(() => [
  { khoa: 'da_ban_giao', nhan: chu('td.cot_da_ban_giao'), so: true, goiY: chu('td.goi_y_da_ban_giao') },
  { khoa: 'cho_ban_giao', nhan: chu('td.cot_cho_ban_giao'), so: true, goiY: chu('td.goi_y_cho_ban_giao') },
])
const cotThon = computed<Cot[]>(() => {
  const cot = COT_THON.value
  if (!db.value?.thon?.bang.some(r => r.da_ban_giao !== null && r.da_ban_giao !== undefined)) return cot
  const i = cot.findIndex(c => c.khoa === 'bao_cao_gan_nhat')
  return [...cot.slice(0, i), ...COT_BAN_GIAO.value, ...cot.slice(i)]
})
function congDon(s: SuKien): DuLieuBieuDo {
  const truc = nhanTrucSo(s.cong_don.truc_so, capXaDangChon())!
  return { truc_so: truc, thu_tu: s.cong_don.thu_tu, loai: [truc], mau: [MAU_CHUOI_DEN],
    dong: s.cong_don.dong.map(d => ({ nhom: d.ky, loai: truc, so: d.so })) }
}
const duongMoc = computed<DuLieuBieuDo | null>(() => {
  const d = tg.value?.duong
  return d ? nhanBieuDoTienDo({ loai: d.chi_so, mau: d.mau, dong: d.dong.map(x => ({ nhom: x.ngay, loai: x.chi_so, so: x.so })) }, capXaDangChon()) : null
})

/** Rà soát cả địa bàn: cộng ba cột Đã kiểm / Loại bỏ / Chưa kiểm của bảng theo thôn (chưa có dòng rà soát nào → không vẽ). */
const raSoat = computed(() => {
  const tong = (khoa: string) => (db.value?.thon?.bang ?? []).reduce((s, d) => s + (Number(d[khoa]) || 0), 0)
  const da = tong('da_kiem'), loai = tong('loai_bo'), chua = tong('chua_kiem')
  const n = da + loai + chua
  return n ? { n, muc: [
    { label: chu('td.cot_da_kiem'), value: da, color: 'success' as const },
    { label: chu('td.cot_loai_bo'), value: loai, color: MAU_LOAI_BO_TIEN_DO },
    { label: chu('td.cot_chua_kiem'), value: chua, color: dangToi.value ? MAU_CHUA_KIEM_TOI : MAU_CHUA_KIEM_SANG },   // tối: xám trầm thay xám sáng chói (#1047)
  ] } : null
})
</script>

<template>
  <div class="flex flex-col gap-5">
    <div class="flex items-center justify-between gap-3">
      <span class="flex-1" />
      <DayDuLieu />
      <UTooltip :text="chu('td.doc_lai')">
        <UButton icon="material-symbols-light:refresh" color="neutral" variant="ghost" :aria-label="chu('td.doc_lai')" :loading="docLai.dang.value"
                 class="pointer-coarse:size-10 pointer-coarse:justify-center"
                 @click="docLai.chay()" />
      </UTooltip>
    </div>

    <KhungCho v-if="!daNap" kieu="tong-quan" :cau="chu('td.dang_tinh')" />
    <template v-else>
      <!-- địa bàn đang chọn tính lỗi / chưa có dữ liệu: tiêu đề + bảng mọi địa bàn (07 D.53, D.54) -->
      <template v-if="!db || !db.co_du_lieu">
        <HopThongBao v-if="db && db.cau" muc="info" :cau="nhanCauTienDo(db.cau)" />
        <UEmpty v-if="tq && !tq.dong.length && !tq.loi.length" icon="material-symbols-light:add-location-alt-outline" variant="naked"
                :title="chu('td.chua_dia_ban')" :description="chu('td.hay_khai', { cau: cauKhaiDiaBan('dia_ban') })" />
        <BangChiDoc v-else-if="tq" :cot="COT_DIA_BAN" :dong="nhanDongDiaBan(tq.dong)" ten-csv="tien_do_moi_dia_ban" />
        <HopThongBao v-for="l in tq?.loi ?? []" :key="l.dia_ban" muc="warning" :cau="''">{{ l.cau }}</HopThongBao>
        <HopThongBao v-if="loiDb && !tq?.loi.length" muc="warning" :cau="''">{{ loiDb }}</HopThongBao>
      </template>

      <template v-else>
        <!-- sáu ô số -->
        <div class="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
          <div v-for="o in db.o_so" :key="o.nhan" class="flex min-w-0 flex-col gap-1">
            <UTooltip :text="nhanGoiYOSo(o.goi_y)" :content="{ side: 'bottom' }">
              <span class="cursor-help text-sm text-[var(--gtdd-chu-phu)]">{{ nhanOSo(o.nhan) }}</span>
            </UTooltip>
            <span class="gtdd-so-lieu">{{ o.gia_tri }}</span>
            <UBadge v-if="o.phu" :label="nhanPhuOSo(o.phu)" :color="o.mau_phu === 'do' ? 'error' : 'neutral'" variant="subtle" class="w-fit rounded-full" />
          </div>
        </div>

        <!-- bốn thanh (+ thanh Bàn giao khi địa bàn đã có sổ bàn giao — 14/11/2026): ô thiếu mẫu số để trống (07 B.10) -->
        <div class="grid grid-cols-1 gap-4 md:grid-cols-2" :class="(db.thanh?.length ?? 0) > 4 ? 'xl:grid-cols-5' : 'xl:grid-cols-4'">
        <HopThongBao v-if="db.canh_bao_ban_giao" muc="warning" :cau="''" class="col-span-full">{{ nhanCanhBaoBanGiao(db.canh_bao_ban_giao) }}</HopThongBao>
          <div v-for="(t, i) in db.thanh" :key="i" class="flex flex-col gap-1">
            <template v-if="t">
              <span class="text-sm">{{ nhanChuThanh(t.chu) }}</span>
              <UProgress :model-value="Math.round(t.ty_le * 1000) / 10" color="neutral" size="sm" />
              <span class="text-xs text-[var(--gtdd-chu-phu)]">{{ nhanChuThichThanh(t.chu_thich) }}</span>
            </template>
          </div>
        </div>

        <UTabs v-model="tab" :items="TABS" variant="link" :unmount-on-hide="false" class="w-full" :ui="UI_TAB">
          <!-- ===================== Quy chủ và phân loại -->
          <template #quy_chu>
            <div class="flex flex-col gap-4 pt-3">
              <template v-if="db.phan_loai">
                <h3 class="text-lg font-semibold">{{ chu('td.phan_loai_buoc1') }}</h3>
                <div class="grid grid-cols-1 items-start gap-4 lg:grid-cols-5">
                  <div class="min-w-0 lg:col-span-3"><BangChiDoc :cot="COT_PHAN_LOAI" :dong="nhanDongPhanLoai(db.phan_loai.bang)" ten-csv="phan_loai_buoc_1" /></div>
                  <div class="min-w-0 lg:col-span-2"><BieuDo kieu="cot-ngang" :du-lieu="nhanBieuDoTienDo(db.phan_loai.bieu_do, capXaDangChon())" :mo-ta="chu('td.phan_loai_buoc1')" /></div>
                </div>
                <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('td.ghi_chu_quy_chu') }}</p>
              </template>
              <UEmpty v-else icon="material-symbols-light:table-chart-outline" variant="naked" :title="chu('td.chua_buoc1')"
                      :description="chu('td.chay_buoc1_excel')">
                <template #actions><UButton :label="chu('td.mo_chay_buoc')" to="/" color="neutral" variant="outline" /></template>
              </UEmpty>

              <template v-if="db.theo_to">
                <h3 class="text-lg font-semibold">{{ chu('td.theo_thon', { thon: thonNho }) }}</h3>
                <HopThongBao v-if="db.theo_to.chua_gan_to" muc="info"
                             :cau="chu('td.chua_gan_to', { thon: thonNho, cau: cauKhaiDiaBan('to', thonNho) })" />
                <BangTinh :cot="COT_THEO_TO" :dong="nhanDongTheoTo(db.theo_to.bang)" />
                <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('td.ghi_chu_con_thu') }}</p>
                <BieuDo kieu="cot-ngang" :du-lieu="nhanBieuDoTienDo(db.theo_to.bieu_do, capXaDangChon())" :mo-ta="chu('td.theo_thon', { thon: thonNho })" />
              </template>
            </div>
          </template>

          <!-- ===================== Tờ bản đồ -->
          <template #to_ban_do>
            <div class="flex flex-col gap-4 pt-3">
              <template v-if="db.theo_to">
                <HopThongBao v-if="db.theo_to.chua_gan_to" muc="info"
                             :cau="chu('td.chua_gan_to', { thon: thonNho, cau: cauKhaiDiaBan('to', thonNho) })" />
                <BangTinh :cot="cotTo" :dong="nhanDongTheoTo(db.theo_to.bang)" />
              </template>
              <UEmpty v-else icon="material-symbols-light:table-chart-outline" variant="naked" :title="chu('td.chua_buoc1')"
                      :description="chu('td.chay_buoc1_to', { thon: thonNho })" />
            </div>
          </template>

          <!-- ===================== Hồ sơ OCR theo thôn -->
          <template #ocr>
            <div class="flex flex-col gap-4 pt-3">
              <template v-if="db.thon">
                <div v-if="raSoat" class="flex max-w-3xl flex-col gap-1">
                  <span class="text-sm">{{ chu('td.ra_soat_ca', { n: raSoat.n }) }}</span>
                  <UProgressGroup :items="raSoat.muc" :max="raSoat.n" size="md" :ui="{ list: 'flex-row flex-wrap gap-x-5', itemTrailing: 'ms-0' }">
                    <template #item-trailing="{ item, percent }">{{ item.value }} ({{ Math.round(percent) }} %)</template>
                  </UProgressGroup>
                </div>
                <BangChiDoc :cot="cotThon" :dong="nhanDongThon(db.thon.bang)" ten-csv="ho_so_ocr_theo_thon" />
                <div v-if="db.thon.bieu_do_ocr && db.thon.bieu_do_ra_soat" class="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
                  <BieuDo kieu="cot-ngang" :du-lieu="nhanBieuDoTienDo(db.thon.bieu_do_ocr, capXaDangChon())" :mo-ta="chu('td.ho_so_theo_thon', { thon: thonNho })" />
                  <BieuDo kieu="cot-ngang" :du-lieu="nhanBieuDoTienDo(db.thon.bieu_do_ra_soat, capXaDangChon())" :mo-ta="chu('td.dong_theo_thon', { thon: thonNho })" />
                </div>
              </template>
              <UEmpty v-else icon="material-symbols-light:document-scanner-outline" variant="naked" :title="chu('td.ocr_chua_bat_dau')"
                      :description="chu('td.chua_thon_ho_so', { thon: thonNho })" />

            </div>
          </template>

          <!-- ===================== Theo thời gian -->
          <template #thoi_gian>
            <div class="flex flex-col gap-4 pt-3">
              <UTooltip :text="chu('td.gom_ky')">
                <UFieldGroup class="w-fit">
                  <UButton :label="chu('td.tuan')" color="neutral" :variant="ky === 'tuan' ? 'solid' : 'outline'" class="pointer-coarse:min-h-10" @click="ky = 'tuan'" />
                  <UButton :label="chu('td.thang')" color="neutral" :variant="ky === 'thang' ? 'solid' : 'outline'" class="pointer-coarse:min-h-10" @click="ky = 'thang'" />
                </UFieldGroup>
              </UTooltip>
              <HopThongBao v-if="loiTg" muc="warning" :cau="loiTg" />
              <template v-if="tg">
                <div v-for="s in tg.su_kien" :key="s.loai" class="flex flex-col gap-2">
                  <p><strong>{{ nhanSuKien(s.nhan, capXaDangChon()) }}</strong> — {{ chu('td.cong_don', { n: s.cong_don_cuoi, don_vi: nhanDonVi(s.don_vi) }) }}</p>
                  <div class="grid grid-cols-1 items-start gap-4 lg:grid-cols-5">
                    <div class="min-w-0 lg:col-span-3"><BieuDo kieu="cot-doc" :du-lieu="nhanBieuDoTienDo(s.cot, capXaDangChon())" :mo-ta="nhanSuKien(s.nhan, capXaDangChon())" /></div>
                    <div class="min-w-0 lg:col-span-2"><BieuDo kieu="duong" :du-lieu="congDon(s)" :mo-ta="nhanTrucSo(s.cong_don.truc_so, capXaDangChon())" /></div>
                  </div>
                </div>
                <UEmpty v-if="!tg.su_kien.length" icon="material-symbols-light:bar-chart" variant="naked" :title="chu('td.chua_co_gi_ve')"
                        :description="chu('td.chua_buoc45')" />

                <p><strong>{{ chu('td.moc_tieu_de') }}</strong></p>
                <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('td.moc_ghi_chu') }}</p>
                <HopThongBao v-if="tg.loi_moc" muc="warning" :cau="''">{{ tg.loi_moc }}</HopThongBao>
                <p v-else-if="!tg.so_moc" class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('td.chua_moc') }}</p>
                <p v-else-if="tg.cau_mot_moc" class="text-sm text-[var(--gtdd-chu-phu)]">{{ nhanCauMotMoc(tg.cau_mot_moc) }}</p>
                <template v-else-if="duongMoc">
                  <BieuDo kieu="duong" :du-lieu="duongMoc" thoi-gian :mo-ta="chu('td.moc_hang_ngay')" />
                  <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ nhanChuThichKy(tg.chu_thich_ky) }}</p>
                  <BangChiDoc :cot="nhanCotKy(tg.cot_ky, capXaDangChon())" :dong="tg.bang_ky" ten-csv="tang_theo_ky" />
                </template>
              </template>
              <KhungCho v-else-if="!loiTg" :dong="DONG_CHO_5" :cau="chu('td.dang_tinh_ky')" />
            </div>
          </template>

          <!-- ===================== Báo cáo ngày -->
          <template #bao_cao_ngay>
            <div class="pt-3"><BaoCaoNgay v-if="daMoBaoCao" /></div>
          </template>
        </UTabs>
      </template>
    </template>
  </div>
</template>
