<script setup lang="ts">
// Bản web (api/web.ts): ô Địa bàn làm việc ở hàng đầu (vỏ chương trình và trang Quản trị) = danh sách địa bàn tài khoản được cấp trên
// máy chủ trung tâm (web.dsDiaBan — AppShell nạp lúc khởi động, GET /api/v1/dia-ban). Đổi → ghi ngữ cảnh (trang nạp lại theo
// lanDoiNguCanh) và nhớ trên máy này cho lần mở sau. Bản web chưa có ô Thôn (cả xã).
import { computed } from 'vue'
import { datNguCanh, trangThai } from '../../api/trang-thai'
import { nguCanhWeb, nhoDiaBan, web } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'

const luaChon = computed(() => web.dsDiaBan.map(d => ({ label: `${d.ten_xa} · ${d.ten_tinh}`, value: d.ma })))

function chon(ma: unknown) {
  const db = web.dsDiaBan.find(d => d.ma === ma)
  if (!db || db.ma === trangThai.nguCanh?.dia_ban) return
  nhoDiaBan(db.ma)
  datNguCanh(nguCanhWeb(db))
}
</script>

<template>
  <USelect :model-value="trangThai.nguCanh?.dia_ban ?? undefined" :items="luaChon" :icon="bieuTuong('location_on')" color="neutral"
           variant="subtle" size="sm" class="gtdd-cdb__nut min-w-40" aria-label="Địa bàn làm việc" @update:model-value="chon" />
</template>
