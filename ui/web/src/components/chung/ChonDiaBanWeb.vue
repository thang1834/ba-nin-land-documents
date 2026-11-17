<script setup lang="ts">
// Bản web (api/web.ts): ô "Địa bàn làm việc" ở hàng đầu (vỏ chương trình và trang Quản trị) — CÙNG BỐ CỤC với bản trên máy (ChonDiaBan;
// 17/11/2026, người dùng: "ui chọn địa bàn trên web, app để như này mới đúng nha"): một nút viên thuốc ghi xã · thôn đang làm, bấm mở khung
// ba dòng đọc như địa chỉ từ lớn đến nhỏ, mỗi dòng: chữ cấp đơn vị THẬT (nhỏ, xám — cap_tinh / cap_xa máy chủ trả trong GET /api/v1/dia-ban)
// · ô chọn:
//   Thành phố | Tỉnh   [ô tỉnh — đổi tỉnh → xã đầu tiên của tỉnh đó]
//   Xã | Phường        [ô xã / phường — địa bàn tài khoản được cấp trên máy chủ trung tâm (web.dsDiaBan, AppShell nạp lúc khởi động)]
//   Thôn | TDP         ["(cả xã)" + thôn của địa bàn trên máy chủ (web.dsThon — napThonWeb, GET /api/v1/dia-ban/{id}/thon; đọc lại khi đổi
//                       địa bàn và mỗi lần mở khung); địa bàn chưa khai thôn nào thì không có dòng]
// Đổi → ghi ngữ cảnh (trang nạp lại theo lanDoiNguCanh), nhớ trên máy này: địa bàn mở lần trước, thôn THEO TỪNG ĐỊA BÀN (đổi địa bàn → về
// thôn đã nhớ của địa bàn đó, không có thì cả xã). Bản web không có việc chạy trên máy nên không khóa ô; CSS dùng chung của ChonDiaBan.
// Đổi địa bàn (không phải đổi thôn) khi trang đang mở còn việc dở sẽ mất theo địa bàn (Đổi tên theo mã GCN còn dòng đã sửa): hỏi lại
// trước bằng hộp "Đổi địa bàn?" (hoi-roi-trang.ts useHoiDoiDiaBan — 17/11/2026).
import { computed, ref, watch } from 'vue'
import { datNguCanh, trangThai } from '../../api/trang-thai'
import { napThonWeb, nguCanhWeb, nhoDiaBan, nhoThon, web } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { chuThon, chuTinh, chuXa, NHAN_THON, NHAN_TINH, NHAN_XA } from './cap-don-vi'
import { useHoiDoiDiaBan } from './hoi-roi-trang'

const TEN_KHOI = 'Địa bàn làm việc'
const CHUA_CO = 'Chưa có địa bàn'
const CA_XA = '(cả xã)'
const GIA_TRI_CA_XA = '__ca_xa__'        // ô chọn không nhận giá trị rỗng (Reka SelectItem) — ngữ cảnh: '' = cả xã

const nc = computed(() => trangThai.nguCanh)
const mo = ref(false)
const tinhCua = (ma: string) => ma.split('/')[0] ?? ''
const dangChon = computed(() => web.dsDiaBan.find(d => d.ma === nc.value?.dia_ban))
const tinh = computed(() => (nc.value?.dia_ban ? tinhCua(nc.value.dia_ban) : tinhCua(web.dsDiaBan[0]?.ma ?? '')))
const dsTinh = computed(() => [...new Map(web.dsDiaBan.map(d => [tinhCua(d.ma), { label: d.ten_tinh, value: tinhCua(d.ma) }])).values()])
const dsXa = computed(() => web.dsDiaBan.filter(d => tinhCua(d.ma) === tinh.value).map(d => ({ label: d.ten_xa, value: d.ma })))
const capTinh = computed(() => (dangChon.value ?? web.dsDiaBan.find(d => tinhCua(d.ma) === tinh.value))?.cap_tinh ?? '')
const capXa = computed(() => dangChon.value?.cap_xa ?? '')
const tdp = computed(() => nc.value?.tdp ?? '')
// thôn đang chọn mà danh sách chưa có (chưa đọc xong / mất mạng lúc đọc): vẫn có trong ô để thấy đang ở thôn nào và đổi về cả xã được
const dsThon = computed(() => (tdp.value && !web.dsThon.includes(tdp.value) ? [...web.dsThon, tdp.value] : web.dsThon))
const luaChonThon = computed(() => [{ label: CA_XA, value: GIA_TRI_CA_XA }, ...dsThon.value.map(t => ({ label: t, value: t }))])
const nhan = computed(() => (dangChon.value ? [dangChon.value.ten_xa, tdp.value].filter(Boolean).join(' · ') : CHUA_CO))

function napThon() {
  void napThonWeb().catch(() => {})          // mất mạng: giữ danh sách đang có, lần mở khung sau đọc lại
}
watch(() => nc.value?.dia_ban, napThon, { immediate: true })
watch(mo, m => { if (m) napThon() })

const duocDoi = useHoiDoiDiaBan()
async function chon(ma: unknown) {
  const db = web.dsDiaBan.find(d => d.ma === ma)
  if (!db || db.ma === nc.value?.dia_ban) return
  if (!await duocDoi()) return
  nhoDiaBan(db.ma)
  datNguCanh(nguCanhWeb(db))                 // kèm thôn đã nhớ của địa bàn đó
}
function chonTinh(t: unknown) {
  const dau = web.dsDiaBan.find(d => tinhCua(d.ma) === t)
  if (dau) void chon(dau.ma)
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
  <UPopover v-model:open="mo" :content="{ align: 'end' }">
    <UButton :label="nhan" :icon="bieuTuong('location_on')" :trailing-icon="bieuTuong('keyboard_arrow_down')" color="neutral"
             variant="subtle" size="sm" class="gtdd-cdb__nut" :aria-label="`${TEN_KHOI}: ${nhan} — bấm để đổi`" />
    <template #content>
      <div class="gtdd-cdb">
        <div class="flex items-center gap-1.5 text-sm font-semibold">
          <UIcon :name="bieuTuong('location_on')" class="size-4" /> {{ TEN_KHOI }}
        </div>
        <div v-if="web.dsDiaBan.length" class="gtdd-db">
          <div class="gtdd-db__dong">
            <span class="gtdd-db__cap" :title="NHAN_TINH">{{ chuTinh(capTinh) }}</span>
            <USelect :model-value="tinh" :items="dsTinh" variant="ghost" class="gtdd-db__o" :ui="{ content: 'min-w-44' }"
                     :aria-label="NHAN_TINH" @update:model-value="chonTinh" />
          </div>
          <div class="gtdd-db__dong">
            <span class="gtdd-db__cap" :title="NHAN_XA">{{ chuXa(capXa) }}</span>
            <USelect :model-value="nc?.dia_ban ?? undefined" :items="dsXa" variant="ghost" class="gtdd-db__o"
                     :ui="{ content: 'min-w-44' }" :aria-label="NHAN_XA" @update:model-value="chon" />
          </div>
          <div v-if="dangChon && dsThon.length" class="gtdd-db__dong">
            <span class="gtdd-db__cap" :title="NHAN_THON">{{ chuThon(capXa) }}</span>
            <USelect :model-value="tdp || GIA_TRI_CA_XA" :items="luaChonThon" variant="ghost" class="gtdd-db__o"
                     :ui="{ content: 'min-w-44' }" :aria-label="NHAN_THON" @update:model-value="chonThon" />
          </div>
        </div>
        <UAlert v-else color="neutral" variant="subtle" description="Tài khoản chưa được cấp địa bàn nào trên máy chủ trung tâm — báo quản trị viên." />
      </div>
    </template>
  </UPopover>
</template>
