<script setup lang="ts">
// Thẻ Quản trị của cửa sổ vỏ (docs/app-windows.md mục 5f) — chỉ hiện với quản trị viên: người dùng + quyền địa bàn, thiết bị, nhật ký
// của máy chủ trung tâm, và mục Máy chủ (ô địa chỉ máy chủ trung tâm — App.vue đưa vào qua slot may-chu). Thao tác khóa người / thu hồi máy bấm hai lần (lần đầu nút đổi thành "Bấm lần nữa để …").
import { onMounted, ref } from 'vue'
import { gio, moTaNhatKy, taoQuanTri, TEN_QUYEN, TEN_VAI, tenBan, type NguoiDung, type VaiDiaBan, type VaiNguoi } from './quan-tri'

const props = defineProps<{ mayChu: string, emailToi: string }>()
const { tt, nap, themNguoi, suaNguoi, datQuyen, napThietBi, thuHoi, napNhatKy, emailCua, tenXa } = taoQuanTri(() => props.mayChu)

const muc = ref('nguoi')
const MUC = [
  { label: 'Người dùng', value: 'nguoi', icon: 'lucide:users' },
  { label: 'Thiết bị', value: 'thiet_bi', icon: 'lucide:monitor-smartphone' },
  { label: 'Nhật ký', value: 'nhat_ky', icon: 'lucide:scroll-text' },
  { label: 'Máy chủ', value: 'may_chu', icon: 'lucide:server' },
]
const CHON_VAI = [{ label: TEN_VAI.nhan_vien, value: 'nhan_vien' }, { label: TEN_VAI.admin, value: 'admin' }]
const CHON_QUYEN = [{ label: 'Sửa', value: 'sua' }, { label: 'Chỉ xem', value: 'xem' }]

const moi = ref({ email: '', hoTen: '', vai: 'nhan_vien' as VaiNguoi })
const moRong = ref<number | null>(null)
const quyenMoi = ref({ diaBan: '', vai: 'sua' as VaiDiaBan })
/** Khóa của thao tác đang chờ bấm lần hai ("khoa:<id>", "thu_hoi:<id>"). */
const xacNhan = ref('')

onMounted(nap)

async function doiMuc(v: string | number) {
  muc.value = String(v)
  xacNhan.value = ''
  if (muc.value === 'thiet_bi') await napThietBi()
  else if (muc.value === 'nhat_ky') await napNhatKy()
  else if (muc.value === 'nguoi') await nap()
}

async function them() {
  if (await themNguoi(moi.value.email, moi.value.hoTen, moi.value.vai)) moi.value = { email: '', hoTen: '', vai: 'nhan_vien' }
}

function haiLan(khoa: string, lam: () => unknown) {
  if (xacNhan.value !== khoa) {
    xacNhan.value = khoa
    return
  }
  xacNhan.value = ''
  void lam()
}

const chuaCo = (n: NguoiDung) => tt.diaBan.filter(d => !n.quyen.some(q => q.dia_ban === d.ma)).map(d => ({ label: d.ten_xa, value: d.ma }))

async function capQuyen(n: NguoiDung) {
  if (!quyenMoi.value.diaBan) return
  if (await datQuyen(n, quyenMoi.value.diaBan, quyenMoi.value.vai)) quyenMoi.value.diaBan = ''
}
</script>

<template>
  <div class="flex flex-col gap-3" data-thu="quan-tri">
    <UTabs :items="MUC" :model-value="muc" :content="false" variant="link" size="sm" @update:model-value="doiMuc" />
    <UAlert v-if="tt.loi" color="error" variant="subtle" icon="lucide:circle-alert" :description="tt.loi" data-thu="qt-loi" />
    <UAlert v-else-if="tt.xong" color="success" variant="subtle" icon="lucide:check" :description="tt.xong" data-thu="qt-xong" />

    <!-- Người dùng + quyền địa bàn -->
    <template v-if="muc === 'nguoi'">
      <UCard>
        <template #header><span class="font-medium">Thêm người</span></template>
        <div class="flex flex-col gap-2">
          <UInput v-model="moi.email" placeholder="ten@gmail.com" type="email" data-thu="qt-email" @keydown.enter="them" />
          <div class="flex gap-2">
            <UInput v-model="moi.hoTen" placeholder="Họ tên (để trống thì lấy tên Google)" class="flex-1" />
            <USelect v-model="moi.vai" :items="CHON_VAI" class="w-40" />
          </div>
          <div><UButton icon="lucide:user-plus" :loading="tt.dang" :disabled="!moi.email.trim()" data-thu="qt-them" @click="them">Thêm</UButton></div>
          <p class="text-sm text-muted">Người được thêm đăng nhập app bằng đúng Gmail này. Nhân viên cần được cấp quyền từng xã mới làm được.</p>
        </div>
      </UCard>

      <UCard v-for="n in tt.nguoi" :key="n.id" :data-thu="`qt-nguoi-${n.id}`">
        <div class="flex items-start justify-between gap-2">
          <div class="min-w-0">
            <p class="truncate font-medium">{{ n.ho_ten || n.email }}</p>
            <p class="truncate text-sm text-muted">{{ n.email }} · {{ TEN_VAI[n.vai] }}</p>
          </div>
          <div class="flex shrink-0 items-center gap-1">
            <UBadge v-if="n.khoa" color="error" variant="subtle">Đã khóa</UBadge>
            <UButton size="sm" color="neutral" variant="ghost" :icon="moRong === n.id ? 'lucide:chevron-up' : 'lucide:chevron-down'"
              :aria-label="moRong === n.id ? 'Thu gọn' : 'Mở rộng'" @click="moRong = moRong === n.id ? null : n.id; quyenMoi.diaBan = ''" />
          </div>
        </div>
        <p v-if="n.vai === 'admin'" class="mt-1 text-sm text-muted">Làm được ở mọi địa bàn.</p>
        <p v-else-if="!n.quyen.length" class="mt-1 text-sm text-muted">Chưa có địa bàn nào.</p>
        <ul v-else class="mt-1 text-sm">
          <li v-for="q in n.quyen" :key="q.dia_ban" class="flex items-center justify-between">
            <span>{{ tenXa(q.dia_ban) }} — {{ TEN_QUYEN[q.vai] }}</span>
            <UButton v-if="moRong === n.id" size="xs" color="neutral" variant="link" :disabled="tt.dang" @click="datQuyen(n, q.dia_ban, 'bo')">Bỏ quyền</UButton>
          </li>
        </ul>

        <div v-if="moRong === n.id" class="mt-3 flex flex-col gap-2 border-t border-default pt-3">
          <div v-if="n.vai !== 'admin' && chuaCo(n).length" class="flex gap-2">
            <USelect v-model="quyenMoi.diaBan" :items="chuaCo(n)" placeholder="Chọn xã" class="flex-1" />
            <USelect v-model="quyenMoi.vai" :items="CHON_QUYEN" class="w-28" />
            <UButton :disabled="!quyenMoi.diaBan || tt.dang" @click="capQuyen(n)">Cấp quyền</UButton>
          </div>
          <div class="flex flex-wrap gap-2">
            <UButton size="sm" color="neutral" variant="outline" :disabled="tt.dang || n.email === props.emailToi"
              @click="suaNguoi(n, { vai: n.vai === 'admin' ? 'nhan_vien' : 'admin' })">
              {{ n.vai === 'admin' ? 'Đổi thành nhân viên' : 'Đổi thành quản trị viên' }}
            </UButton>
            <UButton v-if="n.khoa" size="sm" color="neutral" variant="outline" :disabled="tt.dang" @click="suaNguoi(n, { khoa: false })">Mở khóa</UButton>
            <UButton v-else size="sm" color="error" variant="outline" :disabled="tt.dang || n.email === props.emailToi"
              @click="haiLan(`khoa:${n.id}`, () => suaNguoi(n, { khoa: true }))">
              {{ xacNhan === `khoa:${n.id}` ? 'Bấm lần nữa để khóa' : 'Khóa' }}
            </UButton>
          </div>
          <p v-if="n.email === props.emailToi" class="text-sm text-muted">Không tự khóa hay tự bỏ quyền quản trị của chính mình.</p>
        </div>
      </UCard>
    </template>

    <!-- Thiết bị -->
    <template v-else-if="muc === 'thiet_bi'">
      <p v-if="!tt.thietBi.length && !tt.dang" class="text-sm text-muted">Chưa có máy nào đăng nhập.</p>
      <UCard v-for="tb in tt.thietBi" :key="tb.id" :data-thu="`qt-thiet-bi-${tb.id}`">
        <div class="flex items-start justify-between gap-2">
          <div class="min-w-0 text-sm">
            <p class="truncate font-medium">{{ tb.ten }} <span class="text-muted">· số {{ tb.id }} · {{ tb.loai }} · bản {{ tenBan(tb.ban_app) }}</span></p>
            <p class="truncate text-muted">{{ emailCua(tb.nguoi_dung_id) }}</p>
            <p class="text-muted">Dùng cuối {{ gio(tb.dung_cuoi_luc) }}<template v-if="tb.thu_hoi_luc"> · thu hồi {{ gio(tb.thu_hoi_luc) }}</template></p>
          </div>
          <UBadge v-if="tb.thu_hoi_luc" color="neutral" variant="subtle">Đã thu hồi</UBadge>
          <UButton v-else size="sm" color="error" variant="outline" :disabled="tt.dang"
            @click="haiLan(`thu_hoi:${tb.id}`, () => thuHoi(tb))">
            {{ xacNhan === `thu_hoi:${tb.id}` ? 'Bấm lần nữa để thu hồi' : 'Thu hồi' }}
          </UButton>
        </div>
      </UCard>
    </template>

    <!-- Nhật ký -->
    <template v-else-if="muc === 'nhat_ky'">
      <USelect :model-value="tt.locNguoi ?? 0" class="w-full"
        :items="[{ label: 'Mọi người', value: 0 }, ...tt.nguoi.map(n => ({ label: n.email, value: n.id }))]"
        @update:model-value="v => { tt.locNguoi = Number(v) || null; void napNhatKy() }" />
      <ul class="flex flex-col divide-y divide-default text-sm" data-thu="qt-nhat-ky">
        <li v-for="d in tt.nhatKy" :key="d.id" class="py-1.5">
          <span class="text-muted">{{ gio(d.luc) }}</span> · {{ emailCua(d.nguoi_dung_id) || 'lệnh trên máy chủ' }}
          <template v-if="d.thiet_bi_id"> <span class="text-muted">(máy số {{ d.thiet_bi_id }})</span></template> — {{ moTaNhatKy(d) }}
        </li>
      </ul>
      <p v-if="!tt.nhatKy.length && !tt.dang" class="text-sm text-muted">Chưa có gì.</p>
      <div v-if="tt.conNhatKy"><UButton size="sm" color="neutral" variant="outline" :loading="tt.dang" @click="napNhatKy(true)">Xem cũ hơn</UButton></div>
    </template>

    <!-- Máy chủ: địa chỉ máy chủ trung tâm (người dùng 16/11/2026: "phần này cho vào quản trị nhé") -->
    <slot v-else name="may-chu" />
  </div>
</template>
