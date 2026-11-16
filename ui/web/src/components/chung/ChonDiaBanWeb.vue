<script setup lang="ts">
// Bản web (api/web.ts): khung Địa bàn làm việc ở hàng đầu (vỏ chương trình và trang Quản trị) = hai ô cạnh nhau.
// - Ô địa bàn: danh sách địa bàn tài khoản được cấp trên máy chủ trung tâm (web.dsDiaBan — AppShell nạp lúc khởi động, GET
//   /api/v1/dia-ban). Đổi → ghi ngữ cảnh (trang nạp lại theo lanDoiNguCanh) và nhớ trên máy này cho lần mở sau.
// - Ô Thôn / TDP (17/11/2026, như khung của bản trên máy — ChonDiaBan): "(cả xã)" + thôn của địa bàn đang chọn trên máy chủ (web.dsThon —
//   napThonWeb, GET /api/v1/dia-ban/{id}/thon; đọc lại khi đổi địa bàn và mỗi lần mở ô); địa bàn chưa khai thôn nào thì không có ô. Đổi →
//   ghi ngữ cảnh (`tdp`), nhớ trên máy này THEO TỪNG ĐỊA BÀN; đổi địa bàn → về thôn đã nhớ của địa bàn đó, không có thì cả xã.
import { computed, watch } from 'vue'
import { datNguCanh, trangThai } from '../../api/trang-thai'
import { napThonWeb, nguCanhWeb, nhoDiaBan, nhoThon, web } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { NHAN_THON } from './cap-don-vi'

const CA_XA = '(cả xã)'
const GIA_TRI_CA_XA = '__ca_xa__'        // ô chọn không nhận giá trị rỗng (Reka SelectItem) — ngữ cảnh: '' = cả xã

const nc = computed(() => trangThai.nguCanh)
const luaChon = computed(() => web.dsDiaBan.map(d => ({ label: `${d.ten_xa} · ${d.ten_tinh}`, value: d.ma })))
const dangChon = computed(() => web.dsDiaBan.find(d => d.ma === nc.value?.dia_ban))
const tdp = computed(() => nc.value?.tdp ?? '')
// thôn đang chọn mà danh sách chưa có (chưa đọc xong / mất mạng lúc đọc): vẫn có trong ô để thấy đang ở thôn nào và đổi về cả xã được
const dsThon = computed(() => (tdp.value && !web.dsThon.includes(tdp.value) ? [...web.dsThon, tdp.value] : web.dsThon))
const luaChonThon = computed(() => [{ label: CA_XA, value: GIA_TRI_CA_XA }, ...dsThon.value.map(t => ({ label: t, value: t }))])

function napThon() {
  void napThonWeb().catch(() => {})          // mất mạng: giữ danh sách đang có, lần mở ô sau đọc lại
}
watch(() => nc.value?.dia_ban, napThon, { immediate: true })

function chon(ma: unknown) {
  const db = web.dsDiaBan.find(d => d.ma === ma)
  if (!db || db.ma === nc.value?.dia_ban) return
  nhoDiaBan(db.ma)
  datNguCanh(nguCanhWeb(db))                 // kèm thôn đã nhớ của địa bàn đó
}
function chonThon(gt: unknown) {
  const db = dangChon.value
  const moi = gt === GIA_TRI_CA_XA ? '' : String(gt ?? '')
  if (!db || moi === tdp.value) return
  nhoThon(db.ma, moi)
  datNguCanh(nguCanhWeb(db, moi))
}
</script>

<template>
  <USelect :model-value="nc?.dia_ban ?? undefined" :items="luaChon" :icon="bieuTuong('location_on')" color="neutral"
           variant="subtle" size="sm" class="gtdd-cdb__nut min-w-40" aria-label="Địa bàn làm việc" @update:model-value="chon" />
  <USelect v-if="dangChon && dsThon.length" :model-value="tdp || GIA_TRI_CA_XA" :items="luaChonThon" :icon="bieuTuong('holiday_village')"
           color="neutral" variant="subtle" size="sm" class="gtdd-cdb__nut min-w-32" :aria-label="NHAN_THON"
           @update:model-value="chonThon" @update:open="$event && napThon()" />
</template>
