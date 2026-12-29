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
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { trangThai } from '../../api/trang-thai'
import { apNguCanh, qt } from './nguon'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { DAI_MA_DVHC } from '../../gioi-han'
import { capXaChung, chuThon, chuTinh, chuXa } from '../chung/cap-don-vi'
import { cauLoiQuanTriDiaBan, tenXa, viecKhai, type DiaBan } from './quan-tri'

const props = defineProps<{ ds: DiaBan[]; loi: string; daNap: boolean }>()
// 18/11/2026: Cất = cất mềm trên máy chủ trung tâm (POST /api/v1/quan-tri-dia-ban/cat) — địa bàn rời mọi danh sách, dữ liệu giữ nguyên;
// đưa lại bằng Thêm xã / phường cùng tên (nút Đưa lại)
const emit = defineEmits<{ doi: []; them: [] }>()
const nc = computed(() => trangThai.nguCanh)

// bảng dùng chung (13/11/2026): STT, sắp xếp, tìm; địa bàn đang làm ghim đầu bảng và tô nền
const COT = computed<Cot<DiaBan>[]>(() => [
  { khoa: 'xa', nhan: chu('qtxa.xa'), giaTri: d => `${d.ten_xa} ${d.ten_tinh}` },
  { khoa: 'so_thon', nhan: chuThon(capXaChung(props.ds.map(d => d.cap_xa))), so: true },
  { khoa: 'so_to', nhan: chu('qtxa.to_da_gan'), so: true },
  { khoa: 'so_ho_so', nhan: chu('qtxa.ho_so_quet'), so: true },
  { khoa: 'so_phien', nhan: chu('qtxa.phien'), so: true },
  { khoa: 'khai_bao', nhan: chu('qtxa.khai_bao'), khongSap: true, giaTri: () => '' },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
])
const dangLam = (d: DiaBan) => d.ma === nc.value?.dia_ban

// ---- hộp Sửa xã / phường: tên có dấu + mã xã (trống = giữ mã đang có) + cấp xã và các xã cũ của Địa chỉ 2 cấp
const CAP_XA = computed(() => [{ label: chu('cap.xa'), value: 'Xã' }, { label: chu('cap.phuong'), value: 'Phường' }, { label: chu('cap.dac_khu'), value: 'Đặc khu' }])
const sua = ref<{ d: DiaBan; ten: string; ma: string; cap: string; xa_cu: string[] } | null>(null)
const moSua = computed({ get: () => !!sua.value, set: m => { if (!m) sua.value = null } })
const loiSuaApi = ref<LoiApi | null>(null)   // giữ lỗi gốc: câu hiện theo ngôn ngữ đang chọn (#1046 đợt 136)
const loiSua = computed(() => (loiSuaApi.value ? cauLoiQuanTriDiaBan(loiSuaApi.value) : ''))
function moHopSua(d: DiaBan) {
  loiSuaApi.value = null
  sua.value = { d, ten: d.ten_xa, ma: d.ma_xa, cap: d.cap_xa, xa_cu: [...(d.xa_cu ?? [])] }
}
const maSua = computed(() => sua.value?.ma.trim() ?? '')
const loiMa = computed(() => (maSua.value && !/^\d{5}$/.test(maSua.value)
  ? chu('qtxa.loi_ma', { ma: maSua.value }) : ''))
const daDoiSua = computed(() => !!sua.value && (sua.value.ten.trim() !== sua.value.d.ten_xa || (!!maSua.value && maSua.value !== sua.value.d.ma_xa)
  || sua.value.cap !== sua.value.d.cap_xa || sua.value.xa_cu.join('|') !== (sua.value.d.xa_cu ?? []).join('|')))
function themXaCu(s: string) {
  const t = s.trim()
  if (t && sua.value && !sua.value.xa_cu.includes(t)) sua.value.xa_cu = [...sua.value.xa_cu, t]
}
const luuSua = useHanhDong(async () => {
  const h = sua.value
  if (!h) return
  loiSuaApi.value = null
  try {
    await qt.put('/xa', { dia_ban: h.d.ma, ten: h.ten, ma_xa: maSua.value, cap_xa: h.cap, xa_cu: h.xa_cu })
    await apNguCanh(false)
  } catch (e) {
    if (e instanceof LoiApi && e.status === 422) { loiSuaApi.value = e; return }
    throw e
  }
  sua.value = null
  thongBao(chu('qtxa.da_luu', { ten: tenXa({ cap_xa: h.cap, ten_xa: h.ten.trim() }) }), 'success')
  emit('doi')
})

// ---- cất địa bàn (hỏi lại trước khi làm)
const canCat = ref<DiaBan | null>(null)
const moCat = computed({ get: () => !!canCat.value, set: m => { if (!m) canCat.value = null } })
const cat = useHanhDong(async () => {
  const d = canCat.value
  if (!d) return
  await qt.post('/cat', { dia_ban: d.ma })               // cất mềm, đọc lại danh sách địa bàn (đang làm thì sang địa bàn khác)
  canCat.value = null
  await apNguCanh()
  thongBao(chu('qtxa.da_cat', { ten: d.ten_xa }), 'success', 10)
  emit('doi')
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <section class="gtdd-qt-the" :aria-label="chu('qtxa.cac_dia_ban')">
      <UAlert v-if="loi" color="warning" variant="subtle" :description="loi" />
      <BangDuLieu :dang-tai="!daNap" :cot="COT" :dong="ds" khoa-dong="ma" :nhan-dong="d => d.ten_xa" :ghim="dangLam"
                  :lop-dong="d => (dangLam(d) ? 'gtdd-qt-dang-lam' : '')" @bam="d => { if (d.tren_may) moHopSua(d) }">
        <template #o-xa="{ dong }">
          <div>
            <span class="mr-1.5 text-xs text-[var(--gtdd-chu-phu)]">{{ chuXa(dong.cap_xa) }}</span>
            <span class="font-medium">{{ dong.ten_xa }}</span>
          </div>
          <div class="text-xs text-[var(--gtdd-chu-phu)]">
            {{ chuTinh(dong.cap_tinh) }} {{ dong.ten_tinh }}
            <template v-if="!dong.tren_may">{{ chu('qtxa.chua_co_tren_may') }}</template>
          </div>
        </template>
        <template #o-so_thon="{ dong }">{{ dong.so_thon || '' }}</template>
        <template #o-so_to="{ dong }">{{ dong.so_to || '' }}</template>
        <template #o-so_ho_so="{ dong }">{{ dong.so_ho_so || '' }}</template>
        <template #o-so_phien="{ dong }">{{ dong.so_phien || '' }}</template>
        <template #o-khai_bao="{ dong }">
          <div class="flex min-w-[var(--gtdd-ds-khai-bao-xa-rong-toi-thieu)] flex-wrap gap-1">
            <UTooltip v-for="k in viecKhai(dong)" :key="k.nhan" :text="chu('qtxa.tooltip_viec', { nhan: k.nhan, trang_thai: chu(k.co ? 'qtxa.da_khai' : 'qtxa.chua_khai'), goi_y: k.goi_y })">
              <UBadge :label="k.ngan" :color="k.co ? 'success' : 'neutral'" :variant="k.co ? 'subtle' : 'outline'" size="sm"
                      :class="{ 'gtdd-qt-chua': !k.co }" />
            </UTooltip>
          </div>
        </template>
        <template #o-thao_tac="{ dong }">
          <div class="flex items-center justify-end gap-1 whitespace-nowrap">
            <UBadge v-if="dong.ma === nc?.dia_ban" :label="chu('qtxa.dang_lam')" color="neutral" variant="subtle" />
            <UButton v-if="dong.tren_may" :label="chu('qtxa.sua')" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs"
                     :aria-label="chu('qtxa.aria_sua', { ten: dong.ten_xa })" @click="moHopSua(dong)" />
            <UButton v-if="dong.tren_may" :label="chu('qtxa.cat')" :icon="bieuTuong('drive_file_move')" color="neutral" variant="outline" size="xs"
                     :aria-label="chu('qtxa.aria_cat', { ten: dong.ten_xa })" @click="canCat = dong" />
          </div>
        </template>
        <template #cong-cu>
          <UTooltip :text="chu('qtxa.them')">
            <UButton :icon="bieuTuong('add')" color="primary" size="sm" :aria-label="chu('qtxa.them')" @click="emit('them')" />
          </UTooltip>
        </template>
        <template #trong>
          <UEmpty v-if="!loi" :icon="bieuTuong('add_location_alt')" :title="chu('qtxa.trong')" :description="chu('qtxa.trong_mo_ta')"
                  variant="naked" size="sm" />
        </template>
      </BangDuLieu>
    </section>

    <UModal v-model:open="moSua" :title="chu('qtxa.sua_tieu_de', { ten: sua ? tenXa(sua.d) : '' })" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div v-if="sua" class="flex flex-col gap-3">
          <div class="flex items-end gap-2">
            <UFormField :label="chu('qtxa.cap_xa')" class="w-32"><USelect v-model="sua.cap" :items="CAP_XA" :placeholder="chu('qtxa.chon')" class="w-full" :aria-label="chu('qtxa.cap_xa')" /></UFormField>
            <UFormField :label="chu('qtxa.ten_xa')" class="min-w-0 flex-1"><UInput v-model="sua.ten" class="w-full" /></UFormField>
          </div>
          <UFormField :label="chu('qtxa.ma_dvhc')"><UInput v-model="sua.ma" :maxlength="DAI_MA_DVHC" :placeholder="chu('qtxa.ma_dvhc_ph')" class="w-full" /></UFormField>
          <UFormField :label="chu('qtxa.xa_cu')">
            <UInputMenu v-model="sua.xa_cu" :items="sua.xa_cu" multiple create-item :placeholder="chu('qtxa.xa_cu_ph')" class="w-full" :aria-label="chu('qtxa.xa_cu')" @create="themXaCu" />
          </UFormField>
          <UAlert v-if="loiMa" color="error" variant="subtle" :description="loiMa" />
          <UAlert v-if="loiSua" color="error" variant="subtle" :description="loiSua" />
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton :label="chu('qtxa.luu')" color="primary" class="flex-1 justify-center" :disabled="!daDoiSua || !sua?.ten.trim() || !!loiMa"
                   :loading="luuSua.dang.value" @click="luuSua.chay()" />
          <UButton :label="chu('chung.huy')" color="neutral" variant="outline" class="flex-1 justify-center" @click="sua = null" />
        </div>
      </template>
    </UModal>

    <UModal v-model:open="moCat" :title="chu('qtxa.cat_tieu_de')" :ui="{ content: 'max-w-md' }">
      <template #body>
        <p v-if="canCat" class="text-sm">
          {{ chu('qtxa.cat_mo_ta_truoc') }}<strong>{{ canCat.ten_xa }}</strong>{{ chu('qtxa.cat_mo_ta_sau') }}
          <template v-if="canCat.ma === nc?.dia_ban">{{ chu('qtxa.cat_dang_lam') }}</template>
        </p>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton :label="chu('qtxa.cat_tieu_de')" color="primary" class="flex-1 justify-center" :loading="cat.dang.value" @click="cat.chay()" />
          <UButton :label="chu('chung.huy')" color="neutral" variant="outline" class="flex-1 justify-center" @click="canCat = null" />
        </div>
      </template>
    </UModal>
  </div>
</template>
