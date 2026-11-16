<script setup lang="ts">
// Mục Bộ bản đồ của trang Quản trị khi Nơi làm (trang Cài đặt) = Máy chủ trung tâm (16/11/2026, người dùng: "nút đọc dgn ở máy thợ là
// sao ?, trong phần quản trị chúng ta đã xử lý phần này rồi mà" — đọc DGN chỉ còn ở đây, trang Bản đồ chỉ xem / quy chủ). Của địa bàn
// trên máy chủ: bảng bộ (danh sách bộ do quản trị viên đẩy lên — đổi bộ vẫn làm ở chế độ Trên máy này), file .dgn của bộ đang chọn trên
// cây tệp `dau_vao/ban_do/<bộ>/`, nút Đưa file .dgn lên (chỉ tải phần máy chủ chưa có), Đọc ở máy thợ (MicroStation chạy ở máy thợ — việc
// `doc_ban_do`, docs/may-chu-trung-tam.md mục 5n), bảng Việc đọc bản đồ. Chỉ quản trị viên (trang Quản trị; tuyến máy chủ cũng chỉ nhận
// quản trị viên).
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { trungTam } from '../../api/trung-tam'
import { bieuTuong } from '../../bieu-tuong'
import type { BoTq, TongQuan } from '../ban_do/tong-quan'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import HopThongBao from '../chung/HopThongBao.vue'
import { CO_TEP_TOI_DA, cauTienDo, coMB, duaDgn, dsTep, moTa, taiLenTheoSha, tepTrongThuMuc, xepDocBanDo, type TepCay,
  type TienDoDua } from '../may_tho/may-tho'
import ViecMayTho from '../may_tho/ViecMayTho.vue'

const props = defineProps<{ diaBanId: number }>()
const emit = defineEmits<{ doi: [] }>()

const THU_MUC = 'dau_vao/ban_do/'
const dsBo = ref<BoTq[]>([])
const tep = ref<TepCay[]>([])
const dangTai = ref(true)
const loi = ref('')
async function nap() {
  dangTai.value = true
  try {
    const [tq, t] = await Promise.all([trungTam.get<TongQuan>(`/api/v1/dia-ban/${props.diaBanId}/ban-do/tong-quan`), dsTep(props.diaBanId, THU_MUC)])
    dsBo.value = tq.bo?.ds ?? []
    tep.value = t
    loi.value = ''
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được bản đồ trên máy chủ trung tâm.'
  } finally {
    dangTai.value = false
  }
}
void nap()

const dgnCua = (ma: string) => tep.value.filter(t => t.duong.startsWith(`${THU_MUC}${ma}/`) && t.duong.toLowerCase().endsWith('.dgn')
  && t.duong.slice(THU_MUC.length + ma.length + 1).indexOf('/') < 0)
const maBo = ref('')
watch(dsBo, d => { if (!d.some(b => b.ma === maBo.value)) maBo.value = d[0]?.ma ?? '' })
const boDang = computed(() => dsBo.value.find(b => b.ma === maBo.value))
const fileBo = computed(() => dgnCua(maBo.value).map(t => ({ ...t, ten: t.duong.split('/').pop()! })))
const chon = ref<string[]>([])
watch(maBo, () => { chon.value = [] })

const COT_BO: Cot<BoTq>[] = [
  { khoa: 'ten', nhan: 'Bộ bản đồ' },
  { khoa: 'xa_cu', nhan: 'Thuộc xã cũ' },
  { khoa: 'so_dgn', nhan: 'File .dgn', so: true, giaTri: b => dgnCua(b.ma).length },
  { khoa: 'so_to', nhan: 'Tờ đã đọc', so: true },
]
type DongDgn = TepCay & { ten: string }
const COT_FILE: Cot<DongDgn>[] = [
  { khoa: 'ten', nhan: 'File' },
  { khoa: 'co', nhan: 'Dung lượng', so: true, giaTri: f => coMB(f.co) },
  { khoa: 'sua_luc', nhan: 'Đưa lên lúc', giaTri: f => new Date(f.sua_luc).toLocaleString('vi-VN') },
]

// ---- đưa .dgn lên
const oDgn = ref<HTMLInputElement | null>(null)
const tien = ref<TienDoDua | null>(null)
const duaLen = useHanhDong(async (e: Event) => {
  const o = e.target as HTMLInputElement
  const { tep: ds, boQua } = tepTrongThuMuc(o.files ?? [], ['.dgn'])
  o.value = ''
  if (boQua) thongBao(`Bỏ qua ${boQua} file không phải .dgn`, 'info')
  if (!ds.length) return
  const lon = ds.filter(t => t.tep.size > CO_TEP_TOI_DA)
  if (lon.length) {
    thongBao(`${lon.map(t => t.duong).join(', ')} lớn hơn ${coMB(CO_TEP_TOI_DA)}, máy chủ không nhận`, 'error')
    return
  }
  try {
    const { sha } = await taiLenTheoSha(props.diaBanId, ds, t => { tien.value = t })
    const kq = await duaDgn(props.diaBanId, maBo.value, sha)
    thongBao(`Đã đưa ${ds.length} file .dgn lên bộ ${boDang.value?.ten ?? kq.bo} — thêm ${kq.them}, thay ${kq.thay}, giữ ${kq.giu}`, 'success')
    await nap()
  } finally {
    tien.value = null
  }
})

// ---- đọc ở máy thợ
const ghiDe = ref(false)
const lanNap = ref(0)
const xep = useHanhDong(async () => {
  const r = await xepDocBanDo(props.diaBanId, maBo.value, ghiDe.value, chon.value.map(t => `${THU_MUC}${maBo.value}/${t}`))
  thongBao(r.daCo ? `${moTa(r.viec)} đang chờ / đang chạy rồi` : `Đã xếp ${moTa(r.viec)} cho máy thợ`, r.daCo ? 'info' : 'success')
  ghiDe.value = false
  lanNap.value++
})
function sauViec() {
  thongBao('Máy thợ đã đọc xong bản đồ', 'success')
  void nap()
  emit('doi')
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <section class="gtdd-qt-the">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h2 class="font-semibold">Các bộ bản đồ trên máy chủ trung tâm</h2>
        <UButton label="Đọc lại" :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" size="xs" :loading="dangTai" @click="nap()" />
      </div>
      <HopThongBao v-if="loi" muc="error" :cau="loi" />
      <BangDuLieu v-else :cot="COT_BO" :dong="dsBo" khoa-dong="ma" :nhan-dong="b => b.ten" :dang-tai="dangTai" :co-trang="0" khong-tim
                  :lop-dong="b => (b.ma === maBo ? 'bg-elevated' : '')" :on-bam="b => { maBo = b.ma }"
                  trong="Máy chủ chưa có bộ bản đồ nào của địa bàn này — đưa danh sách bộ lên từ máy quản trị." />
    </section>

    <section v-if="boDang" class="gtdd-qt-the">
      <h2 class="font-semibold">File .dgn của bộ "{{ boDang.ten }}" trên máy chủ</h2>
      <p class="text-sm text-muted">
        MicroStation đọc ở máy thợ (máy Windows quản trị đang chạy máy thợ); tờ đọc xong hiện ở trang Bản đồ cho mọi người.
      </p>
      <div class="flex flex-wrap items-center gap-2">
        <input ref="oDgn" type="file" multiple accept=".dgn" class="hidden" aria-label="Chọn file .dgn" @change="duaLen.chay($event)">
        <UButton label="Đưa file .dgn lên" :icon="bieuTuong('upload')" color="neutral" variant="outline" :loading="duaLen.dang.value"
                 @click="oDgn?.click()" />
        <span v-if="tien" class="text-sm text-muted">{{ cauTienDo(tien) }}</span>
      </div>
      <BangDuLieu v-model:chon="chon" :cot="COT_FILE" :dong="fileBo" khoa-dong="ten" :nhan-dong="f => f.ten" :cao="420" :dang-tai="dangTai"
                  trong="Bộ này chưa có file .dgn nào trên máy chủ — bấm Đưa file .dgn lên." />
      <div class="flex flex-wrap items-center gap-3">
        <UButton :label="chon.length ? `Đọc ${chon.length} file đã chọn ở máy thợ` : 'Đọc ở máy thợ'" :icon="bieuTuong('chay')" color="primary"
                 :disabled="!fileBo.length" :loading="xep.dang.value" @click="xep.chay()" />
        <UCheckbox v-model="ghiDe" label="Đọc lại cả tờ đã đọc" />
      </div>
      <ViecMayTho :dia-ban-id="diaBanId" :loai="['doc_ban_do']" :lan-nap="lanNap" tieu-de="Việc đọc bản đồ" @xong="sauViec" />
    </section>
  </div>
</template>
