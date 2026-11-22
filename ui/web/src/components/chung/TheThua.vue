<script setup lang="ts">
// Thẻ thửa của trang Bản đồ (thành phần dùng chung, quy-uoc.md mục 6; 06-ban-do.md mục 3.1.2 điểm 4). Ba dạng: chưa chọn thửa; thửa chỉ
// có ở bộ phụ (không tab, không ô nhập); thửa bộ chính — tiêu đề + nhãn trạng thái + 📍, hai tab Thông tin (mở sẵn mỗi khi sang thửa khác)
// → Quy chủ. Tab Quy chủ tự lưu khi rời ô / Enter (không có nút Lưu): gửi giá trị lúc mở thẻ để máy chủ chỉ ghi ô đổi (409 khi tab khác
// vừa sửa cùng ô — ô nạp lại giá trị mới); lưu xong giữ nguyên thửa và tab, ô nạp lại giá trị vừa lưu. Chữ dữ liệu chỉ qua {{ }}.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../../api/client'
import { laWeb } from '../../api/la-web'
import { bieuTuong } from '../../bieu-tuong'
import type { BoBd, ThuocTinh } from './ban-do/ban-do-leaflet'
import { useTuLuuQuyChu, type DichQuyChu, type GhiNen } from './ban-do/tu-luu-quy-chu'

// cach: cách xem của trang ('hai_cap' = số tờ trên thẻ là tờ 2 cấp; '' = tờ của bộ chính) — đi kèm lời gọi nạp / lưu thẻ
// chiXem: không có tab Quy chủ (máy chủ trung tâm, người chỉ có quyền xem địa bàn)
// dich: nơi đọc thẻ / lưu ô (máy chủ trung tâm — components/ban_do/nguon.ts); không truyền = máy này
// coLichSu: nút Lịch sử cuối tab Quy chủ (máy chủ trung tâm, chỉ xem — trang mở khung lich_su/LichSu.vue)
const props = defineProps<{ p: ThuocTinh | null; phuRieng: ThuocTinh | null; bo: { chinh: BoBd; phu: BoBd | null } | null; coBoPhu: boolean; cach?: string
  chiXem?: boolean; dich?: DichQuyChu; coLichSu?: boolean }>()
const emit = defineEmits<{ daLuu: [ma: string, p: ThuocTinh]; lichSu: [ma: string] }>()

const tab = ref('thong_tin')

function m2(v: unknown) { return v !== null && v !== undefined && v !== '' ? `${v} m²` : '' }
function chu(v: unknown) { return v === null || v === undefined ? '' : String(v).trim() }
function dtGop(...cap: [unknown, unknown][]) { return cap.every(([a, b]) => a !== null && a !== undefined && a !== '' && a === b) }
function googleMaps(p: ThuocTinh) { return `https://www.google.com/maps?q=${p.tam_lat},${p.tam_lon}&t=k` }

const khoaThua = computed(() => (props.p ? `${props.cach ?? ''}|${props.p.to}|${props.p.ma_to_thua || `tam:${props.p.tam_lon},${props.p.tam_lat}`}` : ''))
// tự lưu (tu-luu-quy-chu.ts): phản hồi đến sau khi đã sang thửa khác bị bỏ; ô sửa trong lúc đang lưu được lưu tiếp, không bị đặt lại
const { the, loiThe, o, canhBao, loiLuu, dangLuu, nap, luu } = useTuLuuQuyChu(() => khoaThua.value, (ma, p) => emit('daLuu', ma, p),
  props.dich ? () => props.dich! : undefined)

// mở thửa khác → về tab Thông tin, nạp giá trị lúc mở thẻ (key theo cả tâm cho thửa không số — L14)
watch(khoaThua, () => {
  tab.value = 'thong_tin'
  const p = props.p
  if (p && p.ma_to_thua && p.trang_thai !== 'TDP khác' && !props.chiXem) void nap(String(p.to), p.ma_to_thua, props.cach ?? '')
  else { the.value = null; loiThe.value = '' }
}, { immediate: true })

// ---- dòng "Đang ghi vào file phân loại…": hỏi lại 3 giây / lần khi hàng chờ còn việc. Hàng chờ ghi nền là của máy chủ giao diện trên
// máy — bản web không có máy chủ đó nên không bao giờ hỏi (17/11/2026)
let hen: ReturnType<typeof setTimeout> | null = null
watch(() => the.value?.ghi_nen, g => {
  if (hen) clearTimeout(hen)
  if (laWeb() || !g || !(g.cho || g.dang)) return
  const k = khoaThua.value
  hen = setTimeout(async () => {
    try {
      const moi = await api.get<GhiNen>('/api/ban-do/quy-chu/ghi-nen')
      if (the.value && khoaThua.value === k) the.value = { ...the.value, ghi_nen: moi }
    } catch { /* lần sau */ }
  }, 3000)
})
onBeforeUnmount(() => { if (hen) clearTimeout(hen) })

const dongCuoi = computed(() => {
  const t = the.value
  if (!t) return ''
  const g = t.ghi_nen
  return (g && (g.cho || g.dang) ? 'Đang ghi vào file phân loại… · ' : '') + 'Tự lưu khi đổi ô · '
    + (t.sua_luc ? `sửa lần cuối lúc ${t.sua_luc}` + (t.sua_boi ? ` · ${t.sua_boi}` : '') : 'chưa sửa trên bản đồ')
})
const noi = computed(() => (the.value ? `sheet "${the.value.sheet}" (và TỔNG HỢP) của file phân loại phiên ${the.value.phien}` : ''))
// gợi ý "?" của ô: thửa ngoài danh sách phân loại chỉ ghi nhật ký quy chủ, không ghi file phân loại
const goiY = (cot: string) => (the.value?.ngoai_ds ? 'Chỉ ghi vào nhật ký quy chủ để nhận diện — không ghi vào file phân loại' : `Ghi vào cột ${cot} — ${noi.value}`)

// ---- tab Thông tin: Bước 1 + bảng bản vẽ (một cột / hai bộ cạnh nhau, ô khác nền vàng — V:1478–1505)
const buoc1 = computed(() => {
  const p = props.p
  if (!p || !p.sheet_nguon) return null
  return [['Mã tờ-thửa', p.ma_to_thua], ['Chủ', p.chu_gd1], ['Loại đất', [p.loai_dat_gd1, p.ten_loai_dat_gd1].filter(Boolean).join(' | ')],
    ['Diện tích', p.dien_tich_gd1 ? `${p.dien_tich_gd1} m²` : ''], ['Địa chỉ', p.dia_chi], ['Sheet', p.sheet_nguon],
    ...(p.tdp ? [['Tổ dân phố', p.tdp + (p.trung_tdp ? ` (có cả ở ${p.trung_tdp})` : '')]] : [])] as [string, unknown][]
})
const banVe = computed(() => {
  const p = props.p
  if (!p || !props.bo) return null
  const d = props.coBoPhu ? p.doi_ung : null
  const gop = dtGop([p.dien_tich, p.dien_tich_tinh], ...(d ? [[d.dien_tich, d.dien_tich_tinh] as [unknown, unknown]] : []))
  const dtChinh: [string, unknown][] = gop ? [['Diện tích', m2(p.dien_tich)]] : [['Diện tích nhãn', m2(p.dien_tich)], ['Diện tích tính', m2(p.dien_tich_tinh)]]
  const dongChinh: [string, unknown][] = [['Số thửa', p.so_thua], ['Chủ ghi trên bản đồ', p.chu_ban_do], ['Loại đất', p.loai_dat], ...dtChinh,
    ['Số khác', p.so_khac], ['Cảnh báo', p.canh_bao]]
  const luon = (n: string) => n === 'Chủ ghi trên bản đồ' || n === 'Loại đất'
  if (!props.coBoPhu || !props.bo.phu) {
    return { mot: true, tieuDe: `Bản đồ · ${props.bo.chinh.ten}`, dong: dongChinh.filter(([n, v]) => chu(v) || luon(n)).map(([n, v]) => [n, chu(v)]) }
  }
  const phu = props.bo.phu
  let dongPhu: unknown[]
  let ghep: string, soKhac = -1, khongCo = false
  if (d) {
    const dtPhu = gop ? [m2(d.dien_tich)] : [m2(d.dien_tich), m2(d.dien_tich_tinh)]
    dongPhu = [d.so_thua, d.chu, d.ma_loai_dat, ...dtPhu, d.so_khac, d.canh_bao]
    ghep = d.cach === 'so' ? 'cùng số thửa' : `ghép theo vị trí (thửa ${chu(d.so_thua) || 'không số'} của ${phu.ten})`
    soKhac = (d.khac || []).length
  } else {
    dongPhu = dongChinh.map(() => '')
    ghep = `không có ở ${phu.ten}`
    khongCo = true
  }
  const hang = dongChinh.map(([n, gc], i) => ({ n, a: chu(dongPhu[i]), b: chu(gc) })).filter(h => h.a || h.b || luon(h.n))
  return { mot: false, ghep, soKhac, khongCo, phu, chinh: props.bo.chinh, hang }
})

const phuRieng = computed(() => {
  const t = props.phuRieng
  if (!t) return null
  const gop = dtGop([t.dien_tich, t.dien_tich_tinh])
  return [['Chủ ghi trên bản đồ', chu(t.chu_ban_do)], ['Loại đất', chu(t.loai_dat)],
    ...(gop ? [['Diện tích', m2(t.dien_tich)]] : [['Diện tích nhãn', m2(t.dien_tich)], ['Diện tích tính', m2(t.dien_tich_tinh)]]),
    ['Địa chỉ', chu(t.dia_chi)], ...(t.canh_bao ? [['Cảnh báo', chu(t.canh_bao)]] : [])] as [string, string][]
})
const TAB = [{ label: 'Thông tin', value: 'thong_tin', icon: bieuTuong('info') }, { label: 'Quy chủ', value: 'quy_chu', icon: bieuTuong('edit') }]
</script>

<template>
  <div class="the-thua">
    <!-- thửa chỉ có ở bộ phụ -->
    <template v-if="phuRieng && props.phuRieng && bo?.phu">
      <div class="flex items-center justify-between gap-2">
        <h4 class="text-lg font-semibold">Tờ {{ props.phuRieng.to }} · thửa {{ props.phuRieng.so_thua !== '' ? props.phuRieng.so_thua : '(không số)' }}
          <span class="tt-chip" :style="{ background: bo.phu.mau }">chỉ có ở {{ bo.phu.ten }}</span></h4>
        <UTooltip text="Mở vị trí thửa trong Google Maps (ảnh vệ tinh)">
          <UButton :to="googleMaps(props.phuRieng)" target="_blank" :icon="bieuTuong('location_on')" color="neutral" variant="ghost" aria-label="Mở vị trí thửa trong Google Maps (ảnh vệ tinh)" />
        </UTooltip>
      </div>
      <p class="tt-phu">Không ghép được với thửa nào của {{ bo.chinh.ten }} (theo số thửa hay vị trí). Không có thông tin Bước 1 và không cập nhật được ở đây.</p>
      <div class="tt-khoi">Bản đồ · {{ bo.phu.ten }}</div>
      <div v-for="[n, v] in phuRieng" :key="n" class="tt-dong"><span>{{ n }}</span><b>{{ v || '—' }}</b></div>
    </template>

    <!-- chưa chọn thửa -->
    <template v-else-if="!p">
      <div class="tt-trong"><UIcon :name="bieuTuong('touch_app')" class="bt" />Bấm vào một thửa trên bản đồ để xem{{ chiXem ? '' : ' và cập nhật' }}.</div>
      <p v-if="coBoPhu && bo?.phu" class="tt-phu">Viền {{ bo.phu.ten }} nét đứt dài; bảng lớp (nút ▣ bên trái) để bật/tắt từng bộ, gạt so sánh.</p>
    </template>

    <!-- thửa bộ chính -->
    <template v-else>
      <div class="flex items-center justify-between gap-2">
        <h4 class="text-lg font-semibold">Tờ {{ p.to }} · thửa {{ p.so_thua !== '' ? p.so_thua : '(không số)' }}
          <span class="tt-chip" :style="{ background: p.mau }">{{ p.trang_thai }}</span></h4>
        <UTooltip text="Mở vị trí thửa trong Google Maps (ảnh vệ tinh)">
          <UButton :to="googleMaps(p)" target="_blank" :icon="bieuTuong('location_on')" color="neutral" variant="ghost" aria-label="Mở vị trí thửa trong Google Maps (ảnh vệ tinh)" />
        </UTooltip>
      </div>
      <UTabs v-if="!chiXem" v-model="tab" :items="TAB" :content="false" size="sm" variant="link" class="mt-1" />

      <div v-if="tab === 'thong_tin'" class="pt-1">
        <UAlert v-if="p.ly_do_ra_soat" color="warning" variant="subtle" :description="String(p.ly_do_ra_soat)" class="mb-2" />
        <div class="tt-khoi">Bước 1</div>
        <template v-if="buoc1">
          <div v-for="[n, v] in buoc1" :key="n" class="tt-dong"><span>{{ n }}</span><b>{{ chu(v) || '—' }}</b></div>
        </template>
        <div v-else class="tt-dong"><span>Không có trong danh sách phân loại</span><b /></div>
        <template v-if="banVe">
          <template v-if="banVe.mot">
            <div class="tt-khoi">{{ banVe.tieuDe }}</div>
            <div v-for="[n, v] in banVe.dong" :key="String(n)" class="tt-dong"><span>{{ n }}</span><b>{{ v || '—' }}</b></div>
          </template>
          <template v-else>
            <div class="tt-khoi">Bản đồ · <b v-if="banVe.khongCo" class="kc">{{ banVe.ghep }}</b><template v-else>{{ banVe.ghep }}
              <b v-if="(banVe.soKhac ?? 0) > 0" class="sk">· {{ banVe.soKhac }} khác</b><template v-else> · giống nhau</template></template></div>
            <table class="tt-2c">
              <tr><th /><th :style="{ color: banVe.phu!.mau }">{{ banVe.phu!.ten }}</th><th>{{ banVe.chinh!.ten }}</th></tr>
              <tr v-for="h in banVe.hang" :key="h.n">
                <td>{{ h.n }}</td><td :class="{ khac: h.a !== h.b }">{{ h.a || '—' }}</td><td :class="{ khac: h.a !== h.b }">{{ h.b || '—' }}</td>
              </tr>
            </table>
            <div class="tt-phu">Chữ ghi trên bản vẽ của từng bộ, không phải kết quả Bước 1.</div>
          </template>
        </template>
      </div>

      <div v-else class="flex flex-col gap-2 pt-2">
        <UAlert v-if="!p.ma_to_thua" color="neutral" variant="subtle" :icon="bieuTuong('info')"
                description="Thửa không có số trên bản vẽ nên không có khóa để cập nhật. Đọc lại tờ hoặc sửa file .dgn." />
        <UAlert v-else-if="p.trang_thai === 'TDP khác'" color="neutral" variant="subtle" :icon="bieuTuong('info')"
                :description="`Thửa thuộc TDP ${p.tdp} — ngoài phạm vi đang làm. Đổi Thôn / TDP ở ô Địa bàn làm việc đầu trang để cập nhật.`" />
        <UAlert v-else-if="loiThe" color="error" variant="subtle" :description="loiThe" />
        <template v-else-if="the">
          <UAlert v-if="the.ngoai_ds" color="neutral" variant="subtle" :icon="bieuTuong('info')"
                  description="Thửa không có trong danh sách phân loại — tên ghi ở đây chỉ để nhận diện trên bản đồ (nhãn, tìm theo tên), danh sách phân loại không đổi." />
          <UAlert v-else-if="!the.chu_b1" color="warning" variant="subtle" description="Bước 1 chưa có chủ — cần điền từ thực địa." />
          <p v-else class="tt-phu">Bước 1 đã có chủ <b>{{ the.chu_b1 }}</b> (sheet {{ the.sheet }}) — chỉ sửa tên nếu thực địa khác.</p>
          <UAlert v-for="(c, i) in canhBao" :key="i" color="warning" variant="subtle" :description="c" />
          <UAlert v-if="the.ghi_nen?.loi" color="warning" variant="subtle" :description="the.ghi_nen.loi" />
          <UFormField label="Chủ sử dụng xác minh">
            <template v-if="the.che_do === 'may'" #hint>
              <UTooltip :text="goiY('Tên chủ')"><span class="tt-hoi">?</span></UTooltip>
            </template>
            <UInput v-model="o.chu" placeholder="Gõ tên chủ sử dụng rồi Enter" class="w-full" :loading="dangLuu" @change="luu" />
          </UFormField>
          <UFormField label="Ghi chú">
            <template v-if="the.che_do === 'may'" #hint>
              <UTooltip :text="goiY('Ghi chú')"><span class="tt-hoi">?</span></UTooltip>
            </template>
            <UTextarea v-model="o.ghi_chu" :rows="3" class="w-full" @change="luu" />
          </UFormField>
          <UAlert v-if="loiLuu" color="error" variant="subtle" :description="loiLuu" />
          <div class="flex items-center gap-1">
            <p class="tt-phu min-w-0 flex-1">{{ dongCuoi }}</p>
            <UTooltip v-if="coLichSu" text="Lịch sử quy chủ của thửa">
              <UButton :icon="bieuTuong('lich_su')" color="neutral" variant="ghost" size="xs" aria-label="Lịch sử quy chủ của thửa"
                       @click="emit('lichSu', the.ma)" />
            </UTooltip>
          </div>
        </template>
      </div>
    </template>
  </div>
</template>

<style scoped>
.tt-chip { display: inline-block; padding: 2px 10px; border-radius: 999px; color: #fff; font-size: 12px; font-weight: 500; vertical-align: middle; }
.tt-dong { display: flex; justify-content: space-between; gap: 10px; padding: 5px 0; border-bottom: 1px solid #f0f0f0; font-size: 13px; }
.tt-dong:last-child { border-bottom: none; }
.tt-dong span { color: #8f8f8f; flex: none; }
.tt-dong b { font-weight: 500; color: #0d0d0d; text-align: right; word-break: break-word; }
.tt-khoi { font-size: 11px; font-weight: 600; color: #8f8f8f; text-transform: uppercase; letter-spacing: .06em; margin: 14px 0 4px; }
.tt-khoi .kc { color: #b71c1c; }
.tt-khoi .sk { color: #b26a00; }
.tt-2c { width: 100%; border-collapse: collapse; font-size: 13px; }
.tt-2c th { text-align: right; font-weight: 600; padding: 5px 4px; border-bottom: 1px solid #e5e5e5; }
.tt-2c td { padding: 5px 4px; border-bottom: 1px solid #f0f0f0; text-align: right; word-break: break-word; }
.tt-2c td:first-child { color: #8f8f8f; text-align: left; }
.tt-2c td.khac { background: #fff7d6; font-weight: 600; }
.tt-trong { text-align: center; color: #8f8f8f; font-size: 14px; padding: 22px 8px; }
.tt-trong .bt { display: block; margin: 0 auto 8px; width: 34px; height: 34px; color: #b4b4b4; }
.tt-phu { font-size: 12px; color: #8f8f8f; margin-top: 4px; }
.tt-hoi { display: inline-flex; width: 16px; height: 16px; border-radius: 50%; border: 1px solid #b4b4b4; color: #8f8f8f; font-size: 11px;
  align-items: center; justify-content: center; cursor: help; }
</style>
