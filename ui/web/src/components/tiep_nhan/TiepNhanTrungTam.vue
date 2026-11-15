<script setup lang="ts">
// Trang Tiếp nhận khi Nơi làm = Máy chủ trung tâm (15/11/2026, GĐ6): hồ sơ điện thoại Bá Nin Quét gửi qua Internet vào máy chủ trung tâm
// (trung_tam/routers/tiep_nhan.py — docs/may-chu-trung-tam.md mục 5m). Cùng bố cục ba cột với trang trên máy (Theo ngày · hồ sơ của ngày
// · chi tiết). Danh sách tự cập nhật theo luồng sự kiện (`tn_ho_so`) thay cho hỏi mỗi 5 giây. Ghép điện thoại bằng mã QR một lần
// (POST /api/v1/ma-ghep) thay PIN của máy chủ 8510. Chuyển = máy chủ ghép PDF + xếp việc OCR cho máy thợ (không chạy Bước 4 ở máy này).
// Mã, thôn, tên điện thoại là dữ liệu: chỉ hiện bằng {{ }}.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import type { NoiLamDung } from '../../api/noi-lam'
import { thongBao } from '../../api/thong-bao'
import { layPhien, ngheSuKien, trungTam } from '../../api/trung-tam'
import { bieuTuong } from '../../bieu-tuong'
import { cauChuyen, CHO, dauHoSo, type DsTt, type HoSoTt, type KetQuaChuyen, maHien, type MaGhep, nhanKetQua, nhanNgay, trangLa } from './trung-tam'

const props = defineProps<{ nl: NoiLamDung }>()
const emit = defineEmits<{ loi: [string] }>()

const ds = ref<DsTt | null>(null)
const ngay = ref('hom-nay')
const tim = ref('')
const ketQuaTim = ref<HoSoTt[] | null>(null)
const chonId = ref<number | null>(null)
const viTri = ref(0)                                   // trang đang xem trong cả hồ sơ (GCN rồi GT)
const oMa = ref('')
const daSuaMa = ref(false)
const tich = ref(false)
const dangGhi = ref(false)
const dangTai = ref(false)
const ketQua = ref<KetQuaChuyen | null>(null)
const hoi = ref<'' | 'huy' | 'xoa_trang' | 'chuyen'>('')
const ghep = ref<MaGhep | null>(null)
const conGiay = ref(0)
const ketNoi = ref(true)
const anh = ref<Record<string, string>>({})             // `${trang}:${xoay}` → URL blob

const diaBan = computed(() => props.nl.tt.diaBanId)
const ct = computed(() => ds.value?.ho_so.find(h => h.id === chonId.value) ?? ketQuaTim.value?.find(h => h.id === chonId.value) ?? null)
const trangCt = computed(() => ct.value?.trang ?? [])
const trangXem = computed(() => trangCt.value[viTri.value] ?? null)
const chuaChuyen = computed(() => !!ct.value && !['da_chuyen', 'huy'].includes(ct.value.trang_thai))
const khoiChuyen = computed(() => (ds.value ? cauChuyen(ds.value, tich.value) : { duoc: 0, cau: '' }))
const coChoChuyen = computed(() => !!ds.value?.ho_so.some(h => CHO.includes(h.trang_thai) || h.trang_thai === 'dang_chup'))

function baoLoi(e: unknown) {
  const cau = e instanceof LoiApi ? e.loi : 'Máy chủ trung tâm báo lỗi — thử lại.'
  thongBao(cau, 'error')
  if (e instanceof LoiApi && (e.status === 0 || e.status === 401)) emit('loi', cau)
}

let lan = 0
async function nap() {
  const id = diaBan.value
  if (id == null) return
  const l = ++lan
  dangTai.value = true
  try {
    const d = await trungTam.get<DsTt>(`/api/v1/dia-ban/${id}/tiep-nhan`, { ngay: ngay.value })
    if (l !== lan) return
    ds.value = d
    emit('loi', '')
    if (chonId.value == null || !d.ho_so.some(h => h.id === chonId.value) && !ketQuaTim.value) {
      chonId.value = (d.ho_so.find(h => h.muc === 'kiem' || h.muc === 'loi') ?? d.ho_so[0])?.id ?? null
    }
    batNghe(d.su_kien_id)
  } catch (e) {
    if (l === lan) baoLoi(e)
  } finally {
    if (l === lan) dangTai.value = false
  }
}

// Luồng sự kiện: hồ sơ của địa bàn đổi (điện thoại gửi trang, người khác sửa mã…) → đọc lại danh sách (gộp các sự kiện sát nhau)
let dung: (() => void) | null = null
let henNap: ReturnType<typeof setTimeout> | undefined
function batNghe(tu: number) {
  if (dung) return
  dung = ngheSuKien(tu, sk => {
    if (sk.doi_tuong !== 'tn_ho_so' || sk.dia_ban_id !== diaBan.value) return
    clearTimeout(henNap)
    henNap = setTimeout(() => { void nap() }, 400)
  }, { ketNoi: co => { ketNoi.value = co } })
}
function boNghe() {
  dung?.()
  dung = null
}

watch(diaBan, () => {
  boNghe()
  ds.value = null
  chonId.value = null
  ketQua.value = null
  ngay.value = 'hom-nay'
  void nap()
}, { immediate: true })
onBeforeUnmount(() => {
  boNghe()
  clearTimeout(henNap)
  clearInterval(demNguoc)
  for (const u of Object.values(anh.value)) URL.revokeObjectURL(u)
})

function chonNgay(n: string) {
  ngay.value = n
  tim.value = ''
  ketQuaTim.value = null
  chonId.value = null
  void nap()
}
let henTim: ReturnType<typeof setTimeout> | undefined
watch(tim, v => {
  clearTimeout(henTim)
  if (!v.trim()) { ketQuaTim.value = null; return }
  henTim = setTimeout(async () => {
    try {
      ketQuaTim.value = (await trungTam.get<{ ho_so: HoSoTt[] }>(`/api/v1/dia-ban/${diaBan.value}/tiep-nhan/tim`, { tu: v.trim() })).ho_so
    } catch (e) { baoLoi(e) }
  }, 300)
})

// Ô mã theo hồ sơ: chưa sửa thì theo máy chủ; đã sửa thì giữ chữ đang gõ (như components/tiep_nhan/o-ma.ts)
watch(ct, (h, cu) => {
  if (!h) return
  if (h.id !== cu?.id) { viTri.value = 0; daSuaMa.value = false }
  if (!daSuaMa.value) oMa.value = h.ma ?? ''
  if (viTri.value >= h.trang.length) viTri.value = Math.max(0, h.trang.length - 1)
})

// Ảnh trang: thẻ ảnh không gửi được Authorization → tải bằng fetch rồi dựng URL blob (nhớ theo trang + góc xoay)
watch(trangXem, async t => {
  if (!t || !ct.value) return
  const khoa = `${t.id}:${t.xoay}`
  if (anh.value[khoa]) return
  try {
    const b = await trungTam.blob(`/api/v1/tiep-nhan/${ct.value.id}/trang/${t.id}/anh?canh=1600`)
    anh.value = { ...anh.value, [khoa]: URL.createObjectURL(b) }
  } catch (e) { baoLoi(e) }
}, { immediate: true })
const urlAnh = computed(() => (trangXem.value ? anh.value[`${trangXem.value.id}:${trangXem.value.xoay}`] : undefined))

async function ghi(viec: () => Promise<unknown>, xong?: string) {
  if (dangGhi.value) return
  dangGhi.value = true
  try {
    await viec()
    if (xong) thongBao(xong, 'success')
    await nap()
  } catch (e) {
    baoLoi(e)
    if (e instanceof LoiApi && e.status === 409) await nap()
  } finally {
    dangGhi.value = false
  }
}
const duong = (h: HoSoTt) => `/api/v1/tiep-nhan/${h.id}`
function luuMa() {
  const h = ct.value
  if (!h || !oMa.value.trim()) return
  void ghi(async () => {
    await trungTam.put(`${duong(h)}/ma`, { ma: oMa.value.trim(), rev: h.rev, boi: 'tay' })
    daSuaMa.value = false
    const ke = ds.value?.ho_so.find(x => x.id !== h.id && x.muc === 'kiem')
    if (ke) chonId.value = ke.id                        // sang hồ sơ cần kiểm kế tiếp
  })
}
const doiThon = (thon: string) => ct.value && ghi(() => trungTam.put(`${duong(ct.value!)}/thon`, { thon, rev: ct.value!.rev }))
const hoanTat = () => ct.value && ghi(() => trungTam.post(`${duong(ct.value!)}/hoan-tat`, { rev: ct.value!.rev }), 'Đã Hoàn tất hồ sơ')
const moLai = () => ct.value && ghi(() => trungTam.post(`${duong(ct.value!)}/mo-lai`, { rev: ct.value!.rev }), 'Đã mở lại — điện thoại chụp bổ sung được')
const xoay = (d: number) => ct.value && trangXem.value &&
  ghi(() => trungTam.post(`${duong(ct.value!)}/trang/${trangXem.value!.id}/xoay`, { do: d, rev: ct.value!.rev }))
function xacNhan() {
  const h = ct.value, viec = hoi.value
  hoi.value = ''
  if (viec === 'huy' && h) void ghi(() => trungTam.del(duong(h)), 'Đã hủy hồ sơ')
  else if (viec === 'xoa_trang' && h && trangXem.value) void ghi(() => trungTam.del(`${duong(h)}/trang/${trangXem.value!.id}`), 'Đã xóa trang')
  else if (viec === 'chuyen' && ds.value) {
    void ghi(async () => {
      ketQua.value = await trungTam.post<KetQuaChuyen>(`/api/v1/dia-ban/${diaBan.value}/tiep-nhan/chuyen`, { ngay: ds.value!.ngay, ca_chua_kiem: tich.value })
      tich.value = false
    })
  }
}

// Ghép điện thoại: mã QR một lần (hạn 10 phút) — điện thoại vào bằng tài khoản của chính người đang dùng app
let demNguoc: ReturnType<typeof setInterval> | undefined
async function moGhep() {
  try {
    const p = await layPhien()
    ghep.value = await trungTam.post<MaGhep>('/api/v1/ma-ghep', { dia_ban_id: diaBan.value, goc: p?.may_chu })
    conGiay.value = ghep.value.giay
    clearInterval(demNguoc)
    demNguoc = setInterval(() => { if (--conGiay.value <= 0) clearInterval(demNguoc) }, 1000)
  } catch (e) { baoLoi(e) }
}
function chepLienKet() {
  if (ghep.value?.lien_ket) void navigator.clipboard?.writeText(ghep.value.lien_ket).then(() => thongBao('Đã chép liên kết ghép nối', 'success'))
}

const dsHien = computed(() => ketQuaTim.value ?? ds.value?.ho_so ?? [])
const nhanTrang = computed(() => {
  const t = trangXem.value
  return t ? `${t.loai} ${t.stt}/${trangCt.value.filter(x => x.loai === t.loai).length}` : ''
})
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="flex flex-wrap items-center gap-3 text-sm">
      <span class="flex items-center gap-1.5">
        <span class="size-2 rounded-full" :class="ketNoi ? 'bg-[var(--ui-success)]' : 'bg-[var(--ui-warning)]'" />
        {{ ketNoi ? 'Đang nhận hồ sơ từ điện thoại qua máy chủ trung tâm' : 'Mất kết nối luồng sự kiện — đang nối lại…' }}
      </span>
      <UButton label="Ghép điện thoại" :icon="bieuTuong('smartphone')" color="neutral" variant="outline" size="sm" class="ml-auto" @click="moGhep" />
    </div>

    <div class="grid gap-3" style="grid-template-columns: 11rem minmax(16rem, 22rem) 1fr; min-height: 32rem">
      <!-- Theo ngày -->
      <div class="flex flex-col gap-2 rounded-md border border-[var(--ui-border)] p-2">
        <UInput v-model="tim" placeholder="Tìm theo mã" size="sm" :icon="bieuTuong('search')" />
        <div class="flex flex-col gap-0.5 overflow-auto">
          <UButton v-for="n in ds?.cac_ngay ?? []" :key="n.ngay" :label="`${nhanNgay(n.ngay)} · ${n.so}`" size="sm"
                   :color="n.ngay === ds?.ngay && !ketQuaTim ? 'neutral' : 'neutral'" :variant="n.ngay === ds?.ngay && !ketQuaTim ? 'solid' : 'ghost'"
                   @click="chonNgay(n.ngay)" />
        </div>
      </div>

      <!-- Hồ sơ của ngày -->
      <div class="flex flex-col gap-2 rounded-md border border-[var(--ui-border)] p-2">
        <div class="flex flex-col overflow-auto">
          <p v-if="dangTai && !ds" class="p-2 text-sm text-muted">Đang đọc…</p>
          <p v-else-if="!dsHien.length" class="p-2 text-sm text-muted">{{ ketQuaTim ? 'Không có hồ sơ nào khớp.' : 'Ngày này chưa có hồ sơ.' }}</p>
          <UButton v-for="h in dsHien" :key="h.id" color="neutral" :variant="h.id === chonId ? 'soft' : 'ghost'" class="justify-start text-left"
                   :title="[dauHoSo(h).chu, ...(h.kiem ?? []).map(k => k.cau), h.thiet_bi.ten].filter(Boolean).join('\n')" @click="chonId = h.id">
            <UIcon :name="bieuTuong(dauHoSo(h).bieu_tuong)" :class="dauHoSo(h).mau" class="size-4 shrink-0" />
            <span class="font-mono" :class="h.ma ? '' : 'text-muted'">{{ maHien(h) }}</span>
            <span class="truncate text-xs text-muted">{{ h.thon }} · {{ h.gio }}</span>
            <span class="ml-auto text-xs">
              <span :class="trangLa(h).gcn ? 'text-warning' : ''">{{ h.so_trang.GCN || '–' }}</span> /
              <span :class="trangLa(h).gt ? 'text-warning' : ''">{{ h.so_trang.GT || '–' }}</span>
            </span>
          </UButton>
        </div>
        <div v-if="ds && !ketQuaTim" class="mt-auto border-t border-[var(--ui-border)] pt-2 text-xs text-muted">
          {{ ds.tong.ho_so }} hồ sơ, {{ ds.tong.trang }} trang · Đang chụp: {{ ds.tong.dang_chup }} ·
          Kiểm: {{ ds.kiem.dat }} đạt · {{ ds.kiem.canh_bao }} cảnh báo · {{ ds.kiem.kiem }} cần kiểm mã · {{ ds.kiem.loi }} lỗi
        </div>
        <div v-if="ds && !ketQuaTim && coChoChuyen" class="flex flex-col gap-2 border-t border-[var(--ui-border)] pt-2">
          <UCheckbox v-if="ds.chuyen_khi_tich > ds.chuyen_ngay" v-model="tich" label="Chuyển cả hồ sơ chưa kiểm mã" />
          <UButton label="Chuyển vào OCR" :icon="bieuTuong('drive_file_move')" :disabled="!khoiChuyen.duoc || dangGhi" :loading="dangGhi && hoi === ''"
                   @click="hoi = 'chuyen'" />
          <p class="text-xs text-muted">{{ khoiChuyen.cau }}</p>
        </div>
      </div>

      <!-- Chi tiết -->
      <div class="flex flex-col gap-2 rounded-md border border-[var(--ui-border)] p-2">
        <p v-if="!ct" class="m-auto text-sm text-muted">Chọn một hồ sơ để xem</p>
        <template v-else>
          <div class="flex flex-wrap items-center gap-2">
            <span class="text-sm">{{ ct.ten_trang_thai }}</span>
            <UBadge v-if="ct.thieu" :label="ct.thieu" color="warning" variant="subtle" size="sm" />
            <span class="text-xs text-muted">{{ ct.thiet_bi.ten }} · {{ ct.gio }}</span>
          </div>
          <ul v-if="ct.kiem?.length" class="text-xs">
            <li v-for="k in ct.kiem" :key="k.cau" :class="k.muc === 'loi' ? 'text-error' : k.muc === 'kiem' ? 'text-warning' : 'text-muted'">{{ k.cau }}</li>
          </ul>
          <p v-if="ct.chuyen?.ly_do" class="text-xs text-error">{{ ct.chuyen.ly_do }}</p>
          <div v-if="chuaChuyen" class="flex flex-wrap items-end gap-2">
            <UInput v-model="oMa" placeholder="Mã hồ sơ (ví dụ AB 00305474)" class="w-64 font-mono" @update:model-value="daSuaMa = true"
                    @keydown.enter="luuMa" />
            <UButton :label="ct.can_kiem && ct.ma ? 'Xác nhận' : 'Lưu mã'" :disabled="!oMa.trim() || dangGhi" @click="luuMa" />
            <USelect :model-value="ct.thon" :items="ds?.thon ?? []" class="w-44" @update:model-value="(v: string) => doiThon(v)" />
            <UButton v-if="ct.trang_thai === 'dang_chup'" label="Hoàn tất" color="neutral" variant="outline" :disabled="dangGhi" @click="hoanTat" />
            <UButton :label="ct.trang_thai === 'dang_chup' ? 'Cho điện thoại khác chụp' : 'Mở lại để chụp'" color="neutral" variant="outline"
                     :disabled="dangGhi || (ct.trang_thai === 'dang_chup' && ct.mo_lai)" @click="moLai" />
            <UButton label="Hủy hồ sơ" :icon="bieuTuong('delete')" color="error" variant="ghost" :disabled="dangGhi" @click="hoi = 'huy'" />
          </div>
          <p v-else class="font-mono text-2xl">{{ ct.ma }}</p>

          <div class="relative flex min-h-80 flex-1 items-center justify-center overflow-hidden rounded bg-[var(--ui-bg-muted)]">
            <img v-if="urlAnh" :src="urlAnh" :alt="nhanTrang" class="max-h-[60vh] max-w-full object-contain">
            <span v-else class="text-sm text-muted">{{ trangCt.length ? 'Đang tải ảnh…' : 'Hồ sơ chưa có trang nào' }}</span>
          </div>
          <div class="flex flex-wrap items-center gap-2 text-sm">
            <UButton :icon="bieuTuong('chevron_left')" color="neutral" variant="ghost" :disabled="viTri <= 0" aria-label="Trang trước" @click="viTri--" />
            <span>{{ nhanTrang }}</span>
            <UButton :icon="bieuTuong('chevron_right')" color="neutral" variant="ghost" :disabled="viTri >= trangCt.length - 1" aria-label="Trang sau"
                     @click="viTri++" />
            <span v-if="trangXem?.canh_bao.length" class="text-xs text-warning">{{ trangXem.canh_bao.join(', ') }}</span>
            <template v-if="chuaChuyen && trangXem">
              <UButton :icon="bieuTuong('rotate_left')" color="neutral" variant="ghost" aria-label="Xoay trái" :disabled="dangGhi" class="ml-auto" @click="xoay(-90)" />
              <UButton :icon="bieuTuong('rotate_right')" color="neutral" variant="ghost" aria-label="Xoay phải" :disabled="dangGhi" @click="xoay(90)" />
              <UButton label="Xóa trang" color="error" variant="ghost" size="sm" :disabled="dangGhi" @click="hoi = 'xoa_trang'" />
            </template>
          </div>
        </template>
      </div>
    </div>

    <!-- Kết quả lần chuyển -->
    <div v-if="ketQua" class="flex flex-col gap-1 rounded-md border border-[var(--ui-border)] p-3 text-sm">
      <div class="flex items-center gap-2">
        <span>Kết quả chuyển: {{ ketQua.ket_qua.filter(k => k.ket_qua === 'da_chuyen').length }} đã chuyển,
          {{ ketQua.ket_qua.filter(k => k.ket_qua !== 'da_chuyen').length }} không chuyển.
          {{ ketQua.viec.length ? `Đã xếp ${ketQua.viec.length} việc OCR (${ketQua.viec.map(v => v.thon).join(', ')}) cho máy thợ.` : '' }}</span>
        <UButton label="Ẩn kết quả" color="neutral" variant="ghost" size="sm" class="ml-auto" @click="ketQua = null" />
      </div>
      <div v-for="k in ketQua.ket_qua" :key="k.id" class="flex gap-3 text-xs">
        <span class="w-36 font-mono">{{ k.ma || '(chưa có mã)' }}</span><span class="w-28">{{ k.thon }}</span>
        <span class="w-40">{{ nhanKetQua(k.ket_qua) }}</span><span class="text-muted">{{ k.ghi_chu }}</span>
      </div>
    </div>

    <UModal :open="!!hoi" :title="hoi === 'huy' ? 'Hủy hồ sơ?' : hoi === 'xoa_trang' ? 'Xóa trang?' : 'Chuyển vào OCR?'" :ui="{ content: 'max-w-md' }"
            @update:open="v => { if (!v) hoi = '' }">
      <template #body>
        <p v-if="hoi === 'huy' && ct" class="text-sm">Hủy hồ sơ <code>{{ maHien(ct) }}</code> ({{ ct.thon }})? Hồ sơ không còn được chuyển / OCR; ảnh vẫn giữ trên máy chủ.</p>
        <p v-else-if="hoi === 'xoa_trang'" class="text-sm">Xóa trang {{ nhanTrang }}? Các trang sau dồn số.</p>
        <p v-else class="text-sm">{{ khoiChuyen.cau }}</p>
      </template>
      <template #footer>
        <div class="flex w-full justify-end gap-2">
          <UButton label="Thôi" color="neutral" variant="ghost" @click="hoi = ''" />
          <UButton :label="hoi === 'chuyen' ? 'Chuyển' : 'Xác nhận'" :color="hoi === 'chuyen' ? 'primary' : 'error'" @click="xacNhan" />
        </div>
      </template>
    </UModal>

    <UModal :open="!!ghep" title="Ghép điện thoại với máy chủ trung tâm" :ui="{ content: 'max-w-sm' }" @update:open="v => { if (!v) ghep = null }">
      <template #body>
        <div v-if="ghep" class="flex flex-col items-center gap-3 text-sm">
          <img v-if="ghep.qr && conGiay > 0" :src="ghep.qr" alt="Mã QR ghép nối" class="size-56">
          <p v-if="conGiay > 0">Trên điện thoại: Bá Nin Quét → Cài đặt → Máy chủ tiếp nhận Bá Nin → Ghép nối, quét mã này. Mã dùng một lần, còn
            {{ Math.floor(conGiay / 60) }}:{{ String(conGiay % 60).padStart(2, '0') }}.</p>
          <p v-else class="text-warning">Mã đã hết hạn — tạo mã mới.</p>
          <p class="text-xs text-muted">Điện thoại gửi hồ sơ qua Internet bằng tài khoản của bạn, vào địa bàn đang chọn; không cần cùng Wi-Fi.</p>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full justify-end gap-2">
          <UButton v-if="ghep?.lien_ket && conGiay > 0" label="Chép liên kết" :icon="bieuTuong('content_copy')" color="neutral" variant="ghost" @click="chepLienKet" />
          <UButton label="Tạo mã mới" color="neutral" variant="outline" @click="moGhep" />
          <UButton label="Xong" @click="ghep = null" />
        </div>
      </template>
    </UModal>
  </div>
</template>
