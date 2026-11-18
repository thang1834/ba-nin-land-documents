<script setup lang="ts">
// Mục Xã / phường của giao diện quản trị địa bàn (13/11/2026 — bảng Các địa bàn của trang cũ): mỗi xã / phường là một địa bàn
// (thư mục data/<tỉnh>/<xã>/). Bảng mọi địa bàn (tên xã, dưới là tỉnh và thư mục dữ liệu) kèm số thôn, tờ đã gán thôn, hồ sơ quét, phiên và các khai báo đã có; nút Thêm xã / phường
// (13/11/2026 — trước là Thêm địa bàn; hộp chọn tỉnh đã thêm ở mục Tỉnh / thành phố, gõ tên xã);
// cột thao tác của mỗi dòng: Sửa (hộp tên xã có dấu + mã xã 5 chữ số — PUT /xa ghi dia_ban.json của xã đó, không cần là địa bàn đang
// làm; 13/11/2026, người dùng bỏ khung Tên hiển thị và Mã xã của tab Thông tin: "khi edit thông tin xã thì điền mã luôn" — tên tỉnh sửa ở
// mục Tỉnh / thành phố), Cất (đổi tên thư mục sang data/_cu_/…, không xóa — POST /cat, hỏi lại trước khi làm; chế độ máy, và bản web từ
// 18/11/2026 — cất mềm trên máy chủ trung tâm). Không
// có nút Chọn (13/11/2026, người dùng: "bỏ cái action chọn này đi vì ở các page có thể chọn qua select ở góc phải rồi") — đổi địa bàn
// đang làm ở ô Địa bàn làm việc trên hàng đầu; dòng đang làm có nhãn Đang làm. Tab Thông tin bỏ 13/11/2026: tên + mã vào hộp Sửa, danh
// sách đã làm về ô Tổng hợp thửa đã xử lý của Bước 1 (người dùng: "Gộp về Bước 1, bỏ ở Quản trị"). Khối Địa chỉ 2 cấp của địa bàn đang
// làm dưới bảng bỏ 14/11/2026 (người dùng: "phần xã cũ cho vào xã", "phần thôn cũ cho vào thôn"): cấp xã + các xã cũ đã sáp nhập vào ở
// hộp Sửa (tên xã mới = tên trong hộp, tỉnh mới theo mục Tỉnh / thành phố), tên thôn cũ trong địa chỉ ở hộp Sửa thôn của mục Thôn / TDP.
import { computed, ref } from 'vue'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { api, LoiApi } from '../../api/client'
import { laWeb } from '../../api/la-web'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { datNguCanh, trangThai, type NguCanh } from '../../api/trang-thai'
import { apNguCanh, qt } from './nguon'
import { bieuTuong } from '../../bieu-tuong'
import { chuTinh, chuXa } from '../chung/cap-don-vi'
import { tenXa, viecKhai, type DiaBan } from './quan-tri'

defineProps<{ ds: DiaBan[]; loi: string; trenKho: boolean; daNap: boolean; dangChay: boolean }>()
// bản web (18/11/2026): Cất = cất mềm trên máy chủ trung tâm (POST /api/v1/quan-tri-dia-ban/cat) — địa bàn rời mọi danh sách, dữ liệu giữ
// nguyên; đưa lại bằng Thêm xã / phường cùng tên (nút Đưa lại)
const coWeb = laWeb()
const emit = defineEmits<{ doi: []; them: [] }>()
const nc = computed(() => trangThai.nguCanh)

// bảng dùng chung (13/11/2026): STT, sắp xếp, tìm; địa bàn đang làm ghim đầu bảng và tô nền
const COT: Cot<DiaBan>[] = [
  { khoa: 'xa', nhan: 'Xã / phường', giaTri: d => `${d.ten_xa} ${d.ten_tinh}` },
  { khoa: 'so_thon', nhan: 'Thôn', so: true },
  { khoa: 'so_to', nhan: 'Tờ đã gán', so: true },
  { khoa: 'so_ho_so', nhan: 'Hồ sơ quét', so: true },
  { khoa: 'so_phien', nhan: 'Phiên', so: true },
  { khoa: 'khai_bao', nhan: 'Khai báo', khongSap: true, giaTri: () => '' },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]
const dangLam = (d: DiaBan) => d.ma === nc.value?.dia_ban

// ---- hộp Sửa xã / phường: tên có dấu + mã xã (trống = giữ mã đang có) + cấp xã và các xã cũ của Địa chỉ 2 cấp
const CAP_XA = ['Xã', 'Phường', 'Đặc khu']
const sua = ref<{ d: DiaBan; ten: string; ma: string; cap: string; xa_cu: string[] } | null>(null)
const moSua = computed({ get: () => !!sua.value, set: m => { if (!m) sua.value = null } })
const loiSua = ref('')
function moHopSua(d: DiaBan) {
  loiSua.value = ''
  sua.value = { d, ten: d.ten_xa, ma: d.ma_xa, cap: d.cap_xa, xa_cu: [...(d.xa_cu ?? [])] }
}
const maSua = computed(() => sua.value?.ma.trim() ?? '')
const loiMa = computed(() => (maSua.value && !/^\d{5}$/.test(maSua.value)
  ? `Mã xã "${maSua.value}" không đúng: cần đúng 5 chữ số (ví dụ 07519).` : ''))
const daDoiSua = computed(() => !!sua.value && (sua.value.ten.trim() !== sua.value.d.ten_xa || (!!maSua.value && maSua.value !== sua.value.d.ma_xa)
  || sua.value.cap !== sua.value.d.cap_xa || sua.value.xa_cu.join('|') !== (sua.value.d.xa_cu ?? []).join('|')))
function themXaCu(s: string) {
  const t = s.trim()
  if (t && sua.value && !sua.value.xa_cu.includes(t)) sua.value.xa_cu = [...sua.value.xa_cu, t]
}
const luuSua = useHanhDong(async () => {
  const h = sua.value
  if (!h) return
  loiSua.value = ''
  try {
    await apNguCanh(await qt.put<NguCanh>('/xa', { dia_ban: h.d.ma, ten: h.ten, ma_xa: maSua.value, cap_xa: h.cap, xa_cu: h.xa_cu }), false)
  } catch (e) {
    if (e instanceof LoiApi && e.status === 422) { loiSua.value = e.loi; return }
    throw e
  }
  sua.value = null
  thongBao(`Đã lưu ${tenXa({ cap_xa: h.cap, ten_xa: h.ten.trim() })}.`, 'success')
  emit('doi')
})

// ---- cất địa bàn (hỏi lại trước khi làm)
const canCat = ref<DiaBan | null>(null)
const moCat = computed({ get: () => !!canCat.value, set: m => { if (!m) canCat.value = null } })
const cat = useHanhDong(async () => {
  const d = canCat.value
  if (!d) return
  if (coWeb) {                                          // máy chủ trung tâm: cất mềm, đọc lại danh sách địa bàn (đang làm thì sang địa bàn khác)
    await qt.post('/cat', { dia_ban: d.ma })
    canCat.value = null
    await apNguCanh(undefined)
  } else {
    const r = await api.post<NguCanh & { cat_vao: string }>('/api/quan-tri-dia-ban/cat', { dia_ban: d.ma })
    canCat.value = null
    datNguCanh(r)
  }
  trangThai.canhBaoDoi = ''
  thongBao(`Đã cất địa bàn ${d.ten_xa} (không xóa gì).`, 'success', 10)
  emit('doi')
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <section class="gtdd-qt-the">
      <div class="flex flex-wrap items-center gap-2">
        <h2 class="min-w-0 flex-1 font-semibold">Các địa bàn</h2>
        <UButton label="Thêm xã / phường" :icon="bieuTuong('add')" color="primary" size="sm" :disabled="dangChay" @click="emit('them')" />
      </div>
      <UAlert v-if="loi" color="warning" variant="subtle" :description="loi" />
      <BangDuLieu v-if="ds.length" :cot="COT" :dong="ds" khoa-dong="ma" :nhan-dong="d => d.ten_xa" :ghim="dangLam"
                  :lop-dong="d => (dangLam(d) ? 'gtdd-qt-dang-lam' : '')" @bam="d => { if (!dangChay && d.tren_may) moHopSua(d) }">
        <template #o-xa="{ dong }">
          <div>
            <span class="mr-1.5 text-xs text-[var(--gtdd-chu-phu)]">{{ chuXa(dong.cap_xa) }}</span>
            <span class="font-medium">{{ dong.ten_xa }}</span>
          </div>
          <div class="text-xs text-[var(--gtdd-chu-phu)]">
            {{ chuTinh(dong.cap_tinh) }} {{ dong.ten_tinh }}
            <template v-if="!dong.tren_may"> · chưa có trên máy</template>
          </div>
        </template>
        <template #o-so_thon="{ dong }">{{ dong.so_thon || '' }}</template>
        <template #o-so_to="{ dong }">{{ dong.so_to || '' }}</template>
        <template #o-so_ho_so="{ dong }">{{ dong.so_ho_so || '' }}</template>
        <template #o-so_phien="{ dong }">{{ dong.so_phien || '' }}</template>
        <template #o-khai_bao="{ dong }">
          <div class="flex min-w-[250px] flex-wrap gap-1">
            <UBadge v-for="k in viecKhai(dong)" :key="k.nhan" :label="k.ngan"
                    :title="`${k.nhan}: ${k.co ? 'đã khai' : 'chưa khai'} — ${k.goi_y}`"
                    :color="k.co ? 'success' : 'neutral'" :variant="k.co ? 'subtle' : 'outline'" size="sm"
                    :class="{ 'gtdd-qt-chua': !k.co }" />
          </div>
        </template>
        <template #o-thao_tac="{ dong }">
          <div class="flex items-center justify-end gap-1 whitespace-nowrap">
            <UBadge v-if="dong.ma === nc?.dia_ban" label="Đang làm" color="neutral" variant="subtle" />
            <UButton v-if="dong.tren_may" label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :disabled="dangChay"
                     :aria-label="`Sửa ${dong.ten_xa}`" @click="moHopSua(dong)" />
            <UButton v-if="!trenKho && dong.tren_may" label="Cất" :icon="bieuTuong('drive_file_move')" color="neutral" variant="outline" size="xs" :disabled="dangChay"
                     :aria-label="`Cất địa bàn ${dong.ten_xa}`" @click="canCat = dong" />
          </div>
        </template>
      </BangDuLieu>
      <UEmpty v-else-if="daNap && !loi" :icon="bieuTuong('add_location_alt')" title="Chưa có địa bàn nào"
              description="Bấm Thêm xã / phường để tạo địa bàn đầu tiên." variant="naked" />
    </section>

    <UModal v-model:open="moSua" :title="`Sửa ${sua ? tenXa(sua.d) : ''}`" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div v-if="sua" class="flex flex-col gap-3">
          <div class="flex items-end gap-2">
            <UFormField label="Cấp xã" class="w-32"><USelect v-model="sua.cap" :items="CAP_XA" placeholder="chọn" class="w-full" aria-label="Cấp xã" /></UFormField>
            <UFormField label="Tên xã / phường (có dấu)" class="min-w-0 flex-1"><UInput v-model="sua.ten" class="w-full" /></UFormField>
          </div>
          <UFormField label="Mã xã (5 chữ số)"><UInput v-model="sua.ma" :maxlength="5" placeholder="chưa khai" class="w-full" /></UFormField>
          <UFormField label="Các xã cũ đã sáp nhập vào" help="Địa chỉ ghi các xã này thì đổi sang địa chỉ mới. Gõ tên rồi Enter.">
            <UInputMenu v-model="sua.xa_cu" :items="sua.xa_cu" multiple create-item class="w-full" aria-label="Các xã cũ đã sáp nhập vào" @create="themXaCu" />
          </UFormField>
          <UAlert v-if="loiMa" color="error" variant="subtle" :description="loiMa" />
          <UAlert v-if="loiSua" color="error" variant="subtle" :description="loiSua" />
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton label="Lưu" color="primary" class="flex-1 justify-center" :disabled="dangChay || !daDoiSua || !sua?.ten.trim() || !!loiMa"
                   :loading="luuSua.dang.value" @click="luuSua.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="sua = null" />
        </div>
      </template>
    </UModal>

    <UModal v-model:open="moCat" title="Cất địa bàn" :ui="{ content: 'max-w-md' }">
      <template #body>
        <p v-if="canCat" class="text-sm">
          <template v-if="coWeb">Cất địa bàn <strong>{{ canCat.ten_xa }}</strong>: địa bàn không còn trong danh sách của mọi người, dữ liệu trên
            máy chủ giữ nguyên (không xóa). Đưa lại: Thêm xã / phường cùng tên.</template>
          <template v-else>Cất địa bàn <strong>{{ canCat.ten_xa }}</strong>: địa bàn không còn trong danh sách, dữ liệu được cất sang thư mục cũ (không xóa).</template>
          <template v-if="canCat.ma === nc?.dia_ban"> Đây là địa bàn đang làm: sau khi cất sẽ chuyển sang địa bàn khác.</template>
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
