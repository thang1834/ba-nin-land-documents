<script setup lang="ts">
// Bước 3 (đơn Word) trên MÁY CHỦ TRUNG TÂM, cho phiên đang chọn ở khung Bước 1 (Buoc1TrungTam.vue): máy chủ tạo đơn từ sổ theo dõi
// trong CSDL (trung_tam/buoc_3.py — sổ có thửa nhờ Bước 2, nút Thêm thửa từ Bước 1 ở trang Sổ theo dõi) vào dot/<phiên>/bieu_mau/ của
// cây tệp. Trang hiện số đơn theo thư mục, tải cả thư mục đơn thành ZIP (không kèm đơn cũ _cu_<giờ>/) và file lý do chưa tạo.
import { computed, ref } from 'vue'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import { donCuaPhien, luuVe, moTa, taiTep, taiZip, THU_MUC_DON, thuMucBieuMau, xepBuoc3, type TepCay, type ViecTho } from './may-tho'
import ViecMayTho from './ViecMayTho.vue'

const props = defineProps<{ diaBanId: number; dot: string; tep: TepCay[]; dangTai: boolean }>()
const emit = defineEmits<{ xong: [v: ViecTho] }>()

const lanNap = ref(0)
const don = computed(() => donCuaPhien(props.tep, props.dot))
const chiTiet = computed(() => Object.entries(THU_MUC_DON).map(([k, nhan]) => `${nhan} ${don.value.theoThuMuc[k] ?? 0}`).join(' · '))

const xep = useHanhDong(async () => {
  const r = await xepBuoc3(props.diaBanId, props.dot)
  thongBao(r.daCo ? `${moTa(r.viec)} đang chờ / đang chạy rồi — theo dõi ở bảng dưới` : `Đã xếp ${moTa(r.viec)}`, r.daCo ? 'info' : 'success')
  lanNap.value++
})
const taiTatCa = useHanhDong(async () => {
  luuVe(await taiZip(props.diaBanId, thuMucBieuMau(props.dot)), `don_${props.dot}.zip`)
})
const taiLyDo = useHanhDong(async (t: TepCay) => {
  luuVe(await taiTep(props.diaBanId, t.duong), t.duong.split('/').pop()!)
})
</script>

<template>
  <section class="flex flex-col gap-4 rounded-xl border border-[var(--gtdd-vien)] p-4">
    <h4 class="text-lg font-semibold">Bước 3 — đơn Word trên máy chủ</h4>
    <p class="text-sm">
      Phiên {{ dot }}: <span class="font-medium">{{ don.tong }} đơn</span>
      <span v-if="don.tong" class="text-[var(--gtdd-chu-phu)]"> ({{ chiTiet }})</span>
    </p>
    <div class="flex flex-wrap items-center gap-2">
      <UButton label="Tạo đơn Word (Bước 3)" :icon="bieuTuong('chay')" color="primary" size="lg" :loading="xep.dang.value" @click="xep.chay()" />
      <UButton label="Tải tất cả đơn (ZIP)" :icon="bieuTuong('tai')" color="neutral" variant="outline" :disabled="!don.tong || dangTai"
               :loading="taiTatCa.dang.value" @click="taiTatCa.chay()" />
      <UButton v-if="don.lyDo" label="Lý do chưa tạo" :icon="bieuTuong('tai')" color="neutral" variant="ghost" :loading="taiLyDo.dang.value"
               @click="taiLyDo.chay(don.lyDo)" />
    </div>
    <ViecMayTho :dia-ban-id="diaBanId" :loai="['buoc_3']" :lan-nap="lanNap" tieu-de="Việc Bước 3"
                trong="Chưa tạo đơn lần nào." @xong="v => emit('xong', v)" />
  </section>
</template>
