<script setup lang="ts">
// Nhóm Kho Drive của trang Quản trị (13/11/2026, người dùng: "tích hợp cả phần quản trị kho vào đây" — trước đó là trang Quản trị kho
// riêng; 07 phần Quản trị kho, "Bổ sung sau soát" D). Máy chủ: ui/api/routers/quan_tri_kho.py — cổng ở máy chủ: chế độ máy (409
// chi_che_do_kho), ba cổng của vỏ, máy thành viên (403 khong_du_quyen) → BlockedPageNotice thay thân mục.
// Một bản cho cả bốn mục của nhóm (trang giữ thành phần này khi chuyển giữa các mục — `muc` chọn phần thân): thông báo kết quả thao tác
// vừa làm → hàng đầu (chú thích tài khoản kho + ↻ Đọc lại) → khung việc (ba lệnh việc nền, hộp vàng "Đang chạy: …" + 40 dòng log + ⏹
// Dừng → Xác nhận dừng; xong: kết quả + log 80 dòng, mở sẵn khi lỗi) hoặc câu "đang có việc khác chạy" → thân của mục đang mở (Địa bàn
// & thành viên · Việc nền · Khóa · Chế độ kho). Việc vừa xong / ngữ cảnh đổi / sau mỗi thao tác → đọc lại số liệu.
// Máy chưa có / hết hiệu lực token TÀI KHOẢN KHO (401 can_dang_nhap_tai_khoan_kho — máy quản trị chạy chế độ máy, 13/11/2026): dưới câu
// báo có nút Đăng nhập tài khoản kho (POST /dang-nhap-kho mở trang Google trên máy này; hỏi kết quả theo mã lượt 1,5 s / lần; Hủy đăng
// nhập) — xong thì đọc lại nhóm.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api, laCong, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao as baoNoi } from '../../api/thong-bao'
import { trangThai } from '../../api/trang-thai'
import { useViec, type TrangThaiViec } from '../../api/viec'
import BlockedPageNotice from '../chung/BlockedPageNotice.vue'
import HopThongBao from '../chung/HopThongBao.vue'
import JobPanel from '../chung/JobPanel.vue'
import KhungCho from '../chung/KhungCho.vue'
import MarkdownNhe from '../chung/MarkdownNhe.vue'
import type { ThongBaoQT, TomTatQT } from './kieu'
import TabCheDo from './TabCheDo.vue'
import TabKhoa from './TabKhoa.vue'
import TabThanhVien from './TabThanhVien.vue'
import TabViecNen from './TabViecNen.vue'

const CANH_BAO_DUNG = 'Dừng giữa chừng: lệnh có thể mới làm được một phần — xem log rồi chạy lại.'

defineProps<{ muc: 'kho_thanh_vien' | 'kho_viec_nen' | 'kho_khoa' | 'kho_che_do' }>()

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

// ---- đăng nhập tài khoản kho (máy chưa có token kho / token hết hiệu lực)
const MA_TK_KHO = 'can_dang_nhap_tai_khoan_kho'
const dnLan = ref('')                                                // mã lượt đang chờ đăng nhập ('' = không chờ)
const dnLoi = ref<{ loi: string; chi_tiet: string } | null>(null)
let henDn: ReturnType<typeof setTimeout> | null = null
async function hoiDangNhap() {
  if (!dnLan.value) return
  try {
    const r = await api.get<{ xong: boolean; thanh_cong: boolean; loi: string; chi_tiet: string }>(`/api/quan-tri-kho/dang-nhap-kho/${dnLan.value}`)
    if (!r.xong) {
      henDn = setTimeout(() => { void hoiDangNhap() }, 1500)
      return
    }
    dnLan.value = ''
    if (r.thanh_cong) {
      baoNoi('Đã đăng nhập tài khoản kho.', 'success')
      await napLai()
    } else dnLoi.value = { loi: r.loi, chi_tiet: r.chi_tiet }
  } catch (e) {
    dnLan.value = ''
    dnLoi.value = { loi: e instanceof LoiApi ? e.loi : 'Không hỏi được kết quả đăng nhập — bấm lại.', chi_tiet: '' }
  }
}
const dangNhapKho = useHanhDong(async () => {
  dnLoi.value = null
  dnLan.value = (await api.post<{ lan: string }>('/api/quan-tri-kho/dang-nhap-kho')).lan
  void hoiDangNhap()
})
const huyDangNhapKho = useHanhDong(async () => { await api.post('/api/quan-tri-kho/dang-nhap-kho/huy') })
onBeforeUnmount(() => { if (henDn) clearTimeout(henDn) })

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
  <div v-if="cong" class="flex flex-col gap-3">
    <BlockedPageNotice :loi="cong" />
    <template v-if="cong.ma === MA_TK_KHO">
      <UAlert v-if="dnLan" color="neutral" variant="subtle"
              description="Đang chờ bạn đăng nhập tài khoản kho trong cửa sổ trình duyệt vừa mở…" />
      <UAlert v-if="dnLoi" color="error" variant="subtle" :description="dnLoi.loi" />
      <pre v-if="dnLoi?.chi_tiet" class="gtdd-log">{{ dnLoi.chi_tiet }}</pre>
      <div class="flex gap-2">
        <UButton v-if="!dnLan" label="Đăng nhập tài khoản kho" color="primary" :loading="dangNhapKho.dang.value" @click="dangNhapKho.chay()" />
        <UButton v-else label="Hủy đăng nhập" color="neutral" variant="outline" :loading="huyDangNhapKho.dang.value" @click="huyDangNhapKho.chay()" />
      </div>
    </template>
  </div>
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
      Đang có việc khác chạy ({{ v.tt?.nhan }}) — các lệnh của nhóm Kho Drive chờ xong mới bấm được.
    </p>
    <HopThongBao v-if="loiTom" muc="error" :cau="loiTom" />
    <section v-if="tom" class="gtdd-qt-the">
      <TabThanhVien v-if="muc === 'kho_thanh_vien'" :tom="tom" :khoa="dangChay" :lan-nap="lanNap" @ket-qua="ketQua" />
      <TabViecNen v-else-if="muc === 'kho_viec_nen'" :tom="tom" :khoa="dangChay" :lan-nap="lanNap" @ket-qua="ketQua" />
      <TabKhoa v-else-if="muc === 'kho_khoa'" :tom="tom" @ket-qua="ketQua" />
      <TabCheDo v-else />
    </section>
    <KhungCho v-else-if="!loiTom" :dong="6" cau="Đang đọc số liệu kho…" />
  </div>
  <KhungCho v-else :dong="6" cau="Đang đọc trạng thái kho…" />
</template>
