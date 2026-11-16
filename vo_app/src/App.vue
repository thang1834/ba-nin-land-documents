<script setup lang="ts">
// Cửa sổ vỏ của app Windows (docs/app-windows.md mục 1): chỉ màn đăng nhập Gmail vào máy chủ trung tâm. Đăng nhập xong (hay mở app còn
// phiên) app tự bật giao diện trên máy rồi vào thẳng — cửa sổ này ẩn đi. Nó chỉ hiện lại khi phải đăng nhập, chưa có / sai thư mục Bá Nin,
// giao diện không bật được, hoặc trang giao diện xin (đăng xuất, cập nhật, đổi thư mục / máy chủ — dung-vo.ts lamYeuCau). Tài khoản, bản
// app, thư mục ở trang Cài đặt của giao diện; quản trị máy chủ trung tâm ở trang Quản trị.
import { onMounted, onUnmounted } from 'vue'
import { MAY_CHU_MAC_DINH, taoVo } from './dung-vo'
import { ngheYeuCau } from './tauri'

const vo = taoVo()
const { tt } = vo
let huyNghe: (() => void) | undefined

onMounted(async () => {
  huyNghe = await ngheYeuCau(y => void vo.lamYeuCau(y))
  await vo.nap()
})
onUnmounted(() => huyNghe?.())
</script>

<template>
  <UApp>
    <main class="mx-auto flex min-h-full max-w-md flex-col justify-center gap-5 p-6">
      <h1 class="text-center text-xl font-semibold">Bá Nin Land Documents</h1>

      <!-- Đang mở / đang vào: chỉ dòng chờ -->
      <div v-if="tt.man === 'dang_mo' || tt.man === 'da_vao'" class="flex justify-center text-muted" data-thu="dang-mo">
        <UIcon name="lucide:loader-circle" class="size-6 animate-spin" />
      </div>
      <div v-else-if="tt.man === 'dang_vao'" class="flex flex-col items-center gap-3 text-sm text-muted" data-thu="dang-vao">
        <UIcon name="lucide:loader-circle" class="size-6 animate-spin" />
        <span>Đang bật giao diện trên máy…</span>
      </div>

      <!-- Đăng nhập -->
      <UCard v-else-if="tt.man === 'dang_nhap'" data-thu="man-dang-nhap">
        <div class="flex flex-col gap-3">
          <p class="text-sm text-muted">Đăng nhập bằng Gmail đã được quản trị cho phép.</p>
          <p v-if="tt.dangDangNhap" class="text-sm text-muted">Làm tiếp ở trình duyệt vừa mở: chọn Gmail của bạn. Xong thì quay lại đây.</p>
          <UAlert v-if="tt.loiTaiKhoan" color="error" variant="subtle" icon="lucide:circle-alert" :description="tt.loiTaiKhoan" />
          <div class="flex gap-2">
            <UButton icon="lucide:log-in" :loading="tt.dangDangNhap" @click="vo.dangNhap">Đăng nhập bằng Gmail</UButton>
            <UButton v-if="tt.dangDangNhap" color="neutral" variant="outline" @click="vo.huyDangNhap">Hủy</UButton>
          </div>
          <div v-if="tt.mayChu !== MAY_CHU_MAC_DINH" class="flex items-center justify-between text-sm text-muted" data-thu="may-chu-khac">
            <span class="truncate">Máy chủ: {{ tt.mayChu }}</span>
            <UButton variant="link" color="neutral" size="sm" @click="vo.veMayChuMacDinh">Về máy chủ mặc định</UButton>
          </div>
        </div>
      </UCard>

      <!-- Chưa có / sai thư mục Bá Nin -->
      <UCard v-else-if="tt.man === 'thu_muc'" data-thu="man-thu-muc">
        <div class="flex flex-col gap-3">
          <p class="text-sm">Chọn <b>Thư mục Bá Nin</b> trên máy này — thư mục có <code>chay_giao_dien.bat</code>.</p>
          <UAlert v-if="tt.loi" color="error" variant="subtle" icon="lucide:circle-alert" :description="tt.loi" />
          <div><UButton icon="lucide:folder-open" @click="vo.chonThuMuc">Chọn thư mục</UButton></div>
        </div>
      </UCard>

      <!-- Giao diện của thư mục khác đang giữ cổng 8501 -->
      <UCard v-else-if="tt.man === 'khac_thu_muc'" data-thu="man-khac-thu-muc">
        <div class="flex flex-col gap-3 text-sm">
          <p>Giao diện trên máy đang chạy từ thư mục khác:</p>
          <p class="break-all font-medium">{{ tt.thuMucChay || '(không rõ thư mục — giao diện bản cũ)' }}</p>
          <p class="text-muted">Thư mục đã chọn: <span class="break-all">{{ tt.thuMuc }}</span></p>
          <UAlert v-if="tt.loi" color="error" variant="subtle" icon="lucide:circle-alert" :description="tt.loi" />
          <div class="flex flex-wrap gap-2">
            <UButton v-if="tt.thuMucChay" @click="vo.dungThuMucDangChay">Dùng thư mục đang chạy</UButton>
            <UButton v-if="tt.thuMucChay" color="neutral" variant="outline" @click="vo.tatThuMucKia">Tắt giao diện kia</UButton>
            <UButton color="neutral" variant="outline" icon="lucide:folder-open" @click="vo.chonThuMuc">Chọn thư mục khác</UButton>
          </div>
        </div>
      </UCard>

      <!-- Cập nhật -->
      <UCard v-else-if="tt.man === 'cap_nhat'" data-thu="man-cap-nhat">
        <div class="flex flex-col gap-3 text-sm">
          <div v-if="tt.dangCapNhat" class="flex items-center gap-2 text-muted">
            <UIcon name="lucide:loader-circle" class="size-5 animate-spin" />
            <span>{{ tt.tienDo || 'Đang cập nhật…' }}</span>
          </div>
          <UAlert v-if="tt.loiCapNhat" color="error" variant="subtle" icon="lucide:circle-alert" :description="tt.loiCapNhat" />
          <div v-if="!tt.dangCapNhat" class="flex gap-2">
            <UButton icon="lucide:refresh-cw" @click="vo.capNhat">Thử lại</UButton>
            <UButton color="neutral" variant="outline" @click="vo.vao">Vào giao diện</UButton>
          </div>
        </div>
      </UCard>

      <!-- Lỗi khác (không bật được giao diện, địa chỉ máy chủ sai…) -->
      <UCard v-else data-thu="man-loi">
        <div class="flex flex-col gap-3">
          <UAlert color="error" variant="subtle" icon="lucide:circle-alert" :description="tt.loi || 'Có lỗi không lường trước — thử lại.'" />
          <div class="flex gap-2">
            <UButton icon="lucide:refresh-cw" @click="vo.vao">Thử lại</UButton>
            <UButton color="neutral" variant="outline" icon="lucide:folder-open" @click="vo.chonThuMuc">Chọn thư mục khác</UButton>
          </div>
        </div>
      </UCard>

      <p v-if="tt.banNay" class="text-center text-xs text-muted" data-thu="ban-nay">App bản {{ tt.banNay }}</p>
    </main>
  </UApp>
</template>
