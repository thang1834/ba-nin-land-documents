<script setup lang="ts">
// Trang Quản trị của BẢN ĐÓNG GÓI — chỉ các mục máy chủ trung tâm (api/quan-tri-trung-tam.ts: vì sao, khi nào hiện). Bản mã nguồn dùng
// nhóm Máy chủ trung tâm trong trang Quản trị đầy đủ (pages/quan_tri.vue), cùng các thành phần components/quan_tri_trung_tam/.
// Mục là đường con /quan_tri_trung_tam/<mục> như trang Quản trị (F5 vẫn ở đúng mục); mục đã mở giữ nguyên khi sang mục khác.
import { computed, reactive, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { bieuTuong } from '../bieu-tuong'
import MucMayChu from '../components/quan_tri_trung_tam/MucMayChu.vue'
import MucNguoiDung from '../components/quan_tri_trung_tam/MucNguoiDung.vue'
import MucNhatKy from '../components/quan_tri_trung_tam/MucNhatKy.vue'
import MucThietBi from '../components/quan_tri_trung_tam/MucThietBi.vue'

definePage({ path: '/quan_tri_trung_tam/:muc?' })

const MUC = [
  { label: 'Người dùng', value: 'nguoi_dung', icon: bieuTuong('admin_panel_settings') },
  { label: 'Thiết bị', value: 'thiet_bi', icon: bieuTuong('smartphone') },
  { label: 'Nhật ký', value: 'nhat_ky', icon: bieuTuong('schedule') },
  { label: 'Địa chỉ máy chủ', value: 'may_chu', icon: bieuTuong('settings') },
]
const route = useRoute()
const router = useRouter()
const muc = computed(() => {
  const p = (route.params as { muc?: string }).muc
  return MUC.some(m => m.value === p) ? p! : 'nguoi_dung'
})
const daMo = reactive(new Set<string>())
watch(muc, m => { daMo.add(m) }, { immediate: true })
const doi = (v: string | number) => router.replace(`/quan_tri_trung_tam/${v}`)
</script>

<template>
  <div class="flex flex-col gap-4">
    <UTabs :items="MUC" :model-value="muc" :content="false" variant="link" @update:model-value="doi" />
    <MucNguoiDung v-if="daMo.has('nguoi_dung')" v-show="muc === 'nguoi_dung'" />
    <MucThietBi v-if="daMo.has('thiet_bi')" v-show="muc === 'thiet_bi'" />
    <MucNhatKy v-if="daMo.has('nhat_ky')" v-show="muc === 'nhat_ky'" />
    <MucMayChu v-if="daMo.has('may_chu')" v-show="muc === 'may_chu'" />
  </div>
</template>

<!-- Hai lớp dùng chung của các mục quản trị: ở bản mã nguồn có sẵn trong <style> của pages/quan_tri.vue, nhưng bản đóng gói thay chunk
     (cả .css) của trang đó bằng vỏ rỗng — nên trang này tự mang. -->
<style>
.gtdd-qt-the { display: flex; flex-direction: column; gap: 12px; }
.gtdd-qt-chua { color: var(--gtdd-chu-phu); font-weight: 400; }
</style>
