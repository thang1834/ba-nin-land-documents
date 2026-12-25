<script setup lang="ts">
// Mục Tổng quan của giao diện quản trị địa bàn (13/11/2026): hàng ô số của MỌI địa bàn trên máy (tỉnh / thành phố, xã / phường, thôn,
// tờ đã gán thôn, hồ sơ quét, phiên), thẻ khai báo của địa bàn đang làm (từng việc: đã khai / chưa khai,
// nút mở mục để khai — danh sách đã làm mở trang Chạy bước Excel, ô của Bước 1) và thẻ các địa bàn (đủ khai báo hay còn thiếu mấy mục).
// Số liệu từ GET /tong-quan do trang nạp. Khung Thử quy đổi tờ của địa bàn đang làm (ThuQuyDoiTo.vue — 13/11/2026, chuyển từ tab Quy
// đổi tờ sang theo lời người dùng: "đưa sang phần tổng quan").
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { trangThai } from '../../api/trang-thai'
import { bieuTuong } from '../../bieu-tuong'
import { capXaChung, chuThon, chuThonNho } from '../chung/cap-don-vi'
import Metric from '../chung/Metric.vue'
import { soThieu, tenXa, tong, viecKhai, type DiaBan, type MaMuc, type TinhTq, type ViecKhai } from './quan-tri'
import ThuQuyDoiTo from './ThuQuyDoiTo.vue'

const props = defineProps<{ ds: DiaBan[]; dsTinh: TinhTq[]; daNap: boolean }>()
const emit = defineEmits<{ mo: [muc: MaMuc] }>()

const t = computed(() => tong(props.ds, props.dsTinh))
const capChung = computed(() => capXaChung(props.ds.map(d => d.cap_xa)))      // mọi địa bàn cùng cấp → Thôn / TDP; lẫn → Thôn / TDP chung
const O_SO = computed(() => [
  { nhan: 'Tỉnh / thành phố', so: t.value.tinh },
  { nhan: 'Xã / phường', so: t.value.xa },
  { nhan: chuThon(capChung.value), so: t.value.thon },
  { nhan: `Tờ đã gán ${chuThonNho(capChung.value)}`, so: t.value.to },
  { nhan: 'Hồ sơ quét', so: t.value.ho_so },
  { nhan: 'Phiên', so: t.value.phien },
])
const dangLam = computed(() => props.ds.find(d => d.ma === trangThai.nguCanh?.dia_ban))
const viec = computed(() => (dangLam.value ? viecKhai(dangLam.value) : []))
const router = useRouter()
function moViec(k: ViecKhai) {
  if (k.duong) void router.push(k.duong)
  else emit('mo', k.muc)
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      <Metric v-for="o in O_SO" :key="o.nhan" :nhan="o.nhan" :gia-tri="o.so" />
    </div>

    <div class="grid grid-cols-1 items-start gap-4 xl:grid-cols-2">
      <section class="gtdd-qt-the">
        <h2 class="font-semibold">
          Khai báo của địa bàn đang làm
          <span v-if="dangLam" class="text-sm font-normal text-[var(--gtdd-chu-phu)]">— {{ tenXa(dangLam) }}</span>
        </h2>
        <ul v-if="dangLam" class="gtdd-qt-ds">
          <li v-for="k in viec" :key="k.nhan">
            <UIcon :name="bieuTuong(k.co ? 'check_circle' : 'radio_button_unchecked')" class="size-5 flex-none"
                   :class="k.co ? 'text-[var(--ui-success)]' : 'text-[var(--gtdd-chu-phu)]'" />
            <div class="min-w-0 flex-1">
              <div class="text-sm font-medium">{{ k.nhan }} <span v-if="k.tuy_chon" class="text-xs font-normal text-[var(--gtdd-chu-phu)]">(tùy chọn)</span></div>
              <UTooltip :text="k.goi_y"><div class="truncate text-xs text-[var(--gtdd-chu-phu)]">{{ k.goi_y }}</div></UTooltip>
            </div>
            <UButton :label="k.co ? 'Sửa' : 'Khai'" color="neutral" :variant="k.co ? 'ghost' : 'outline'" size="xs"
                     :aria-label="`${k.co ? 'Sửa' : 'Khai'} ${k.nhan}`" @click="moViec(k)" />
          </li>
        </ul>
        <UEmpty v-else-if="daNap" :icon="bieuTuong('add_location_alt')" title="Chưa chọn địa bàn"
                description="Thêm hoặc chọn địa bàn ở mục Xã / phường." variant="naked" size="sm" />
      </section>

      <section class="gtdd-qt-the">
        <div class="flex items-center gap-2">
          <h2 class="min-w-0 flex-1 font-semibold">Các địa bàn</h2>
          <UButton label="Xem tất cả" :trailing-icon="bieuTuong('arrow_forward')" color="neutral" variant="ghost" size="xs" @click="emit('mo', 'xa')" />
        </div>
        <ul v-if="ds.length" class="gtdd-qt-ds">
          <li v-for="d in ds" :key="d.ma">
            <UIcon :name="bieuTuong('location_on')" class="size-5 flex-none text-[var(--gtdd-bieu-tuong)]" />
            <div class="min-w-0 flex-1">
              <div class="text-sm font-medium">{{ tenXa(d) }}
                <span class="font-normal text-[var(--gtdd-chu-phu)]">· {{ d.ten_tinh }}</span></div>
              <div class="text-xs text-[var(--gtdd-chu-phu)]">{{ d.so_thon }} {{ chuThonNho(d.cap_xa) }} · {{ d.so_to }} tờ đã gán · {{ d.so_ho_so }} hồ sơ quét · {{ d.so_phien }} phiên</div>
            </div>
            <UBadge v-if="d.ma === dangLam?.ma" label="Đang làm" color="neutral" variant="subtle" size="sm" />
            <UBadge v-if="soThieu(d)" :label="`Còn ${soThieu(d)} mục chưa khai`" color="warning" variant="subtle" size="sm" />
            <UBadge v-else label="Đủ khai báo" color="success" variant="subtle" size="sm" />
          </li>
        </ul>
        <UEmpty v-else-if="daNap" :icon="bieuTuong('inbox')" title="Chưa có địa bàn nào" variant="naked" size="sm" />
      </section>

      <ThuQuyDoiTo v-if="dangLam" :key="dangLam.ma" />
    </div>
  </div>
</template>

<style scoped>
.gtdd-qt-ds { display: flex; flex-direction: column; }
.gtdd-qt-ds li { display: flex; align-items: center; gap: var(--gtdd-khoang-10); padding: 8px 0; }
.gtdd-qt-ds li + li { border-top: 1px solid var(--gtdd-vien); }
</style>
