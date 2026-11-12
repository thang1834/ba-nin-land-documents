<script setup lang="ts">
// Trang Quản trị địa bàn — của quản trị viên, không có ở bản đóng gói (12/11/2026, người dùng: "tạo 1 trang quản trị địa bàn đàng hoàng,
// trang này quản trị viên dùng, đóng gói cho user không bao giờ gửi kèm"; 11/11/2026 là trang "Địa bàn làm việc"). Chọn địa bàn / thôn
// đang làm ở mọi bản là ô Địa bàn đầu trang (ChonDiaBan); MỌI khai báo làm ở đây, qua /api/quan-tri-dia-ban/…:
//   1. Các địa bàn — bảng mọi địa bàn kèm số thôn, hồ sơ quét, phiên và các khai báo đã có (GET /tong-quan); nút Thêm địa bàn; mỗi dòng
//      Chọn (chuyển sang làm địa bàn đó) và Cất (đổi tên thư mục sang data/_cu_/…, không xóa — POST /cat, hỏi lại trước khi làm).
//   2. Bốn tab của địa bàn ĐANG LÀM (mọi lệnh ghi qua cổng ngữ cảnh nên luôn sửa đúng địa bàn đang chọn): Thông tin (tên hiển thị, mã
//      xã, danh sách đã làm) · Thôn (danh sách thôn, tờ bản đồ, thôn cũ) · Quy đổi tờ · Địa chỉ 2 cấp — components/quan_tri_dia_ban/.
// Trang miễn cổng địa bàn (máy mới chưa có địa bàn). Đang chạy việc → máy chủ 423; các nút đổi khóa theo trạng thái việc. Đổi địa bàn
// thì bốn tab dựng lại (:key) nên luôn đọc đúng file của địa bàn mới.
import { computed, ref, watch } from 'vue'
import { api, LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { thongBao } from '../api/thong-bao'
import { datNguCanh, trangThai, type NguCanh } from '../api/trang-thai'
import { useViec } from '../api/viec'
import { bieuTuong } from '../bieu-tuong'
import { chuThon, chuTinh, chuXa } from '../components/chung/cap-don-vi'
import HopThemDiaBan from '../components/quan_tri_dia_ban/HopThemDiaBan.vue'
import TabDiaChi from '../components/quan_tri_dia_ban/TabDiaChi.vue'
import TabQuyDoiTo from '../components/quan_tri_dia_ban/TabQuyDoiTo.vue'
import TabThon from '../components/quan_tri_dia_ban/TabThon.vue'
import TabThongTin from '../components/quan_tri_dia_ban/TabThongTin.vue'

interface DiaBan {
  ma: string; tinh: string; ten_tinh: string; ten_xa: string; cap_tinh: string; cap_xa: string
  so_thon: number; so_ho_so: number; so_phien: number; ma_xa: string; da_lam: string; quy_doi_to: boolean; dia_chi_2_cap: boolean; tren_may: boolean
}

const v = useViec()
const nc = computed(() => trangThai.nguCanh)
const dangChay = computed(() => !!(v.tt?.dang_chay ?? nc.value?.dang_chay))
const ds = ref<DiaBan[]>([])
const loi = ref('')
const trenKho = ref(false)
const daNap = ref(false)
const moThem = ref(false)
const tab = ref('thong_tin')

async function nap() {
  try {
    const d = await api.get<{ ds: DiaBan[]; loi: string; tren_kho: boolean }>('/api/quan-tri-dia-ban/tong-quan')
    ds.value = d.ds
    loi.value = d.loi
    trenKho.value = d.tren_kho
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách địa bàn.'
  } finally {
    daNap.value = true
  }
}
watch(() => [trangThai.lanDoiNguCanh, nc.value?.dia_ban], () => { void nap() }, { immediate: true })

const dangChon = computed(() => ds.value.find(d => d.ma === nc.value?.dia_ban))
const capXa = computed(() => dangChon.value?.cap_xa ?? '')
const tenDangLam = computed(() => [capXa.value, dangChon.value?.ten_xa ?? nc.value?.ten_xa].filter(Boolean).join(' '))
const TABS = computed(() => [
  { label: 'Thông tin', value: 'thong_tin', slot: 'thong_tin' as const },
  ...(nc.value?.co_o_thon ? [{ label: chuThon(capXa.value), value: 'thon', slot: 'thon' as const }] : []),
  { label: 'Quy đổi tờ', value: 'quy_doi_to', slot: 'quy_doi_to' as const },
  { label: 'Địa chỉ 2 cấp', value: 'dia_chi', slot: 'dia_chi' as const },
])
/** Các khai báo của một địa bàn cho cột Khai báo: nhãn + đã có chưa. */
const khaiBao = (d: DiaBan) => [
  { nhan: d.ma_xa ? `Mã xã ${d.ma_xa}` : 'Mã xã', co: !!d.ma_xa },
  { nhan: 'Đã làm', co: !!d.da_lam, goi_y: d.da_lam },
  { nhan: 'Quy đổi tờ', co: d.quy_doi_to },
  { nhan: 'Địa chỉ 2 cấp', co: d.dia_chi_2_cap },
]

const chonDiaBan = useHanhDong(async (ma: string) => {
  datNguCanh(await api.put<NguCanh>('/api/dia-ban/dang-chon', { dia_ban: ma }))
  trangThai.canhBaoDoi = ''
})

// ---- cất địa bàn (hỏi lại trước khi làm)
const canCat = ref<DiaBan | null>(null)
const moCat = computed({ get: () => !!canCat.value, set: m => { if (!m) canCat.value = null } })
const cat = useHanhDong(async () => {
  const d = canCat.value
  if (!d) return
  const r = await api.post<NguCanh & { cat_vao: string }>('/api/quan-tri-dia-ban/cat', { dia_ban: d.ma })
  canCat.value = null
  datNguCanh(r)
  trangThai.canhBaoDoi = ''
  thongBao(`Đã cất địa bàn ${d.ten_xa} vào ${r.cat_vao} — không xóa gì; đổi tên thư mục về chỗ cũ là dùng lại được.`, 'success', 10)
  await nap()
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <section class="gtdd-qt">
      <div class="flex flex-wrap items-center gap-2">
        <h2 class="min-w-0 flex-1 text-lg font-semibold">Các địa bàn</h2>
        <UButton label="Thêm địa bàn" :icon="bieuTuong('add')" color="primary" size="sm" :disabled="dangChay" @click="moThem = true" />
      </div>
      <p class="text-sm text-[var(--gtdd-chu-phu)]">
        Trang của quản trị viên — bản đóng gói gửi người dùng không có trang này, cấu hình địa bàn đi kèm bản cài. Mọi trang làm theo địa bàn
        và thôn chọn ở ô Địa bàn làm việc đầu trang (hoặc nút Chọn ở đây); các tab bên dưới sửa khai báo của địa bàn đang làm.
      </p>
      <UAlert v-if="loi" color="warning" variant="subtle" :description="loi" />
      <div v-if="ds.length" class="overflow-x-auto">
        <table class="gtdd-qt__bang">
          <thead>
            <tr>
              <th>Thành phố / tỉnh</th><th>Xã / phường</th><th>Thư mục dữ liệu</th>
              <th class="so">Thôn</th><th class="so">Hồ sơ quét</th><th class="so">Phiên</th><th>Khai báo</th><th class="w-40" />
            </tr>
          </thead>
          <tbody>
            <tr v-for="d in ds" :key="d.ma" :class="{ 'dang-lam': d.ma === nc?.dia_ban }">
              <td><span class="cap">{{ chuTinh(d.cap_tinh) }}</span>{{ d.ten_tinh }}</td>
              <td><span class="cap">{{ chuXa(d.cap_xa) }}</span>{{ d.ten_xa }}</td>
              <td><code>{{ d.ma }}</code><span v-if="!d.tren_may" class="cap ml-2">chưa có trên máy</span></td>
              <td class="so">{{ d.so_thon || '' }}</td>
              <td class="so">{{ d.so_ho_so || '' }}</td>
              <td class="so">{{ d.so_phien || '' }}</td>
              <td>
                <div class="flex flex-wrap gap-1">
                  <UBadge v-for="k in khaiBao(d)" :key="k.nhan" :label="k.nhan" :title="k.co ? (k.goi_y || 'Đã khai') : 'Chưa khai'"
                          :color="k.co ? 'success' : 'neutral'" :variant="k.co ? 'subtle' : 'outline'" size="sm"
                          :class="{ 'gtdd-qt__chua': !k.co }" />
                </div>
              </td>
              <td class="text-right whitespace-nowrap">
                <UBadge v-if="d.ma === nc?.dia_ban" label="Đang làm" color="neutral" variant="subtle" />
                <UButton v-else label="Chọn" color="neutral" variant="outline" size="xs" :disabled="dangChay" :loading="chonDiaBan.dang.value"
                         :aria-label="`Chọn địa bàn ${d.ten_xa}`" @click="chonDiaBan.chay(d.ma)" />
                <UButton v-if="!trenKho && d.tren_may" label="Cất" color="neutral" variant="ghost" size="xs" class="ml-1" :disabled="dangChay"
                         :aria-label="`Cất địa bàn ${d.ten_xa}`" @click="canCat = d" />
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <UAlert v-else-if="daNap && !loi" color="neutral" variant="subtle"
              description="Chưa có địa bàn nào — bấm Thêm địa bàn để tạo địa bàn đầu tiên." />
    </section>

    <section v-if="nc?.dia_ban" class="gtdd-qt">
      <h2 class="text-lg font-semibold">{{ tenDangLam }} <span class="text-sm font-normal text-[var(--gtdd-chu-phu)]">— địa bàn đang làm</span></h2>
      <UTabs :key="nc.dia_ban" v-model="tab" :items="TABS" variant="link" :unmount-on-hide="false" class="w-full">
        <template #thong_tin><TabThongTin @doi="nap" /></template>
        <template #thon><TabThon :cap-xa="capXa" @doi="nap" /></template>
        <template #quy_doi_to><TabQuyDoiTo @doi="nap" /></template>
        <template #dia_chi><TabDiaChi @doi="nap" /></template>
      </UTabs>
    </section>

    <HopThemDiaBan v-model:open="moThem" />
    <UModal v-model:open="moCat" title="Cất địa bàn" :ui="{ content: 'max-w-md' }">
      <template #body>
        <p v-if="canCat" class="text-sm">
          Cất địa bàn <strong>{{ canCat.ten_xa }}</strong> (<code>{{ canCat.ma }}</code>): thư mục dữ liệu được <strong>đổi tên</strong> sang
          <code>data/_cu_/{{ canCat.ma }}_&lt;ngày giờ&gt;/</code> và địa bàn không còn trong danh sách. Không xóa gì — muốn dùng lại thì đổi tên
          thư mục về <code>data/{{ canCat.ma }}/</code>.
          <template v-if="canCat.ma === nc?.dia_ban"> Đây là địa bàn đang làm: sau khi cất, giao diện chuyển sang địa bàn còn lại đầu tiên.</template>
        </p>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton label="Cất địa bàn" color="primary" class="flex-1 justify-center" :disabled="dangChay" :loading="cat.dang.value" @click="cat.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="canCat = null" />
        </div>
      </template>
    </UModal>
  </div>
</template>

<style scoped>
.gtdd-qt { display: flex; flex-direction: column; gap: 12px; padding: 16px; border: 1px solid var(--gtdd-vien); border-radius: 12px; }
.gtdd-qt__bang { width: 100%; border-collapse: collapse; font-size: 14px; }
.gtdd-qt__bang th { padding: 6px 10px; text-align: left; font-size: 12.5px; font-weight: 500; color: var(--gtdd-chu-phu);
  border-bottom: 1px solid var(--gtdd-vien); white-space: nowrap; }
.gtdd-qt__bang td { padding: 7px 10px; border-bottom: 1px solid var(--gtdd-vien); vertical-align: middle; }
.gtdd-qt__bang tbody tr:last-child td { border-bottom: 0; }
.gtdd-qt__bang tr.dang-lam td { background: var(--gtdd-nen-phu); font-weight: 500; }
.gtdd-qt__bang .cap { margin-right: 6px; font-size: 12px; font-weight: 400; color: var(--gtdd-chu-phu); }
.gtdd-qt__bang code { font-size: 12.5px; color: var(--gtdd-chu-phu); }
.gtdd-qt__bang .so { text-align: right; font-variant-numeric: tabular-nums; }
.gtdd-qt__chua { color: var(--gtdd-chu-phu); font-weight: 400; }
</style>

<!-- Dùng chung cho các tab (thành phần con): khung trong tab và bảng nhỏ nhập liệu -->
<style>
.gtdd-qt-khung { display: flex; flex-direction: column; gap: 10px; padding: 14px; border: 1px solid var(--gtdd-vien); border-radius: 12px; }
.gtdd-qt-bang-nho { align-self: flex-start; max-width: 100%; overflow-x: auto; border: 1px solid var(--gtdd-vien); border-radius: 12px; }
.gtdd-qt-bang-nho table { border-collapse: collapse; font-size: 14px; }
.gtdd-qt-bang-nho th { padding: 5px 8px; text-align: left; font-size: 12.5px; font-weight: 500; color: var(--gtdd-chu-phu);
  background: var(--gtdd-nen-phu); white-space: nowrap; }
.gtdd-qt-bang-nho td { padding: 3px 8px; border-top: 1px solid var(--gtdd-vien); vertical-align: middle; }
</style>
