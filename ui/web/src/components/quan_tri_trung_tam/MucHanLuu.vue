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
import { coGi, goDungMa, NHAN_DEM, taoHanLuu } from './han-luu'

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
  if (ok) thongBao(tt.xong, 'success')
}
</script>

<template>
  <section class="gtdd-qt-the" aria-label="Hạn lưu">
    <UAlert color="neutral" variant="subtle" :icon="bieuTuong('info')"
            description="Chỉ xóa bản trên máy chủ. Bản trên Drive giữ nguyên — xóa tay nếu cần." />
    <UAlert v-if="tt.loi" color="error" variant="subtle" :description="tt.loi" />
    <UAlert v-if="tt.xong" color="success" variant="subtle" :description="tt.xong" />

    <h3 class="text-sm font-semibold">Xóa theo hồ sơ</h3>
    <div class="flex flex-wrap items-end gap-2">
      <UFormField label="Mã hồ sơ"><UInput v-model="tt.ma" placeholder="AB 12345678" class="w-56" /></UFormField>
      <UFormField label="Lý do" help="Không ghi họ tên, số giấy tờ — lý do lưu mãi trong nhật ký." class="min-w-72 flex-1">
        <UInput v-model="tt.lyDo" placeholder="Dân yêu cầu / nhập nhầm…" class="w-full" />
      </UFormField>
      <UButton label="Xem trước" :icon="bieuTuong('search')" color="neutral" variant="outline" :loading="tt.dang"
               :disabled="!tt.ma.trim()" @click="xemHoSo(diaBanId)" />
    </div>
    <div v-if="tt.dem" class="flex flex-col gap-2">
      <dl class="grid w-fit grid-cols-[auto_auto] gap-x-6 gap-y-1 text-sm" aria-label="Những gì sẽ xóa">
        <template v-for="[k, nhan] in NHAN_DEM.filter(([k]) => tt.dem && tt.dem[k] !== undefined)" :key="k">
          <dt class="text-[var(--gtdd-chu-phu)]">{{ nhan }}</dt><dd class="text-right tabular-nums">{{ tt.dem[k] }}</dd>
        </template>
      </dl>
      <p v-if="!coGi(tt.dem)" class="text-sm text-[var(--gtdd-chu-phu)]">Không thấy gì của mã này ở địa bàn đang làm.</p>
      <UButton v-else label="Xóa…" :icon="bieuTuong('delete')" color="error" variant="outline" class="self-start"
               :disabled="tt.dang || tt.lyDo.trim().length < 3" @click="hoi('ho_so')" />
    </div>

    <USeparator />
    <h3 class="text-sm font-semibold">Xóa ảnh hồ sơ đã bàn giao quá {{ tt.thang }} tháng</h3>
    <UButton label="Xem trước" :icon="bieuTuong('search')" color="neutral" variant="outline" class="self-start" :loading="tt.dang"
             @click="xemBanGiao(diaBanId)" />
    <template v-if="tt.banGiao">
      <p class="text-sm">{{ tt.banGiao.length }} hồ sơ còn tệp trên máy chủ.</p>
      <p v-if="tt.boQua" class="text-sm text-[var(--gtdd-chu-phu)]">{{ tt.boQua }}</p>
      <UButton v-if="tt.banGiao.length" label="Xóa ảnh…" :icon="bieuTuong('delete')" color="error" variant="outline" class="self-start"
               :disabled="tt.dang" @click="hoi('ban_giao')" />
    </template>

    <UModal v-model:open="mo" :title="viec === 'ho_so' ? 'Xóa theo hồ sơ' : 'Xóa ảnh hồ sơ đã bàn giao'" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div class="flex flex-col gap-3 text-sm">
          <template v-if="buoc === 1">
            <template v-if="viec === 'ho_so'">
              <p>Xóa ảnh / PDF của hồ sơ "{{ tt.maDaXem }}" trên máy chủ, bỏ họ tên và số giấy tờ khỏi các dòng.</p>
              <p>{{ tt.dem?.tep ?? 0 }} tệp, {{ tt.dem?.dong_ra_soat ?? 0 }} dòng rà soát, {{ tt.dem?.don ?? 0 }} đơn,
                {{ tt.dem?.dong_nhat_ky ?? 0 }} dòng nhật ký. Không hoàn tác được.</p>
            </template>
            <template v-else>
              <p>Xóa tệp của {{ tt.banGiao?.length ?? 0 }} hồ sơ trên máy chủ; hàng (mã, tờ / thửa, ngày) giữ nguyên. Không hoàn tác được.</p>
              <p class="text-[var(--gtdd-chu-phu)]">{{ tt.banGiao?.slice(0, 20).map(h => h.ma).join(', ') }}{{ (tt.banGiao?.length ?? 0) > 20 ? '…' : '' }}</p>
            </template>
            <p class="text-[var(--gtdd-chu-phu)]">Bản trên Drive không bị xóa — xóa tay nếu cần.</p>
          </template>
          <template v-else>
            <UFormField v-if="viec === 'ho_so'" label="Gõ lại mã hồ sơ để xác nhận">
              <UInput v-model="goLai" :placeholder="tt.maDaXem" class="w-full" autofocus />
            </UFormField>
            <p v-else>Bấm Xóa lần nữa để xóa thật.</p>
          </template>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full justify-end gap-2">
          <UButton label="Hủy" color="neutral" variant="ghost" @click="mo = false" />
          <UButton v-if="buoc === 1" label="Tiếp tục" color="error" variant="outline" @click="buoc = 2" />
          <UButton v-else label="Xóa" :icon="bieuTuong('delete')" color="error" :loading="tt.dang" :disabled="!duocXoa" @click="xoa" />
        </div>
      </template>
    </UModal>
  </section>
</template>
