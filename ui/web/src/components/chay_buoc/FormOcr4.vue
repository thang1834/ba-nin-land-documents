<script setup lang="ts">
// Bước 4 trang Chạy bước OCR (03 mục 3.6): ô Chế độ (OCR mới / OCR đơn ĐKĐĐ / Chỉ tạo lại bảng rà soát) cùng hàng với nút 📎 tải hồ sơ
// (Chọn File / Chọn Thư mục) và nút Tùy chọn; ô số Hồ sơ · Đã OCR · Chưa OCR xong · Đã làm · Chờ OCR và câu "lần này OCR …". Máy chủ kẹp /
// bỏ cờ lúc chạy (workers, Ép chạy lại, Kể cả hồ sơ đã làm) — ở đây chỉ hiện đúng ô.
import { computed, ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import { cauKhaiDiaBan } from '../../api/trang-thai'
import type { TepChon } from '../../api/tai-len'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import Metric from '../chung/Metric.vue'
import OTruong from '../chung/OTruong.vue'
import Uploader from '../chung/Uploader.vue'
import KetQuaTaiLen from './KetQuaTaiLen.vue'
import type { KetQuaTaiLenHoSo, NguCanhTrang, OSo } from './kieu'
import { chuanTdp, trangThaiLuong } from './trang-thai'

const props = defineProps<{ nc: NguCanhTrang; lanNap: number }>()
const emit = defineEmits<{ taiLen: []; dangTai: [dang: boolean] }>()

const CHE_DO4 = [
  { value: 'moi', label: 'OCR mới', mo_ta: 'Chỉ OCR hồ sơ chưa OCR của đơn vị (đọc bằng AI, tốn hạn mức); dòng mới nối vào bảng rà soát, chỉnh sửa cũ giữ nguyên.' },
  { value: 'ddk', label: 'OCR đơn ĐKĐĐ (chưa có GCN)', mo_ta: 'Đơn đăng ký đất đai đã ký + CCCD của thửa chưa có GCN, mỗi hồ sơ một thư mục con trong '
    + 'dau_vao/bieu_mau_da_ky/<thôn>/; máy đọc tờ / thửa trên đơn, đặt mã CHUACOGIAY_<mã xã>_<tờ>_<thửa>, phiên ddk_<thôn> riêng.' },
  { value: 'tao_lai', label: 'Chỉ tạo lại bảng rà soát', mo_ta: 'Không OCR: dựng bảng rà soát mới từ kết quả đã có của một phiên (bảng hỏng, lỡ xóa).' },
] as const
const HELP_CHE_DO = CHE_DO4.map(c => `${c.label}: ${c.mo_ta}`).join(' · ')

const st = trangThaiLuong('ocr')
const v = useViec()
const kho = computed(() => props.nc.che_do === 'drive')
const dv = computed(() => props.nc.don_vi?.ten ?? '')
const caXa = computed(() => !!props.nc.don_vi?.ca_xa)
const soNhan = computed(() => props.nc.so_nhan_cpu ?? 1)
const workers = computed({ get: () => st.ts.workers ?? soNhan.value, set: (x: number) => { st.ts.workers = x } })
// đổi chế độ thì bỏ tích Ép chạy lại: ô tích ở chế độ này không lặng lẽ đi theo sang chế độ kia (12/11/2026)
const cheDo = computed({ get: () => st.ts.che_do4, set: (x: string) => { st.ts.che_do4 = x as typeof st.ts.che_do4; st.ts.ghi_de = false } })
const luaChonCheDo = CHE_DO4.map(c => ({ label: c.label, value: c.value }))
// nhãn nút Tùy chọn của hai chế độ (hằng: tests/quet_nhan_vue không đọc chuỗi trong :label="biểu thức")
const NUT_TUY_CHON = 'Tùy chọn'
const NUT_TUY_CHON_EP = 'Tùy chọn · ép chạy lại'

// ---- OCR mới: hồ sơ của đơn vị
interface HoSoDonVi {
  ca_xa?: boolean; co_ho_so?: boolean | null; co_the_ep?: boolean; o_so?: OSo[]; cau?: string; loi_kho?: string
  da_lam?: { co: boolean; ten: string; canh_bao: string }
  ma_ocr_lai?: string[]; ma_pdf_moi?: string[]
}
const hs = ref<HoSoDonVi | null>(null)
let henHs: ReturnType<typeof setTimeout> | null = null
async function napHoSo() {
  if (st.ts.che_do4 !== 'moi' || caXa.value) {
    hs.value = null
    return
  }
  try {
    hs.value = await api.get<HoSoDonVi>('/api/luong-ocr/ho-so-don-vi', { ghi_de: st.ts.ghi_de, ke_ca_da_lam: st.ts.ke_ca_da_lam,
      workers: st.ts.workers ?? undefined, ocr_lai: st.ts.ocr_lai.length ? st.ts.ocr_lai.join(',') : undefined })
    if (!hs.value.co_the_ep && st.ts.ghi_de) st.ts.ghi_de = false
    const duoc = new Set(hs.value.ma_ocr_lai ?? [])                         // hồ sơ chọn không còn OCR lại được (đã đổi thôn, vừa OCR) → bỏ
    if (st.ts.ocr_lai.some(m => !duoc.has(m))) st.ts.ocr_lai = st.ts.ocr_lai.filter(m => duoc.has(m))
  } catch (e) {
    hs.value = e instanceof LoiApi ? { loi_kho: e.loi } : null
  }
}

// ---- OCR đơn ĐKĐĐ
interface DonDkdd {
  ca_xa?: boolean; kho?: boolean; ma_xa?: string; phien?: string; co_the_ep?: boolean; so_roi?: number; roi?: string[]; thu_muc?: string
  co_ho_so?: boolean; o_so?: OSo[]; cau?: string
}
const ddk = ref<DonDkdd | null>(null)
async function napDdk() {
  if (st.ts.che_do4 !== 'ddk') {
    ddk.value = null
    return
  }
  try {
    ddk.value = await api.get<DonDkdd>('/api/luong-ocr/don-dkdd', { ghi_de: st.ts.ghi_de })
  } catch {
    ddk.value = null
  }
}
watch(() => [st.ts.che_do4, st.ts.ghi_de, st.ts.ke_ca_da_lam, st.ts.workers, st.ts.ocr_lai.join(','), props.lanNap, dv.value], () => {
  if (henHs) clearTimeout(henHs)
  henHs = setTimeout(() => { void napHoSo(); void napDdk() }, 200)
}, { immediate: true })

// ---- Chỉ tạo lại bảng rà soát
const phienTaoLai = computed(() => props.nc.phien_tao_lai ?? [])
watch(phienTaoLai, ds => {
  if (!st.ts.phien_tao_lai || !ds.includes(st.ts.phien_tao_lai)) st.ts.phien_tao_lai = ds[0] ?? null
}, { immediate: true })
const phienTl = computed({ get: () => st.ts.phien_tao_lai ?? undefined, set: (x: string | undefined) => { st.ts.phien_tao_lai = x ?? null } })

// ---- 📎 tải hồ sơ
const khoaTai = computed(() => {
  const t = v.tt
  const b = t?.buoc
  if (!t?.dang_chay || !b || (b.so !== 0 && b.so !== 4) || !b.don_vi || chuanTdp(b.don_vi) !== chuanTdp(dv.value)) return ''
  return `Bước ${b.so} đang chạy cho đơn vị ${dv.value} — chờ xong rồi mới tải thêm: script đã liệt kê hồ sơ, file tải vào giữa chừng không được tính.`
})
const acceptHoSo = computed(() => (kho.value ? '.pdf,.zip' : '.pdf,.zip,.jpg,.jpeg,.png,.tif,.tiff'))
const kqTai = ref<KetQuaTaiLenHoSo | null>(null)
const quaLon = ref<string[]>([])
const loiTai = ref('')
function batDauTai() {
  kqTai.value = null
  quaLon.value = []
  loiTai.value = ''
}
function xongTai(ds: unknown[], lon: TepChon[]) {
  const kq = ds as KetQuaTaiLenHoSo[]
  const hoSo = [...new Set(kq.flatMap(x => x.ho_so))].sort((a, b) => a.localeCompare(b, 'vi', { sensitivity: 'base' }))
  kqTai.value = { don_vi: kq[0]?.don_vi ?? dv.value, ghep: kq.flatMap(x => x.ghep), so_file: kq.reduce((s, x) => s + x.so_file, 0),
    ho_so: hoSo, da_ocr_tu_truoc: [...new Set(kq.flatMap(x => x.da_ocr_tu_truoc))], bo: kq.flatMap(x => x.bo) }
  quaLon.value = lon.map(t => t.duongDan)
  emit('taiLen')
}
function loiTaiLen(e: LoiApi) {
  loiTai.value = e.loi
}

// ---- Tùy chọn
const coTheEp = computed(() => (st.ts.che_do4 === 'ddk' ? !!ddk.value?.co_the_ep : !!hs.value?.co_the_ep))
const phien = computed(() => props.nc.don_vi?.phien ?? '')
const helpEp = computed(() => `Dời kết quả OCR cũ của phiên ${phien.value} vào dot/${phien.value}/_cu_<thời gian>/`
  + (kho.value ? ' ngay trên Drive' : '') + ' (kể cả bảng rà soát đã kiểm — không xóa, bỏ tay khi chắc không cần) rồi OCR lại mọi hồ sơ của '
  + 'đơn vị, cả hồ sơ đã OCR ở phiên cũ theo ngày (phiên cũ để nguyên). Tốn hạn mức. Không đụng kết quả Bước 1 và Bước 3.')
const helpEpDdk = computed(() => `Dời kết quả cũ của phiên ${ddk.value?.phien ?? ''} vào dot/${ddk.value?.phien ?? ''}/_cu_<thời gian>/ (kể cả bảng `
  + 'rà soát đã kiểm — không xóa) rồi OCR lại mọi hồ sơ đơn của thôn. Tốn hạn mức.')
const helpSapXep = computed(() => 'PDF rời trong thư mục của đơn vị được chuyển vào <Mã>/ (giữ tên, không ghi đè; "GCN.pdf" trong <Mã>/ đổi tên '
  + 'thành "<Mã> - GCN.pdf") trước khi OCR' + (kho.value ? ' (ngay trên kho)' : '; ảnh của từng <Mã>/ được ghép thành PDF'))
const helpKeCa = computed(() => `Mặc định hồ sơ có mã trong danh sách đã làm của địa bàn (${hs.value?.da_lam?.ten ?? ''}, dòng *Đã làm* ở `
  + 'thanh bên) không OCR; tích để OCR cả chúng.')
const engine = computed({ get: () => st.ts.engine, set: (x: string) => { st.ts.engine = x as typeof st.ts.engine } })
// OCR lại hồ sơ chọn (14/11/2026): thay Ép chạy lại cả thôn khi chỉ vài hồ sơ đọc sai / có PDF mới — chỉ hồ sơ đã OCR ở phiên của đơn vị
const HELP_OCR_LAI = 'Chỉ các hồ sơ chọn được OCR lại (tốn hạn mức cho chúng): kết quả cũ dời vào _cu_<thời gian>/, dòng cũ chưa rà soát đặt '
  + 'Loại bỏ, dòng đã rà soát giữ nguyên để so với dòng mới ở trang Rà soát OCR; hồ sơ khác không đụng. Chỉ cho lần bấm ▶ Chạy này.'
const maOcrLai = computed(() => hs.value?.ma_ocr_lai ?? [])
const pdfMoiLai = computed(() => (hs.value?.ma_pdf_moi ?? []).filter(m => maOcrLai.value.includes(m)))
const ocrLai = computed({ get: () => st.ts.ocr_lai, set: (x: string[]) => { st.ts.ocr_lai = x } })
function chonPdfMoi() {
  st.ts.ocr_lai = [...new Set([...st.ts.ocr_lai, ...pdfMoiLai.value])]
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="flex flex-wrap items-end gap-3">
      <OTruong nhan="Chế độ" :goi-y="HELP_CHE_DO" class="w-72">
        <USelect v-model="cheDo" :items="luaChonCheDo" class="w-full" />
      </OTruong>
      <template v-if="st.ts.che_do4 === 'moi' && !caXa">
        <Uploader url="/api/luong-ocr/tai-len-ho-so" :accept="acceptHoSo" :khoa="khoaTai"
                  :goi-y="`Tải lên ${kho ? 'kho ' : ''}hồ sơ đơn vị ${dv}`" :cau-dang="`Đang tải {n} file${kho ? ' lên kho' : ''}…`"
                  @bat-dau="batDauTai" @xong="xongTai" @loi="loiTaiLen" @dang-tai="emit('dangTai', $event)" />
        <UPopover>
          <UTooltip text="Số hồ sơ xử lý song song, tự xếp hồ sơ vào thư mục, ép chạy lại">
            <UButton :label="st.ts.ghi_de ? NUT_TUY_CHON_EP : NUT_TUY_CHON" :icon="bieuTuong('tune')"
                     :color="st.ts.ghi_de ? 'primary' : 'neutral'" :variant="st.ts.ghi_de ? 'solid' : 'outline'" />
          </UTooltip>
          <template #content>
            <div class="flex w-96 max-w-[90vw] flex-col gap-3 p-4">
              <OTruong v-if="soNhan > 1" nhan="Hồ sơ xử lý song song"
                       goi-y="Mặc định = số nhân CPU. Mỗi hồ sơ gửi 4 trang cùng lúc; 9router báo 429 thì giảm.">
                <div class="flex items-center gap-3"><USlider v-model="workers" :min="1" :max="soNhan" class="flex-1" /><span class="w-6 text-right">{{ workers }}</span></div>
              </OTruong>
              <p v-else class="text-sm text-[var(--gtdd-chu-phu)]">Máy 1 nhân: xử lý 1 hồ sơ một lúc.</p>
              <div class="flex items-center gap-1">
                <UCheckbox v-model="st.ts.sap_xep" label="Tự xếp hồ sơ vào thư mục riêng" />
                <UTooltip :text="helpSapXep"><UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" tabindex="-1" /></UTooltip>
              </div>
              <OTruong v-if="nc.tesseract_bat" nhan="Engine">
                <URadioGroup v-model="engine" :items="['llm', 'tesseract']" orientation="horizontal" />
              </OTruong>
              <div v-if="coTheEp" class="flex items-center gap-1">
                <UCheckbox v-model="st.ts.ghi_de" label="Ép chạy lại: OCR lại tất cả hồ sơ của đơn vị" />
                <UTooltip :text="helpEp"><UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" tabindex="-1" /></UTooltip>
              </div>
              <div v-if="hs?.da_lam?.co" class="flex items-center gap-1">
                <UCheckbox v-model="st.ts.ke_ca_da_lam" label="Kể cả hồ sơ đã làm (Biểu 1)" />
                <UTooltip :text="helpKeCa"><UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" tabindex="-1" /></UTooltip>
              </div>
              <p v-else-if="hs?.da_lam?.canh_bao" class="text-sm text-[var(--gtdd-chu-phu)]">⚠ {{ hs.da_lam.canh_bao }}</p>
              <OTruong v-if="maOcrLai.length && !st.ts.ghi_de" nhan="OCR lại hồ sơ chọn" :goi-y="HELP_OCR_LAI">
                <USelectMenu v-model="ocrLai" :items="maOcrLai" multiple placeholder="Chọn hồ sơ đã OCR…" class="w-full" />
                <UButton v-if="pdfMoiLai.length" :label="`Chọn ${pdfMoiLai.length} hồ sơ có PDF mới`" color="neutral" variant="link" size="xs"
                         class="px-0" @click="chonPdfMoi" />
              </OTruong>
            </div>
          </template>
        </UPopover>
      </template>
      <UPopover v-else-if="st.ts.che_do4 === 'ddk' && ddk && !ddk.ca_xa && !ddk.kho">
        <UTooltip text="Ép chạy lại">
          <!-- đang tích Ép chạy lại thì nút nói rõ và tô đậm như chế độ OCR mới (12/11/2026) -->
          <UButton :label="st.ts.ghi_de ? NUT_TUY_CHON_EP : NUT_TUY_CHON" :icon="bieuTuong('tune')"
                   :color="st.ts.ghi_de ? 'primary' : 'neutral'" :variant="st.ts.ghi_de ? 'solid' : 'outline'" />
        </UTooltip>
        <template #content>
          <div class="flex w-96 max-w-[90vw] flex-col gap-3 p-4">
            <div v-if="ddk.co_the_ep" class="flex items-center gap-1">
              <UCheckbox v-model="st.ts.ghi_de" label="Ép chạy lại: OCR lại tất cả hồ sơ đơn của thôn" />
              <UTooltip :text="helpEpDdk"><UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" tabindex="-1" /></UTooltip>
            </div>
            <p v-else class="text-sm text-[var(--gtdd-chu-phu)]">Chưa có kết quả để chạy lại.</p>
          </div>
        </template>
      </UPopover>
      <OTruong v-else-if="st.ts.che_do4 === 'tao_lai' && phienTaoLai.length" nhan="Phiên cần dựng lại bảng rà soát" class="w-72">
        <USelect v-model="phienTl" :items="phienTaoLai" class="w-full" />
      </OTruong>
    </div>

    <!-- OCR mới -->
    <template v-if="st.ts.che_do4 === 'moi'">
      <p v-if="khoaTai" class="text-sm text-[var(--gtdd-chu-phu)]">{{ khoaTai }}</p>
      <UAlert v-if="loiTai" color="error" variant="subtle" :description="loiTai" />
      <KetQuaTaiLen v-if="kqTai" :kq="kqTai" :qua-lon="quaLon" />
      <UAlert v-if="caXa && nc.chua_chia_thon" color="warning" variant="subtle">
        <template #description>
          {{ nc.chua_chia_thon }} hồ sơ chưa chia vào thôn (trong <code>dau_vao/ho_so_quet/{{ dv }}/</code>) — chuyển vào
          <code>dau_vao/ho_so_quet/&lt;Thôn&gt;/</code> rồi OCR theo thôn.
        </template>
      </UAlert>
      <template v-else-if="hs && !caXa">
        <UAlert v-if="hs.co_ho_so === null" color="error" variant="subtle" :description="`Kho Drive: ${hs.loi_kho}`" />
        <template v-else-if="hs.co_ho_so">
          <div class="flex flex-wrap gap-2">
            <Metric v-for="o in hs.o_so" :key="o.nhan" :nhan="o.nhan" :gia-tri="o.gia_tri" :goi-y="o.goi_y" />
          </div>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ hs.cau }}</p>
        </template>
        <UAlert v-else color="neutral" variant="subtle" :icon="bieuTuong('attach_file')"
                description="Đơn vị chưa có hồ sơ — bấm 📎 cạnh ô Chế độ để tải lên." />
      </template>
    </template>

    <!-- OCR đơn ĐKĐĐ -->
    <template v-else-if="st.ts.che_do4 === 'ddk' && ddk">
      <UAlert v-if="ddk.ca_xa" color="warning" variant="subtle">
        <template #description>
          Chọn một thôn ở ô Địa bàn làm việc đầu trang — đơn đăng ký cũng OCR theo từng thôn (<code>dau_vao/bieu_mau_da_ky/&lt;Thôn&gt;/</code>).
        </template>
      </UAlert>
      <UAlert v-else-if="ddk.kho" color="error" variant="subtle" description="OCR đơn đăng ký chưa chạy được trên kho Drive — chạy trên máy." />
      <template v-else>
        <UAlert v-if="!ddk.ma_xa" color="error" variant="subtle">
          <template #description>
            Địa bàn chưa khai mã xã — {{ cauKhaiDiaBan('ma_xa') }}
            (5 chữ số, Cẩm Lý <code>07519</code>). Mã hồ sơ <code>CHUACOGIAY_&lt;mã xã&gt;_&lt;tờ&gt;_&lt;thửa&gt;</code> cần mã này.
          </template>
        </UAlert>
        <p class="text-sm text-[var(--gtdd-chu-phu)]">
          Đặt mỗi hồ sơ (đơn đã ký + CCCD, PDF hoặc ảnh, tên file tùy ý) vào <strong>một thư mục con</strong> trong <code>{{ ddk.thu_muc }}</code>
          — máy đọc tờ / thửa trên đơn, đổi tên thư mục và file thành <code>CHUACOGIAY_{{ ddk.ma_xa || '<mã xã>' }}_&lt;tờ&gt;_&lt;thửa&gt;</code>;
          kết quả ở phiên <code>{{ ddk.phien }}</code>.
        </p>
        <UAlert v-if="ddk.so_roi" color="warning" variant="subtle"
                :description="`${ddk.so_roi} file nằm rời ngay trong thư mục thôn (không thuộc hồ sơ nào) sẽ bị bỏ qua: ${(ddk.roi ?? []).join(', ')}${(ddk.so_roi ?? 0) > 5 ? '…' : ''}`" />
        <template v-if="ddk.co_ho_so">
          <div class="flex flex-wrap gap-2">
            <Metric v-for="o in ddk.o_so" :key="o.nhan" :nhan="o.nhan" :gia-tri="o.gia_tri" />
          </div>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ ddk.cau }}</p>
        </template>
        <UAlert v-else color="neutral" variant="subtle" :icon="bieuTuong('folder')"
                description="Thôn chưa có hồ sơ đơn — chép thư mục hồ sơ vào thư mục trên rồi bấm ▶ Chạy." />
      </template>
    </template>
  </div>
</template>
