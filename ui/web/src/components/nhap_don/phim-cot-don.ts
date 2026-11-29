// Phím của cột đơn đã lưu ở trang Nhập đơn (DonDaLuu — trên máy, DonTrungTam — máy chủ trung tâm), 18/11/2026: ↑ ↓ giữa ô tìm và các
// hàng đơn (phim-nhap.ts: phimCotDon — trang gắn `phimCot` vào keydown của khung cột), Enter mở đơn (UListbox tự nhận); `/` khi không
// đang gõ trong ô → vào ô tìm "Tìm mã, họ tên" (cột đang thu gọn thì mở ra trước). Khai ở hộp Phím tắt nhóm "Đơn đã lưu".
import type { Ref } from 'vue'
import { defineShortcuts } from '@nuxt/ui/composables'
import { usePhimTrang } from '../../api/phim-trang'
import { PHIM_NHAP_DON_DA_LUU as K } from '../../api/bang-phim'
import { phimCotDon } from './phim-nhap'

export function usePhimCotDon(khung: Readonly<Ref<HTMLElement | null | undefined>>, moCot: () => Promise<unknown>) {
  async function vaoTim() {
    if (document.querySelector('[role="dialog"], [role="alertdialog"]')) return
    await moCot()
    const o = khung.value?.querySelector<HTMLInputElement>('.dl-tim input')
    o?.focus()
    o?.select()
  }
  defineShortcuts({ [K.tim.join('_')]: () => { void vaoTim() } })
  usePhimTrang(() => [
    { nhan: 'Vào ô tìm đơn đã lưu', kbds: K.tim, nhom: 'Đơn đã lưu' },
    { nhan: 'Đơn trên / đơn dưới', kbds: K.len_xuong, nhom: 'Đơn đã lưu' },
    { nhan: 'Mở đơn đang chọn', kbds: K.mo, nhom: 'Đơn đã lưu' },
  ])
  return { phimCot: (e: KeyboardEvent) => { if (khung.value) phimCotDon(e, khung.value) } }
}
