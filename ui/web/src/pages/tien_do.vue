<script setup lang="ts">
// Trang Tiến độ — máy chủ: ui/api/routers/tien_do.py (số liệu, chuỗi, phần trăm, màu biểu đồ đều tính sẵn ở đó). Thứ tự tải: địa bàn
// đang chọn trước (ô số, thanh, tab Quy chủ, tab Hồ sơ OCR), bảng Mọi địa bàn sau (địa bàn lớn không chặn cả trang — 07 mục 6), rồi
// chụp mốc hôm nay một lần mỗi phiên trình duyệt (07 A.5). Tab Theo thời gian chỉ tải khi mở / đổi kỳ. ↻ Đọc lại: gửi lam_moi = mã lượt
// bấm cho cả hai khối — số mới ngay, không chụp lại mốc (07 D.72). Chỉ chế độ máy: cổng 409 chi_che_do_may thay thân trang.
import { computed, ref, watch } from 'vue'
import { api, laCong, LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { trangThai } from '../api/trang-thai'
import { useViec } from '../api/viec'
import BangChiDoc from '../components/chung/BangChiDoc.vue'
import type { Cot } from '../components/chung/bang'
import BieuDo from '../components/chung/BieuDo.vue'
import type { DuLieuBieuDo } from '../components/chung/bieu-do'
import BlockedPageNotice from '../components/chung/BlockedPageNotice.vue'
import HopThongBao from '../components/chung/HopThongBao.vue'
import MarkdownNhe from '../components/chung/MarkdownNhe.vue'
import BangTinh from '../components/tien_do/BangTinh.vue'
import { boDanhDau, canChupMoc } from '../components/tien_do/moc'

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
const db = ref<DiaBan | null>(null)
const loiDb = ref('')
const tq = ref<TongQuan | null>(null)
const tab = ref('quy_chu')
const ky = ref<'tuan' | 'thang'>('tuan')
const tg = ref<TheoThoiGian | null>(null)
const loiTg = ref('')

async function napDiaBan(lamMoi = '') {
  try {
    db.value = await api.get<DiaBan>('/api/tien-do/dia-ban', lamMoi ? { lam_moi: lamMoi } : undefined)
    cong.value = null
    loiDb.value = ''
  } catch (e) {
    db.value = null
    if (laCong(e)) cong.value = e
    else loiDb.value = e instanceof LoiApi ? e.loi : ''
  }
}

async function napTongQuan(lamMoi = '') {
  try {
    tq.value = await api.get<TongQuan>('/api/tien-do/tong-quan', lamMoi ? { lam_moi: lamMoi } : undefined)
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
    const d = await api.get<TheoThoiGian>('/api/tien-do/theo-thoi-gian', { ky: ky.value })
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
    await api.post('/api/tien-do/moc')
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
watch([tab, ky], () => { if (tab.value === 'thoi_gian') void napTheoThoiGian() })

const docLai = useHanhDong(() => napLai(String(Date.now())))

const TABS = [
  { label: 'Quy chủ và phân loại', value: 'quy_chu', slot: 'quy_chu' as const },
  { label: 'Hồ sơ OCR theo thôn', value: 'ocr', slot: 'ocr' as const },
  { label: 'Theo thời gian', value: 'thoi_gian', slot: 'thoi_gian' as const },
  { label: 'Mọi địa bàn', value: 'moi_dia_ban', slot: 'moi_dia_ban' as const },
]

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
</script>

<template>
  <div class="flex flex-col gap-5">
    <div class="flex items-center justify-between gap-3">
      <span class="flex-1" />
      <UTooltip text="Đọc lại: tính lại từ file trên đĩa (bình thường trang tự tính lại khi file đổi)">
        <UButton icon="material-symbols-light:refresh" color="neutral" variant="ghost" aria-label="Đọc lại" :loading="docLai.dang.value"
                 :disabled="!!cong" @click="docLai.chay()" />
      </UTooltip>
    </div>

    <BlockedPageNotice v-if="cong" :loi="cong" />
    <template v-else>
      <!-- địa bàn đang chọn tính lỗi / chưa có dữ liệu: tiêu đề + bảng mọi địa bàn (07 D.53, D.54) -->
      <template v-if="!db || !db.co_du_lieu">
        <HopThongBao v-if="db && db.cau" muc="info" :cau="db.cau" />
        <HopThongBao v-if="tq && !tq.dong.length && !tq.loi.length" muc="info" cau="Chưa có địa bàn nào trong `data/` — tạo địa bàn ở thanh bên." />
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
            <span v-if="o.phu" class="w-fit rounded-full px-2 text-sm"
                  :class="o.mau_phu === 'do' ? 'bg-red-50 text-red-700' : 'bg-[var(--gtdd-nen-phu)] text-[var(--gtdd-chu-phu)]'">{{ o.phu }}</span>
          </div>
        </div>

        <!-- bốn thanh: ô thiếu mẫu số để trống (07 B.10) -->
        <div class="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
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
              <p v-else class="text-sm text-[var(--gtdd-chu-phu)]">Chưa có kết quả Bước 1 — chạy Bước 1 ở trang Chạy bước Excel.</p>

              <template v-if="db.theo_to">
                <h3 class="text-lg font-semibold">Theo thôn và tờ bản đồ</h3>
                <HopThongBao v-if="db.theo_to.chua_gan_to" muc="info"
                             cau="Chưa gán tờ bản đồ cho thôn nào: bấm ✎ Danh sách cạnh ô Thôn / TDP của thanh bên, chọn tờ ở cột Tờ bản đồ của từng thôn để có thống kê theo thôn." />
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
                <BangChiDoc :cot="COT_THON" :dong="db.thon.bang" ten-csv="ho_so_ocr_theo_thon" />
                <div v-if="db.thon.bieu_do_ocr && db.thon.bieu_do_ra_soat" class="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
                  <BieuDo kieu="cot-ngang" :du-lieu="db.thon.bieu_do_ocr" mo-ta="Hồ sơ quét theo thôn" />
                  <BieuDo kieu="cot-ngang" :du-lieu="db.thon.bieu_do_ra_soat" mo-ta="Dòng rà soát theo thôn" />
                </div>
                <UCollapsible :default-open="true">
                  <UButton label="Việc tiếp theo theo thôn" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
                  <template #content>
                    <ul class="list-disc py-2 pl-6 text-sm">
                      <li v-for="v in db.thon.viec" :key="v.thon"><strong>{{ v.thon }}</strong>: {{ v.cau }}</li>
                    </ul>
                    <p v-if="db.thon.chua_ho_so.length" class="text-sm text-[var(--gtdd-chu-phu)]">Chưa có hồ sơ quét: {{ db.thon.chua_ho_so.join(', ') }}</p>
                  </template>
                </UCollapsible>
              </template>
              <p v-else class="text-sm text-[var(--gtdd-chu-phu)]">Địa bàn chưa có thôn / TDP và chưa có hồ sơ quét — luồng OCR chưa bắt đầu.</p>

              <UCollapsible>
                <UButton label="Các phiên của địa bàn" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
                <template #content>
                  <div class="flex flex-col gap-2 pt-2">
                    <BangChiDoc :cot="COT_PHIEN" :dong="db.phien ?? []" ten-csv="cac_phien" />
                    <p v-if="db.bao_cao_gom?.length" class="text-sm text-[var(--gtdd-chu-phu)]">Báo cáo gom cả xã (<code>bao_cao_ocr/</code>): {{
                      db.bao_cao_gom.map(b => `${b.file} (${b.luc})`).join('; ') }}</p>
                  </div>
                </template>
              </UCollapsible>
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
                <HopThongBao v-if="!tg.su_kien.length" muc="info" cau="Chưa có lần chạy Bước 4 hay báo cáo Bước 5 nào có mốc giờ để vẽ." />

                <p><strong>Rà soát và sổ theo dõi theo mốc chụp hàng ngày</strong></p>
                <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe cau="Rà soát và sổ theo dõi không có giờ, nên trang chụp mốc mỗi ngày khi mở (thư mục `tien_do/` của địa bàn) — đường bắt đầu từ ngày mốc đầu tiên." /></p>
                <HopThongBao v-if="tg.loi_moc" muc="warning" :cau="''">{{ tg.loi_moc }}</HopThongBao>
                <p v-else-if="!tg.so_moc" class="text-sm text-[var(--gtdd-chu-phu)]">Chưa có mốc nào — mốc đầu tiên được chụp khi mở trang lúc địa bàn đã có dữ liệu.</p>
                <p v-else-if="tg.cau_mot_moc" class="text-sm text-[var(--gtdd-chu-phu)]">{{ tg.cau_mot_moc }}</p>
                <template v-else-if="duongMoc">
                  <BieuDo kieu="duong" :du-lieu="duongMoc" thoi-gian mo-ta="Mốc chụp hàng ngày" />
                  <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ tg.chu_thich_ky }}</p>
                  <BangChiDoc :cot="tg.cot_ky" :dong="tg.bang_ky" ten-csv="tang_theo_ky" />
                </template>
              </template>
            </div>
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
