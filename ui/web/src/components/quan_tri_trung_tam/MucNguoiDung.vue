<script setup lang="ts">
// Mục Người dùng của máy chủ trung tâm ở trang Quản trị: ai đăng nhập được app (Gmail) và làm được ở xã nào. Trước app 0.5.0 là phần
// Người dùng của thẻ Quản trị trong cửa sổ vỏ (vo_app QuanTri.vue); 16/11/2026 người dùng: "ở ngoài chỉ đăng nhập thôi vào giao diện chính
// có page của quản trị chứ không để ở màn chờ này nha" → chuyển vào trang Quản trị, gọi thẳng máy chủ trung tâm (quan-tri-trung-tam.ts).
// Bảng chỉ đọc (BangDuLieu: STT, sắp, tìm), sửa qua cột thao tác mở hộp (người dùng: "sử dụng component table với các cột action"):
// nút Thêm người (hộp Gmail + họ tên + vai); hộp Sửa của mỗi người: cấp / bỏ quyền từng xã (sửa / chỉ xem), đổi vai, khóa (bấm hai lần) /
// mở khóa. Không tự khóa hay tự bỏ quyền quản trị của chính mình (Gmail lấy từ GET /api/v1/toi). Người khác vừa sửa cùng người (409) →
// hiện câu của máy chủ rồi nạp lại bản mới; hộp Sửa giữ theo số người nên hiện ngay bản mới.
import { computed, onMounted, ref } from 'vue'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import { KHONG_TU_KHOA, taoHaiLan, taoQuanTri, TEN_QUYEN, TEN_VAI, type NguoiDung, type VaiDiaBan, type VaiNguoi } from './quan-tri-trung-tam'

const { tt, nap, themNguoi, suaNguoi, datQuyen, tenXa, laToi } = taoQuanTri()
const haiLan = taoHaiLan()
onMounted(nap)

const CHON_VAI = [{ label: TEN_VAI.nhan_vien, value: 'nhan_vien' }, { label: TEN_VAI.admin, value: 'admin' }]
const CHON_QUYEN = [{ label: 'Sửa', value: 'sua' }, { label: 'Chỉ xem', value: 'xem' }]

const chuQuyen = (n: NguoiDung) => (n.vai === 'admin' ? 'Mọi địa bàn' : n.quyen.map(q => `${tenXa(q.dia_ban)} (${TEN_QUYEN[q.vai]})`).join(', '))
const COT: Cot<NguoiDung>[] = [
  { khoa: 'nguoi', nhan: 'Người dùng', giaTri: n => `${n.ho_ten} ${n.email}` },
  { khoa: 'vai', nhan: 'Vai', giaTri: n => TEN_VAI[n.vai] },
  { khoa: 'quyen', nhan: 'Địa bàn', giaTri: chuQuyen, khongSap: true, lop: 'whitespace-normal' },
  { khoa: 'khoa', nhan: 'Trạng thái', giaTri: n => (n.khoa ? 'Đã khóa' : '') },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]

/** Báo xong bằng thông báo nổi; lỗi nằm ở tt.loi (UAlert trong hộp đang mở, không thì đầu mục). */
function bao(ok: boolean) {
  if (ok && tt.xong) thongBao(tt.xong, 'success')
  return ok
}

// ---- hộp Thêm người
const moThem = ref(false)
const moi = ref({ email: '', hoTen: '', vai: 'nhan_vien' as VaiNguoi })
function moHopThem() {
  moi.value = { email: '', hoTen: '', vai: 'nhan_vien' }
  tt.loi = ''
  moThem.value = true
}
async function them() {
  if (!moi.value.email.trim() || tt.dang) return
  if (bao(await themNguoi(moi.value.email, moi.value.hoTen, moi.value.vai))) moThem.value = false
}

// ---- hộp Sửa: giữ số người, không giữ bản cũ — nạp lại (sau 409, sau cấp quyền) thì hộp hiện ngay bản mới
const suaId = ref<number | null>(null)
const dangSua = computed(() => tt.nguoi.find(n => n.id === suaId.value) ?? null)
const moSua = computed({ get: () => !!dangSua.value, set: m => { if (!m) suaId.value = null } })
const quyenMoi = ref({ diaBan: '', vai: 'sua' as VaiDiaBan })
function moHopSua(n: NguoiDung) {
  tt.loi = ''
  haiLan.huy()
  quyenMoi.value = { diaBan: '', vai: 'sua' }
  suaId.value = n.id
}
const hopMo = computed(() => moThem.value || moSua.value)

const chuaCo = (n: NguoiDung) => tt.diaBan.filter(d => !n.quyen.some(q => q.dia_ban === d.ma)).map(d => ({ label: d.ten_xa, value: d.ma }))
async function capQuyen(n: NguoiDung) {
  if (!quyenMoi.value.diaBan) return
  if (bao(await datQuyen(n, quyenMoi.value.diaBan, quyenMoi.value.vai))) quyenMoi.value.diaBan = ''
}
async function doiVai(n: NguoiDung) {
  haiLan.huy()
  bao(await suaNguoi(n, { vai: n.vai === 'admin' ? 'nhan_vien' : 'admin' }))
}
</script>

<template>
  <section class="gtdd-qt-the">
    <div class="flex flex-wrap items-center gap-2">
      <h2 class="min-w-0 flex-1 font-semibold">Người dùng</h2>
      <UButton label="Tải lại" :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" size="sm" :loading="tt.dang && !hopMo" @click="nap" />
      <UButton label="Thêm người" :icon="bieuTuong('add')" color="primary" size="sm" @click="moHopThem" />
    </div>
    <UAlert v-if="tt.loi && !hopMo" color="error" variant="subtle" :description="tt.loi" />

    <BangDuLieu v-if="tt.nguoi.length || !tt.daNap" :cot="COT" :dong="tt.nguoi" :khoa-dong="n => String(n.id)" :nhan-dong="n => n.email"
                :dang-tai="!tt.daNap" @bam="moHopSua">
      <template #o-nguoi="{ dong }">
        <div class="flex items-baseline gap-1.5">
          <span class="font-medium">{{ dong.ho_ten || dong.email }}</span>
          <UBadge v-if="laToi(dong)" label="Bạn" color="neutral" variant="subtle" size="sm" />
        </div>
        <div v-if="dong.ho_ten" class="text-xs text-[var(--gtdd-chu-phu)]">{{ dong.email }}</div>
      </template>
      <template #o-quyen="{ dong }">
        <span v-if="dong.vai === 'admin'" class="text-[var(--gtdd-chu-phu)]">Mọi địa bàn</span>
        <div v-else-if="dong.quyen.length" class="flex min-w-[200px] flex-wrap gap-1">
          <UBadge v-for="q in dong.quyen" :key="q.dia_ban" :label="`${tenXa(q.dia_ban)} · ${TEN_QUYEN[q.vai]}`"
                  :color="q.vai === 'sua' ? 'success' : 'neutral'" variant="subtle" size="sm" />
        </div>
        <span v-else class="text-[var(--gtdd-chu-phu)]">Chưa có xã nào</span>
      </template>
      <template #o-khoa="{ dong }">
        <UBadge v-if="dong.khoa" label="Đã khóa" color="error" variant="subtle" />
      </template>
      <template #o-thao_tac="{ dong }">
        <div class="flex justify-end gap-1 whitespace-nowrap">
          <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs"
                   :aria-label="`Sửa ${dong.email}`" @click="moHopSua(dong)" />
        </div>
      </template>
    </BangDuLieu>
    <UEmpty v-else-if="!tt.loi" :icon="bieuTuong('admin_panel_settings')" title="Chưa có người dùng nào"
            description="Bấm Thêm người để cho một Gmail đăng nhập app." variant="naked" />

    <UModal v-model:open="moThem" title="Thêm người" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div class="flex flex-col gap-3">
          <UFormField label="Gmail" help="Người được thêm đăng nhập app bằng đúng Gmail này.">
            <UInput v-model="moi.email" type="email" placeholder="ten@gmail.com" class="w-full" @keydown.enter="them" />
          </UFormField>
          <UFormField label="Họ tên" help="Để trống thì lấy tên trong tài khoản Google.">
            <UInput v-model="moi.hoTen" class="w-full" />
          </UFormField>
          <UFormField label="Vai" help="Nhân viên cần được cấp quyền từng xã mới làm được; quản trị viên làm được ở mọi xã.">
            <USelect v-model="moi.vai" :items="CHON_VAI" class="w-full" />
          </UFormField>
          <UAlert v-if="tt.loi" color="error" variant="subtle" :description="tt.loi" />
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton label="Thêm" :icon="bieuTuong('add')" color="primary" class="flex-1 justify-center" :disabled="!moi.email.trim()"
                   :loading="tt.dang" @click="them" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="moThem = false" />
        </div>
      </template>
    </UModal>

    <UModal v-model:open="moSua" :title="`Sửa ${dangSua ? dangSua.ho_ten || dangSua.email : ''}`" :ui="{ content: 'max-w-lg' }">
      <template #body>
        <div v-if="dangSua" class="flex flex-col gap-4">
          <p class="text-sm text-[var(--gtdd-chu-phu)]">
            {{ dangSua.email }} · {{ TEN_VAI[dangSua.vai] }}<template v-if="dangSua.khoa"> · đã khóa</template>
          </p>

          <div class="flex flex-col gap-2">
            <h3 class="text-sm font-medium">Địa bàn được làm</h3>
            <p v-if="dangSua.vai === 'admin'" class="text-sm text-[var(--gtdd-chu-phu)]">Quản trị viên làm được ở mọi địa bàn.</p>
            <template v-else>
              <p v-if="!dangSua.quyen.length" class="text-sm text-[var(--gtdd-chu-phu)]">Chưa có xã nào.</p>
              <div v-for="q in dangSua.quyen" :key="q.dia_ban" class="flex items-center justify-between gap-2 text-sm">
                <span>{{ tenXa(q.dia_ban) }} — {{ TEN_QUYEN[q.vai] }}</span>
                <UButton label="Bỏ quyền" :icon="bieuTuong('delete')" color="neutral" variant="ghost" size="xs" :disabled="tt.dang"
                         :aria-label="`Bỏ quyền ở ${tenXa(q.dia_ban)}`" @click="datQuyen(dangSua, q.dia_ban, 'bo').then(bao)" />
              </div>
              <div v-if="chuaCo(dangSua).length" class="flex items-center gap-2">
                <USelect v-model="quyenMoi.diaBan" :items="chuaCo(dangSua)" placeholder="Chọn xã" class="min-w-0 flex-1" aria-label="Xã cấp quyền" />
                <USelect v-model="quyenMoi.vai" :items="CHON_QUYEN" class="w-28" aria-label="Quyền" />
                <UButton label="Cấp quyền" :icon="bieuTuong('add')" color="neutral" variant="outline" size="sm"
                         :disabled="!quyenMoi.diaBan || tt.dang" @click="capQuyen(dangSua)" />
              </div>
            </template>
          </div>

          <div class="flex flex-wrap gap-2">
            <UButton :label="dangSua.vai === 'admin' ? 'Đổi thành nhân viên' : 'Đổi thành quản trị viên'" :icon="bieuTuong('swap_horiz')"
                     color="neutral" variant="outline" size="sm" :disabled="tt.dang || laToi(dangSua)" @click="doiVai(dangSua)" />
            <UButton v-if="dangSua.khoa" label="Mở khóa" :icon="bieuTuong('lock_open')" color="neutral" variant="outline" size="sm"
                     :disabled="tt.dang" @click="suaNguoi(dangSua, { khoa: false }).then(bao)" />
            <UButton v-else :label="haiLan.cho.value === `khoa:${dangSua.id}` ? 'Bấm lần nữa để khóa' : 'Khóa'" :icon="bieuTuong('block')"
                     color="error" variant="outline" size="sm" :disabled="tt.dang || laToi(dangSua)"
                     @click="haiLan.bam(`khoa:${dangSua.id}`, () => suaNguoi(dangSua!, { khoa: true }).then(bao))" />
          </div>
          <p v-if="laToi(dangSua)" class="text-sm text-[var(--gtdd-chu-phu)]">{{ KHONG_TU_KHOA }}</p>
          <UAlert v-if="tt.loi" color="error" variant="subtle" :description="tt.loi" />
        </div>
      </template>
      <template #footer>
        <UButton label="Đóng" color="neutral" variant="outline" class="w-full justify-center" @click="suaId = null" />
      </template>
    </UModal>
  </section>
</template>
