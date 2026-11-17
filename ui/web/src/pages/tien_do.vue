<script setup lang="ts">
// Trang Tiến độ — máy chủ: ui/api/routers/tien_do.py (số liệu, chuỗi, phần trăm, màu biểu đồ đều tính sẵn ở đó). Thứ tự tải: địa bàn
// đang chọn trước (ô số, thanh, tab Quy chủ, tab Hồ sơ OCR), bảng Mọi địa bàn sau (địa bàn lớn không chặn cả trang — 07 mục 6), rồi
// chụp mốc hôm nay một lần mỗi phiên trình duyệt (07 A.5). Tab Theo thời gian chỉ tải khi mở / đổi kỳ. Tab Báo cáo ngày (trang riêng
// đến 11/11/2026 — components/tien_do/BaoCaoNgay.vue) chỉ dựng khi mở lần đầu (file báo cáo tự tạo lúc đó), rồi giữ nguyên khi đổi tab;
// url ?tab=bao_cao_ngay mở thẳng tab này (url cũ /bao_cao_ngay chuyển về đây — main.ts); tab đang xem luôn ghi vào ?tab= nên F5 /
// mở lại giữ tab (components/tien_do/tab.ts — 12/11/2026). ↻ Đọc lại: gửi lam_moi = mã lượt
// bấm cho cả hai khối — số mới ngay, không chụp lại mốc (07 D.72). Chỉ chế độ máy: cổng 409 chi_che_do_may thay thân trang.
// Bản web / app Bá Nin 0.7.0 (17/11/2026): ô số, thanh và đủ năm tab lấy từ máy chủ trung tâm, cùng khuôn (components/tien_do/nguon.ts);
// mốc chụp và file báo cáo ngày nằm trên máy chủ. Lượt ba: trang nghe luồng sự kiện của địa bàn đang xem (nguon.ts: tuNapLai, từ
// su_kien_id của lần đọc địa bàn) — việc máy thợ xong, báo cáo, bàn giao, Bước 1, quy chủ… thì nạp lại ngầm (napLaiNgam: không khung
// chờ, không chụp mốc), gom sự kiện dồn dập; rời trang / đổi địa bàn thì thôi nghe.
// Thành phần Nuxt UI: USkeleton (KhungCho) lúc nạp lần đầu và lúc tính tab Theo thời gian, UBadge ở dòng phụ của ô số, UProgressGroup
// "Rà soát cả địa bàn" (đã kiểm / loại bỏ / chưa kiểm cộng từ bảng theo thôn), UAccordion hai khối gập của tab Hồ sơ OCR, UEmpty cho
// phần chưa có dữ liệu.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { laCong, LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { laWeb } from '../api/la-web'
import { cauKhaiDiaBan, trangThai } from '../api/trang-thai'
import { useViec } from '../api/viec'
import BangChiDoc from '../components/chung/BangChiDoc.vue'
import type { Cot } from '../components/chung/bang'
import BieuDo from '../components/chung/BieuDo.vue'
import type { DuLieuBieuDo } from '../components/chung/bieu-do'
import BlockedPageNotice from '../components/chung/BlockedPageNotice.vue'
import HopThongBao from '../components/chung/HopThongBao.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import MarkdownNhe from '../components/chung/MarkdownNhe.vue'
import BangTinh from '../components/tien_do/BangTinh.vue'
import BaoCaoNgay from '../components/tien_do/BaoCaoNgay.vue'
import { boDanhDau, canChupMoc } from '../components/tien_do/moc'
import { idDiaBan, tienDo, tuNapLai } from '../components/tien_do/nguon'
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

const cong = ref<LoiApi | null>(null)
const daNap = ref(false)                           // lượt nạp đầu đã về (trước đó: khung chờ)
const db = ref<DiaBan | null>(null)
const loiDb = ref('')
const tq = ref<TongQuan | null>(null)
const coWeb = laWeb()                              // bản web: số liệu từ máy chủ trung tâm
// Câu dưới tiêu đề mốc chụp của tab Theo thời gian: bản trên máy ghi mốc vào thư mục của địa bàn, bản web ghi trên máy chủ
const CAU_MOC = `Rà soát và sổ theo dõi không có giờ, nên trang chụp mốc mỗi ngày khi mở (${coWeb ? 'lưu trên máy chủ' : 'thư mục `tien_do/` của địa bàn'}) — đường bắt đầu từ ngày mốc đầu tiên.`
const TABS = [
  { label: 'Quy chủ và phân loại', value: 'quy_chu', slot: 'quy_chu' as const },
  { label: 'Hồ sơ OCR theo thôn', value: 'ocr', slot: 'ocr' as const },
  { label: 'Theo thời gian', value: 'thoi_gian', slot: 'thoi_gian' as const },
  { label: 'Báo cáo ngày', value: 'bao_cao_ngay', slot: 'bao_cao_ngay' as const },
  { label: 'Mọi địa bàn', value: 'moi_dia_ban', slot: 'moi_dia_ban' as const },
]
// 12/11/2026: tab đang xem nằm ở ?tab= của địa chỉ — đọc đủ mọi tab lúc mở trang (giá trị lạ → tab đầu), đổi tab thì ghi lại bằng
// router.replace (không thêm mục lịch sử); địa chỉ đổi khi vẫn ở trang (bấm mục Tiến độ ở thanh bên, liên kết ?tab=…) thì tab theo
// địa chỉ. So route.path: lúc rời trang địa chỉ đã là của trang khác, không ghi ?tab= sang đó.
const DS_TAB = TABS.map(t => t.value)
const route = useRoute()
const router = useRouter()
const duongTrang = route.path
const tab = ref(tabTuUrl(route.query.tab, DS_TAB))
watch(tab, t => { if (route.path === duongTrang && route.query.tab !== t) void router.replace({ query: { ...route.query, tab: t } }) })
watch(() => route.query.tab, q => { if (route.path === duongTrang) tab.value = tabTuUrl(q, DS_TAB) })
const daMoBaoCao = ref(tab.value === 'bao_cao_ngay')     // tab Báo cáo ngày đã mở lần nào chưa (chưa mở: không gọi máy chủ, không tạo file)
const ky =ref<'tuan' | 'thang'>('tuan')
const tg = ref<TheoThoiGian | null>(null)
const loiTg = ref('')

async function napDiaBan(lamMoi = '') {
  try {
    db.value = await tienDo.diaBan<DiaBan>(lamMoi)
    cong.value = null
    loiDb.value = ''
    batTuNap(db.value.su_kien_id)
  } catch (e) {
    db.value = null
    if (laCong(e)) cong.value = e
    else loiDb.value = e instanceof LoiApi ? e.loi : ''
  }
  daNap.value = true
}

async function napTongQuan(lamMoi = '') {
  try {
    tq.value = await tienDo.tongQuan<TongQuan>(lamMoi)
  } catch (e) {
    tq.value = null
    if (laCong(e)) cong.value = e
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
    loiTg.value = e instanceof LoiApi ? e.loi : ''
  }
}

async function chupMoc() {
  if (cong.value || !canChupMoc()) return
  try {
    await tienDo.chupMoc()
  } catch {
    boDanhDau()                                    // lỗi ghi / mạng: lần mở sau thử lại; trang vẫn hiện số
  }
}

async function napLai(lamMoi = '') {
  await napDiaBan(lamMoi)
  if (cong.value) return
  await napTongQuan(lamMoi)
  if (!lamMoi) await chupMoc()
  tg.value = null
  if (tab.value === 'thoi_gian') await napTheoThoiGian()
}
watch(() => trangThai.lanDoiNguCanh, () => { void napLai() }, { immediate: true })
useViec(() => { void napLai() })                   // việc vừa xong (Bước 1 / 4 / 5…): dấu vết mtime đổi, số mới

// ---- bản web (lượt ba, 17/11/2026): nghe luồng sự kiện của địa bàn đang xem; nạp lại ngầm khi số có thể đã đổi
let tuNapCua: number | null = null                 // id địa bàn đang nghe
let dungTuNap: (() => void) | null = null
function thoiTuNap() {
  dungTuNap?.()
  dungTuNap = null
  tuNapCua = null
}
/** Sau mỗi lần đọc địa bàn thành công: đang nghe đúng địa bàn đó thì thôi; đổi địa bàn → nghe lại từ su_kien_id của lần đọc này. */
function batTuNap(suKienId: number | undefined) {
  if (!coWeb || typeof suKienId !== 'number') return
  let id: number
  try { id = idDiaBan() } catch { return }
  if (tuNapCua === id) return
  thoiTuNap()
  tuNapCua = id
  dungTuNap = tuNapLai(suKienId, id, napLaiNgam)
}
/** Nạp lại không khung chờ, không chụp mốc: ô số + các tab, bảng Mọi địa bàn, tab Theo thời gian khi đang mở. */
async function napLaiNgam() {
  await napDiaBan()
  if (cong.value) return
  await napTongQuan()
  if (tab.value === 'thoi_gian') await napTheoThoiGian()
}
onBeforeUnmount(thoiTuNap)
watch([tab, ky], () => { if (tab.value === 'thoi_gian') void napTheoThoiGian() })
watch(tab, () => { if (tab.value === 'bao_cao_ngay') daMoBaoCao.value = true })

const docLai = useHanhDong(() => napLai(String(Date.now())))

const COT_DIA_BAN: Cot[] = [
  { khoa: 'ten', nhan: 'Địa bàn' }, { khoa: 'thua_buoc1', nhan: 'Thửa Bước 1' }, { khoa: 'ho_so', nhan: 'Hồ sơ quét', so: true },
  { khoa: 'da_ocr', nhan: 'Đã OCR', so: true }, { khoa: 'dong_da_kiem', nhan: 'Dòng đã kiểm' },
  { khoa: 'thon_co_bao_cao', nhan: 'Thôn có báo cáo' }, { khoa: 'da_thu_gcn', nhan: 'Đã thu GCN (sổ)' },
  { khoa: 'ngoai_phan_loai', nhan: 'Ngoài phân loại (HỒ SƠ OCR)' }, { khoa: 'cap_nhat', nhan: 'Cập nhật gần nhất' },
]
const COT_PHAN_LOAI: Cot[] = [
  { khoa: 'nhom', nhan: 'Nhóm' }, { khoa: 'so_thua', nhan: 'Thửa', so: true }, { khoa: 'co_chu', nhan: 'Có chủ', so: true },
  { khoa: 'can_quy_chu', nhan: 'Cần quy chủ', so: true }, { khoa: 'da_quy_chu', nhan: 'Đã quy chủ', so: true },
  { khoa: 'chua_quy_chu', nhan: 'Chưa quy chủ', so: true },
]
const COT_THEO_TO: Cot[] = [
  { khoa: 'thon', nhan: 'Thôn' }, { khoa: 'so_thua', nhan: 'Thửa', so: true }, { khoa: 'con_quy_chu', nhan: 'Chưa quy chủ', so: true },
  { khoa: 'da_thu_gcn', nhan: 'Đã thu GCN', so: true }, { khoa: 'da_nop_don', nhan: 'Đã nộp đơn ĐKĐĐ', so: true },
  { khoa: 'con_ho_so', nhan: 'Còn thu hồ sơ / đơn', so: true }, { khoa: 'to_2_cap', nhan: 'Tờ 2 cấp (sau quy đổi)' },
  { khoa: 'to_3_cap', nhan: 'Tờ 3 cấp (trước quy đổi)' },
]
// cột thôn cũ chỉ hiện khi địa bàn có khai thon.json "thon_cu" (11/11/2026)
const cotTheoTo = computed<Cot[]>(() => db.value?.theo_to?.co_thon_cu
  ? [...COT_THEO_TO, { khoa: 'thon_cu', nhan: 'Thôn cũ gộp vào (tờ trước quy đổi)' }] : COT_THEO_TO)
const COT_THON: Cot[] = [
  { khoa: 'thon', nhan: 'Thôn' }, { khoa: 'ho_so', nhan: 'Hồ sơ quét', so: true }, { khoa: 'da_ocr', nhan: 'Đã OCR', so: true },
  { khoa: 'dong', nhan: 'Dòng', so: true }, { khoa: 'da_kiem', nhan: 'Đã kiểm', so: true }, { khoa: 'loai_bo', nhan: 'Loại bỏ', so: true },
  { khoa: 'chua_kiem', nhan: 'Chưa kiểm', so: true }, { khoa: 'don', nhan: 'Đơn ĐKĐĐ' },
  { khoa: 'bao_cao_gan_nhat', nhan: 'Báo cáo gần nhất' }, { khoa: 'ocr_gan_nhat', nhan: 'OCR gần nhất' }, { khoa: 'viec', nhan: 'Việc tiếp theo' },
]
// 14/11/2026: địa bàn đã có sổ bàn giao thì thêm hai cột (trước Báo cáo gần nhất)
const COT_BAN_GIAO: Cot[] = [
  { khoa: 'da_ban_giao', nhan: 'Đã bàn giao', so: true, goiY: 'Hồ sơ của thôn có trong sổ bàn giao (báo cáo Bước 5 đã bấm Đánh dấu đã bàn giao)' },
  { khoa: 'cho_ban_giao', nhan: 'Chờ bàn giao', so: true, goiY: 'Hồ sơ có dòng Đã kiểm mà chưa có trong sổ bàn giao' },
]
const cotThon = computed<Cot[]>(() => {
  if (!db.value?.thon?.bang.some(r => r.da_ban_giao !== null && r.da_ban_giao !== undefined)) return COT_THON
  const i = COT_THON.findIndex(c => c.khoa === 'bao_cao_gan_nhat')
  return [...COT_THON.slice(0, i), ...COT_BAN_GIAO, ...COT_THON.slice(i)]
})
const COT_PHIEN: Cot[] = [
  { khoa: 'ma', nhan: 'Phiên' }, { khoa: 'don_vi', nhan: 'Thôn / TDP' }, { khoa: 'loai', nhan: 'Loại' },
  { khoa: 'ho_so', nhan: 'Hồ sơ / thửa', so: true }, { khoa: 'lan_chay', nhan: 'Lần chạy', so: true }, { khoa: 'xong_luc', nhan: 'Xong lúc' },
  { khoa: 'ra_soat', nhan: 'Rà soát' }, { khoa: 'bao_cao', nhan: 'Báo cáo' },
]

function congDon(s: SuKien): DuLieuBieuDo {
  return { truc_so: s.cong_don.truc_so, thu_tu: s.cong_don.thu_tu, loai: [s.cong_don.truc_so], mau: ['#0d0d0d'],
    dong: s.cong_don.dong.map(d => ({ nhom: d.ky, loai: s.cong_don.truc_so, so: d.so })) }
}
const duongMoc = computed<DuLieuBieuDo | null>(() => {
  const d = tg.value?.duong
  return d ? { loai: d.chi_so, mau: d.mau, dong: d.dong.map(x => ({ nhom: x.ngay, loai: x.chi_so, so: x.so })) } : null
})

/** Rà soát cả địa bàn: cộng ba cột Đã kiểm / Loại bỏ / Chưa kiểm của bảng theo thôn (chưa có dòng rà soát nào → không vẽ). */
const raSoat = computed(() => {
  const tong = (khoa: string) => (db.value?.thon?.bang ?? []).reduce((s, d) => s + (Number(d[khoa]) || 0), 0)
  const da = tong('da_kiem'), loai = tong('loai_bo'), chua = tong('chua_kiem')
  const n = da + loai + chua
  return n ? { n, muc: [
    { label: 'Đã kiểm', value: da, color: 'success' as const },
    { label: 'Loại bỏ', value: loai, color: '#9ca3af' },
    { label: 'Chưa kiểm', value: chua, color: '#e5e5e5' },
  ] } : null
})
const mucGap = computed(() => [
  ...(db.value?.thon ? [{ label: 'Việc tiếp theo theo thôn', value: 'viec', slot: 'viec' as const }] : []),
  { label: 'Các phiên của địa bàn', value: 'phien', slot: 'phien' as const },
])
</script>

<template>
  <div class="flex flex-col gap-5">
    <div class="flex items-center justify-between gap-3">
      <span class="flex-1" />
      <UTooltip :text="coWeb ? 'Đọc lại: tính lại từ dữ liệu trên máy chủ' : 'Đọc lại: tính lại từ file trên đĩa (bình thường trang tự tính lại khi file đổi)'">
        <UButton icon="material-symbols-light:refresh" color="neutral" variant="ghost" aria-label="Đọc lại" :loading="docLai.dang.value"
                 :disabled="!!cong" @click="docLai.chay()" />
      </UTooltip>
    </div>

    <BlockedPageNotice v-if="cong" :loi="cong" />
    <KhungCho v-else-if="!daNap" kieu="tong-quan" cau="Đang tính tiến độ…" />
    <template v-else>
      <!-- địa bàn đang chọn tính lỗi / chưa có dữ liệu: tiêu đề + bảng mọi địa bàn (07 D.53, D.54) -->
      <template v-if="!db || !db.co_du_lieu">
        <HopThongBao v-if="db && db.cau" muc="info" :cau="db.cau" />
        <UEmpty v-if="tq && !tq.dong.length && !tq.loi.length" icon="material-symbols-light:add-location-alt-outline" variant="naked"
                title="Chưa có địa bàn nào" :description="`Chưa chọn được địa bàn để xem tiến độ — ${cauKhaiDiaBan('dia_ban')}.`" />
        <BangChiDoc v-else-if="tq" :cot="COT_DIA_BAN" :dong="tq.dong" ten-csv="tien_do_moi_dia_ban" />
        <HopThongBao v-for="l in tq?.loi ?? []" :key="l.dia_ban" muc="warning" :cau="''">{{ l.cau }}</HopThongBao>
        <HopThongBao v-if="loiDb && !tq?.loi.length" muc="warning" :cau="''">{{ loiDb }}</HopThongBao>
      </template>

      <template v-else>
        <!-- sáu ô số -->
        <div class="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
          <div v-for="o in db.o_so" :key="o.nhan" class="flex min-w-0 flex-col gap-1">
            <UTooltip :text="o.goi_y" :content="{ side: 'bottom' }">
              <span class="cursor-help text-sm text-[var(--gtdd-chu-phu)]">{{ o.nhan }}</span>
            </UTooltip>
            <span class="gtdd-so-lieu">{{ o.gia_tri }}</span>
            <UBadge v-if="o.phu" :label="o.phu" :color="o.mau_phu === 'do' ? 'error' : 'neutral'" variant="subtle" class="w-fit rounded-full" />
          </div>
        </div>

        <!-- bốn thanh (+ thanh Bàn giao khi địa bàn đã có sổ bàn giao — 14/11/2026): ô thiếu mẫu số để trống (07 B.10) -->
        <div class="grid grid-cols-1 gap-4 md:grid-cols-2" :class="(db.thanh?.length ?? 0) > 4 ? 'xl:grid-cols-5' : 'xl:grid-cols-4'">
        <HopThongBao v-if="db.canh_bao_ban_giao" muc="warning" :cau="''" class="col-span-full">{{ db.canh_bao_ban_giao }}</HopThongBao>
          <div v-for="(t, i) in db.thanh" :key="i" class="flex flex-col gap-1">
            <template v-if="t">
              <span class="text-sm">{{ t.chu }}</span>
              <UProgress :model-value="Math.round(t.ty_le * 1000) / 10" color="neutral" size="sm" />
              <span class="text-xs text-[var(--gtdd-chu-phu)]">{{ t.chu_thich }}</span>
            </template>
          </div>
        </div>

        <UTabs v-model="tab" :items="TABS" variant="link" :unmount-on-hide="false" class="w-full">
          <!-- ===================== Quy chủ và phân loại -->
          <template #quy_chu>
            <div class="flex flex-col gap-4 pt-3">
              <template v-if="db.phan_loai">
                <h3 class="text-lg font-semibold">Phân loại Bước 1</h3>
                <div class="grid grid-cols-1 items-start gap-4 lg:grid-cols-5">
                  <div class="min-w-0 lg:col-span-3"><BangChiDoc :cot="COT_PHAN_LOAI" :dong="db.phan_loai.bang" ten-csv="phan_loai_buoc_1" /></div>
                  <div class="min-w-0 lg:col-span-2"><BieuDo kieu="cot-ngang" :du-lieu="db.phan_loai.bieu_do" mo-ta="Phân loại Bước 1" /></div>
                </div>
                <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe cau="Có chủ: sheet *Đất ở / NN - Có chủ* của file Bước 1 — đi tiếp luồng scan GCN / đơn ĐKĐĐ. Cần quy chủ: *Đất ở / NN - Chưa có chủ* + *Đất UBND* (UBND và đất của dân) + *Đất khác*. Đã quy chủ: thửa cần quy chủ đã có tên ở ô *Thông tin chủ* hoặc *Tên chủ* (quy chủ trên trang Bản đồ) — thửa vẫn ở nguyên sheet, không chuyển sang sheet có chủ." /></p>
              </template>
              <UEmpty v-else-if="coWeb" icon="material-symbols-light:table-chart-outline" variant="naked" title="Chưa có kết quả Bước 1"
                      description="Máy chủ chưa có kết quả Bước 1 của địa bàn — chạy Bước 1 (phân loại) ở trang Chạy bước Excel." />
              <UEmpty v-else icon="material-symbols-light:table-chart-outline" variant="naked" title="Chưa có kết quả Bước 1"
                      description="Chạy Bước 1 (phân loại) ở trang Chạy bước Excel để có số liệu quy chủ và phân loại.">
                <template #actions><UButton label="Mở Chạy bước Excel" to="/" color="neutral" variant="outline" /></template>
              </UEmpty>

              <template v-if="db.theo_to">
                <h3 class="text-lg font-semibold">Theo thôn và tờ bản đồ</h3>
                <HopThongBao v-if="db.theo_to.chua_gan_to" muc="info"
                             :cau="`Chưa gán tờ bản đồ cho thôn nào: ${cauKhaiDiaBan('to')} để có thống kê theo thôn.`" />
                <BangTinh :cot="cotTheoTo" :dong="db.theo_to.bang" />
                <p class="text-sm text-[var(--gtdd-chu-phu)]">Tờ 2 cấp = phần đầu Mã tờ-thửa (tờ BĐĐC hiện hành, sau quy đổi); tờ 3 cấp = số tờ theo xã cũ trước quy đổi (cột Xã 3 cấp, Số tờ bản đồ (3 cấp) của file Bước 1) của các thửa trong thôn.<template v-if="db.theo_to.co_thon_cu"> Thôn cũ gộp vào: các thôn cũ nhập thành thôn này, kèm số tờ của từng thôn cũ theo số của xã cũ (trước quy đổi).</template> Thửa theo file Bước 1 (danh sách phân loại). Chưa quy chủ: thửa cần quy chủ chưa có tên. Đã thu GCN / Đã nộp đơn ĐKĐĐ: theo sổ theo dõi. Còn thu hồ sơ / đơn: thửa đã có chủ (có chủ hoặc đã quy chủ) mà sổ chưa ghi thu GCN hay nộp đơn.</p>
                <BieuDo kieu="cot-ngang" :du-lieu="db.theo_to.bieu_do" mo-ta="Theo thôn và tờ bản đồ" />
              </template>
            </div>
          </template>

          <!-- ===================== Hồ sơ OCR theo thôn -->
          <template #ocr>
            <div class="flex flex-col gap-4 pt-3">
              <template v-if="db.thon">
                <div v-if="raSoat" class="flex max-w-3xl flex-col gap-1">
                  <span class="text-sm">Rà soát cả địa bàn — {{ raSoat.n }} dòng</span>
                  <UProgressGroup :items="raSoat.muc" :max="raSoat.n" size="md" :ui="{ list: 'flex-row flex-wrap gap-x-5', itemTrailing: 'ms-0' }">
                    <template #item-trailing="{ item, percent }">{{ item.value }} ({{ Math.round(percent) }} %)</template>
                  </UProgressGroup>
                </div>
                <BangChiDoc :cot="cotThon" :dong="db.thon.bang" ten-csv="ho_so_ocr_theo_thon" />
                <div v-if="db.thon.bieu_do_ocr && db.thon.bieu_do_ra_soat" class="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
                  <BieuDo kieu="cot-ngang" :du-lieu="db.thon.bieu_do_ocr" mo-ta="Hồ sơ quét theo thôn" />
                  <BieuDo kieu="cot-ngang" :du-lieu="db.thon.bieu_do_ra_soat" mo-ta="Dòng rà soát theo thôn" />
                </div>
              </template>
              <UEmpty v-else icon="material-symbols-light:document-scanner-outline" variant="naked" title="Luồng OCR chưa bắt đầu"
                      description="Địa bàn chưa có thôn / TDP và chưa có hồ sơ quét." />

              <UAccordion :items="mucGap" type="multiple" :default-value="['viec']" :unmount-on-hide="false">
                <template #viec-body>
                  <ul class="list-disc pl-6">
                    <li v-for="v in db.thon?.viec ?? []" :key="v.thon"><strong>{{ v.thon }}</strong>: {{ v.cau }}</li>
                  </ul>
                  <p v-if="db.thon?.chua_ho_so.length" class="pt-2 text-[var(--gtdd-chu-phu)]">Chưa có hồ sơ quét: {{ db.thon.chua_ho_so.join(', ') }}</p>
                </template>
                <template #phien-body>
                  <div class="flex flex-col gap-2">
                    <BangChiDoc :cot="COT_PHIEN" :dong="db.phien ?? []" ten-csv="cac_phien" />
                    <p v-if="db.bao_cao_gom?.length" class="text-[var(--gtdd-chu-phu)]">Báo cáo gom cả xã<template v-if="!coWeb"> (<code>bao_cao_ocr/</code>)</template>: {{
                      db.bao_cao_gom.map(b => `${b.file} (${b.luc})`).join('; ') }}</p>
                  </div>
                </template>
              </UAccordion>
            </div>
          </template>

          <!-- ===================== Theo thời gian -->
          <template #thoi_gian>
            <div class="flex flex-col gap-4 pt-3">
              <UTooltip text="Gom biểu đồ theo tuần (thứ Hai → Chủ nhật, số tuần ISO) hoặc theo tháng">
                <UFieldGroup class="w-fit">
                  <UButton label="Tuần" color="neutral" :variant="ky === 'tuan' ? 'solid' : 'outline'" @click="ky = 'tuan'" />
                  <UButton label="Tháng" color="neutral" :variant="ky === 'thang' ? 'solid' : 'outline'" @click="ky = 'thang'" />
                </UFieldGroup>
              </UTooltip>
              <HopThongBao v-if="loiTg" muc="warning" :cau="loiTg" />
              <template v-if="tg">
                <div v-for="s in tg.su_kien" :key="s.loai" class="flex flex-col gap-2">
                  <p><strong>{{ s.nhan }}</strong> — cộng dồn {{ s.cong_don_cuoi }} {{ s.don_vi }}</p>
                  <div class="grid grid-cols-1 items-start gap-4 lg:grid-cols-5">
                    <div class="min-w-0 lg:col-span-3"><BieuDo kieu="cot-doc" :du-lieu="s.cot" :mo-ta="s.nhan" /></div>
                    <div class="min-w-0 lg:col-span-2"><BieuDo kieu="duong" :du-lieu="congDon(s)" :mo-ta="s.cong_don.truc_so" /></div>
                  </div>
                </div>
                <UEmpty v-if="!tg.su_kien.length" icon="material-symbols-light:bar-chart" variant="naked" title="Chưa có gì để vẽ"
                        description="Chưa có lần chạy Bước 4 hay báo cáo Bước 5 nào có mốc giờ." />

                <p><strong>Rà soát và sổ theo dõi theo mốc chụp hàng ngày</strong></p>
                <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="CAU_MOC" /></p>
                <HopThongBao v-if="tg.loi_moc" muc="warning" :cau="''">{{ tg.loi_moc }}</HopThongBao>
                <p v-else-if="!tg.so_moc" class="text-sm text-[var(--gtdd-chu-phu)]">Chưa có mốc nào — mốc đầu tiên được chụp khi mở trang lúc địa bàn đã có dữ liệu.</p>
                <p v-else-if="tg.cau_mot_moc" class="text-sm text-[var(--gtdd-chu-phu)]">{{ tg.cau_mot_moc }}</p>
                <template v-else-if="duongMoc">
                  <BieuDo kieu="duong" :du-lieu="duongMoc" thoi-gian mo-ta="Mốc chụp hàng ngày" />
                  <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ tg.chu_thich_ky }}</p>
                  <BangChiDoc :cot="tg.cot_ky" :dong="tg.bang_ky" ten-csv="tang_theo_ky" />
                </template>
              </template>
              <KhungCho v-else-if="!loiTg" :dong="5" cau="Đang tính theo thời gian…" />
            </div>
          </template>

          <!-- ===================== Báo cáo ngày -->
          <template #bao_cao_ngay>
            <div class="pt-3"><BaoCaoNgay v-if="daMoBaoCao" /></div>
          </template>

          <!-- ===================== Mọi địa bàn -->
          <template #moi_dia_ban>
            <div class="flex flex-col gap-3 pt-3">
              <BangChiDoc v-if="tq" :cot="COT_DIA_BAN" :dong="tq.dong" ten-csv="tien_do_moi_dia_ban" />
              <HopThongBao v-for="l in tq?.loi ?? []" :key="l.dia_ban" muc="warning" :cau="''">{{ l.cau }}</HopThongBao>
            </div>
          </template>
        </UTabs>
      </template>
    </template>
  </div>
</template>
