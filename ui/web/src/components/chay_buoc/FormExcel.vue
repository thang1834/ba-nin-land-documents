<script setup lang="ts">
// Ô tham số trang Chạy bước Excel (03 mục 3.5): Bước 0 và 1 dùng chung ô Excel (chọn ở Bước 0 giữ sang Bước 1); chế độ kho có khung
// "⬆ Tải Excel TDP từ máy này lên kho"; Bước 1 thêm ô Tổ dân phố của phiên (gợi ý theo tên file — đổi file là ô nhận gợi ý mới); Bước 2
// chọn phiên Bước 1 làm đầu vào; Bước 3 chỉ dòng chú thích. Giá trị gửi là TÊN file — máy chủ đối chiếu dau_vao/excel/.
import { computed, ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import type { TepChon } from '../../api/tai-len'
import OTruong from '../chung/OTruong.vue'
import Uploader from '../chung/Uploader.vue'
import type { NguCanhTrang } from './kieu'
import { mucPhien, UI_O_PHIEN } from './nhan-phien'
import { KHAC, NONE, trangThaiLuong } from './trang-thai'

const props = defineProps<{ nc: NguCanhTrang; buoc: number; maPhien: string; lanNap: number }>()
const emit = defineEmits<{ taiLen: []; dangTai: [dang: boolean] }>()

const HELP_CU = 'File Excel khác của cùng tổ dân phố để gộp với File TDP mới (trùng thửa thì lấy dòng của file mới); để trống (— không —) '
  + 'khi tổ chỉ có một file: Bước 1 bỏ bước gộp.'
const HELP_DA_XU_LY = 'Bảng tổng hợp các thửa đã xử lý (sheet mặc định BIEU 01, đối chiếu theo số tờ / số thửa): thửa có trong bảng bị bỏ '
  + 'khỏi kết quả Bước 1; để trống (— không —) thì Bước 1 KHÔNG lọc thửa đã xử lý.'
const HELP_TDP = 'Mỗi TDP một phiên Bước 1. Tên này ghi vào cột TDP của PHAN_LOAI_DAT và dùng làm phạm vi lọc theo thôn chọn ở ô Địa bàn làm việc đầu trang. '
  + 'Gợi ý từ tên file TDP mới ("TDP Bích Động_1.xlsx" → Bích Động).'
const HELP_TAI_LEN = 'Chọn file Excel trên máy này rồi bấm ⬆ Tải lên kho; tên đã có trên kho thì không đè.'
const CHE_DO1 = [
  { value: 'moi', label: 'Phân loại', mo_ta: 'Gộp, lọc, phân loại từ Excel của tổ dân phố.' },
  { value: 'theo_thon', label: 'Tách theo thôn', mo_ta: 'Không đọc lại Excel: tách danh sách phân loại đã có của phiên thành mỗi thôn một file theo tờ bản đồ của thôn.' },
  { value: 'theo_thon_cu', label: 'Tách theo thôn cũ', mo_ta: 'Như Tách theo thôn nhưng mỗi thôn cũ (trước sáp nhập) một file, theo tờ của thôn cũ.' },
] as const
const HELP_CHE_DO = CHE_DO1.map(c => `${c.label}: ${c.mo_ta}`).join(' · ')
const luaChonCheDo = CHE_DO1.map(c => ({ label: c.label, value: c.value }))
const LOC_CHU1 = [
  { value: 'tat_ca', label: 'Tất cả' },
  { value: 'co_chu', label: 'Đã có chủ' },
  { value: 'can_quy_chu', label: 'Cần quy chủ' },
] as const
const HELP_LOC_CHU = 'Tất cả: mọi thửa. Đã có chủ: chỉ thửa đã có tên ở cột Thông tin chủ (kể cả thửa vừa quy chủ). Cần quy chủ: chỉ thửa '
  + 'cột Thông tin chủ còn trống. Hai lựa chọn sau ghi file riêng, tên thêm " - đã có chủ" / " - cần quy chủ", không đè bản đủ.'

const st = trangThaiLuong('excel')
const kho = computed(() => props.nc.che_do === 'drive')
const cheDo = computed({ get: () => st.ts.che_do1, set: (x: string) => { st.ts.che_do1 = x as typeof st.ts.che_do1 } })
const tachThon = computed(() => props.buoc === 1 && st.ts.che_do1 === 'theo_thon')
const tachThonCu = computed(() => props.buoc === 1 && st.ts.che_do1 === 'theo_thon_cu')
const locChu = computed({ get: () => st.ts.loc_chu1, set: (x: string) => { st.ts.loc_chu1 = x as typeof st.ts.loc_chu1 } })
const tep = computed(() => props.nc.tep_excel ?? [])
const tenTep = computed(() => tep.value.map(t => t.ten))
const luaChonTep = computed(() => tep.value.map(t => ({ label: t.ten_hien, value: t.ten })))
const luaChonTepNone = computed(() => [{ label: NONE, value: NONE }, ...luaChonTep.value])

// ô bắt buộc: file đã mất / chưa chọn → file đầu; ô tùy chọn: file đã mất → — không — (03 B.7)
watch(tenTep, ds => {
  if (!st.ts.moi || !ds.includes(st.ts.moi)) st.ts.moi = ds[0] ?? null
  if (st.ts.cu && !ds.includes(st.ts.cu)) st.ts.cu = null
  if (st.ts.da_xu_ly && !ds.includes(st.ts.da_xu_ly)) st.ts.da_xu_ly = null
}, { immediate: true })

function oNone(k: 'cu' | 'da_xu_ly') {
  return computed({ get: () => st.ts[k] ?? NONE, set: (x: string) => { st.ts[k] = x === NONE ? null : x } })
}
const cu = oNone('cu')
const dxl = oNone('da_xu_ly')
const moi = computed({ get: () => st.ts.moi ?? undefined, set: (x: string | undefined) => { st.ts.moi = x ?? null } })

// ---- Tổ dân phố của phiên (Bước 1)
const tdpLuaChon = ref<string[]>([KHAC])
async function napGoiY() {
  if (props.buoc !== 1) return
  const f = st.ts.moi
  try {
    const g = await api.get<{ goi_y: string; lua_chon: string[]; mac_dinh: string }>('/api/luong-excel/goi-y-tdp', { tep: f ?? '' })
    if (f !== st.ts.moi) return
    tdpLuaChon.value = g.goi_y ? [...g.lua_chon, KHAC] : [KHAC, ...g.lua_chon]
    if (st.tdpCuaTep !== f) {                          // đổi file → ô tạo lại: gợi ý mới, không giữ TDP của file trước
      st.tdpCuaTep = f
      st.tdpChon = g.mac_dinh || KHAC
      st.tdpGo = ''
    } else if (!tdpLuaChon.value.includes(st.tdpChon)) st.tdpChon = KHAC
  } catch {
    /* lỗi tạm */
  }
}
watch(() => [st.ts.moi, props.buoc, props.lanNap], () => { void napGoiY() }, { immediate: true })
const canTdp = computed(() => props.buoc === 1 && !(st.tdpChon === KHAC ? st.tdpGo.trim() : st.tdpChon))

// ---- Bước 2: phiên đang làm đứng đầu nếu đã có Bước 1
const nguon2 = computed(() => {
  const ds = props.nc.phien_buoc1 ?? []
  return [...(ds.includes(props.maPhien) ? [props.maPhien] : []), ...ds.filter(x => x !== props.maPhien)]
})
watch(nguon2, ds => {
  if (!st.ts.phien_buoc1 || !ds.includes(st.ts.phien_buoc1)) st.ts.phien_buoc1 = ds[0] ?? null
}, { immediate: true })
const phien2 = computed({ get: () => st.ts.phien_buoc1 ?? undefined, set: (x: string | undefined) => { st.ts.phien_buoc1 = x ?? null } })
// 12/11/2026: mục ghi kèm TDP và bước đã có của phiên (trước chỉ mã trần); giá trị vẫn là mã
const luaChonNguon2 = computed(() => nguon2.value.map(ma => mucPhien(ma, props.nc.phien?.find(p => p.ma === ma))))

// ---- tải Excel lên kho
interface KqExcel { ket_qua: { ten: string; dich: string | null; ghi_chu: string }[] }
const kqTai = ref<KqExcel['ket_qua']>([])
const loiTai = ref('')
const moTaiLen = ref(!tep.value.length)
function xongTai(ds: unknown[], quaLon: TepChon[]) {
  kqTai.value = [...(ds as KqExcel[]).flatMap(x => x.ket_qua),
    ...quaLon.map(t => ({ ten: t.duongDan, dich: null, ghi_chu: 'file quá 1 GB — không tải' }))]
  emit('taiLen')
}
function loi(e: LoiApi) {
  loiTai.value = e.loi
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <div v-if="buoc === 1" class="flex flex-wrap gap-3">
      <OTruong nhan="Chế độ" :goi-y="HELP_CHE_DO" class="w-72">
        <USelect v-model="cheDo" :items="luaChonCheDo" class="w-full" />
      </OTruong>
      <OTruong v-if="tachThon || tachThonCu" nhan="Lọc theo chủ" :goi-y="HELP_LOC_CHU" class="w-56">
        <USelect v-model="locChu" :items="[...LOC_CHU1]" class="w-full" />
      </OTruong>
    </div>
    <p v-if="tachThon" class="text-sm text-[var(--gtdd-chu-phu)]">
      Tách danh sách phân loại đã có của phiên <strong>{{ maPhien }}</strong> (kể cả tên đã quy chủ) thành mỗi thôn một file Excel đủ các sheet,
      theo tờ bản đồ của thôn (quản trị viên khai ở trang Quản trị địa bàn, cột Tờ bản đồ). Thửa ở tờ chung nằm trong file của mọi thôn có
      tờ đó, cột <em>Tờ chung với</em> ghi các thôn kia; cột <em>Thôn cũ</em> ghi thôn cũ có tờ của thửa (thôn cũ đã tách về nhiều thôn mới: thửa vào file của mọi thôn mới ấy); tờ chưa gán thôn nào ra file
      <em>Chưa gán thôn</em>. Chạy lại sau khi quy chủ thêm hoặc sửa tờ của thôn để lấy bản mới.
    </p>
    <p v-else-if="tachThonCu" class="text-sm text-[var(--gtdd-chu-phu)]">
      Tách danh sách phân loại đã có của phiên <strong>{{ maPhien }}</strong> (kể cả tên đã quy chủ) thành mỗi thôn cũ một file Excel đủ các
      sheet: thửa về thôn cũ khi tờ của thửa thuộc thôn mới chứa thôn cũ ấy và số tờ 3 cấp (số của xã cũ) có trong tờ của thôn cũ (quản
      trị viên khai ở trang Quản trị địa bàn). Thửa ở tờ chung nằm trong file của mọi thôn cũ có tờ đó, cột <em>Tờ chung với</em> ghi các
      thôn cũ kia; cột <em>Thôn mới</em> ghi thôn mới của thôn cũ; thửa không về thôn cũ nào ra file <em>Chưa gán thôn cũ</em>. Chạy lại
      sau khi quy chủ thêm hoặc sửa tờ của thôn cũ để lấy bản mới.
    </p>
    <template v-else-if="buoc === 0 || buoc === 1">
      <UCollapsible v-if="kho" v-model:open="moTaiLen">
        <UButton label="⬆ Tải Excel TDP từ máy này lên kho" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
        <template #content>
          <div class="flex flex-col gap-2 pt-2">
            <Uploader url="/api/luong-excel/tai-len-excel" kieu="nut" accept=".xlsx,.xls,.xlsm,.ods" :goi-y="HELP_TAI_LEN"
                      nhan="Excel tổ dân phố → dau_vao/excel/ trên kho (tên đã có thì không đè)" nhan-nut="⬆ Tải lên kho"
                      cau-dang="Đang tải {n} file lên kho…" @bat-dau="kqTai = []; loiTai = ''" @xong="xongTai" @loi="loi"
                      @dang-tai="emit('dangTai', $event)" />
            <UAlert v-if="loiTai" color="error" variant="subtle" :description="loiTai" />
            <template v-for="(k, i) in kqTai" :key="i">
              <UAlert v-if="k.dich" color="success" variant="subtle"><template #description>{{ k.ten }} → <code>{{ k.dich }}</code></template></UAlert>
              <UAlert v-else color="warning" variant="subtle" :description="`${k.ten}: ${k.ghi_chu}`" />
            </template>
          </div>
        </template>
      </UCollapsible>
      <UAlert v-if="!tep.length" color="warning" variant="subtle">
        <template #description>
          <template v-if="kho">Chưa có Excel trong <code>dau_vao/excel/</code> trên kho — tải lên ở khung trên.</template>
          <template v-else>Chưa có Excel trong <code>{{ nc.thu_muc_excel }}</code>.</template>
        </template>
      </UAlert>
      <!-- lưới 2 cột cho mọi hàng ô (Bước 0 cột phải trống) để các ô thẳng mép với nhau -->
      <div class="grid gap-3 md:grid-cols-2">
        <OTruong nhan="File TDP mới" goi-y="Ưu tiên khi trùng thửa với file cũ">
          <USelect v-model="moi" :items="luaChonTep" placeholder="(chưa có file)" class="w-full" />
        </OTruong>
        <div v-if="buoc === 1" class="flex flex-col gap-3">
          <OTruong nhan="Tổ dân phố của phiên" :goi-y="HELP_TDP">
            <USelect v-model="st.tdpChon" :items="tdpLuaChon" class="w-full" />
          </OTruong>
          <OTruong v-if="st.tdpChon === KHAC" nhan="Tên tổ dân phố">
            <UInput v-model="st.tdpGo" placeholder="Bích Động" class="w-full" />
          </OTruong>
        </div>
      </div>
      <div class="grid gap-3 md:grid-cols-2">
        <OTruong nhan="File TDP cũ để gộp" :goi-y="HELP_CU">
          <USelect v-model="cu" :items="luaChonTepNone" class="w-full" />
        </OTruong>
        <OTruong nhan="Tổng hợp thửa đã xử lý" :goi-y="HELP_DA_XU_LY">
          <USelect v-model="dxl" :items="luaChonTepNone" class="w-full" />
        </OTruong>
      </div>
      <div v-if="st.ts.da_xu_ly" class="grid gap-3 md:grid-cols-2">
        <OTruong nhan="Sheet đã xử lý">
          <UInput v-model="st.ts.da_xu_ly_sheet" class="w-full" />
        </OTruong>
      </div>
      <UAlert v-if="canTdp" color="warning" variant="subtle" description="Cần tên tổ dân phố — nút Chạy chỉ bật khi đã có." />
    </template>

    <template v-else-if="buoc === 2">
      <UAlert v-if="!nguon2.length" color="warning" variant="subtle"
              description="Chưa có phiên nào chạy Bước 1 — chạy Bước 1 (chọn 1 · Phân loại trên thanh bước) trước." />
      <div v-else class="grid gap-3 md:grid-cols-2">
        <OTruong nhan="Kết quả Bước 1 làm đầu vào" goi-y="Sổ theo dõi của địa bàn dùng chung mọi phiên; chạy lại giữ dữ liệu nhập tay">
          <USelect v-model="phien2" :items="luaChonNguon2" :ui="UI_O_PHIEN" class="w-full" />
        </OTruong>
      </div>
    </template>

    <p v-else class="text-sm text-[var(--gtdd-chu-phu)]">
      Chỉ tạo đơn cho dòng sổ theo dõi: Đã xác minh + Chưa cấp + đủ chủ sử dụng xác minh / tờ / thửa / diện tích / địa chỉ thửa / mã loại đất.
    </p>
  </div>
</template>
