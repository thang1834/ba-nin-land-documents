<script setup lang="ts">
// Thân chung hai trang Chạy bước Excel ('/') và Chạy bước OCR (/luong_ocr) — 03-chay-buoc.md mục 3, phần "Bổ sung sau soát" mục D.
// Máy chủ: ui/api/routers/luong_excel.py, luong_ocr.py, ui/api/chay_buoc.py. Thứ tự từ trên xuống: hàng ngữ cảnh (↻ Đọc lại kho, lỗi kho;
// Excel: mã phiên; OCR: cả xã / đơn vị trùng mã phiên) → thanh bước → khung đang chạy (việc của luồng này) hoặc câu trỏ trang kia → khung
// tham số (tiêu đề + nhãn trạng thái, ô của bước, lỗi dựng lệnh, cảnh báo, ▶ Chạy) → khung kết quả lần chạy gần nhất → khối Log.
// Máy chủ tự dựng lệnh và kiểm lại mọi điều kiện lúc bấm; trang chỉ gửi lựa chọn (tên file, mã phiên…) và hiện câu máy chủ trả.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, laCong, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { cauKhaiDiaBan, trangThai } from '../../api/trang-thai'
import { capNhatViec, useViec, type TrangThaiViec } from '../../api/viec'
import BlockedPageNotice from '../chung/BlockedPageNotice.vue'
import HopThongBao from '../chung/HopThongBao.vue'
import JobPanel from '../chung/JobPanel.vue'
import KhungCho from '../chung/KhungCho.vue'
import NhanTrangThai from '../chung/NhanTrangThai.vue'
import OTruong from '../chung/OTruong.vue'
import ThanhBuoc from '../chung/ThanhBuoc.vue'
import FormExcel from './FormExcel.vue'
import FormOcr4 from './FormOcr4.vue'
import FormOcr5 from './FormOcr5.vue'
import KetQuaChay from './KetQuaChay.vue'
import KhoiLog from './KhoiLog.vue'
import type { BuocNC, KiemLenh, NguCanhTrang, TtPhien } from './kieu'
import { mucPhien, UI_O_PHIEN } from './nhan-phien'
import { KHAC, MOI, trangThaiLuong, type Luong } from './trang-thai'

const props = defineProps<{ luong: Luong }>()

const HELP_PHIEN = 'Một mã phiên dùng chung cho các bước của luồng này; mỗi tổ dân phố một phiên. Mọi kết quả nằm trong dot/<mã phiên>/. '
  + 'Chọn phiên đã có hoặc đặt mã mới.'
const HELP_MA_MOI = 'Chữ, số, gạch dưới/gạch ngang; không dùng / \\ : (ngày gõ 29-10). Phiên đã có của luồng này thì chọn ở ô Mã phiên đang '
  + 'làm. Mặc định phien_<ngày>. Luồng hồ sơ quét không dùng mã này: mỗi đơn vị OCR có phiên riêng ocr_<đơn vị>, hai luồng không đè '
  + 'kết quả của nhau'
const CANH_BAO_DUNG = 'Dừng sẽ giết cả tiến trình con. Bước 4 dừng giữa chừng: bấm ▶ Chạy (OCR mới) lần nữa — chỉ hồ sơ chưa có kết quả '
  + 'hoặc chưa OCR xong (kể cả hồ sơ đang OCR lại dở) được OCR; dòng mới đánh số tiếp, không trùng dòng cũ.'
const TEN_TRANG: Record<Luong, string> = { excel: 'Chạy bước Excel', ocr: 'Chạy bước OCR' }
const DUONG_TRANG: Record<Luong, string> = { excel: '/', ocr: '/luong_ocr' }

const goc = computed(() => (props.luong === 'excel' ? '/api/luong-excel' : '/api/luong-ocr'))
const st = trangThaiLuong(props.luong)
const cong = ref<LoiApi | null>(null)
const nc = ref<NguCanhTrang | null>(null)
const ttPhien = ref<TtPhien | null>(null)
const kiem = ref<KiemLenh | null>(null)
const loiKiem = ref('')
const ketNoi = ref<{ ok: boolean; cau: string } | null>(null)
const canhBaoChay = ref('')
const lanNap = ref(0)
const dangTai = ref(false)                                       // 📎 / ⬆ đang tải lên: không chạy bước (máy chủ cũng khóa — 423)

const v = useViec(() => { void napLai(true) })
const kho = computed(() => nc.value?.che_do === 'drive')

// ---------------------------------------------------------------------------------------------------- ngữ cảnh
// 12/11/2026: ô Mã phiên mới để trống (kể cả chỉ có khoảng trắng) → mã gợi ý phien_<hôm nay>; ô nay rỗng thật, mã gợi ý là chữ mờ của ô
const maPhien = computed(() => (st.chonPhien === MOI ? st.maMoi.trim() || nc.value?.ma_phien_goi_y || '' : st.chonPhien))
const loiMa = computed(() => (props.luong === 'excel' ? ttPhien.value?.loi_ma ?? '' : ''))
const donVi = computed(() => nc.value?.don_vi)
const dungTrang = computed(() => !!(props.luong === 'ocr' ? donVi.value?.loi : loiMa.value))
// 14/11/2026: luồng OCR — trạng thái mỗi bước theo phiên đang xem (Bước 4: ocr_<đơn vị> / ddk_<đơn vị> / phiên Chỉ tạo lại bảng theo ô
// Chế độ; Bước 5: phiên ở ô Phiên OCR), lấy trong nc.buoc_phien; thiếu thì như cũ (phiên ocr_<đơn vị>)
function phienBuoc(so: number): string | null | undefined {
  const t = st.ts
  if (so === 4) return t.che_do4 === 'ddk' ? nc.value?.don_vi?.phien_ddk : t.che_do4 === 'tao_lai' ? t.phien_tao_lai : nc.value?.don_vi?.phien
  return nc.value?.don_vi?.ca_xa ? nc.value?.don_vi?.phien : t.phien5
}
const buocDs = computed<BuocNC[]>(() => {
  if (props.luong === 'excel') return ttPhien.value?.buoc ?? nc.value?.buoc ?? []
  return (nc.value?.buoc ?? []).map((b) => {
    const p = phienBuoc(b.so)
    return (p && nc.value?.buoc_phien?.[p]?.find(x => x.so === b.so)) || b
  })
})
const buocHien = computed(() => buocDs.value.find(b => b.so === st.buoc) ?? buocDs.value[0])
// Bước đang chọn không có trên thanh bước (bản không chạy OCR: trang OCR chỉ còn Bước 5) → về bước đầu của thanh
watch(buocDs, ds => { if (ds.length && !ds.some(b => b.so === st.buoc)) st.buoc = ds[0].so }, { immediate: true })
// 12/11/2026: mục ghi kèm TDP và bước đã có ("phien_2026-10-28 · TDP Bích Động · đã có B1, B2" — trước chỉ mã trần); giá trị vẫn là mã
const phienLuaChon = computed(() => [{ label: MOI, value: MOI }, ...(nc.value?.phien ?? []).map(p => mucPhien(p.ma, p))])
const loiKho = computed(() => [nc.value?.loi_kho, ttPhien.value?.loi_kho, kiem.value?.loi_kho].find(Boolean) ?? '')

async function napNguCanh(sauViec = false) {
  try {
    nc.value = await api.get<NguCanhTrang>(`${goc.value}/ngu-canh`)
    cong.value = null
  } catch (e) {
    if (laCong(e)) cong.value = e
    else if (e instanceof LoiApi) cong.value = e
    nc.value = null
    return
  }
  if (props.luong === 'excel') {
    chuyenPhienVuaChay(sauViec)
    if (st.chonPhien !== MOI && !(nc.value?.phien ?? []).some(p => p.ma === st.chonPhien)) st.chonPhien = MOI   // phiên không còn / địa bàn khác
  }
}

/** Vừa bấm Chạy với Phiên mới: phiên đã xuất hiện → ô chuyển sang; người dùng đã chọn ô khác, hoặc việc xong mà không tạo phiên → bỏ cờ. */
function chuyenPhienVuaChay(sauViec: boolean) {
  const sau = st.chonSau
  if (!sau) return
  if (st.chonPhien !== MOI) st.chonSau = null
  else if ((nc.value?.phien ?? []).some(p => p.ma === sau)) {
    st.chonPhien = sau
    st.chonSau = null
  } else if (sauViec && !v.tt?.dang_chay) st.chonSau = null
}

let henPhien: ReturnType<typeof setTimeout> | null = null
async function napTtPhien() {
  if (props.luong !== 'excel' || !nc.value) return
  const ma = maPhien.value
  try {
    const t = await api.get<TtPhien>(`${goc.value}/trang-thai-phien`, { ma })
    if (ma === maPhien.value) ttPhien.value = t
  } catch {
    /* lỗi tạm: lần đổi sau thử lại */
  }
}
watch(maPhien, () => {
  if (henPhien) clearTimeout(henPhien)
  henPhien = setTimeout(() => { void napTtPhien() }, 250)
})

async function napLai(sauViec = false) {
  await napNguCanh(sauViec)
  await napTtPhien()
  lanNap.value++
}

watch(() => trangThai.lanDoiNguCanh, () => {
  st.ts.ghi_de = false
  if (props.luong === 'ocr') st.ts.ocr_lai = []                  // hồ sơ chọn OCR lại là của thôn cũ
  canhBaoChay.value = ''
  void napLai()
}, { immediate: true })
watch(() => st.buoc, () => { st.ts.ghi_de = false; canhBaoChay.value = '' })
function khiQuayLai() {
  if (document.visibilityState === 'visible') void napLai()       // file vừa chép bằng Explorer hiện ngay khi quay lại tab (03 câu hỏi 3)
}
onMounted(() => document.addEventListener('visibilitychange', khiQuayLai))
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', khiQuayLai)
  st.ts.ghi_de = false                                              // Ép chạy lại không mang sang lần mở trang sau
})

const docLaiKho = useHanhDong(async () => {
  await api.post(`${goc.value}/doc-lai-kho`)
  await napLai()
})

// ---------------------------------------------------------------------------------------------------- tham số, kiểm lệnh
const tdp = computed(() => (st.tdpChon === KHAC ? st.tdpGo : st.tdpChon))
function thamSo() {
  const t = st.ts
  if (props.luong === 'excel') {
    return { phien: maPhien.value, moi: t.moi, cu: t.cu, da_xu_ly: t.da_xu_ly, da_xu_ly_sheet: t.da_xu_ly_sheet || 'BIEU 01',
      tdp: tdp.value, phien_buoc1: t.phien_buoc1, che_do1: st.buoc === 1 ? t.che_do1 : 'moi', loc_chu1: t.loc_chu1 }
  }
  if (st.buoc === 4) {
    return { che_do4: t.che_do4, workers: t.workers, sap_xep: t.sap_xep, engine: t.engine, ghi_de: t.ghi_de, ke_ca_da_lam: t.ke_ca_da_lam,
      ocr_lai: t.che_do4 === 'moi' && t.ocr_lai.length ? t.ocr_lai : null, phien_tao_lai: t.phien_tao_lai }
  }
  return { phien5: t.phien5, ra_soat: t.ra_soat, thon5: t.thon5, kem_ddk5: t.kem_ddk5, tach_chua_dat: t.tach_chua_dat, xuat_ho_so: t.xuat_ho_so,
    pham_vi5: t.pham_vi5, thong_bao5: t.thong_bao5, tb_so5: t.thong_bao5 ? t.tb_so5 : null, tb_ngay5: t.thong_bao5 && t.tb_ngay5 ? t.tb_ngay5 : null }
}
const yeuCau = computed(() => ({ buoc: st.buoc, tham_so: thamSo() }))

let henKiem: ReturnType<typeof setTimeout> | null = null
let soKiem = 0
async function kiemLenh() {
  if (!nc.value || dungTrang.value || cong.value) return
  const n = ++soKiem
  try {
    const k = await api.post<KiemLenh>(`${goc.value}/kiem-lenh`, yeuCau.value)
    if (n !== soKiem) return
    kiem.value = k
    loiKiem.value = ''
  } catch (e) {
    if (n !== soKiem || !(e instanceof LoiApi) || e.ma === 'dang_gui' || e.ma === 'ngu_canh_doi') return
    kiem.value = null
    loiKiem.value = e.loi                                         // định danh sai (file vừa mất…) → khung đỏ, nút Chạy khóa
  }
}
watch(() => [JSON.stringify(yeuCau.value), lanNap.value, !!nc.value, dungTrang.value], () => {
  if (henKiem) clearTimeout(henKiem)
  henKiem = setTimeout(() => { void kiemLenh() }, 250)
}, { immediate: true })

watch(() => [kiem.value?.kiem_ocr, lanNap.value], async () => {
  if (!kiem.value?.kiem_ocr) {
    ketNoi.value = null
    return
  }
  try {
    ketNoi.value = await api.get<{ ok: boolean; cau: string }>(`${goc.value}/ket-noi-ocr`)
  } catch {
    ketNoi.value = null
  }
})

// ---------------------------------------------------------------------------------------------------- chạy
const cuaLuong = (t: TrangThaiViec) => !!t.buoc && (t.buoc.luong === props.luong || t.buoc.luong === null)
const viecDangChay = computed(() => !!v.tt?.dang_chay)
const viecLuongKia = computed(() => (v.tt?.dang_chay && v.tt.buoc && v.tt.buoc.luong && v.tt.buoc.luong !== props.luong ? v.tt : null))
const chanOcr = computed(() => (ketNoi.value && !ketNoi.value.ok ? ketNoi.value.cau : ''))
const lyDoKhoa = computed(() => {
  if (viecDangChay.value) {
    return v.tt && cuaLuong(v.tt) ? 'Đang có việc chạy — chờ xong hoặc dừng ở thanh trên.'
      : 'Đang có việc chạy ở trang khác — chờ xong hoặc dừng ở trang đó.'
  }
  if (dangTai.value) return 'Đang tải file lên — chờ tải xong rồi bấm ▶ Chạy.'
  return chanOcr.value ? 'OCR chỉ chạy ở máy có 9router.' : ''
})
const khoaChay = computed(() => !kiem.value || !!kiem.value.loi || !!loiKiem.value || !!chanOcr.value || viecDangChay.value || dangTai.value)

const chay = useHanhDong(async () => {
  const daThay = kiem.value?.ghi_de_buoc1 ? maPhien.value : null
  try {
    const r = await api.post<{ ghi_de_da_dung: boolean; phien_moi: string }>(`${goc.value}/chay`,
      { ...yeuCau.value, da_thay_ghi_de: daThay })
    canhBaoChay.value = ''
    if (props.luong === 'excel' && st.chonPhien === MOI) st.chonSau = r.phien_moi || maPhien.value
    // Ép chạy lại chỉ cho lần bấm này (03 D.12) — mọi chế độ: trước 12/11/2026 chế độ OCR đơn ĐKĐĐ giữ ô tích, lần ▶ Chạy kế lại OCR cả thôn
    if (r.ghi_de_da_dung) st.ts.ghi_de = false
    // OCR lại hồ sơ chọn cũng chỉ cho lần bấm này (14/11/2026): lần sau OCR mới thường, không lặng lẽ OCR lại lần nữa
    if (props.luong === 'ocr' && st.buoc === 4) st.ts.ocr_lai = []
  } catch (e) {
    if (e instanceof LoiApi && e.ma === 'ghi_de_buoc1') {               // kho: máy khác vừa chạy Bước 1 phiên này — chưa chạy (03 D.15)
      canhBaoChay.value = e.loi
      if (kiem.value) kiem.value = { ...kiem.value, ghi_de_buoc1: true, canh_bao: (e.than.canh_bao as string[]) ?? kiem.value.canh_bao }
      return
    }
    throw e
  }
  await capNhatViec()
}, { imLang: false })

function sangBuoc(n: number) {
  st.buoc = n
}
const tenTrang = computed(() => (props.luong === 'excel' ? TEN_TRANG.ocr : TEN_TRANG.excel))
const duongTrangKia = computed(() => (props.luong === 'excel' ? DUONG_TRANG.ocr : DUONG_TRANG.excel))
</script>

<template>
  <div class="flex flex-col gap-4">
    <BlockedPageNotice v-if="cong" :loi="cong" />
    <template v-else-if="nc">
      <!-- 1. hàng ngữ cảnh (OCR máy, không cả xã: hàng rỗng → ẩn để không thừa một khoảng gap) -->
      <div class="flex flex-wrap items-end gap-3 empty:hidden">
        <UTooltip v-if="kho" text="Danh sách lấy từ kho nhớ 60 giây; bấm để đọc lại ngay">
          <UButton label="↻ Đọc lại kho" color="neutral" variant="outline" :loading="docLaiKho.dang.value" @click="docLaiKho.chay()" />
        </UTooltip>
        <template v-if="luong === 'excel'">
          <OTruong nhan="Mã phiên đang làm" :goi-y="HELP_PHIEN" class="w-72">
            <USelect v-model="st.chonPhien" :items="phienLuaChon" :ui="UI_O_PHIEN" class="w-full" />
          </OTruong>
          <!-- 12/11/2026: ô rỗng thật, mã gợi ý là chữ mờ (trước: xóa tới ký tự cuối thì ô bật lại nguyên mã gợi ý, không gõ mã khác được) -->
          <OTruong v-if="st.chonPhien === MOI" nhan="Mã phiên mới" :goi-y="HELP_MA_MOI" class="w-72">
            <UInput v-model="st.maMoi" :placeholder="nc.ma_phien_goi_y" class="w-full" />
          </OTruong>
          <span v-else-if="ttPhien?.chu_thich" class="pb-2 text-sm text-[var(--gtdd-chu-phu)]">{{ ttPhien.chu_thich }}</span>
        </template>
        <p v-else-if="donVi?.ca_xa" class="text-sm">
          <strong>Cả xã</strong> — {{ donVi.thon?.length }} thôn: {{ donVi.thon?.join(', ') }}. OCR theo từng thôn (chọn thôn ở ô Địa bàn làm
          việc đầu trang); ở đây xuất báo cáo gom nhiều thôn.
        </p>
      </div>
      <HopThongBao v-if="loiKho" muc="error" :cau="`Kho Drive: ${loiKho}`" />
      <UAlert v-if="luong === 'ocr' && donVi?.loi" color="error" variant="subtle" :description="donVi.loi" />
      <UAlert v-else-if="loiMa" color="error" variant="subtle" :description="loiMa" />
      <UAlert v-if="donVi?.trung_phien?.length" color="warning" variant="subtle">
        <template #description>
          Đơn vị {{ donVi.trung_phien.join(', ') }} cũng ra mã phiên <code>{{ donVi.phien }}</code> (tên chỉ khác dấu / ký tự) nhưng hồ sơ nằm ở
          thư mục khác — hai đơn vị không dùng chung được một phiên: đơn vị nào OCR trước giữ phiên, Bước 4 của đơn vị kia sẽ dừng. Đổi tên một
          thôn / tổ cho khác chữ ({{ cauKhaiDiaBan('thon') }}, hoặc ô Tổ dân phố của phiên Bước 1).
        </template>
      </UAlert>

      <template v-if="!dungTrang && buocHien">
        <!-- 2. thanh bước -->
        <ThanhBuoc v-model="st.buoc" :buoc="buocDs" />

        <!-- 3. đang chạy -->
        <JobPanel :thuoc="cuaLuong" :canh-bao-dung="CANH_BAO_DUNG" :co-log="false" :co-ket-qua="false" />
        <UAlert v-if="viecLuongKia" color="warning" variant="subtle">
          <template #description>
            Đang chạy {{ viecLuongKia.nhan }} — xem/dừng ở trang <RouterLink :to="duongTrangKia" class="underline">{{ tenTrang }}</RouterLink>.
          </template>
        </UAlert>

        <!-- 4. khung tham số -->
        <section class="flex flex-col gap-4 rounded-xl border border-[var(--gtdd-vien)] p-4">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <h4 class="min-w-0 text-lg font-semibold">{{ buocHien.nhan }}</h4>
            <NhanTrangThai :mau="buocHien.mau" :bt="buocHien.bieu_tuong" :chu="buocHien.chu" class="shrink-0" />
          </div>
          <FormExcel v-if="luong === 'excel'" :nc="nc" :buoc="st.buoc" :ma-phien="maPhien" :lan-nap="lanNap" @tai-len="napLai()" @dang-tai="dangTai = $event" />
          <FormOcr4 v-else-if="st.buoc === 4" :nc="nc" :lan-nap="lanNap" @tai-len="napLai()" @dang-tai="dangTai = $event" />
          <FormOcr5 v-else :nc="nc" :lan-nap="lanNap" />

          <UAlert v-if="kiem?.loi || loiKiem" color="error" variant="subtle" :description="kiem?.loi || loiKiem" />
          <UAlert v-for="(w, i) in kiem?.canh_bao ?? []" :key="i" color="warning" variant="subtle" :description="w" />
          <UAlert v-if="canhBaoChay" color="warning" variant="subtle" :description="canhBaoChay" />
          <HopThongBao v-if="chanOcr" muc="info" :cau="chanOcr" />
          <div>
            <UTooltip :text="lyDoKhoa" :disabled="!lyDoKhoa">
              <UButton label="▶ Chạy" color="primary" size="lg" :disabled="khoaChay" :loading="chay.dang.value" @click="chay.chay()" />
            </UTooltip>
          </div>
        </section>

        <!-- 5. kết quả lần chạy gần nhất -->
        <KetQuaChay :luong="luong" :buoc-hien="st.buoc" :lan-nap="lanNap" @sang-buoc="sangBuoc" />
      </template>

      <!-- 6. log -->
      <KhoiLog :luong="luong" />
    </template>
    <KhungCho v-else kieu="form" :dong="4" cau="Đang đọc dữ liệu…" />
  </div>
</template>
