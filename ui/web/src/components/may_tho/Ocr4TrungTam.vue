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
import { CAO_LOG_VIEC } from '../../kich-thuoc'
import { SO_MAY_OCR_TOI_DA, WORKERS_OCR_MAC_DINH } from '../../gioi-han'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { cauKhaiDiaBan, datNguCanh, trangThai } from '../../api/trang-thai'
import { capXaDangChon, nguCanhWeb, nhoThon, web } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { chuThon, chuThonNho } from '../chung/cap-don-vi'
import { chu } from '../../ngon-ngu'
import LogView from '../chung/LogView.vue'
import Metric from '../chung/Metric.vue'
import NhanTrangThai from '../chung/NhanTrangThai.vue'
import OTruong from '../chung/OTruong.vue'
import DuaHoSoQuet from './DuaHoSoQuet.vue'
import { cauDaXepOcr, dangMo, dsPhienTaoLai, locOcrLai, luuNhatKy, moTa, pdfMoiOcrLai, tinhTrangOcr, WORKERS_TOI_DA, xepOcr, xepTaoLai, type TinhTrangOcr,
  type ViecTho } from './may-tho'
import MayThoDich from './MayThoDich.vue'
import { nhanCauOcr4, nhanGoiYOcr4, nhanOSoOcr4 } from './nhan-ocr4'
import { useMayThoCuaToi } from './may-tho-cua-toi'
import { useNhatKyViec } from './nhat-ky-viec'
import ViecMayTho from './ViecMayTho.vue'
import { TRE_NAP_GON_MS } from '../../thoi-gian'

const props = defineProps<{ diaBanId: number }>()

const CHE_DO4 = [
  { value: 'moi', khoa: 'ocr4.che_moi', khoa_mo_ta: 'ocr4.che_moi_mo_ta' },
  { value: 'ddk', khoa: 'ocr4.che_ddk', khoa_mo_ta: 'ocr4.che_ddk_mo_ta' },
  { value: 'tao_lai', khoa: 'ocr4.che_tao_lai', khoa_mo_ta: 'ocr4.che_tao_lai_mo_ta' },
] as const
type CheDo = (typeof CHE_DO4)[number]['value']
const HELP_CHE_DO = computed(() => CHE_DO4.map(c => `${chu(c.khoa)}: ${chu(c.khoa_mo_ta)}`).join(' · '))
const luaChonCheDo = computed(() => CHE_DO4.map(c => ({ label: chu(c.khoa), value: c.value })))
// nhãn nút Tùy chọn của hai chế độ (hằng: tests/quet_nhan_vue không đọc chuỗi trong :label="biểu thức")
const NUT_TUY_CHON = computed(() => chu('ocr4.tuy_chon'))
const NUT_TUY_CHON_EP = computed(() => chu('ocr4.tuy_chon_ep'))
const HELP_OCR_LAI = computed(() => chu('ocr4.giup_ocr_lai'))
const HELP_WORKERS = computed(() => chu('ocr4.giup_workers'))
const HELP_SAP_XEP = computed(() => chu('ocr4.giup_sap_xep'))
const CHU_NHO_QUAN_TRI = computed(() => chu('ocr4.nho_quan_tri'))
// nhãn ô thôn theo cấp địa bàn (chuThon): hằng để tests/quet_nhan_vue thấy nhãn
const nhanOThon = computed(() => chu('cap.thon_can_ocr', { cap: chuThon(capXaDangChon()) }))
const thonNho = computed(() => chuThonNho(capXaDangChon()))    // 'thôn' / 'TDP' theo cấp địa bàn (27/11/2026)
const CAN_THON = computed(() => chu('ocr4.can_thon', { cap: thonNho.value }))
const CHUA_HO_SO = computed(() => chu('ocr4.chua_ho_so'))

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
    loiTt.value = e instanceof LoiApi ? e.loi : chu('ocr4.loi_doc_ho_so')
  }
}
watch(() => [props.diaBanId, cheDo.value, donVi.value, epLai.value, keCa.value, ocrLai.value.join(','), lanNap.value], () => {
  if (henTt) clearTimeout(henTt)
  henTt = setTimeout(() => { void napTt() }, TRE_NAP_GON_MS)
}, { immediate: true })

const maOcrLai = computed(() => tt.value?.ma_ocr_lai ?? [])
const pdfMoiLai = computed(() => pdfMoiOcrLai(tt.value))
function chonPdfMoi() {
  ocrLai.value = [...new Set([...ocrLai.value, ...pdfMoiLai.value])]
}
const HELP_EP = computed(() => chu('ocr4.giup_ep'))
const HELP_EP_DDK = computed(() => chu('ocr4.giup_ep_ddk', { cap: thonNho.value }))
const HELP_KE_CA = computed(() => chu('ocr4.giup_ke_ca'))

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
// màu / biểu tượng / chữ như tien_trinh.STAGE_STATUS_STYLES của trang trên máy
const TRANG_THAI = computed(() => ({
  chay: { mau: 'orange', bieu_tuong: 'timelapse', chu: chu('ocr4.tt_chay') },
  xong: { mau: 'green', bieu_tuong: 'check_circle', chu: chu('ocr4.tt_xong') },
  dang: { mau: 'orange', bieu_tuong: 'timelapse', chu: chu('ocr4.tt_dang') },
  chua: { mau: 'gray', bieu_tuong: 'radio_button_unchecked', chu: chu('ocr4.tt_chua') },
}))
const ttBuoc4 = computed(() => {
  if (dangChay.value) return TRANG_THAI.value.chay
  if (cheDo.value === 'tao_lai') return viecPhien.value?.trang_thai === 'xong' ? TRANG_THAI.value.xong : TRANG_THAI.value.chua
  const daOcr = soO('Đã OCR')
  return daOcr && !soO('Chờ OCR') ? TRANG_THAI.value.xong : daOcr ? TRANG_THAI.value.dang : TRANG_THAI.value.chua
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
  thongBao(r.daCo ? chu('ocr4.da_co_cho', { ten: moTa(r.viec) }) : chu('ocr4.da_xep', { ten: moTa(r.viec) }), r.daCo ? 'info' : 'success')
  lanNap.value++
})
const lyDoKhoa = computed(() => {
  if (dangChay.value) return chu('ocr4.khoa_dang_chay')
  if (cheDo.value === 'tao_lai') return phienTaoLai.value ? '' : chu('ocr4.khoa_chua_phien')
  if (!donVi.value) return CAN_THON.value
  if (!tt.value?.co_ho_so) return CHUA_HO_SO.value
  return ttMay.value?.dich ? '' : chu('ocr4.khoa_chua_may')
})
// "chưa có hồ sơ" đã hiện ở khối hồ sơ thì không nhắc lại cạnh nút ▶ Chạy
const lyDoCanhNut = computed(() => (lyDoKhoa.value === CHUA_HO_SO.value ? '' : lyDoKhoa.value))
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
        <h4 class="min-w-0 text-lg font-semibold">{{ chu('ocr4.tieu_de') }}</h4>
        <NhanTrangThai :mau="ttBuoc4.mau" :bt="ttBuoc4.bieu_tuong" :chu="ttBuoc4.chu" class="shrink-0" />
      </div>

      <!-- 1. chế độ: ba thẻ thấy hết một lúc (trước: ô chọn) -->
      <div class="flex flex-wrap items-center gap-2">
        <UTabs v-model="cheDo" :items="luaChonCheDo" :content="false" size="sm" :aria-label="chu('ocr4.che_do')" />
        <UTooltip :text="HELP_CHE_DO" :content="{ side: 'top' }" class="max-w-sm">
          <UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" tabindex="-1" />
        </UTooltip>
      </div>

      <!-- 2a. Chỉ tạo lại bảng rà soát: phiên -->
      <div v-if="cheDo === 'tao_lai'" class="flex flex-col gap-2">
        <template v-if="dsPhien.length">
          <OTruong :nhan="chu('ocr4.phien_dung_lai')" class="w-full md:w-80">
            <USelect v-model="phienTaoLai" :items="dsPhien" class="w-full" />
          </OTruong>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('ocr4.dung_lai_mo_ta') }}</p>
        </template>
        <UAlert v-else color="neutral" variant="subtle" :description="chu('ocr4.khoa_chua_phien')" />
      </div>

      <!-- 2b. OCR mới / OCR đơn ĐKĐĐ: hồ sơ của thôn (chọn thôn ngay ở đây — cùng ô Địa bàn làm việc đầu trang) -->
      <div v-else class="flex flex-col gap-3">
        <div class="flex flex-wrap items-end gap-3">
          <OTruong :nhan="nhanOThon" class="w-full md:w-80">
            <USelect :model-value="donVi || undefined" :items="dsThon" :placeholder="dsThon.length ? chu('ocr4.chon_thon', { cap: thonNho }) : chu('ocr4.chua_khai_thon', { cap: thonNho })"
                     :disabled="!dsThon.length" class="w-full" @update:model-value="chonThon" />
          </OTruong>
          <DuaHoSoQuet :dia-ban-id="diaBanId" @xong="lanNap++" />
        </div>

        <template v-if="donVi && cheDo === 'ddk' && tt">
          <UAlert v-if="!tt.ma_xa" color="error" variant="subtle">
            <template #description>
              {{ chu('ocr4.chua_ma_xa', { cau: cauKhaiDiaBan('ma_xa') }) }}
            </template>
          </UAlert>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">
            {{ chu('ocr4.moi_ho_so_truoc') }}<strong>{{ chu('ocr4.mot_thu_muc_con') }}</strong>{{ chu('ocr4.moi_ho_so_sau', { cap: thonNho }) }}
          </p>
          <UAlert v-if="tt.so_roi" color="warning" variant="subtle"
                  :description="chu('ocr4.file_roi', { n: tt.so_roi, ds: (tt.roi ?? []).join(', '), them: (tt.so_roi ?? 0) > 5 ? '…' : '' })" />
          <template v-if="tt.co_ho_so">
            <div class="flex flex-wrap gap-2">
              <Metric v-for="o in tt.o_so" :key="o.nhan" :nhan="nhanOSoOcr4(o.nhan)" :gia-tri="o.gia_tri" />
            </div>
            <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ nhanCauOcr4(tt.cau, capXaDangChon()) }}</p>
          </template>
          <p v-else class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('ocr4.chua_ho_so_don', { cap: chuThon(capXaDangChon()) }) }}</p>
        </template>

        <template v-else-if="donVi && tt?.co_ho_so">
          <div class="flex flex-wrap gap-2">
            <Metric v-for="o in tt.o_so" :key="o.nhan" :nhan="nhanOSoOcr4(o.nhan)" :gia-tri="o.gia_tri" :goi-y="o.goi_y ? nhanGoiYOcr4(o.goi_y) : o.goi_y" />
          </div>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ nhanCauOcr4(tt.cau, capXaDangChon()) }}</p>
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
            <UButton :label="chu('ocr4.chay')" color="primary" size="lg" :disabled="!!lyDoKhoa || quanTri === null && cheDo !== 'tao_lai'" :loading="dangGui"
                     @click="chay" />
            <UPopover v-if="cheDo !== 'tao_lai' && quanTri && donVi">
              <UTooltip :text="chu('ocr4.tuy_chon_lan_chay')">
                <!-- đang tích Ép chạy lại thì nút nói rõ và tô đậm như trang trên máy -->
                <UButton :label="epLai ? NUT_TUY_CHON_EP : NUT_TUY_CHON" :icon="bieuTuong('tune')" size="lg"
                         :color="epLai ? 'primary' : 'neutral'" :variant="epLai ? 'solid' : 'outline'" />
              </UTooltip>
              <template #content>
                <div class="flex w-96 max-w-[var(--gtdd-tuy-chon-ocr-rong-toi-da)] flex-col gap-3 p-4">
                  <OTruong :nhan="chu('ocr4.song_song')" :goi-y="HELP_WORKERS">
                    <div class="flex items-center gap-3">
                      <USlider :model-value="workers ?? WORKERS_OCR_MAC_DINH" :min="1" :max="WORKERS_TOI_DA" class="flex-1"  :aria-label="chu('ocr4.song_song')"
                               @update:model-value="(x?: number) => { workers = x ?? null }" />
                      <span class="w-20 text-right text-sm">{{ workers ?? chu('ocr4.theo_may_tho') }}</span>
                    </div>
                  </OTruong>
                  <div v-if="cheDo === 'moi'" class="flex items-center gap-1">
                    <UCheckbox v-model="sapXep" :label="chu('ocr4.tu_xep')" />
                    <UTooltip :text="HELP_SAP_XEP"><UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" tabindex="-1" /></UTooltip>
                  </div>
                  <div v-if="tt?.co_the_ep" class="flex items-center gap-1">
                    <UCheckbox v-if="cheDo === 'ddk'" v-model="epLai" :label="chu('ocr4.ep_ddk', { cap: thonNho })" />
                    <UCheckbox v-else v-model="epLai" :label="chu('ocr4.ep_don_vi')" />
                    <UTooltip :text="cheDo === 'ddk' ? HELP_EP_DDK : HELP_EP"><UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" tabindex="-1" /></UTooltip>
                  </div>
                  <p v-else class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('ocr4.chua_kq_chay_lai') }}</p>
                  <template v-if="cheDo === 'moi'">
                    <div v-if="tt?.da_lam?.co" class="flex items-center gap-1">
                      <UCheckbox v-model="keCa" :label="chu('ocr4.ke_ca_da_lam')" />
                      <UTooltip :text="HELP_KE_CA"><UIcon :name="bieuTuong('help')" class="size-4 text-[var(--gtdd-chu-phu)]" tabindex="-1" /></UTooltip>
                    </div>
                    <OTruong v-if="maOcrLai.length && !epLai" :nhan="chu('ocr4.ocr_lai_chon')" :goi-y="HELP_OCR_LAI">
                      <USelectMenu v-model="ocrLai" :items="maOcrLai" multiple :placeholder="chu('ocr4.chon_da_ocr')" class="w-full" />
                      <UButton v-if="pdfMoiLai.length" :label="chu('ocr4.chon_pdf_moi', { n: pdfMoiLai.length })" color="neutral" variant="link" size="xs"
                               class="px-0" @click="chonPdfMoi" />
                    </OTruong>
                    <UTooltip :text="chu('ocr4.chia_goi_y')">
                      <div class="flex items-center gap-2 text-sm">
                        <span>{{ chu('ocr4.chia_cho') }}</span>
                        <UInputNumber v-model="soMay" :min="1" :max="SO_MAY_OCR_TOI_DA" class="w-24" :disabled="epLai || ocrLai.length > 0" :aria-label="chu('ocr4.so_may_aria')" />
                        <span>{{ chu('ocr4.may_tho') }}</span>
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
                @xong="v => { lanNap++; thongBao(chu('ocr4.xong_ra_soat', { ten: moTa(v) }), 'success') }" />

    <UCollapsible v-model:open="moLog">
      <UButton :label="chu('ocr4.nhat_ky')" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
      <template #content>
        <div class="flex flex-col gap-2 pt-2">
          <UAlert v-if="loiNk" color="error" variant="subtle" :description="loiNk" />
          <LogView :dong="nk.dong" :cao="CAO_LOG_VIEC" :cho-tai="nk.dong.length > 0"
                   :trong="viecPhien ? chu('ocr4.nk_trong_chay') : chu('ocr4.nk_chua_co')"
                   :tai-ve="() => luuNhatKy(nk.dong, `ocr_${phienXem}.txt`)" />
        </div>
      </template>
    </UCollapsible>
  </div>
</template>
