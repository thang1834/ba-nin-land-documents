<script setup lang="ts">
// Khối "Địa bàn làm việc" (01 mục 3.3–3.4, D.60–D.67, D.97–D.101, D.104–D.105). Từ 11/11/2026 (người dùng: "làm lại UI UX chỗ này cho
// hợp lí hơn — ví dụ Bắc Ninh giờ là thành phố rồi") là MỘT khung ba dòng đọc như một địa chỉ từ lớn đến nhỏ, mỗi dòng: chữ cấp đơn vị
// THẬT (nhỏ, xám) · ô chọn không viền riêng · nút biểu tượng của dòng:
//   Thành phố | Tỉnh        [ô tỉnh — đổi tỉnh → xã đầu tiên của tỉnh đó, đổi ngay]
//   Xã | Phường             [ô phường / xã]                                    ＋ Thêm địa bàn
//   Thôn | TDP              [ô thôn — ThonPicker, khi trang có ô thôn]         ✎ Danh sách thôn / TDP
// Chữ cấp do máy chủ trả theo địa bàn (cap_tinh / cap_xa ← config.DIA_CHI_2_CAP); chưa biết thì ghi chung "Tỉnh / TP", "Phường / xã",
// "Thôn / TDP". Tên truy cập (aria-label) của ba ô vẫn là tên chung — các câu hướng dẫn ở trang khác gọi "ô Phường / xã", "ô Thôn / TDP".
// Dưới khung: dòng phụ "Mã xã: … · Đã làm: …" + bánh răng (Mã xã / Danh sách đã làm); chế độ kho: liệt kê lỗi / địa bàn chưa chia sẻ →
// cảnh báo. Danh sách rỗng: một câu theo nguyên nhân + nút Thêm địa bàn. Đang chạy việc → khóa ô, ＋, bánh răng (máy chủ cũng 423);
// bánh răng khóa khi chưa có địa bàn.
import { computed, ref, watch } from 'vue'
import { api } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { datNguCanh, trangThai, type NguCanh } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import { chuTinh, chuXa, NHAN_TINH, NHAN_XA } from './cap-don-vi'
import HopDaLam from './HopDaLam.vue'
import HopMaXa from './HopMaXa.vue'
import HopThemDiaBan from './HopThemDiaBan.vue'
import ThonPicker from './ThonPicker.vue'

interface DiaBan { ma: string; tinh: string; ten_tinh: string; ten_xa: string; cap_tinh?: string; cap_xa?: string }

// coThon: trang có ô thôn (ngữ cảnh co_o_thon) và đã chọn địa bàn → dòng thứ ba của khung.
// chiXem (11/11/2026, người dùng: "thêm 1 page cho admin để quản lý địa bàn làm việc … phần kia chỉ để hiển thị thôi"): khối ở thanh bên
// chỉ hiện chữ — không ô chọn, không nút ＋ / ✎ / bánh răng — kèm một liên kết sang trang Địa bàn làm việc (DUONG_DAN_TRANG), nơi đổi
// địa bàn / thôn và khai báo. Bản một trang (chỉ Rà soát / chỉ Đổi tên) không có trang đó nên thanh bên vẫn dùng khối chọn được.
defineProps<{ coThon?: boolean; chiXem?: boolean }>()
const DUONG_DAN_TRANG = '/quan_tri_dia_ban'
const NUT_DOI = 'Đổi địa bàn, thôn'
const NUT_THEM = 'Thêm địa bàn'

const v = useViec()
const nc = computed(() => trangThai.nguCanh)
const dangChay = computed(() => !!(v.tt?.dang_chay ?? nc.value?.dang_chay))
const ds = ref<DiaBan[]>([])
const loi = ref('')
const chuaChiaSe = ref(false)
const daNap = ref(false)
const dongPhu = ref('')
const moThem = ref(false)
const moMaXa = ref(false)
const moDaLam = ref(false)
const moBanhRang = ref(false)

async function napDanhSach() {
  try {
    const d = await api.get<{ ds: DiaBan[]; loi: string; chua_chia_se: boolean }>('/api/dia-ban/danh-sach')
    ds.value = d.ds
    loi.value = d.loi
    chuaChiaSe.value = d.chua_chia_se
  } finally {
    daNap.value = true
  }
}
async function napDongPhu() {
  dongPhu.value = ''
  if (!nc.value?.dia_ban) return
  try {
    dongPhu.value = (await api.get<{ dong: string }>('/api/dia-ban/khai-bao')).dong
  } catch { /* cổng chặn (chưa chia sẻ…): không có dòng phụ */ }
}
watch(() => [trangThai.lanDoiNguCanh, nc.value?.dia_ban], () => {
  void napDanhSach().catch(() => {})
  void napDongPhu()
}, { immediate: true })

const dsTinh = computed(() => [...new Map(ds.value.map(d => [d.tinh, { label: d.ten_tinh, value: d.tinh }])).values()])
const tinh = computed(() => nc.value?.dia_ban?.split('/')[0] ?? ds.value[0]?.tinh ?? '')
const dsXa = computed(() => ds.value.filter(d => d.tinh === tinh.value).map(d => ({ label: d.ten_xa, value: d.ma })))
const laKho = computed(() => trangThai.khoiDong?.che_do_kho === 'drive')
// cấp đơn vị thật của tỉnh / xã đang chọn ('' = máy chủ chưa biết → chữ chung)
const dangChon = computed(() => ds.value.find(d => d.ma === nc.value?.dia_ban))
const capTinh = computed(() => (dangChon.value ?? ds.value.find(d => d.tinh === tinh.value))?.cap_tinh ?? '')
const capXa = computed(() => dangChon.value?.cap_xa ?? '')

const doi = useHanhDong(async (ma: string) => {
  if (!ma || ma === nc.value?.dia_ban) return
  datNguCanh(await api.put<NguCanh>('/api/dia-ban/dang-chon', { dia_ban: ma }))
  trangThai.canhBaoDoi = ''
})
function chonTinh(t: string) {
  const dau = ds.value.find(d => d.tinh === t)
  if (dau) void doi.chay(dau.ma)
}
function mo(hop: 'ma_xa' | 'da_lam') {
  moBanhRang.value = false
  if (hop === 'ma_xa') moMaXa.value = true
  else moDaLam.value = true
}
</script>

<template>
  <div class="flex flex-col gap-1.5">
    <div v-if="ds.length || coThon" class="gtdd-db">
      <template v-if="ds.length">
        <div class="gtdd-db__dong">
          <span class="gtdd-db__cap" :title="NHAN_TINH">{{ chuTinh(capTinh) }}</span>
          <span v-if="chiXem" class="gtdd-db__chu">{{ dangChon?.ten_tinh ?? nc?.ten_tinh }}</span>
          <template v-else>
            <USelect :model-value="tinh" :items="dsTinh" variant="ghost" :disabled="dangChay || doi.dang.value" class="gtdd-db__o"
                     :ui="{ content: 'min-w-44' }" :aria-label="NHAN_TINH" @update:model-value="chonTinh(String($event))" />
            <span class="gtdd-db__nut" aria-hidden="true" />
          </template>
        </div>
        <div class="gtdd-db__dong">
          <span class="gtdd-db__cap" :title="NHAN_XA">{{ chuXa(capXa) }}</span>
          <span v-if="chiXem" class="gtdd-db__chu">{{ dangChon?.ten_xa ?? nc?.ten_xa }}</span>
          <template v-else>
            <USelect :model-value="nc?.dia_ban ?? undefined" :items="dsXa" variant="ghost" :disabled="dangChay || doi.dang.value"
                     class="gtdd-db__o" :ui="{ content: 'min-w-44' }" :aria-label="NHAN_XA" @update:model-value="doi.chay(String($event))" />
            <UTooltip :text="NUT_THEM">
              <UButton :icon="bieuTuong('add')" color="neutral" variant="ghost" size="sm" square class="gtdd-db__nut" :aria-label="NUT_THEM"
                       :disabled="dangChay" @click="moThem = true" />
            </UTooltip>
          </template>
        </div>
      </template>
      <ThonPicker v-if="coThon" :cap-xa="capXa" :chi-xem="chiXem" />
    </div>
    <template v-if="ds.length">
      <div class="flex items-center gap-1 pl-2.5 pr-1">
        <span class="min-w-0 flex-1 truncate text-xs text-[var(--gtdd-chu-phu)]" :title="dongPhu">{{ dongPhu }}</span>
        <UTooltip v-if="chiXem" :text="NUT_DOI">
          <UButton :to="DUONG_DAN_TRANG" :icon="bieuTuong('edit_location')" color="neutral" variant="ghost" size="xs" :aria-label="NUT_DOI" />
        </UTooltip>
        <UPopover v-else v-model:open="moBanhRang">
          <UButton :icon="bieuTuong('settings')" color="neutral" variant="ghost" size="xs" aria-label="Khai báo địa bàn"
                   title="Khai báo địa bàn" :disabled="dangChay || !nc?.dia_ban" />
          <template #content>
            <div class="flex flex-col p-1">
              <UButton label="Mã xã" :icon="bieuTuong('edit')" color="neutral" variant="ghost" size="sm" @click="mo('ma_xa')" />
              <UButton label="Danh sách đã làm" :icon="bieuTuong('edit')" color="neutral" variant="ghost" size="sm" @click="mo('da_lam')" />
            </div>
          </template>
        </UPopover>
      </div>
      <UAlert v-if="loi" color="warning" variant="subtle"
              :description="`Không đọc được danh sách địa bàn trên kho: ${loi} — kiểm mạng rồi tải lại trang (F5); hết hạn đăng nhập thì bấm &quot;Đăng nhập lại&quot;.`" />
      <UAlert v-else-if="chuaChiaSe" color="warning" variant="subtle"
              :description="`Gmail này chưa được chia sẻ địa bàn ${nc?.dia_ban} trên kho — chọn địa bàn khác, hoặc nhờ quản trị cấp quyền.`" />
    </template>
    <template v-else-if="daNap">
      <UAlert v-if="loi" color="error" variant="subtle"
              :description="`Không đọc được danh sách địa bàn trên kho: ${loi} — kiểm mạng rồi tải lại trang (F5); hết hạn đăng nhập thì bấm &quot;Đăng nhập lại&quot;.`" />
      <UAlert v-else-if="laKho" color="error" variant="subtle"
              description="Chưa có địa bàn nào được chia sẻ cho Gmail này trên kho — bấm Thêm địa bàn để gửi yêu cầu cho quản trị, hoặc nhờ quản trị cấp quyền." />
      <UAlert v-else color="neutral" variant="subtle" description="Chưa có địa bàn nào — tạo địa bàn đầu tiên." />
      <UButton v-if="chiXem" label="Thêm địa bàn" :icon="bieuTuong('add')" color="primary" block :to="DUONG_DAN_TRANG" />
      <UButton v-else label="Thêm địa bàn" :icon="bieuTuong('add')" color="primary" block :disabled="dangChay" @click="moThem = true" />
    </template>
    <template v-if="!chiXem">
      <HopThemDiaBan v-model:open="moThem" />
      <HopMaXa v-model:open="moMaXa" @luu="napDongPhu" />
      <HopDaLam v-model:open="moDaLam" @luu="napDongPhu" />
    </template>
  </div>
</template>

<!-- Không scoped: dòng thứ ba của khung là gốc của ThonPicker, các phần tử bên trong nó cũng dùng lớp gtdd-db__* -->
<style>
.gtdd-db { border: 1px solid var(--gtdd-vien); border-radius: 12px; background: var(--gtdd-nen); }
.gtdd-db__dong { display: flex; align-items: center; gap: 2px; min-height: 38px; padding: 0 4px 0 10px; }
.gtdd-db__dong + .gtdd-db__dong { border-top: 1px solid var(--gtdd-vien); }
.gtdd-db__cap { flex: none; width: 68px; font-size: 12px; line-height: 1.2; color: var(--gtdd-chu-phu); white-space: nowrap; }   /* vừa "Thành phố" / "Thôn / TDP" một dòng */
.gtdd-db__o { flex: 1 1 0; min-width: 0; font-weight: 500; }
.gtdd-db__o:focus-visible { box-shadow: inset 0 0 0 2px var(--gtdd-chinh); }
.gtdd-db__nut { flex: none; width: 28px; }
.gtdd-db__chu { flex: 1 1 0; min-width: 0; padding: 0 4px; font-size: 14px; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }   /* chế độ chỉ xem */
</style>
