<script setup lang="ts">
// Ô "Địa bàn làm việc" ở hàng đầu vùng trang (12/11/2026, người dùng: khối ở thanh bên "loại bỏ đi, lên kế hoạch cho nó ở chỗ khác" —
// thanh bên luôn thu gọn nên chỗ nhìn thấy sẵn là hàng đầu trang): một nút viên thuốc ghi xã · thôn đang làm, bấm mở khung ba dòng đọc
// như một địa chỉ từ lớn đến nhỏ, mỗi dòng: chữ cấp đơn vị THẬT (nhỏ, xám) · ô chọn:
//   Thành phố | Tỉnh        [ô tỉnh — đổi tỉnh → xã đầu tiên của tỉnh đó, đổi ngay]
//   Xã | Phường             [ô phường / xã]
//   Thôn | TDP              [ô thôn — "(cả xã)" + thôn của thon.json; chỉ khi bản có ô thôn]
// CHỈ CHỌN — có ở mọi bản. Thêm địa bàn, danh sách thôn, mã xã, danh sách đã làm… khai ở trang Quản trị địa bàn (chỉ bản của quản trị
// viên; có trang đó thì chân khung có liên kết sang). Chữ cấp do máy chủ trả theo địa bàn (cap_tinh / cap_xa); chưa biết thì ghi chung.
// Tên truy cập (aria-label) của ba ô là tên chung NHAN_* — câu hướng dẫn ở trang khác gọi "ô Phường / xã", "ô Thôn / TDP". Chế độ kho:
// lỗi đọc danh sách / địa bàn chưa chia sẻ → cảnh báo trong khung; chưa đăng nhập kho thì ẩn cả ô (khối Kho Drive ở thanh bên lo đăng
// nhập). Danh sách rỗng: nút ghi "Chưa có địa bàn" + một câu theo nguyên nhân. Đang chạy việc → khóa ba ô (máy chủ cũng 423).
import { computed, ref, watch } from 'vue'
import { api } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { khoOk } from '../../api/kho'
import { datNguCanh, trangThai, type NguCanh } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import { chuThon, chuTinh, chuXa, NHAN_THON, NHAN_TINH, NHAN_XA } from './cap-don-vi'

interface DiaBan { ma: string; tinh: string; ten_tinh: string; ten_xa: string; cap_tinh?: string; cap_xa?: string }

const TEN_KHOI = 'Địa bàn làm việc'
const CHUA_CO = 'Chưa có địa bàn'
const DUONG_DAN_QUAN_TRI = '/quan_tri_dia_ban'
const NUT_QUAN_TRI = 'Quản trị địa bàn'
const CA_XA = '(cả xã)'
const GIA_TRI_CA_XA = '__ca_xa__'        // ô chọn không nhận giá trị rỗng (Reka SelectItem) — máy chủ: '' = cả xã

const v = useViec()
const nc = computed(() => trangThai.nguCanh)
const dangChay = computed(() => !!(v.tt?.dang_chay ?? nc.value?.dang_chay))
const hien = computed(() => !!nc.value?.co_o_dia_ban && khoOk() !== false)
const coThon = computed(() => !!(nc.value?.dia_ban && nc.value.co_o_thon))
const coTrangQuanTri = computed(() => !!trangThai.khoiDong?.trang.some(t => t.ma === 'quan_tri_dia_ban'))
const laKho = computed(() => trangThai.khoiDong?.che_do_kho === 'drive')
const mo = ref(false)
const ds = ref<DiaBan[]>([])
const dsThon = ref<string[]>([])
const loi = ref('')
const chuaChiaSe = ref(false)
const daNap = ref(false)

async function napDiaBan() {
  try {
    const d = await api.get<{ ds: DiaBan[]; loi: string; chua_chia_se: boolean }>('/api/dia-ban/danh-sach')
    ds.value = d.ds
    loi.value = d.loi
    chuaChiaSe.value = d.chua_chia_se
  } finally {
    daNap.value = true
  }
}
async function napThon() {
  dsThon.value = coThon.value ? (await api.get<{ lua_chon: string[] }>('/api/thon/danh-sach')).lua_chon : []
}
function nap() {
  void napDiaBan().catch(() => {})
  void napThon().catch(() => {})
}
watch(() => [trangThai.lanDoiNguCanh, nc.value?.dia_ban, hien.value], () => { if (hien.value) nap() }, { immediate: true })
watch(mo, m => { if (m) nap() })          // mở khung: danh sách theo bản mới nhất (quản trị vừa thêm địa bàn / sửa danh sách thôn)

const dsTinh = computed(() => [...new Map(ds.value.map(d => [d.tinh, { label: d.ten_tinh, value: d.tinh }])).values()])
const tinh = computed(() => nc.value?.dia_ban?.split('/')[0] ?? ds.value[0]?.tinh ?? '')
const dsXa = computed(() => ds.value.filter(d => d.tinh === tinh.value).map(d => ({ label: d.ten_xa, value: d.ma })))
const luaChonThon = computed(() => [{ label: CA_XA, value: GIA_TRI_CA_XA }, ...dsThon.value.map(t => ({ label: t, value: t }))])
// cấp đơn vị thật của tỉnh / xã đang chọn ('' = máy chủ chưa biết → chữ chung)
const dangChon = computed(() => ds.value.find(d => d.ma === nc.value?.dia_ban))
const capTinh = computed(() => (dangChon.value ?? ds.value.find(d => d.tinh === tinh.value))?.cap_tinh ?? '')
const capXa = computed(() => dangChon.value?.cap_xa ?? '')
const nhan = computed(() => nc.value?.dia_ban ? [nc.value.ten_xa, nc.value.tdp].filter(Boolean).join(' · ') : CHUA_CO)
const cauTrong = computed(() => {
  if (loi.value) return ''
  if (laKho.value) {
    return 'Chưa có địa bàn nào được chia sẻ cho Gmail này trên kho — '
      + (coTrangQuanTri.value ? `tạo hoặc gửi yêu cầu ở trang ${NUT_QUAN_TRI}.` : 'nhờ quản trị cấp quyền.')
  }
  return 'Chưa có địa bàn nào — ' + (coTrangQuanTri.value ? `tạo địa bàn đầu tiên ở trang ${NUT_QUAN_TRI}.` : 'nhờ quản trị gửi bản cài có kèm địa bàn.')
})

const doi = useHanhDong(async (ma: string) => {
  if (!ma || ma === nc.value?.dia_ban) return
  datNguCanh(await api.put<NguCanh>('/api/dia-ban/dang-chon', { dia_ban: ma }))
  trangThai.canhBaoDoi = ''
})
function chonTinh(t: string) {
  const dau = ds.value.find(d => d.tinh === t)
  if (dau) void doi.chay(dau.ma)
}
const doiThon = useHanhDong(async (tdp: string) => {
  if (tdp === (nc.value?.tdp ?? '')) return
  datNguCanh(await api.put<NguCanh>('/api/thon/dang-chon', { tdp }))
  trangThai.canhBaoDoi = ''
})
const khoa = computed(() => dangChay.value || doi.dang.value || doiThon.dang.value)
</script>

<template>
  <UPopover v-if="hien" v-model:open="mo" :content="{ align: 'end' }">
    <UButton :label="nhan" :icon="bieuTuong('location_on')" :trailing-icon="bieuTuong('keyboard_arrow_down')" color="neutral"
             variant="subtle" size="sm" class="gtdd-cdb__nut" :aria-label="`${TEN_KHOI}: ${nhan} — bấm để đổi`" />
    <template #content>
      <div class="gtdd-cdb">
        <div class="flex items-center gap-1.5 text-sm font-semibold">
          <UIcon :name="bieuTuong('location_on')" class="size-4" /> {{ TEN_KHOI }}
        </div>
        <div v-if="ds.length" class="gtdd-db">
          <div class="gtdd-db__dong">
            <span class="gtdd-db__cap" :title="NHAN_TINH">{{ chuTinh(capTinh) }}</span>
            <USelect :model-value="tinh" :items="dsTinh" variant="ghost" :disabled="khoa" class="gtdd-db__o" :ui="{ content: 'min-w-44' }"
                     :aria-label="NHAN_TINH" @update:model-value="chonTinh(String($event))" />
          </div>
          <div class="gtdd-db__dong">
            <span class="gtdd-db__cap" :title="NHAN_XA">{{ chuXa(capXa) }}</span>
            <USelect :model-value="nc?.dia_ban ?? undefined" :items="dsXa" variant="ghost" :disabled="khoa" class="gtdd-db__o"
                     :ui="{ content: 'min-w-44' }" :aria-label="NHAN_XA" @update:model-value="doi.chay(String($event))" />
          </div>
          <div v-if="coThon" class="gtdd-db__dong">
            <span class="gtdd-db__cap" :title="NHAN_THON">{{ chuThon(capXa) }}</span>
            <USelect :model-value="nc?.tdp || GIA_TRI_CA_XA" :items="luaChonThon" variant="ghost" :disabled="khoa" class="gtdd-db__o"
                     :ui="{ content: 'min-w-44' }" :aria-label="NHAN_THON"
                     @update:model-value="doiThon.chay($event === GIA_TRI_CA_XA ? '' : String($event ?? ''))" />
          </div>
        </div>
        <p v-if="dangChay && ds.length" class="text-xs text-[var(--gtdd-chu-phu)]">Đang chạy việc — chờ xong rồi đổi địa bàn, thôn.</p>
        <UAlert v-if="loi" :color="ds.length ? 'warning' : 'error'" variant="subtle"
                :description="`Không đọc được danh sách địa bàn trên kho: ${loi} — kiểm mạng rồi tải lại trang (F5); hết hạn đăng nhập thì bấm &quot;Đăng nhập lại&quot;.`" />
        <UAlert v-else-if="ds.length && chuaChiaSe" color="warning" variant="subtle"
                :description="`Gmail này chưa được chia sẻ địa bàn ${nc?.dia_ban} trên kho — chọn địa bàn khác, hoặc nhờ quản trị cấp quyền.`" />
        <UAlert v-else-if="!ds.length && daNap" :color="laKho ? 'error' : 'neutral'" variant="subtle" :description="cauTrong" />
        <UButton v-if="coTrangQuanTri" :to="DUONG_DAN_QUAN_TRI" :label="NUT_QUAN_TRI" :icon="bieuTuong('edit_location')" color="neutral"
                 variant="ghost" size="sm" class="self-start" @click="mo = false" />
      </div>
    </template>
  </UPopover>
</template>

<style>
/* Không scoped: khung nằm trong lớp nổi của UPopover (ngoài cây của thành phần này) */
.gtdd-cdb__nut { max-width: 40vw; border-radius: 9999px; }
.gtdd-cdb { display: flex; flex-direction: column; gap: 8px; width: 320px; max-width: 90vw; padding: 12px; }
.gtdd-db { border: 1px solid var(--gtdd-vien); border-radius: 12px; background: var(--gtdd-nen); }
.gtdd-db__dong { display: flex; align-items: center; gap: 2px; min-height: 38px; padding: 0 4px 0 10px; }
.gtdd-db__dong + .gtdd-db__dong { border-top: 1px solid var(--gtdd-vien); }
.gtdd-db__cap { flex: none; width: 68px; font-size: 12px; line-height: 1.2; color: var(--gtdd-chu-phu); white-space: nowrap; }   /* vừa "Thành phố" / "Thôn / TDP" một dòng */
.gtdd-db__o { flex: 1 1 0; min-width: 0; font-weight: 500; }
.gtdd-db__o:focus-visible { box-shadow: inset 0 0 0 2px var(--gtdd-chinh); }
</style>
