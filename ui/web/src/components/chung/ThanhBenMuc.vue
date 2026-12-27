<script setup lang="ts">
// Phần mở của thanh bên (ThanhBen.vue): logo → danh sách trang theo nhóm → vạch → dòng việc + nhắc Đọc bản đồ xong → Gmail + Đăng
// xuất. Màn rộng nằm trong dải thanh bên (co-logo); màn hẹp (UX-6, 29/11/2026 — man-hep.ts) nằm trong ngăn trượt, logo ở tiêu đề
// ngăn, mục trang cao 40 px cho dễ chạm (cham) và bấm một mục thì phát `chon` để ngăn đóng lại (kể cả bấm trang đang mở).
import { tenNhomTrang, tenTrang, type Trang } from '../../api/trang-thai'
import type { NhacMuc } from '../../api/viec-ton'
import { bieuTuong } from '../../bieu-tuong'
import { CO_LOGO } from '../../kich-thuoc'
import HuyHieuMuc from './HuyHieuMuc.vue'
import NhacDocBanDo from './NhacDocBanDo.vue'
import TaiKhoanWeb from './TaiKhoanWeb.vue'

defineProps<{ nhom: { ten: string; trang: Trang[] }[]; nhac: Record<string, NhacMuc | null>; motTrang: boolean
  dongViec: { muc: string; cau: string } | null; coLogo?: boolean; cham?: boolean }>()
const emit = defineEmits<{ chon: [] }>()
// logo tương đối theo <base href> (public/favicon.svg): đúng cả ở '/' lẫn '/lam-viec/'; viết qua biến để trình dịch không coi là import
const LOGO = 'favicon.svg'
</script>

<template>
  <div class="gtdd-tb__noi-dung" :class="{ 'gtdd-tb__noi-dung--cham': cham }">
    <div v-if="coLogo" class="gtdd-tb__logo">
      <img :src="LOGO" alt="" :width="CO_LOGO" :height="CO_LOGO">
      <span>Bá Nin</span>
    </div>
    <nav v-if="!motTrang">
      <div v-for="n in nhom" :key="n.ten">
        <div class="gtdd-tb__nhom">{{ tenNhomTrang(n.trang[0]!) }}</div>
        <RouterLink v-for="t in n.trang" :key="t.ma" :to="t.duong_dan" class="gtdd-tb__muc" exact-active-class="dang-mo" @click="emit('chon')">
          <UIcon :name="bieuTuong(t.bieu_tuong)" class="size-[var(--gtdd-khoang-18)]" />
          <span>{{ tenTrang(t) }}</span>
          <HuyHieuMuc roi :nhac="nhac[t.ma]" />
        </RouterLink>
      </div>
    </nav>
    <USeparator v-if="!motTrang" class="my-2" :ui="{ border: 'border-[var(--gtdd-thanh-ben-vien)]' }" />

    <div v-if="dongViec" class="mt-3 text-sm" :class="dongViec.muc === 'chay' ? 'gtdd-tb__chay' : 'text-[var(--gtdd-chu-phu)]'">
      {{ dongViec.cau }}
    </div>
    <NhacDocBanDo class="mt-2" />
    <TaiKhoanWeb class="mt-3" />
  </div>
</template>

<style scoped>
.gtdd-tb__noi-dung { padding: var(--gtdd-khoang-12) var(--gtdd-khoang-12) var(--gtdd-khoang-16); }
.gtdd-tb__noi-dung--cham { padding: var(--gtdd-khoang-0); }
.gtdd-tb__logo { display: flex; align-items: center; gap: var(--gtdd-khoang-8); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-10) var(--gtdd-khoang-4); font-size: var(--gtdd-co-chu-16); font-weight: var(--gtdd-dam-600);
  letter-spacing: var(--gtdd-khoang-am-0-02-em); color: var(--gtdd-chu); }
.gtdd-tb__nhom { color: var(--gtdd-chu-phu); font-size: var(--gtdd-co-chu-12); font-weight: var(--gtdd-dam-500); padding: var(--gtdd-khoang-8) var(--gtdd-khoang-10) var(--gtdd-khoang-2); }
.gtdd-tb__nhom:first-child { padding-right: var(--gtdd-khoang-40); }
.gtdd-tb__muc { display: flex; align-items: center; gap: var(--gtdd-khoang-10); padding: var(--gtdd-khoang-3) var(--gtdd-khoang-10); min-height: var(--gtdd-muc-thanh-ben-cao-toi-thieu); margin-top: var(--gtdd-khoang-1); border-radius: var(--gtdd-bo-goc);
  transition: background-color var(--gtdd-thoi-luong-nhanh);
  font-size: var(--gtdd-co-chu-14); color: var(--gtdd-chu); }
.gtdd-tb__noi-dung--cham .gtdd-tb__muc { min-height: var(--gtdd-muc-thanh-ben-cham-cao-toi-thieu); }
.gtdd-tb__muc :deep(svg) { color: var(--gtdd-bieu-tuong); }
.gtdd-tb__muc:hover { background: var(--gtdd-muc-re); }
.gtdd-tb__muc.dang-mo { background: var(--gtdd-muc-mo); font-weight: var(--gtdd-dam-500); }
.gtdd-tb__muc.dang-mo :deep(svg) { color: var(--gtdd-chu); }
.gtdd-tb__chay { background: var(--gtdd-nen-dang-chay); border-radius: var(--gtdd-bo-goc); padding: var(--gtdd-khoang-6) var(--gtdd-khoang-10); }
@media (pointer: coarse) { .gtdd-tb__muc { min-height: var(--gtdd-cham-toi-thieu); } }
</style>
