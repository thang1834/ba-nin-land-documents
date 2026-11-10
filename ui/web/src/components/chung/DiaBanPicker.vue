<script setup lang="ts">
// Khối "Địa bàn làm việc" phần Tỉnh / Phường (01 mục 3.3, D.60–D.67, D.97–D.99, D.104–D.105): ô Tỉnh / thành phố (đổi tỉnh → xã đầu
// tiên của tỉnh đó, đổi ngay), hàng ô Phường / xã + nút Thêm, dòng phụ "Mã xã: … · Đã làm: …" + bánh răng (Mã xã / Danh sách đã làm);
// chế độ kho: liệt kê lỗi / địa bàn chưa chia sẻ → cảnh báo dưới ô. Danh sách rỗng: một câu theo nguyên nhân + nút Thêm địa bàn.
// Đang chạy việc → khóa ô, Thêm, bánh răng (máy chủ cũng 423); bánh răng khóa khi chưa có địa bàn.
import { computed, ref, watch } from 'vue'
import { api } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { datNguCanh, trangThai, type NguCanh } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import HopDaLam from './HopDaLam.vue'
import HopMaXa from './HopMaXa.vue'
import HopThemDiaBan from './HopThemDiaBan.vue'

interface DiaBan { ma: string; tinh: string; ten_tinh: string; ten_xa: string }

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
  <div class="flex flex-col gap-2">
    <template v-if="ds.length">
      <label class="gtdd-nhan">Tỉnh / thành phố
        <USelect :model-value="tinh" :items="dsTinh" :disabled="dangChay || doi.dang.value" class="w-full"
                 @update:model-value="chonTinh(String($event))" />
      </label>
      <div class="flex items-end gap-1">
        <label class="gtdd-nhan min-w-0 flex-1">Phường / xã
          <USelect :model-value="nc?.dia_ban ?? undefined" :items="dsXa" :disabled="dangChay || doi.dang.value" class="w-full"
                   @update:model-value="doi.chay(String($event))" />
        </label>
        <UButton label="Thêm" :icon="bieuTuong('add')" color="neutral" variant="ghost" class="gtdd-nut-chu" :disabled="dangChay"
                 @click="moThem = true" />
      </div>
      <div class="flex items-center gap-1">
        <span class="min-w-0 flex-1 truncate text-xs text-[var(--gtdd-chu-phu)]" :title="dongPhu">{{ dongPhu }}</span>
        <UPopover v-model:open="moBanhRang">
          <UButton :icon="bieuTuong('settings')" color="neutral" variant="ghost" size="xs" aria-label="Khai báo địa bàn"
                   :disabled="dangChay || !nc?.dia_ban" />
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
      <UButton label="Thêm địa bàn" :icon="bieuTuong('add')" color="primary" block :disabled="dangChay" @click="moThem = true" />
    </template>
    <HopThemDiaBan v-model:open="moThem" />
    <HopMaXa v-model:open="moMaXa" @luu="napDongPhu" />
    <HopDaLam v-model:open="moDaLam" @luu="napDongPhu" />
  </div>
</template>

<style scoped>
.gtdd-nhan { display: flex; flex-direction: column; gap: 4px; font-size: 12px; font-weight: 500; color: var(--gtdd-chu-phu); }
.gtdd-nut-chu { height: 36px; padding: 0 12px 0 8px; font-size: 13px; white-space: nowrap; }
</style>
