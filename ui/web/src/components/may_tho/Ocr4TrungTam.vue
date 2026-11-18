<script setup lang="ts">
// Trang Chạy bước OCR, Nơi làm = Máy chủ trung tâm: Bước 4 OCR chạy ở MÁY THỢ (máy Windows quản trị có GPU / RapidOCR / 9router đang
// chạy `python -m trung_tam.tho`). Hồ sơ quét chờ OCR nằm trên máy chủ theo đơn vị (thôn) — lên từ trang Tiếp nhận (điện thoại), nút
// Đưa thư mục hồ sơ lên (DuaHoSoQuet.vue) hoặc `day_len --ho-so-quet`. Như Bước 4 của trang trên máy (chay_buoc/FormOcr4.vue): ô Chế độ
// (OCR mới / OCR đơn ĐKĐĐ / Chỉ tạo lại bảng rà soát), nút Tùy chọn (Ép chạy lại chỉ khi đã có kết quả, Kể cả hồ sơ đã làm, OCR lại hồ sơ
// chọn), ô số Hồ sơ · Đã OCR · Chưa OCR xong · Đã làm · Chờ OCR và câu "lần này OCR …" — máy chủ tính (GET /ocr/tinh-trang). Đơn vị chọn
// ở ô Đơn vị (mặc định thôn ở đầu trang) hoặc nút Chọn của bảng. Kết quả vào bảng rà soát của phiên ocr_<đơn vị> / ddk_<đơn vị> trên máy
// chủ (trang Rà soát OCR); Bước 5 làm ở trang Rà soát OCR (nút Báo cáo Bước 5). Ô "Chia cho N máy thợ": máy chủ chia hồ sơ chưa OCR
// thành lô, mỗi lô một việc cho một máy thợ (trung_tam/may_tho.py xep_ocr).
// 18/11/2026 (người dùng: "chạy ocr thì giao tiếp với 9router ở máy (chỉ admin thôi)"): Bước 4 gọi model OCR qua 9router nên chỉ QUẢN TRỊ
// VIÊN xếp, và việc chạy ở máy thợ CỦA HỌ — trang gửi tên máy đang mở app (lệnh ten_may) để máy chủ nhắm máy thợ cùng tên máy; dòng
// MayThoDich hiện máy thợ nhận việc + "9router trên máy này: …" (máy thợ báo khi hỏi việc). Người khác: nút Xếp OCR ẩn, dòng "Chạy OCR: nhờ
// quản trị viên" — vẫn đưa hồ sơ lên (cả file .zip) và Chỉ tạo lại bảng rà soát (không gọi 9router) được. Tùy chọn thêm "Hồ sơ xử lý song
// song" (--workers của lần chạy) và "Tự xếp hồ sơ vào thư mục riêng" (bỏ tích = --khong-sap-xep) như trang trên máy.
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { cauKhaiDiaBan, trangThai } from '../../api/trang-thai'
import { bieuTuong } from '../../bieu-tuong'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import Metric from '../chung/Metric.vue'
import OTruong from '../chung/OTruong.vue'
import DuaHoSoQuet from './DuaHoSoQuet.vue'
import { cauDaXepOcr, dsDonViQuet, dsPhienTaoLai, locOcrLai, moTa, pdfMoiOcrLai, tinhTrangOcr, WORKERS_TOI_DA, xepOcr, xepTaoLai, type DonViQuet,
  type TinhTrangOcr } from './may-tho'
import MayThoDich from './MayThoDich.vue'
import { useMayThoCuaToi } from './may-tho-cua-toi'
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

// ---- máy thợ của quản trị viên + 9router (người khác: quanTri false → ẩn nút Xếp OCR)
const { tt: ttMay, tenMay, quanTri } = useMayThoCuaToi()

// ---- bảng đơn vị có hồ sơ quét trên máy chủ
const ds = ref<DonViQuet[]>([])
const dangTai = ref(true)
const loi = ref('')
const lanNap = ref(0)
async function nap() {
  dangTai.value = true
  try {
    ds.value = await dsDonViQuet(props.diaBanId)
    loi.value = ''
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được hồ sơ quét — bấm Đọc lại.'
  } finally {
    dangTai.value = false
  }
  lanNap.value++
}
watch(() => props.diaBanId, () => { ds.value = []; void nap() }, { immediate: true })
const khoa = (d: DonViQuet) => `${d.loai}|${d.don_vi}`

// ---- chế độ, đơn vị, tùy chọn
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
const thonDau = computed(() => trangThai.nguCanh?.tdp ?? '')
const dsDonVi = computed(() => [...new Set([...ds.value.filter(d => d.loai === loai.value).map(d => d.don_vi), ...(thonDau.value ? [thonDau.value] : [])])])
const donVi = ref('')
watch([dsDonVi, thonDau], ([moi], [, thonCu]) => {
  if (thonDau.value && thonDau.value !== thonCu) donVi.value = thonDau.value          // đổi thôn ở đầu trang → theo thôn đó
  else if (!moi.includes(donVi.value)) donVi.value = thonDau.value || moi[0] || ''
}, { immediate: true })
watch(donVi, () => { ocrLai.value = []; epLai.value = false })
function chon(d: DonViQuet) {
  cheDo.value = d.loai === 'ddk' ? 'ddk' : 'moi'
  donVi.value = d.don_vi
}
const dangChon = (d: DonViQuet) => d.don_vi === donVi.value && d.loai === loai.value && cheDo.value !== 'tao_lai'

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

// ---- xếp việc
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

// ---- Chỉ tạo lại bảng rà soát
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
const taoLai = useHanhDong(async () => {
  const r = await xepTaoLai(props.diaBanId, phienTaoLai.value ?? '')
  thongBao(r.daCo ? `${moTa(r.viec)} đang chờ / đang chạy rồi — theo dõi ở bảng dưới` : `Đã xếp ${moTa(r.viec)} cho máy thợ`, r.daCo ? 'info' : 'success')
  lanNap.value++
})

const COT: Cot<DonViQuet>[] = [
  { khoa: 'don_vi', nhan: 'Đơn vị' },
  { khoa: 'loai', nhan: 'Loại', giaTri: d => (d.loai === 'ddk' ? 'Đơn ĐKĐĐ' : 'Hồ sơ GCN') },
  { khoa: 'so_ho_so', nhan: 'Hồ sơ', so: true },
  { khoa: 'so_tep', nhan: 'Tệp', so: true },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]
</script>

<template>
  <div class="flex flex-col gap-4">
    <section class="flex flex-col gap-3 rounded-xl border border-[var(--gtdd-vien)] p-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h4 class="text-lg font-semibold">Bước 4 — OCR ở máy thợ</h4>
        <div class="flex flex-wrap items-center gap-2">
          <DuaHoSoQuet :dia-ban-id="diaBanId" @xong="nap()" />
          <UButton label="Đọc lại" :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" size="xs" :loading="dangTai" @click="nap()" />
        </div>
      </div>
      <p class="text-sm text-[var(--gtdd-chu-phu)]">
        Chọn đơn vị rồi bấm Xếp OCR; kết quả và Bước 5 ở trang <RouterLink to="/ra_soat_ocr" class="underline">Rà soát OCR</RouterLink>.
      </p>

      <div class="flex flex-wrap items-end gap-3">
        <OTruong nhan="Chế độ" :goi-y="HELP_CHE_DO" class="w-72">
          <USelect v-model="cheDo" :items="luaChonCheDo" class="w-full" />
        </OTruong>
        <template v-if="cheDo !== 'tao_lai'">
          <OTruong nhan="Đơn vị" class="w-60">
            <USelect v-model="donVi" :items="dsDonVi" placeholder="Chọn đơn vị…" class="w-full" />
          </OTruong>
          <span v-if="quanTri === false" class="pb-2 text-sm text-[var(--gtdd-chu-phu)]">{{ CHU_NHO_QUAN_TRI }}</span>
          <UPopover v-if="quanTri">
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
          <UButton v-if="quanTri" label="Xếp OCR" :icon="bieuTuong('document_scanner')" color="primary" :loading="xep.dang.value"
                   :disabled="!tt?.co_ho_so || !ttMay?.dich" @click="xep.chay()" />
        </template>
        <template v-else>
          <OTruong v-if="dsPhien.length" nhan="Phiên cần dựng lại bảng rà soát" class="w-72">
            <USelect v-model="phienTaoLai" :items="dsPhien" class="w-full" />
          </OTruong>
          <UButton label="Xếp tạo lại bảng rà soát" :icon="bieuTuong('document_scanner')" color="primary" :loading="taoLai.dang.value"
                   :disabled="!phienTaoLai" @click="taoLai.chay()" />
        </template>
      </div>

      <MayThoDich v-if="cheDo !== 'tao_lai'" :tt="ttMay" :ten-may="tenMay" />
      <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
      <UAlert v-if="loiTt" color="error" variant="subtle" :description="loiTt" />

      <!-- Chỉ tạo lại bảng rà soát -->
      <template v-if="cheDo === 'tao_lai'">
        <p v-if="dsPhien.length" class="text-sm text-[var(--gtdd-chu-phu)]">
          Dựng bảng rà soát mới từ kết quả đã OCR, không tốn hạn mức; bảng cũ để nguyên.
        </p>
        <UAlert v-else color="neutral" variant="subtle" description="Địa bàn chưa có phiên OCR nào." />
      </template>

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

      <BangDuLieu :cot="COT" :dong="ds" :khoa-dong="khoa" :nhan-dong="d => d.don_vi" :dang-tai="dangTai" :co-trang="0" khong-tim
                  trong="Chưa có hồ sơ quét nào chờ OCR.">
        <template #o-thao_tac="{ dong }">
          <div class="flex justify-end">
            <UButton label="Chọn" color="neutral" size="xs" :variant="dangChon(dong) ? 'solid' : 'outline'"
                     :aria-label="`Chọn ${dong.don_vi}`" @click="chon(dong)" />
          </div>
        </template>
      </BangDuLieu>
    </section>
    <ViecMayTho :dia-ban-id="diaBanId" :loai="['ocr']" :lan-nap="lanNap" @xong="v => { void nap(); thongBao(`${moTa(v)}: xong — xem ở trang Rà soát OCR`, 'success') }" />
  </div>
</template>
