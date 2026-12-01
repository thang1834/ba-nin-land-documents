# Nâng Nuxt UI 4.12.0 → 4.13.1 và chuyển hết sang component chuẩn

Kế hoạch lập ngày 28/11/2026 theo yêu cầu của người dùng: "nuxt UI ra v4.13.1 rồi, chúng ta dùng các component chuẩn nuxt 4 nhé không dùng nuxt 3 đâu, cập nhật tài liệu và lên plan chuyển đổi". Đi cùng [quy-uoc.md](quy-uoc.md) mục 3.2 (quy tắc thành phần), [docs/giao-dien.md](../giao-dien.md) mục 1 (ngoại lệ đang có hiệu lực) và [docs/ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) VH-5, PC-10, UX-4, UX-9.

## 0. "Chuẩn Nuxt 4" nghĩa là gì trong dự án này

- `ui/web` là SPA **Vue 3.5 + Vite 8**, gắn **Nuxt UI v4** qua plugin Vite (`ui()` của `@nuxt/ui/vite`, `app.use(ui)` của `@nuxt/ui/vue-plugin`). Dự án **không dùng framework Nuxt** (không Nuxt 3, không Nuxt 4, không `nuxt.config.ts`, không `app.config.ts` của Nuxt) và không định chuyển sang framework đó.
- Vì thế "dùng component chuẩn Nuxt 4" được hiểu là: **chỉ dùng component / composable / API của Nuxt UI v4, bản mới nhất đã qua tuổi tối thiểu** (từ 30/11/2026 là 4.13.1), không dùng tên hay cách viết của Nuxt UI v2 / v3, và không tự dựng lại thứ Nuxt UI v4 đã có.
- Rà ngày 28/11/2026 trên `origin/main` (`e8dc07e9`): **không còn mẫu API của Nuxt UI v2 / v3** — không `UButtonGroup`, `UDivider`, `UDropdown`, `UNotification`, `UFormGroup`, `UVerticalNavigation`, `UPageMarquee`; không prop `options` / `option-attribute` / `value-attribute` / `prevent-close` / `timeout` / `color="gray"`; mục menu dùng `onSelect`, hộp dùng `v-model:open`, nhóm ô dùng `UFieldGroup`. Không còn `alert` / `confirm` / `prompt` của trình duyệt (test `tests/hoi-roi-trang.test.ts`). Việc còn lại là **(a) nâng bản** và **(b) thay các chỗ tự dựng** ở mục 3.

## 1. Thay đổi 4.12.0 → 4.13.1 ảnh hưởng tới mã

Nguồn: [ghi chú phát hành](https://github.com/nuxt/ui/releases) 4.12.1 (16/11), 4.12.2 (16/11), 4.13.0 (18/11), 4.13.1 (23/11/2026); `npm view @nuxt/ui@4.13.1 dependencies peerDependencies`.

### 1.1 Không có thay đổi phá vỡ

Không bản nào trong bốn bản có mục *breaking*. Peer không đổi: `tailwindcss ^4`, `vue-router ^4.5.0 || ^5`, `@tanstack/charts ^1` (dự án ghim 1.5.0), `typescript ^5.6.3 || ^6 || ^7`. Thêm một peer **tùy chọn** `eslint-plugin-better-tailwindcss ^4.10` (chỉ cần khi bật cấu hình ESLint — mục 1.4).

Hai chỗ đổi hành vi cần biết:

| Bản | Đổi | Ảnh hưởng tới dự án |
|---|---|---|
| 4.12.1 / 4.12.2 | Vá [GHSA-x9jw-j844-v24h](https://github.com/nuxt/ui/security/advisories/GHSA-x9jw-j844-v24h): prop `as` không phải tên thẻ thuần, `as` là `script` / `iframe`, hay đối tượng `{ template }` / VNode giả → vẽ phần tử mặc định | Lỗ hổng chỉ chạm ứng dụng **vẽ markdown phía máy chủ (SSR)** từ nội dung người dùng / LLM qua `comark`, `@nuxtjs/mdc`, `@nuxt/content` — dự án là SPA, không SSR, markdown qua `markdown-it` `html: false` (`SafeMarkdown.vue`). Mã chỉ dùng `as="span"` (5 chỗ) và `as="section"` (2 chỗ): không bị đổi. Vẫn nên nâng vì là bản vá |
| 4.13.0 | `utils.compare` chỉ coi `null` bằng `null` | Ô chọn (`USelect`, `USelectMenu`, `UInputMenu`) so giá trị đang chọn bằng hàm này. Dự án đã tránh giá trị rỗng / `null` trong ô chọn (dùng giá trị canh như `KHONG_CHON` — [quy-uoc.md](quy-uoc.md) mục 6, dòng C1); khi nâng vẫn soát các ô chọn có thể nhận `null` / `undefined` |

### 1.2 Sửa lỗi có lợi trực tiếp (component dự án đang dùng)

Đếm ngày 28/11/2026 bằng `grep -rhoE "<U[A-Z][A-Za-z]+" ui/web/src | sort | uniq -c`: 44 loại component, nhiều nhất `UButton` 355, `UTooltip` 132, `UAlert` 110, `UInput` 70, `USelect` 63, `UFormField` 50, `UBadge` 46, `UModal` 44, `UEmpty` 40, `UIcon` 40.

| Sửa ở 4.13.0 / 4.13.1 | Chỗ dùng trong dự án |
|---|---|
| **Table**: không vẽ lại các dòng ảo hóa mỗi lần cuộn (#7231); ẩn khung trống khi đang nạp (#7360); `aria-busy` khi nạp; nhận mảng `readonly` ở `data` | `EditableGrid.vue` (UTable `virtualize`, lưới Sổ theo dõi) — đo lại theo PC-10; `BangDuLieu.vue` (`loading` + slot `#empty`: khung "Không có dòng nào" không còn nháy lúc đang nạp) |
| **defineShortcuts**: chuỗi phím không phân biệt hoa / thường (#7229) | phím `g`-chữ sang trang (`AppShell.vue`, `CHU_TRANG`) — bật Caps Lock vẫn chạy; liên quan UX-4 |
| **Select / SelectMenu / InputMenu**: slot của nút mở nhận `item` (#7437); SelectMenu xóa ô tìm khi chọn lại mục đang chọn; InputMenu không đưa nhãn đã chọn vào ô tìm (#7404) | `USelect` 63, `USelectMenu` 6, `UInputMenu` 3 chỗ — thử lại ô chọn có tìm |
| **Toaster**: mở chồng thông báo khi tiêu điểm bàn phím vào (#7279); **useToast** có `promise` (#7383) | `api/thong-bao.ts` — `promise` dùng được cho "Đang lưu…" → "Đã lưu" nếu sau này cần, không bắt buộc |
| **Checkbox / Switch**: mở tooltip / popover khi rê vào nhãn (#7225); Switch giãn nút khi bấm (#7343, chỉ hình) | `UCheckbox` 16, `USwitch` 6 |
| **ContextMenu / DropdownMenu**: slot `item` nhận `active` (#7349); `aria-expanded` ở nút mở menu và thanh bên (#7457) | `UContextMenu` 10 (lưới thửa, danh sách đơn), `UDropdownMenu` 11 |
| **CommandPalette**: prop `ignoreFilter` (#7224), lọc cả các khung con (#7451), ẩn viền tiêu điểm (#7420) | Bảng lệnh Ctrl K (`AppShell.vue`) — tìm không dấu đang tự làm bằng khóa `khong_dau`; `ignoreFilter` cho phép lọc hẳn bằng `khongDau` của dự án |
| **Chart**: hoạt ảnh khi dữ liệu đổi (#7234) | `BieuDo.vue` — kiểm khối `prefers-reduced-motion` cuối `main.css` có tắt được hoạt ảnh này không (UX-3) |
| **Calendar / Stepper / Listbox / Carousel / Chat…** | Dự án không dùng — bỏ qua |

### 1.3 Component mới

| Mới | Dùng ở đâu trong dự án |
|---|---|
| **`UToggle`**, **`UToggleGroup`** (4.13.0; nhận prop của `UButton`, thêm `active-color` / `active-variant`; `type="single"` / `"multiple"`) | Thay các nhóm nút bấm-giữ tự dựng: Nam / Nữ và bốn nút Trạng thái của form Rà soát OCR (`FormDong.vue`), nút gạt Năm / Ngày của Nhập đơn (`nhap_don.vue`). Lưu ý: `type="single"` của Reka cho bấm lại để **bỏ chọn** (giá trị về `null`) — chỗ bắt buộc luôn có một giá trị phải chặn `null` ở `@update:model-value` |
| `UChatAttachment`, `v-model:files` / `v-model:queue` của `UChatPrompt` | Không dùng |
| Cấu hình ESLint `@nuxt/ui/eslint` | Xem 1.4 |

### 1.4 Phụ thuộc kéo theo

`reka-ui` giữ 2.11.0 (cùng lớp nguyên thủy — rủi ro thấp). Đổi đáng để ý: `@nuxt/fonts` ^0.14.0 → **^1.2.0** (bản chính mới; plugin Vite của Nuxt UI ép `fonts: false` nên không chạy trong SPA — [00-cong-nghe.md](00-cong-nghe.md) mục phông — kiểm lại sau khi nâng), `@nuxt/icon` → ^2.6.3, `motion-v` → ^2.13.0, `@tanstack/vue-virtual` → ^3.13.52, `tailwind-variants` ghim cứng 3.2.2. Các gói kéo theo đều đã phát hành trước 23/11/2026, qua 7 ngày cùng lúc với 4.13.1.

Cấu hình ESLint của 4.13 (bắt lớp Tailwind lệch chủ đề, như `text-gray-500` thay vì `text-muted`) cần thêm ESLint + `eslint-plugin-better-tailwindcss` — **đã thêm** 29/11/2026 sau khi người dùng chốt có (câu hỏi 5): `npm run lint`, nằm trong `npm run check` ([quy-uoc.md](quy-uoc.md) mục 2.1).

## 2. Thời điểm và cách nâng

- Tuổi tối thiểu 7 ngày khi nâng bản (BM-4): 4.13.1 phát hành 23/11/2026 → **nâng từ 30/11/2026**. PR này (28/11) chỉ lập kế hoạch, không đổi `package.json`.
- Lệnh (trong `ui/web` của worktree riêng, nhánh `claude/nuxt-ui-4-13-1`):
  ```powershell
  npm ci
  npm install --save-exact @nuxt/ui@4.13.1
  npm approve-scripts --allow-scripts-pending   # chỉ xem; gói mới có script cài thì xét rồi duyệt trong cùng PR
  npm run check                                  # dựng + vue-tsc + Vitest
  git checkout -- dist                           # npm run build ghi dist — không commit dist trong PR
  ```
- Sau `npm run check` xanh: chạy `npm run dev` (proxy `/api` sang `python -m trung_tam`, cổng 8600) và thử tay các trang có bảng lớn, ô chọn có tìm, Ctrl K, `g`-chữ, thông báo nổi; Playwright 1920 px và cỡ điện thoại (375 px) cho trang Chụp. Đo lại cuộn lưới Sổ theo dõi và Rà soát (PC-10), ghi số trước / sau vào mô tả PR.
- **Quay về**: `git revert -m 1 <commit gộp>` của PR nâng bản (trả `package.json` + `package-lock.json` về `"@nuxt/ui": "4.12.0"`), `npm ci`; workflow *Dựng dist* dựng lại `dist`. Muốn giữ bản vá mà bỏ 4.13 thì ghim `4.12.2` (cùng dòng 4.12, chỉ có bản vá `as`). Các PR chuyển đổi ở mục 4 không dùng `UToggle` / `UToggleGroup` vẫn chạy được trên 4.12.x; PR dùng hai component đó phải trả về cách cũ nếu lùi bản.

## 3. Bảng rà chỗ tự dựng (28/11/2026, `origin/main` `e8dc07e9`, đối chiếu lại sau #814 ở `d678b452`)

Đếm bằng grep trên `ui/web/src/**/*.vue` (thẻ mở trên một dòng). "Đổi" = nên thay bằng component chuẩn; "Giữ" = ngoại lệ có lý do, ghi vào [giao-dien.md](../giao-dien.md) mục 1. Công sức: S ≤ nửa ngày, M 1–2 ngày, L > 2 ngày.

### 3.1 Tổng theo nhóm

| Nhóm | Tìm được | Đổi | Giữ |
|---|---|---|---|
| `<table>` thuần | 7 thẻ / 5 file (+ `UTable` thẳng ở 2 file chung) | 0 | 7 — đã khai `GIU_RIENG` của `tests/bang-du-lieu.test.ts` |
| `<button>` thuần | 19 | 14 | 5 |
| `<input>` thuần | 26 | 6 | 20 |
| `<select>` thuần | 1 | 0 | 1 |
| `<details>` | 2 | 2 | 0 |
| Lớp phủ `role="dialog"` tự dựng | 1 | chờ chốt (câu hỏi 2) | — |
| `<hr>` | 1 | 1 | 0 |
| Nhãn `<label>` bọc ô (thay vì `UFormField`) | 44 | 37 (+1 bỏ cùng D10) | 5 (nhãn chọn tệp của Nhập đơn) — ô form Rà soát `FormDong.vue` đã sang `UFormField` (C3, 28/11/2026) |
| Gợi ý bằng thuộc tính `title` trên thẻ thuần | khoảng 58 | khoảng 30 | khoảng 28 (ô lưới, dòng danh sách) |
| Ô chọn gõ được tự viết `OChon.vue` | 1 component, dùng ở Nhập đơn, Rà soát OCR | form + lưới thửa Nhập đơn → `UInputMenu` (T2, 29/11/2026) | lưới Bảng Rà soát OCR (`OChonLuoi.vue`) |
| `alert` / `confirm` / `prompt`, API Nuxt UI v2 / v3 | 0 | — | — |

### 3.2 Chi tiết — đổi

| # | File : dòng | Hiện tại | Thay bằng | Công sức | Rủi ro |
|---|---|---|---|---|---|
| D1 | `components/chung/ImageViewer.vue:340-351` | 7 `<button>` thanh công cụ ảnh (◀ ▶ ⟳ 📍 ⛶, loại trang, Văn bản) + `title` | `UButton` (biểu tượng từ `bieu-tuong.ts`, `size="xs"`, `variant="ghost"`) + `UTooltip` kèm `UKbd` (← → R T F) | M | vừa — khung ảnh tự bắt phím khi giữ tiêu điểm; nút không được lấy tiêu điểm khỏi khung (giữ `tabindex`), test `image-viewer*.test.ts` |
| D2 | `components/chung/bang/BangDuLieu.vue:294` | `<button>` tiêu đề cột để sắp | `UButton variant="ghost" color="neutral"` (đúng mẫu sắp xếp trong tài liệu `UTable`) | S | thấp — giữ mũi tên `sap_tang` / `sap_giam`, `aria-label` |
| D3 | `components/chung/EditableGrid.vue:189` | `<button>` sắp cột | như D2 | S | thấp |
| D4 | `components/so_theo_doi/TongHopThon.vue:39` | `<button class="gtdd-o-thieu">` trong ô bảng | `UButton variant="link" size="xs"` | S | thấp |
| D5 | `pages/so_theo_doi.vue:513` | `<button class="gtdd-o-mo">Xem</button>` trong ô lưới | `UButton size="xs" variant="outline" color="neutral"` | S | thấp — lưới ảo hóa, nút nhẹ |
| D6 | `pages/nhap_don.vue:1222` | `<button>×</button>` bỏ thẻ loại đất | `UButton` biểu tượng `close`, `size="xs"`, `variant="link"`, giữ `tabindex="-1"` | S | thấp  **Đã làm ở C4** |
| D7 | `components/ra_soat_ocr/FormDong.vue:94-97` | nhóm `role="radio"` Nam / Nữ tự dựng | `UToggleGroup type="single"` (cần 4.13) — **đã làm (C3)**; giữ hành vi cũ: bấm lại thì bỏ chọn (về rỗng = giữ giá trị cũ khi Lưu) | S | vừa — "chưa chọn = giữ giá trị cũ" |
| D8 | `components/ra_soat_ocr/FormDong.vue:105-109` | bốn nút Trạng thái `role="radio"`, màu nền riêng từng trạng thái, `Alt+1…4` | `UToggleGroup type="single"` + lớp màu từng mục qua `ui.item` / slot | M | vừa — màu riêng từng trạng thái, chặn bỏ chọn, phím `Alt+số` giữ nguyên |
| D9 | `components/ra_soat_ocr/FormDong.vue:88, 91, 98, 101, 112` | 5 `<input>` thuần (ngày, J, C khóa, ô thường, Ghi chú) | `UInput` (ô ngày `type="date"` như Nhập đơn; ô khóa `disabled`) | M | vừa — gõ nhanh, Enter sang ô kế, sự kiện `tieu-diem`; đo lại độ trễ gõ |
| D10 | `pages/nhap_don.vue:1234-1238` | nút gạt Năm / Ngày bằng `<input type="radio">` | `UToggleGroup type="single"` (cần 4.13) hoặc `URadioGroup` | S | thấp — thứ tự Tab ô → nút gạt → ô kế giữ như cũ  **Đã làm ở C4** (`UToggleGroup` ngoài `UFormField`, Tab: ô → nút gạt → ô kế; aria-label thay `title`) |
| D11 | `components/chung/LogView.vue:43, 54` | `<details>` / `<summary>` gập nhóm log | `UCollapsible` (nội dung đóng không vẽ — nhẹ hơn với log dài) | M | vừa — giữ nhớ khối đang mở (`mo`), bám đuôi; thử log 500 hồ sơ |
| D12 | `components/chung/ThanhBen.vue:114` | `<hr>` | `USeparator` | S | thấp |
| D13 | `components/chung/OTruong.vue:9` | `<label>` + `UTooltip` biểu tượng ? | `UFormField` (`label`, slot `hint` cho biểu tượng ?) | S | thấp — mọi trang dùng `OTruong` đổi theo |
| D14 | `pages/nhap_don.vue` 21 nhãn (`1086-1098`, `1194-1268`, `1374`, `1438`) | `<label class="flex flex-col gap-1 text-sm">Chữ<UInput/></label>` | `UFormField label="…"` | M | vừa — form dày; `OChon` không nhận id của `UFormField` → truyền `id-o`; bố cục lưới cột không đổi  **Phần `nhap_don.vue` đã làm ở C4** (`OChon` giữ nguyên nên nhãn `UFormField` không trỏ `for` được vào ô gõ của `OChon` — ô có `aria-label`; ô Họ và tên tìm bằng `#nd-ho-ten input`); từ T2 `OChon` là `UInputMenu` nên nhãn trỏ được vào ô gõ |
| D15 | `pages/ra_soat_ocr.vue:1058-1093` (6), `pages/so_theo_doi.vue:433-458` (6), `components/may_tho/DoiTenTrungTam.vue:392, 442` (2), `components/quan_tri_dia_ban/TabQuyDoiTo.vue:160` (1) | như D14 | `UFormField` | S–M | thấp |
| D16 | thuộc tính `title` trên nút / nhãn ngoài lưới: `Metric.vue`, `ChonDiaBanWeb.vue`, `CotTheoNgay.vue`, `SplitPane.vue`, `TaiKhoanWeb.vue`, `LichSu.vue`, `DauPhanLoai.vue`, `MucBoBanDo.vue`, `MucThon.vue`, `MucTongQuan.vue`, `TabQuyDoiTo.vue`, `ChamAnh.vue`, `FormDong.vue`, phần form của `nhap_don.vue` | gợi ý trình duyệt (hiện chậm, không lên khi dùng phím) | `UTooltip` | M | thấp — chỉ đổi chỗ không nằm trong lưới / danh sách dài  `ChamAnh.vue` **đã làm ở C2** (29/11/2026: nút Hủy bọc `UTooltip`; chấm góc kéo được là phần tử vẽ trên khung ảnh, `pointer-events: none` nên gợi ý chuyển thành `aria-label`). Phần form `nhap_don.vue` + `DauPhanLoai.vue` **đã làm ở C4** (còn `title` trong lưới thửa, lưới chung quyền, khung xem PDF, nhãn chọn tệp trong hộp Lưu — giữ) |

### 3.3 Chi tiết — giữ (ngoại lệ, kèm lý do)

| File | Giữ | Lý do |
|---|---|---|
| `EditableGrid.vue:203, 212` | `<select>` / `<input>` trong ô lưới | Lưới cuộn ảo 500 dòng × 30 cột: một `UInput` / `USelect` mỗi ô quá nặng; nhận giá trị khi rời ô (ghi ở đầu file) |
| `LuoiHoSo.vue:621-705` (2 `<table>`, 4 `<input>`, 2 `<button>`) | chế độ Bảng của Rà soát OCR | Lưới gõ như Excel (bôi khối, dán khối, Enter / ↑ ↓) — đã trong `GIU_RIENG` |
| `nhap_don.vue:1102, 1125` | lưới thửa, lưới người chung quyền | như trên |
| `TheThua.vue:146`, `BaoCaoNgay.vue:292, 383` | `<table>` | khung so ba cột trong thẻ thửa; bản xem trước báo cáo in đúng mẫu |
| `ra_soat_ocr/OChonLuoi.vue` | ô chọn gõ được trong lưới Bảng của Rà soát OCR (tách từ `OChon.vue` ở T2, 29/11/2026) | Phím kiểu Excel: vào ô bằng phím không xổ, danh sách đóng thì ↑ ↓ Enter Esc nhường cho lưới, Enter chốt mà không chặn phím — `UInputMenu` tự xổ và chặn các phím đó. `OChon.vue` (form, lưới thửa Nhập đơn) đã là `UInputMenu` kiểu `autocomplete` + `ignore-filter` (lọc `khongDau`) |
| 14 `<input type="file">` ẩn (`Uploader.vue`, `DuaHoSoQuet.vue`, `TiepNhanTrungTam.vue`, `MucDon.vue`, `MucHoSo.vue`, `nhap_don.vue` ×5) | ô chọn tệp ẩn mở bằng `UButton` | `UFileUpload` là vùng thả tệp có danh sách xem trước; không chọn được **thư mục** (`webkitdirectory`) và không mở thẳng máy ảnh điện thoại theo `accept`. Nút chuẩn + ô ẩn là cách thông dụng |
| `TiepNhanTrungTam.vue` (dải `tn-dai`) | dải ảnh nhỏ các trang của hồ sơ | Nút có ảnh xem trước, bấm sang trang — ngoài T4 (T4 chỉ đổi hai danh sách đơn / hồ sơ sang `UListbox`, 29/11/2026; cách dùng và hai chỗ khác mặc định ở [giao-dien.md](../giao-dien.md) mục 1), chưa xét |
| thuộc tính `title` trong ô lưới (`LuoiHoSo.vue` 11 chỗ, lưới thửa của `nhap_don.vue`) và dòng danh sách dài | gợi ý trình duyệt | Một `UTooltip` mỗi ô / mỗi dòng (hàng trăm) tốn bộ nhớ và làm chậm cuộn |
| `ThanhBen.vue` (`RouterLink` + `nav`) | thanh bên tự dựng | Hình dạng đã chốt (dải 60 px, luôn thu gọn khi mở trang). `UDashboardSidebar` / `USlideover` xét cùng UX-6 (màn hẹp, máy tính bảng), không đổi riêng |
| `ban-do-leaflet.ts` | ô tìm, ô màu dựng bằng DOM trong lớp phủ Leaflet | Nằm ngoài cây Vue; đã có `aria-label` (test `kha-nang-truy-cap.test.ts`) |
| `<iframe>` (`PrintFrame.vue`, `XemHoSo.vue`, `nhap_don.vue:1289`), `<canvas>` (`KhungKy.vue`, `KyToanMan.vue`), `<video>` (`MucTripod.vue`), `<img>`, danh sách `<ul>` nội dung, `<a>` của `MarkdownNhe.vue` | phần tử nội dung | Nuxt UI không có component thay (khung in, khung ký, máy ảnh) |

### 3.4 Chờ người dùng chốt

| # | Chỗ | Phương án |
|---|---|---|
| K1 | `components/chup/KyToanMan.vue:107` — lớp phủ ký toàn màn hình tự dựng (`role="dialog"`), xoay 90° bằng CSS khi cầm dọc | (a) đổi sang `UModal fullscreen :dismissible="false"` — được bẫy tiêu điểm, khóa cuộn, Esc chuẩn; phải thử kỹ trên máy ảo Android / iPhone vì toạ độ chạm tính theo khung xoay (`chup.ts diemKy`), L, rủi ro cao; (b) giữ, ghi ngoại lệ |

## 4. Thứ tự PR chuyển đổi

Mỗi PR một nhóm file **không giao nhau** để nhiều tác nhân làm song song. Nhánh tách từ `origin/main` theo [GIT_WORKFLOW_RULES.md](../../.claude/rules/GIT_WORKFLOW_RULES.md); mỗi PR cập nhật `docs/giao-dien.md` / `docs/HUONG_DAN_SU_DUNG.md` / `ui/core/huong_dan.py` nếu nhãn hay cách bấm đổi, và bỏ dòng tương ứng khỏi bảng 3.3 khi một ngoại lệ được gỡ.

| Đợt | PR (nhánh) | File | Mục | Công sức | Cần 4.13? |
|---|---|---|---|---|---|
| 1 (từ 30/11) | **N0** `claude/nuxt-ui-4-13-1` — nâng bản | `ui/web/package.json`, `ui/web/package-lock.json`, `docs/chuyen-giao-dien/00-cong-nghe.md`, `docs/chuyen-giao-dien/quy-uoc.md` (dòng bản đang dùng) | mục 2; đo PC-10 | S | — |
| 1 (song song với N0) | **C1** `claude/nuxt-ui-chung-nut` — component chung | `components/chung/ImageViewer.vue`, `bang/BangDuLieu.vue`, `EditableGrid.vue`, `ThanhBen.vue`, `OTruong.vue`, `Metric.vue`, `LogView.vue`, `ChonDiaBanWeb.vue`, `CotTheoNgay.vue`, `SplitPane.vue`, `TaiKhoanWeb.vue` + test của chúng | D1–D3, D11–D13, D16 (phần `chung/`) | M | không |
| 1 (song song) | **C2** `claude/nuxt-ui-so-theo-doi-quan-tri` — các trang nhỏ | `pages/so_theo_doi.vue`, `components/so_theo_doi/TongHopThon.vue`, `components/may_tho/DoiTenTrungTam.vue`, `components/quan_tri_dia_ban/{TabQuyDoiTo,MucThon,MucTongQuan}.vue`, `components/quan_tri_ban_do/MucBoBanDo.vue`, `components/lich_su/LichSu.vue`, `components/tiep_nhan/ChamAnh.vue` | D4, D5, D15 (trừ Rà soát), D16 (phần này) | S–M | không |
| 2 (sau N0) | **C3** `claude/nuxt-ui-ra-soat-form` — form Rà soát OCR | `components/ra_soat_ocr/FormDong.vue`, `pages/ra_soat_ocr.vue` (chỉ hàng chọn đầu trang; không đụng `LuoiHoSo.vue`) | D7–D9, D15 (Rà soát), D16 (FormDong) | M | có (D7, D8) |
| 2 (sau N0) | **C4** `claude/nuxt-ui-nhap-don-form` — form Nhập đơn | `pages/nhap_don.vue` (phần form, không đụng hai lưới), `components/nhap_don/DauPhanLoai.vue` | D6, D10, D14, D16 (phần form) | M | có (D10) |
| 3 | **T1** `claude/nuxt-ui-kiem-the-thuan` — chốt quy tắc bằng test — **đã làm** (29/11/2026; năm tệp giữ riêng: `EditableGrid.vue`, `LuoiHoSo.vue`, `OChonLuoi.vue`, `TiepNhanTrungTam.vue`, `nhap_don.vue` — bảng 3.3) | `ui/web/tests/thanh-phan-chuan.test.ts` (mới) | Vitest quét `src/**/*.vue`: không `<button` / `<select` / `<textarea` / `<dialog` / `<details` / `<hr` / `<input` (trừ `type="file"` ẩn) / `role="dialog"` tự dựng ngoài danh sách giữ riêng kèm lý do — cùng kiểu `GIU_RIENG` của `bang-du-lieu.test.ts` | S | — |
| sau chốt | **T2** `claude/nuxt-ui-o-chon-input-menu` — `UInputMenu` thay `OChon` (câu hỏi 3, chốt 28/11/2026) — **đã làm** | `components/chung/OChon.vue` + nơi dùng (form Nhập đơn, lưới thửa Nhập đơn, form Rà soát); lưới Bảng Rà soát sang `OChonLuoi.vue` (giữ, bảng 3.3) | `tests/o-chon.test.ts` viết lại theo hành vi (không theo thẻ), qua trên cả bản cũ lẫn `UInputMenu` (trừ hai ca lỗi cũ sửa luôn: Tab rơi về `<body>`, nhãn không trỏ vào ô) | L | có |
| sau chốt | **T3** `claude/nuxt-ui-ky-toan-man` (câu hỏi 2) | `components/chup/KyToanMan.vue` | K1 (a) | L | không |
| sau chốt | **T4** `claude/nuxt-ui-danh-sach-listbox` (câu hỏi 4 — xong 29/11/2026) | `components/nhap_don/DonTrungTam.vue`, `components/tiep_nhan/TiepNhanTrungTam.vue` | danh sách → `UListbox` | L | không |

- C4 và UX-5 (tách `nhap_don.vue` 1.412 dòng) cùng đụng một file: làm C4 **trước** UX-5 hoặc gộp vào UX-5, không chạy song song.
- T1 để cuối: nếu đặt sớm, mỗi PR chuyển đổi phải sửa cùng một danh sách trong một file test và xung đột lẫn nhau.
- Chỉ phiên điều phối chạy `npm run build` và giữ `ui/web/dist` ([CLAUDE.md](../../CLAUDE.md)); PR không commit `dist`.

## 5. Cách kiểm mỗi PR

1. `cd ui/web ; npm ci ; npm run check` (dựng + `vue-tsc` + Vitest), rồi `git checkout -- dist`.
2. Vitest của component đổi: thêm ca kiểm **hành vi** (bấm, phím, giá trị phát ra), không kiểm tên thẻ HTML — thẻ đổi từ `<button>` sang `UButton` không được làm hỏng test.
3. `npm run dev` + máy chủ thử `python -m trung_tam` (cổng 8600, dữ liệu giả): thử tay mọi nút / ô đã đổi, cả bằng bàn phím (Tab, Enter, phím tắt trang, `?` mở bảng phím tắt).
4. Playwright 1920 px (bố cục không lệch, không cuộn ngang) và 375 px cho trang có dùng trên điện thoại.
5. `python -X utf8 -m pytest tests/test_tai_lieu_khop_ma.py tests/test_huong_dan.py -q` khi nhãn trong tài liệu đổi.
6. Mô tả PR ghi: mục nào của bảng 3.2 đã làm, ngoại lệ nào gỡ / thêm, số đo nếu có (PC-10).

## 6. Câu hỏi cho người dùng

1. Hiểu "chuẩn Nuxt 4" = component Nuxt UI v4 bản mới nhất, **không** chuyển SPA sang framework Nuxt 4 — đúng không?
2. Lớp phủ ký toàn màn hình (K1): đổi sang `UModal` (phải thử lại kỹ trên điện thoại) hay giữ ngoại lệ?
3. Cho thử thay ô chọn gõ được `OChon` bằng `UInputMenu` (T2) không? Hành vi gõ hiện tại (tô sẵn mục khớp đầu, Tab nhận chữ ngoài danh sách) phải giữ nguyên.
4. Danh sách đơn / hồ sơ ở Nhập đơn và Tiếp nhận: giữ như cũ hay thử `UListbox` (T4)?
5. Có muốn thêm ESLint (cấu hình của Nuxt UI 4.13) để tự bắt màu / lớp Tailwind viết cứng (UX-10) không? — **Có** (28/11/2026), đã làm 29/11/2026.

## 7. Số đo bảng lớn sau khi nâng 4.13.1 (PC-10, 29/11/2026)

Công cụ: `ui/web/scripts/do-bang/` (trang đo dựng bản sản xuất, chạy bằng Chromium qua Playwright; cách chạy ở README cùng thư mục). Trang gắn đúng các thành phần của giao diện với dữ liệu giả cỡ thật, không qua máy chủ trung tâm nên không có thời gian mạng và các phần còn lại của trang (bộ lọc, thanh bên). Mỗi ô là **trung vị của ba lượt tải lại trang**. Máy đo: máy chính đang chạy nhiều phiên khác, trình duyệt không GPU, cửa sổ 1.500 × 900 — số tuyệt đối chỉ để so trong cùng đợt, không phải số người dùng sẽ thấy. "Cuộn" = vuốt 1.500 px mỗi giây trong 3 giây (xuống rồi lên); "tác vụ dài" = tác vụ chiếm luồng chính hơn 50 ms (Long Tasks). "Thay dữ liệu" = đổi cả mảng dòng (đổi trang / lọc / sắp ở máy chủ) tới khi vẽ xong khung thứ hai.

### 7.1 Bảng thật đo được

| Bảng (thành phần) | Số dòng | Dựng (ms) | Cuộn (khung/giây; p95 khung ms; tác vụ dài) | Thay dữ liệu (ms) | Lọc / sắp ở máy (ms) |
|---|---|---|---|---|---|
| **Sổ theo dõi** (`EditableGrid`, `UTable` ảo hóa, 33 cột, máy chủ chia 500 dòng mỗi trang) | 500 (thật) | 184 | 47; 30; không | 85 | lọc / sắp ở máy chủ |
| | 2.000 | 185 | 44; 30; không | 109 | |
| | 5.000 | 202 | 47; 30; một tác vụ 55 ms trong một lượt | 133 | |
| **Lưới Rà soát OCR** (`LuoiHoSo`, không ảo hóa, 30 cột; chỉ gồm các dòng của **một hồ sơ**) | 30 | 160 | 163; 6; không | 68 | không có |
| | 100 | 402 | 87; 18; không | 244 | |
| | 500 | 2.074 | 42; 61; 10 tác vụ, lớn nhất 71–98 ms | 1.108 | |
| **Danh sách Báo cáo đã xuất** (`BangDuLieu`, chia trang 50 dòng ở máy) | 2.000 | 145 | 164; 6; không | 42 | lọc 69, sắp 23 / 55 (tăng / giảm) |
| | 5.000 | 183 | 164; 6; không | 60 | lọc 105, sắp 27 / 76 |
| **Bảng Đổi tên theo mã GCN** (`BangDuLieu`, có cột chọn dòng, chia trang 50) | 3.000 | 180 | 164; 6; không | 55 | sắp 36 / 71 |
| **`BangDuLieu` không chia trang** (không có trang nào dùng — trường hợp xấu nhất) | 2.000 | 1.687 | 162; 6; không | 1.055 | lọc 200, sắp 748 / 1.091 |
| **Ô chọn hồ sơ** (`USelectMenu` của Rà soát OCR, không `virtualize`) | 3.000 mục | mở danh sách **2.136** | — | — | gõ lọc 313 |
| cùng ô, bật `virtualize` | 3.000 mục | mở danh sách **49** | — | — | gõ lọc 37 |

Không đo riêng Bản đồ (thửa vẽ bằng canvas, không phải bảng) và các bảng của trang Quản trị: bảng Quản trị đều là `BangDuLieu` chia trang 20 / 50 / 100 dòng (hoặc máy chủ chia trang) nên ứng xử như hai dòng `BangDuLieu` ở trên.

### 7.2 So với trước khi nâng (Nuxt UI 4.12.0, cùng máy, cùng trang đo, dựng riêng)

| Bảng | Số dòng | 4.12.0: dựng; cuộn (khung/giây; p95 ms; tác vụ dài) | 4.13.1: dựng; cuộn | Đổi |
|---|---|---|---|---|
| Sổ theo dõi (`UTable` ảo hóa) | 500 | 549 ms; 24; 54; 2–18 tác vụ, lớn nhất 55–95 ms | 184 ms; 47; 30; không | dựng nhanh khoảng 3 lần, cuộn gần gấp đôi, hết tác vụ dài |
| | 5.000 | 663 ms; 26; 49; 1–7 tác vụ, lớn nhất 68–74 ms | 202 ms; 47; 30; không | như trên |
| Danh sách Báo cáo đã xuất | 5.000 | 141 ms; lọc 107; sắp 24 / 70 | 183 ms; lọc 105; sắp 27 / 76 | không đổi (trong độ nhiễu) |
| `BangDuLieu` có cột chọn (Đổi tên) | 3.000 | 125 ms; sắp 31 / 69 | 180 ms; sắp 36 / 71 | không đổi |
| Lưới Rà soát OCR (không dùng `UTable`) | 100 | 472 ms | 402 ms | không đổi |
| Ô chọn 3.000 mục (không / có `virtualize`) | 3.000 | mở 2.346 / 43 ms | mở 2.136 / 49 ms | không đổi |

Kết luận: nâng 4.13.1 làm đúng điều ghi ở 18/11/2026 cho bảng **ảo hóa** (`UTable` của Sổ theo dõi); các bảng khác không đổi vì không dùng đường đó.

### 7.3 Chỗ chậm rõ và đề xuất (chưa sửa trong PR này)

Ngưỡng coi là chậm: dựng hơn 1 giây hoặc tác vụ dài hơn 200 ms khi cuộn. Không bảng nào ở dòng "thật" vượt ngưỡng cuộn. Vượt ngưỡng:

1. **Ô chọn hồ sơ của Rà soát OCR** (`pages/ra_soat_ocr.vue`, `USelectMenu` `luaChonHoSo`; cùng loại: `maHoSoLoc` ở bộ lọc, `USelect` `luaChonDong` không ảo hóa được): mở danh sách 3.000 mục mất khoảng 2,1 giây vì vẽ cả 3.000 mục (khoảng 12.000 phần tử); bật `virtualize` còn khoảng 50 ms và gõ lọc từ 313 xuống 37 ms. Số hồ sơ của một phiên vài nghìn là ca thường gặp (huy hiệu *Chưa kiểm* của Rà soát ở mức hàng nghìn — [giao-dien.md](../giao-dien.md) mục thanh bên). **Đã làm ở #915 (29/11/2026)**: hai `USelectMenu` đó bật `virtualize`. Thử tay trên trang dựng riêng cùng cấu hình, 3.000 mục: mở ô Hồ sơ 2.696 → 89 ms, ô Mã hồ sơ 2.179 → 36 ms; gõ lọc 1.325 → 95 ms và 3.023 → 62 ms; ↑ ↓ Enter, gõ tìm, Esc, End / Home đều đúng. Ô Hồ sơ phải thêm `by` (mục là đối tượng, giá trị là chuỗi mã), thiếu thì mở danh sách không cuộn tới hồ sơ đang chọn.
2. **Lưới Rà soát OCR từ khoảng 100 dòng** (`LuoiHoSo.vue`, mỗi ô là phần tử thật, không ảo hóa): 100 dòng dựng 0,4 giây, 500 dòng dựng 2,1 giây và cuộn có tác vụ dài tới 98 ms. Lưới chỉ chứa các dòng của **một hồ sơ** (thường vài dòng tới vài chục), nên ca thật hiếm khi tới ngưỡng; không làm gì cho tới khi có hồ sơ nghìn dòng. Nếu cần: giới hạn số dòng hiện một lần hoặc dựng ảo — đổi lớn, ngoài PC-10.
3. **`BangDuLieu` không chia trang** (`coTrang` 0) với hàng nghìn dòng dựng hơn 1,5 giây và sắp xếp cả giây. Hiện chỉ dùng cho bảng vài chục dòng hoặc bảng đã chia trang ở máy chủ, nên không có ca thật; ghi lại để ai đặt `coTrang` 0 cho bảng lớn thì biết (đề xuất: bật `virtualize` của `UTable` hay giữ chia trang).
4. Bảng đã ảo hóa và các bảng `BangDuLieu` chia trang không cần làm gì thêm.

Đo lại khi nâng Nuxt UI hoặc sửa các bảng trên: chạy lại công cụ, so cùng máy cùng đợt.
