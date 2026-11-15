<script setup lang="ts">
// Trang Đổi tên theo mã GCN, Nơi làm = Máy chủ trung tâm: thư mục PDF quét nằm ở MÁY THỢ (khai lúc bật máy thợ), app ở máy khác chọn máy
// thợ + thư mục, xếp việc Đọc mã; đọc xong thì bảng kế hoạch (mã máy đọc, ảnh cắt dòng mã) hiện ở đây — sửa mã / tick dòng rồi xếp việc
// Đổi tên (máy thợ lập lại kế hoạch với các ô đã sửa rồi đổi). Ô đã sửa (`sua`, components/doi_ten/sua.ts) bỏ mỗi khi kế hoạch đổi.
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import OTruong from '../chung/OTruong.vue'
import { ganSua, type SuaDong } from '../doi_ten/sua'
import { anhViec, chuanMa, dsMayDoiTen, dsViec, moTa, TEN_TINH_TRANG, tenTheoMa, viecDocGanNhat, xepDocMa, xepDoiTen, type ChonDoiTen,
  type DongKeHoach, type MayThoDoiTen, type ViecTho } from './may-tho'
import ViecMayTho from './ViecMayTho.vue'

const props = defineProps<{ diaBanId: number }>()

const may = ref<MayThoDoiTen[]>([])
const dangTai = ref(true)
const loi = ref('')
const chonMay = ref<number | null>(null)
const chonGoc = ref('')
const chonCon = ref('')
const llm = ref(false)
const gcn = ref(false)
const lanNap = ref(0)
const viecDoc = ref<ViecTho | null>(null)
const ketQuaDoi = ref<ViecTho | null>(null)
const sua = reactive<Record<string, SuaDong>>({})

const CA_THU_MUC = '(Cả thư mục)'
const mayHien = computed(() => may.value.find(m => m.id === chonMay.value) ?? null)
const gocHien = computed(() => mayHien.value?.thu_muc.find(t => t.goc === chonGoc.value) ?? null)
const luaChonMay = computed(() => may.value.map(m => ({ label: m.ten, value: m.id })))
const luaChonGoc = computed(() => (mayHien.value?.thu_muc ?? []).map(t => ({ label: `${t.goc} (${t.so_pdf} PDF)`, value: t.goc })))
const luaChonCon = computed(() => [{ label: `${CA_THU_MUC} — ${gocHien.value?.so_pdf ?? 0} PDF`, value: CA_THU_MUC },
  ...(gocHien.value?.con ?? []).map(c => ({ label: `${c.ten} (${c.so_pdf} PDF)`, value: c.ten }))])
const chon = computed<ChonDoiTen | null>(() => (chonMay.value != null && chonGoc.value
  ? { may_tho: chonMay.value, goc: chonGoc.value, thu_muc: chonCon.value === CA_THU_MUC ? '' : chonCon.value } : null))

async function napMay() {
  dangTai.value = true
  try {
    may.value = await dsMayDoiTen()
    if (!may.value.some(m => m.id === chonMay.value)) chonMay.value = may.value[0]?.id ?? null
    loi.value = ''
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách máy thợ.'
  } finally {
    dangTai.value = false
  }
}
void napMay()
watch(mayHien, m => { if (!m?.thu_muc.some(t => t.goc === chonGoc.value)) chonGoc.value = m?.thu_muc[0]?.goc ?? '' })
watch(gocHien, () => { if (!gocHien.value?.con.some(c => c.ten === chonCon.value)) chonCon.value = CA_THU_MUC }, { immediate: true })

// ---------------------------------------------------------------- kế hoạch = kết quả việc Đọc mã gần nhất của thư mục đang chọn
async function napKeHoach() {
  const c = chon.value
  if (!c) {
    viecDoc.value = null
    return
  }
  const ds = await dsViec(props.diaBanId, ['doi_ten_doc'])
  const v = viecDocGanNhat(ds, c)
  if (JSON.stringify(chon.value) !== JSON.stringify(c)) return
  if (v?.id !== viecDoc.value?.id) for (const k of Object.keys(sua)) delete sua[k]
  viecDoc.value = v
}
watch(chon, () => { ketQuaDoi.value = null; void napKeHoach().catch(() => {}) }, { immediate: true })

const keHoach = computed<DongKeHoach[]>(() => (viecDoc.value?.ket_qua?.ke_hoach as DongKeHoach[] | undefined) ?? [])
const maHien = (d: DongKeHoach) => sua[d.khoa]?.ma ?? d.ma_may
const daGo = (d: DongKeHoach) => sua[d.khoa]?.ma !== undefined && sua[d.khoa]!.ma!.replace(/\s/g, '').toUpperCase() !== d.ma_may.replace(/\s/g, '')
function doiHien(d: DongKeHoach): boolean {
  const s = sua[d.khoa]
  if (s?.doi !== undefined) return s.doi
  return daGo(d) ? true : d.doi
}
const doiDuoc = (d: DongKeHoach) => d.tinh_trang !== 'da_tach' && !!chuanMa(maHien(d)) && (d.tach || tenTheoMa(chuanMa(maHien(d)), gcn.value) !== d.ten)
const tenMoi = (d: DongKeHoach) => { const m = chuanMa(maHien(d)); return m ? tenTheoMa(m, gcn.value) : '' }
const tinhTrang = (d: DongKeHoach) => (daGo(d) ? (chuanMa(maHien(d)) ? 'Sửa tay' : 'Mã gõ sai dạng') : TEN_TINH_TRANG[d.tinh_trang] ?? d.tinh_trang)
const dongDoi = computed(() => keHoach.value.filter(d => doiDuoc(d) && doiHien(d)).map(d => d.khoa))
function doiChon(moi: string[]) {
  const bat = new Set(moi)
  for (const d of keHoach.value) if (doiDuoc(d) && doiHien(d) !== bat.has(d.khoa)) ganSua(sua, d.khoa, { doi: bat.has(d.khoa) })
}

// ảnh cắt dòng mã: tải bằng fetch (cần header phiên) rồi dựng URL blob; bỏ khi đổi kế hoạch / rời trang
const anh = reactive<Record<string, string>>({})
function boAnh() {
  for (const k of Object.keys(anh)) {
    URL.revokeObjectURL(anh[k]!)
    delete anh[k]
  }
}
watch(viecDoc, async v => {
  boAnh()
  if (!v) return
  const can = [...new Set(keHoach.value.map(d => d.anh).filter(Boolean))]
  const lam = async () => {
    for (let sha = can.shift(); sha; sha = can.shift()) {
      if (viecDoc.value?.id !== v.id) return
      try {
        anh[sha] = URL.createObjectURL(await anhViec(v.id, sha))
      } catch { /* ảnh thiếu: ô trống */ }
    }
  }
  await Promise.all([lam(), lam(), lam(), lam()])
})
onBeforeUnmount(boAnh)
const anhPhong = ref('')

// ---------------------------------------------------------------- xếp việc
const docMa = useHanhDong(async () => {
  const r = await xepDocMa(props.diaBanId, chon.value!, { llm: llm.value, gcn: gcn.value })
  thongBao(r.daCo ? 'Thư mục này đang có việc chờ / đang chạy — theo dõi ở bảng dưới' : `Đã xếp ${moTa(r.viec)} cho máy thợ`, r.daCo ? 'info' : 'success')
  lanNap.value++
})
const doiTen = useHanhDong(async () => {
  const r = await xepDoiTen(props.diaBanId, chon.value!, gcn.value, { ...sua })
  thongBao(r.daCo ? 'Thư mục này đang có việc chờ / đang chạy — theo dõi ở bảng dưới' : `Đã xếp ${moTa(r.viec)} cho máy thợ`, r.daCo ? 'info' : 'success')
  lanNap.value++
})
function sauViec(v: ViecTho) {
  if (v.loai === 'doi_ten_doi') {
    ketQuaDoi.value = v
    thongBao('Máy thợ đã đổi tên xong — bấm Đọc mã để xem lại thư mục', 'success')
  }
  void napKeHoach()
}
const ketQuaDong = computed(() => ((ketQuaDoi.value?.ket_qua?.ket_qua as unknown[][] | undefined) ?? []).map(k => ({
  ten: String(k[0] ?? ''), ten_moi: String(k[1] ?? ''), loi: String(k[2] ?? '') })))
const soDoiXong = computed(() => ketQuaDong.value.filter(k => !k.loi).length)

const COT: Cot<DongKeHoach>[] = [
  { khoa: 'ten', nhan: 'Tên hiện tại' },
  { khoa: 'anh', nhan: 'Ảnh mã', khongSap: true },
  { khoa: 'ma_may', nhan: 'Mã GCN', goiY: 'Sửa được: gõ mã đúng (ví dụ CI 540241). Sửa mã là đồng ý đổi tên theo mã vừa sửa.' },
  { khoa: 'ten_moi', nhan: 'Tên mới', giaTri: tenMoi },
  { khoa: 'tinh_trang', nhan: 'Tình trạng', loc: 'chon', giaTri: tinhTrang },
  { khoa: 'ghi_chu', nhan: 'Ghi chú', lop: 'whitespace-normal' },
]
</script>

<template>
  <div class="flex flex-col gap-4">
    <section class="flex flex-col gap-3 rounded-xl border border-[var(--gtdd-vien)] p-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h4 class="text-lg font-semibold">Đổi tên ở máy thợ</h4>
        <UButton label="Đọc lại" :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" size="xs" :loading="dangTai" @click="napMay()" />
      </div>
      <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
      <UAlert v-else-if="!dangTai && !may.length" color="warning" variant="subtle"
              description="Chưa có máy thợ nào có thư mục PDF quét để đổi tên — báo quản trị viên bật máy thợ kèm thư mục đó." />
      <template v-else-if="may.length">
        <div class="flex flex-wrap items-end gap-3">
          <OTruong nhan="Máy thợ" class="w-56"><USelect :model-value="chonMay ?? undefined" :items="luaChonMay" class="w-full" @update:model-value="(v: number) => { chonMay = v }" /></OTruong>
          <OTruong nhan="Thư mục" class="w-80"><USelect v-model="chonGoc" :items="luaChonGoc" class="w-full" /></OTruong>
          <OTruong nhan="Thư mục con" class="w-72"><USelect v-model="chonCon" :items="luaChonCon" class="w-full" /></OTruong>
        </div>
        <div class="flex flex-wrap items-center gap-4">
          <UCheckbox v-model="gcn" label="Nối -GCN vào tên mới" />
          <UCheckbox v-model="llm" label="Hỏi thêm LLM khi máy đọc không chắc" />
          <UButton label="Đọc mã" :icon="bieuTuong('document_scanner')" color="primary" :disabled="!chon" :loading="docMa.dang.value" @click="docMa.chay()" />
        </div>
      </template>
    </section>

    <ViecMayTho v-if="may.length" :dia-ban-id="diaBanId" :loai="['doi_ten_doc', 'doi_ten_doi']" :lan-nap="lanNap" @xong="sauViec" />

    <UAlert v-if="ketQuaDoi" color="success" variant="subtle"
            :description="`Lần đổi vừa xong: ${soDoiXong} / ${ketQuaDong.length} file.${ketQuaDoi.ket_qua?.canh_bao ? ' ' + String(ketQuaDoi.ket_qua.canh_bao) : ''}`" />

    <section v-if="viecDoc" class="flex flex-col gap-2">
      <p class="text-sm font-medium">Kế hoạch đổi tên — {{ keHoach.length }} dòng (lần đọc mã gần nhất của thư mục này)</p>
      <BangDuLieu :cot="COT" :dong="keHoach" khoa-dong="khoa" :chon="dongDoi" :chon-duoc="doiDuoc" :cao="620" :nhan-dong="d => d.ten"
                  nhan-chon="Đổi" goi-y-chon="Tick dòng cần đổi tên" @update:chon="doiChon">
        <template #o-ten="{ dong }">{{ dong.ten }}<span v-if="dong.tach" class="text-[var(--gtdd-chu-phu)]"> · trang {{ dong.trang }}</span></template>
        <template #o-anh="{ dong }">
          <UButton v-if="dong.anh && anh[dong.anh]" color="neutral" variant="ghost" size="xs" class="p-0" :aria-label="`Phóng to ảnh mã ${dong.ten}`"
                   @click="anhPhong = anh[dong.anh]!">
            <img :src="anh[dong.anh]" alt="Ảnh mã" class="h-8 max-w-48 object-contain">
          </UButton>
        </template>
        <template #o-ma_may="{ dong }">
          <UInput :model-value="maHien(dong)" size="sm" class="w-36" :aria-label="`Mã GCN ${dong.ten}`" :disabled="dong.tinh_trang === 'da_tach'"
                  @update:model-value="(v: string) => ganSua(sua, dong.khoa, { ma: String(v ?? '') })" />
        </template>
      </BangDuLieu>
      <div>
        <UButton :label="`Đổi tên ${dongDoi.length} file ở máy thợ`" :icon="bieuTuong('drive_file_rename_outline')" color="primary" size="lg"
                 :disabled="!dongDoi.length" :loading="doiTen.dang.value" @click="doiTen.chay()" />
      </div>
    </section>
    <UModal :open="!!anhPhong" title="Ảnh mã" @update:open="(v: boolean) => { if (!v) anhPhong = '' }">
      <template #body><img v-if="anhPhong" :src="anhPhong" alt="Ảnh mã phóng to" class="mx-auto max-h-[70vh]"></template>
    </UModal>
  </div>
</template>
