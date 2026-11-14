<script setup lang="ts">
// Cửa sổ vỏ của app Windows (docs/app-windows.md): trạng thái giao diện trên máy (máy chủ 127.0.0.1:8501), Khởi động / Mở giao diện,
// và cài đặt. Các trang làm việc mở ở cửa sổ thứ hai trỏ thẳng vào máy chủ đó — vỏ không chứa trang nghiệp vụ nào.
import { computed, onMounted, onUnmounted } from 'vue'
import { NHIP_KIEM_MS, taoVo } from './dung-vo'

const { tt, nap, kiem, chonThuMuc, khoiDong, mo, luuMayChu } = taoVo()
// Chữ gợi ý để ở đây, không viết thẳng trong mẫu: vue-tsc 3.3 báo lỗi kiểu giả ("Property 'value' does not exist") cho biểu thức
// đứng cùng thẻ với một thuộc tính tĩnh có "//"
const GOI_Y_MAY_CHU = 'https://…'
let hen: ReturnType<typeof setInterval> | undefined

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
</script>

<template>
  <UApp>
    <main class="mx-auto flex h-full max-w-xl flex-col gap-4 p-5">
      <h1 class="text-lg font-semibold">Bá Nin Land Documents</h1>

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
        <UFormField label="Địa chỉ máy chủ trung tâm" :error="tt.loiCaiDat || undefined"
          :help="tt.daLuu ? 'Đã lưu.' : 'Dùng khi đăng nhập. Để trống nếu chưa có.'">
          <div class="flex gap-2">
            <UInput v-model="tt.mayChuNhap" :placeholder="GOI_Y_MAY_CHU" class="flex-1" @keydown.enter="luuMayChu" />
            <UButton color="neutral" variant="outline" :disabled="tt.mayChuNhap === tt.mayChu" @click="luuMayChu">Lưu</UButton>
          </div>
        </UFormField>
      </UCard>
    </main>
  </UApp>
</template>
