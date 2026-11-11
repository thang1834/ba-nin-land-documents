<script setup lang="ts">
// Trang Quản trị kho (07 phần Quản trị kho, "Bổ sung sau soát" D). Máy chủ: ui/api/routers/quan_tri_kho.py — cổng ở máy chủ: chế độ
// máy (409 chi_che_do_kho), ba cổng của vỏ, máy thành viên (403 khong_du_quyen) → BlockedPageNotice thay thân trang.
// Thứ tự: thông báo kết quả thao tác vừa làm → hàng đầu (chú thích tài khoản kho + ↻ Đọc lại) → khung việc của trang (ba lệnh việc nền,
// hộp vàng "Đang chạy: …" + 40 dòng log + ⏹ Dừng → Xác nhận dừng; xong: kết quả + log 80 dòng, mở sẵn khi lỗi) hoặc câu "đang có việc
// khác chạy" → bốn tab. Việc vừa xong / ngữ cảnh đổi / sau mỗi thao tác → đọc lại số liệu.
import { computed, ref, watch } from 'vue'
import { api, laCong, LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { trangThai } from '../api/trang-thai'
import { useViec, type TrangThaiViec } from '../api/viec'
import BlockedPageNotice from '../components/chung/BlockedPageNotice.vue'
import HopThongBao from '../components/chung/HopThongBao.vue'
import JobPanel from '../components/chung/JobPanel.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import MarkdownNhe from '../components/chung/MarkdownNhe.vue'
import type { ThongBaoQT, TomTatQT } from '../components/quan_tri_kho/kieu'
import TabCheDo from '../components/quan_tri_kho/TabCheDo.vue'
import TabKhoa from '../components/quan_tri_kho/TabKhoa.vue'
import TabThanhVien from '../components/quan_tri_kho/TabThanhVien.vue'
import TabViecNen from '../components/quan_tri_kho/TabViecNen.vue'

const CANH_BAO_DUNG = 'Dừng giữa chừng: lệnh có thể mới làm được một phần — xem log rồi chạy lại.'
const TAB = [{ label: '👥 Địa bàn & thành viên', slot: 'tv' as const, value: 'tv' }, { label: '⚙️ Việc nền', slot: 'vn' as const, value: 'vn' },
  { label: '🔒 Khóa', slot: 'khoa' as const, value: 'khoa' }, { label: '💽 Chế độ kho', slot: 'cd' as const, value: 'cd' }]

const cong = ref<LoiApi | null>(null)
const tt = ref<{ chu_thich: string; nhan_viec: string[] } | null>(null)
const tom = ref<TomTatQT | null>(null)
const loiTom = ref('')
const thongBao = ref<ThongBaoQT[]>([])
const lanNap = ref(0)

async function napTom() {
  try {
    tom.value = await api.get<TomTatQT>('/api/quan-tri-kho/tom-tat')
    loiTom.value = ''
  } catch (e) {
    if (laCong(e)) cong.value = e
    else loiTom.value = e instanceof LoiApi ? e.loi : ''
  }
  lanNap.value++
}
async function napLai() {
  try {
    tt.value = await api.get('/api/quan-tri-kho/trang-thai')
    cong.value = null
  } catch (e) {
    cong.value = e instanceof LoiApi ? e : null
    tt.value = null
    return
  }
  await napTom()
}
const v = useViec(() => { void napTom() })
watch(() => trangThai.lanDoiNguCanh, () => { void napLai() }, { immediate: true })

const nhanTrang = computed(() => (v.tt && tt.value?.nhan_viec.includes(v.tt.nhan) ? v.tt.nhan : ''))
const dangChay = computed(() => !!v.tt?.dang_chay)
const viecKhac = computed(() => dangChay.value && !nhanTrang.value)

const docLai = useHanhDong(async () => {
  await api.post('/api/quan-tri-kho/doc-lai')
  await napTom()
})
function ketQua(tb: ThongBaoQT[]) {
  thongBao.value = tb
  void napTom()
}
const cauDangChay = (t: TrangThaiViec) => `Đang chạy: ${t.nhan} (${t.da_chay})`
const cauKetQua = (t: TrangThaiViec) => `${t.nhan}: ${t.ket_qua === 'xong' ? 'xong' : 'dừng / có lỗi'} sau ${t.da_chay}.`
</script>

<template>
  <BlockedPageNotice v-if="cong" :loi="cong" />
  <div v-else-if="tt" class="flex flex-col gap-4">
    <template v-for="(t, i) in thongBao" :key="i">
      <p v-if="t.muc === 'caption'" class="text-xs text-[var(--gtdd-chu-phu)]">{{ t.cau }}</p>
      <HopThongBao v-else :muc="t.muc" :cau="t.cau" />
    </template>
    <div class="flex items-center gap-3">
      <p class="min-w-0 flex-1 text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="tt.chu_thich" /></p>
      <UButton label="↻ Đọc lại" color="neutral" variant="outline" title="Đọc lại số liệu từ kho (bình thường nhớ 30 giây)"
               :loading="docLai.dang.value" @click="docLai.chay()" />
    </div>
    <JobPanel v-if="nhanTrang" :nhan="nhanTrang" :canh-bao-dung="CANH_BAO_DUNG" muc-dang-chay="warning" tieu-de-log="Log lệnh vừa chạy"
              :so-dong-chay="40" :so-dong-xong="80" :cau-dang-chay="cauDangChay" :cau-ket-qua="cauKetQua" />
    <p v-else-if="viecKhac" class="text-xs text-[var(--gtdd-chu-phu)]">
      Đang có việc khác chạy ({{ v.tt?.nhan }}) — các lệnh ở trang này chờ xong mới bấm được.
    </p>
    <HopThongBao v-if="loiTom" muc="error" :cau="loiTom" />
    <UTabs v-if="tom" :items="TAB" default-value="tv" variant="link" class="w-full">
      <template #tv><TabThanhVien :tom="tom" :khoa="dangChay" :lan-nap="lanNap" @ket-qua="ketQua" /></template>
      <template #vn><TabViecNen :tom="tom" :khoa="dangChay" :lan-nap="lanNap" @ket-qua="ketQua" /></template>
      <template #khoa><TabKhoa :tom="tom" @ket-qua="ketQua" /></template>
      <template #cd><TabCheDo /></template>
    </UTabs>
    <KhungCho v-else-if="!loiTom" :dong="6" cau="Đang đọc số liệu kho…" />
  </div>
  <KhungCho v-else :dong="6" cau="Đang đọc trạng thái kho…" />
</template>
