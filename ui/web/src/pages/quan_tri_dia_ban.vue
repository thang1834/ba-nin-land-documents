<script setup lang="ts">
// Trang Quản trị địa bàn — của quản trị viên, không có ở bản đóng gói (12/11/2026, người dùng: "trang này quản trị viên dùng, đóng gói
// cho user không bao giờ gửi kèm"; 11/11/2026 là trang "Địa bàn làm việc"). Chọn địa bàn / thôn đang làm ở mọi bản là ô Địa bàn đầu trang
// (ChonDiaBan); MỌI khai báo làm ở đây, qua /api/quan-tri-dia-ban/…:
//   1. Khai báo địa bàn — nút Thêm địa bàn; dòng Mã xã · Đã làm của địa bàn đang làm + hai nút sửa.
//   2. Các địa bàn — bảng mọi địa bàn đã có, nút Chọn để chuyển sang địa bàn đó.
//   3. Thôn / TDP của địa bàn đang làm — bảng thôn (tờ bản đồ, số hồ sơ), nút Chọn để làm theo thôn đó, nút sửa danh sách.
// Trang miễn cổng địa bàn (máy mới chưa có địa bàn). Đang chạy việc → máy chủ 423; các nút đổi khóa theo trạng thái việc.
import { computed, ref, watch } from 'vue'
import { api } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { datNguCanh, trangThai, type NguCanh } from '../api/trang-thai'
import { useViec } from '../api/viec'
import { bieuTuong } from '../bieu-tuong'
import { chuThon, chuTinh, chuXa } from '../components/chung/cap-don-vi'
import HopDaLam from '../components/quan_tri_dia_ban/HopDaLam.vue'
import HopDanhSachThon from '../components/quan_tri_dia_ban/HopDanhSachThon.vue'
import HopMaXa from '../components/quan_tri_dia_ban/HopMaXa.vue'
import HopThemDiaBan from '../components/quan_tri_dia_ban/HopThemDiaBan.vue'

interface DiaBan { ma: string; tinh: string; ten_tinh: string; ten_xa: string; cap_tinh?: string; cap_xa?: string }
interface DongThon { ten: string; to_ban_do: string[]; so_ho_so: number }

const NUT_SUA_THON = 'Sửa danh sách thôn'
const CA_XA = '(cả xã)'
const v = useViec()
const nc = computed(() => trangThai.nguCanh)
const dangChay = computed(() => !!(v.tt?.dang_chay ?? nc.value?.dang_chay))
const ds = ref<DiaBan[]>([])
const thon = ref<DongThon[]>([])
const loiThon = ref('')
const moHopThon = ref(false)
const moThem = ref(false)
const moMaXa = ref(false)
const moDaLam = ref(false)
const dongPhu = ref('')                  // "Mã xã: … · Đã làm: …" của địa bàn đang làm

async function napDongPhu() {
  dongPhu.value = ''
  if (!nc.value?.dia_ban) return
  try {
    dongPhu.value = (await api.get<{ dong: string }>('/api/quan-tri-dia-ban/khai-bao')).dong
  } catch { /* cổng chặn (chưa chia sẻ…): không có dòng khai báo */ }
}

async function nap() {
  ds.value = await api.get<{ ds: DiaBan[] }>('/api/dia-ban/danh-sach').then(d => d.ds).catch(() => [])
  void napDongPhu()
  loiThon.value = ''
  thon.value = []
  if (!nc.value?.dia_ban || !nc.value.co_o_thon) return
  try {
    thon.value = (await api.get<{ dong: DongThon[] }>('/api/quan-tri-dia-ban/thon')).dong
  } catch (e) {
    loiThon.value = e instanceof Error ? e.message : 'Không đọc được danh sách thôn.'
  }
}
watch(() => [trangThai.lanDoiNguCanh, nc.value?.dia_ban], () => { void nap() }, { immediate: true })

const dangChon = computed(() => ds.value.find(d => d.ma === nc.value?.dia_ban))
const capXa = computed(() => dangChon.value?.cap_xa ?? '')
const tenXa = computed(() => [capXa.value, dangChon.value?.ten_xa ?? nc.value?.ten_xa].filter(Boolean).join(' '))

const chonDiaBan = useHanhDong(async (ma: string) => {
  datNguCanh(await api.put<NguCanh>('/api/dia-ban/dang-chon', { dia_ban: ma }))
  trangThai.canhBaoDoi = ''
})
const chonThon = useHanhDong(async (tdp: string) => {
  datNguCanh(await api.put<NguCanh>('/api/thon/dang-chon', { tdp }))
  trangThai.canhBaoDoi = ''
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <section class="gtdd-qt">
      <div class="flex flex-wrap items-center gap-2">
        <h2 class="min-w-0 flex-1 text-lg font-semibold">Khai báo địa bàn</h2>
        <UButton label="Thêm địa bàn" :icon="bieuTuong('add')" color="primary" size="sm" :disabled="dangChay" @click="moThem = true" />
      </div>
      <p class="text-sm text-[var(--gtdd-chu-phu)]">
        Trang của quản trị viên — bản đóng gói gửi người dùng không có trang này. Mọi trang làm theo địa bàn và thôn chọn ở ô Địa bàn đầu
        trang (hoặc nút Chọn trong hai bảng dưới); khai báo của địa bàn đang làm sửa ở đây.
      </p>
      <div v-if="nc?.dia_ban" class="flex flex-wrap items-center gap-2 text-sm">
        <span class="min-w-0 flex-1">{{ dongPhu }}</span>
        <UButton label="Mã xã" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="sm" :disabled="dangChay" @click="moMaXa = true" />
        <UButton label="Danh sách đã làm" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="sm" :disabled="dangChay"
                 @click="moDaLam = true" />
      </div>
      <HopThemDiaBan v-model:open="moThem" />
      <HopMaXa v-model:open="moMaXa" @luu="napDongPhu" />
      <HopDaLam v-model:open="moDaLam" @luu="napDongPhu" />
    </section>

    <section v-if="ds.length" class="gtdd-qt">
      <h2 class="text-lg font-semibold">Các địa bàn</h2>
      <table class="gtdd-qt__bang">
        <thead><tr><th>Thành phố / tỉnh</th><th>Xã / phường</th><th>Thư mục dữ liệu</th><th class="w-28" /></tr></thead>
        <tbody>
          <tr v-for="d in ds" :key="d.ma" :class="{ 'dang-lam': d.ma === nc?.dia_ban }">
            <td><span class="cap">{{ chuTinh(d.cap_tinh) }}</span>{{ d.ten_tinh }}</td>
            <td><span class="cap">{{ chuXa(d.cap_xa) }}</span>{{ d.ten_xa }}</td>
            <td><code>{{ d.ma }}</code></td>
            <td class="text-right">
              <UBadge v-if="d.ma === nc?.dia_ban" label="Đang làm" color="neutral" variant="subtle" />
              <UButton v-else label="Chọn" color="neutral" variant="outline" size="xs" :disabled="dangChay" :loading="chonDiaBan.dang.value"
                       :aria-label="`Chọn địa bàn ${d.ten_xa}`" @click="chonDiaBan.chay(d.ma)" />
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <section v-if="nc?.dia_ban && nc.co_o_thon" class="gtdd-qt">
      <div class="flex flex-wrap items-center gap-2">
        <h2 class="min-w-0 flex-1 text-lg font-semibold">{{ chuThon(capXa) }} của {{ tenXa }}</h2>
        <UButton :label="NUT_SUA_THON" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="sm" :disabled="dangChay"
                 @click="moHopThon = true" />
      </div>
      <UAlert v-if="loiThon" color="error" variant="subtle" :description="loiThon" />
      <p v-else-if="!thon.length" class="text-sm text-[var(--gtdd-chu-phu)]">
        Địa bàn chưa có danh sách thôn — bấm {{ NUT_SUA_THON }} để nhập các thôn / tổ dân phố.
      </p>
      <table v-else class="gtdd-qt__bang">
        <thead><tr><th>{{ chuThon(capXa) }}</th><th>Tờ bản đồ</th><th class="w-24 text-right">Số hồ sơ</th><th class="w-28" /></tr></thead>
        <tbody>
          <tr :class="{ 'dang-lam': !nc.tdp }">
            <td class="text-[var(--gtdd-chu-phu)]">{{ CA_XA }}</td><td /><td />
            <td class="text-right">
              <UBadge v-if="!nc.tdp" label="Đang làm" color="neutral" variant="subtle" />
              <UButton v-else label="Chọn" color="neutral" variant="outline" size="xs" :disabled="dangChay" :loading="chonThon.dang.value"
                       aria-label="Chọn cả xã" @click="chonThon.chay('')" />
            </td>
          </tr>
          <tr v-for="t in thon" :key="t.ten" :class="{ 'dang-lam': t.ten === nc.tdp }">
            <td>{{ t.ten }}</td>
            <td class="text-[var(--gtdd-chu-phu)]">{{ t.to_ban_do.join(', ') }}</td>
            <td class="text-right tabular-nums">{{ t.so_ho_so || '' }}</td>
            <td class="text-right">
              <UBadge v-if="t.ten === nc.tdp" label="Đang làm" color="neutral" variant="subtle" />
              <UButton v-else label="Chọn" color="neutral" variant="outline" size="xs" :disabled="dangChay" :loading="chonThon.dang.value"
                       :aria-label="`Chọn thôn ${t.ten}`" @click="chonThon.chay(t.ten)" />
            </td>
          </tr>
        </tbody>
      </table>
      <HopDanhSachThon v-model:open="moHopThon" @luu="nap" />
    </section>
  </div>
</template>

<style scoped>
.gtdd-qt { display: flex; flex-direction: column; gap: 12px; padding: 16px; border: 1px solid var(--gtdd-vien); border-radius: 12px; }
.gtdd-qt__bang { width: 100%; border-collapse: collapse; font-size: 14px; }
.gtdd-qt__bang th { padding: 6px 10px; text-align: left; font-size: 12.5px; font-weight: 500; color: var(--gtdd-chu-phu);
  border-bottom: 1px solid var(--gtdd-vien); }
.gtdd-qt__bang td { padding: 7px 10px; border-bottom: 1px solid var(--gtdd-vien); vertical-align: middle; }
.gtdd-qt__bang tbody tr:last-child td { border-bottom: 0; }
.gtdd-qt__bang tr.dang-lam td { background: var(--gtdd-nen-phu); font-weight: 500; }
.gtdd-qt__bang .cap { margin-right: 6px; font-size: 12px; font-weight: 400; color: var(--gtdd-chu-phu); }
.gtdd-qt__bang code { font-size: 12.5px; color: var(--gtdd-chu-phu); }
</style>
