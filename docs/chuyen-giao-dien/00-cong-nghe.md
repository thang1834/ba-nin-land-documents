# Ghi chú công nghệ cho giao diện mới (FastAPI + Vue + Nuxt UI)

Tổng hợp từ bốn nhóm nghiên cứu, mỗi nhóm có người rà soát lại bằng nguồn gốc (tài liệu chính thức, mã nguồn ở đúng tag phiên bản, issue tracker, lệnh `npm view` / `pip`). Ngày tra cứu: 2026-11-10. **Chưa có gì được cài, build hay chạy thử**: mọi đoạn cấu hình dưới đây là bản phác dựng từ tài liệu và mã nguồn, phải chạy thử trước khi dùng.

| Chủ đề | Đã xác nhận | Bị bác | Chưa kiểm chứng được |
|---|---|---|---|
| 1. Giao diện: Vue 3 + Vite + Nuxt UI v4 (plugin Vite, không dùng framework Nuxt) | 36 | 0 | 0 |
| 2. Máy chủ: FastAPI + Uvicorn (SPA, tác vụ dài, tải lên, bảo mật localhost, Nuitka) | 39 | 1 | 0 |
| 3. Bản đồ thửa đất và biểu đồ | 39 | 1 | 0 |
| 4. Bộ công cụ trên Windows, worktree, quy trình build | 34 | 0 | 1 |
| **Tổng** | **148** | **2** | **1** |

Quy ước: "suy luận" nghĩa là người nghiên cứu hoặc người rà soát rút ra từ mã nguồn/tài liệu, không có câu nào trong tài liệu nói thẳng như vậy. Đường dẫn ví dụ có dấu: `C:/Users/x/Desktop/Dự án có dấu/ui/web`.

---

## 1. Giao diện: Vue 3 + Vite + Nuxt UI v4 (plugin Vite, không dùng framework Nuxt)

> **Bản đang dùng (28/11/2026).** `@nuxt/ui` **4.13.1** (phát hành 23/11/2026; nâng từ 4.12.0 ở PR N0 `claude/nuxt-ui-4-13-1`, ghim chính xác ở `ui/web/package.json`; Vite giữ 8.3.7 vì 4.13.1 không đòi Vite mới). 4.12.1 / 4.12.2 (16/11) là bản vá bảo mật, 4.13.0 (18/11) thêm `UToggle` / `UToggleGroup`, `useToast().promise`; không có thay đổi phá vỡ, peer chỉ thêm `eslint-plugin-better-tailwindcss` tùy chọn. Quay về: `git revert -m 1` commit gộp của PR N0 (trả `package.json` + `package-lock.json` về `4.12.0`), `npm ci`; muốn giữ bản vá thì ghim `4.12.2`. Kế hoạch nâng và chuyển các chỗ tự dựng sang component chuẩn: [nang-nuxt-ui-4-13.md](nang-nuxt-ui-4-13.md). Phần dưới là ghi chép tra cứu ngày 10/11/2026 — số phiên bản trong đó là của lúc ấy (lúc ấy `@nuxt/ui` 4.12.0).

### Đã kiểm chứng

**Phiên bản và môi trường**
- Bản ổn định hiện tại: `@nuxt/ui` 4.12.0 (phát hành 2026-10-15), `vue` 3.5.45, `vite` 8.3.7, `vue-router` 5.4.0, `tailwindcss` 4.3.5, `vue-tsc` 3.3.14, `vitest` 5.1.0, `@vue/test-utils` 2.5.1. `typescript` tag `latest` là 7.0.2 (bản Go gốc); bản 6.x mới nhất là 6.0.3. Nguồn: `npm view <pkg> version`, `npm view @nuxt/ui time`, `npm view typescript@6 version`.
- Yêu cầu Node: `@nuxt/ui`, `vite`, `@vitejs/plugin-vue` 6.0.10 cần `^20.19.0 || >=22.12.0`; `vitest` 5.1.0 cần `^22.12.0 || ^24.0.0 || >=26.0.0`; `typescript` 7.0.2 cần `>=16.20.0`. `vue`, `vue-router`, `tailwindcss`, `@vue/test-utils` không khai báo `engines`. Node 24 đạt tất cả. Nguồn: `npm view <pkg> engines --json`.
- Peer của `@nuxt/ui` 4.12.0: bắt buộc `tailwindcss ^4`, `typescript ^5.6.3 || ^6 || ^7`; **tùy chọn** `vue-router ^4.5.0 || ^5` và các thư viện kiểm tra dữ liệu (zod ^3.24.0||^4, valibot ^1, yup ^1.7.0, joi ^18, superstruct ^2). Dependencies thường đã gồm `@tanstack/vue-table`, `@tanstack/vue-virtual`, `@iconify/vue`, `@nuxt/icon ^2.5.1`, `@nuxt/fonts ^0.14.0`, `@unhead/vue ^3.4.2`, `@nuxtjs/color-mode ^4.0.1`, `@tailwindcss/vite`, `reka-ui` 2.11.0, `@vueuse/core ^14.4`, `unplugin-auto-import`, `unplugin-vue-components`. Nguồn: `npm view @nuxt/ui peerDependencies peerDependenciesMeta dependencies`.

**Cài Nuxt UI cho Vue**
- Sáu bước: thêm `ui()` từ `@nuxt/ui/vite` **sau** `vue()` trong vite.config.ts; `app.use(ui)` từ `@nuxt/ui/vue-plugin` (sau router); CSS có `@import "tailwindcss"; @import "@nuxt/ui";`; bọc ứng dụng trong `<UApp>` (bắt buộc cho Toast, Tooltip, overlay lập trình); `class="isolate"` cho `#app`; thêm `auto-imports.d.ts` và `components.d.ts` vào `include` của tsconfig.app.json (và gitignore chúng). Các file .d.ts chỉ được ghi khi Vite chạy, nên chạy kiểm tra kiểu sau build. Nguồn: https://ui.nuxt.com/docs/getting-started/installation/vue
- Tùy chọn của `ui()`: `prefix` ('U', kế thừa từ ModuleOptions), `ui` (tương đương app.config), `dts` (true), `icon`, `colorMode` (true), `theme.colors`, `theme.transitions`, `theme.unstyled` (4.9+), `theme.defaultVariants`, `theme.prefix` (4.2+), `prose`, `autoImport`, `components`, `router` (4.3+: true | false | 'inertia'), `scanPackages` (4.3+), `root` (4.9+), `experimental.componentDetection` (4.11+, mặc định false). Không có tùy chọn `fonts`: mã nguồn ép `defu(_options, { fonts: false }, defaultOptions)` và loại `fonts` khỏi kiểu công khai. Nguồn: https://ui.nuxt.com/docs/getting-started/installation/vue ; https://raw.githubusercontent.com/nuxt/ui/v4/src/unplugin.ts
- Plugin Vue của Nuxt UI luôn cài ba plugin runtime icons, head, router; plugin head tự tạo `@unhead/vue` head nếu chưa có, nên `createHead()` riêng như template là không bắt buộc. Nguồn: https://raw.githubusercontent.com/nuxt/ui/v4/src/plugins/plugins.ts và src/runtime/vue/plugins/head.ts

**Template chính thức nuxt-ui-templates/dashboard-vue**
- Định tuyến theo file bằng plugin có sẵn trong Vue Router 5 (`import vueRouter from 'vue-router/vite'`, routes từ `vue-router/auto-routes`, trang ở `src/pages/*.vue`); layout bằng `vite-plugin-vue-layouts` (`setupLayouts` từ `virtual:generated-layouts`, `src/layouts/default.vue`). Thứ tự plugin: `vueRouter({ dts: 'src/route-map.d.ts' })`, `vueLayouts()`, `vue()`, `ui({ ui: { colors: { primary: 'green', neutral: 'zinc' } } })`. main.ts dùng `createWebHistory`. Template **không có test, không có vitest**, dùng pnpm 12.18.0 với pnpm-lock.yaml. Nguồn: https://raw.githubusercontent.com/nuxt-ui-templates/dashboard-vue/main/vite.config.ts ; https://raw.githubusercontent.com/nuxt-ui-templates/dashboard-vue/main/src/main.ts ; https://api.github.com/repos/nuxt-ui-templates/dashboard-vue/git/trees/main?recursive=1
- Template tự import cả component (U*, TeamsMenu, UserMenu, NotificationsSlideover) lẫn composable (defineShortcuts, useToast) không cần câu lệnh import. Trạng thái dùng chung bằng `createSharedComposable` của VueUse quanh ref thường; không có Pinia. useDashboard.ts chỉ import vue, vue-router, @vueuse/core; phím tắt g-h, g-i, g-c, g-s, n. **`useToast` được gọi trong layouts/default.vue, không phải trong useDashboard.ts.** Nguồn: https://raw.githubusercontent.com/nuxt-ui-templates/dashboard-vue/main/src/composables/useDashboard.ts ; https://raw.githubusercontent.com/nuxt-ui-templates/dashboard-vue/main/src/layouts/default.vue
- App.vue bọc `<UApp><RouterView/></UApp>` trong `<Suspense>` và **còn gọi `useColorMode()` của VueUse cùng `useHead` để đặt meta theme-color**. Layout: `<UDashboardGroup unit="rem" storage="local">`, `<UDashboardSidebar id="default" v-model:open collapsible resizable>`, bên trong `<UNavigationMenu :collapsed orientation="vertical" tooltip popover :items="links[0]">` (links `satisfies NavigationMenuItem[][]`). Script typecheck đúng là `vue-tsc -p ./tsconfig.app.json`; tsconfig.app.json thêm hai file .d.ts vào include, map `'#build/ui/*'` → `./node_modules/.nuxt-ui/ui/*`, `types` có `vite-plugin-vue-layouts/client`, `vueCompilerOptions.plugins` có mục vue-router/volar. Nguồn: https://raw.githubusercontent.com/nuxt-ui-templates/dashboard-vue/main/src/App.vue ; https://raw.githubusercontent.com/nuxt-ui-templates/dashboard-vue/main/tsconfig.app.json
- Vue Router 5 là bản chuyển tiếp gộp unplugin-vue-router vào gói lõi, xuất `vue-router/vite` và `vue-router/auto-routes`; dùng Vue Router 4 không có unplugin-vue-router thì không có thay đổi phá vỡ. Nguồn: https://router.vuejs.org/guide/migration/v4-to-v5
- `vite-plugin-vue-layouts` 0.11.0 sửa lần cuối 2023-12-27, peer `vite ^4||^5`, `vue-router ^4.0.11` (không khớp vite 8 / vue-router 5). Bản fork còn bảo trì `vite-plugin-vue-layouts-next` 3.3.1 (sửa 2026-10-20) có peer `vite ^6||^7||^8`, `vue-router ^4.0.11||^5`. Nguồn: `npm view vite-plugin-vue-layouts version time.modified peerDependencies --json` ; `npm view vite-plugin-vue-layouts-next peerDependencies time.modified --json`

**Icon khi không có mạng**
- `icon.clientBundle` có trong `@nuxt/ui/vite` từ v4.10.0 (16/07/2026); v4.11.0 sửa render icon đóng gói khi SSR. Icon riêng của Nuxt UI (lucide) được đóng gói tự động khi đã cài `@iconify-json/lucide` (hiện 1.2.153). Thêm icon bằng `icon: { clientBundle: { icons: ['lucide:x', ...] } }` hoặc `scan: true`; mỗi bộ icon phải cài dạng `@iconify-json/<bộ>`. Nguồn: https://github.com/nuxt/ui/releases ; https://github.com/nuxt/ui/commit/dcf7cbc0918dcf55ad4e93929ebe4949dd5ac17c ; https://ui.nuxt.com/docs/getting-started/integrations/icons/vue ; `npm view @iconify-json/lucide version`
- `clientBundle.scan` chỉ đọc file .vue/.jsx/.tsx/.md/.mdc/.mdx/.yml/.yaml và chỉ khớp chuỗi literal: bỏ sót tên icon trong file .ts/.js (ví dụ mảng menu trong composable) và tên ghép lúc chạy như `` `i-lucide-${name}` ``. `scan.globInclude` **thay thế** danh sách mặc định. Tên chỉ biết lúc chạy được tải từ Iconify API. Nguồn: https://ui.nuxt.com/docs/getting-started/integrations/icons/vue
- Khi build production, icon liệt kê trong `clientBundle.icons` mà chưa cài bộ icon thì build lỗi ("Install their `@iconify-json/*` collection, or remove them."); khi dev chỉ cảnh báo. Thiếu bộ icon mặc định của Nuxt UI thì lặng lẽ chuyển sang tải lúc chạy. Nguồn: https://raw.githubusercontent.com/nuxt/ui/v4/src/plugins/icons.ts
- Runtime chỉ gọi `addIcon` của `@iconify/vue` (thêm alias có gạch nối chỉ khi tiền tố bộ icon chứa gạch nối), không cấu hình API; icon chưa đóng gói sẽ gửi yêu cầu tới Iconify API công khai (provider tên rỗng). Có thể đổi bằng `addAPIProvider('', { resources: [...] })`. Nguồn: https://raw.githubusercontent.com/nuxt/ui/v4/src/runtime/vue/plugins/icons.ts ; https://iconify.design/docs/api/providers.html

**Phông chữ, ngôn ngữ, giao diện màu**
- Nuxt UI cho Vue không tải web font nào: tích hợp fonts bị ép tắt, `index.css` chỉ import `#build/ui.css` và `./keyframes.css`, không có `--font-sans`, `@font-face` hay URL http; trang `/docs/getting-started/integrations/fonts/vue` trả 404. Muốn phông riêng thì tự đặt `--font-sans` trong `@theme` và kèm file phông cục bộ. Nguồn: https://raw.githubusercontent.com/nuxt/ui/v4/src/unplugin.ts ; https://raw.githubusercontent.com/nuxt/ui/v4/src/runtime/index.css ; https://ui.nuxt.com/docs/getting-started/integrations/fonts
- `@nuxt/ui/locale` có locale `vi` (name 'Tiếng Việt', code 'vi') trong 63 locale, 45 nhóm, ví dụ `table.noData` 'Không có dữ liệu', `inputMenu/selectMenu.create` 'Tạo "{label}"', `dashboardSidebarCollapse` 'Thu gọn thanh bên' / 'Mở rộng thanh bên'. Nguồn: https://raw.githubusercontent.com/nuxt/ui/v4/src/runtime/locale/index.ts ; https://raw.githubusercontent.com/nuxt/ui/v4/src/runtime/locale/vi.ts
- Truyền bằng `<UApp :locale="vi">`; locale cũng quyết định định dạng ngày giờ ở Calendar, InputDate, InputTime. Sửa chuỗi bằng `extendLocale(base, { code?, messages })`, tạo mới bằng `defineLocale({ name, code, dir, messages })`, cả hai từ `@nuxt/ui/composables`. Nguồn: https://ui.nuxt.com/docs/getting-started/integrations/i18n/vue ; https://ui.nuxt.com/docs/components/app
- Màu primary đen phải đặt bằng CSS (`:root { --ui-primary: black }`, `.dark { --ui-primary: white }`); `primary: 'black'` trong config không chạy. `--ui-radius` mặc định 0.25rem, rounded-xs…rounded-3xl là 0.5×…6× giá trị này. Chỉ dùng được màu có trong theme với đủ sắc 50–950; mặc định primary green, neutral slate. Nguồn: https://ui.nuxt.com/docs/getting-started/theme/css-variables ; https://ui.nuxt.com/docs/getting-started/theme/design-system
- `colorMode: false` thì plugin không cài runtime color-mode (vốn chỉ gọi `useDark()`); kiểu tối của Nuxt UI dựa vào lớp `.dark` (`@custom-variant dark (&:where(.dark, .dark *))`), không dựa vào prefers-color-scheme. Kết luận "chỉ giao diện sáng" là suy luận có mã nguồn đỡ; **nhưng `useColorMode`/`useDark` của VueUse gọi ở chỗ khác (như App.vue của template) mặc định 'auto' và sẽ thêm `.dark` theo cài đặt Windows**. Nguồn: https://raw.githubusercontent.com/nuxt/ui/v4/src/plugins/plugins.ts ; https://raw.githubusercontent.com/nuxt/ui/v4/src/runtime/vue/plugins/color-mode.ts ; https://raw.githubusercontent.com/nuxt/ui/v4/src/runtime/index.css ; https://raw.githubusercontent.com/vueuse/vueuse/main/packages/core/useColorMode/index.ts
- Ghi đè theme component toàn cục qua `ui({ ui: { <component>: { slots, variants, compoundVariants, defaultVariants } } })` (cùng cấu trúc app.config), ví dụ nút viên thuốc `ui.button.slots.base: 'rounded-full'`; hoặc từng chỗ bằng `class="rounded-full"` hay prop `ui`. Component một gốc (như Container) dùng `base` ở cấp trên thay cho `slots`. Nguồn: https://ui.nuxt.com/docs/getting-started/theme/components
- Prop `toaster` của UApp: position (mặc định 'bottom-right', có đủ sáu vị trí), expand true, progress true, duration 5000, max 5, portal true, class, ui. Không có tùy chọn toast "tối" dựng sẵn; `color: 'neutral'` **không** làm toast tối (chỉ đổi icon và viền). Lớp mặc định theo theme/toast.ts: root `relative group overflow-hidden bg-default shadow-lg rounded-lg ring ring-default p-4 flex gap-2.5`, title `text-sm font-medium text-highlighted`, description `text-sm text-muted`. Nguồn: https://raw.githubusercontent.com/nuxt/ui/v4/src/runtime/components/Toaster.vue ; https://ui.nuxt.com/docs/components/toast

**Khung dashboard**
- DashboardSidebar mặc định: collapsible false, resizable false, collapsed false (v-model:collapsed), open false, defaultSize 15, minSize 10, maxSize 20, collapsedSize 0, mode 'slideover' trên di động. Lớp gốc có `min-w-16 w-(--width)` nên khi thu gọn (rộng 0) vẫn hiện dải icon 4rem. Slot header/default/footer nhận `collapsed`. Nguồn: https://ui.nuxt.com/docs/components/dashboard-sidebar ; https://raw.githubusercontent.com/nuxt/ui/v4/src/theme/dashboard-sidebar.ts ; https://raw.githubusercontent.com/nuxt/ui/v4/src/runtime/composables/useResizable.ts
- DashboardGroup lưu kích thước và trạng thái thu gọn: storage 'cookie' (mặc định) | 'local', storageKey 'dashboard', persistent true, unit '%' (mặc định) | 'rem' | 'px'. Giá trị đã lưu `collapsed:false` thắng giá trị ban đầu `collapsed=true` và ref bên ngoài không được cập nhật (xác nhận từ mã nguồn, chưa quan sát lúc chạy). Nguồn: https://ui.nuxt.com/docs/components/dashboard-group ; useResizable.ts như trên
- NavigationMenu: mảng của mảng tạo nhóm (có vạch ngăn khi dọc); `{ label, type: 'label' }` làm tiêu đề nhóm; item có label, icon, badge, children, defaultOpen, `to`. `collapsed` chỉ hiện icon (chỉ khi dọc); `tooltip` chỉ chạy khi dọc và thu gọn; `popover` hiện mục con khi thu gọn. Nguồn: https://ui.nuxt.com/docs/components/navigation-menu
- DashboardPanel: id (useId()), resizable false, defaultSize 0, minSize 15, maxSize 100; slot default, header, body, footer, resize-handle. DashboardToolbar ("toolbar dưới navbar") có slot default/left/right, đặt trong header của panel sau DashboardNavbar. Nguồn: https://ui.nuxt.com/docs/components/dashboard-panel ; https://ui.nuxt.com/docs/components/dashboard-toolbar

**Bảng UTable**
- `virtualize` (boolean | VirtualizerOptions; mặc định estimateSize 65, overscan 12) chỉ ảo hóa **hàng**, không ảo hóa cột: mọi cột của hàng đang hiện đều nằm trong DOM. Phần còn lại là `<tr>` đệm aria-hidden. Cần giới hạn chiều cao; không hỗ trợ ghim hàng khi ảo hóa; từ 4.12 đo hàng cao khác nhau (measureElement). Nguồn: https://raw.githubusercontent.com/nuxt/ui/v4/src/runtime/components/Table.vue ; https://ui.nuxt.com/docs/components/table ; https://github.com/nuxt/ui/releases
- v-model: sorting, column-filters, global-filter, column-visibility, column-pinning (ví dụ `{ left: ['id'], right: ['amount'] }`), row-selection, expanded, grouping, pagination, column-order, column-sizing, column-sizing-info, row-pinning. `sticky?: boolean | 'header' | 'footer'`. defineExpose có `$el`, `tableRef`, `tableApi`; ví dụ `tableApi.getAllColumns().filter(c => c.getCanHide())`, `getColumn(id)?.toggleVisibility()`, `setFilterValue()`. Nguồn: Table.vue và trang docs ở trên.
- **`watchOptions` mặc định `{ deep: true }`**: Table.vue dựng dữ liệu nội bộ bằng `createRef(props.data, deep)` và theo dõi sâu `props.data`. Bảng luôn đặt getCoreRowModel, getFilteredRowModel, getSortedRowModel (lọc, sắp xếp chạy trên luồng chính); phân trang phải tự truyền getPaginationRowModel. Có prop/slot `loading`, prop/slot `empty` (mặc định `t('table.noData')`). Nguồn: https://raw.githubusercontent.com/nuxt/ui/v4/src/runtime/components/Table.vue
- Không có chế độ sửa dựng sẵn (không có prop `editable`). Ô sửa được là renderer tự viết: slot `#<columnId>-cell` (nhận cell, column, getValue, renderValue, row, table) hoặc `cell: ({ row }) => h(UInput, ...)`. Hàng dùng `:key="row.id"`; không có `getRowId` thì id rơi về chỉ số. `getRowId` được chuyển cho TanStack. Nguồn: Table.vue như trên.

**Các component khác**
- UForm kiểm tra bằng thư viện Standard Schema (Zod, Valibot, Regle…), Yup, Joi, Superstruct hoặc hàm `validate`; không kèm thư viện nào. validateOn mặc định ['blur','change','input'], validateOnInputDelay 300 ms, nested false, transform true, loadingAuto true (khóa phần tử khi đang gửi); submit luôn kiểm tra. Nguồn: https://ui.nuxt.com/docs/components/form
- defineShortcuts: `_` nối tổ hợp ('meta_k'), `-` tạo chuỗi phím ('g-h'); `meta` thành Ctrl trên Windows; chỉ chạy khi đang gõ ô nhập nếu `usingInput: true` hoặc tên ô. Có nhắc `layoutIndependent` (khớp theo e.code) nhưng không nằm trong bảng tùy chọn chính thức. Nguồn: https://ui.nuxt.com/docs/composables/define-shortcuts
- `useOverlay().create(Component, { props, destroyOnClose })`; `open()` trả Promise (cũng là `.result`) giải quyết bằng giá trị phát qua sự kiện 'close'. Hộp xác nhận mẫu là UModal `dismissible false` phát close(true/false); `useConfirmDialog` là helper tự viết. Overlay gắn qua UApp nên `provide()` của trang không tới được, phải truyền props. Nguồn: https://ui.nuxt.com/docs/composables/use-overlay
- UFileUpload chỉ gom đối tượng File (hoặc FileUploadItem từ 4.12), không tự tải lên. Mặc định multiple false, accept '*', dropzone true, interactive true, layout grid, reset false, preview true; có sự kiện `reject` (4.12). Không có maxSize, không có chế độ thư mục: useFileUpload gọi `useFileDialog` chỉ với accept, multiple, input, reset (không có `directory`); thả file đi qua `useDropZone`, chỉ đọc `event.dataTransfer.files`, không duyệt thư mục. `useFileDialog` của VueUse có tùy chọn `directory` (đặt `el.webkitdirectory`) và áp lại tùy chọn mỗi lần `open()`. File chọn qua hộp thoại bỏ qua kiểm tra accept; file thả vào thì có kiểm tra; multiple=false chỉ giữ file đầu. Nguồn: https://ui.nuxt.com/docs/components/file-upload ; https://raw.githubusercontent.com/nuxt/ui/v4/src/runtime/composables/useFileUpload.ts ; https://raw.githubusercontent.com/vueuse/vueuse/main/packages/core/useDropZone/index.ts ; https://raw.githubusercontent.com/vueuse/vueuse/main/packages/core/useFileDialog/index.ts
- UInputMenu và USelectMenu: `multiple`, `create-item` (boolean | 'always' | { position, when }), sự kiện `@create(item: string)` (mẫu: đẩy chuỗi vào items và model). InputMenu hiện lựa chọn thành thẻ xóa được (delete-icon, remove-tag); SelectMenu hiện cách nhau dấu phẩy. Cả hai có `virtualize` (4.1+, làm phẳng nhóm do giới hạn Reka UI), value-key, ignore-filter, filter-fields. Nguồn: https://ui.nuxt.com/docs/components/input-menu ; https://ui.nuxt.com/docs/components/select-menu
- UProgress: value null là vô định; max là số hoặc mảng nhãn bước; status; animation carousel (mặc định), carousel-inverse, swing, elastic. UStepper: items, v-model, linear true, orientation; next/prev/hasNext/hasPrev qua template ref. UTabs: `unmount-on-hide` mặc định true (nội dung tab ẩn bị hủy; phần chữ trên trang docs mâu thuẫn nhưng bảng API nói true là hủy); `content=false` cho tab chỉ điều hướng. Nguồn: https://ui.nuxt.com/docs/components/progress ; https://ui.nuxt.com/docs/components/stepper ; https://ui.nuxt.com/docs/components/tabs

**Kiểm thử và kiểm tra kiểu**
- Nuxt UI tự test component Vue bằng Vitest, môi trường happy-dom, plugin `vue()` và `ui({ dts: false })`, cùng plugin riêng `nuxt-ui-test:components` (giải `#components`, chuyển hướng `@nuxt/test-utils/runtime`). Helper mount chỉ cài `createHead()` và router, **không** cài `@nuxt/ui/vue-plugin`. File setup stub IntersectionObserver và stub fetch trả `{icons:{}}` để `@iconify/vue` không để lại fetch treo / AbortError; ResizeObserver không bị stub. Nguồn: https://raw.githubusercontent.com/nuxt/ui/v4/vitest.config.ts ; https://raw.githubusercontent.com/nuxt/ui/v4/test/utils/mount.ts ; https://raw.githubusercontent.com/nuxt/ui/v4/test/utils/setup.ts
- vue-tsc không chạy với TypeScript 7 gốc: lỗi "Cannot find module 'typescript/lib/tsc'" (issue #6156, người bảo trì trả lời dùng `typescript-native-bridge`). TS 7.0.2 chỉ xuất '.', ./lib/version.cjs và ./unstable/*, không có lib/tsc, không có main. Peer của vue-tsc 3.3.14 là `typescript >=5.0.0` nên npm vẫn cài cặp này không báo gì. Template ghim `typescript ^6.0.3`. Nguồn: https://github.com/vuejs/language-tools/issues/6156 ; `npm view vue-tsc peerDependencies` ; `npm view typescript@7.0.2 bin main exports --json` ; https://raw.githubusercontent.com/nuxt-ui-templates/dashboard-vue/main/package.json

### Bị bác hoặc chưa kiểm chứng được

Không có nhận định nào bị bác hay không kiểm chứng được (36/36 xác nhận). **Tuy vậy các chi tiết sau đã bị người rà soát sửa hoặc đánh dấu là suy luận, đừng dựa vào bản gốc:**
- ⚠️ giao-dien-09: `useToast` **không** nằm trong useDashboard.ts mà ở layouts/default.vue.
- ⚠️ giao-dien-21: `color: 'neutral'` **không** cho toast tối; chỉ ghi đè `toast.slots.root` sẽ để chữ tối trên nền tối.
- ⚠️ giao-dien-19: "chỉ giao diện sáng" là suy luận; bị phá nếu có `useColorMode()` ở nơi khác.
- ⚠️ giao-dien-23: hành vi trạng thái thu gọn đã lưu thắng giá trị ban đầu chỉ xác nhận từ mã nguồn, chưa thấy lúc chạy.
- ⚠️ giao-dien-26: `sticky` dùng cùng `virtualize` là suy luận (không có gì tắt nó), tài liệu không nói.
- ⚠️ giao-dien-28: lời khuyên "ô sửa mất focus và chữ chưa lưu khi hàng cuộn khỏi khung" là suy luận.
- ⚠️ giao-dien-35: "auto-import chạy trong test" là suy luận vì `ui()` có trong plugin.
- ⚠️ giao-dien-14: vô hiệu hóa Iconify API bằng resource không tới được là suy luận, chưa thử.
- ⚠️ Đề xuất gốc dùng `ui.colors.primary: 'neutral'`: chưa kiểm chứng và rủi ro (Nuxt UI ánh xạ lại `neutral` của Tailwind thành alias riêng, bảng gốc thành `old-neutral`).
- ⚠️ Đề xuất gốc `theme: { colors: [..., 'neutral'] }` vô ích: templates.ts luôn thêm 'neutral', sáu màu kia đã là mặc định.

### Cấu hình đề xuất

Dựa trên cấu trúc dashboard-vue, đã áp các chỉnh sửa của người rà soát.

1) Cài (chỉ máy dev; người dùng cuối nhận `dist/` đã build):
```powershell
cd "C:/Users/x/Desktop/Dự án có dấu/ui/web"
npm create vite@latest . -- --template vue-ts      # hoặc chép file từ template
npm i @nuxt/ui@4.12.0 vue@3.5.45 vue-router@5.4.0 tailwindcss@4.3.5 zod@4 @vueuse/core   # bản lúc dựng 10/11/2026; nâng: xem đầu mục 1
npm i -D vite@8 @vitejs/plugin-vue@6 typescript@6.0.3 vue-tsc@3.3.14 vitest@5.1.0 @vue/test-utils@2.5.1 happy-dom @iconify-json/lucide
```
- Ghim TypeScript 6.x (vue-tsc hỏng với TS 7).
- Định tuyến: khai báo route tay hoặc `vue-router/vite`, một component layout trong App.vue; tránh `vite-plugin-vue-layouts` (nếu cần layout plugin thì dùng `vite-plugin-vue-layouts-next`).
- Ràng buộc Node: không dùng `">=22.12"` (lọt Node 23, 25 mà vitest 5.1.0 loại). Dùng `devEngines` (xem mục 4) với `>=24.15 <25`, hoặc `"^22.12.0 || ^24.0.0 || >=26.0.0"`.

2) `vite.config.ts`:
```ts
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import ui from '@nuxt/ui/vite'
import { ICONS_DONG } from './src/icons-dong' // mảng tên 'lucide:...' dùng động

export default defineConfig({
  base: '/',
  plugins: [
    vue(),
    ui({
      colorMode: false,                          // chỉ giao diện sáng
      icon: { clientBundle: { scan: { globInclude: ['src/**/*.{vue,ts}'] }, icons: ICONS_DONG } },
      ui: {
        colors: { primary: 'zinc', neutral: 'zinc' },   // primary đen hoàn thiện bằng CSS
        button: { slots: { base: 'rounded-full' } },
        toast: { slots: {
          root: 'bg-inverted text-inverted ring-0',
          title: 'text-inverted',
          description: 'text-inverted/70',
          // còn icon và nút đóng: chỉnh rồi xem tận mắt
        } },
      },
    }),
  ],
  build: { outDir: 'dist', emptyOutDir: true, sourcemap: false },
  server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy: { '/api': 'http://127.0.0.1:8765' } },
})
```
- `globInclude` thay danh sách mặc định nên phải có cả `.vue`. Mọi tên ghép lúc chạy phải nằm trong `ICONS_DONG`; thiếu bộ icon thì build production lỗi (là chốt chặn tốt).
- Cổng proxy 8765 theo đề xuất máy chủ (mục 2); bản nghiên cứu giao diện ghi 8000.

3) `src/assets/css/main.css`:
```css
@import "tailwindcss";
@import "@nuxt/ui";
/* chỉ khi tự kèm phông bằng @font-face từ /fonts; không thì bỏ, dùng phông hệ thống */
@theme { --font-sans: 'Be Vietnam Pro', ui-sans-serif, system-ui, sans-serif; }
:root { --ui-primary: black; --ui-radius: 0.5rem; }
```

4) `src/main.ts`: `createApp(App).use(router).use(ui)` gắn vào `<div id="app" class="isolate">`. Không chép `useColorMode()` và đoạn theme-color trong App.vue của template. Chọn kiểu lịch sử router: xem Câu hỏi mở (hash history hay `app.frontend` + `createWebHistory`).

5) `App.vue`:
```vue
<script setup lang="ts">
import { vi } from '@nuxt/ui/locale'
import { extendLocale } from '@nuxt/ui/composables'
const viVN = extendLocale(vi, { messages: { table: { noData: 'Chưa có dữ liệu' } } })
const toaster = { position: 'top-right' as const, duration: 5000, max: 5 }
</script>
<template>
  <UApp :locale="viVN" :toaster="toaster" :tooltip="{ delayDuration: 300 }"><AppShell /></UApp>
</template>
```
AppShell: `<UDashboardGroup unit="rem" storage="local" storage-key="ban-shell">` + `<UDashboardSidebar v-model:collapsed="thuGon" collapsible resizable :default-size="16" :min-size="12" :max-size="22">` (các số này hiểu theo rem vì `unit="rem"`; mặc định là '%') với `<UNavigationMenu :collapsed="collapsed" :items="nhomMenu" orientation="vertical" tooltip popover/>` trong slot default; `nhomMenu` là `NavigationMenuItem[][]` có `{ label: 'Xử lý', type: 'label' }` đầu mỗi nhóm. Mỗi trang là `<UDashboardPanel id="...">` với `#header` (UDashboardNavbar + UDashboardToolbar) và `#body`.

6) Bảng 30.000 hàng:
```vue
<UTable ref="table" :data="rows" :columns="cols"
  :virtualize="{ estimateSize: 40, overscan: 10 }" sticky="header"
  :watch-options="{ deep: false }"
  v-model:column-visibility="an" v-model:column-filters="loc"
  v-model:sorting="sx" v-model:row-selection="chon"
  :get-row-id="r => String(r.id)" class="h-[calc(100svh-10rem)]" />
```
- `rows` để trong `shallowRef`; với `deep: false` sửa tại chỗ không vẽ lại, nên ghi sửa bằng cách thay mảng (hoặc thay đối tượng hàng).
- Ô sửa: `<UInput :model-value="row.original.x" @change="luu(row.original.id, 'x', $event)">` trong `#x-cell`, giữ bản sửa trong `Map` theo id, ghi khi blur/Enter.
- Đo hiệu năng thật (lọc/sắp xếp chạy luồng chính).

7) Tải lên: không dùng UFileUpload cho thư mục hay file 1 GB. Chọn thư mục bằng `useFileDialog({ directory: true, multiple: true })` (đọc `File.webkitRelativePath`); thư mục thả vào thì tự viết handler dùng `DataTransferItem.webkitGetAsEntry()`; gửi từng file tới endpoint FastAPI dạng luồng (mục 2), hiện `<UProgress :model-value="pct">`. UFileUpload ổn cho chọn vài file nhỏ.

8) `vitest.config.ts`:
```ts
import { defineConfig, mergeConfig } from 'vitest/config'
import viteConfig from './vite.config'
export default mergeConfig(viteConfig, defineConfig({
  test: { environment: 'happy-dom', setupFiles: ['./tests/setup.ts'], globals: true },
}))
```
- `mergeConfig(viteConfig)` mang theo `ui()` với `dts: true` (Nuxt UI dùng `dts: false` khi test) — cân nhắc tách config.
- `tests/setup.ts`: stub IntersectionObserver; **chỉ stub fetch cho host Iconify** (stub fetch toàn cục trả `{icons:{}}` sẽ phá test gọi `/api` của ứng dụng), hoặc dựa vào icon đã đóng gói bằng cách cài plugin ui trong helper mount. Component cần toast/tooltip/overlay thì mount trong wrapper có `<UApp>`, `global.plugins: [router]`.

9) Scripts: `"dev": "vite"`, `"build": "vite build"`, `"typecheck": "vue-tsc -p ./tsconfig.app.json"` (tsconfig đã có `noEmit: true`; chạy sau build/dev để .d.ts tồn tại), `"test": "vitest run"`. Nếu chép tsconfig.app.json của template: bỏ `types: ['vite-plugin-vue-layouts/client']` khi không dùng plugin layout; chỉ giữ mục `vueCompilerOptions.plugins` vue-router/volar khi dùng định tuyến theo file. Build `dist/` trước khi đóng gói Nuitka.

10) Kiểm tra không mạng: sau `vite build`, tìm 'http' trong `dist/` (chỉ nên còn URL nền bản đồ và link tài liệu); mở ứng dụng khi rút mạng và xem tab Network có gọi `api.iconify.design` không. Tùy chọn: `addAPIProvider('', { resources: ['http://127.0.0.1:1'] })` để icon sót lỗi ngay (chưa thử).

### Bẫy cần tránh
- vue-tsc + TypeScript 7.0.x lỗi lúc chạy; npm cài cặp này không cảnh báo. Ghim `typescript` 6.0.x.
- `vite-plugin-vue-layouts` 0.11.0 có peer vite ^4||^5, vue-router ^4: npm 11 có thể báo ERESOLVE (template dùng pnpm).
- Quét icon bỏ sót tên trong .ts/.js và tên ghép chuỗi; icon chưa đóng gói tải từ Iconify API công khai, không mạng thì hiện trống. Liệt kê tên động, cài mọi `@iconify-json/*` dùng tới.
- `scan.globInclude` thay chứ không cộng thêm danh sách mặc định.
- Trạng thái thu gọn thanh bên lưu trong localStorage/cookie đè `collapsed=true` ở lần sau, ref v-model có thể lệch.
- `primary: 'black'` trong `ui.colors` không chạy; `primary: 'neutral'` rủi ro.
- `useColorMode()` của VueUse (App.vue template) mặc định 'auto', thêm `.dark` trên máy để Windows chế độ tối, dù `colorMode: false`.
- Toast tối: ghi đè cả title, description, icon, nút đóng, không chỉ root.
- UTable: `watchOptions` mặc định `deep: true` → phản ứng sâu trên ~900.000 ô; đặt `deep: false`.
- UTable chỉ ảo hóa hàng: 30 cột của mỗi hàng hiện đều trong DOM; component nặng trong ô nhân chi phí. Ô nhập mất focus và trạng thái cục bộ khi hàng cuộn khỏi khung.
- UTable `virtualize` cần chiều cao cố định; không ghim hàng được khi ảo hóa.
- Thiếu `getRowId` → khóa theo chỉ số → sắp xếp/lọc có thể dùng lại DOM (cả ô nhập) cho bản ghi khác.
- UFileUpload không chọn/duyệt thư mục, không giới hạn kích thước, không tải lên thật. Đặt `webkitdirectory` lên input của nó sẽ bị `useFileDialog` đặt lại thành false mỗi lần mở.
- UTabs mặc định hủy nội dung tab ẩn; tab chứa bản đồ hay bảng lớn sẽ dựng lại mỗi lần chuyển nếu không đặt `unmount-on-hide=false`.
- Overlay của `useOverlay` không thấy `provide/inject` của trang; truyền props.
- Template dùng `createWebHistory`: mount StaticFiles thường sẽ 404 khi F5 ở route sâu nếu không có fallback SPA.
- `auto-imports.d.ts`, `components.d.ts` chỉ có sau khi Vite chạy; typecheck trên bản clone mới trước dev/build báo thiếu U*.
- Trong Vitest, `@iconify/vue` gọi fetch thật cho icon; stub fetch (chỉ cho Iconify).
- Template không có test, không có `@iconify-json/*`, dùng pnpm-lock; `npm install` sẽ giải phiên bản mới không theo lockfile.
- Bộ test của Nuxt UI không chỉ là `vue()` + `ui()` (còn plugin `nuxt-ui-test:components`); chép mỗi hai plugin là giản lược.
- TS 7 cũng sẽ làm hỏng mọi công cụ dùng API JS cổ điển của TypeScript (có thể cả typescript-eslint mà template dùng để lint — chưa kiểm).

### Câu hỏi mở
- Chưa kiểm: Vite 8, unplugin Nuxt UI (thư mục `.nuxt-ui` trong node_modules), vue-tsc và Vitest có chạy đúng trong đường dẫn có dấu cách và dấu tiếng Việt trên Windows không. Cần chạy thử `npm run build` / typecheck / test trong thư mục như vậy.
- Lớp Tailwind nào cho toast tối nhìn đúng (`bg-inverted` / `text-inverted`…): phải xem tận mắt.
- Chi phí thực của 30.000 × 30 trong UTable có `virtualize` (cả lọc, sắp xếp TanStack trên luồng chính); có cần lưới chuyên dụng không.
- `@iconify/vue` có còn gọi mạng cho icon đã `addIcon` khi tên ở dạng `i-lucide-x` so với `lucide:x` không (alias gạch nối chỉ đăng ký cho bộ có tiền tố chứa gạch nối). Cần thử trên trình duyệt không mạng.
- `experimental.componentDetection` (4.11+) đã đủ ổn định để giảm CSS cho bản đóng gói chưa.
- happy-dom (bản hiện tại 21.0.4) có ResizeObserver không, hay phải stub cho DashboardSidebar và bộ đo của virtualizer khi test.
- Sticky header cùng virtualize: kiểm trong lần chạy thử.
- `router: false` làm link thành thẻ `<a>` thường; vue-router là peer tùy chọn — chốt có dùng vue-router hay không (đề xuất: có).

---

## 2. Máy chủ: FastAPI + Uvicorn (SPA, tác vụ dài, tải lên, bảo mật localhost, Nuitka)

Phiên bản đã đọc mã: fastapi 0.162.2, starlette 1.9.0, uvicorn 0.54.0, python-multipart 0.0.32, anyio 4.15.1, nuitka 4.3.1 (cài trên máy dev). Chưa biên dịch, chưa chạy gì.

### Đã kiểm chứng

**Phục vụ SPA**
- FastAPI ≥ 0.138.0 có `app.frontend('/', directory='dist')` (và `router.frontend`), đăng ký thành route ưu tiên thấp: mọi path operation (/api/...) được khớp trước bất kể thứ tự đăng ký; cả khớp một phần (sai method → 405) cũng xử lý trước frontend. Nguồn: https://fastapi.tiangolo.com/tutorial/frontend/ ; https://github.com/fastapi/fastapi/blob/0.162.2/fastapi/applications.py ; https://fastapi.tiangolo.com/release-notes/
- Luật fallback của `app.frontend`: mặc định 'auto' trả 404.html (mã 404) nếu file tồn tại, không thì index.html (mã 200) chỉ cho GET/HEAD có Accept chứa `text/html` hoặc `application/xhtml+xml` (q≠0). JS/CSS/ảnh thiếu trả 404; method khác trả 404 (405 nếu đường dẫn là file tĩnh có thật). Nguồn: https://github.com/fastapi/fastapi/blob/0.162.2/fastapi/routing.py ; https://fastapi.tiangolo.com/tutorial/frontend/
- `StaticFiles(html=True)` của Starlette không phải fallback SPA: chỉ trả index.html cho URL thư mục, còn lại 404.html (404) hoặc HTTPException(404). Link sâu kiểu history của Vue Router sẽ 404 khi tải lại nếu không có route bắt tất cả; hash mode không cần gì ở server. Nguồn: https://github.com/Kludex/starlette/blob/1.9.0/starlette/staticfiles.py ; https://starlette.dev/staticfiles/ ; https://router.vuejs.org/guide/essentials/history-mode.html
- Với cách mount cổ điển, thứ tự quan trọng: `app.mount('/', StaticFiles(...))` đăng ký trước router /api nuốt hết yêu cầu API (StaticFiles trả 404/405). `app.frontend` tránh được vấn đề này. Nguồn: https://starlette.dev/routing/ ; https://github.com/Kludex/starlette/blob/1.9.0/starlette/routing.py ; https://fastapi.tiangolo.com/tutorial/static-files/
- Cả StaticFiles lẫn `app.frontend` không gửi Cache-Control. Response file có ETag (md5 của mtime+size), Last-Modified, Content-Length, Accept-Ranges; StaticFiles (và fallback của app.frontend) trả 304 cho If-None-Match / If-Modified-Since. Chính sách cache (no-cache cho index.html, max-age dài + immutable cho asset có hash) phải tự thêm. Nguồn: https://github.com/Kludex/starlette/blob/1.9.0/starlette/responses.py ; https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Caching ; https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cache-Control ; https://vite.dev/guide/build.html
- Content-Type của file tĩnh lấy từ module `mimetypes`, mà trên Windows đè registry lên bảng sẵn có; `mimetypes.add_type(type, ext)` ghi đè được. Python 3.13 không có .woff/.woff2. **Bằng chứng trên chính máy dev**: `guess_type('a.js')` → 'application/javascript', `'a.mjs'` → 'text/plain' (registry HKCR\.mjs Content Type = text/plain), `'a.woff2'` → None. Nguồn: https://docs.python.org/3/library/mimetypes.html ; https://github.com/Kludex/starlette/blob/1.9.0/starlette/responses.py ; https://github.com/mlflow/mlflow/issues/25747

**Tác vụ dài, nhật ký trực tiếp, SSE**
- FastAPI ≥ 0.135.0 có `fastapi.sse` (`response_class=EventSourceResponse`, `ServerSentEvent(data|raw_data, event, id, retry, comment)`), tự đặt `Cache-Control: no-cache`, `X-Accel-Buffering: no`, chèn `: ping` sau 15 s không có sự kiện. Generator chạy trong task producer riêng với memory stream 1 phần tử cùng task keepalive. Nguồn: https://fastapi.tiangolo.com/tutorial/server-sent-events/ ; https://github.com/fastapi/fastapi/blob/0.162.2/fastapi/sse.py ; https://github.com/fastapi/fastapi/blob/0.162.2/fastapi/routing.py
- Tự viết bằng `StreamingResponse(gen, media_type='text/event-stream')` thì phải tự lo: Content-Type text/event-stream, UTF-8, sự kiện kết thúc bằng dòng trống, dòng chú thích ':' khoảng 15 s một lần. Nguồn: https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events ; https://html.spec.whatwg.org/multipage/server-sent-events.html
- Dưới Uvicorn 0.54 (ASGI spec_version '2.3'), client ngắt kết nối sẽ hủy response luồng mà không cần thăm dò (`listen_for_disconnect` chạy song song). `await request.is_disconnected()` chỉ cần cho việc dài nằm ngoài generator. Nguồn: https://github.com/Kludex/uvicorn/blob/0.54.0/uvicorn/protocols/http/h11_impl.py ; https://github.com/Kludex/starlette/blob/1.9.0/starlette/responses.py ; https://uvicorn.dev/release-notes/
- Hủy chỉ xảy ra tại `await`: generator async không có await, hoặc generator `def` (chạy trong thread pool qua `iterate_in_threadpool`) vẫn chạy sau khi client đi cho tới hết bước hiện tại. Nguồn: https://fastapi.tiangolo.com/advanced/custom-response/ ; https://github.com/Kludex/starlette/blob/1.9.0/starlette/concurrency.py ; https://github.com/Kludex/starlette/discussions/3333
- EventSource tự kết nối lại (vài giây, chỉnh bằng `retry:` ms), gửi `Last-Event-ID`. Response không phải 200 hoặc không phải text/event-stream (ví dụ 204) làm dừng kết nối lại vĩnh viễn. Nguồn: https://html.spec.whatwg.org/multipage/server-sent-events.html ; https://fastapi.tiangolo.com/tutorial/server-sent-events/
- HTTP/1.1: trình duyệt cho 6 kết nối mỗi trình duyệt + origin, mỗi EventSource giữ một kết nối suốt đời, tính trên mọi tab. HTTP/2 gỡ giới hạn nhưng trình duyệt chỉ dùng HTTP/2 qua TLS, và HTTP/2 của Uvicorn (zttp) còn thử nghiệm. ("Fetch khác bị xếp hàng" là suy luận.) Nguồn: https://developer.mozilla.org/en-US/docs/Web/API/EventSource ; https://uvicorn.dev/concepts/http2/
- Graceful shutdown của Uvicorn chờ kết nối không giới hạn nếu không đặt `timeout_graceful_shutdown`; response đang stream không bị đóng bởi yêu cầu tắt → một luồng sự kiện mở làm Ctrl+C dừng ở "Waiting for connections to close" (Ctrl+C lần hai thì `force_exit`). Nguồn: https://github.com/Kludex/uvicorn/blob/0.54.0/uvicorn/server.py ; https://uvicorn.dev/release-notes/
- Windows: Uvicorn dùng ProactorEventLoop khi một tiến trình, SelectorEventLoop khi bật reload hoặc workers>1; SelectorEventLoop không chạy được subprocess asyncio và giới hạn 512 socket. Nguồn: https://github.com/Kludex/uvicorn/blob/0.54.0/uvicorn/loops/asyncio.py ; https://docs.python.org/3/library/asyncio-platforms.html
- Path operation và dependency `def` chạy trong thread worker được await; `async def` chạy thẳng trên event loop, gọi chặn ở đó làm đứng mọi yêu cầu. Nguồn: https://fastapi.tiangolo.com/async/ ; https://github.com/fastapi/fastapi/blob/0.162.2/fastapi/routing.py
- Thread pool là limiter mặc định của AnyIO: 40 token mỗi event loop, dùng chung với FileResponse, I/O của UploadFile, background task đồng bộ. Đổi trong loop đang chạy: `anyio.to_thread.current_default_thread_limiter().total_tokens = N`. Nguồn: https://starlette.dev/threadpool/
- Singleton trong tiến trình chỉ tồn tại một bản mỗi tiến trình; worker Uvicorn là tiến trình riêng (spawn), không chung bộ nhớ → "một tác vụ một lúc" giữ trong bộ nhớ đòi đúng một worker; handler đồng bộ chạy song song tới 40 luồng nên cần khóa. Nguồn: https://fastapi.tiangolo.com/deployment/concepts/ ; https://uvicorn.dev/settings/ ; https://github.com/Kludex/uvicorn/blob/0.54.0/uvicorn/_subprocess.py
- Tạo/đóng singleton trong `lifespan`: trước `yield` chạy trước yêu cầu đầu tiên, sau `yield` khi tắt; dict yield ra thành `request.state` (bản sao nông). Có `lifespan` thì handler startup/shutdown không được gọi. Starlette 1.0 bỏ on_startup/on_shutdown, nhưng FastAPI 0.162.2 vẫn tự cài lại (deprecated). Nguồn: https://fastapi.tiangolo.com/advanced/events/ ; https://starlette.dev/lifespan/
- Uvicorn chạy lifespan startup **trước** khi bind cổng; bind lỗi (cổng bận) thì ghi lỗi, chạy lifespan shutdown, thoát mã 3. Nguồn: https://github.com/Kludex/uvicorn/blob/0.54.0/uvicorn/server.py ; https://uvicorn.dev/release-notes/

**Tải lên, tải xuống**
- `UploadFile` dùng `SpooledTemporaryFile(max_size=1 MiB)`: lớn hơn thì ghi ra thư mục temp hệ thống, và FastAPI phân tích toàn bộ multipart trước khi chạy endpoint → file 1 GB ghi vào %TEMP% trước rồi mới chép. Nguồn: https://github.com/Kludex/starlette/blob/1.9.0/starlette/formparsers.py ; https://docs.python.org/3/library/tempfile.html ; https://fastapi.tiangolo.com/tutorial/request-files/
- Giới hạn multipart là mặc định Starlette mà tham số FastAPI không đổi được (FastAPI gọi `request.form()` không tham số): tối đa 1000 file và 1000 trường mỗi yêu cầu, vượt thì 400 "Too many files. Maximum number of files is 1000."; `max_part_size` (1 MiB) chỉ áp cho trường không phải file. Nguồn: https://github.com/Kludex/starlette/blob/1.9.0/starlette/requests.py ; https://starlette.dev/requests/ ; https://github.com/fastapi/fastapi/blob/0.162.2/fastapi/routing.py
- `request.stream()` trao thân yêu cầu từng khúc không đệm (dùng một lần; ClientDisconnect khi client đi); Uvicorn tạm dừng đọc socket khi hơn 64 KiB đang chờ → ghi thẳng 1 GB ra đích với bộ nhớ phẳng. Nguồn: https://starlette.dev/requests/ ; https://github.com/Kludex/uvicorn/blob/0.54.0/uvicorn/protocols/http/h11_impl.py
- Mặc định không tầng nào giới hạn kích thước thân: `max_body_size` của Starlette (1.6.0, cả ở route class) mặc định None và FastAPI 0.162.2 không dùng; Uvicorn không có tùy chọn (giới hạn duy nhất `h11_max_incomplete_event_size` 16 KiB cho dòng yêu cầu + header); python-multipart `max_size` vô hạn, tối đa 8 header × 4224 byte mỗi phần. Nguồn: https://github.com/Kludex/starlette/blob/1.9.0/starlette/applications.py ; https://uvicorn.dev/settings/ ; https://github.com/Kludex/python-multipart/blob/0.0.32/python_multipart/multipart.py
- Trình duyệt không tự gửi cấu trúc thư mục: `<input webkitdirectory>` cho FileList phẳng, mỗi File có `webkitRelativePath`, nhưng `FormData.append(name, file)` chỉ gửi tên file. Phải gửi đường dẫn tương đối riêng. Giá trị gửi lên (kể cả '/') tới nguyên vẹn ở `UploadFile.filename` (python-multipart chỉ bỏ tiền tố ổ đĩa/UNC) → server phải kiểm tra. Nguồn: https://developer.mozilla.org/en-US/docs/Web/API/HTMLInputElement/webkitdirectory ; https://developer.mozilla.org/en-US/docs/Web/API/FormData/append ; https://github.com/Kludex/python-multipart/blob/0.0.32/python_multipart/multipart.py
- `FileResponse(path, filename=...)` xử lý tên tiếng Việt: khi `quote(filename) != filename` (cả tên ASCII có dấu cách, dấu nháy) gửi `filename*=utf-8''<mã hóa %>` không kèm `filename=` ASCII; ngược lại `filename="..."`. `content_disposition_type` mặc định 'attachment', 'inline' để trình duyệt hiện PDF/ảnh. Nguồn: https://github.com/Kludex/starlette/blob/1.9.0/starlette/responses.py ; https://starlette.dev/responses/ ; https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Disposition
- FileResponse hỗ trợ Range (từ 0.39.0): Accept-Ranges luôn có, 206 + Content-Range một khoảng, multipart/byteranges nhiều khoảng (tối đa 100), 416 khi không thỏa, tôn trọng If-Range. FileResponse thường không bao giờ trả 304 (chỉ StaticFiles). Nguồn: https://github.com/Kludex/starlette/blob/1.9.0/starlette/responses.py ; https://starlette.dev/responses/ ; https://raw.githubusercontent.com/Kludex/starlette/main/docs/release-notes.md

**Bảo mật localhost**
- Uvicorn mặc định bind 127.0.0.1; nghe mạng (0.0.0.0) phải chủ động bật. Nguồn: https://uvicorn.dev/settings/ ; https://github.com/Kludex/uvicorn/blob/0.54.0/uvicorn/config.py
- `TrustedHostMiddleware(allowed_hosts=[...])` so hostname trong Host (bỏ cổng, không phân biệt hoa thường từ 1.9.0, IPv6 trong ngoặc), sai thì 400 'Invalid host header' — cách chặn DNS rebinding chuẩn. Nguồn: https://github.com/Kludex/starlette/blob/1.9.0/starlette/middleware/trustedhost.py ; https://vite.dev/config/server-options.html ; https://modelcontextprotocol.io/specification/2025-06-18/basic/transports
- Không cấu hình CORS chỉ ngăn site khác **đọc** response, không ngăn **gửi**: yêu cầu "simple" (GET/HEAD/POST, header an toàn, Content-Type x-www-form-urlencoded / multipart/form-data / text/plain) đi không preflight và server vẫn thực thi; CORSMiddleware cũng chuyển chúng vào app. Nguồn: https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS ; https://github.com/Kludex/starlette/blob/1.9.0/starlette/middleware/cors.py
- FastAPI ≥ 0.132.0 chỉ phân tích JSON khi Content-Type là application/json (hoặc +json); `strict_content_type=True` mặc định, sinh ra để chống CSRF không preflight trên ứng dụng localhost. Chỉ bảo vệ endpoint có thân JSON, không bảo vệ POST/DELETE không thân hay multipart. (Kiểm tra subtype luôn chạy; cờ chỉ quyết định khi thiếu Content-Type.) Nguồn: https://fastapi.tiangolo.com/advanced/strict-content-type/ ; https://github.com/fastapi/fastapi/blob/0.162.2/fastapi/routing.py
- Bắt buộc một header không thuộc danh sách an toàn (ví dụ `X-Requested-With`) cho yêu cầu đổi trạng thái buộc trình duyệt preflight mọi nơi gọi khác origin; không cài CORSMiddleware thì preflight không được duyệt và yêu cầu thật không được gửi. Nguồn: https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS ; https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html
- `Sec-Fetch-Site` (same-origin / same-site / cross-site / none) là header trang không tự đặt được, có trên mọi trình duyệt lớn từ 03/2023, chỉ gửi tới URL "potentially trustworthy" (gồm 127.0.0.0/8 và localhost). Nguồn: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Sec-Fetch-Site ; https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html
- Đối chiếu Streamlit: `server.enableXsrfProtection = true`, `server.enableCORS = true`, `server.maxUploadSize = 200` MB; kiểm XSRF bằng double-submit (cookie `_streamlit_xsrf` khớp header `X-Xsrftoken`, sai thì 403), chỉ áp cho route tải lên PUT/DELETE; WebSocket không cần XSRF, kênh chính dựa vào enableCORS (kiểm Origin). Nguồn: https://docs.streamlit.io/develop/api-reference/configuration/config.toml ; https://github.com/streamlit/streamlit/blob/develop/lib/streamlit/config.py

**Lỗi, khởi động, đóng gói, test**
- Handler `@app.exception_handler(Exception)` (hoặc 500) chạy trong ServerErrorMiddleware, gửi response rồi luôn raise lại; Uvicorn log 'Exception in ASGI application' kèm traceback → JSON 500 đã làm sạch và traceback trên console đi cùng nhau. `debug=True` trả trang traceback. Nguồn: https://github.com/Kludex/starlette/blob/1.9.0/starlette/middleware/errors.py ; https://starlette.dev/exceptions/ ; https://github.com/Kludex/uvicorn/blob/0.54.0/uvicorn/protocols/http/h11_impl.py
- `uvicorn.run(app_object)` hợp lệ cho một tiến trình không reload; reload hoặc workers>1 đòi chuỗi import, không thì log (mức warning) "You must pass the application as an import string to enable 'reload' or 'workers'." và thoát mã 3. Nguồn: https://github.com/Kludex/uvicorn/blob/0.54.0/uvicorn/main.py ; https://uvicorn.dev/deployment/
- Nuitka 4.3.1 có cấu hình sẵn cho các import bằng chuỗi của Uvicorn (implicit-imports cho uvicorn, uvicorn.lifespan, uvicorn.loops, uvicorn.protocols.http, uvicorn.protocols.websockets; viết lại lỗi để gợi ý `--include-module=`), không cần bật plugin. **Nhưng dữ liệu đó trễ so với uvicorn 0.54**: liệt kê websockets_impl chứ không có websockets_sansio_impl, không có zttp/zuvloop, loops.asyncio chỉ tới được qua loops.auto; `uvicorn.config` còn phụ thuộc ngầm `websockets.legacy.server`. Chưa biên dịch thử. Nguồn: https://github.com/Nuitka/Nuitka/blob/develop/nuitka/plugins/standard/standard.nuitka-package.config.yml ; https://github.com/Kludex/uvicorn/blob/0.54.0/uvicorn/config.py
- Thiết lập 'auto' của Uvicorn phụ thuộc gói có mặt lúc build: http chọn httptools nếu có, không thì h11; ws chọn websockets → wsproto → không; loop chọn uvloop → asyncio. Các gói này cùng watchfiles chỉ đi kèm `uvicorn[standard]`; `uvicorn` trần chỉ cần click và h11. Nguồn: https://github.com/Kludex/uvicorn/blob/0.54.0/uvicorn/protocols/http/auto.py ; https://uvicorn.dev/settings/
- Nuitka standalone: `--mode=standalone`; `--include-data-dir=SRC=DEST` chép đệ quy nhưng bỏ qua .py, .pyw, .pyc, .pyo, .pyi, .so, .pyd, .pyx, .dll, .dylib, .exe, .bin (dùng `--include-raw-dir` để chép hết). Lúc chạy tìm file theo `__file__` (hoặc `__compiled__.containing_dir`), không theo thư mục hiện hành. MinGW64 không chạy với Python 3.13+. Nguồn: https://nuitka.net/user-documentation/user-manual.html ; https://nuitka.net/user-documentation/common-issue-solutions.html
- Trong test, lifespan chỉ chạy khi dùng `with TestClient(app) as client:`; thay dependency bằng `app.dependency_overrides[goc] = thay`, đặt lại bằng `app.dependency_overrides = {}`. Nguồn: https://fastapi.tiangolo.com/advanced/testing-events/ ; https://fastapi.tiangolo.com/advanced/testing-dependencies/ ; https://starlette.dev/testclient/
- Từ Starlette 1.9.0 (18/10/2026), TestClient stream thân response: `client.stream('GET', url)` trả về khi có header, rời khối `with` hủy task app → test được SSE vô tận. Chưa chạy thử. Nguồn: https://raw.githubusercontent.com/Kludex/starlette/main/docs/release-notes.md ; https://github.com/Kludex/starlette/blob/1.9.0/starlette/testclient.py

### Bị bác hoặc chưa kiểm chứng được

- ❌ **BỊ BÁC — may-chu-31** (một phần). Nhận định gốc: trình duyệt gửi `Origin` trên **mọi** yêu cầu khác origin và trên yêu cầu cùng origin trừ GET/HEAD, nên server có thể từ chối yêu cầu đổi trạng thái không cùng origin. Ghi chú người rà soát: phần `Sec-Fetch-Site` đúng; nhưng MDN nói yêu cầu GET/HEAD khác origin ở chế độ no-cors (thẻ img, script, link) **không** có Origin, và Origin có thể là chuỗi `'null'` (iframe sandbox, tài liệu data:, chuyển hướng khác origin, một số Referrer-Policy). Phát biểu đúng: Origin đi kèm yêu cầu khác origin ở chế độ CORS và yêu cầu cùng origin không phải GET/HEAD, đôi khi là 'null'. **Đừng coi "không có Origin" là bằng chứng cùng origin.** Nguồn: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Origin
- ⚠️ Chi tiết khác đã được sửa hoặc chưa xác minh:
  - "Nuitka 4.3.5 là bản mới nhất" chưa xác nhận: `python -m nuitka --version` báo cài 4.3.1, có bản ổn định '4.3.4' (cache 3 ngày). Kiểm lại trước khi ghim.
  - Ghi chú trong câu hỏi mở rằng starlette 1.10.0 đổi xử lý Range của FileResponse: người rà soát không thấy điều này trong release notes 1.10.0 (chỉ multidict, nội bộ form parser, Match identity, deprecate FormMessage, sửa nhỏ) — chưa kiểm chứng.
  - Ghi đĩa từng khúc qua `anyio.open_file` (mỗi khúc một lượt qua thread pool 40 token): thông lượng chưa đo, gộp ghi khúc lớn hơn là suy luận.
  - "Các fetch khác bị xếp hàng sau 6 EventSource" là suy luận.

### Cấu hình đề xuất

**1) Phụ thuộc** — môi trường Nuitka biên dịch chỉ chứa gói được giao:
```powershell
python -m pip install "fastapi==0.162.2" "starlette==1.9.0" "uvicorn==0.54.0" "python-multipart==0.0.32"
python -m pip install httpx2 pytest    # chỉ cho dev/test
```
- Không dùng `fastapi[standard]` / `uvicorn[standard]` trong môi trường build. python-multipart không do fastapi kéo vào; FastAPI 0.162 bắt buộc `opentelemetry-api`.
- Ghim starlette (fastapi chỉ đòi >=0.46.0, nhưng TestClient stream cần ≥ 1.9.0).
- **Biên dịch từ venv sạch**: máy dev đang có `websockets` 17.3, và cấu hình Nuitka làm `uvicorn.config` kéo `websockets.legacy.server` dù `ws="none"`. Hoặc thêm `--nofollow-import-to=websockets` (chưa thử).

**2) App factory** (`ui/server/app.py`):
```python
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"

# Chạy trước khi dựng bất kỳ response nào: thắng registry Windows hỏng (.mjs = text/plain trên máy dev)
for ext, typ in {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css",
                 ".json": "application/json", ".svg": "image/svg+xml",
                 ".woff": "font/woff", ".woff2": "font/woff2"}.items():
    mimetypes.add_type(typ, ext)

@asynccontextmanager
async def lifespan(app: FastAPI):
    jobs = JobManager()          # chủ duy nhất của tác vụ đang chạy; cần workers=1
    try:
        yield {"jobs": jobs}     # -> request.state.jobs
    finally:
        jobs.close()

def create_app(*, port: int, dev: bool = False, web_dist: Path = WEB_DIST) -> FastAPI:
    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)  # /docs tải từ CDN
    app.include_router(api_router, prefix="/api")

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    async def _api_404(rest: str):          # để /api sai trả JSON 404, không rơi vào index.html
        raise HTTPException(404, "Không tìm thấy.")

    app.frontend("/", directory=web_dist, fallback="index.html")   # ưu tiên thấp, /api luôn thắng

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        return JSONResponse({"detail": "Lỗi hệ thống. Chi tiết nằm trong cửa sổ nhật ký."}, status_code=500)

    @app.exception_handler(RequestValidationError)
    async def _invalid(request: Request, exc: RequestValidationError):
        return JSONResponse({"detail": "Dữ liệu gửi lên không hợp lệ.",
                             "fields": [".".join(map(str, e["loc"])) for e in exc.errors()]}, status_code=422)

    origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
    if dev:
        origins |= {"http://localhost:5173", "http://127.0.0.1:5173"}
    app.add_middleware(CacheHeaders)                       # trong cùng
    app.add_middleware(LocalGuard, allowed_origins=origins)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"], www_redirect=False)  # ngoài cùng
    return app
```
- `add_middleware` chèn ở vị trí 0: cái thêm sau chạy trước.
- Không có CORSMiddleware. Khi dev, trình duyệt chỉ nói chuyện với Vite, Vite proxy `/api` tới `http://127.0.0.1:8765`.
- `fallback="index.html"` thay vì "auto": với "auto", một file 404.html lạc trong dist sẽ lặng lẽ tắt fallback SPA.
- Route `/api/{rest:path}` bắt tất cả: đề xuất của người rà soát (không có nó, GET /api/sai từ thanh địa chỉ với Accept text/html trả index.html mã 200). Phải đăng ký sau mọi route API thật.

**3) Chốt chặn và header cache** (ASGI thuần; Starlette 1.9 không có middleware CSRF / Fetch-Metadata):
```python
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}

class LocalGuard:
    def __init__(self, app, allowed_origins: set[str]):
        self.app, self.allowed = app, allowed_origins
    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].startswith("/api/"):
            h = Headers(scope=scope)
            site, origin = h.get("sec-fetch-site"), h.get("origin")
            unsafe = scope["method"] in UNSAFE
            ok = site in (None, "same-origin") or (site == "none" and not unsafe)  # same-site KHÔNG đủ
            if origin is not None and origin not in self.allowed:                 # gồm cả 'null'
                ok = False
            if unsafe and h.get("x-requested-with") != "app":                      # buộc preflight
                ok = False
            if not ok:
                await JSONResponse({"detail": "Yêu cầu bị từ chối."}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)

class CacheHeaders:
    def __init__(self, app):
        self.app = app
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                if path.startswith("/api/"):
                    headers.setdefault("Cache-Control", "no-store")
                elif path.startswith("/assets/") and message["status"] in (200, 206, 304):
                    headers["Cache-Control"] = "public, max-age=31536000, immutable"
                else:
                    headers["Cache-Control"] = "no-cache"
            await send(message)
        await self.app(scope, receive, send_wrapper)
```
- Theo sửa của người rà soát: "không có Origin" không chứng minh cùng origin cho GET; trên trình duyệt hiện đại `Sec-Fetch-Site` là tín hiệu tin cậy cho method an toàn. **Mọi endpoint GET phải không có tác dụng phụ**, vì trình duyệt cũ không gửi cả Sec-Fetch-Site lẫn Origin cho GET no-cors.
- `/assets/` giả định thư mục mặc định của Vite; kiểm bố cục dist thật.
- EventSource không gửi được header tùy chọn nên chỉ đòi header ở method không an toàn.

**4) Tác vụ dài và nhật ký: thăm dò (polling) là nền, SSE tùy chọn**
```python
@router.post("/jobs", status_code=202)
def start_job(spec: JobSpec, request: Request):          # def -> thread pool; start() giữ threading.Lock
    try:
        return request.state.jobs.start(spec)
    except Busy:
        raise HTTPException(409, "Đang có một tác vụ chạy.")

@router.get("/jobs/current")
def job_snapshot(request: Request, after: int = 0):      # {state, next, lines:[{seq,text}], finished}
    return request.state.jobs.read(after)

@router.get("/jobs/current/events", response_class=EventSourceResponse)   # tùy chọn
async def job_events(request: Request, after: int = 0,
                     last_event_id: Annotated[int | None, Header()] = None):
    cursor = last_event_id if last_event_id is not None else after
    jobs = request.state.jobs
    while True:
        snap = jobs.read(cursor)
        for line in snap.lines:
            yield ServerSentEvent(raw_data=line.text, id=str(line.seq), event="log")
        cursor = snap.next
        if snap.finished and not snap.lines:
            yield ServerSentEvent(data={"state": snap.state}, event="done")
            return
        await anyio.sleep(0.25)                          # điểm hủy khi tab đóng
```
- JobManager: một thread thường giữ `subprocess.Popen`, thêm dòng có số thứ tự vào bộ đệm có giới hạn dưới khóa (kèm file log). Không dùng subprocess asyncio (dưới `--reload` trên Windows là SelectorEventLoop). Không chạy tác vụ trong handler (40 token).
- Client: thăm dò 0,5–1 s khi có tác vụ và tab đang hiện, vài giây khi tab ẩn. Nếu dùng SSE: gọi `es.close()` khi nhận "done", giới hạn một tab.

**5) Tải lên** (tới 1 GB/file, cả thư mục): mỗi file một yêu cầu, thân thô, ghi luồng thẳng tới đích:
```python
@router.put("/uploads/{batch}/file")
async def put_file(batch: str, path: str, request: Request):   # ?path=<đường dẫn tương đối, mã hóa %>
    dest = safe_join(batch_dir(batch), path)   # chặn đường dẫn tuyệt đối, "..", ":", tên dành riêng; phải nằm trong gốc
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    size = 0
    try:
        async with await anyio.open_file(part, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_FILE_BYTES:
                    raise HTTPException(413, "Tệp quá lớn.")
                await f.write(chunk)
        os.replace(part, dest)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    return {"path": path, "size": size}
```
```js
for (const file of input.files) {   // <input type="file" webkitdirectory multiple>
  await fetch(`/api/uploads/${batch}/file?path=${encodeURIComponent(file.webkitRelativePath || file.name)}`,
    { method: "PUT", body: file, headers: { "Content-Type": "application/octet-stream", "X-Requested-With": "app" } })
}                                   // tối đa 2-3 song song
```
- Không dùng `list[UploadFile]` cho thư mục / file lớn (trần 1000 file, đệm toàn bộ vào %TEMP% rồi chép). `UploadFile` vẫn ổn cho form một file nhỏ.
- Cân nhắc gộp các khúc thành lần ghi lớn hơn (chưa đo).

**6) Tải xuống**
```python
@router.get("/files/{file_id}")
def get_file(file_id: str, download: bool = False):
    p = lookup(file_id)      # id phía server -> đường dẫn, không bao giờ nhận đường dẫn từ client
    return FileResponse(p, filename=p.name, content_disposition_type="attachment" if download else "inline")
```
Luôn truyền tên qua `filename=`; không tự dựng header (test không nên chờ `filename="..."` cho tên có dấu cách).

**7) Điểm vào** (`main.py`, file Nuitka biên dịch):
```python
import threading, time, webbrowser
import uvicorn
from ui.server.app import create_app

PORT = 8765   # cố định: đổi cổng là đổi origin, mất trạng thái lưu trong trình duyệt

def main() -> None:
    config = uvicorn.Config(create_app(port=PORT), host="127.0.0.1", port=PORT,
                            http="h11", ws="none", loop="asyncio", lifespan="on",
                            workers=1, reload=False, access_log=False,
                            timeout_graceful_shutdown=3, use_colors=False)
    server = uvicorn.Server(config)
    def open_when_ready():
        while not server.started and not server.should_exit:
            time.sleep(0.05)
        if server.started:
            webbrowser.open(f"http://127.0.0.1:{PORT}/")
    threading.Thread(target=open_when_ready, daemon=True).start()
    server.run()   # SystemExit(3) nếu cổng bận

if __name__ == "__main__":
    main()
```
- Truyền đối tượng app, một worker, không reload; h11/none/asyncio tường minh. Bắt SystemExit(3): có thể đã có bản khác chạy → gọi endpoint health rồi chỉ mở trình duyệt.
- `use_colors=False` quan trọng cho bản không console (formatter mặc định gọi `sys.stdout.isatty()` khi `use_colors` là None, mà sys.stdout có thể là None).

**8) Lệnh** (PowerShell):
```powershell
# dev: API có reload (cần chuỗi import), UI qua Vite
$env:FASTAPI_ENV = "development"   # app.frontend chỉ cảnh báo khi chưa có ui/web/dist
python -X utf8 -m uvicorn ui.server.dev:app --reload --host 127.0.0.1 --port 8765   # ui/server/dev.py: app = create_app(port=8765, dev=True)
cd "C:/Users/x/Desktop/Dự án có dấu/ui/web"; npm run dev

# build phát hành
cd "C:/Users/x/Desktop/Dự án có dấu/ui/web"; npm ci; npm run build
cd "C:/Users/x/Desktop/Dự án có dấu"
python -m nuitka --mode=standalone --msvc=latest `
  --include-data-dir="C:/Users/x/Desktop/Dự án có dấu/ui/web/dist=ui/web/dist" `
  --include-module=uvicorn.protocols.http.h11_impl --include-module=uvicorn.loops.asyncio --include-module=uvicorn.lifespan.on `
  --output-dir=build --report=build/nuitka-report.xml main.py
# chạy thử trên máy không có Python/Node: build\main.dist\main.exe, GET http://127.0.0.1:8765/ phải trả index.html
```
- Ba cờ `--include-module` **nên giữ** (cấu hình Uvicorn của Nuitka trễ so với 0.54), không chỉ "vô hại".
- Python 3.13 cần MSVC (VS 2022+) hoặc `--zig`. Nếu ẩn console (`--windows-console-mode=disable/attach`) thì thêm `--force-stderr-spec={PROGRAM_BASE}.err.txt`.

**9) Test** (`tests/test_server.py`):
```python
@pytest.fixture
def client(tmp_path):
    dist = tmp_path / "dist"; (dist / "assets").mkdir(parents=True); (dist / "index.html").write_text("<!doctype html>")
    app = create_app(port=8765, web_dist=dist)
    app.dependency_overrides[get_settings] = lambda: Settings(data_dir=tmp_path)
    with TestClient(app, base_url="http://127.0.0.1:8765", headers={"X-Requested-With": "app"}) as c:
        yield c
    app.dependency_overrides = {}

def test_spa_fallback(client):
    assert client.get("/so-theo-doi/12", headers={"Accept": "text/html"}).status_code == 200
    assert client.get("/assets/missing.js").status_code == 404
def test_bad_host_is_refused(client):
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 400
def test_cross_site_post_is_refused(client):
    r = client.post("/api/jobs", json={}, headers={"Sec-Fetch-Site": "cross-site", "Origin": "https://evil.example"})
    assert r.status_code == 403
def test_event_stream(client):   # cần starlette >= 1.9.0
    with client.stream("GET", "/api/jobs/current/events") as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        assert next(r.iter_lines()) is not None
# test_500_is_sanitized: TestClient(app, ..., raise_server_exceptions=False), assert "Traceback" not in r.text
```
Chạy: `python -X utf8 -m pytest tests/ -q`

### Bẫy cần tránh
- SSE "done" chưa phải kết thúc với trình duyệt: server đóng luồng thì EventSource kết nối lại sau vài giây và phát lại từ Last-Event-ID. Client phải `close()`, hoặc server trả 204 / mã khác 200 khi kết nối lại.
- 6 kết nối mỗi origin dùng chung cho luồng sự kiện, yêu cầu Range của PDF, tải lên, nền bản đồ do app phục vụ. Một EventSource mỗi tab + 3 tải lên song song có thể làm đứng UI.
- Luồng sự kiện mở chặn tắt Uvicorn vô hạn nếu không đặt `timeout_graceful_shutdown` (sau thời hạn log "Cancel N running task(s), timeout graceful shutdown exceeded").
- Generator SSE/stream viết `def` giữ một luồng pool mỗi client và không ngắt được; viết `async def` có `await` thật trong vòng lặp.
- EventSource không gửi header tùy chọn; luật "header tùy chọn mọi yêu cầu" sẽ phá luồng — chỉ áp cho POST/PUT/PATCH/DELETE.
- Tải thư mục qua một yêu cầu multipart lỗi ở file thứ 1001 (400 'Too many files'); trường văn bản kèm cũng trần 1000.
- Multipart ghi tạm vào thư mục temp hệ thống (thường ổ C:) trước: file 1 GB cần 1 GB trống ở đó và bị ghi hai lần.
- Đường dẫn tương đối từ client là dữ liệu do kẻ tấn công kiểm soát: chặn tuyệt đối, '..', ký tự ổ đĩa và ':', kiểm đường dẫn đã resolve nằm trong thư mục đích. Starlette chỉ làm việc này cho StaticFiles.
- Header mã hóa latin-1: đưa chữ tiếng Việt vào header tự dựng → UnicodeEncodeError → 500. Dùng `FileResponse(filename=...)`, mã hóa % cho chỗ khác.
- Thiếu Cache-Control, trình duyệt có thể dùng index.html cũ theo heuristic sau khi cập nhật, gọi asset hash không còn → trang trắng.
- Registry Windows map sai .js/.mjs → trình duyệt từ chối module script → trang trắng (đã thấy .mjs = text/plain trên máy dev). Đăng ký `mimetypes.add_type` lúc khởi động.
- `strict_content_type` chỉ bảo vệ endpoint thân JSON; POST không thân (như "hủy tác vụ") và mọi upload multipart vẫn bị gọi được từ web khác nếu không kiểm Sec-Fetch-Site / Origin / header tùy chọn.
- `Sec-Fetch-Site: same-site` không phải same-origin: MDN nói cổng bị bỏ qua khi xác định site, nên web server cục bộ ở cổng khác là same-site. Chỉ chấp nhận same-origin cho yêu cầu đổi trạng thái (MDN không nói riêng về host IP nên với 127.0.0.1 là "nhiều khả năng", chưa chứng minh). https://developer.mozilla.org/en-US/docs/Glossary/Site
- Origin vắng mặt hoặc là 'null' (xem nhận định bị bác may-chu-31).
- `app.frontend(fallback='index.html')`: GET tới /api/... không tồn tại với Accept text/html trả index.html 200 thay vì JSON 404 → thêm route bắt tất cả /api.
- TestClient mặc định: Host 'testserver' (TrustedHostMiddleware trả 400 nếu không đặt base_url hợp lệ), raise lỗi server trừ khi `raise_server_exceptions=False`, httpx thường gây StarletteDeprecationWarning → cài httpx2.
- Dev và bản đóng gói khác nhau trên Windows: `uvicorn --reload` chạy SelectorEventLoop (không subprocess asyncio, 512 socket), binary một tiến trình chạy ProactorEventLoop.
- Lifespan startup chạy trước khi bind cổng: bản thứ hai chạy code startup rồi thoát mã 3; startup không được có tác dụng phụ (như tiếp tục tác vụ).
- Binary biên dịch: reload vô nghĩa; workers>1 cần chuỗi import + multiprocessing spawn, chạy lại exe (Nuitka gọi là nguy cơ tự thực thi / fork-bomb). Giữ workers=1.
- Bản không console: sys.stdout/stderr có thể là None; traceback mất nếu không có console. Chưa thử trong build Nuitka.
- /docs và /redoc tải JS/CSS từ CDN, không chạy offline: tắt hoặc tự host. https://fastapi.tiangolo.com/how-to/custom-docs-ui-assets/
- `app.frontend` (check_dir mặc định) raise RuntimeError khi tạo app nếu thiếu dist (trừ khi `FASTAPI_ENV=development`, chỉ cảnh báo và hoãn lỗi tới lúc có yêu cầu). Test và dev cần dist đã build hoặc dist giả.
- `--include-data-dir` lặng lẽ bỏ .py, .pyd, .dll, .exe, .bin.
- Cổng ngẫu nhiên mỗi lần chạy, hoặc trộn 127.0.0.1 với localhost, đổi origin → localStorage (chia theo origin) mất cột ẩn, bộ lọc đã lưu.
- Python 3.13 trên Windows có thể log 'ConnectionResetError: [WinError 10054]' từ `_ProactorBasePipeTransport._call_connection_lost` khi tab đóng/hủy luồng; bản sửa CPython (issue 160429) chỉ có cho nhánh 3.14, 3.15. https://github.com/python/cpython/issues/160429
- Chrome 142+ hỏi quyền trước khi site công khai gọi địa chỉ loopback (Local Network Access), nhưng WebSocket chưa nằm trong đó và trình duyệt khác khác nhau: chỉ là phần thưởng, không phải biện pháp kiểm soát. https://developer.chrome.com/blog/local-network-access
- Môi trường build có websockets → bị kéo vào dist dù ws="none" (biên dịch từ venv sạch).

### Câu hỏi mở
- Chưa biên dịch: Nuitka 4.3.x có build FastAPI 0.162.2 (phụ thuộc mới opentelemetry-api, annotated-doc, typing-inspection) và Uvicorn 0.54.0 thành exe standalone chạy được mà không cần cờ thêm không? Cần một lần build thật.
- Tìm ui/web/dist theo `__file__` trong gói con có resolve đúng trong dist standalone như khi chạy mã nguồn không?
- Nuitka có nhận đường dẫn dự án có dấu cách và dấu tiếng Việt cho `--include-data-dir` và `--output-dir` không (changelog 4.3 có nhắc sửa lỗi đường dẫn trình biên dịch C không mã hóa được)?
- Có cần tải lên HTTP không? Trình duyệt và server cùng máy; hộp chọn file/thư mục phía server trả đường dẫn sẽ khỏi chép 1 GB qua loopback. Nếu tải từ máy khác thì bind 127.0.0.1 không còn hợp và cần xác thực.
- Người vận hành thường mở bao nhiêu tab? Quyết định có cần SSE bên cạnh polling, và có cần một luồng dùng chung (tab trưởng).
- Cổng cố định nào; khi bận thì nhận ra bản đang chạy và chỉ mở trình duyệt, hay chuyển cổng khác và chấp nhận mất dữ liệu lưu theo origin?
- Chính sách console cho bản đóng gói: hiện console (đọc được traceback, như launcher hiện tại) hay ẩn console + file log? Quyết định `use_colors` / `log_config` và `--force-stderr-spec`.
- Người dùng/tiến trình khác trên cùng máy (máy dùng chung, remote desktop) có nằm trong mô hình đe dọa không? Kiểm Host và Origin không chặn được tiến trình cục bộ; bước tiếp theo là token bí mật mỗi lần chạy.
- EventSource qua proxy dev của Vite có bị đệm không? Chưa kiểm; nếu đệm thì phát triển luồng trực tiếp với cổng API.
- Gửi bảng 30.000 × 30 thế nào (một JSON hay chia trang/khúc)? Chưa đo thời gian tuần tự hóa và kích thước.
- Lên starlette 1.10.0 (24/10/2026) hay giữ 1.9.0? Chỉ đọc mã 1.9.0.
- Tiến độ tải lên trên UI: `fetch()` không cho tiến độ upload, XMLHttpRequest thì có — quyết định phía frontend.
- Thông lượng ghi 1 GB theo từng khúc qua thread pool chưa đo.

---

## 3. Bản đồ thửa đất và biểu đồ

### Đã kiểm chứng

**Leaflet**
- Leaflet bản ổn định mới nhất 1.9.4 (18/05/2023), BSD-2-Clause, không có dependency; leaflet.js 147.552 B, leaflet.css 14.806 B. Nguồn: `npm view leaflet version license dist-tags time --json` ; https://unpkg.com/leaflet@1.9.4/dist/?meta
- Leaflet 2.0 vẫn là bản thử: dist-tag beta 2.0.0-beta.3 (10/11/2026; beta.1 02/11, beta.2 06/11), latest vẫn 1.9.4; trang reference đã theo 2.0.0-beta.3 và nói API còn có thể đổi. Nguồn: `npm view leaflet dist-tags time --json` ; https://leafletjs.com/reference.html ; https://leafletjs.com/reference-1.9.4.html
- Leaflet 2.0 không tương thích mã 1.9: phát hành ES module, bỏ UMD, thay hàm factory (L.marker()) bằng constructor (new Marker()), bỏ default export, bỏ tùy chọn preferCanvas (dùng `renderer: new Canvas()`), thêm FullscreenControl. beta.1 vẫn có bản `leaflet-global.js` nên "không có L toàn cục" chỉ đúng khi import ESM; beta.2 làm phần tử canvas renderer không nhận sự kiện con trỏ (#10523, phá vỡ). Nguồn: https://raw.githubusercontent.com/Leaflet/Leaflet/main/CHANGELOG.md
- Leaflet 1.9.4 vẽ mọi Path bằng SVG trừ khi `preferCanvas: true` hoặc `renderer: L.canvas()`; renderer padding mặc định 0.1, Canvas tolerance 0; nét đứt chạy trên Canvas, `className` chỉ cho SVG. Nguồn: https://leafletjs.com/reference-1.9.4.html ; https://raw.githubusercontent.com/Leaflet/Leaflet/v1.9.4/src/layer/vector/Canvas.js
- Canvas renderer 1.9.4 không có chỉ mục không gian: hover (giãn 32 ms) và click duyệt mọi layer bằng `_containsPoint`; mỗi lần vẽ lại duyệt mọi layer so `_pxBounds`. Nguồn: Canvas.js ở trên.
- `L.geoJSON` tạo một layer mỗi feature (GeoJSON kế thừa FeatureGroup), có style, onEachFeature, filter; đổi dữ liệu bằng `clearLayers()` rồi `addData()`, hai hàm này không nhận/đổi khung nhìn (giữ khung nhìn là suy luận). Nguồn: https://leafletjs.com/reference-1.9.4.html
- Tooltip cố định tốn kém ở 1.x: 2.000 tooltip ~190 ms mỗi lần zoom, cache kích thước còn ~23 ms; bản sửa chỉ có ở 2.0.0-beta.3. Issue #6734: hơn 300 tooltip cố định gây CPU +20–50 %. Nguồn: https://github.com/Leaflet/Leaflet/pull/6948 ; https://github.com/Leaflet/Leaflet/issues/6734
- Trang bản đồ Streamlit hiện tại (`ui/views/5_ban_do.py`) đã là JavaScript Leaflet viết tay chèn qua folium: năm nền (hai URL mt1.google.com, Esri World_Imagery native 18, tile.openstreetmap.org, 'Không nền' URL rỗng), `L.svg` renderer theo pane, hai `L.geoJSON` với `bindTooltip(..., {sticky: true})`, nhãn bằng `L.marker` + `L.divIcon`, `folium.Map(..., tiles=None, max_zoom=22, attributionControl=False)`. Dòng 38–40 ghi người dùng chọn ngày 23/10/2026 không hiện attribution và dùng URL Google không chính thức cho nội bộ. Nguồn: ui/views/5_ban_do.py (dòng 38–48, 198–257, 1420)
- `@vue-leaflet/vue-leaflet` không ra bản mới từ 0.10.1 (16/06/2023), peer `leaflet ^1.6.0`, MIT. Nguồn: `npm view @vue-leaflet/vue-leaflet version license peerDependencies time --json`

**MapLibre GL JS**
- Bản mới nhất 6.17.0 (07/11/2026; 6.0.0 ngày 22/07/2026), BSD-3-Clause; maplibre-gl.mjs 1.110.272 B, maplibre-gl-worker.mjs 520.114 B, maplibre-gl.css 71.596 B. Nguồn: `npm view maplibre-gl version license time --json` ; https://unpkg.com/maplibre-gl@6.17.0/dist/?meta
- v6 chỉ là ES module; dự án dùng bundler phải gọi `setWorkerUrl()` một lần; với Vite import `'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'`. CSP khi tự host worker: `worker-src 'self'`, `img-src data: blob: 'self'`; không còn bản CSP riêng. Exports của gói có '.' (types + import) **và** './dist/*', './package.json' — import worker dựa vào './dist/*'. Nguồn: https://maplibre.org/maplibre-gl-js/docs/ ; https://maplibre.org/maplibre-gl-js/docs/guides/v5-to-v6-migration-guide/ ; `npm view maplibre-gl exports type --json`
- v6 bắt buộc WebGL2 (bỏ WebGL1 ở 6.0.0); thiếu WebGL2 thì constructor Map ném `GPUInitializationError` (lớp được export). MapOptions: maxZoom mặc định 22 (0–24), `attributionControl` nhận `{compact: true}`. Nguồn: https://maplibre.org/maplibre-gl-js/docs/guides/v5-to-v6-migration-guide/ ; https://maplibre.org/maplibre-gl-js/docs/API/type-aliases/MapOptions/ ; https://developer.mozilla.org/en-US/docs/Web/API/WebGL2RenderingContext ; https://learn.microsoft.com/windows/whats-new/windows-11-requirements
- Nguồn GeoJSON được cắt tile nội bộ; `setData()` nhận đối tượng hoặc URL (docs khuyên URL cho file lớn), trả Promise, không có tham số camera; `updateData(diff)` cần id duy nhất. Mặc định source: maxzoom 18, buffer 128, tolerance 0.375. Nguồn: https://maplibre.org/maplibre-gl-js/docs/API/classes/GeoJSONSource/ ; https://maplibre.org/maplibre-style-spec/sources/
- feature-state (hover, chọn) cần id (từ dữ liệu, `promoteId` hoặc `generateId` — generateId gán theo chỉ số mảng); chỉ dùng trong thuộc tính paint, không dùng trong layout hay filter; sau `setData` có thể phải áp lại state. Nguồn: https://maplibre.org/maplibre-style-spec/expressions/ ; https://maplibre.org/maplibre-style-spec/layers/ ; https://maplibre.org/maplibre-gl-js/docs/API/classes/Map/
- Nhãn chữ không cần mạng: từ 5.11.0, style không có `glyphs` thì `text-font` là tên phông cục bộ. text-font mặc định 'Open Sans Regular'/'Arial Unicode MS Regular' nên phải đặt tên phông cục bộ tường minh. `text-allow-overlap` mặc định false (có xử lý va chạm nhãn). Nguồn: https://maplibre.org/maplibre-style-spec/glyphs/ ; https://maplibre.org/maplibre-style-spec/layers/
- Lớp symbol trên nguồn polygon có thể đặt một nhãn ở mỗi tile polygon chạm tới; issue #5042 mở từ 13/11/2024, chưa ai làm. Cách thường dùng: lớp điểm riêng mỗi polygon một điểm nhãn. Nguồn: https://github.com/maplibre/maplibre-gl-js/issues/5042
- Có `FullscreenControl` sẵn (sự kiện fullscreenstart/fullscreenend; không có requestFullscreen thì dùng CSS); tùy chọn `container` chỉ xuất hiện trong ví dụ, không có trong danh sách tùy chọn. Nguồn: https://maplibre.org/maplibre-gl-js/docs/API/classes/FullscreenControl/
- Hướng dẫn GeoJSON lớn của MapLibre: bỏ thuộc tính thừa, giảm độ chính xác tọa độ ~6 chữ số, minify, tải từ URL, chia khúc/tile; **cũng khuyên nén GeoJSON, hạ maxZoom của nguồn GeoJSON và minZoom của layer để tăng hiệu năng, và dùng vector tile / tile phía server (Martin) cho dữ liệu rất lớn**. Không nêu ngưỡng kích thước. Câu "6 chữ số ≈ 1 cm" của guide mâu thuẫn RFC 7946 (≈ 10 cm). Nguồn: https://maplibre.org/maplibre-gl-js/docs/guides/large-data/ ; https://github.com/maplibre/maplibre-gl-js/blob/main/docs/guides/large-data.md

**OpenLayers, wrapper Vue, Vue**
- OpenLayers 10.11.0 (04/10/2026), BSD-2-Clause: VectorLayer Canvas có `declutter` (mặc định false), renderBuffer 100; VectorSource dùng R-tree mặc định; docs cảnh báo dữ liệu vector rất lớn có thể chậm khi pan/zoom và chỉ sang VectorImageLayer; ví dụ WebGL vector ghi "không thuộc API ổn định"; có ví dụ layer swipe bằng clip ở prerender/postrender. Nguồn: `npm view ol version license time --json` ; https://openlayers.org/en/latest/apidoc/module-ol_layer_Vector-VectorLayer.html ; https://openlayers.org/en/latest/apidoc/module-ol_layer_VectorImage-VectorImageLayer.html ; https://openlayers.org/en/latest/apidoc/module-ol_source_Vector-VectorSource.html ; https://openlayers.org/en/latest/examples/webgl-vector-layer.html ; https://openlayers.org/en/latest/examples/layer-swipe.html
- Wrapper Vue: `@indoorequal/vue-maplibre-gl` 9.0.1 (08/08/2026) peer `maplibre-gl ^6`; `vue-maplibre-gl` 5.6.1 chỉ peer `maplibre-gl ^5.17`; `vue3-openlayers` 12.2.2 (24/02/2026) kéo jspdf, file-saver, dom-to-image-more, ol-ext, ol-contextmenu, @turf/buffer, @turf/helpers, proj4. Cả ba MIT. Nguồn: `npm view <pkg> version license peerDependencies dependencies time --json`
- Docs Vue: đối tượng lớp bên thứ ba phức tạp không nên reactive (`markRaw`); cấu trúc dữ liệu lớn dùng `shallowRef`, chỉ `.value` là reactive. Nguồn: https://vuejs.org/api/reactivity-advanced.html ; https://vuejs.org/guide/best-practices/performance.html

**folium và nền bản đồ**
- folium 0.20.0 (16/06/2025, MIT; có 1.0.0rc1 26/07/2026); HTML sinh ra tải Leaflet 1.9.4, jQuery 3.7.1, Bootstrap 5.2.2, Leaflet.awesome-markers từ CDN công khai. Nguồn: https://pypi.org/pypi/folium/json ; https://raw.githubusercontent.com/python-visualization/folium/main/folium/folium.py
- folium tra tên nền qua xyzservices (mặc định 'OpenStreetMap'); URL tùy chọn thiếu `attr` ném ValueError 'Custom tiles must have an attribution.' Nguồn: folium.py ; https://raw.githubusercontent.com/python-visualization/folium/main/folium/raster_layers.py
- Tính năng folium cần thay thế đều là lớp mỏng trên Leaflet: LayerControl(position='topright', collapsed=True, autoZIndex=True), Popup, Tooltip(sticky=True), GeoJson(style_function, highlight_function, tooltip, popup, zoom_on_click=False, embed=True), fit_bounds(bounds, padding, max_zoom), prefer_canvas, plugins.Fullscreen (leaflet.fullscreen 3.0.0 từ jsdelivr). Nguồn: https://raw.githubusercontent.com/python-visualization/folium/main/folium/map.py ; https://raw.githubusercontent.com/python-visualization/folium/main/folium/features.py ; https://raw.githubusercontent.com/python-visualization/folium/main/folium/plugins/fullscreen.py
- URL Esri World Imagery: `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}`; tile JPEG 256 px, EPSG:3857, mức 0–23; ghi công hiện tại 'Source: Esri, Vantor, Earthstar Geographics, and the GIS User Community' (khác chuỗi cũ trong leaflet-providers); exportTilesAllowed false. Nguồn: https://raw.githubusercontent.com/leaflet-extras/leaflet-providers/master/leaflet-providers.js ; https://raw.githubusercontent.com/geopandas/xyzservices/main/provider_sources/leaflet-providers-parsed.json ; https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer?f=pjson
- Giấy phép Esri (Master License Agreement; tóm tắt cập nhật 21/04/2025): phải dùng cùng phần mềm Esri hoặc thuê bao ArcGIS Online, ghi công Esri và nhà cung cấp; cấm thu thập tile có hệ thống, phân phối lại tile, tải về/tự host nội dung Esri; dùng offline chỉ qua Esri Content Packages với phần mềm Esri; cấm dùng thương mại nội dung Living Atlas. Item World Imagery nói không dùng để xuất tile offline, chỉ sang item 'World Imagery (for Export)'. Nguồn: https://www.arcgis.com/sharing/rest/content/items/10df2279f9684e4a9f6a7f08febac2a9?f=json ; https://www.esri.com/content/dam/arcgisonline/docs/tou_summary.pdf ; https://developers.arcgis.com/maplibre-gl-js/maps/raster-tile-basemaps/display-a-map/
- Chính sách tile OpenStreetMap: ghi công hiện rõ (không giấu sau nút bật/tắt), trình duyệt phải gửi Referer hợp lệ, cấm tải hàng loạt/offline, không cam kết sẵn sàng. Nguồn: https://operations.osmfoundation.org/policies/tiles/
- RFC 7946: tọa độ WGS 84 kinh độ trước vĩ độ; 6 chữ số thập phân ≈ 10 cm; từ 6 lên 15 chữ số có thể gần gấp đôi kích thước; media type `application/geo+json`. Nguồn: https://datatracker.ietf.org/doc/html/rfc7946

**Truyền dữ liệu (FastAPI)**
- GZipMiddleware của Starlette: minimum_size 500, compresslevel 9, chỉ gzip; bỏ qua response đã có Content-Encoding, 206, pathsend, kiểu bị loại (mặc định có text/event-stream); từ 1.4.0 nén khúc ≥ 128 KiB trong thread với CapacityLimiter(40) riêng. Nguồn: https://raw.githubusercontent.com/Kludex/starlette/main/starlette/middleware/gzip.py ; https://starlette.dev/middleware/ ; https://starlette.dev/release-notes/
- Mức nén đổi CPU lấy kích thước: ví dụ của FastAPI dùng compresslevel=5; zlib: 1 nhanh nhất, 9 chậm nhất, mặc định tương đương 6. Không có số đo. Nguồn: https://fastapi.tiangolo.com/advanced/middleware/ ; https://docs.python.org/3/library/zlib.html
- Trả thẳng đối tượng Response thì không chuyển đổi, không lọc response model; trả dữ liệu không có response model thì đi qua `jsonable_encoder` + JSONResponse; hàm `def` chạy trong threadpool. Nguồn: https://fastapi.tiangolo.com/advanced/custom-response/ ; https://fastapi.tiangolo.com/async/

**Biểu đồ**
- Trang tiến độ hiện tại (`ui/views/9_tien_do.py`) dùng Altair cho ba kiểu: cột chồng (dọc, hoặc ngang khi yêu cầu), đường một chuỗi có điểm, đường nhiều chuỗi theo ngày có chú thích dưới và tooltip. (Số lời gọi `alt.Chart`: xem mục bị bác.) Nguồn: ui/views/9_tien_do.py dòng 50–58, 264, 284
- Altair 6.3.0 (BSD-3-Clause, Python ≥ 3.11; phụ thuộc jinja2, jsonschema, narwhals, packaging, typing-extensions — không có pandas, vl-convert) nhắm Vega-Lite 6; `chart.to_json()` trả spec; template HTML tải vega@6, vega-lite@6, vega-embed@7 và gọi `vegaEmbed('#vis', spec, opt)`. Nguồn: https://pypi.org/pypi/altair/json ; https://altair-viz.github.io/user_guide/saving_charts.html
- Phía trình duyệt cần vega 6.4.0, vega-lite 6.5.0, vega-embed 7.3.0 (BSD-3-Clause), bản min tổng ~839 KB trước nén. Nguồn: `npm view vega/vega-lite/vega-embed ...` ; https://unpkg.com/vega@6.4.0/build/?meta ; https://unpkg.com/vega-lite@6.5.0/build/?meta ; https://unpkg.com/vega-embed@7.3.0/build/?meta
- Vega biên dịch biểu thức bằng Function constructor (CSP không có unsafe-eval chặn); đường an toàn CSP là trình thông dịch AST (`ast: true`, vega-interpreter), chậm hơn ~10 %. Nguồn: https://vega.github.io/vega/usage/interpreter/ ; https://raw.githubusercontent.com/vega/vega-embed/main/src/embed.ts
- vega-embed cần cấu hình cho offline tiếng Việt: menu actions mặc định có link Vega Editor online; chèn `<style id='vega-embed-style'>` trừ khi `defaultStyle: false`; d3-format 3.1.0 và d3-time-format 4.1.0 không có locale vi-VN. Nguồn: https://raw.githubusercontent.com/vega/vega-embed/main/README.md ; https://unpkg.com/d3-format@3.1.0/locale/?meta ; https://unpkg.com/d3-time-format@4.1.0/locale/?meta
- Template dashboard của Nuxt UI không còn dùng Unovis: commit 25858b2 'feat: replace Unovis with UChart' (#121, 20/10/2026) bỏ @unovis/ts, @unovis/vue, thêm @tanstack/charts; package.json hiện có `@nuxt/ui ^4.12.0`, `@tanstack/charts ^1.5.0`. Nguồn: https://github.com/nuxt-ui-templates/dashboard-vue/commit/25858b2 ; https://raw.githubusercontent.com/nuxt-ui-templates/dashboard-vue/main/package.json
- Nuxt UI 4.12.0 thêm UChart dựa trên TanStack Charts (peer tùy chọn `@tanstack/charts ^1`, MIT, đăng lần đầu 29/07/2026, 1.0.0 ngày 03/10, 1.5.0 ngày 07/11/2026); vẽ SVG; type line, area, bar, donut; `stacked` cho area và bar; **không có cột ngang** (Chart.vue chỉ dùng barY; TanStack có barX và stack dùng qua prop `definition`). Số định dạng bằng `Intl.NumberFormat` theo locale từ useLocale. Nguồn: https://github.com/nuxt/ui/releases/tag/v4.12.0 ; https://ui.nuxt.com/docs/components/chart ; https://raw.githubusercontent.com/nuxt/ui/v4/src/runtime/components/Chart.vue ; https://raw.githubusercontent.com/TanStack/charts/main/docs/reference/index.md
- `@unovis/vue` 1.8.0 (Apache-2.0) thêm CSS lúc chạy trong `<style data-unovis>` (nonce qua `window.UNOVIS_NONCE`, cần `style-src-attr 'unsafe-inline'`); `@unovis/ts` phụ thuộc leaflet 1.7.1, maplibre-gl ^6.7.0, three ^0.135.0, elkjs ^0.10.0. Nguồn: `npm view @unovis/vue ...` ; https://unovis.dev/docs/guides/csp
- Chart.js 4.6.1 (MIT, 22/10/2026) tree-shake được, cột ngang bằng `indexAxis: 'y'`, cột chồng bằng `scales.x.stacked / scales.y.stacked`; wrapper vue-chartjs 5.3.4 (MIT); chart.umd.min.js 210.082 B. ECharts 6.1.0 (Apache-2.0) có file ngôn ngữ langVI. So sánh của TanStack (tự đo, gzip): TanStack Charts 43–50 kB, Chart.js 46–60 kB, ECharts 157–177 kB. (Trang được trích không nói Chart.js vẽ bằng canvas.) Nguồn: https://www.chartjs.org/docs/latest/getting-started/integration.html ; https://www.chartjs.org/docs/latest/charts/bar.html ; https://unpkg.com/chart.js@4.6.1/dist/?meta ; https://github.com/apache/echarts/tree/master/src/i18n ; https://raw.githubusercontent.com/TanStack/charts/main/docs/comparison.md

### Bị bác hoặc chưa kiểm chứng được

- ❌ **BỊ BÁC — ban-do-bieu-do-32** (đếm sai). Nhận định gốc: trang tiến độ có **bốn** lời gọi `alt.Chart`. Ghi chú người rà soát: ba kiểu biểu đồ đúng, nhưng `ui/views/9_tien_do.py` chỉ có **ba** lời gọi `alt.Chart` (dòng 54, 264, 284; grep -o thấy đúng ba 'Chart('). Ánh xạ sang UChart bar + stacked và line + points vẫn đúng.
- ⚠️ Chi tiết chưa kiểm chứng (người rà soát nói không ảnh hưởng đề xuất): câu "many thousands of markers" về prefer_canvas của folium; chữ "beta" trong README và số issue/PR của vue-leaflet; tùy chọn `source` của FullScreen trong OpenLayers; số PR changelog MapLibre 5.11.0; trang MDN WebGL2 và yêu cầu Windows 11; trang quick-start Unovis về tree-shaking; tutorial MapLibre của Esri; nội dung HomeChart.vue và package.json của template dashboard dạng Nuxt.
- ⚠️ "Không gzip trên 127.0.0.1" là suy luận không có nguồn; còn mâu thuẫn với lời khuyên nén của chính MapLibre — phải đo.
- ⚠️ Nâng maxzoom nguồn lên 20 cho góc thửa chính xác là gợi ý chưa thử, và **ngược** với guide MapLibre (khuyên hạ maxzoom để tăng hiệu năng).
- ⚠️ Gửi chữ tiếng Việt dạng NFC cho nhãn MapLibre là kỳ vọng, chưa kiểm (độ tin thấp).
- ⚠️ Nhận định 11 ghi "exports chỉ có import" là sai một phần (có cả './dist/*').
- ⚠️ Các trang web được đọc qua công cụ trả bản tóm tắt nên không phải lúc nào cũng có nguyên văn; phiên bản, ngày, giấy phép đã đối chiếu registry npm.

### Cấu hình đề xuất

Chưa chạy, chưa đo. Giả định: bản đồ mới phải hiện được cả một xã (~30.000 thửa) có nhãn. Nếu bản đầu chỉ cần xem một tờ như hiện nay thì xem A4.

**A. Quyết định**
- **A1. Bộ máy bản đồ: MapLibre GL JS 6.17.0 (ghim chính xác)**, dùng thư viện trần trong MỘT component Vue. Lý do: nguồn GeoJSON được tile nội bộ; nhãn là lớp symbol có xử lý va chạm và chạy với phông cục bộ; hover/chọn là feature-state; đang phát hành đều. Giá phải trả: viết lại JS bản đồ trong `ui/views/5_ban_do.py` (không phải port); bắt buộc WebGL2; nối worker qua Vite; nhãn cần nguồn điểm; so sánh trượt (swipe) hai bộ bản đồ cần hai bản đồ đồng bộ (plugin duy nhất `@maplibre/maplibre-gl-compare` 0.5.0 đăng lần cuối 11/08/2021).
- **A2. Không dùng wrapper Vue**; giữ đối tượng map trong biến thường. Không dùng `@vue-leaflet/vue-leaflet`.
- **A3. Phương án hai** nếu không chắc có WebGL2 mà vẫn cần 30.000 thửa: OpenLayers 10.11.0 (Canvas 2D, declutter nhãn, R-tree, có ví dụ swipe chính thức).
- **A4. Phương án ít rủi ro** nếu ban đầu chỉ cần một tờ: Leaflet 1.9.4, port JS hiện có:
  ```ts
  // npm i --save-exact leaflet@1.9.4 ; npm i -D @types/leaflet
  import L from 'leaflet'
  import 'leaflet/dist/leaflet.css'
  const map = L.map(el, { renderer: L.canvas({ padding: 0.5, tolerance: 3 }), maxZoom: 22 })
  const lop = L.geoJSON(undefined, { style: kieu, onEachFeature: gan }).addTo(map)
  lop.clearLayers(); lop.addData(fcMoi)   // đổi dữ liệu, khung nhìn giữ nguyên
  ```
  Canvas cho lớp thửa; nhãn chỉ cho thửa trong `map.getBounds()` trên một mức zoom; không tooltip cố định. Chuyển sang Leaflet 2 sau này phải sửa import, constructor, preferCanvas, và mọi swipe bằng CSS clip / xử lý con trỏ trên canvas (#10523).
- **A5. Biểu đồ: UChart của Nuxt UI** (cần `@nuxt/ui` ≥ 4.12.0 + `@tanstack/charts`). Bỏ Altair và Vega. Dự phòng: Chart.js 4.6.1 + vue-chartjs 5.3.4. Không khuyên vega-embed (~839 KB JS, unsafe-eval hoặc trình thông dịch chậm hơn, giữ Altair trong gói Python, không có locale vi-VN) và Unovis.
- **A6. Truyền dữ liệu**: server đổi VN-2000 sang WGS84, làm tròn 7 chữ số, trả bytes GeoJSON gọn có ETag. Gzip trên 127.0.0.1: quyết sau khi đo.

**B. Bản đồ — lệnh và component**
```powershell
cd "C:/Users/x/Desktop/Dự án có dấu/ui/web"
npm i --save-exact maplibre-gl@6.17.0
```
```ts
// src/components/BanDo.vue, <script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { Map as MapLibreMap, FullscreenControl, setWorkerUrl, type GeoJSONSource } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'

setWorkerUrl(workerUrl)   // một lần, trước bản đồ đầu tiên (yêu cầu của v6)

const props = defineProps<{ urlThua: string; urlNhan: string }>()
const emit = defineEmits<{ chon: [thuocTinh: Record<string, unknown>] }>()
const khung = ref<HTMLElement>()   // bọc bản đồ + thẻ thửa; toàn màn hình cùng nhau
const o = ref<HTMLElement>()       // đặt chiều cao và màu nền bằng CSS
const loi = ref('')
let map: MapLibreMap | undefined   // biến thường, không ref()/reactive()
let hover: string | number | undefined

onMounted(() => {
  try {
    map = new MapLibreMap({
      container: o.value!,
      style: { version: 8, sources: {}, layers: [] },   // không glyphs, không sprite: không tải gì
      center: [106.2, 21.2], zoom: 14, maxZoom: 22,
      dragRotate: false, pitchWithRotate: false,
      attributionControl: { compact: true },
    })
  } catch {
    loi.value = 'Trình duyệt hoặc card đồ họa không hỗ trợ WebGL2 nên không vẽ được bản đồ.'
    return
  }
  const m = map
  m.addControl(new FullscreenControl({ container: khung.value! }))   // container: chỉ thấy trong ví dụ, phải thử
  m.on('error', () => {})
  m.on('load', () => {
    m.addSource('thua', { type: 'geojson', data: props.urlThua, promoteId: 'ma' })  // maxzoom: đo 18 vs 20
    m.addSource('nhan', { type: 'geojson', data: props.urlNhan })                   // mỗi thửa một Point
    m.addLayer({ id: 'thua-to', type: 'fill', source: 'thua', paint: {
      'fill-color': ['get', 'mau'],
      'fill-opacity': ['case', ['boolean', ['feature-state', 'chon'], false], 0.6,
                               ['boolean', ['feature-state', 'hover'], false], 0.5, 0.35] } })
    m.addLayer({ id: 'thua-vien', type: 'line', source: 'thua', paint: {
      'line-color': ['case', ['boolean', ['feature-state', 'chon'], false], '#ff1744', '#333333'],
      'line-width': ['case', ['boolean', ['feature-state', 'hover'], false], 4, 1.5] } })
    m.addLayer({ id: 'thua-nhan', type: 'symbol', source: 'nhan', minzoom: 16,
      layout: { 'text-field': ['get', 'so_thua'], 'text-font': ['Segoe UI', 'Arial'], 'text-size': 12 },
      paint: { 'text-color': '#000000', 'text-halo-color': '#ffffff', 'text-halo-width': 1.5 } })
  })
  m.on('mousemove', 'thua-to', (e) => {
    const id = e.features?.[0]?.id
    if (id == null || id === hover) return
    if (hover != null) m.setFeatureState({ source: 'thua', id: hover }, { hover: false })
    hover = id
    m.setFeatureState({ source: 'thua', id }, { hover: true })
  })
  m.on('mouseleave', 'thua-to', () => {
    if (hover != null) m.setFeatureState({ source: 'thua', id: hover }, { hover: false })
    hover = undefined
  })
  m.on('click', 'thua-to', (e) => emit('chon', e.features![0].properties))
})
onBeforeUnmount(() => map?.remove())

function doiDuLieu(url: string) { (map!.getSource('thua') as GeoJSONSource).setData(url) }   // không đụng camera
function locTrangThai(hien: string[]) { map!.setFilter('thua-to', ['in', ['get', 'trang_thai'], ['literal', hien]]) }
```
- `ma` phải là thuộc tính duy nhất, ổn định (ví dụ tờ_thửa); không dùng `generateId`.
- Viền đứt cho thửa đã cập nhật: `line-dasharray` (data-driven từ GL JS 5.8.0, https://maplibre.org/maplibre-style-spec/layers/) hoặc một lớp line thứ hai có filter.
- Giữ component luôn mount, không đặt key theo bộ dữ liệu; lưu tâm/zoom ở 'moveend' nếu cần giữ qua F5. Gọi `map.resize()` khi container ẩn (tab, v-show) hiện ra.

Nền (tùy chọn, chỉ khi có mạng):
```ts
function datNen(n?: { url: string; native: number; nguon: string }) {
  if (map!.getLayer('nen')) map!.removeLayer('nen')
  if (map!.getSource('nen')) map!.removeSource('nen')
  if (!n) return   // 'Không nền': thửa trên màu nền container, dùng được hoàn toàn offline
  map!.addSource('nen', { type: 'raster', tiles: [n.url], tileSize: 256, maxzoom: n.native, attribution: n.nguon })
  map!.addLayer({ id: 'nen', type: 'raster', source: 'nen' }, 'thua-to')
}
```
- Mặc định của trang mới là 'Không nền' hoặc nguồn có giấy phép. Ảnh vệ tinh Esri chỉ là lựa chọn online, phụ thuộc giấy phép; nếu dùng thì `nguon` = 'Powered by Esri | Source: Esri, Vantor, Earthstar Geographics, and the GIS User Community'. Không có cách hợp pháp để dùng ảnh Esri offline trong ứng dụng không phải Esri.
- Bảng đổi folium → MapLibre: tên nền xyzservices → bảng riêng {url, native zoom, attribution}; LayerControl → công tắc Nuxt UI gọi `map.setLayoutProperty(id, 'visibility', 'visible' | 'none')`; Popup/Tooltip → panel Vue nhận sự kiện 'click'/'mousemove'; fit_bounds → `map.fitBounds(bounds, { padding, maxZoom })`; plugins.Fullscreen → `FullscreenControl({ container })`; prefer_canvas → không áp dụng.

**C. Truyền dữ liệu (FastAPI)**
```python
from fastapi import APIRouter, Request, Response

def toa_do(lon: float, lat: float) -> list[float]:
    return [round(lon, 7), round(lat, 7)]      # RFC 7946: 6 chữ số ≈ 10 cm, 7 ≈ 1 cm

@router.get('/api/ban-do/{bo}/thua.geojson')
def thua(bo: str, request: Request) -> Response:    # def: chạy trong threadpool
    than, etag = geojson_da_dung(bo)                # bytes cache theo phiên bản dữ liệu:
                                                    # json.dumps(fc, ensure_ascii=False, separators=(',', ':')).encode()
    if request.headers.get('if-none-match') == etag:
        return Response(status_code=304, headers={'ETag': etag})
    return Response(than, media_type='application/geo+json',
                    headers={'ETag': etag, 'Cache-Control': 'no-cache'})
```
- Đăng ký kiểu MIME .js/.mjs khi khởi động (xem mục 2).
- Chỉ gửi những gì bản đồ vẽ (id, trạng thái, màu, số thửa, điểm nhãn); bấm thửa mới lấy bản ghi đầy đủ theo id.
- Gzip: đo trong spike. Nếu bật (nhất là khi truy cập từ máy khác): `app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)`, không dùng mặc định 9.

**D. Biểu đồ**
```powershell
npm view @nuxt/ui version            # phải >= 4.12.0
npm i --save-exact @tanstack/charts@1.5.0
```
```vue
<script setup lang="ts">
defineProps<{ hang: { thon: string; da_xong: number; dang_lam: number; chua: number }[]
              congDon: { ky: string; cong_don: number }[] }>()
const so = new Intl.NumberFormat('vi-VN').format
</script>
<template>
  <UChart type="bar" stacked :data="hang" index="thon" :format="so" :height="260" aria-label="Tiến độ theo thôn"
          :categories="[{ key: 'da_xong', label: 'Đã xong' }, { key: 'dang_lam', label: 'Đang làm' }, { key: 'chua', label: 'Chưa làm' }]" />
  <UChart type="line" points :data="congDon" index="ky" :format="so"
          :categories="[{ key: 'cong_don', label: 'Cộng dồn' }]" aria-label="Cộng dồn theo kỳ" />
</template>
```
- Server trả hàng dữ liệu thường; ba biểu đồ Altair → bar + stacked và line + points. Bọc ứng dụng trong UApp locale 'vi'.
- Cột chồng ngang không phải prop UChart: chấp nhận cột dọc hoặc truyền definition TanStack (barX + stack) qua prop `definition`.
- Dự phòng: `npm i --save-exact chart.js@4.6.1 vue-chartjs@5.3.4`.

**E. Spike trước khi chốt** (nửa ngày, với một file xã thật)
1. Kích thước GeoJSON xã (thô và gzip), thời gian dựng ở server, thời gian vẽ lần đầu ở trình duyệt; so maxzoom 18 với 20; gzip mức 1–5 có ích không.
2. Pan, zoom, hover với 30.000 thửa có nhãn trên máy văn phòng thường, kể cả một phiên remote desktop.
3. Rút cáp mạng: thửa, nhãn, hover, toàn màn hình vẫn chạy và không gọi ra ngoài.
4. `vite build` trong đường dẫn dự án thật (dấu cách, dấu tiếng Việt) với import `?worker&url`, rồi phục vụ bởi FastAPI từ bản Nuitka (worker phải có MIME JavaScript).
5. Thử `FullscreenControl({ container })` với khung chứa bản đồ + thẻ thửa.

### Bẫy cần tránh
- Template dashboard Nuxt UI không còn dùng Unovis (từ 20/10/2026 dùng UChart + @tanstack/charts).
- UChart và TanStack Charts rất mới (5 bản minor trong 5 tuần): ghim chính xác; `@tanstack/charts` là peer tùy chọn, phải tự cài.
- UChart không có cột ngang; dashboard hiện có biến thể cột chồng ngang.
- MapLibre v6 ném lỗi từ constructor khi thiếu WebGL2: bắt lỗi, hiện thông báo tiếng Việt; thử một lần trong remote desktop / máy ảo.
- MapLibre v6 chỉ ESM: thiếu `setWorkerUrl()` + import `?worker&url` thì bản đồ không khởi động; `import maplibregl from 'maplibre-gl'` (default import) không còn chạy. Ghim 6.17.0 vì đổi exports map sẽ làm hỏng import worker.
- Registry Windows map sai .js/.mjs → trình duyệt từ chối module script và worker bản đồ.
- Nhãn trên nguồn polygon có thể lặp mỗi tile (#5042): dùng nguồn điểm.
- feature-state chỉ trong paint, cần id ổn định (`promoteId`, không `generateId`), áp lại sau `setData` nếu id đổi; filter không đọc được feature-state.
- Không đưa đối tượng map hay GeoJSON 30.000 feature vào `ref()`/`reactive()`; `map.remove()` khi unmount; `map.resize()` khi container ẩn hiện ra.
- Mặc định source maxzoom 18, tolerance 0.375: ở zoom sâu góc thửa vẽ từ lưới mức 18. Nâng maxzoom chính xác hơn nhưng guide MapLibre khuyên hạ để tăng hiệu năng — đo.
- So sánh trượt hai bộ bản đồ: không có plugin MapLibre còn bảo trì; cần hai bản đồ đồng bộ hoặc giao diện so sánh khác. Leaflet hiện tại dùng CSS clip trên container renderer (sẽ hỏng khi lên Leaflet 2 vì #10523); OpenLayers có ví dụ chính thức.
- Điều khoản Esri và OSM: ghi công hiện rõ, cấm tải sẵn/tự host → không thể tải sẵn ảnh vệ tinh cho offline. Trang hiện tại ẩn attribution và dùng hai URL Google không chính thức (chú thích trong mã tự thừa nhận vi phạm điều khoản Google).
- Chuỗi ghi công Esri chép từ leaflet-providers đã cũ.
- HTML của folium cần internet (Leaflet, jQuery, Bootstrap từ CDN); không dùng lại được offline, trang mới phải đóng gói thư viện qua Vite.
- Độ chính xác tọa độ: 6 chữ số ≈ 10 cm theo RFC 7946 (guide MapLibre nói 1 cm là sai 10 lần). Dùng 7 chữ số nếu cần chính xác tới cm.
- GZipMiddleware mặc định mức 9 (chậm nhất); SSE mặc định không bị nén.
- Trả dict 30.000 feature từ path function không có response model sẽ qua `jsonable_encoder`: trả bytes dựng sẵn trong Response và cache.
- Nếu vẫn chọn vega-embed: `actions: false`, `ast: true` dưới CSP không unsafe-eval (~10 % chậm hơn), tự cung cấp locale số/ngày tiếng Việt, giữ Altair trong build Nuitka.
- Nếu giữ Leaflet: 1.9.4 là bản 1.x cuối; Leaflet 2.0 đổi import, constructor, preferCanvas, sự kiện con trỏ canvas; Canvas renderer không có chỉ mục không gian; tooltip cố định hoặc hàng nghìn nhãn divIcon chậm.
- Chữ tiếng Việt cho nhãn MapLibre nên ở dạng NFC (kỳ vọng, chưa kiểm).

### Câu hỏi mở
- Bản đồ mới phải hiện cả xã (~30.000 thửa) cùng lúc, hay bản đầu chỉ cần xem một tờ? Quyết định giữa viết lại bằng MapLibre và port Leaflet rẻ hơn.
- Có bắt buộc so sánh trượt giữa bộ bản đồ chính và phụ trong giao diện mới không? Đây là tính năng khó hơn rõ rệt trên MapLibre.
- Ảnh vệ tinh: tổ chức có thuê bao ArcGIS Online hay API key ArcGIS Location Platform không? Có giữ URL Google không chính thức không, có hiện lại ghi công không? Đây là quyết định của người dùng (đã chọn 23/10/2026 không hiện ghi công, giữ URL Google cho nội bộ); trang mới không được tự ý đổi theo hướng nào.
- Có ảnh nền cục bộ có giấy phép (ví dụ ảnh trực giao cấp tỉnh) để phục vụ tile cục bộ offline không?
- Chưa đo: kích thước GeoJSON xã thật, thời gian dựng, parse, vẽ lần đầu, bộ nhớ, độ mượt MapLibre so với Leaflet Canvas trên PC người dùng.
- Chưa thử: WebGL2 có sẵn ở mọi cách người dùng mở ứng dụng (trình duyệt mặc định, remote desktop, máy ảo).
- Chưa thử: nhãn phông cục bộ hiển thị tiếng Việt có dấu và nhãn hai dòng (số thửa + tên chủ) ra sao, nhãn hiện từ zoom nào.
- Chưa thử: `vite build` với import `?worker&url` trong đường dẫn có dấu cách và dấu tiếng Việt; file worker có được FastAPI đóng gói phục vụ với MIME JavaScript không.
- Ứng dụng có gửi header Content-Security-Policy không? Docs MapLibre chỉ nêu worker-src và img-src; directive nào quản yêu cầu tile raster (img-src hay connect-src) chưa rõ; UChart/TanStack Charts có cần nới style-src không cũng chưa có tài liệu.
- Cột chồng ngang ở trang tiến độ có bắt buộc không, hay cột dọc là được?
- Nếu chọn Leaflet: viết cho 1.9.4 bây giờ hay chờ 2.0 ổn định (chưa biết ngày)?

---

## 4. Bộ công cụ trên Windows, worktree, quy trình build

### Đã kiểm chứng

**Phiên bản**
- Ngày 10/11/2026: vite 8.3.7, rolldown 1.3.1 (vite 8.3.7 dùng rolldown ~1.2.18), rollup 4.68.2, esbuild 0.28.2, tailwindcss / @tailwindcss/vite / @tailwindcss/oxide 4.3.5, lightningcss 1.33.0, vue-tsc 3.3.14, @nuxt/ui 4.12.0, vitest 5.1.0, @vitejs/plugin-vue 6.0.10. Máy dev: Node v24.16.0, npm 11.17.0. Nguồn: `npm view <pkg> version` ; `node --version` ; `npm --version`
- Vite 8 bundle bằng Rolldown; dependencies là postcss, rolldown, picomatch, tinyglobby, lightningcss; esbuild chỉ là peer tùy chọn (^0.27 || ^0.28). CSS mặc định qua PostCSS (`css.transformer` 'postcss'); Lightning CSS chỉ là trình nén CSS mặc định (`build.cssMinify` 'lightningcss'); JS nén bằng 'oxc'. Lỗi đường dẫn của Rollup/esbuild ít liên quan hơn so với Vite ≤ 7. Nguồn: `npm view vite dependencies --json` ; `npm view vite peerDependencies --json`
- Vite 8 cần Node `^20.19.0 || >=22.12.0`. Nguồn: `npm view vite@8 engines --json`

**Đường dẫn có dấu / dấu cách trên Windows**
- Lỗi gần nhất được xác nhận của Vite với đường dẫn không ASCII: vitejs/vite#21065 (Windows 11, đường dẫn chữ Trung) — `vite build` 7.2.0–7.2.1 không tạo dist; đóng ngày 07/11/2025, sửa ở 7.2.2 bằng PR #21081 (hoàn tác việc chuyển sang `fs.cpSync`). Nguồn: https://github.com/vitejs/vite/issues/21065 ; https://github.com/vitejs/vite/pull/21081
- Lỗi gốc Node.js vẫn mở: nodejs/node#58768 (`fs.cpSync` hỏng với đường dẫn không ASCII trên Windows, báo trên v24.1.0, nhãn fs/windows/never-stale); các commit CP_UTF8 tham chiếu nhưng không đóng nó. Mã Vite main vẫn tránh `fs.cpSync` và trích issue này. Nguồn: https://github.com/nodejs/node/issues/58768 ; https://raw.githubusercontent.com/vitejs/vite/main/packages/vite/src/node/utils.ts
- Các lỗi không ASCII cũ của Vite/Rollup do esbuild escape ASCII đã đóng: vite#2083 (đường dẫn Kirin, sửa bằng PR #2162, 2021), rollup#4618 (đóng 14/09/2022, lý giải bằng Rollup #4631; câu về esbuild ascii-only là của người bảo trì Vite). Nguồn: https://github.com/vitejs/vite/issues/2083 ; https://github.com/rollup/rollup/issues/4618
- Tìm trên tracker vite, tailwindcss, esbuild, rolldown, language-tools, nuxt/ui không thấy issue **đang mở** nào về dấu cách hay ký tự không ASCII trong đường dẫn dự án Windows (vite và language-tools: 0 kết quả). Đây là thiếu bằng chứng, không phải bằng chứng. Nguồn: https://github.com/vitejs/vite/issues?q=is%3Aissue+non-ascii+path+windows ; https://github.com/vuejs/language-tools/issues?q=is%3Aissue+windows+non-ascii+path ; https://github.com/evanw/esbuild/issues?q=is%3Aissue+windows+unicode+path ; https://github.com/tailwindlabs/tailwindcss/issues?q=is%3Aissue+windows+non-ascii
- Ký tự đường dẫn Windows được ghi nhận làm hỏng npm và Vite là `&`, không phải dấu cách (lỗi `Cannot find module 'C:\foo\bar&baz\vite\bin\vite.js'`). tailwindcss#7746 (& + dấu cách, đóng 2022; người bảo trì đổ cho npx). Nguồn: https://vite.dev/guide/troubleshooting ; https://github.com/tailwindlabs/tailwindcss/issues/7746
- Ổ ảo `subst` hay junction `mklink` khác ổ: docs Vite nói "may not work"; vitejs/vite#10802 vẫn mở (#20420 subst, #19094 junction NTFS đóng là trùng). Nguồn: https://vite.dev/guide/troubleshooting ; https://github.com/vitejs/vite/issues/10802
- Tên 8.3 không được bảo đảm: có thể tắt toàn hệ thống hoặc từng ổ (NtfsDisable8dot3NameCreation 0–3; 3 = chỉ ổ hệ thống có); tên 8.3 cho ký tự có dấu phụ thuộc thiết lập `allowextchar`. Nguồn: https://learn.microsoft.com/windows/win32/fileio/naming-a-file ; https://learn.microsoft.com/windows-server/administration/windows-commands/fsutil-8dot3name ; https://learn.microsoft.com/windows-server/administration/windows-commands/fsutil-behavior
- Tailwind v4 có lỗi khác ổ đang mở: `rebaseUrl` dùng `path.posix.relative` cho ra '../../C:/...' khi stylesheet ở ổ khác (#20682, sửa ở PR #20683 đang mở). Mẹo subst có thể kích hoạt. Nguồn: https://github.com/tailwindlabs/tailwindcss/issues/20682
- Tailwind oxide trên Windows có lỗi crash 0xC0000005 khi oxide chỉ được nạp trong worker thread Node rồi thoát (#20470, 4.3.3, Node 24; kịch bản gốc là UniWind/React Native). Cách tránh: nạp oxide ở luồng chính trước. Nguồn: https://github.com/tailwindlabs/tailwindcss/issues/20470
- Từ 4.3.4, `@tailwindcss/oxide-wasm32-wasi` bỏ `cpu: wasm32` nên npm cài bản WASI dự phòng (~6,7 MB + @emnapi/*) cả trên Windows; đóng "not planned". npm không có cách bỏ từng gói; `--omit=optional` bỏ luôn binding native. Nguồn: https://github.com/tailwindlabs/tailwindcss/issues/20685
- package-lock.json tạo trên Windows bằng npm cũ làm `npm ci` hỏng ở npm mới (Missing @emnapi/runtime, Tailwind 4.3.2); sửa bằng cách đồng bộ npm 11.16.0 + Node 24.18.0; người bảo trì khuyên dùng cùng Node/npm trên mọi máy. Nguồn: https://github.com/tailwindlabs/tailwindcss/issues/20324

**Worktree và lockfile**
- Worktree chung kho và refs nhưng không chung file làm việc; node_modules không bao giờ chung, mỗi worktree tự cài. Nguồn: https://git-scm.com/docs/git-worktree
- `npm ci`: cần lockfile, lỗi nếu lệch package.json, **xóa node_modules có sẵn**, không ghi package.json/lockfile; tải từ cache chung (`%LocalAppData%\npm-cache`); `--prefer-offline` bỏ kiểm tra cũ. Nguồn: https://docs.npmjs.com/cli/v11/commands/npm-ci ; https://docs.npmjs.com/cli/v11/using-npm/config
- Dùng chung node_modules giữa worktree qua junction là không an toàn: `npm ci` ở một worktree xóa cho tất cả; nhánh khác lockfile tranh nhau; Vite realpath junction; một số công cụ xóa Windows đi theo junction xóa nội dung đích (Git for Windows có commit "clean: do not traverse mount points"; JENKINS-17267 — nguồn phụ). Nguồn: https://docs.npmjs.com/cli/v11/commands/npm-ci ; https://vite.dev/guide/troubleshooting ; https://issues.jenkins-ci.org/browse/JENKINS-17267
- Cách npm ghi (docs v6) để gỡ xung đột package-lock.json: sửa xung đột package.json bằng tay rồi chạy `npm install [--package-lock-only]`. Docs v11 không còn mô tả, chỉ nói lockfile "intended to be committed". Nguồn: https://docs.npmjs.com/cli/v6/configuring-npm/package-locks ; https://docs.npmjs.com/cli/v11/configuring-npm/package-lock-json

**dist và cấu hình Vite**
- Đầu ra mặc định của Vite có tên băm theo nội dung (`assets/foo-BRBmoGS9.js`): mỗi lần build đổi chunk thì đổi tên → dist commit vào git bị xáo trộn và xung đột giữa nhánh. `build.manifest` ánh xạ tên gốc → tên băm. Nguồn: https://github.com/vitejs/vite/blob/v8.3.5/docs/guide/backend-integration.md ; https://github.com/vitejs/vite/blob/v8.3.5/docs/config/build-options.md
- Nếu commit file build: thuộc tính `binary` (= `-diff -merge -text`) tắt diff và chuyển dòng; khi xung đột giữ bản của nhánh mình, để trạng thái xung đột (gỡ bằng build lại). Nguồn: https://git-scm.com/docs/gitattributes
- dist không nằm trong .gitignore sẽ bị Tailwind v4 tự quét (Tailwind chỉ bỏ file trong .gitignore, node_modules, file nhị phân, CSS, lockfile). Loại bằng `source(...)` hoặc `@source not`; đường dẫn tính **tương đối theo vị trí stylesheet**. Nguồn: https://tailwindcss.com/docs/detecting-classes-in-source-files
- `server.proxy`: khóa là tiền tố đường dẫn (hoặc RegExp bắt đầu '^'), nhận tùy chọn http-proxy-3 và `configure(proxy)`; yêu cầu khớp không bị Vite biến đổi; với `base` không tương đối phải thêm base vào mỗi khóa; `preview.proxy` mặc định bằng `server.proxy`; `server.host` mặc định 'localhost'. Nguồn: https://github.com/vitejs/vite/blob/v8.3.5/docs/config/server-options.md
- SSE qua proxy có lỗ hổng vòng đời: client ngắt không chuyển lên upstream (#13522, sửa ở #13578, nay nằm trong http-proxy-3); upstream hủy không chuyển về trình duyệt (#20712, đóng not planned, "bug: upstream"; workaround viết cho Vite 7.1.3); `vite preview` qua HTTP/2 + nén làm đứng luồng sự kiện (#22654, mở). "Dev server không bị #22654" là suy luận. Nguồn: https://github.com/vitejs/vite/issues/13522 ; https://github.com/vitejs/vite/issues/20712 ; https://github.com/vitejs/vite/issues/22654
- GZipMiddleware của Starlette mặc định loại text/event-stream (tham số `exclude_content_types`). Nguồn: https://raw.githubusercontent.com/encode/starlette/master/starlette/middleware/gzip.py
- `build.sourcemap` mặc định false (true → file .map lộ mã gốc; 'inline' nhúng; 'hidden' không có chú thích sourceMappingURL). `base` mặc định '/'; './' hoặc '' cho URL tương đối (cần import.meta). `build.outDir` mặc định 'dist' theo root; `emptyOutDir` mặc định true khi outDir nằm trong root. Nguồn: https://github.com/vitejs/vite/blob/v8.3.5/docs/config/build-options.md ; https://github.com/vitejs/vite/blob/v8.3.5/docs/config/shared-options.md ; https://github.com/vitejs/vite/blob/v8.3.5/docs/guide/build.md

**Kiểm tra và chuỗi cung ứng**
- Template TypeScript của create-vue chạy kiểm kiểu và build bằng hai script riêng (`"type-check": "vue-tsc --build"`, `"build-only": "vite build"`, `"build": "run-p type-check \"build-only {@}\" --"`); Vite không kiểm kiểu. Template ghim `typescript "~6.0.0"`, vue-tsc ^3.3.13. Nguồn: https://raw.githubusercontent.com/vuejs/create-vue/main/template/config/typescript/package.json
- Gọi từ công cụ khác thì dùng `vitest run`; `vitest` trần vào watch mode khi dev, chỉ tự chuyển run khi CI hoặc stdin không phải TTY. Nguồn: https://github.com/vitest-dev/vitest/blob/v5.0.3/docs/guide/cli.md
- Python gọi được `npm.cmd` trực tiếp: tìm bằng `shutil.which('npm')`, truyền list, không `shell=True`; batch file có thể do shell hệ thống phân tích không qua escape của Python → chỉ truyền tham số cố định. Node từ CVE-2024-27980: `child_process.spawn` một .cmd/.bat không có `shell` → EINVAL. Với `shell=False`, `cwd` không ảnh hưởng việc tìm file thực thi → truyền đường dẫn tuyệt đối của npm.cmd. Nguồn: https://docs.python.org/3.13/library/subprocess.html ; https://nodejs.org/en/blog/vulnerability/april-2024-security-releases-2
- npm mặc định dải caret (save-prefix '^', save-exact false); ghim chính xác cần `save-exact=true`; lockfile nên commit. Nguồn: https://docs.npmjs.com/cli/v11/using-npm/config ; https://docs.npmjs.com/cli/v11/configuring-npm/package-lock-json
- npm 11 (≥ 11.16.0) có chính sách allowScripts dạng cảnh báo: `npm approve-scripts` ghi gói được duyệt vào package.json; script chưa duyệt vẫn chạy nhưng bị liệt kê; `strict-allow-scripts` biến thành lỗi cứng. npm 12 (12.0.0 ngày 08/07/2026; latest 12.2.2, engines `^22.22.2 || ^24.15.0 || >=26`) mặc định chặn preinstall/install/postinstall của dependency (cả prepare từ git/file/link và build binding.gyp). Nguồn: https://docs.npmjs.com/cli/v11/commands/npm-approve-scripts/ ; https://github.blog/changelog/2026-06-09-upcoming-breaking-changes-for-npm-v12/ ; `npm view npm time --json` ; `npm view npm@12 engines --json`
- Trong bộ lõi, esbuild có postinstall (`node install.js`), @parcel/watcher có install (`node scripts/build-from-source.js`); rolldown, lightningcss, @tailwindcss/oxide, @tailwindcss/vite, @nuxt/ui, vue, vue-tsc, @vitejs/plugin-vue, vitest, @nuxt/fonts, @nuxt/icon không có; binary native đi qua optionalDependencies theo nền tảng. Chỉ kiểm gói cấp trên. Nguồn: `npm view <pkg> scripts.preinstall scripts.install scripts.postinstall` ; `npm view @tailwindcss/oxide optionalDependencies`
- `ignore-scripts=true`: esbuild vẫn chạy qua shim JS chậm hơn; cùng `--ignore-scripts` và `--no-optional` thì esbuild hỏng hẳn. Không bao giờ dùng `--omit=optional` với bộ này. Nguồn: https://esbuild.github.io/getting-started/
- npm 11 còn có min-release-age, allow-git / allow-remote / allow-file ('all' | 'none' | 'root'), engine-strict; `npm audit` thoát khác 0 từ `--audit-level`; `npm audit signatures` kiểm chữ ký và provenance; `npm audit fix --force` có thể cài thay đổi SemVer-major; loại phụ thuộc bị omit thì bị bỏ khỏi báo cáo. Nguồn: https://docs.npmjs.com/cli/v11/using-npm/config ; https://docs.npmjs.com/cli/v11/commands/npm-audit
- `@nuxt/ui` 4.12.0 phụ thuộc `@nuxt/fonts ^0.14.0` và `@nuxt/icon ^2.5.1`; câu hỏi phông đã được trả lời từ mã nguồn: `src/unplugin.ts` ép `fonts: false` cho plugin Vite nên @nuxt/fonts không chạy trong SPA Vue; tùy chọn `fonts` trên docs chỉ cho module Nuxt (đọc mã, chưa build thử). Nguồn: `npm view @nuxt/ui dependencies --json` ; https://raw.githubusercontent.com/nuxt/ui/v4/src/unplugin.ts ; https://ui.nuxt.com/docs/getting-started/installation/vue

### Bị bác hoặc chưa kiểm chứng được

- ❓ **CHƯA KIỂM CHỨNG ĐƯỢC — build-windows-10.** Nhận định gốc: trên Windows Vite xác định file bằng `fs.realpathSync.native` nên junction cùng ổ hay đường dẫn 8.3 bị đổi lại thành đường dẫn dài thật, và các mẹo này "không giấu được dấu tiếng Việt khỏi Vite". Ghi chú người rà soát: đúng là `preserveSymlinks` mặc định false và danh tính dùng "the real file path"; nhưng trên Windows `safeRealpathSync` là `windowsSafeRealPathSync`, không phải `realpathSync.native` trần (thử native, gặp EISDIR trên ổ RAM/ảo thì lùi về `fs.realpathSync`, và ánh xạ UNC về ký tự ổ qua `net use`). Không có bằng chứng gốc về mở rộng tên 8.3 hay junction cùng ổ — kết luận chỉ là suy luận. **Đừng khẳng định junction/8.3 "không giấu được dấu".** Lời khuyên thực tế vẫn đứng: subst và link khác ổ được docs ghi là không hỗ trợ, tên 8.3 không bảo đảm; nếu công cụ hỏng thì dùng `git worktree add` thật ở đường dẫn ASCII cùng ổ.
- ⚠️ Chi tiết khác đã sửa:
  - build-windows-02: "Vite 8 xử lý CSS bằng lightningcss" là không chính xác (CSS qua PostCSS, Lightning CSS chỉ để nén).
  - build-windows-15: nguyên nhân do phiên bản npm là phân tích của người báo lỗi, người bảo trì không xác nhận; cấu hình hỏng ban đầu còn có npm 11.6.2.
  - build-worktree-03: chưa kiểm `npm ci` có đi theo junction node_modules vào đích hay không; bằng chứng Git for Windows chỉ từ bản sao/tóm tắt.
  - build-worktree-04: hành vi hiện tại (v11) với xung đột lockfile không được ghi trong docs.
  - build-vite-02: "dev server không bị ảnh hưởng" là suy luận.
  - Đề xuất gốc `npm approve-scripts --allow-scripts-pending` để ghi duyệt: **sai** — lệnh này chỉ đọc, chỉ liệt kê.
  - Đề xuất gốc dùng `engines` + `engine-strict` để ghim bộ công cụ: không phù hợp; docs npm v11 nói `engines` là khuyến nghị cho gói được cài làm dependency, `devEngines` mới dành cho người phát triển codebase.
  - Đề xuất gốc `@import "tailwindcss" source("../src")`: sai đường dẫn nếu CSS ở `src/assets/css/main.css` (sẽ trỏ tới `src/assets/src`).
  - Đề xuất gốc `npm audit --omit=dev`: giấu hết lỗ hổng với SPA Vite (công cụ build và thư viện runtime đóng gói đều là devDependencies).

### Cấu hình đề xuất

**1) Chính sách đường dẫn**: giữ repo nguyên chỗ, có bài thử khói.
- Ghim phiên bản chính xác; đưa `npm run build` từ đường dẫn thật vào bộ kiểm tra để hồi quy lộ ra ngay ngày nâng cấp.
- Nếu một công cụ hỏng: `git worktree add C:\w\web-ascii <nhánh>` thật trên cùng ổ C:. Không dùng subst, junction hay đường dẫn 8.3.
- Không bao giờ để `&` trong tên thư mục. Không đặt repo/worktree ở ổ khác với cache (vitejs/vite#21875 đang mở: Vite 8 không giải được module trên đường dẫn ổ không phải ổ hệ thống). Tránh ổ mạng ánh xạ.

**2) Bố cục**: `C:/Users/x/Desktop/Dự án có dấu/ui/web` chứa package.json, package-lock.json, .npmrc, vite.config.ts, src/, dist/ (gitignore).

`.npmrc` (commit):
```ini
save-exact=true
engine-strict=true
fund=false
audit-level=high
allow-git=none
min-release-age=7
# tùy chọn: npm 11 hành xử như npm 12
strict-allow-scripts=true
```

`package.json` (trích):
```json
{
  "private": true,
  "type": "module",
  "devEngines": {
    "runtime": { "name": "node", "version": ">=24.15 <25", "onFail": "error" },
    "packageManager": { "name": "npm", "version": ">=11.16 <12", "onFail": "error" }
  },
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "type-check": "vue-tsc --build",
    "test": "vitest run",
    "check": "npm run type-check && npm run test && npm run build"
  }
}
```
- Mọi dependency ghim chính xác: `"vite": "8.3.7"`, `"@nuxt/ui": "4.12.0"`, `"tailwindcss": "4.3.5"`, `"@tailwindcss/vite": "4.3.5"`, `"vue-tsc": "3.3.14"`, `"vitest": "5.1.0"`, **`"typescript": "6.0.3"`** (latest là 7.0.2; vue-tsc chưa chạy với TS 7).
- `devEngines` được kiểm trước install, ci, run (onFail mặc định error); `engine-strict` chỉ là lớp thêm. (Phần mục 1 dùng `vue-tsc -p ./tsconfig.app.json` theo template Nuxt UI; create-vue dùng `vue-tsc --build` — chọn một, theo tsconfig thực tế.)
- Duyệt script cài đặt: sau lần cài đầu chạy `npm approve-scripts --allow-scripts-pending` để **xem danh sách**, xét từng gói, rồi `npm approve-scripts <pkg>` (hoặc `--all` sau khi xét) và commit mục `allowScripts`. Duyệt mặc định ghim theo phiên bản (`pkg@x.y.z`, `--no-allow-scripts-pin` để chỉ theo tên; mục `false` không bao giờ bị ghi đè) → mỗi lần nâng phụ thuộc phải duyệt lại. Không đặt `ignore-scripts` toàn cục, không dùng `--omit=optional`.
- `npm i -g npm` hiện sẽ lên npm 12 (chặn script, allow-git/allow-remote mặc định 'none'); devEngines ở trên sẽ chặn npm 12 cho tới khi chủ động nâng.

**3) `vite.config.ts`** (gộp với mục 1):
```ts
export default defineConfig({
  base: '/',
  plugins: [vue(), ui({ /* như mục 1 */ })],   // ui() đã đăng ký @tailwindcss/vite, không thêm tailwind() lần hai
  build: { outDir: 'dist', sourcemap: false, emptyOutDir: true },
  server: {
    host: '127.0.0.1', port: 5173, strictPort: true,
    proxy: { '/api': { target: 'http://127.0.0.1:8765', changeOrigin: false } },
  },
})
```
- Bỏ khối `proxyReq` / `res.on('close')` (http-proxy-3 đã có bản sửa #13578). Chỉ thêm workaround `proxyRes.on('close', ...)` cho trường hợp server hủy nếu thử tay (dừng FastAPI giữa luồng) thấy EventSource treo:
  ```ts
  configure: (proxy) => {
    proxy.on('proxyRes', (proxyRes, _req, res) => {
      proxyRes.on('close', () => { if (proxyRes.errored && !res.closed) res.destroy(proxyRes.errored) })
    })
  },
  ```
- Tailwind: giữ dist trong .gitignore và để tự quét. Nếu cần thu hẹp nguồn thì viết đường dẫn đúng theo vị trí thật của main.css. `.nuxt-ui/ui.css` tự thêm `@source "./ui"` nên lớp theme vẫn còn; nếu `.nuxt-ui` nằm ngoài vùng quét thì dùng tùy chọn `root`.
- Phía FastAPI: SSE có `Cache-Control: no-cache`, `X-Accel-Buffering: no` (fastapi.sse tự đặt); không ghi đè `exclude_content_types` của GZipMiddleware. Source map tắt trong bản đóng gói; nếu cần gỡ lỗi dùng `sourcemap: 'hidden'` và không đưa .map vào gói Nuitka.
- Icon offline: ghim `@iconify-json/lucide` và mọi bộ icon dùng tới, liệt kê tên động trong `ui({ icon: { clientBundle: { icons: [...] } } })`, không ghép tên icon từ dữ liệu lúc chạy. Phông: plugin Vue ép `fonts: false`; phông web nào cũng phải kèm file cục bộ.

**4) Worktree**: mỗi worktree tự cài (nhanh nhờ cache chung), không junction node_modules:
```powershell
cd ui/web; npm ci --prefer-offline --no-audit --no-fund
```

**5) Kỷ luật lockfile**
- Chỉ nhánh có mục đích đổi phụ thuộc mới sửa package.json / package-lock.json; gộp nhánh đó trước, các nhánh khác gộp main sau.
- Mọi máy dùng cùng Node 24.x và npm 11.x (devEngines bắt buộc).
- Xung đột lockfile: sửa package.json bằng tay rồi `npm install --package-lock-only`; hoặc lấy lockfile của main (`git checkout --theirs package-lock.json` khi gộp main) rồi chạy lại `npm install <pkg>@<chính xác>`; sau đó `npm ci`.
- Chỉ thêm `package-lock.json -diff` nếu diff làm phiền người review; không đánh `merge=binary`.

**6) dist và đóng gói**: không commit dist trên nhánh làm việc. Script đóng gói (`dong_goi.py`) chạy `npm ci` và `npm run build` trong ui/web trước Nuitka, lỗi nếu thiếu `dist/index.html`, đưa `ui/web/dist` vào bằng `--include-data-dir` (xem mục 2).
Nếu có máy chạy thẳng từ git checkout mà không có Node: bước phát hành riêng build một lần, commit dist trong một commit với `.gitattributes: ui/web/dist/** binary`, gỡ xung đột dist chỉ bằng build lại; khi đó dist không được nằm trong .gitignore và phải loại dist khỏi quét Tailwind (đường dẫn `source`/`@source not` đúng theo vị trí main.css).

**7) Kiểm tra JS từ dự án Python**: ghi `cd ui/web && npm run check` vào docs/bao-tri.md và README; một test pytest tự chọn, bỏ qua khi thiếu npm hoặc node_modules:
```python
import shutil, subprocess, pathlib, pytest
WEB = pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'web'
NPM = shutil.which('npm')
@pytest.mark.skipif(NPM is None or not (WEB / 'node_modules').exists(), reason='không có npm / chưa npm ci')
@pytest.mark.slow
def test_web_check():
    r = subprocess.run([NPM, 'run', 'check'], cwd=WEB, capture_output=True, text=True, encoding='utf-8', errors='replace')
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-4000:]
```
Chỉ tham số cố định (npm.cmd là batch file). `pytest -q` mặc định loại marker (`-m "not slow"`); script đóng gói tự chạy `npm run check`.

**8) Kiểm toán**: chạy `npm audit --audit-level=high` (không `--omit=dev`) và `npm audit signatures` khi đổi phụ thuộc và trong script đóng gói (lỗi nếu high). Không bao giờ chạy `npm audit fix --force`.

### Bẫy cần tránh
- Vite resolve symlink, junction, ổ subst về đường dẫn thật; subst và junction khác ổ được ghi là không hỗ trợ (vite#10802 mở), và Tailwind #20682 làm hỏng url() khác ổ.
- `fs.cpSync` của Node hỏng với đường dẫn không ASCII trên Windows (nodejs/node#58768 mở): script build/chép tự viết (Node hoặc plugin Vite) không được dùng `fs.cpSync`.
- `npm ci` xóa node_modules; node_modules chung/junction thì một worktree xóa của tất cả. Một số lệnh xóa đệ quy trên Windows đi theo junction xóa đích.
- npm khác phiên bản ghi cùng lockfile có thể tạo lockfile mà `npm ci` máy khác từ chối (tailwind #20324).
- Tailwind 4.3.4+ luôn cài bản WASI oxide; bỏ bằng `--omit=optional` sẽ mất binding win32 native và hỏng build.
- `--ignore-scripts` + `--no-optional` làm esbuild hỏng; npm 12 chặn script cài mặc định → commit duyệt allowScripts trước khi chuyển.
- dist commit vào git xáo trộn mỗi lần build và xung đột giữa nhánh; nếu không gitignore thì Tailwind quét JS đã build.
- `vitest` trần có thể vào watch mode làm treo subprocess của pytest; luôn `vitest run`.
- Source map production (true/inline) đưa toàn bộ mã Vue/TS vào gói Nuitka; mặc định false là đúng.
- `vite preview` qua HTTPS/HTTP2 làm đứng SSE (#22654); thử SSE với dev server hoặc FastAPI thật.
- `base` không tương đối thì mỗi khóa `server.proxy` phải có tiền tố base.
- Tailwind oxide có thể crash (0xC0000005) khi chỉ nạp trong worker thread (#20470); không tự viết quét Tailwind chạy trong worker.
- TypeScript `latest` là 7.0.2; peer của vue-tsc không chặn được.
- `npm audit --omit=dev` bỏ sót gần như mọi thứ của một SPA Vite.
- Lịch sử liên quan (đã đóng): rolldown#9001 (panic với ký tự nhiều byte trong nội dung chunk khi thay placeholder hash, sửa ở rolldown 1.0.0-rc.11 / vite ^8.0.2) — https://github.com/rolldown/rolldown/issues/9001 ; tailwindcss#19786 (oxide crash 'Invalid code point' khi token có '\' + chữ số hex như đường dẫn Windows có UUID; cách tránh là thu hẹp @source) — https://github.com/tailwindlabs/tailwindcss/issues/19786. Thêm lý do giữ file sinh ra ngoài vùng quét.
- Logic realpath của Vite lùi về `fs.realpathSync` trên ổ RAM/ảo và gọi `net use` để đổi UNC về ký tự ổ: build từ ổ mạng ánh xạ là rủi ro riêng.

### Câu hỏi mở
- Chưa thử gì trên máy (không được cài). Cần một lần build thử (npm create + npm ci + vite build + vue-tsc + vitest run) từ đường dẫn có dấu thật để chuyển các nhận định đường dẫn từ "không có issue mở" sang "đã kiểm". Thêm trường hợp npm.cmd chạy qua cmd.exe với cwd có dấu cách và dấu tiếng Việt.
- Gói nào khác trong cây phụ thuộc bắc cầu của @nuxt/ui 4.12 + vite 8.3 + vitest 5 có script cài đặt? Chỉ kiểm cấp trên; chạy `npm approve-scripts --allow-scripts-pending` sau lần cài đầu.
- Có máy nào chạy ứng dụng từ git checkout mà không có Node không (ví dụ máy Mac của người khác)? Quyết định giữa chỉ build khi đóng gói và commit dist ở bước phát hành.
- Bản Git for Windows đang cài có bản sửa "clean: do not traverse mount points" không? (Chỉ quan trọng nếu dùng junction.)
- Node 24.x có bản sửa CP_UTF8 liên quan nodejs/node#58768 không, và API fs nào còn bị ảnh hưởng?
- `min-release-age` và `allow-git=none` có cản việc vá bảo mật gấp không? Có lẽ cần ghi đè theo lệnh (`--min-release-age=0`), chưa thử.
- Nhóm nghiên cứu này chưa có nguồn cho cách Nuitka đưa ui/web/dist vào (cờ data-dir có ở mục 2) và chưa xét tên asset băm hay đường tải lên 1 GB tương tác với mount StaticFiles của FastAPI ra sao.

---

## Các quyết định cắt ngang nhiều chủ đề (chưa chốt)

- **Kiểu lịch sử router**: nhóm giao diện đề xuất hash history (không cần fallback ở server); nhóm máy chủ đề xuất `app.frontend(fallback="index.html")`, vốn làm `createWebHistory` (như template) chạy được khi F5 ở route sâu. Cả hai đều có nguồn; cần chọn một.
- **Cổng**: nhóm máy chủ cố định 8765; nhóm giao diện ghi proxy tới 8000. Tài liệu này thống nhất 8765, chờ chốt (xem câu hỏi mở mục 2).
- **Gzip trên loopback**: chưa có số đo; MapLibre khuyên nén GeoJSON, nhóm bản đồ suy luận là không cần trên 127.0.0.1.
- **Kiểm tra kiểu**: `vue-tsc -p ./tsconfig.app.json` (template Nuxt UI) hay `vue-tsc --build` (create-vue) — theo tsconfig thực tế.
