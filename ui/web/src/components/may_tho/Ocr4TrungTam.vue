<script setup lang="ts">
// Trang Chạy bước OCR, Nơi làm = Máy chủ trung tâm: Bước 4 OCR chạy ở MÁY THỢ (máy Windows quản trị có GPU / RapidOCR / 9router đang
// chạy `python -m trung_tam.tho`). Hồ sơ quét chờ OCR nằm trên máy chủ theo đơn vị (thôn) — lên từ trang Tiếp nhận (điện thoại), nút
// Đưa thư mục hồ sơ lên (DuaHoSoQuet.vue) hoặc `day_len --ho-so-quet`. Ô "Chia cho N máy thợ" (trong Tùy chọn): máy chủ chia hồ sơ chưa
// OCR thành lô, mỗi lô một việc cho một máy thợ (trung_tam/may_tho.py xep_ocr).
// 19/11/2026 (người dùng xem trang trong app: "phần ocr sao trông như cũ vậy … không giống bản local"): bố cục như trang trên máy
// (chay_buoc/ChayBuoc.vue + FormOcr4.vue) — câu Cả xã khi chưa chọn thôn, thanh bước 4 · OCR → 5 · Báo cáo, khung "Bước 4 — OCR hồ sơ
// quét" có nhãn trạng thái, hàng Chế độ + Tùy chọn + Đưa thư mục hồ sơ lên, ô số + câu "lần này OCR …", nút ▶ Chạy, rồi bảng việc ở máy
// thợ và khối Log (nhật ký trực tiếp của việc gần nhất của phiên). Đơn vị OCR = thôn ở ô Địa bàn làm việc đầu trang như trang trên máy
// (bỏ ô Đơn vị và bảng đơn vị cũ). Bước 5 vẫn làm ở trang Rà soát OCR (nút Báo cáo Bước 5) — bước 5 của thanh chỉ trỏ sang đó.
// 18/11/2026 (người dùng: "chạy ocr thì giao tiếp với 9router ở máy (chỉ admin thôi)"): Bước 4 gọi model OCR qua 9router nên chỉ QUẢN TRỊ
// VIÊN chạy, ở máy thợ trên máy đang mở app (lệnh ten_may — máy chủ nhắm máy thợ cùng tên máy, kể cả máy thợ chạy bằng Gmail quản trị
// khác: cung_may); dòng MayThoDich hiện máy thợ nhận việc + "9router trên máy này: …". Người khác: không có nút ▶ Chạy ở chế độ OCR, dòng
// "Chạy OCR: nhờ quản trị viên" — vẫn đưa hồ sơ lên (cả file .zip) và Chỉ tạo lại bảng rà soát (không gọi 9router) được.
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { cauKhaiDiaBan, trangThai } from '../../api/trang-thai'
import { web } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import LogView from '../chung/LogView.vue'
import Metric from '../chung/Metric.vue'
import NhanTrangThai from '../chung/NhanTrangThai.vue'
import OTruong from '../chung/OTruong.vue'
import ThanhBuoc from '../chung/ThanhBuoc.vue'
import type { BuocThanh } from '../chung/thanh-buoc'
import DuaHoSoQuet from './DuaHoSoQuet.vue'
import { cauDaXepOcr, dangMo, dsPhienTaoLai, locOcrLai, moTa, pdfMoiOcrLai, tinhTrangOcr, WORKERS_TOI_DA, xepOcr, xepTaoLai, type TinhTrangOcr,
  type ViecTho } from './may-tho'
import MayThoDich from './MayThoDich.vue'
import { useMayThoCuaToi } from './may-tho-cua-toi'
import { useNhatKyViec } from './nhat-ky-viec'
import ViecMayTho from './ViecMayTho.vue'

const props = defineProps<{ diaBanId: number }>()

const CHE_DO4 = [
  { value: 'moi', label: 'OCR mới', mo_ta: 'Chỉ OCR hồ sơ chưa OCR (tốn hạn mức); chỉnh sửa cũ giữ nguyên.' },
  { value: 'ddk', label: 'OCR đơn ĐKĐĐ (chưa có GCN)', mo_ta: 'Đơn đã ký + CCCD của thửa chưa có GCN, mỗi hồ sơ một thư mục con.' },
  { value: 'tao_lai', label: 'Chỉ tạo lại bảng rà soát', mo_ta: 'Không OCR: dựng lại bảng rà soát từ kết quả đã có.' },
] as const
type CheDo = (typeof CHE_DO4)[number]['value']
const HELP_CHE_DO = CHE_DO4.map(c => `${c.label}: ${c.mo_ta}`).join(' · ')
const luaChonCheDo = CHE_DO4.map(c => ({ label: c.label, value: c.value }))
// nhãn nút Tùy chọn của hai chế độ (hằng: tests/quet_nhan_vue không đọc chuỗi trong :label="biểu thức")
const NUT_TUY_CHON = 'Tùy chọn'
const NUT_TUY_CHON_EP = 'Tùy chọn · ép chạy lại'
const HELP_OCR_LAI = 'Chỉ OCR lại hồ sơ chọn (tốn hạn mức): dòng cũ chưa rà soát đặt Loại bỏ, dòng đã rà soát giữ để so.'
const HELP_WORKERS = 'Số hồ sơ máy thợ OCR cùng lúc ở lần chạy này. Mỗi hồ sơ gửi 4 trang cùng lúc; 9router báo 429 thì giảm.'
const HELP_SAP_XEP = 'PDF rời trong thư mục của đơn vị được chuyển vào <Mã>/ (giữ tên, không ghi đè) và ảnh của từng <Mã>/ ghép thành PDF trước khi OCR'
const CHU_NHO_QUAN_TRI = 'Chạy OCR: nhờ quản trị viên'
const CAN_THON = 'Bước 4 cần đơn vị OCR — chọn một thôn để OCR ở ô Địa bàn làm việc đầu trang'

// ---- máy thợ trên máy đang mở app + 9router (người không phải quản trị viên: quanTri false → không chạy OCR)
const { tt: ttMay, tenMay, quanTri } = useMayThoCuaToi(true)

// ---- thanh bước
const buoc = ref(4)
const lanNap = ref(0)

// ---- chế độ, đơn vị (= thôn ở đầu trang), tùy chọn
const cheDoChon = ref<CheDo>('moi')
const epLai = ref(false)
const keCa = ref(false)
const soMay = ref(1)
const workers = ref<number | null>(null)          // null: máy thợ tự đặt (--workers của nó)
const sapXep = ref(true)
const ocrLai = ref<string[]>([])
// đổi chế độ thì bỏ tích Ép chạy lại: ô tích ở chế độ này không lặng lẽ đi theo sang chế độ kia (như trang trên máy)
const cheDo = computed({ get: () => cheDoChon.value, set: (x: CheDo) => { cheDoChon.value = x; epLai.value = false } })
const loai = computed<'gcn' | 'ddk'>(() => (cheDo.value === 'ddk' ? 'ddk' : 'gcn'))
const donVi = computed(() => trangThai.nguCanh?.tdp ?? '')
watch(donVi, () => { ocrLai.value = []; epLai.value = false })

// ---- tình trạng đơn vị (máy chủ tính như trang trên máy)
const tt = ref<TinhTrangOcr | null>(null)
const phienDonVi = ref('')                     // phiên của đơn vị vừa xem ở chế độ OCR mới / đơn ĐKĐĐ — lên đầu ô Phiên cần dựng lại
const loiTt = ref('')
let henTt: ReturnType<typeof setTimeout> | null = null
let luotTt = 0
async function napTt() {
  const l = ++luotTt
  if (cheDo.value === 'tao_lai' || !donVi.value) {
    tt.value = null
    loiTt.value = ''
    return
  }
  try {
    const kq = await tinhTrangOcr(props.diaBanId, { don_vi: donVi.value, loai: loai.value, ghi_de: epLai.value, ke_ca_da_lam: keCa.value,
      ocr_lai: loai.value === 'gcn' && !epLai.value ? ocrLai.value : [] })
    if (l !== luotTt) return
    tt.value = kq
    phienDonVi.value = kq.phien
    loiTt.value = ''
    if (!kq.co_the_ep && epLai.value) epLai.value = false
    const con = locOcrLai(ocrLai.value, kq)
    if (con.length !== ocrLai.value.length) ocrLai.value = con
  } catch (e) {
    if (l !== luotTt) return
    tt.value = null
    loiTt.value = e instanceof LoiApi ? e.loi : 'Không đọc được hồ sơ của đơn vị.'
  }
}
watch(() => [props.diaBanId, cheDo.value, donVi.value, epLai.value, keCa.value, ocrLai.value.join(','), lanNap.value], () => {
  if (henTt) clearTimeout(henTt)
  henTt = setTimeout(() => { void napTt() }, 200)
}, { immediate: true })

const maOcrLai = computed(() => tt.value?.ma_ocr_lai ?? [])
const pdfMoiLai = computed(() => pdfMoiOcrLai(tt.value))
function chonPdfMoi() {
  ocrLai.value = [...new Set([...ocrLai.value, ...pdfMoiLai.value])]
}
const HELP_EP = 'OCR lại mọi hồ sơ của đơn vị (tốn hạn mức); kết quả và bảng rà soát cũ được cất lại, không xóa.'
const HELP_EP_DDK = 'OCR lại mọi hồ sơ đơn của thôn (tốn hạn mức); kết quả cũ được cất lại, không xóa.'
const HELP_KE_CA = 'Tích để OCR cả hồ sơ có trong danh sách đã làm'

// ---- Chỉ tạo lại bảng rà soát: phiên
const dsPhien = ref<string[]>([])
const phienTaoLai = ref<string | undefined>(undefined)
async function napPhien() {
  try {
    dsPhien.value = await dsPhienTaoLai(props.diaBanId, phienDonVi.value ? [phienDonVi.value] : [])
  } catch {
    dsPhien.value = []
  }
  if (!phienTaoLai.value || !dsPhien.value.includes(phienTaoLai.value)) phienTaoLai.value = dsPhien.value[0]
}
watch(() => [cheDo.value, props.diaBanId, lanNap.value], () => { if (cheDo.value === 'tao_lai') void napPhien() }, { immediate: true })

// ---- việc ở máy thợ của phiên đang xem (bảng việc phát `ds` mỗi lượt đọc, mới nhất trước) → nhãn trạng thái + khối Log
const dsViec = ref<ViecTho[]>([])
const phienXem = computed(() => (cheDo.value === 'tao_lai' ? phienTaoLai.value ?? '' : tt.value?.phien ?? ''))
const viecPhien = computed(() => (phienXem.value ? dsViec.value.find(v => v.tham_so?.ma_phien === phienXem.value) ?? null : null))
const dangChay = computed(() => !!viecPhien.value && dangMo(viecPhien.value))
const soO = (nhan: string) => tt.value?.o_so?.find(o => o.nhan === nhan)?.gia_tri ?? 0
// màu / biểu tượng / chữ như tien_trinh.TRANG_THAI_BUOC của trang trên máy
const TRANG_THAI = {
  chay: { mau: 'orange', bieu_tuong: 'timelapse', chu: 'Đang chạy ở máy thợ' },
  xong: { mau: 'green', bieu_tuong: 'check_circle', chu: 'Đã có kết quả' },
  dang: { mau: 'orange', bieu_tuong: 'timelapse', chu: 'Dở dang' },
  chua: { mau: 'gray', bieu_tuong: 'radio_button_unchecked', chu: 'Chưa chạy' },
}
const ttBuoc4 = computed(() => {
  if (dangChay.value) return TRANG_THAI.chay
  if (cheDo.value === 'tao_lai') return viecPhien.value?.trang_thai === 'xong' ? TRANG_THAI.xong : TRANG_THAI.chua
  const daOcr = soO('Đã OCR')
  return daOcr && !soO('Chờ OCR') ? TRANG_THAI.xong : daOcr ? TRANG_THAI.dang : TRANG_THAI.chua
})
const buocDs = computed<BuocThanh[]>(() => [
  { so: 4, ten: 'OCR', ...ttBuoc4.value },
  { so: 5, ten: 'Báo cáo', mau: 'gray', bieu_tuong: 'checklist', chu: 'Làm ở trang Rà soát OCR' },
])

const { nk, loi: loiNk } = useNhatKyViec(() => viecPhien.value)
const moLog = ref(false)
watch(() => [viecPhien.value?.id, dangChay.value], () => { if (dangChay.value) moLog.value = true })

// ---- ▶ Chạy
const xep = useHanhDong(async () => {
  const r = await xepOcr(props.diaBanId, { don_vi: donVi.value, loai: loai.value, ghi_de: epLai.value, ke_ca_da_lam: keCa.value,
    so_may: epLai.value || ocrLai.value.length || loai.value === 'ddk' ? 1 : soMay.value,
    ten_may: tenMay.value || undefined, workers: workers.value ?? undefined, ...(loai.value === 'gcn' && !sapXep.value ? { sap_xep: false } : {}),
    ...(loai.value === 'gcn' && !epLai.value && ocrLai.value.length ? { ocr_lai: ocrLai.value } : {}) })
  thongBao(cauDaXepOcr(r), r.daCo ? 'info' : 'success')
  epLai.value = false
  ocrLai.value = []
  lanNap.value++
})
const taoLai = useHanhDong(async () => {
  const r = await xepTaoLai(props.diaBanId, phienTaoLai.value ?? '')
  thongBao(r.daCo ? `${moTa(r.viec)} đang chờ / đang chạy rồi — theo dõi ở bảng dưới` : `Đã xếp ${moTa(r.viec)} cho máy thợ`, r.daCo ? 'info' : 'success')
  lanNap.value++
})
const lyDoKhoa = computed(() => {
  if (dangChay.value) return 'Phiên này đang có việc ở máy thợ — chờ xong hoặc hủy ở bảng dưới.'
  if (cheDo.value === 'tao_lai') return phienTaoLai.value ? '' : 'Địa bàn chưa có phiên OCR nào.'
  if (!donVi.value) return CAN_THON
  if (!tt.value?.co_ho_so) return 'Đơn vị chưa có hồ sơ — bấm Đưa thư mục hồ sơ lên.'
  return ttMay.value?.dich ? '' : 'Chưa có máy thợ nhận việc trên máy này — xem dòng máy thợ ở trên.'
})
const dangGui = computed(() => xep.dang.value || taoLai.dang.value)
function chay() {
  if (cheDo.value === 'tao_lai') void taoLai.chay()
  else void xep.chay()
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- 1. hàng ngữ cảnh: chưa chọn thôn → cả xã (như trang trên máy) -->
    <p v-if="!donVi" class="text-sm">
      <strong>Cả xã</strong><template v-if="web.dsThon.length"> — {{ web.dsThon.length }} thôn: {{ web.dsThon.join(', ') }}</template>.
      OCR theo từng thôn (chọn thôn ở ô Địa bàn làm việc đầu trang); báo cáo gom nhiều thôn ở trang
      <RouterLink to="/ra_soat_ocr" class="underline">Rà soát OCR</RouterLink>.
    </p>

    <!-- 2. thanh bước -->
    <ThanhBuoc v-model="buoc" :buoc="buocDs" />

    <!-- 3. khung tham số -->
    <section v-if="buoc === 4" class="flex flex-col gap-4 rounded-xl border border-[var(--gtdd-vien)] p-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h4 class="min-w-0 text-lg font-semibold">Bước 4 — OCR hồ sơ quét</h4>
        <NhanTrangThai :mau="ttBuoc4.mau" :bt="ttBuoc4.bieu_tuong" :chu="ttBuoc4.chu" class="shrink-0" />
      </div>

      <div class="flex flex-wrap items-end gap-3">
        <OTruong nhan="Chế độ" :goi-y="HELP_CHE_DO" class="w-72">
          <USelect v-model="cheDo" :items="luaChonCheDo" class="w-full" />
        </OTruong>
        <OTruong v-if="cheDo === 'tao_lai' && dsPhien.length" nhan="Phiên cần dựng lại bảng rà soát" class="w-72">
          <USelect v-model="phienTaoLai" :items="dsPhien" class="w-full" />
        </OTruong>
        <UPopover v-if="cheDo !== 'tao_lai' && quanTri && donVi">
          <UTooltip text="Tùy chọn">
            <!-- đang tích Ép chạy lại thì nút nói rõ và tô đậm như trang trên máy -->
            <UButton :label="epLai ? NUT_TUY_CHON_EP : NUT_TUY_CHON" :icon="bieuTuong('tune')"
                     :color="epLai ? 'primary' : 'neutral'" :variant="epLai ? 'solid' : 'outline'" />
          </UTooltip>
          <template #content>
            <div class="flex w-96 max-w-[90vw] flex-col gap-3 p-4">
              <OTruong nhan="Hồ sơ xử lý song song" :goi-y="HELP_WORKERS">
                <div class="flex items-center gap-3">
                  <USlider :model-value="workers ?? 4" :min="1" :max="WORKERS_TOI_DA" class="flex-1" aria-label="Hồ sơ xử lý song song"
                           @update:model-value="(x?: number) => { workers = x ?? null }" />
                  <span class="w-20 text-right text-sm">{{ workers ?? 'theo máy thợ' }}</span>
                </div>
              </OTruong>
              <div v-if="cheDo === 'moi'" class="flex items-center gap-1">
                <UCheckbox v-model="sapXep" label="Tự xếp hồ sơ vào thư mục riêng" />
                <UTooltip :text="HELP_SAP_XEP"><UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" tabindex="-1" /></UTooltip>
              </div>
              <div v-if="tt?.co_the_ep" class="flex items-center gap-1">
                <UCheckbox v-if="cheDo === 'ddk'" v-model="epLai" label="Ép chạy lại: OCR lại tất cả hồ sơ đơn của thôn" />
                <UCheckbox v-else v-model="epLai" label="Ép chạy lại: OCR lại tất cả hồ sơ của đơn vị" />
                <UTooltip :text="cheDo === 'ddk' ? HELP_EP_DDK : HELP_EP"><UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" tabindex="-1" /></UTooltip>
              </div>
              <p v-else class="text-sm text-[var(--gtdd-chu-phu)]">Chưa có kết quả để chạy lại.</p>
              <template v-if="cheDo === 'moi'">
                <div v-if="tt?.da_lam?.co" class="flex items-center gap-1">
                  <UCheckbox v-model="keCa" label="Kể cả hồ sơ đã làm (Biểu 1)" />
                  <UTooltip :text="HELP_KE_CA"><UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" tabindex="-1" /></UTooltip>
                </div>
                <OTruong v-if="maOcrLai.length && !epLai" nhan="OCR lại hồ sơ chọn" :goi-y="HELP_OCR_LAI">
                  <USelectMenu v-model="ocrLai" :items="maOcrLai" multiple placeholder="Chọn hồ sơ đã OCR…" class="w-full" />
                  <UButton v-if="pdfMoiLai.length" :label="`Chọn ${pdfMoiLai.length} hồ sơ có PDF mới`" color="neutral" variant="link" size="xs"
                           class="px-0" @click="chonPdfMoi" />
                </OTruong>
                <UTooltip text="Chia đều hồ sơ chưa OCR cho các máy thợ">
                  <div class="flex items-center gap-2 text-sm">
                    <span>Chia cho</span>
                    <UInputNumber v-model="soMay" :min="1" :max="8" class="w-24" :disabled="epLai || ocrLai.length > 0" aria-label="Số máy thợ chia việc" />
                    <span>máy thợ</span>
                  </div>
                </UTooltip>
              </template>
            </div>
          </template>
        </UPopover>
        <DuaHoSoQuet v-if="cheDo !== 'tao_lai'" :dia-ban-id="diaBanId" @xong="lanNap++" />
      </div>

      <!-- Chỉ tạo lại bảng rà soát -->
      <template v-if="cheDo === 'tao_lai'">
        <p v-if="dsPhien.length" class="text-sm text-[var(--gtdd-chu-phu)]">
          Dựng bảng rà soát mới từ kết quả đã OCR, không tốn hạn mức; bảng cũ để nguyên.
        </p>
        <UAlert v-else color="neutral" variant="subtle" description="Địa bàn chưa có phiên OCR nào." />
      </template>

      <UAlert v-else-if="!donVi" color="error" variant="subtle" :description="CAN_THON" />

      <!-- OCR đơn ĐKĐĐ -->
      <template v-else-if="cheDo === 'ddk' && tt">
        <UAlert v-if="!tt.ma_xa" color="error" variant="subtle">
          <template #description>
            Địa bàn chưa khai mã xã (5 chữ số) — {{ cauKhaiDiaBan('ma_xa') }}.
          </template>
        </UAlert>
        <p class="text-sm text-[var(--gtdd-chu-phu)]">
          Mỗi hồ sơ (đơn đã ký + CCCD) là <strong>một thư mục con</strong> của thư mục thôn đưa lên.
        </p>
        <UAlert v-if="tt.so_roi" color="warning" variant="subtle"
                :description="`${tt.so_roi} file không thuộc thư mục hồ sơ nào sẽ bị bỏ qua: ${(tt.roi ?? []).join(', ')}${(tt.so_roi ?? 0) > 5 ? '…' : ''}`" />
        <template v-if="tt.co_ho_so">
          <div class="flex flex-wrap gap-2">
            <Metric v-for="o in tt.o_so" :key="o.nhan" :nhan="o.nhan" :gia-tri="o.gia_tri" />
          </div>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ tt.cau }}</p>
        </template>
        <UAlert v-else color="neutral" variant="subtle" :icon="bieuTuong('folder')"
                description="Thôn chưa có hồ sơ đơn — bấm Đưa thư mục hồ sơ lên." />
      </template>

      <!-- OCR mới -->
      <template v-else-if="tt">
        <template v-if="tt.co_ho_so">
          <div class="flex flex-wrap gap-2">
            <Metric v-for="o in tt.o_so" :key="o.nhan" :nhan="o.nhan" :gia-tri="o.gia_tri" :goi-y="o.goi_y" />
          </div>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ tt.cau }}</p>
        </template>
        <UAlert v-else color="neutral" variant="subtle" :icon="bieuTuong('attach_file')"
                description="Đơn vị chưa có hồ sơ — bấm Đưa thư mục hồ sơ lên." />
      </template>

      <UAlert v-if="loiTt" color="error" variant="subtle" :description="loiTt" />
      <MayThoDich v-if="cheDo !== 'tao_lai' && donVi" :tt="ttMay" :ten-may="tenMay" />
      <div>
        <span v-if="cheDo !== 'tao_lai' && quanTri === false" class="text-sm text-[var(--gtdd-chu-phu)]">{{ CHU_NHO_QUAN_TRI }}</span>
        <UTooltip v-else :text="lyDoKhoa" :disabled="!lyDoKhoa">
          <UButton label="▶ Chạy" color="primary" size="lg" :disabled="!!lyDoKhoa || quanTri === null && cheDo !== 'tao_lai'" :loading="dangGui"
                   @click="chay" />
        </UTooltip>
      </div>
    </section>

    <!-- Bước 5: làm ở trang Rà soát OCR -->
    <section v-else class="flex flex-col gap-4 rounded-xl border border-[var(--gtdd-vien)] p-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h4 class="min-w-0 text-lg font-semibold">Bước 5 — Báo cáo Excel</h4>
        <NhanTrangThai mau="gray" bt="checklist" chu="Làm ở trang Rà soát OCR" class="shrink-0" />
      </div>
      <p class="text-sm text-[var(--gtdd-chu-phu)]">
        Trên máy chủ trung tâm, báo cáo Bước 5 xuất từ bảng rà soát: mở phiên ở trang Rà soát OCR rồi bấm nút Báo cáo Bước 5 (gom cả xã,
        kèm đơn ĐKĐĐ, xuất kèm hồ sơ ở cùng hộp).
      </p>
      <div>
        <UButton label="Mở Rà soát OCR" :icon="bieuTuong('fact_check')" color="primary" to="/ra_soat_ocr" />
      </div>
    </section>

    <!-- 4. việc ở máy thợ -->
    <ViecMayTho :dia-ban-id="diaBanId" :loai="['ocr']" :lan-nap="lanNap" @ds="d => { dsViec = d }"
                @xong="v => { lanNap++; thongBao(`${moTa(v)}: xong — xem ở trang Rà soát OCR`, 'success') }" />

    <!-- 5. log của việc gần nhất của phiên đang xem -->
    <UCollapsible v-model:open="moLog">
      <UButton label="Log" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
      <template #content>
        <div class="flex flex-col gap-2 pt-2">
          <UAlert v-if="loiNk" color="error" variant="subtle" :description="loiNk" />
          <LogView :dong="nk.dong" :cao="520" :cho-tai="nk.dong.length > 0"
                   :trong="viecPhien ? 'Chưa có log — máy thợ gửi dần vài giây một lần khi chạy.' : '(chưa có)'" />
        </div>
      </template>
    </UCollapsible>
  </div>
</template>
