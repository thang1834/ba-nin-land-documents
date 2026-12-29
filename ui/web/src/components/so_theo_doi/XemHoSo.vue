<script setup lang="ts">
// Hộp Xem hồ sơ của trang Sổ theo dõi khi làm trên máy chủ trung tâm (17/11/2026) — thay cột Mở hồ sơ của bản trên máy (ở đó mở thư mục
// dot/<phiên>/ho_so/<Mã>/ trong Explorer; trên máy chủ hồ sơ nằm trong kho tệp). Mở hộp: hỏi máy chủ hồ sơ của dòng (file PDF, GCN
// trước GT); nhiều file thì chọn bằng thẻ. PDF tải bằng fetch (tuyến cần header phiên) rồi đặt vào khung bằng URL blob — CSP của bản web
// cho khung `blob:`. Trình duyệt không xem được PDF trong khung thì còn nút Mở ở thẻ mới / Tải về. URL blob trả lại khi đóng hộp.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { bieuTuong } from '../../bieu-tuong'
import { chu, dinhDangSo } from '../../ngon-ngu'
import { DONG_CHO_4, DONG_CHO_6 } from '../../gioi-han'
import KhungCho from '../chung/KhungCho.vue'
import { nhanLoiSo } from './nhan-so'
import { hoSoCuaDong, tepHoSo, type HoSoDong } from './nguon'

/** dongId: id dòng sổ đang xem hồ sơ; null = hộp đóng. */
const props = defineProps<{ dongId: number | null }>()
const emit = defineEmits<{ dong: [] }>()

const mo = computed({ get: () => props.dongId !== null, set: (x: boolean) => { if (!x) emit('dong') } })
const hs = ref<HoSoDong | null>(null)
const loi = ref('')
const chon = ref('')                                     // id file đang xem (chữ — giá trị của thẻ)
const url = ref<Record<string, string>>({})              // id file → URL blob đã tải
const loiTep = ref<Record<string, string>>({})
let lan = 0

function donUrl() {
  for (const u of Object.values(url.value)) URL.revokeObjectURL(u)
  url.value = {}
  loiTep.value = {}
}
// khớp câu gốc tiếng Việt (loiGoc) như trang Sổ theo dõi (#1046 đợt 140); câu lạ giữ câu chung theo mã
const cauLoi = (e: unknown) => (e instanceof LoiApi ? (nhanLoiSo(e.loiGoc) === e.loiGoc ? e.loi : nhanLoiSo(e.loiGoc)) : chu('xhs.loi_doc'))

async function taiTep(dongId: number, tepId: string) {
  if (!tepId || url.value[tepId] || loiTep.value[tepId]) return
  const l = lan
  try {
    const b = await tepHoSo(dongId, Number(tepId))
    if (l === lan) url.value = { ...url.value, [tepId]: URL.createObjectURL(b) }
  } catch (e) {
    if (l === lan) loiTep.value = { ...loiTep.value, [tepId]: cauLoi(e) }
  }
}

watch(() => props.dongId, async id => {
  const l = ++lan
  donUrl()
  hs.value = null
  loi.value = ''
  chon.value = ''
  if (id === null) return
  try {
    const r = await hoSoCuaDong(id)
    if (l !== lan) return
    hs.value = r
    chon.value = r.tep.length ? String(r.tep[0]!.id) : ''
  } catch (e) {
    if (l === lan) loi.value = cauLoi(e)
  }
}, { immediate: true })
watch(chon, c => { if (props.dongId !== null) void taiTep(props.dongId, c) })
onBeforeUnmount(() => { lan++; donUrl() })

const muc = computed(() => (hs.value?.tep ?? []).map(t => ({ label: t.ten, value: String(t.id) })))
const tepHien = computed(() => hs.value?.tep.find(t => String(t.id) === chon.value) ?? null)
const urlHien = computed(() => url.value[chon.value] ?? '')
const cauTep = computed(() => {
  const t = tepHien.value
  return t ? `${t.so_trang ? `${chu('xhs.so_trang', { so: t.so_trang })} · ` : ''}${dinhDangSo(t.co / 1024 / 1024, { maximumFractionDigits: 1 })} MB` : ''
})
function taiVe() {
  if (!urlHien.value || !tepHien.value) return
  const a = document.createElement('a')
  a.href = urlHien.value
  a.download = tepHien.value.ten
  a.click()
}
</script>

<template>
  <UModal v-model:open="mo" :title="hs ? chu('xhs.tieu_de', { ma: hs.ma }) : chu('xhs.tieu_de_mac_dinh')"
          :description="hs ? chu('xhs.phien', { phien: hs.phien }) : chu('xhs.mo_ta_mac_dinh')"
          :ui="{ content: 'max-w-5xl' }">
    <template #body>
      <div class="flex flex-col gap-3">
        <UAlert v-if="loi" color="error" variant="subtle" :icon="bieuTuong('error')" :description="loi" />
        <KhungCho v-else-if="!hs" kieu="chu" :dong="DONG_CHO_4" :cau="chu('xhs.dang_doc')" />
        <UAlert v-else-if="!hs.tep.length" color="warning" variant="subtle" :icon="bieuTuong('warning')"
                :description="chu('xhs.chua_co_pdf')" />
        <template v-else>
          <div class="flex flex-wrap items-center gap-2">
            <UTabs v-if="hs.tep.length > 1" v-model="chon" :items="muc" :content="false" size="sm" variant="link" class="min-w-0 flex-1" />
            <span v-else class="min-w-0 flex-1 truncate text-sm font-medium">{{ tepHien?.ten }}</span>
            <span class="text-xs text-[var(--gtdd-chu-phu)]">{{ cauTep }}</span>
            <UTooltip :text="chu('xhs.mo_the_moi')">
              <UButton :label="chu('xhs.mo_the_moi')" :icon="bieuTuong('open_in_new')" color="neutral" variant="ghost" size="sm" :to="urlHien || undefined"
                       target="_blank" :disabled="!urlHien" />
            </UTooltip>
            <UButton :label="chu('xhs.tai_ve')" :icon="bieuTuong('tai')" color="neutral" variant="ghost" size="sm" :disabled="!urlHien" @click="taiVe" />
          </div>
          <UAlert v-if="loiTep[chon]" color="error" variant="subtle" :icon="bieuTuong('error')" :description="loiTep[chon]" />
          <iframe v-else-if="urlHien" :key="chon" :src="urlHien" :title="tepHien?.ten" class="xhs-khung" />
          <KhungCho v-else kieu="chu" :dong="DONG_CHO_6" :cau="chu('xhs.dang_tai_tep')" />
        </template>
      </div>
    </template>
  </UModal>
</template>

<style scoped>
.xhs-khung { width: var(--gtdd-khoang-100-phan-tram); height: var(--gtdd-khoang-72-vh); border: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-radius: var(--gtdd-bo-goc); background: var(--gtdd-nen); }
</style>
