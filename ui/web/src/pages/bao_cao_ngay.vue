<script setup lang="ts">
// Trang Báo cáo ngày — TRANG MẪU cho các phiên trang (docs/chuyen-giao-dien/quy-uoc.md). Máy chủ: ui/api/routers/bao_cao_ngay.py.
// Thứ tự: cổng (chế độ kho / thôn / tự tạo file) → hàng file + tải → khung việc (▶ Cập nhật hôm nay, đang chạy + ⏹ Dừng, kết quả) →
// Báo cáo tổng + bảng theo ngày → Lần cập nhật gần nhất → Số liệu tính thử. Việc vừa xong / ngữ cảnh đổi → nạp lại cả ba khối đọc.
import { computed, ref, watch } from 'vue'
import { api, laCong, LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { trangThai } from '../api/trang-thai'
import { capNhatViec, useViec } from '../api/viec'
import BangChiDoc from '../components/chung/BangChiDoc.vue'
import type { Cot } from '../components/chung/bang'
import BlockedPageNotice from '../components/chung/BlockedPageNotice.vue'
import HopThongBao from '../components/chung/HopThongBao.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import JobPanel from '../components/chung/JobPanel.vue'
import MarkdownNhe from '../components/chung/MarkdownNhe.vue'

const NHAN = 'Báo cáo ngày'
const CHU_THICH = 'File **BÁO CÁO HẰNG NGÀY** của địa bàn tự tạo theo mẫu (sheet BÁO CÁO TỔNG + mỗi thôn / TDP một sheet, mỗi ngày một '
  + 'dòng). Mỗi lần **▶ Cập nhật hôm nay** ghi số phát sinh trong ngày của từng thôn, tính như trang Tiến độ (thửa thuộc thôn theo tờ '
  + 'bản đồ): *đơn ĐKĐĐ* và *đã thu thập* theo sổ theo dõi, *cần quy chủ* / *đã quy chủ* theo Bước 1 và quy chủ trên bản đồ. Ô *Tổng số '
  + 'hồ sơ* (C4) và cột *Không sử dụng* sửa tay trong file.'
const CANH_BAO_DUNG = 'Dừng giữa chừng: file báo cáo có thể chưa ghi số liệu hôm nay — bấm ▶ Cập nhật hôm nay lại sau.'

interface TomTat {
  luc: string; ngay: string; may: string; email: string
  dong: Record<string, unknown>[]; bo_qua: string[]; canh_bao: string[]; cong_thuc_loi: string[]; khong_tinh_thu: string[]
}
interface TrangThaiTrang {
  thon: string[]; loi_thon: string; co_file: boolean; tep: string; ten_file: string; sua_luc: string; tom_tat: TomTat | null
  loi_tom_tat: string
}
interface OSo { nhan: string; gia_tri: string; phu: string }
interface TheoThon { thon: string; so_dong: number; tong_c4: string; ngay: Record<string, unknown>[] }
interface TongHop { o_so: OSo[]; bang: Record<string, unknown>[]; theo_thon: TheoThon[]; chua_co_dong_ngay: boolean }
interface SoLieu { dong: Record<string, unknown>[]; bo_qua: string[]; canh_bao: string[] }

const cong = ref<LoiApi | null>(null)
const tt = ref<TrangThaiTrang | null>(null)
const vuaTao = ref('')
const loiTao = ref('')
const th = ref<TongHop | null>(null)
const loiTh = ref('')
const sl = ref<SoLieu | null>(null)
const loiSl = ref('')
const moTinhThu = ref(false)
const thonXem = ref('')

const v = useViec(() => { void napLai() })
const viecKhacDangChay = computed(() => !!v.tt?.dang_chay && v.tt.nhan !== NHAN)
const viecTrangDangChay = computed(() => !!v.tt?.dang_chay && v.tt.nhan === NHAN)

async function napTrangThai() {
  try {
    tt.value = await api.get<TrangThaiTrang>('/api/bao-cao-ngay/trang-thai')
    cong.value = null
  } catch (e) {
    if (laCong(e) || e instanceof LoiApi) cong.value = e as LoiApi
    tt.value = null
  }
}

async function taoFileNeuCan() {
  const t = tt.value
  if (!t || t.co_file || t.loi_thon || !t.thon.length) return
  try {
    vuaTao.value = (await api.post<{ cau: string }>('/api/bao-cao-ngay/tao-file')).cau
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'da_co') loiTao.value = e.loi            // 409 da_co: tab khác vừa tạo — coi như xong (07 B.27)
  }
  await napTrangThai()
}

async function napTongHop() {
  try {
    th.value = await api.get<TongHop>('/api/bao-cao-ngay/tong-hop')
    loiTh.value = ''
    if (!th.value.theo_thon.some(x => x.thon === thonXem.value)) thonXem.value = th.value.theo_thon[0]?.thon ?? ''
  } catch (e) {
    th.value = null
    loiTh.value = e instanceof LoiApi ? e.loi : ''
  }
}

async function napSoLieu(lamMoi = false) {
  try {
    sl.value = await api.get<SoLieu>('/api/bao-cao-ngay/so-lieu-hien-tai', lamMoi ? { lam_moi: 1 } : undefined)
    loiSl.value = ''
  } catch (e) {
    sl.value = null
    loiSl.value = e instanceof LoiApi ? e.loi : ''
  }
}

async function napLai() {
  await napTrangThai()
  await taoFileNeuCan()
  if (!tt.value?.co_file) return
  moTinhThu.value = moTinhThu.value || !tt.value.tom_tat          // mở sẵn khi chưa có lần cập nhật nào (hoặc json hỏng)
  await Promise.all([napTongHop(), napSoLieu()])
}
watch(() => trangThai.lanDoiNguCanh, () => { vuaTao.value = ''; loiTao.value = ''; void napLai() }, { immediate: true })

const capNhat = useHanhDong(async () => {
  await api.post('/api/bao-cao-ngay/cap-nhat')
  await capNhatViec()
})
const taiFile = useHanhDong(() => api.taiFile('/api/bao-cao-ngay/tai-file', 'BAO_CAO_HANG_NGAY.xlsx'))
const tinhLai = useHanhDong(() => napSoLieu(true))

const COT_TONG: Cot[] = [
  { khoa: 'stt', nhan: 'STT', so: true }, { khoa: 'thon', nhan: 'Thôn / TDP' }, { khoa: 'tong', nhan: 'Tổng hồ sơ', so: true },
  { khoa: 'thu_thap', nhan: 'Đã thu thập', so: true }, { khoa: 'don', nhan: 'Đơn ĐKĐĐ', so: true },
  { khoa: 'can_quy_chu', nhan: 'Cần quy chủ', so: true }, { khoa: 'da_quy_chu', nhan: 'Đã quy chủ', so: true },
  { khoa: 'khong_su_dung', nhan: 'Không sử dụng', so: true }, { khoa: 'con', nhan: 'Còn cần quy chủ', so: true },
  { khoa: 'ty_le_thu_thap', nhan: 'Tỷ lệ thu thập' }, { khoa: 'ty_le_quy_chu', nhan: 'Tỷ lệ quy chủ' }, { khoa: 'ngay_cuoi', nhan: 'Ngày cuối' },
]
const COT_NGAY: Cot[] = [
  { khoa: 'ngay', nhan: 'Ngày' }, { khoa: 'don', nhan: 'Đơn ĐKĐĐ (+)', so: true }, { khoa: 'thu_thap', nhan: 'Đã thu thập (+)', so: true },
  { khoa: 'can_quy_chu', nhan: 'Cần quy chủ (+)', so: true }, { khoa: 'da_quy_chu', nhan: 'Đã quy chủ (+)', so: true },
  { khoa: 'khong_su_dung', nhan: 'Không sử dụng', so: true }, { khoa: 'lk_don', nhan: 'Lũy kế đơn', so: true },
  { khoa: 'lk_thu_thap', nhan: 'Lũy kế thu thập', so: true }, { khoa: 'lk_can_quy_chu', nhan: 'Lũy kế cần quy chủ', so: true },
  { khoa: 'lk_da_quy_chu', nhan: 'Lũy kế đã quy chủ', so: true }, { khoa: 'con', nhan: 'Còn cần quy chủ', so: true },
]
const COT_LAN_GAN: Cot[] = [
  { khoa: 'thon', nhan: 'Thôn / TDP' }, { khoa: 'dong', nhan: 'Dòng', so: true },
  { khoa: 'don_tang', nhan: 'Đơn ĐKĐĐ (+)', so: true }, { khoa: 'thu_thap_tang', nhan: 'Đã thu thập (+)', so: true },
  { khoa: 'can_quy_chu_tang', nhan: 'Cần quy chủ (+)', so: true }, { khoa: 'da_quy_chu_tang', nhan: 'Đã quy chủ (+)', so: true },
  { khoa: 'don_luy_ke', nhan: 'Lũy kế đơn đkđđ', so: true }, { khoa: 'thu_thap_luy_ke', nhan: 'Lũy kế đã thu thập', so: true },
  { khoa: 'can_quy_chu_luy_ke', nhan: 'Lũy kế cần quy chủ', so: true }, { khoa: 'da_quy_chu_luy_ke', nhan: 'Lũy kế đã quy chủ', so: true },
]
const COT_TINH_THU: Cot[] = [
  { khoa: 'thon', nhan: 'Thôn / TDP' }, { khoa: 'tong', nhan: 'Tổng (C4)', so: true }, { khoa: 'don', nhan: 'Đơn ĐKĐĐ', so: true },
  { khoa: 'thu_thap', nhan: 'Đã thu thập', so: true }, { khoa: 'can_quy_chu', nhan: 'Cần quy chủ', so: true },
  { khoa: 'da_quy_chu', nhan: 'Đã quy chủ', so: true }, { khoa: 'con', nhan: 'Còn cần quy chủ', so: true },
]

const thonDangXem = computed(() => th.value?.theo_thon.find(x => x.thon === thonXem.value) ?? null)
const luaChonThon = computed(() => (th.value?.theo_thon ?? []).map(x => ({ label: x.thon, value: x.thon })))
</script>

<template>
  <div class="flex flex-col gap-5">
    <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="CHU_THICH" /></p>

    <BlockedPageNotice v-if="cong" :loi="cong" />
    <template v-else-if="tt">
      <HopThongBao v-if="tt.loi_thon" muc="error" :cau="tt.loi_thon" />
      <HopThongBao v-else-if="!tt.thon.length && !tt.co_file" muc="warning"
                   cau="Chưa có thôn / TDP nào trong thon.json của địa bàn — khai danh sách thôn (và tờ bản đồ của từng thôn) ở trang Địa bàn làm việc (Sửa danh sách thôn) rồi mở lại trang: file báo cáo sẽ tự tạo theo mẫu." />
      <HopThongBao v-else-if="loiTao" muc="error" :cau="loiTao" />

      <template v-if="tt.co_file">
        <HopThongBao v-if="vuaTao" muc="success" :cau="vuaTao" />

        <!-- hàng file -->
        <div class="flex flex-wrap items-center justify-between gap-3">
          <span class="min-w-0 text-sm text-[var(--gtdd-chu-phu)]">File báo cáo: <code class="break-all">{{ tt.tep }}</code> — sửa {{ tt.sua_luc }}</span>
          <UButton label="⬇ Tải file báo cáo" color="neutral" variant="outline" :loading="taiFile.dang.value" @click="taiFile.chay()" />
        </div>

        <!-- cập nhật: nút chạy / đang chạy / vừa xong -->
        <div v-if="!viecTrangDangChay" class="flex flex-wrap items-center gap-4">
          <UButton label="▶ Cập nhật hôm nay" color="primary" :loading="capNhat.dang.value" :disabled="!!v.tt?.dang_chay"
                   @click="capNhat.chay()" />
          <span class="text-sm text-[var(--gtdd-chu-phu)]">{{ viecKhacDangChay ? 'Đang có việc khác chạy — chờ xong rồi cập nhật.'
            : 'Máy quản trị có thể đặt lịch tự cập nhật 2 giờ/lần (xem Hướng dẫn).' }}</span>
        </div>
        <JobPanel :nhan="NHAN" :canh-bao-dung="CANH_BAO_DUNG" tieu-de-log="Log lần cập nhật" :so-dong-chay="30" :so-dong-xong="60"
                  :cau-dang-chay="t => `Đang cập nhật báo cáo… (${t.da_chay})`"
                  :cau-ket-qua="t => `Cập nhật ${t.ket_qua === 'xong' ? 'xong' : 'dừng / có lỗi'} sau ${t.da_chay}.`" />

        <!-- báo cáo tổng -->
        <HopThongBao v-if="loiTh" muc="error" :cau="loiTh" />
        <section v-else-if="th" class="flex flex-col gap-3 rounded-xl border border-[var(--gtdd-vien)] p-4">
          <h2 class="text-lg font-semibold">Báo cáo tổng (lũy kế đến dòng ngày cuối)</h2>
          <div class="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
            <div v-for="o in th.o_so" :key="o.nhan" class="flex min-w-0 flex-col gap-1">
              <span class="text-sm text-[var(--gtdd-chu-phu)]">{{ o.nhan }}</span>
              <span class="gtdd-so-lieu">{{ o.gia_tri }}</span>
              <span v-if="o.phu" class="text-sm text-[var(--gtdd-chu-phu)]">{{ o.phu }}</span>
            </div>
          </div>
          <BangChiDoc :cot="COT_TONG" :dong="th.bang" ten-csv="bao_cao_tong" />
          <p v-if="th.chua_co_dong_ngay" class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe cau="File chưa có dòng ngày nào — bấm **▶ Cập nhật hôm nay**." /></p>
          <div class="flex flex-wrap items-end gap-4">
            <label class="flex w-72 flex-col gap-1 text-sm">Theo ngày của thôn / TDP
              <USelect v-model="thonXem" :items="luaChonThon" class="w-full" />
            </label>
            <span v-if="thonDangXem" class="text-sm text-[var(--gtdd-chu-phu)]">{{ thonDangXem.so_dong
              ? `${thonDangXem.so_dong} dòng ngày, tổng số hồ sơ (C4): ${thonDangXem.tong_c4}` : 'Sheet chưa có dòng ngày nào.' }}</span>
          </div>
          <BangChiDoc v-if="thonDangXem?.so_dong" :cot="COT_NGAY" :dong="thonDangXem.ngay" :cao="400" :ten-csv="`theo_ngay_${thonDangXem.thon}`" />
        </section>

        <!-- lần cập nhật gần nhất -->
        <HopThongBao v-if="tt.loi_tom_tat" muc="warning" :cau="tt.loi_tom_tat" />
        <section v-else-if="tt.tom_tat" class="flex flex-col gap-3 rounded-xl border border-[var(--gtdd-vien)] p-4">
          <p><strong>Lần cập nhật gần nhất:</strong> {{ tt.tom_tat.luc }} — ngày {{ tt.tom_tat.ngay }} — máy {{ tt.tom_tat.may
          }}<template v-if="tt.tom_tat.email"> ({{ tt.tom_tat.email }})</template></p>
          <UCollapsible>
            <UButton label="Số ghi vào dòng hôm nay của lần đó" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
            <template #content>
              <BangChiDoc :cot="COT_LAN_GAN" :dong="tt.tom_tat.dong" ten-csv="lan_cap_nhat_gan_nhat" />
            </template>
          </UCollapsible>
          <p v-if="tt.tom_tat.bo_qua.length" class="text-sm text-[var(--gtdd-chu-phu)]">Chưa có số liệu, giữ nguyên: {{ tt.tom_tat.bo_qua.join(', ') }}</p>
          <UAlert v-for="(c, i) in tt.tom_tat.canh_bao" :key="`cb${i}`" color="warning" variant="subtle" :description="c" />
          <UAlert v-if="tt.tom_tat.khong_tinh_thu.length" color="warning" variant="subtle"
                  :description="`Không tính thử được công thức sau khi điền: ${tt.tom_tat.khong_tinh_thu.join('; ')}`" />
          <UAlert v-if="tt.tom_tat.cong_thuc_loi.length" color="error" variant="subtle"
                  :description="`Công thức lỗi sau khi điền: ${tt.tom_tat.cong_thuc_loi.join('; ')}`" />
        </section>
        <HopThongBao v-else muc="info" cau="Chưa cập nhật lần nào — bấm **▶ Cập nhật hôm nay**." />

        <!-- số liệu tính thử -->
        <UCollapsible v-model:open="moTinhThu">
          <UButton label="Số liệu hiện tại theo thôn / TDP (tính thử, chưa ghi vào file)" color="neutral" variant="ghost"
                   trailing-icon="material-symbols-light:expand-more" />
          <template #content>
            <div class="flex flex-col gap-3 pt-2">
              <div>
                <UTooltip text="Tính lại bảng dưới từ kết quả Bước 1, sổ theo dõi và quy chủ trên bản đồ hiện có (bình thường nhớ 10 phút); không ghi vào file báo cáo">
                  <UButton label="↻ Tính lại" color="neutral" variant="outline" :loading="tinhLai.dang.value" @click="tinhLai.chay()" />
                </UTooltip>
              </div>
              <HopThongBao v-if="loiSl" muc="error" :cau="loiSl" />
              <template v-else-if="sl">
                <BangChiDoc v-if="sl.dong.length" :cot="COT_TINH_THU" :dong="sl.dong" ten-csv="so_lieu_tinh_thu" />
                <HopThongBao v-else muc="warning"
                             cau="Chưa thôn nào có thửa Bước 1 hay dòng sổ theo dõi — chạy Bước 1 / Bước 2 ở trang Chạy bước Excel và gán tờ bản đồ cho từng thôn ở trang Địa bàn làm việc (Sửa danh sách thôn)." />
                <p v-if="sl.bo_qua.length" class="text-sm text-[var(--gtdd-chu-phu)]">Chưa có số liệu: {{ sl.bo_qua.join(', ') }}</p>
                <UAlert v-for="(c, i) in sl.canh_bao" :key="`sl${i}`" color="warning" variant="subtle" :description="c" />
              </template>
            </div>
          </template>
        </UCollapsible>
      </template>
    </template>
    <KhungCho v-else :dong="6" cau="Đang đọc báo cáo ngày…" />
  </div>
</template>
