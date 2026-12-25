<script setup lang="ts">
// Trang Chạy bước OCR (máy chủ trung tâm): Bước 4 OCR chạy ở MÁY THỢ (máy Windows quản trị có GPU / RapidOCR / 9router đang
// chạy `python -m trung_tam.tho`). Hồ sơ quét chờ OCR nằm trên máy chủ theo đơn vị (thôn) — lên từ trang Tiếp nhận (điện thoại), nút
// Đưa thư mục hồ sơ lên (DuaHoSoQuet.vue) hoặc `day_len --ho-so-quet`. Ô "Chia cho N máy thợ" (trong Tùy chọn): máy chủ chia hồ sơ chưa
// OCR thành lô, mỗi lô một việc cho một máy thợ (trung_tam/may_tho.py xep_ocr).
// 19/11/2026: khung "Bước 4 — OCR hồ sơ quét" có nhãn trạng thái, ô số + câu "lần này OCR …", nút ▶ Chạy, rồi bảng việc ở máy thợ và
// khối Log (nhật ký trực tiếp của việc gần nhất của phiên). Đơn vị OCR = thôn của ngữ cảnh (ô Địa bàn làm việc đầu trang). Bước 5 làm ở
// trang Rà soát OCR (nút Báo cáo Bước 5).
// 28/11/2026 (người dùng: "cải thiện ui ux phần này bỏ cái 4-ocr ở trên đi"): bỏ thanh bước (trang một bước). Khung theo thứ tự làm
// việc: Chế độ (thẻ dưới tiêu đề) → hồ sơ: ô Thôn cần OCR (đổi thôn của ngữ cảnh như ô Địa bàn làm việc — trước: hộp đỏ "Bước 4 cần đơn
// vị OCR …") + nút Đưa thư mục hồ sơ lên cùng hàng, ô số → máy thợ nhận việc, ▶ Chạy + Tùy chọn của lần chạy + lý do khóa ngắn.
// 18/11/2026 (người dùng: "chạy ocr thì giao tiếp với 9router ở máy (chỉ admin thôi)"): Bước 4 gọi model OCR qua 9router nên chỉ QUẢN TRỊ
// VIÊN chạy, ở máy thợ trên máy đang mở app (lệnh ten_may — máy chủ nhắm máy thợ cùng tên máy, kể cả máy thợ chạy bằng Gmail quản trị
// khác: cung_may); dòng MayThoDich hiện máy thợ nhận việc + "9router trên máy này: …". Người khác: không có nút ▶ Chạy ở chế độ OCR, dòng
// "Chạy OCR: nhờ quản trị viên" — vẫn đưa hồ sơ lên (cả file .zip) và Chỉ tạo lại bảng rà soát (không gọi 9router) được.
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { cauKhaiDiaBan, datNguCanh, trangThai } from '../../api/trang-thai'
import { capXaDangChon, nguCanhWeb, nhoThon, web } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { chuThon, chuThonNho } from '../chung/cap-don-vi'
import { chu, ngonNgu } from '../../ngon-ngu'
import LogView from '../chung/LogView.vue'
import Metric from '../chung/Metric.vue'
import NhanTrangThai from '../chung/NhanTrangThai.vue'
import OTruong from '../chung/OTruong.vue'
import DuaHoSoQuet from './DuaHoSoQuet.vue'
import { cauDaXepOcr, dangMo, dsPhienTaoLai, locOcrLai, luuNhatKy, moTa, pdfMoiOcrLai, tinhTrangOcr, WORKERS_TOI_DA, xepOcr, xepTaoLai, type TinhTrangOcr,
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
// nhãn ô thôn theo cấp địa bàn (chuThon): hằng để tests/quet_nhan_vue thấy nhãn
const NHAN_O_THON: Record<string, string> = { Thôn: 'Thôn cần OCR', TDP: 'TDP cần OCR' }
const nhanOThon = computed(() => ngonNgu.value === 'vi'
  ? NHAN_O_THON[chuThon(capXaDangChon())] ?? 'Thôn / TDP cần OCR'
  : chu('cap.thon_can_ocr', { cap: chuThon(capXaDangChon()) }))
const thonNho = computed(() => chuThonNho(capXaDangChon()))    // 'thôn' / 'TDP' theo cấp địa bàn (27/11/2026)
const CAN_THON = computed(() => `Chọn ${thonNho.value} cần OCR.`)
const CHUA_HO_SO = 'Đơn vị chưa có hồ sơ — bấm Đưa thư mục hồ sơ lên.'

// ---- máy thợ trên máy đang mở app + 9router (người không phải quản trị viên: quanTri false → không chạy OCR)
const { tt: ttMay, tenMay, quanTri } = useMayThoCuaToi(true)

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
// ô Thôn cần OCR: cùng danh sách và cùng cách đổi với ô Thôn / TDP của ô Địa bàn làm việc (ChonDiaBanWeb.chonThon)
const dsThon = computed(() => (donVi.value && !web.dsThon.includes(donVi.value) ? [...web.dsThon, donVi.value] : web.dsThon))
function chonThon(gt: unknown) {
  const db = web.dsDiaBan.find(d => d.ma === trangThai.nguCanh?.dia_ban)
  const moi = String(gt ?? '')
  if (!db || !moi || moi === donVi.value) return
  nhoThon(db.ma, moi)
  datNguCanh(nguCanhWeb(db, moi))
}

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
const HELP_EP_DDK = computed(() => `OCR lại mọi hồ sơ đơn của ${thonNho.value} (tốn hạn mức); kết quả cũ được cất lại, không xóa.`)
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
  if (!donVi.value) return CAN_THON.value
  if (!tt.value?.co_ho_so) return CHUA_HO_SO
  return ttMay.value?.dich ? '' : 'Chưa có máy thợ nhận việc trên máy này — xem dòng máy thợ ở trên.'
})
// "chưa có hồ sơ" đã hiện ở khối hồ sơ thì không nhắc lại cạnh nút ▶ Chạy
const lyDoCanhNut = computed(() => (lyDoKhoa.value === CHUA_HO_SO ? '' : lyDoKhoa.value))
const dangGui = computed(() => xep.dang.value || taoLai.dang.value)
function chay() {
  if (cheDo.value === 'tao_lai') void taoLai.chay()
  else void xep.chay()
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- khung Bước 4: chế độ → hồ sơ (thôn + đưa lên) → máy thợ, tùy chọn, ▶ Chạy -->
    <section class="flex flex-col gap-4 rounded-xl border border-[var(--gtdd-vien)] p-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h4 class="min-w-0 text-lg font-semibold">Bước 4 — OCR hồ sơ quét</h4>
        <NhanTrangThai :mau="ttBuoc4.mau" :bt="ttBuoc4.bieu_tuong" :chu="ttBuoc4.chu" class="shrink-0" />
      </div>

      <!-- 1. chế độ: ba thẻ thấy hết một lúc (trước: ô chọn) -->
      <div class="flex flex-wrap items-center gap-2">
        <UTabs v-model="cheDo" :items="luaChonCheDo" :content="false" size="sm" aria-label="Chế độ" />
        <UTooltip :text="HELP_CHE_DO" :content="{ side: 'top' }" class="max-w-sm">
          <UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" tabindex="-1" />
        </UTooltip>
      </div>

      <!-- 2a. Chỉ tạo lại bảng rà soát: phiên -->
      <div v-if="cheDo === 'tao_lai'" class="flex flex-col gap-2">
        <template v-if="dsPhien.length">
          <OTruong nhan="Phiên cần dựng lại bảng rà soát" class="w-full md:w-80">
            <USelect v-model="phienTaoLai" :items="dsPhien" class="w-full" />
          </OTruong>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">Dựng bảng rà soát mới từ kết quả đã OCR, không tốn hạn mức; bảng cũ để nguyên.</p>
        </template>
        <UAlert v-else color="neutral" variant="subtle" description="Địa bàn chưa có phiên OCR nào." />
      </div>

      <!-- 2b. OCR mới / OCR đơn ĐKĐĐ: hồ sơ của thôn (chọn thôn ngay ở đây — cùng ô Địa bàn làm việc đầu trang) -->
      <div v-else class="flex flex-col gap-3">
        <div class="flex flex-wrap items-end gap-3">
          <OTruong :nhan="nhanOThon" class="w-full md:w-80">
            <USelect :model-value="donVi || undefined" :items="dsThon" :placeholder="dsThon.length ? `Chọn ${thonNho}…` : `Địa bàn chưa khai ${thonNho}`"
                     :disabled="!dsThon.length" class="w-full" @update:model-value="chonThon" />
          </OTruong>
          <DuaHoSoQuet :dia-ban-id="diaBanId" @xong="lanNap++" />
        </div>

        <template v-if="donVi && cheDo === 'ddk' && tt">
          <UAlert v-if="!tt.ma_xa" color="error" variant="subtle">
            <template #description>
              Địa bàn chưa khai mã xã (5 chữ số) — {{ cauKhaiDiaBan('ma_xa') }}.
            </template>
          </UAlert>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">
            Mỗi hồ sơ (đơn đã ký + CCCD) là <strong>một thư mục con</strong> của thư mục {{ thonNho }} đưa lên.
          </p>
          <UAlert v-if="tt.so_roi" color="warning" variant="subtle"
                  :description="`${tt.so_roi} file không thuộc thư mục hồ sơ nào sẽ bị bỏ qua: ${(tt.roi ?? []).join(', ')}${(tt.so_roi ?? 0) > 5 ? '…' : ''}`" />
          <template v-if="tt.co_ho_so">
            <div class="flex flex-wrap gap-2">
              <Metric v-for="o in tt.o_so" :key="o.nhan" :nhan="o.nhan" :gia-tri="o.gia_tri" />
            </div>
            <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ tt.cau }}</p>
          </template>
          <p v-else class="text-sm text-[var(--gtdd-chu-phu)]">{{ chuThon(capXaDangChon()) }} chưa có hồ sơ đơn — bấm Đưa thư mục hồ sơ lên.</p>
        </template>

        <template v-else-if="donVi && tt?.co_ho_so">
          <div class="flex flex-wrap gap-2">
            <Metric v-for="o in tt.o_so" :key="o.nhan" :nhan="o.nhan" :gia-tri="o.gia_tri" :goi-y="o.goi_y" />
          </div>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ tt.cau }}</p>
        </template>
        <p v-else-if="donVi && tt" class="text-sm text-[var(--gtdd-chu-phu)]">{{ CHUA_HO_SO }}</p>
      </div>

      <UAlert v-if="loiTt" color="error" variant="subtle" :description="loiTt" />

      <!-- 3. máy thợ nhận việc, ▶ Chạy (khóa kèm lý do ngắn), Tùy chọn của lần chạy -->
      <div class="flex flex-col gap-3 border-t border-[var(--gtdd-vien)] pt-4">
        <MayThoDich v-if="cheDo !== 'tao_lai' && donVi" :tt="ttMay" :ten-may="tenMay" />
        <div class="flex flex-wrap items-center gap-3">
          <span v-if="cheDo !== 'tao_lai' && quanTri === false" class="text-sm text-[var(--gtdd-chu-phu)]">{{ CHU_NHO_QUAN_TRI }}</span>
          <template v-else>
            <UButton label="▶ Chạy" color="primary" size="lg" :disabled="!!lyDoKhoa || quanTri === null && cheDo !== 'tao_lai'" :loading="dangGui"
                     @click="chay" />
            <UPopover v-if="cheDo !== 'tao_lai' && quanTri && donVi">
              <UTooltip text="Tùy chọn của lần chạy này">
                <!-- đang tích Ép chạy lại thì nút nói rõ và tô đậm như trang trên máy -->
                <UButton :label="epLai ? NUT_TUY_CHON_EP : NUT_TUY_CHON" :icon="bieuTuong('tune')" size="lg"
                         :color="epLai ? 'primary' : 'neutral'" :variant="epLai ? 'solid' : 'outline'" />
              </UTooltip>
              <template #content>
                <div class="flex w-96 max-w-[var(--gtdd-tuy-chon-ocr-rong-toi-da)] flex-col gap-3 p-4">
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
                    <UCheckbox v-if="cheDo === 'ddk'" v-model="epLai" :label="`Ép chạy lại: OCR lại tất cả hồ sơ đơn của ${thonNho}`" />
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
            <span v-if="lyDoCanhNut" class="text-sm text-[var(--gtdd-chu-phu)]">{{ lyDoCanhNut }}</span>
          </template>
        </div>
      </div>
    </section>

    <!-- việc ở máy thợ, rồi log của việc gần nhất của phiên đang xem -->
    <ViecMayTho :dia-ban-id="diaBanId" :loai="['ocr']" :lan-nap="lanNap" @ds="d => { dsViec = d }"
                @xong="v => { lanNap++; thongBao(`${moTa(v)}: xong — xem ở trang Rà soát OCR`, 'success') }" />

    <UCollapsible v-model:open="moLog">
      <UButton label="Nhật ký" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
      <template #content>
        <div class="flex flex-col gap-2 pt-2">
          <UAlert v-if="loiNk" color="error" variant="subtle" :description="loiNk" />
          <LogView :dong="nk.dong" :cao="520" :cho-tai="nk.dong.length > 0"
                   :trong="viecPhien ? 'Chưa có log — máy thợ gửi dần vài giây một lần khi chạy.' : '(chưa có)'"
                   :tai-ve="() => luuNhatKy(nk.dong, `ocr_${phienXem}.txt`)" />
        </div>
      </template>
    </UCollapsible>
  </div>
</template>
