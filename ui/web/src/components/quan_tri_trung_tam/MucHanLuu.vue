<script setup lang="ts">
// Mục Hạn lưu của trang Quản trị (BM-13, người dùng chốt 29/11/2026: "ok, nhưng trên drive thì giữ alll nhé") — địa bàn đang làm (ô Địa
// bàn làm việc góc phải trên). Hai việc, đều chỉ quản trị viên và đều hỏi lại HAI BƯỚC trong UModal trước khi máy chủ xóa:
//   - Xóa theo hồ sơ (dân yêu cầu / nhập nhầm): gõ mã hồ sơ + lý do → Xem trước (máy chủ chỉ đếm) → Xóa… → bước 1 xem số đếm, bước 2 gõ
//     lại đúng mã → Xóa. Máy chủ xóa ảnh / PDF trên máy chủ, ẩn danh hàng (bỏ họ tên, số giấy tờ; giữ mã + tờ / thửa), ghi một dòng
//     nhật ký "Xóa theo yêu cầu".
//   - Xóa ảnh hồ sơ đã bàn giao quá 12 tháng: Xem trước → Xóa ảnh… → bước 1 danh sách mã, bước 2 bấm xác nhận lần nữa. Giữ hàng (mã, tờ
//     / thửa, ngày). Máy chủ chỉ xóa tệp đã lên Drive; hồ sơ bỏ qua (không Drive, chưa lên Drive, đang OCR) hiện thành một câu.
// Bản trên Drive không bị xóa — câu báo của máy chủ nói rõ, quản trị viên xóa tay nếu cần. Logic: han-luu.ts.
import { computed, ref } from 'vue'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { SO_MUC_CHI_TIET } from '../../gioi-han'
import { coGi, goDungMa, NHAN_DEM, nhanCauXoaHanLuu, taoHanLuu } from './han-luu'

const props = defineProps<{ diaBanId: number }>()
const { tt, xemHoSo, xoaHoSo, xemBanGiao, xoaBanGiao } = taoHanLuu()

// hộp hỏi lại: viec = 'ho_so' | 'ban_giao'; buoc 1 → 2
const mo = ref(false)
const viec = ref<'ho_so' | 'ban_giao'>('ho_so')
const buoc = ref(1)
const goLai = ref('')
const duocXoa = computed(() => (viec.value === 'ho_so' ? goDungMa(goLai.value, tt.maDaXem) : true))

function hoi(v: 'ho_so' | 'ban_giao') {
  viec.value = v
  buoc.value = 1
  goLai.value = ''
  mo.value = true
}

async function xoa() {
  const ok = viec.value === 'ho_so' ? await xoaHoSo(props.diaBanId) : await xoaBanGiao(props.diaBanId)
  mo.value = false
  if (ok) thongBao(nhanCauXoaHanLuu(tt.xong), 'success')
}
</script>

<template>
  <section class="gtdd-qt-the" :aria-label="chu('qthl.aria_han_luu')">
    <UAlert color="neutral" variant="subtle" :icon="bieuTuong('info')"
            :description="chu('qthl.chi_may_chu')" />
    <UAlert v-if="tt.loi" color="error" variant="subtle" :description="tt.loi" />
    <UAlert v-if="tt.xong" color="success" variant="subtle" :description="nhanCauXoaHanLuu(tt.xong)" />

    <h3 class="text-sm font-semibold">{{ chu('qthl.xoa_ho_so') }}</h3>
    <div class="flex flex-wrap items-end gap-2">
      <UFormField :label="chu('qthl.ma_ho_so')"><UInput v-model="tt.ma" placeholder="AB 12345678" class="w-56" /></UFormField>
      <UFormField :label="chu('qthl.ly_do')" :help="chu('qthl.ly_do_giup')" class="min-w-72 flex-1">
        <UInput v-model="tt.lyDo" :placeholder="chu('qthl.ly_do_ph')" class="w-full" />
      </UFormField>
      <UButton :label="chu('qthl.xem_truoc')" :icon="bieuTuong('search')" color="neutral" variant="outline" :loading="tt.dang"
               :disabled="!tt.ma.trim()" @click="xemHoSo(diaBanId)" />
    </div>
    <div v-if="tt.dem" class="flex flex-col gap-2">
      <dl class="grid w-fit grid-cols-[var(--gtdd-luoi-tu-dong)] gap-x-6 gap-y-1 text-sm" :aria-label="chu('qthl.aria_se_xoa')">
        <template v-for="[k, nhan] in NHAN_DEM.filter(([k]) => tt.dem && tt.dem[k] !== undefined)" :key="k">
          <dt class="text-[var(--gtdd-chu-phu)]">{{ chu(nhan) }}</dt><dd class="text-right tabular-nums">{{ tt.dem[k] }}</dd>
        </template>
      </dl>
      <p v-if="!coGi(tt.dem)" class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('qthl.khong_thay') }}</p>
      <UButton v-else :label="chu('qthl.xoa_cham')" :icon="bieuTuong('delete')" color="error" variant="outline" class="self-start"
               :disabled="tt.dang || tt.lyDo.trim().length < 3" @click="hoi('ho_so')" />
    </div>

    <USeparator />
    <h3 class="text-sm font-semibold">{{ chu('qthl.xoa_ban_giao_thang', { thang: tt.thang }) }}</h3>
    <UButton :label="chu('qthl.xem_truoc')" :icon="bieuTuong('search')" color="neutral" variant="outline" class="self-start" :loading="tt.dang"
             @click="xemBanGiao(diaBanId)" />
    <template v-if="tt.banGiao">
      <p class="text-sm">{{ chu('qthl.so_ho_so_con_tep', { so: tt.banGiao.length }) }}</p>
      <p v-if="tt.boQua" class="text-sm text-[var(--gtdd-chu-phu)]">{{ tt.boQua }}</p>
      <UButton v-if="tt.banGiao.length" :label="chu('qthl.xoa_anh_cham')" :icon="bieuTuong('delete')" color="error" variant="outline" class="self-start"
               :disabled="tt.dang" @click="hoi('ban_giao')" />
    </template>

    <UModal v-model:open="mo" :title="viec === 'ho_so' ? chu('qthl.xoa_ho_so') : chu('qthl.xoa_ban_giao')" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div class="flex flex-col gap-3 text-sm">
          <template v-if="buoc === 1">
            <template v-if="viec === 'ho_so'">
              <p>{{ chu('qthl.xoa_ho_so_cau', { ma: tt.maDaXem }) }}</p>
              <p>{{ chu('qthl.dem_tom_tat', { tep: tt.dem?.tep ?? 0, dong_ra_soat: tt.dem?.dong_ra_soat ?? 0,
                don: tt.dem?.don ?? 0, dong_nhat_ky: tt.dem?.dong_nhat_ky ?? 0 }) }}</p>
            </template>
            <template v-else>
              <p>{{ chu('qthl.xoa_ban_giao_cau', { so: tt.banGiao?.length ?? 0 }) }}</p>
              <p class="text-[var(--gtdd-chu-phu)]">{{ tt.banGiao?.slice(0, SO_MUC_CHI_TIET).map(h => h.ma).join(', ') }}{{ (tt.banGiao?.length ?? 0) > SO_MUC_CHI_TIET ? '…' : '' }}</p>
            </template>
            <p class="text-[var(--gtdd-chu-phu)]">{{ chu('qthl.drive_khong_xoa') }}</p>
          </template>
          <template v-else>
            <UFormField v-if="viec === 'ho_so'" :label="chu('qthl.go_lai_ma')">
              <UInput v-model="goLai" :placeholder="tt.maDaXem" class="w-full" autofocus />
            </UFormField>
            <p v-else>{{ chu('qthl.bam_xoa_lan_nua') }}</p>
          </template>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full justify-end gap-2">
          <UButton :label="chu('qthl.huy')" color="neutral" variant="ghost" @click="mo = false" />
          <UButton v-if="buoc === 1" :label="chu('qthl.tiep_tuc')" color="error" variant="outline" @click="buoc = 2" />
          <UButton v-else :label="chu('qthl.xoa')" :icon="bieuTuong('delete')" color="error" :loading="tt.dang" :disabled="!duocXoa" @click="xoa" />
        </div>
      </template>
    </UModal>
  </section>
</template>
