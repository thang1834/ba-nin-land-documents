<script setup lang="ts">
// Thanh bên (01 mục 3): LUÔN thu gọn mỗi lần tải trang (người dùng chốt 04/11/2026) — dải 60 px: nút » + cột biểu tượng trang, rê chuột
// hiện tên trang; mở: danh sách trang theo nhóm do máy chủ trả, khối "Địa bàn làm việc" (Tỉnh / thành phố, Phường / xã, Thôn / TDP),
// trạng thái việc, dòng phiên bản. Chuyển trang trong ứng dụng KHÔNG thu lại thanh bên đang mở. Đang chạy việc → khóa ô địa bàn / thôn
// (máy chủ cũng từ chối 423). Bản nền móng chỉ có ô chọn tối thiểu; nút Thêm, bánh răng Mã xã / Đã làm, nút Danh sách thôn, khối Kho
// Drive: phiên C1.
import { computed, ref, watch } from 'vue'
import { api } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { datNguCanh, trangThai, type NguCanh, type Trang } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'

const CA_XA = '(cả xã)'
const mo = ref(false)
const v = useViec()

interface DiaBan { ma: string; tinh: string; ten_tinh: string; ten_xa: string }
const dsDiaBan = ref<DiaBan[]>([])
const loiDiaBan = ref('')
const chuaChiaSe = ref(false)
const dsThon = ref<string[]>([])

const nc = computed(() => trangThai.nguCanh)
const dangChay = computed(() => !!(v.tt?.dang_chay ?? nc.value?.dang_chay))
const nhom = computed(() => {
  const out: { ten: string; trang: Trang[] }[] = []
  for (const t of trangThai.khoiDong?.trang ?? []) {
    const n = out.find(x => x.ten === t.nhom)
    if (n) n.trang.push(t)
    else out.push({ ten: t.nhom, trang: [t] })
  }
  return out
})
const motTrang = computed(() => (trangThai.khoiDong?.trang.length ?? 0) <= 1)

const dsTinh = computed(() => [...new Map(dsDiaBan.value.map(d => [d.tinh, { label: d.ten_tinh, value: d.tinh }])).values()])
const tinh = computed(() => nc.value?.dia_ban?.split('/')[0] ?? dsDiaBan.value[0]?.tinh ?? '')
const dsXa = computed(() => dsDiaBan.value.filter(d => d.tinh === tinh.value).map(d => ({ label: d.ten_xa, value: d.ma })))
const luaChonThon = computed(() => [{ label: CA_XA, value: '' }, ...dsThon.value.map(t => ({ label: t, value: t }))])

async function napDanhSach() {
  if (!nc.value?.co_o_dia_ban) return
  const d = await api.get<{ ds: DiaBan[]; loi: string; chua_chia_se: boolean }>('/api/dia-ban/danh-sach')
  dsDiaBan.value = d.ds
  loiDiaBan.value = d.loi
  chuaChiaSe.value = d.chua_chia_se
  if (nc.value?.dia_ban && nc.value.co_o_thon) {
    dsThon.value = (await api.get<{ lua_chon: string[] }>('/api/thon/danh-sach')).lua_chon
  } else {
    dsThon.value = []
  }
}
watch(() => [trangThai.lanDoiNguCanh, nc.value?.dia_ban], () => { void napDanhSach().catch(() => {}) }, { immediate: true })

const doiDiaBan = useHanhDong(async (ma: string) => {
  if (!ma || ma === nc.value?.dia_ban) return
  datNguCanh(await api.put<NguCanh>('/api/dia-ban/dang-chon', { dia_ban: ma }))
  trangThai.canhBaoDoi = ''
})
const doiThon = useHanhDong(async (tdp: string) => {
  if (tdp === (nc.value?.tdp ?? '')) return
  datNguCanh(await api.put<NguCanh>('/api/thon/dang-chon', { tdp }))
  trangThai.canhBaoDoi = ''
})

function chonTinh(t: string) {
  const dau = dsDiaBan.value.find(d => d.tinh === t)               // đổi tỉnh → xã đầu tiên của tỉnh đó, đổi ngay (01 mục 3.3)
  if (dau) void doiDiaBan.chay(dau.ma)
}

const dongViec = computed(() => {
  const t = v.tt
  if (!t || !t.nhan) return null
  if (t.dang_chay) return { muc: 'chay', cau: `Đang chạy: ${t.nhan} (${t.da_chay})` }
  if (t.ket_qua) return { muc: 'xong', cau: `Việc gần nhất: ${t.nhan} — ${t.ket_qua === 'xong' ? 'xong' : 'dừng / có lỗi'}` }
  return null
})
</script>

<template>
  <aside class="gtdd-tb" :class="{ 'gtdd-tb--mo': mo }">
    <UButton v-if="!mo" class="gtdd-tb__mo" :icon="bieuTuong('mo_thanh_ben')" color="neutral" variant="ghost" aria-label="Mở thanh bên"
             @click="mo = true" />
    <UButton v-else class="gtdd-tb__thu" :icon="bieuTuong('thu_thanh_ben')" color="neutral" variant="ghost" aria-label="Thu gọn thanh bên"
             @click="mo = false" />

    <nav v-if="!mo" class="gtdd-tb__dai">
      <template v-if="!motTrang">
        <UTooltip v-for="t in trangThai.khoiDong?.trang ?? []" :key="t.ma" :text="t.tieu_de" :content="{ side: 'right' }">
          <RouterLink :to="t.duong_dan" class="gtdd-tb__bieu-tuong" :aria-label="t.tieu_de" active-class="" exact-active-class="dang-mo">
            <UIcon :name="bieuTuong(t.bieu_tuong)" class="size-5" />
          </RouterLink>
        </UTooltip>
      </template>
    </nav>

    <div v-else class="gtdd-tb__noi-dung">
      <nav v-if="!motTrang">
        <div v-for="n in nhom" :key="n.ten">
          <div class="gtdd-tb__nhom">{{ n.ten }}</div>
          <RouterLink v-for="t in n.trang" :key="t.ma" :to="t.duong_dan" class="gtdd-tb__muc" exact-active-class="dang-mo">
            <UIcon :name="bieuTuong(t.bieu_tuong)" class="size-[18px]" />
            <span>{{ t.tieu_de }}</span>
          </RouterLink>
        </div>
      </nav>
      <hr v-if="!motTrang" class="my-3 border-[var(--gtdd-thanh-ben-vien)]">

      <section v-if="nc?.co_o_dia_ban" class="flex flex-col gap-3">
        <div class="gtdd-tb__khoi"><UIcon :name="bieuTuong('location_on')" class="size-4" /> Địa bàn làm việc</div>
        <template v-if="dsDiaBan.length">
          <label class="gtdd-tb__nhan">Tỉnh / thành phố
            <USelect :model-value="tinh" :items="dsTinh" :disabled="dangChay || doiDiaBan.dang.value" class="w-full"
                     @update:model-value="chonTinh(String($event))" />
          </label>
          <label class="gtdd-tb__nhan">Phường / xã
            <USelect :model-value="nc?.dia_ban ?? undefined" :items="dsXa" :disabled="dangChay || doiDiaBan.dang.value" class="w-full"
                     @update:model-value="doiDiaBan.chay(String($event))" />
          </label>
          <label v-if="nc?.dia_ban && nc.co_o_thon" class="gtdd-tb__nhan">Thôn / TDP
            <USelect :model-value="nc.tdp" :items="luaChonThon" :disabled="dangChay || doiThon.dang.value" class="w-full"
                     @update:model-value="doiThon.chay(String($event ?? ''))" />
          </label>
          <UAlert v-if="loiDiaBan" color="warning" variant="subtle"
                  :description="`Không đọc được danh sách địa bàn trên kho: ${loiDiaBan} — kiểm mạng rồi tải lại trang (F5); hết hạn đăng nhập thì bấm &quot;Đăng nhập lại&quot;.`" />
          <UAlert v-else-if="chuaChiaSe" color="warning" variant="subtle"
                  :description="`Gmail này chưa được chia sẻ địa bàn ${nc?.dia_ban} trên kho — chọn địa bàn khác, hoặc nhờ quản trị cấp quyền.`" />
        </template>
        <p v-else-if="loiDiaBan" class="text-sm text-red-700">Không đọc được danh sách địa bàn trên kho: {{ loiDiaBan }}</p>
        <p v-else class="text-sm">{{ trangThai.khoiDong?.che_do_kho === 'drive'
          ? 'Chưa có địa bàn nào được chia sẻ cho Gmail này trên kho — bấm Thêm địa bàn để gửi yêu cầu cho quản trị, hoặc nhờ quản trị cấp quyền.'
          : 'Chưa có địa bàn nào — tạo địa bàn đầu tiên.' }}</p>
      </section>

      <div v-if="dongViec" class="mt-4 text-sm" :class="dongViec.muc === 'chay' ? 'gtdd-tb__chay' : 'text-[var(--gtdd-chu-phu)]'">
        {{ dongViec.cau }}
      </div>
      <div v-if="trangThai.khoiDong?.phien_ban" class="mt-4 text-xs text-[var(--gtdd-chu-phu)]">
        GTDD · phiên bản {{ trangThai.khoiDong.phien_ban }}
      </div>
    </div>
  </aside>
</template>

<style scoped>
.gtdd-tb { position: fixed; inset: 0 auto 0 0; width: var(--gtdd-dai-thu-gon); background: var(--gtdd-thanh-ben);
  border-right: 1px solid var(--gtdd-thanh-ben-vien); z-index: 20; overflow: hidden auto; }
.gtdd-tb--mo { width: var(--gtdd-thanh-ben-rong); }
.gtdd-tb__mo { position: absolute; top: 16px; left: 14px; }
.gtdd-tb__thu { position: absolute; top: 10px; right: 10px; }
.gtdd-tb__dai { display: flex; flex-direction: column; align-items: center; gap: 2px; padding-top: 60px; }
.gtdd-tb__bieu-tuong { display: flex; align-items: center; justify-content: center; width: 40px; height: 36px; border-radius: 8px;
  color: var(--gtdd-bieu-tuong); }
.gtdd-tb__bieu-tuong:hover { background: var(--gtdd-muc-re); color: var(--gtdd-chu); }
.gtdd-tb__bieu-tuong.dang-mo { background: var(--gtdd-muc-mo); color: var(--gtdd-chu); }
.gtdd-tb__noi-dung { padding: 12px 12px 24px; padding-top: 52px; }
.gtdd-tb__nhom { color: var(--gtdd-chu-phu); font-size: 12px; font-weight: 500; padding: 14px 10px 4px; }
.gtdd-tb__muc { display: flex; align-items: center; gap: 10px; padding: 6px 10px; margin-top: 1px; border-radius: 8px; font-size: 14px;
  color: var(--gtdd-chu); }
.gtdd-tb__muc :deep(svg), .gtdd-tb__muc span:first-child { color: var(--gtdd-bieu-tuong); }
.gtdd-tb__muc:hover { background: var(--gtdd-muc-re); }
.gtdd-tb__muc.dang-mo { background: var(--gtdd-muc-mo); font-weight: 500; }
.gtdd-tb__khoi { display: flex; align-items: center; gap: 6px; font-size: 13px; font-weight: 600; }
.gtdd-tb__nhan { display: flex; flex-direction: column; gap: 4px; font-size: 12px; font-weight: 500; color: var(--gtdd-chu-phu); }
.gtdd-tb__chay { background: #fef9c3; border-radius: 8px; padding: 6px 10px; }
</style>
