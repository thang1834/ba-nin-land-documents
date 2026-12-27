<script setup lang="ts">
// Khung log (thay iframe logview.render — 03 mục 3.11, D.49): tô màu theo logview.classify của máy chủ (trường `lop`), ẩn dòng nhiễu,
// gom theo hồ sơ Bước 4 và danh sách ↳ dưới ⚠ (nhom-log.ts), lọc "Chỉ cảnh báo & lỗi", bám đuôi khi đang ở cách đáy < 40 px, giữ vị trí
// cuộn và khối đang mở qua mỗi lần có dòng mới. Chữ log chỉ là văn bản (không v-html). ⬇ Tải log (.txt): đọc lúc bấm (UTF-8 có BOM).
// `taiVe`: hàm lưu log (nhật ký của việc chạy trên máy chủ trung tâm / máy thợ) — không có thì không có nút Tải log.
import { computed, nextTick, reactive, ref, watch } from 'vue'
import type { DongLog } from '../../api/viec'
import { useHanhDong } from '../../api/hanh-dong'
import { nhomLog } from './nhom-log'
import { chu } from '../../ngon-ngu'

// Cao khung log mặc định đợt 70 (#1049): prop số trực tiếp nên là hằng số JS đúng giá trị cũ.
const CAO_LOG_MAC_DINH = 360
const props = withDefaults(defineProps<{ dong: DongLog[]; cao?: number; choTai?: boolean; trong?: string; gom?: boolean; taiVe?: () => unknown }>(),
  { cao: CAO_LOG_MAC_DINH, choTai: true, trong: undefined, gom: true })

const khung = ref<HTMLElement | null>(null)
const chiLoi = ref(false)
const mo = reactive(new Set<string>())
const muc = computed(() => nhomLog(props.dong, chiLoi.value, props.gom))
const tai = useHanhDong(async () => { await props.taiVe?.() })

// 28/11/2026: khối gập là UCollapsible (thay <details>): khối đóng không vẽ dòng con — nhẹ với log dài; nút mở là UButton (▸ / ▾ ở CSS)
const MO = 'gtdd-log__mo block w-full cursor-pointer rounded-none p-0 text-left font-normal text-[length:inherit] leading-[inherit] text-inherit hover:text-inherit active:text-inherit whitespace-pre-wrap'
function doiMo(khoa: string, dangMo: boolean) {
  if (dangMo) mo.add(khoa)
  else mo.delete(khoa)
}

watch(() => props.dong.length, async () => {
  const k = khung.value
  const cuoi = !k || k.scrollHeight - k.scrollTop - k.clientHeight < 40
  await nextTick()
  if (cuoi && khung.value) khung.value.scrollTop = khung.value.scrollHeight
})
</script>

<template>
  <div class="flex flex-col gap-2">
    <div class="flex flex-wrap items-center gap-3">
      <UCheckbox v-model="chiLoi" :label="chu('chung.log_chi_loi')" />
      <UButton v-if="choTai && taiVe" :label="chu('chung.log_tai')" color="neutral" variant="ghost" size="sm" :loading="tai.dang.value" @click="tai.chay()" />
    </div>
    <div ref="khung" class="gtdd-log" :style="{ maxHeight: `${cao}px` }">
      <template v-if="muc.length">
        <template v-for="m in muc" :key="m.loai === 'dong' ? m.d.so : m.khoa">
          <div v-if="m.loai === 'dong'" :class="m.d.lop">{{ m.d.chu || ' ' }}</div>
          <UCollapsible v-else-if="m.loai === 'ho_so'" :open="mo.has(m.khoa)" @update:open="(v: boolean) => doiMo(m.khoa, v)">
            <UButton color="neutral" variant="link" :class="MO">
              <template v-if="m.g.xong"><span :class="m.g.xong.lop">{{ m.g.xong.chu.trim() }}</span></template>
              <template v-else>
                <span class="run">{{ m.g.tong !== null ? chu('chung.log_dang_doc', { ma: m.g.ma, da: m.g.trang + m.g.loi, tong: m.g.tong }) : chu('chung.log_dang_doc_chua_tong', { ma: m.g.ma, da: m.g.trang + m.g.loi }) }}</span>
                <span v-if="m.g.loi" class="err">{{ chu('chung.log_trang_loi', { so: m.g.loi }) }}</span>
              </template>
              <span v-if="m.g.err" class="err"> ({{ m.g.errTail }})</span>
            </UButton>
            <template #content>
              <span v-for="d in m.g.dong" :key="d.so" class="page" :class="{ err: d.nhom === 'err' || d.nhom === 'page_loi' }">{{ d.chu.trim() }}</span>
            </template>
          </UCollapsible>
          <UCollapsible v-else :open="mo.has(m.khoa)" @update:open="(v: boolean) => doiMo(m.khoa, v)">
            <UButton color="neutral" variant="link" :class="MO"><span :class="m.dau.lop">{{ m.dau.chu.trim() }}</span> <span class="dim">{{ chu('chung.log_muc', { so: m.con.length }) }}</span></UButton>
            <template #content>
              <span v-for="d in m.con" :key="d.so" class="page">{{ d.chu.trim() }}</span>
            </template>
          </UCollapsible>
        </template>
      </template>
      <div v-else class="dim">{{ trong ?? chu('chung.log_trong') }}</div>
    </div>
  </div>
</template>

<style scoped>
.gtdd-log__mo::before { content: '▸ '; color: var(--gtdd-log-mo); }
.gtdd-log__mo[data-state="open"]::before { content: '▾ '; }
.page { display: block; padding-left: var(--gtdd-khoang-22); color: var(--gtdd-log-chay); }
.page.err { color: var(--gtdd-log-loi); }
</style>
