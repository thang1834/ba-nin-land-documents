<script setup lang="ts">
// Bước 5 trang Chạy bước OCR (03 mục 3.7): "(cả xã)" có thon.json → chọn các thôn đã OCR xong để gom một báo cáo; còn lại chọn một phiên
// Bước 4 đã xong + bảng rà soát. Chế độ xuất (tách dòng chưa đạt) và Xuất kèm hồ sơ GCN/GT (khóa ở chế độ kho — máy chủ cũng bỏ).
import { computed, ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { trangThai } from '../../api/trang-thai'
import { bieuTuong } from '../../bieu-tuong'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import Metric from '../chung/Metric.vue'
import OTruong from '../chung/OTruong.vue'
import type { NguCanhTrang } from './kieu'
import { mucPhien, UI_O_PHIEN } from './nhan-phien'
import { trangThaiLuong } from './trang-thai'

const props = defineProps<{ nc: NguCanhTrang; lanNap: number }>()
const st = trangThaiLuong('ocr')
const kho = computed(() => props.nc.che_do === 'drive')
const caXa = computed(() => !!props.nc.don_vi?.ca_xa)
const xong = computed(() => props.nc.thon5?.xong ?? [])
const chua = computed(() => props.nc.thon5?.chua ?? [])
const phien5 = computed(() => props.nc.phien5 ?? [])
// Bản không chạy OCR (không có Bước 4): phiên OCR do máy chạy OCR tạo, không bảo người dùng chạy Bước 4 ở đây
const khongOcr = computed(() => !!trangThai.khoiDong?.khong_ocr)
const CHUA_OCR_CA_XA = 'Chưa thôn nào OCR xong — chọn một thôn ở ô Địa bàn làm việc đầu trang và chạy Bước 4 trước.'
const CHUA_OCR_PHIEN = 'Chưa có phiên OCR (Bước 4) nào xong — chạy Bước 4 (chọn 4 · OCR trên thanh bước) trước.'
const CHUA_OCR_BAN_NAY = 'Chưa có phiên OCR nào xong — bản này không chạy Bước 4: phiên OCR do máy chạy OCR tạo.'

const thon = computed({ get: () => st.ts.thon5 ?? xong.value, set: (x: string[]) => { st.ts.thon5 = x } })
watch(xong, ds => { if (st.ts.thon5) st.ts.thon5 = st.ts.thon5.filter(t => ds.includes(t)) })
// 14/11/2026: đổi thôn ở ô Địa bàn (kể cả lúc đang ở Bước 4 / trang khác) → ô phiên về phiên của thôn mới (máy chủ xếp ocr_<thôn> đầu
// danh sách); trước giữ phiên thôn cũ vì phiên đó vẫn có trong danh sách của địa bàn — thanh bước nói thôn mới mà thẻ Tiến độ rà soát và
// ▶ Chạy lại là thôn cũ. Cùng thôn thì vẫn giữ lựa chọn khi rời trang rồi quay lại (03 câu hỏi 2).
watch([phien5, () => props.nc.don_vi?.ten ?? ''], ([ds, dv]) => {
  if (!st.ts.phien5 || !ds.includes(st.ts.phien5) || (st.dvPhien5 !== null && st.dvPhien5 !== dv)) st.ts.phien5 = ds[0] ?? null
  st.dvPhien5 = dv
}, { immediate: true })
const phien = computed({ get: () => st.ts.phien5 ?? undefined, set: (x: string | undefined) => { st.ts.phien5 = x ?? null } })
// 12/11/2026: mục ghi kèm thôn / TDP và bước đã có của phiên (trước chỉ mã trần ocr_<thôn>); giá trị vẫn là mã
const luaChonPhien5 = computed(() => phien5.value.map(ma => mucPhien(ma, props.nc.phien5_tt?.find(p => p.ma === ma))))

const bang = ref<string[]>([])
async function napBang() {
  if (caXa.value || !st.ts.phien5) {
    bang.value = []
    return
  }
  const p = st.ts.phien5
  try {
    const kq = await api.get<{ bang: string[] }>('/api/luong-ocr/bang-ra-soat', { phien: p })
    if (p !== st.ts.phien5) return
    bang.value = kq.bang
    if (!st.ts.ra_soat || !kq.bang.includes(st.ts.ra_soat)) st.ts.ra_soat = kq.bang[0] ?? null
  } catch {
    bang.value = []
  }
}
watch(() => [st.ts.phien5, props.lanNap, caXa.value], () => { void napBang() }, { immediate: true })
const raSoat = computed({ get: () => st.ts.ra_soat ?? undefined, set: (x: string | undefined) => { st.ts.ra_soat = x ?? null } })

// ---- Tiến độ rà soát (14/11/2026): số dòng Đã kiểm / Chưa kiểm / Loại bỏ của bảng sẽ xuất — trước phải chạy Bước 5 rồi đọc log mới biết
// bảng còn dòng chưa kiểm (chế độ mặc định dừng, không tạo file). Cả xã: ra_soat.xlsx của phiên ocr_<thôn> mỗi thôn đã chọn.
interface TdPhien { phien: string; loi?: string; bang?: string; tong?: number; da_kiem?: number; chua_kiem?: number; loai_bo?: number
  ho_so?: number; ho_so_chua_kiem_het?: number; da_ban_giao?: number; cho_ban_giao?: number; sua_sau_ban_giao?: number; ma_sua?: string[] }
const td = ref<TdPhien[] | null>(null)
const loiSo = ref('')
const phienThon = (t: string, tien_to = 'ocr_') => props.nc.phien5_tt?.find(p => p.don_vi === t && p.ma.startsWith(tien_to))?.ma
// 14/11/2026: cả xã + ô Kèm đơn ĐKĐĐ → thêm phiên ddk_<thôn> đã xong của các thôn chọn (máy chủ dựng --dot như vậy)
const thonDdk = computed(() => (props.nc.thon5?.ddk ?? []).filter(t => thon.value.includes(t)))
const phienTd = computed(() => (caXa.value
  ? [...thon.value.map(t => phienThon(t)), ...(st.ts.kem_ddk5 ? thonDdk.value.map(t => phienThon(t, 'ddk_')) : [])]
    .filter((x): x is string => !!x)
  : st.ts.phien5 ? [st.ts.phien5] : []))
let henTd: ReturnType<typeof setTimeout> | null = null
let soTd = 0
async function napTd() {
  const ds = phienTd.value
  const n = ++soTd
  if (!ds.length) {
    td.value = null
    return
  }
  try {
    const kq = await api.get<{ phien: TdPhien[]; loi_so?: string }>('/api/luong-ocr/tien-do-ra-soat',
      { phien: ds.join(','), ra_soat: caXa.value ? undefined : st.ts.ra_soat ?? undefined })
    if (n !== soTd) return
    td.value = kq.phien
    loiSo.value = kq.loi_so ?? ''
  } catch {
    if (n === soTd) td.value = null
  }
}
watch(() => [phienTd.value.join(','), st.ts.ra_soat, props.lanNap], () => {
  if (henTd) clearTimeout(henTd)
  henTd = setTimeout(() => { void napTd() }, 250)
}, { immediate: true })
const tenThon = (ma: string) => props.nc.phien5_tt?.find(p => p.ma === ma)?.don_vi || ma
const so = (x: number | undefined) => (x ?? 0).toLocaleString('vi-VN')
const tdOk = computed(() => (td.value ?? []).filter(p => !p.loi))
const tong = computed(() => {
  const c = (k: keyof TdPhien) => tdOk.value.reduce((s, p) => s + Number(p[k] ?? 0), 0)
  return { da: c('da_kiem'), chua: c('chua_kiem'), loai: c('loai_bo'), hs: c('ho_so'), hsChua: c('ho_so_chua_kiem_het'),
    daBg: c('da_ban_giao'), choBg: c('cho_ban_giao'), sua: c('sua_sau_ban_giao') }
})
const coSo = computed(() => tdOk.value.some(p => p.da_ban_giao !== undefined))
const maSua = computed(() => tdOk.value.flatMap(p => p.ma_sua ?? []))

// ---- Bàn giao (14/11/2026, người dùng: "những cái bàn giao rồi thì lần sau không bàn giao nữa"): xuất báo cáo chưa tính là bàn giao — mang
// đi rồi mới bấm Đánh dấu đã bàn giao; lần xuất sau mặc định bỏ hồ sơ đã bàn giao (ô Phạm vi). Sổ ban_giao/so_ban_giao.xlsx — máy và kho Drive.
const PHAM_VI = [
  { label: 'Chỉ hồ sơ chưa bàn giao', value: 'chua-ban-giao' },
  { label: 'Tất cả (xuất lại cả hồ sơ đã bàn giao)', value: 'tat-ca' },
  { label: 'Chỉ hồ sơ sửa sau bàn giao (bản bổ sung)', value: 'sua-sau-ban-giao' },
]
const HELP_PHAM_VI = 'Hồ sơ của báo cáo đã bấm "Đánh dấu đã bàn giao" (bảng Báo cáo đã xuất bên dưới) không xuất lại — báo cáo mới là đợt '
  + 'bàn giao tiếp theo (tên có _dot2, _dot3…). Bản bổ sung: chỉ hồ sơ đã bàn giao mà bảng rà soát sửa sau đó.'
const phamVi = computed({ get: () => st.ts.pham_vi5, set: (x: string) => { st.ts.pham_vi5 = x as typeof st.ts.pham_vi5 } })

interface BaoCaoDong {
  bao_cao: string; ten: string; luc: string; so_ho_so: number | null; so_dong: number | null; pham_vi: string
  ban_giao: { ngay: string; ghi_chu: string; so_ho_so: number } | null
}
const dsBc = ref<BaoCaoDong[]>([])
const dangTaiBc = ref(false)
async function napBc() {
  const ds = phienTd.value
  if (!ds.length) {                                              // kho Drive cũng có sổ bàn giao (14/11/2026 tối)
    dsBc.value = []
    return
  }
  dangTaiBc.value = true
  try {
    const kq = await api.get<{ bao_cao: BaoCaoDong[]; loi_so: string }>('/api/luong-ocr/bao-cao', { phien: ds.join(',') })
    if (ds.join(',') !== phienTd.value.join(',')) return
    dsBc.value = kq.bao_cao
    if (kq.loi_so) loiSo.value = kq.loi_so
  } catch {
    dsBc.value = []
  } finally {
    dangTaiBc.value = false
  }
}
watch(() => [phienTd.value.join(','), props.lanNap, kho.value], () => { void napBc() }, { immediate: true })

const ngayVn = (s: string) => (s ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}` : '')
const gioVn = (s: string) => (s ? `${ngayVn(s)} ${s.slice(11, 16)}` : '')
const NHAN_PHAM_VI: Record<string, string> = { 'chua-ban-giao': '', 'tat-ca': 'tất cả', 'sua-sau-ban-giao': 'bổ sung' }
const COT_BC: Cot<BaoCaoDong>[] = [
  { khoa: 'ten', nhan: 'Báo cáo', lop: 'whitespace-normal' },
  { khoa: 'luc', nhan: 'Xuất lúc', giaTri: b => b.luc },
  { khoa: 'so_ho_so', nhan: 'Hồ sơ', so: true },
  { khoa: 'ban_giao', nhan: 'Bàn giao', giaTri: b => b.ban_giao?.ngay ?? '' },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]

// hộp Đánh dấu đã bàn giao / Bỏ đánh dấu
const hop = ref<{ kieu: 'danh' | 'bo'; bc: BaoCaoDong } | null>(null)
const moHop = computed({ get: () => !!hop.value, set: (x: boolean) => { if (!x) hop.value = null } })
const ngayBg = ref('')
const ghiChuBg = ref('')
const loiHop = ref('')
function moDanhDau(bc: BaoCaoDong) {
  hop.value = { kieu: 'danh', bc }
  ngayBg.value = bc.ban_giao?.ngay || new Date().toLocaleDateString('sv')    // YYYY-MM-DD theo giờ máy
  ghiChuBg.value = bc.ban_giao?.ghi_chu ?? ''
  loiHop.value = ''
}
function moBo(bc: BaoCaoDong) {
  hop.value = { kieu: 'bo', bc }
  loiHop.value = ''
}
const ghiHop = useHanhDong(async () => {
  const h = hop.value
  if (!h) return
  try {
    if (h.kieu === 'danh') {
      const r = await api.post<{ so_ho_so: number }>('/api/luong-ocr/ban-giao', { bao_cao: h.bc.bao_cao, ngay: ngayBg.value || null, ghi_chu: ghiChuBg.value })
      thongBao(`Đã đánh dấu bàn giao ${r.so_ho_so} hồ sơ — lần xuất sau không có lại các hồ sơ này`, 'success')
    } else {
      const r = await api.post<{ so_ho_so: number }>('/api/luong-ocr/bo-ban-giao', { bao_cao: h.bc.bao_cao })
      thongBao(`Đã bỏ đánh dấu bàn giao ${r.so_ho_so} hồ sơ — lần xuất sau có lại các hồ sơ này`)
    }
    hop.value = null
  } catch (e) {
    if (e instanceof LoiApi) {
      loiHop.value = e.loi
      return
    }
    throw e
  }
  await Promise.all([napBc(), napTd()])
})
const thonConChua = computed(() => tdOk.value.filter(p => (p.chua_kiem ?? 0) > 0).map(p => `${tenThon(p.phien)} ${so(p.chua_kiem)}`))
const rsLink = computed(() => trangThai.khoiDong?.trang.find(x => x.ma === 'ra_soat_ocr')?.duong_dan ?? '/ra_soat_ocr')

const CHE_DO_XUAT = ['Chỉ xuất khi mọi dòng đạt chuẩn', 'Tách: dòng chưa đạt sang sheet riêng']
const cheDoXuat = computed({ get: () => CHE_DO_XUAT[st.ts.tach_chua_dat ? 1 : 0]!, set: (x: string) => { st.ts.tach_chua_dat = x.startsWith('Tách') } })
const XUAT = [{ label: 'Không xuất', value: 'khong' }, { label: 'Mỗi hồ sơ một thư mục', value: 'theo-ho-so' },
  { label: 'Chung một thư mục', value: 'chung' }]
const xuat = computed({ get: () => (kho.value ? 'khong' : st.ts.xuat_ho_so), set: (x: string) => { st.ts.xuat_ho_so = x as typeof st.ts.xuat_ho_so } })
const helpXuat = computed(() => 'Chép file GCN, GT của các hồ sơ có trong báo cáo vào thư mục "<tên báo cáo>_ho_so" cạnh file báo cáo (file gốc '
  + 'giữ nguyên). Mỗi hồ sơ một thư mục: thư mục con đặt theo mã hồ sơ (ví dụ "AA 123456"). Chung một thư mục: tên file mở đầu bằng mã hồ '
  + 'sơ, không đè nhau.' + (kho.value ? ' Chưa dùng được trên kho Drive.' : ''))
</script>

<template>
  <div class="flex flex-col gap-3">
    <template v-if="caXa">
      <UAlert v-if="!xong.length" color="warning" variant="subtle"
              :description="khongOcr ? CHUA_OCR_BAN_NAY : CHUA_OCR_CA_XA" />
      <OTruong v-else nhan="Thôn đưa vào báo cáo gom"
               goi-y="Mỗi thôn dùng bảng ra_soat.xlsx của phiên ocr_<thôn>; một thôn → báo cáo của thôn đó, nhiều thôn → một báo cáo gom ở bao_cao_ocr/ của xã">
        <USelectMenu v-model="thon" :items="xong" multiple class="w-full" />
      </OTruong>
      <p v-if="chua.length" class="text-sm text-[var(--gtdd-chu-phu)]">Thôn chưa OCR xong (không có trong báo cáo): {{ chua.join(', ') }}</p>
      <div v-if="(nc.thon5?.ddk ?? []).length && xong.length" class="flex items-center gap-1">
        <UCheckbox v-model="st.ts.kem_ddk5" label="Kèm đơn ĐKĐĐ (chưa có GCN) của thôn chọn" />
        <span class="text-sm text-[var(--gtdd-chu-phu)]">— {{ thonDdk.length ? thonDdk.join(', ') : 'thôn chọn chưa có phiên đơn' }}</span>
        <UTooltip text="Gom cả dòng đơn đăng ký đất đai (phiên ddk_<thôn> đã OCR xong) vào cùng báo cáo; dòng đơn có C CHUACOGIAY_…, AY Loại 5">
          <UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" tabindex="-1" />
        </UTooltip>
      </div>
    </template>
    <template v-else>
      <UAlert v-if="!phien5.length" color="warning" variant="subtle"
              :description="khongOcr ? CHUA_OCR_BAN_NAY : CHUA_OCR_PHIEN" />
      <div v-else class="grid gap-3 md:grid-cols-2">
        <!-- 12/11/2026: nhãn cũ "Phiên OCR đã rà soát" sai — danh sách là mọi phiên Bước 4 đã xong, chưa chắc đã rà soát -->
        <OTruong nhan="Phiên OCR (Bước 4 đã xong)">
          <USelect v-model="phien" :items="luaChonPhien5" :ui="UI_O_PHIEN" class="w-full" />
        </OTruong>
        <OTruong v-if="bang.length" nhan="Bảng rà soát"><USelect v-model="raSoat" :items="bang" class="w-full" /></OTruong>
      </div>
    </template>
    <div class="grid gap-3 md:grid-cols-2">
      <OTruong nhan="Chế độ xuất" goi-y="Đạt chuẩn = Đã kiểm và đủ C, D, I, J. Chế độ tách đưa dòng chưa đạt vào sheet &quot;Chưa đạt chuẩn&quot;.">
        <USelect v-model="cheDoXuat" :items="CHE_DO_XUAT" class="w-full" />
      </OTruong>
      <OTruong nhan="Xuất kèm hồ sơ GCN/GT" :goi-y="helpXuat">
        <USelect v-model="xuat" :items="XUAT" :disabled="kho" class="w-full" />
      </OTruong>
      <OTruong nhan="Phạm vi" :goi-y="HELP_PHAM_VI">
        <USelect v-model="phamVi" :items="PHAM_VI" class="w-full" />
      </OTruong>
    </div>
    <UAlert v-if="loiSo" color="error" variant="subtle" :description="loiSo" />

    <!-- tiến độ rà soát của bảng sẽ xuất (14/11/2026) -->
    <template v-if="td">
      <UAlert v-for="p in td.filter(x => x.loi)" :key="p.phien" color="error" variant="subtle"
              :description="`Bảng rà soát ${tenThon(p.phien)}: ${p.loi}`" />
      <template v-if="tdOk.length">
        <p class="text-sm font-medium">Tiến độ rà soát{{ caXa ? ` · ${tdOk.length} thôn` : tdOk[0]?.bang ? ` · ${tdOk[0].bang}` : '' }}</p>
        <div class="flex flex-wrap gap-2">
          <Metric nhan="Đã kiểm" :gia-tri="so(tong.da)" />
          <Metric nhan="Chưa kiểm" :gia-tri="so(tong.chua)" goi-y="Dòng trạng thái Chưa kiểm hoặc ngoài danh mục — Bước 5 coi là chưa đạt chuẩn" />
          <Metric nhan="Loại bỏ" :gia-tri="so(tong.loai)" goi-y="Không vào báo cáo" />
          <Metric nhan="Hồ sơ chưa kiểm hết" :gia-tri="`${so(tong.hsChua)} / ${so(tong.hs)}`" />
          <template v-if="coSo">
            <Metric nhan="Đã bàn giao" :gia-tri="so(tong.daBg)" goi-y="Hồ sơ có trong sổ bàn giao — không xuất lại (trừ Phạm vi Tất cả)" />
            <Metric nhan="Chờ bàn giao" :gia-tri="so(tong.choBg)" goi-y="Hồ sơ có dòng Đã kiểm, chưa bàn giao — lần xuất tới có các hồ sơ này" />
          </template>
        </div>
        <UAlert v-if="tong.sua && phamVi !== 'sua-sau-ban-giao'" color="warning" variant="subtle"
                :description="`${so(tong.sua)} hồ sơ đã bàn giao bị sửa sau đó trong bảng rà soát (${maSua.slice(0, 10).join(', ')}${maSua.length > 10 ? '…' : ''}) — chọn Phạm vi &quot;Chỉ hồ sơ sửa sau bàn giao&quot; để xuất bản bổ sung.`" />
        <UAlert v-if="tong.chua && !st.ts.tach_chua_dat" color="warning" variant="subtle">
          <template #description>
            Còn {{ so(tong.chua) }} dòng chưa kiểm{{ caXa && thonConChua.length ? ` (${thonConChua.join(', ')})` : '' }} — chế độ
            <strong>Chỉ xuất khi mọi dòng đạt chuẩn</strong> sẽ dừng, không tạo file. Rà soát tiếp ở trang
            <RouterLink :to="rsLink" class="underline">Rà soát OCR</RouterLink>, hoặc chọn chế độ Tách.
          </template>
        </UAlert>
        <p v-else-if="tong.chua" class="text-sm text-[var(--gtdd-chu-phu)]">
          {{ so(tong.chua) }} dòng chưa kiểm sẽ sang sheet "Chưa đạt chuẩn", không vào BIEU 01 và không đánh dấu sổ.
        </p>
        <p v-else class="text-sm text-[var(--gtdd-chu-phu)]">
          Mọi dòng đã kiểm hoặc loại bỏ — dòng đã kiểm mà thiếu C, D, I hay J vẫn là chưa đạt chuẩn.
        </p>
      </template>
    </template>

    <!-- báo cáo đã xuất + bàn giao (14/11/2026; chế độ máy) -->
    <template v-if="dsBc.length || dangTaiBc">
      <p class="text-sm font-medium">Báo cáo đã xuất{{ caXa ? ' (gom nhiều thôn)' : '' }}</p>
      <BangDuLieu :cot="COT_BC" :dong="dsBc" khoa-dong="bao_cao" :nhan-dong="b => b.ten" :dang-tai="dangTaiBc" :co-trang="0" khong-tim>
        <template #o-ten="{ dong }">
          <span>{{ dong.ten }}</span>
          <UBadge v-if="NHAN_PHAM_VI[dong.pham_vi]" :label="NHAN_PHAM_VI[dong.pham_vi]" color="neutral" variant="subtle" size="sm" class="ml-1.5" />
        </template>
        <template #o-luc="{ dong }">{{ gioVn(dong.luc) }}</template>
        <template #o-so_ho_so="{ dong }">{{ dong.so_ho_so ?? '' }}</template>
        <template #o-ban_giao="{ dong }">
          <span v-if="dong.ban_giao" class="text-[var(--ui-success)]">
            Đã bàn giao {{ ngayVn(dong.ban_giao.ngay) }}<span v-if="dong.ban_giao.ghi_chu" class="text-[var(--gtdd-chu-phu)]"> · {{ dong.ban_giao.ghi_chu }}</span>
          </span>
          <span v-else class="text-[var(--gtdd-chu-phu)]">Chưa bàn giao</span>
        </template>
        <template #o-thao_tac="{ dong }">
          <div class="flex justify-end gap-1 whitespace-nowrap">
            <UButton v-if="!dong.ban_giao" label="Đánh dấu đã bàn giao" :icon="bieuTuong('check_circle')" color="neutral" variant="outline" size="xs"
                     :disabled="!dong.so_ho_so" :aria-label="`Đánh dấu đã bàn giao ${dong.ten}`" @click="moDanhDau(dong)" />
            <template v-else>
              <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="ghost" size="xs" :aria-label="`Sửa ngày bàn giao ${dong.ten}`"
                       @click="moDanhDau(dong)" />
              <UButton label="Bỏ đánh dấu" color="neutral" variant="ghost" size="xs" :aria-label="`Bỏ đánh dấu bàn giao ${dong.ten}`"
                       @click="moBo(dong)" />
            </template>
          </div>
        </template>
      </BangDuLieu>
    </template>

    <UModal v-model:open="moHop" :title="hop?.kieu === 'bo' ? 'Bỏ đánh dấu bàn giao?' : 'Đánh dấu đã bàn giao'" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div v-if="hop" class="flex flex-col gap-3">
          <p class="text-sm">
            <strong>{{ hop.bc.ten }}</strong> — {{ hop.bc.so_ho_so ?? '?' }} hồ sơ.
            <template v-if="hop.kieu === 'danh'">Các hồ sơ này vào sổ bàn giao; lần xuất Bước 5 sau không có lại chúng.</template>
            <template v-else>Các hồ sơ này ra khỏi sổ bàn giao; lần xuất Bước 5 sau có lại chúng.</template>
          </p>
          <template v-if="hop.kieu === 'danh'">
            <UFormField label="Ngày bàn giao"><UInput v-model="ngayBg" type="date" class="w-full" /></UFormField>
            <UFormField label="Ghi chú" help="Ví dụ người nhận, nơi nhận (không bắt buộc).">
              <UInput v-model="ghiChuBg" maxlength="300" placeholder="VPĐK" class="w-full" />
            </UFormField>
          </template>
          <UAlert v-if="loiHop" color="error" variant="subtle" :description="loiHop" />
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton :label="hop?.kieu === 'bo' ? 'Bỏ đánh dấu' : 'Đánh dấu đã bàn giao'" :color="hop?.kieu === 'bo' ? 'error' : 'primary'"
                   class="flex-1 justify-center" :loading="ghiHop.dang.value" @click="ghiHop.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="moHop = false" />
        </div>
      </template>
    </UModal>
  </div>
</template>
