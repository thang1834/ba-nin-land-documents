<script setup lang="ts">
// Cửa sổ vỏ của app Windows (docs/app-windows.md): tài khoản (đăng nhập Gmail vào máy chủ trung tâm), trạng thái giao diện trên máy
// (máy chủ 127.0.0.1:8501), Khởi động / Mở giao diện, cài đặt, và báo có bản app mới (nút Cập nhật). Các trang làm việc mở ở cửa sổ thứ hai trỏ thẳng vào máy chủ đó — vỏ không chứa trang nghiệp vụ nào.
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { MAY_CHU_MAC_DINH, NHIP_KIEM_MS, taoVo } from './dung-vo'
import QuanTri from './QuanTri.vue'

const { tt, coGoiMoi, veMayChuMacDinh, nap, kiem, chonThuMuc, khoiDong, mo, luuMayChu, dangNhap, huyDangNhap, dangXuat, kiemBan, capNhat } = taoVo()
// Chữ gợi ý để ở đây, không viết thẳng trong mẫu: vue-tsc 3.3 báo lỗi kiểu giả ("Property 'value' does not exist") cho biểu thức
// đứng cùng thẻ với một thuộc tính tĩnh có "//"
const GOI_Y_MAY_CHU = 'https://…'
let hen: ReturnType<typeof setInterval> | undefined
// Ô địa chỉ máy chủ chỉ cho quản trị viên (người dùng chốt 15/11/2026: "Khi chạy app chỉ cần đăng nhập"), ở mục Máy chủ của thẻ Quản trị
// (16/11/2026: "phần này cho vào quản trị nhé")
const laQuanTri = computed(() => tt.toi?.nguoi.vai === 'admin')
const GOI_Y_O_DIA_CHI = `Xóa trống rồi Lưu = về máy chủ mặc định (${MAY_CHU_MAC_DINH}).`
// Thẻ Quản trị (người dùng, quyền địa bàn, thiết bị, nhật ký của máy chủ trung tâm) — chỉ quản trị viên thấy (người dùng chốt 16/11/2026)
const the = ref('chung')
const CAC_THE = [{ label: 'Chung', value: 'chung', icon: 'lucide:house' }, { label: 'Quản trị', value: 'quan_tri', icon: 'lucide:shield' }]
watch(laQuanTri, co => { if (!co) the.value = 'chung' })

onMounted(async () => {
  await nap()
  hen = setInterval(() => { if (tt.trangThai !== 'dang_khoi_dong') void kiem() }, NHIP_KIEM_MS)
})
onUnmounted(() => clearInterval(hen))

const nhan = computed(() => ({
  dang_kiem: { chu: 'Đang kiểm…', mau: 'neutral' as const },
  chay: { chu: 'Đang chạy', mau: 'success' as const },
  tat: { chu: 'Chưa chạy', mau: 'neutral' as const },
  dang_khoi_dong: { chu: 'Đang khởi động…', mau: 'warning' as const },
}[tt.trangThai]))
// Dải "Có bản mới": bản app và / hoặc gói mã của thư mục Bá Nin (trang + bước xử lý) — một nút Cập nhật làm cả hai
const tieuDeBanMoi = computed(() => {
  const phan = [tt.banMoi && `app ${tt.banMoi}`, coGoiMoi() && `trang và bước xử lý (${tt.goiMa?.ban_moi || 'bản mới'})`].filter(Boolean)
  return `Có bản mới: ${phan.join(', ')}`
})
const moTaBanMoi = computed(() => {
  if (tt.tienDo) return tt.tienDo
  const cau = [tt.ghiChuBan, coGoiMoi() ? tt.goiMa?.ghi_chu : ''].filter((c): c is string => !!c)
  if (coGoiMoi() && tt.trangThai === 'chay') cau.push('Cập nhật sẽ tắt giao diện trên máy (cả việc đang chạy) rồi bật lại.')
  return cau.map(c => (/[.!?…]$/.test(c) ? c : `${c}.`)).join(' ') || undefined
})
const DONG_GOI = {
  chua_chon: '',
  ma_nguon: 'thư mục mã nguồn — cập nhật bằng git pull',
  chua_dang_nhap: 'đăng nhập để kiểm bản mới',
  chua_phat_hanh: 'máy chủ chưa phát hành bản cho loại gói này',
  moi_nhat: 'mới nhất',
  co_ban_moi: 'có bản mới',
}
const TEN_VAI = { admin: 'Quản trị viên', nhan_vien: 'Nhân viên' }
const TEN_QUYEN = { sua: 'sửa', xem: 'chỉ xem' }
</script>

<template>
  <UApp>
    <main class="mx-auto flex min-h-full max-w-xl flex-col gap-4 p-5">
      <h1 class="text-lg font-semibold">Bá Nin Land Documents</h1>

      <UAlert v-if="tt.banMoi || coGoiMoi()" color="primary" variant="subtle" icon="lucide:download" data-thu="ban-moi"
        :title="tieuDeBanMoi" :description="moTaBanMoi"
        :actions="[{ label: 'Cập nhật', loading: tt.dangCapNhat, onClick: capNhat }]" />
      <UAlert v-if="tt.loiCapNhat" color="error" variant="subtle" icon="lucide:circle-alert" :description="tt.loiCapNhat" />

      <UTabs v-if="laQuanTri" v-model="the" :items="CAC_THE" :content="false" data-thu="cac-the" />
      <QuanTri v-if="laQuanTri && the === 'quan_tri'" :may-chu="tt.mayChu" :email-toi="tt.toi?.nguoi.email ?? ''">
        <template #may-chu>
          <UCard data-thu="dia-chi-may-chu">
            <UFormField label="Địa chỉ máy chủ trung tâm" :error="tt.loiCaiDat || undefined" :help="tt.daLuu ? 'Đã lưu.' : GOI_Y_O_DIA_CHI">
              <div class="flex gap-2">
                <UInput v-model="tt.mayChuNhap" :placeholder="GOI_Y_MAY_CHU" class="flex-1" @keydown.enter="luuMayChu" />
                <UButton color="neutral" variant="outline" :disabled="tt.mayChuNhap === tt.mayChu" @click="luuMayChu">Lưu</UButton>
              </div>
            </UFormField>
          </UCard>
        </template>
      </QuanTri>

      <template v-else>
      <UCard>
        <template #header>
          <div class="flex items-center justify-between">
            <span class="font-medium">Tài khoản</span>
            <UBadge v-if="tt.toi" color="success" variant="subtle" data-thu="tai-khoan">Đã đăng nhập</UBadge>
          </div>
        </template>
        <div class="flex flex-col gap-3">
          <template v-if="tt.toi">
            <div>
              <p class="font-medium">{{ tt.toi.nguoi.ho_ten || tt.toi.nguoi.email }}</p>
              <p class="text-sm text-muted">{{ tt.toi.nguoi.email }} · {{ TEN_VAI[tt.toi.nguoi.vai] }}</p>
            </div>
            <p v-if="tt.toi.nguoi.vai === 'admin'" class="text-sm text-muted">Được làm ở mọi địa bàn.</p>
            <p v-else-if="!tt.toi.quyen.length" class="text-sm text-muted">Chưa được giao địa bàn nào — nhờ quản trị cấp quyền.</p>
            <ul v-else class="text-sm">
              <li v-for="q in tt.toi.quyen" :key="q.dia_ban">{{ q.ten_xa }} — {{ TEN_QUYEN[q.vai] }}</li>
            </ul>
          </template>
          <p v-else-if="tt.dangDangNhap" class="text-sm text-muted">Làm tiếp ở trình duyệt vừa mở: chọn Gmail của bạn. Xong thì quay lại đây.</p>
          <UAlert v-if="tt.loiTaiKhoan" color="error" variant="subtle" icon="lucide:circle-alert" :description="tt.loiTaiKhoan" />
          <div v-if="tt.mayChu" class="flex gap-2">
            <UButton v-if="tt.toi" icon="lucide:log-out" color="neutral" variant="outline" @click="dangXuat">Đăng xuất</UButton>
            <template v-else>
              <UButton icon="lucide:log-in" :loading="tt.dangDangNhap" @click="dangNhap">Đăng nhập bằng Gmail</UButton>
              <UButton v-if="tt.dangDangNhap" color="neutral" variant="outline" @click="huyDangNhap">Hủy</UButton>
            </template>
          </div>
        </div>
      </UCard>

      <UCard>
        <template #header>
          <div class="flex items-center justify-between">
            <span class="font-medium">Giao diện trên máy</span>
            <UBadge :color="nhan.mau" variant="subtle" data-thu="trang-thai">{{ nhan.chu }}</UBadge>
          </div>
        </template>
        <div class="flex flex-col gap-3">
          <UFormField label="Thư mục Bá Nin">
            <div class="flex gap-2">
              <UInput :model-value="tt.thuMuc" readonly placeholder="Chưa chọn" class="flex-1" />
              <UButton icon="lucide:folder-open" color="neutral" variant="outline" @click="chonThuMuc">Chọn thư mục</UButton>
            </div>
          </UFormField>
          <UAlert v-if="tt.loi" color="error" variant="subtle" icon="lucide:circle-alert" :description="tt.loi" />
          <div class="flex gap-2">
            <UButton v-if="tt.trangThai !== 'chay'" icon="lucide:play" :loading="tt.trangThai === 'dang_khoi_dong'"
              :disabled="tt.trangThai === 'dang_kiem'" @click="khoiDong">Khởi động</UButton>
            <UButton icon="lucide:external-link" :disabled="tt.trangThai !== 'chay'" @click="mo">Mở giao diện</UButton>
          </div>
        </div>
      </UCard>

      <UCard>
        <template #header><span class="font-medium">Cài đặt</span></template>
        <div class="flex items-center justify-between text-sm text-muted">
          <span data-thu="ban-nay">App bản {{ tt.banNay }}<template v-if="tt.daKiemBan && !tt.banMoi"> — đang dùng bản mới nhất</template></span>
          <UButton variant="link" color="neutral" size="sm" :loading="tt.dangKiemBan" :disabled="!tt.mayChu" @click="kiemBan(true)">Kiểm tra bản mới</UButton>
        </div>
        <p v-if="tt.goiMa && tt.goiMa.trang_thai !== 'chua_chon'" class="mt-1 text-sm text-muted" data-thu="goi-ma">
          Thư mục Bá Nin<template v-if="tt.goiMa.dang_co">: {{ tt.goiMa.dang_co }}</template> — {{ DONG_GOI[tt.goiMa.trang_thai] }}
        </p>
        <div v-if="tt.mayChu !== MAY_CHU_MAC_DINH" class="mt-1 flex items-center justify-between text-sm text-muted" data-thu="may-chu-khac">
          <span>Máy chủ: {{ tt.mayChu }}</span>
          <UButton variant="link" color="neutral" size="sm" @click="veMayChuMacDinh">Về máy chủ mặc định</UButton>
        </div>
      </UCard>
      </template>
    </main>
  </UApp>
</template>
