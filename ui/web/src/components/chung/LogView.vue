<script setup lang="ts">
// Khung log (thay iframe logview.render — 03 mục 3.11, D.49): tô màu theo logview.classify của máy chủ (trường `lop`), ẩn dòng nhiễu,
// gom theo hồ sơ Bước 4 và danh sách ↳ dưới ⚠ (nhom-log.ts), lọc "Chỉ cảnh báo & lỗi", bám đuôi khi đang ở cách đáy < 40 px, giữ vị trí
// cuộn và khối đang mở qua mỗi lần có dòng mới. Chữ log chỉ là văn bản (không v-html). ⬇ Tải log (.txt): đọc lúc bấm (UTF-8 có BOM).
// `taiVe` (bản web — nhật ký của việc chạy trên máy chủ trung tâm / máy thợ): hàm lưu log thay cho tải /api/viec/log/tai của máy chủ 8501.
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { api } from '../../api/client'
import type { DongLog } from '../../api/viec'
import { useHanhDong } from '../../api/hanh-dong'
import { nhomLog } from './nhom-log'

const props = withDefaults(defineProps<{ dong: DongLog[]; cao?: number; choTai?: boolean; trong?: string; gom?: boolean; taiVe?: () => unknown }>(),
  { cao: 360, choTai: true, trong: '(chưa có log)', gom: true })

const khung = ref<HTMLElement | null>(null)
const chiLoi = ref(false)
const mo = reactive(new Set<string>())
const muc = computed(() => nhomLog(props.dong, chiLoi.value, props.gom))
const tai = useHanhDong(async () => { await (props.taiVe ? props.taiVe() : api.taiFile('/api/viec/log/tai', 'log.txt')) })

function doiMo(khoa: string, e: Event) {
  if ((e.target as HTMLDetailsElement).open) mo.add(khoa)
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
      <UCheckbox v-model="chiLoi" label="Chỉ cảnh báo & lỗi" />
      <UButton v-if="choTai" label="⬇ Tải log (.txt)" color="neutral" variant="ghost" size="sm" :loading="tai.dang.value" @click="tai.chay()" />
    </div>
    <div ref="khung" class="gtdd-log" :style="{ maxHeight: `${cao}px` }">
      <template v-if="muc.length">
        <template v-for="m in muc" :key="m.loai === 'dong' ? m.d.so : m.khoa">
          <div v-if="m.loai === 'dong'" :class="m.d.lop">{{ m.d.chu || ' ' }}</div>
          <details v-else-if="m.loai === 'ho_so'" :open="mo.has(m.khoa)" @toggle="doiMo(m.khoa, $event)">
            <summary>
              <template v-if="m.g.xong"><span :class="m.g.xong.lop">{{ m.g.xong.chu.trim() }}</span></template>
              <template v-else>
                <span class="run">• {{ m.g.ma }}: đang đọc… {{ m.g.trang + m.g.loi }}{{ m.g.tong !== null ? `/${m.g.tong}` : '' }} trang</span>
                <span v-if="m.g.loi" class="err">, {{ m.g.loi }} trang lỗi</span>
              </template>
              <span v-if="m.g.err" class="err"> ({{ m.g.errTail }})</span>
            </summary>
            <span v-for="d in m.g.dong" :key="d.so" class="page" :class="{ err: d.nhom === 'err' || d.nhom === 'page_loi' }">{{ d.chu.trim() }}</span>
          </details>
          <details v-else :open="mo.has(m.khoa)" @toggle="doiMo(m.khoa, $event)">
            <summary><span :class="m.dau.lop">{{ m.dau.chu.trim() }}</span> <span class="dim">({{ m.con.length }} mục — bấm ▸ để xem)</span></summary>
            <span v-for="d in m.con" :key="d.so" class="page">{{ d.chu.trim() }}</span>
          </details>
        </template>
      </template>
      <div v-else class="dim">{{ trong }}</div>
    </div>
  </div>
</template>
