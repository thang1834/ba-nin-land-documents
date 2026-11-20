<script setup lang="ts">
// Mục Hồ sơ của trang Điện thoại (TrangChup.vue — 19/11/2026, người dùng: iPhone chưa build được app Bá Nin Quét vì không có máy Mac,
// "mở thêm 1 cách kết nối và chạy trên web rồi gửi thông tin lên như khi trước"): chụp hồ sơ cho trang Tiếp nhận trên trình duyệt điện
// thoại, như trang điện thoại 8510 cũ và app Bá Nin Quét, gọi cùng tuyến của máy chủ trung tâm (trung_tam/routers/tiep_nhan.py):
// - Danh sách: ô Thôn (nhớ trên máy này), Hồ sơ mới, Chụp bổ sung hồ sơ đã Hoàn tất (của mọi điện thoại), hồ sơ hôm nay của tài khoản.
// - Một hồ sơ: mã (máy chủ đọc từ bìa sau khi gửi trang GCN 1; sửa tay được), hai nhóm GCN / GT — Chụp (máy ảnh, capture=environment) hoặc
//   Ảnh (chọn nhiều ảnh có sẵn, gửi lần lượt), chạm ảnh để Chụp lại / Xóa trang; Dùng GT của hồ sơ khác khi chưa có GT; Hoàn tất + hồ sơ
//   kế tiếp, Hoàn tất, Hủy hồ sơ; hồ sơ đã Hoàn tất chưa chuyển → Mở lại để chụp bổ sung.
// Trước khi gửi, mỗi ảnh được cắt trên máy như app Android (cat_anh/: GT → thẻ 1012 × 638, GCN → tờ giấy nắn ≤ 2500 px, không thấy →
// toàn ảnh ≤ 2500 px; hỏng → ảnh gốc). Mỗi ảnh gửi kèm `op` riêng: mất mạng gửi lại cùng op thì máy chủ trả trang đã nhận, không thêm trang trùng. Lệnh đổi hồ sơ gửi kèm
// `rev`; máy tính vừa đổi hồ sơ (409 du_lieu_doi) → nạp lại bản mới, báo làm lại. Ảnh xem trước tải bằng phiên (URL blob, không lưu).
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { thongBao } from '../../api/thong-bao'
import { trungTam } from '../../api/trung-tam'
import { phienWeb } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { CHO, type DsTt, duongAnhTrang, type HoSoTt, maHien, type TrangTt } from '../tiep_nhan/trung-tam'
import { anhDeGui } from './cat_anh/gui_anh'
import { cauDangGui, dongHoSo, guiLaiDuoc, khoaAnh, KHOA_THON_CHUP, trangNhom } from './chup'

type Loai = 'GCN' | 'GT'
interface HoSoKhac { id: number; ma: string | null; thon: string; so_trang: { GCN: number; GT: number }; thieu: string; thiet_bi: string
  cua_toi: boolean; gio: string }

const props = defineProps<{ diaBan: number }>()
const NHIP_MS = 5000
const KHOA_HO_SO = 'banin_chup_ho_so'
const NHOM: { loai: Loai; ten: string }[] = [{ loai: 'GCN', ten: 'GCN' }, { loai: 'GT', ten: 'GT (thẻ)' }]

const xem = ref<'ds' | 'ho_so' | 'bo_sung' | 'gt_khac'>('ds')
const ds = ref<HoSoTt[] | null>(null)
const dsThon = ref<string[]>([])
const thon = ref(doc(localStorage, KHOA_THON_CHUP) ?? '')
const hs = ref<HoSoTt | null>(null)
const khac = ref<HoSoKhac[] | null>(null)
const loiDs = ref('')
const dang = ref('')                                     // việc đang chạy (nhãn) — khóa các nút khác
const gui = ref<{ xong: number; tong: number; cat: boolean } | null>(null)
const suaMa = ref(false)
const oMa = ref('')
const hoiHuy = ref(false)
const anh = reactive<Record<number, { khoa: string; url: string }>>({})
const oTep = reactive<Record<string, HTMLInputElement | null>>({})
let thay: number | null = null                           // trang đang chụp lại (Chụp lại một ảnh)

const dangChup = computed(() => hs.value?.trang_thai === 'dang_chup')
const choChuyen = computed(() => !!hs.value && CHO.includes(hs.value.trang_thai))
const ban = computed(() => !!dang.value || !!gui.value)
const dsHien = computed(() => (ds.value ?? []).filter(h => h.trang_thai !== 'huy'))

function doc(kho: Storage, k: string) { try { return kho.getItem(k) } catch { return null } }
function ghi(kho: Storage, k: string, v: string | null) {
  try { if (v === null) kho.removeItem(k); else kho.setItem(k, v) } catch { /* trình duyệt chặn lưu */ }
}
watch(thon, v => ghi(localStorage, KHOA_THON_CHUP, v || null))

function baoLoi(e: unknown) {
  if (!phienWeb()) return                                // 401: trung-tam.ts đã bỏ phiên → TrangChup về màn quét mã
  if (e instanceof LoiApi && e.ma === 'du_lieu_doi' && e.than.hien_tai) {
    datHs(e.than.hien_tai as HoSoTt)
    thongBao('Hồ sơ vừa đổi ở máy khác — đã tải lại, làm lại thao tác.', 'warning')
    return
  }
  thongBao(e instanceof LoiApi ? e.loi : 'Không tới được máy chủ — kiểm mạng rồi thử lại.', 'error')
}
async function lam(viec: string, f: () => Promise<void>) {
  if (ban.value) return
  dang.value = viec
  try { await f() } catch (e) { baoLoi(e) } finally { dang.value = '' }
}

// ---------------------------------------------------------------------------------------------------- danh sách
async function napDs() {
  try {
    const r = await trungTam.get<DsTt>(`/api/v1/dia-ban/${props.diaBan}/tiep-nhan`, { cua_toi: 1 })
    ds.value = r.ho_so
    dsThon.value = r.thon
    if (!r.thon.includes(thon.value)) thon.value = r.thon[0] ?? ''
    loiDs.value = ''
  } catch (e) {
    if (phienWeb() && ds.value === null) loiDs.value = e instanceof LoiApi ? e.loi : 'Không tới được máy chủ — kiểm mạng rồi thử lại.'
  }
}

function veDs() {
  xem.value = 'ds'
  hs.value = null
  suaMa.value = false
  ghi(sessionStorage, KHOA_HO_SO, null)
  boAnh(new Set())
  void napDs()
}

// ---------------------------------------------------------------------------------------------------- một hồ sơ
function datHs(h: HoSoTt) {
  hs.value = h
  ghi(sessionStorage, KHOA_HO_SO, String(h.id))
  void napAnh(h)
}
async function moHs(id: number) {
  const h = await trungTam.get<HoSoTt>(`/api/v1/tiep-nhan/${id}`)
  xem.value = 'ho_so'
  suaMa.value = false
  datHs(h)
}
const taoMoi = (t = thon.value) => lam('tao', async () => {
  if (!t) throw new LoiApi(422, 'thieu_thon', 'Chọn thôn trước.')
  boAnh(new Set())
  await moHs((await trungTam.post<HoSoTt>(`/api/v1/dia-ban/${props.diaBan}/tiep-nhan`, { thon: t })).id)
})

function boAnh(con: Set<number>) {
  for (const k of Object.keys(anh).map(Number)) {
    if (con.has(k)) continue
    URL.revokeObjectURL(anh[k]!.url)
    delete anh[k]
  }
}
/** Ảnh xem trước (cạnh 320) của các trang chưa có / vừa xoay, nắn ở máy tính. */
async function napAnh(h: HoSoTt) {
  boAnh(new Set(h.trang.map(t => t.id)))
  for (const t of h.trang) {
    const k = khoaAnh(t)
    if (anh[t.id]?.khoa === k) continue
    try {
      const b = await trungTam.blob(duongAnhTrang(h.id, t, 320))
      if (hs.value?.id !== h.id) return
      const cu = anh[t.id]
      anh[t.id] = { khoa: k, url: URL.createObjectURL(b) }
      if (cu) URL.revokeObjectURL(cu.url)
    } catch { /* ảnh xem trước không tải được: ô trống, không chặn việc */ }
  }
}

function chup(loai: Loai, album = false, t: TrangTt | null = null) {
  thay = t?.id ?? null
  oTep[`${album ? 'album' : 'chup'}-${loai}`]?.click()
}
function chonTep(loai: Loai, e: Event) {
  const o = e.target as HTMLInputElement
  const tep = [...(o.files ?? [])]
  o.value = ''
  const t = thay
  thay = null
  if (tep.length) void guiAnh(loai, tep, t)
}
async function guiAnh(loai: Loai, tep: File[], thayId: number | null) {
  const h = hs.value
  if (!h || ban.value) return
  gui.value = { xong: 0, tong: tep.length, cat: false }
  try {
    for (const [i, f] of tep.entries()) {
      const op = crypto.randomUUID()
      gui.value.cat = true
      const a = await anhDeGui(f, loai)                   // cắt / thu nhỏ trên máy như app Android; hỏng thì gửi ảnh gốc
      gui.value.cat = false
      const form = () => {
        const d = new FormData()
        d.append('anh', a.anh, a.ten)
        d.append('loai', loai)
        d.append('op', op)
        if (thayId && i === 0) d.append('thay', String(thayId))
        return d
      }
      try {
        await trungTam.guiForm(`/api/v1/tiep-nhan/${h.id}/trang`, form())
      } catch (e) {
        if (!(e instanceof LoiApi && guiLaiDuoc(e.status))) throw e
        await new Promise(r => setTimeout(r, e.status ? 3000 : 1000))
        await trungTam.guiForm(`/api/v1/tiep-nhan/${h.id}/trang`, form())     // gửi lại cùng op: máy chủ không thêm trang trùng
      }
      gui.value.xong = i + 1
    }
    if (tep.length > 1) thongBao(`Đã gửi ${tep.length} ảnh ${loai}`, 'success')
  } catch (e) {
    baoLoi(e)
  } finally {
    gui.value = null
    try { await moHs(h.id) } catch (e) { baoLoi(e) }
  }
}
const xoaTrang = (t: TrangTt) => lam('xoa', async () => {
  const r = await trungTam.del<{ ho_so: HoSoTt }>(`/api/v1/tiep-nhan/${hs.value!.id}/trang/${t.id}`)
  datHs(r.ho_so)
})
const menuTrang = (t: TrangTt) => [[
  { label: 'Chụp lại', icon: bieuTuong('add_a_photo'), onSelect: () => chup(t.loai, false, t) },
  { label: 'Xóa trang', icon: bieuTuong('delete'), color: 'error' as const, onSelect: () => { void xoaTrang(t) } },
]]

function batSuaMa() {
  oMa.value = hs.value?.ma ?? hs.value?.ma_goi_y ?? ''
  suaMa.value = true
}
const luuMa = () => lam('ma', async () => {
  const ma = oMa.value.trim()
  if (!ma) throw new LoiApi(422, 'thieu_ma', 'Nhập mã hồ sơ.')
  datHs(await trungTam.put<HoSoTt>(`/api/v1/tiep-nhan/${hs.value!.id}/ma`, { ma, rev: hs.value!.rev, boi: 'dien_thoai' }))
  suaMa.value = false
})
const hoanTat = (keTiep: boolean) => lam('hoan_tat', async () => {
  const h = await trungTam.post<HoSoTt>(`/api/v1/tiep-nhan/${hs.value!.id}/hoan-tat`, { rev: hs.value!.rev })
  thongBao(`Đã hoàn tất ${h.ma ?? 'hồ sơ'}`, 'success')
  if (!keTiep) return veDs()
  boAnh(new Set())
  await moHs((await trungTam.post<HoSoTt>(`/api/v1/dia-ban/${props.diaBan}/tiep-nhan`, { thon: h.thon })).id)
})
const moLai = () => lam('mo_lai', async () => {
  datHs(await trungTam.post<HoSoTt>(`/api/v1/tiep-nhan/${hs.value!.id}/mo-lai`, { rev: hs.value!.rev }))
})
const huy = () => lam('huy', async () => {
  hoiHuy.value = false
  await trungTam.del(`/api/v1/tiep-nhan/${hs.value!.id}`)
  thongBao('Đã hủy hồ sơ', 'info')
  veDs()
})

// ---------------------------------------------------------------------------------------------------- chụp bổ sung, GT của hồ sơ khác
const moBoSung = () => lam('bo_sung', async () => {
  khac.value = null
  xem.value = 'bo_sung'
  khac.value = (await trungTam.get<{ ho_so: HoSoKhac[] }>(`/api/v1/dia-ban/${props.diaBan}/tiep-nhan/bo-sung`)).ho_so
})
const chonBoSung = (k: HoSoKhac) => lam('mo_lai', async () => {
  await trungTam.post(`/api/v1/tiep-nhan/${k.id}/mo-lai`, {})
  boAnh(new Set())
  await moHs(k.id)
})
const moGtKhac = () => lam('gt_khac', async () => {
  khac.value = null
  xem.value = 'gt_khac'
  khac.value = (await trungTam.get<{ ho_so: HoSoKhac[] }>(`/api/v1/tiep-nhan/${hs.value!.id}/nguon-gt`)).ho_so
})
const chonGt = (k: HoSoKhac) => lam('gt_khac', async () => {
  xem.value = 'ho_so'
  datHs(await trungTam.post<HoSoTt>(`/api/v1/tiep-nhan/${hs.value!.id}/gt-tu/${k.id}`, { rev: hs.value!.rev }))
  thongBao(`Đã dùng GT của ${k.ma ?? 'hồ sơ khác'}`, 'success')
})
const dongKhac = (k: HoSoKhac) =>
  [k.thon, `GCN ${k.so_trang.GCN} · GT ${k.so_trang.GT}`, k.cua_toi ? 'máy này' : k.thiet_bi, k.gio].filter(Boolean).join(' · ')

// ---------------------------------------------------------------------------------------------------- tự cập nhật
let hen: ReturnType<typeof setInterval> | null = null
async function capNhat() {
  if (document.visibilityState !== 'visible' || ban.value || suaMa.value) return
  if (xem.value === 'ds') return napDs()
  if (xem.value === 'ho_so' && hs.value) {
    try {
      const h = await trungTam.get<HoSoTt>(`/api/v1/tiep-nhan/${hs.value.id}`)
      if (hs.value?.id === h.id && !ban.value) datHs(h)
    } catch { /* lượt sau thử lại */ }
  }
}
const khiHien = () => { void capNhat() }

onMounted(async () => {
  await napDs()
  const id = Number(doc(sessionStorage, KHOA_HO_SO))
  if (id) {
    try { await moHs(id) } catch { ghi(sessionStorage, KHOA_HO_SO, null) }
  }
  hen = setInterval(() => { void capNhat() }, NHIP_MS)
  document.addEventListener('visibilitychange', khiHien)
})
onBeforeUnmount(() => {
  if (hen) clearInterval(hen)
  document.removeEventListener('visibilitychange', khiHien)
  boAnh(new Set())
})
</script>

<template>
  <div class="flex flex-col gap-3">
    <!-- ======================================================================================= danh sách -->
    <template v-if="xem === 'ds'">
      <p v-if="loiDs" class="text-sm text-[var(--ui-error)]">{{ loiDs }}</p>
      <UFormField label="Thôn">
        <USelect v-model="thon" :items="dsThon" placeholder="Chọn thôn" size="lg" class="w-full" />
      </UFormField>
      <UButton label="Hồ sơ mới" :icon="bieuTuong('add')" size="xl" block :loading="dang === 'tao'" :disabled="ban || !thon"
               @click="taoMoi()" />
      <UButton label="Chụp bổ sung hồ sơ đã Hoàn tất" :icon="bieuTuong('add_a_photo')" color="neutral" variant="outline" size="lg" block
               :disabled="ban" @click="moBoSung" />
      <h2 class="mt-2 text-sm font-semibold">Hồ sơ hôm nay</h2>
      <div v-if="ds === null && !loiDs" class="flex flex-col gap-2">
        <USkeleton v-for="i in 3" :key="i" class="h-14 w-full" />
      </div>
      <p v-else-if="!dsHien.length" class="text-sm text-[var(--ui-text-muted)]">Chưa có hồ sơ nào hôm nay.</p>
      <UButton v-for="h in dsHien" :key="h.id" color="neutral" variant="outline" size="lg" block class="justify-start text-left"
               :disabled="ban" @click="lam('mo', () => moHs(h.id))">
        <span class="min-w-0 flex-1">
          <b class="block truncate">{{ maHien(h) }}</b>
          <span class="block truncate text-xs text-[var(--ui-text-muted)]">{{ dongHoSo(h) }}</span>
        </span>
      </UButton>
    </template>

    <!-- ======================================================================================= chụp bổ sung / GT hồ sơ khác -->
    <template v-else-if="xem === 'bo_sung' || xem === 'gt_khac'">
      <div class="flex items-center gap-2">
        <UButton :icon="bieuTuong('arrow_back')" color="neutral" variant="ghost" aria-label="Quay lại"
                 @click="xem === 'bo_sung' ? veDs() : (xem = 'ho_so')" />
        <h2 class="text-base font-semibold">{{ xem === 'bo_sung' ? 'Chụp bổ sung' : 'Dùng GT của hồ sơ khác' }}</h2>
      </div>
      <p class="text-sm text-[var(--ui-text-muted)]">
        {{ xem === 'bo_sung' ? 'Hồ sơ hôm nay đã Hoàn tất mà chưa chuyển, của mọi điện thoại. Chạm hồ sơ cần chụp thêm hoặc chụp lại.'
          : 'Chọn hồ sơ hôm nay của cùng chủ — các trang GT của hồ sơ đó được chép sang hồ sơ này.' }}
      </p>
      <div v-if="khac === null" class="flex flex-col gap-2">
        <USkeleton v-for="i in 3" :key="i" class="h-14 w-full" />
      </div>
      <p v-else-if="!khac.length" class="text-sm text-[var(--ui-text-muted)]">
        {{ xem === 'bo_sung' ? 'Hôm nay chưa có hồ sơ nào đã Hoàn tất mà chưa chuyển.' : 'Hôm nay chưa có hồ sơ nào khác đã chụp GT.' }}
      </p>
      <UButton v-for="k in khac ?? []" :key="k.id" color="neutral" variant="outline" size="lg" block class="justify-start text-left"
               :disabled="ban" @click="xem === 'bo_sung' ? chonBoSung(k) : chonGt(k)">
        <span class="min-w-0 flex-1">
          <b class="block truncate">{{ k.ma || 'Chưa có mã' }}</b>
          <span class="block truncate text-xs text-[var(--ui-text-muted)]">{{ dongKhac(k) }}</span>
          <span v-if="xem === 'bo_sung' && k.thieu" class="block text-xs text-[var(--ui-warning)]">{{ k.thieu }}</span>
        </span>
      </UButton>
    </template>

    <!-- ======================================================================================= một hồ sơ -->
    <template v-else-if="hs">
      <div class="flex items-center gap-2">
        <UButton :icon="bieuTuong('arrow_back')" color="neutral" variant="ghost" aria-label="Về danh sách" :disabled="ban" @click="veDs" />
        <span class="min-w-0 flex-1 truncate text-sm text-[var(--ui-text-muted)]">{{ hs.thon }}</span>
        <UBadge :label="hs.ten_trang_thai" :color="dangChup ? 'neutral' : choChuyen ? 'success' : 'neutral'" variant="subtle" />
      </div>

      <UCard :ui="{ body: 'p-3 sm:p-3' }">
        <div class="text-xs text-[var(--ui-text-muted)]">Mã hồ sơ</div>
        <form v-if="suaMa" class="mt-1 flex gap-2" @submit.prevent="luuMa">
          <UInput v-model="oMa" placeholder="Ví dụ: AA 00305474" size="lg" class="flex-1" autofocus
                  :ui="{ base: 'uppercase' }" autocapitalize="characters" />
          <UButton type="submit" label="Lưu" size="lg" :loading="dang === 'ma'" />
          <UButton label="Thôi" color="neutral" variant="ghost" size="lg" @click="suaMa = false" />
        </form>
        <div v-else class="mt-1 flex items-center gap-2">
          <b class="min-w-0 flex-1 truncate text-lg" :class="{ 'text-[var(--ui-text-muted)]': !hs.ma }">{{ maHien(hs) }}</b>
          <UButton v-if="hs.trang_thai !== 'da_chuyen' && hs.trang_thai !== 'huy'" :label="hs.ma ? 'Sửa mã' : 'Nhập mã'"
                   :icon="bieuTuong('edit')" color="neutral" variant="outline" :disabled="ban" @click="batSuaMa" />
        </div>
        <p v-if="!hs.ma && hs.ma_goi_y && !suaMa" class="mt-1 text-xs text-[var(--ui-text-muted)]">Máy đọc được: {{ hs.ma_goi_y }}</p>
        <p v-if="hs.can_kiem && hs.ly_do_kiem" class="mt-1 text-xs text-[var(--ui-warning)]">{{ hs.ly_do_kiem }}</p>
        <p v-if="hs.thieu" class="mt-1 text-xs text-[var(--ui-warning)]">{{ hs.thieu }}</p>
      </UCard>

      <UCard v-for="n in NHOM" :key="n.loai" :ui="{ body: 'p-3 sm:p-3' }">
        <div class="flex items-center gap-2">
          <h2 class="flex-1 font-semibold">{{ n.ten }} <span class="font-normal text-[var(--ui-text-muted)]">· {{ hs.so_trang[n.loai] }} trang</span></h2>
          <template v-if="dangChup">
            <UButton label="Ảnh" :icon="bieuTuong('upload')" color="neutral" variant="outline" :disabled="ban" @click="chup(n.loai, true)" />
            <UButton label="Chụp" :icon="bieuTuong('add_a_photo')" size="lg" :disabled="ban" @click="chup(n.loai)" />
          </template>
        </div>
        <div v-if="trangNhom(hs, n.loai).length" class="tn-dt__luoi">
          <UDropdownMenu v-for="t in trangNhom(hs, n.loai)" :key="t.id" :items="menuTrang(t)" :disabled="!dangChup || ban">
            <UButton color="neutral" variant="outline" class="tn-dt__o" :aria-label="`${n.ten} trang ${t.stt}`">
              <img v-if="anh[t.id]" :src="anh[t.id]!.url" alt="">
              <span class="tn-dt__so">{{ t.stt }}</span>
              <UIcon v-if="t.canh_bao.length" :name="bieuTuong('warning')" class="tn-dt__canh text-[var(--ui-warning)]" />
            </UButton>
          </UDropdownMenu>
        </div>
        <template v-for="t in trangNhom(hs, n.loai)" :key="`c${t.id}`">
          <p v-for="(c, i) in t.canh_bao" :key="i" class="mt-1 text-xs text-[var(--ui-warning)]">Trang {{ t.stt }}: {{ c }}</p>
        </template>
        <UButton v-if="n.loai === 'GT' && dangChup && !hs.so_trang.GT" label="Dùng GT của hồ sơ khác" color="neutral" variant="link"
                 class="mt-1 px-0" :disabled="ban" @click="moGtKhac" />
        <input :ref="el => { oTep[`chup-${n.loai}`] = el as HTMLInputElement | null }" type="file" accept="image/jpeg,image/png"
               capture="environment" class="hidden" @change="chonTep(n.loai, $event)">
        <input :ref="el => { oTep[`album-${n.loai}`] = el as HTMLInputElement | null }" type="file" accept="image/jpeg,image/png" multiple
               class="hidden" @change="chonTep(n.loai, $event)">
      </UCard>

      <p v-if="gui" class="text-sm" role="status">{{ cauDangGui(gui.xong, gui.tong, gui.cat) }}</p>

      <div v-if="dangChup" class="flex flex-col gap-2">
        <UButton label="Hoàn tất + hồ sơ kế tiếp" :icon="bieuTuong('arrow_forward')" size="xl" block :loading="dang === 'hoan_tat'"
                 :disabled="ban" @click="hoanTat(true)" />
        <div class="flex gap-2">
          <UButton label="Hoàn tất" :icon="bieuTuong('check_circle')" color="neutral" variant="outline" size="lg" block :disabled="ban"
                   @click="hoanTat(false)" />
          <UButton label="Hủy hồ sơ" :icon="bieuTuong('delete')" color="error" variant="ghost" size="lg" block :disabled="ban"
                   @click="hoiHuy = true" />
        </div>
      </div>
      <UButton v-else-if="choChuyen" label="Mở lại để chụp bổ sung" :icon="bieuTuong('add_a_photo')" color="neutral" variant="outline"
               size="lg" block :loading="dang === 'mo_lai'" :disabled="ban" @click="moLai" />
      <p v-else class="text-sm text-[var(--ui-text-muted)]">Hồ sơ {{ hs.ten_trang_thai.toLowerCase() }} — không chụp thêm được.</p>
    </template>

    <UModal v-model:open="hoiHuy" title="Hủy hồ sơ này?" :ui="{ content: 'max-w-sm' }">
      <template #body>
        <p class="text-sm">Hồ sơ {{ hs ? maHien(hs) : '' }} và các trang đã chụp không còn trong danh sách Tiếp nhận.</p>
      </template>
      <template #footer>
        <div class="flex w-full justify-end gap-2">
          <UButton label="Thôi" color="neutral" variant="ghost" @click="hoiHuy = false" />
          <UButton label="Hủy hồ sơ" color="error" :loading="dang === 'huy'" @click="huy" />
        </div>
      </template>
    </UModal>
  </div>
</template>

<style scoped>
.tn-dt__luoi { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin-top: 8px; }
.tn-dt__o { position: relative; display: block; width: 100%; aspect-ratio: 3 / 4; padding: 0; overflow: hidden; border-radius: 6px;
  background: var(--ui-bg-muted); touch-action: manipulation; }
.tn-dt__o img { width: 100%; height: 100%; object-fit: cover; }
.tn-dt__so { position: absolute; left: 4px; top: 4px; min-width: 20px; padding: 0 5px; border-radius: 10px; background: rgb(0 0 0 / 0.6);
  color: #fff; font-size: 12px; line-height: 20px; }
.tn-dt__canh { position: absolute; right: 4px; top: 4px; width: 20px; height: 20px; }
</style>
