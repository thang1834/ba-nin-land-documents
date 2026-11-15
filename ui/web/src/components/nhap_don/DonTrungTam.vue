<script setup lang="ts">
// Trang Nhập đơn khi Nơi làm = Máy chủ trung tâm (15/11/2026, GĐ7): đơn ĐKĐĐ đã ký mà điện thoại Bá Nin Quét (lô đơn) gửi qua Internet
// vào máy chủ trung tâm (trung_tam/routers/don_dkdd.py — docs/may-chu-trung-tam.md mục 5m). Cột Theo ngày như trang trên máy; mỗi đơn:
// mở PDF đơn / CCCD (tải bằng fetch có Authorization rồi mở URL blob), Hủy; In cả ngày (một PDF in hai mặt do máy chủ ghép); Chuyển vào
// OCR đơn ĐKĐĐ (việc OCR mỗi thôn cho máy thợ). Tự cập nhật theo luồng sự kiện `don_dkdd`. 16/11/2026: form của trang (đặt trên danh
// sách này) Lưu lên máy chủ được; đơn có chữ ký điện thoại ký bù chờ ghép (POST /don/{id}/chu-ky-cho) → nút Ghép chữ ký: dựng lại đơn
// trên máy bằng dữ liệu đã lưu kèm chữ ký, giữ ngày lưu (/api/nhap-don/dung-don) rồi gọi /ky-bu. Họ tên, mã, thôn là dữ liệu: chỉ hiện
// bằng {{ }}.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import type { NoiLamDung } from '../../api/noi-lam'
import { thongBao } from '../../api/thong-bao'
import { layPhien, ngheSuKien, trungTam } from '../../api/trung-tam'
import { bieuTuong } from '../../bieu-tuong'
import { type MaGhep, nhanNgay } from '../tiep_nhan/trung-tam'
import { blobSangB64, type DungDon, taiTepLen } from './don-tt'

interface DonTt {
  id: number; ma: string; thon: string; ho_ten: string; mau: string; so_thua: number; ngay_luu: string; ky_bu_luc: string | null
  trang_thai: string; nguon: string; phien_ban: number; gio: string; co_chu_ky: boolean; co_gt: boolean
  tep: { don: string | null; cccd: string | null }
  chu_ky_cho: boolean; chu_ky_cho_boi: string
}
interface DsDon {
  hom_nay: string; ngay: string; cac_ngay: { ngay: string; so: number }[]; ds: DonTt[]
  tong: { don: number; thua: number; thieu_cccd: number; thieu_chu_ky: number; chua_chuyen: number }; su_kien_id: number
}

const props = defineProps<{ nl: NoiLamDung }>()
const emit = defineEmits<{ loi: [string] }>()
const ds = ref<DsDon | null>(null)
const ngay = ref('')
const dangGhi = ref(false)
const hoi = ref<'' | 'chuyen' | number>('')               // số = id đơn đang hỏi Hủy
const ghep = ref<MaGhep | null>(null)
const diaBan = computed(() => props.nl.tt.diaBanId)
const donHuy = computed(() => (typeof hoi.value === 'number' ? ds.value?.ds.find(d => d.id === hoi.value) ?? null : null))

function baoLoi(e: unknown) {
  const cau = e instanceof LoiApi ? e.loi : 'Máy chủ trung tâm báo lỗi — thử lại.'
  thongBao(cau, 'error')
  if (e instanceof LoiApi && (e.status === 0 || e.status === 401)) emit('loi', cau)
}

let lan = 0
async function nap() {
  if (diaBan.value == null) return
  const l = ++lan
  try {
    const d = await trungTam.get<DsDon>(`/api/v1/dia-ban/${diaBan.value}/don`, { ngay: ngay.value || undefined })
    if (l !== lan) return
    ds.value = d
    emit('loi', '')
    batNghe(d.su_kien_id)
  } catch (e) {
    if (l === lan) baoLoi(e)
  }
}
let dung: (() => void) | null = null
let hen: ReturnType<typeof setTimeout> | undefined
function batNghe(tu: number) {
  if (dung) return
  dung = ngheSuKien(tu, sk => {
    if (sk.doi_tuong !== 'don_dkdd' || sk.dia_ban_id !== diaBan.value) return
    clearTimeout(hen)
    hen = setTimeout(() => { void nap() }, 400)
  })
}
watch(diaBan, () => { dung?.(); dung = null; ds.value = null; ngay.value = ''; void nap() }, { immediate: true })
onBeforeUnmount(() => { dung?.(); clearTimeout(hen) })

function chonNgay(n: string) { ngay.value = n; void nap() }

/** Mở PDF (đơn / CCCD / In cả ngày) ở tab mới: tải bằng fetch (cần Authorization) rồi URL blob. */
async function moPdf(duong: string) {
  const tab = window.open('', '_blank')
  try {
    const url = URL.createObjectURL(await trungTam.blob(duong))
    if (tab) tab.location.href = url
    else window.location.assign(url)
    setTimeout(() => URL.revokeObjectURL(url), 120_000)
  } catch (e) {
    tab?.close()
    baoLoi(e)
  }
}

async function ghi(viec: () => Promise<unknown>, xong: string) {
  dangGhi.value = true
  try {
    await viec()
    thongBao(xong, 'success')
    await nap()
  } catch (e) { baoLoi(e) } finally { dangGhi.value = false }
}
function xacNhan() {
  const v = hoi.value
  hoi.value = ''
  if (v === 'chuyen' && ds.value) {
    void ghi(() => trungTam.post(`/api/v1/dia-ban/${diaBan.value}/don/chuyen`, { ngay: ds.value!.ngay }), 'Đã chuyển đơn vào OCR — máy thợ chạy Bước 4 đơn ĐKĐĐ')
  } else if (typeof v === 'number') {
    const d = ds.value?.ds.find(x => x.id === v)
    if (d) void ghi(() => trungTam.del(`/api/v1/don/${d.id}`, { phien_ban: d.phien_ban }), 'Đã hủy đơn')
  }
}
async function moGhep() {
  try {
    const p = await layPhien()
    ghep.value = await trungTam.post<MaGhep>('/api/v1/ma-ghep', { dia_ban_id: diaBan.value, goc: p?.may_chu })
  } catch (e) { baoLoi(e) }
}
// Ghép chữ ký điện thoại gửi (ký bù) vào đơn đã lưu: dựng lại đơn trên máy bằng dữ liệu đã lưu (form.than) kèm chữ ký, giữ ngày lưu
const dangGhep = ref<number | null>(null)
async function ghepChuKy(d: DonTt) {
  if (diaBan.value == null || dangGhep.value != null) return
  dangGhep.value = d.id
  try {
    const mot = await trungTam.get<{ form: { than?: { mau: string; du_lieu: unknown } }; phien_ban: number; ngay_luu: string; thon: string }>(`/api/v1/don/${d.id}`)
    if (!mot.form?.than) {
      thongBao('Đơn này không có dữ liệu form để dựng lại (đơn điện thoại gửi) — ký trong đơn trên điện thoại rồi gửi lại lô đơn.', 'error')
      return
    }
    const chuKy = await blobSangB64(await trungTam.blob(`/api/v1/don/${d.id}/tep/chu_ky_cho`))
    const r = await api.post<DungDon>('/api/nhap-don/dung-don', { ...mot.form.than, don_id: '', thon: mot.thon, ngay: mot.ngay_luu, chu_ky: chuKy })
    const sha = await taiTepLen(diaBan.value, { don: r.tep.don, chu_ky: r.tep.chu_ky })
    await trungTam.post(`/api/v1/don/${d.id}/ky-bu`, { phien_ban: mot.phien_ban, chu_ky: sha.chu_ky, don: sha.don })
    thongBao(`Đã ghép chữ ký vào đơn ${d.ma} — đơn giữ ngày lưu ${nhanNgay(mot.ngay_luu)}`, 'success')
    await nap()
  } catch (e) { baoLoi(e) } finally { dangGhep.value = null }
}
const TEN_MAU: Record<string, string> = { dat_o: 'Đất ở', nn1: 'NN 1 thửa', nnN: 'NN nhiều thửa' }
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="flex flex-wrap items-center gap-2 text-sm">
      <span>Đơn đã lưu trên máy chủ trung tâm — điện thoại gửi lô đơn, hoặc form ở trên bấm Lưu lên máy chủ. Ghép điện thoại để chụp CCCD,
        ký cho đơn đang nhập và ký bù.</span>
      <UButton label="Ghép điện thoại" :icon="bieuTuong('smartphone')" color="neutral" variant="outline" size="sm" class="ml-auto" @click="moGhep" />
    </div>
    <div class="grid gap-3" style="grid-template-columns: 11rem 1fr; min-height: 24rem">
      <div class="flex flex-col gap-0.5 rounded-md border border-[var(--ui-border)] p-2">
        <UButton v-for="n in ds?.cac_ngay ?? []" :key="n.ngay" :label="`${nhanNgay(n.ngay)} · ${n.so}`" size="sm" color="neutral"
                 :variant="n.ngay === ds?.ngay ? 'solid' : 'ghost'" @click="chonNgay(n.ngay)" />
      </div>
      <div class="flex flex-col gap-2 rounded-md border border-[var(--ui-border)] p-2">
        <div v-if="ds" class="flex flex-wrap items-center gap-2 text-sm">
          <span>{{ ds.tong.don }} đơn · {{ ds.tong.thua }} thửa · thiếu CCCD {{ ds.tong.thieu_cccd }} · chưa ký {{ ds.tong.thieu_chu_ky }}</span>
          <UButton label="In cả ngày" :icon="bieuTuong('print')" color="neutral" variant="outline" size="sm" class="ml-auto" :disabled="!ds.ds.length"
                   @click="moPdf(`/api/v1/dia-ban/${diaBan}/don/in?ngay=${ds.ngay}`)" />
          <UButton label="Chuyển vào OCR" :icon="bieuTuong('drive_file_move')" size="sm" :disabled="!ds.tong.chua_chuyen || dangGhi" @click="hoi = 'chuyen'" />
        </div>
        <p v-if="ds && !ds.ds.length" class="p-2 text-sm text-muted">Ngày này chưa có đơn nào.</p>
        <div v-for="d in ds?.ds ?? []" :key="d.id" class="flex flex-wrap items-center gap-2 border-b border-[var(--ui-border)] py-1.5 text-sm last:border-0">
          <span class="w-12 text-xs text-muted">{{ d.gio }}</span>
          <span class="w-36 font-mono">{{ d.ma }}</span>
          <span class="min-w-40 flex-1">{{ d.ho_ten || '(chưa có họ tên)' }} <span class="text-xs text-muted">· {{ d.thon }} · {{ TEN_MAU[d.mau] ?? d.mau }} · {{ d.so_thua }} thửa</span></span>
          <UBadge v-if="!d.co_chu_ky && !d.chu_ky_cho" label="chưa ký" color="warning" variant="subtle" size="sm" />
          <UButton v-if="d.chu_ky_cho" label="Ghép chữ ký" :icon="bieuTuong('edit')" size="xs" :loading="dangGhep === d.id" :disabled="dangGhep != null"
                   :title="`Chữ ký ${d.chu_ky_cho_boi || 'điện thoại'} gửi (ký bù) — dựng lại đơn kèm chữ ký, giữ ngày lưu`" @click="ghepChuKy(d)" />
          <UBadge v-if="!d.co_gt" label="thiếu CCCD" color="warning" variant="subtle" size="sm" />
          <UBadge v-if="d.ky_bu_luc" label="ký bù" color="neutral" variant="subtle" size="sm" />
          <UBadge v-if="d.trang_thai === 'da_chuyen'" label="đã chuyển" color="neutral" variant="subtle" size="sm" />
          <UButton v-if="d.tep.don" label="Đơn" :icon="bieuTuong('description')" color="neutral" variant="ghost" size="sm" @click="moPdf(`/api/v1/don/${d.id}/tep/don`)" />
          <UButton v-if="d.tep.cccd" label="CCCD" color="neutral" variant="ghost" size="sm" @click="moPdf(`/api/v1/don/${d.id}/tep/cccd`)" />
          <UButton v-if="d.trang_thai === 'da_luu'" :icon="bieuTuong('delete')" color="error" variant="ghost" size="sm" aria-label="Hủy đơn" @click="hoi = d.id" />
        </div>
      </div>
    </div>

    <UModal :open="hoi !== ''" :title="hoi === 'chuyen' ? 'Chuyển đơn vào OCR?' : 'Hủy đơn?'" :ui="{ content: 'max-w-md' }" @update:open="v => { if (!v) hoi = '' }">
      <template #body>
        <p v-if="hoi === 'chuyen'" class="text-sm">Chuyển {{ ds?.tong.chua_chuyen }} đơn đã lưu của ngày {{ ds ? nhanNgay(ds.ngay) : '' }} vào OCR đơn ĐKĐĐ — máy
          thợ tải đơn về thư mục đơn đã ký của từng thôn rồi chạy Bước 4.</p>
        <p v-else-if="donHuy" class="text-sm">Hủy đơn <code>{{ donHuy.ma }}</code> ({{ donHuy.ho_ten }})? File đơn vẫn giữ trên máy chủ.</p>
      </template>
      <template #footer>
        <div class="flex w-full justify-end gap-2">
          <UButton label="Thôi" color="neutral" variant="ghost" @click="hoi = ''" />
          <UButton :label="hoi === 'chuyen' ? 'Chuyển' : 'Hủy đơn'" :color="hoi === 'chuyen' ? 'primary' : 'error'" @click="xacNhan" />
        </div>
      </template>
    </UModal>
    <UModal :open="!!ghep" title="Ghép điện thoại với máy chủ trung tâm" :ui="{ content: 'max-w-sm' }" @update:open="v => { if (!v) ghep = null }">
      <template #body>
        <div v-if="ghep" class="flex flex-col items-center gap-3 text-sm">
          <img v-if="ghep.qr" :src="ghep.qr" alt="Mã QR ghép nối" class="size-56">
          <p>Trên điện thoại: Bá Nin Quét → Cài đặt → Máy chủ tiếp nhận Bá Nin → Ghép nối, quét mã này (dùng một lần, hạn 10 phút). Lô đơn gửi
            bằng nút máy chủ ở thanh trên của lô.</p>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full justify-end"><UButton label="Xong" @click="ghep = null" /></div>
      </template>
    </UModal>
  </div>
</template>
