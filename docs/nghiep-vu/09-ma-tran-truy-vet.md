# Ma trận truy vết yêu cầu

| Mục | Nội dung |
|---|---|
| Mục đích | Nối mỗi yêu cầu chức năng (FR) với trang giao diện, tuyến API chính, file mã chính và file test. Dùng khi sửa mã (biết phải chạy test nào, sửa tài liệu nào), khi nghiệm thu (biết FR nào chưa có test), khi rà soát phạm vi. |
| Người đọc | Người bảo trì mã, người viết test, phiên Claude Code sửa mã, người duyệt nghiệm thu. |
| Ngày lập | 28/11/2026 |
| Trạng thái | **Bản nháp — chờ người dùng duyệt** |
| Đi cùng | [05-yeu-cau-chuc-nang.md](05-yeu-cau-chuc-nang.md) (nội dung từng FR), [06-quy-tac-nghiep-vu.md](06-quy-tac-nghiep-vu.md) (quy tắc `BR-xx`), [README.md](README.md). Chi tiết tuyến: [may-chu-trung-tam.md](../may-chu-trung-tam.md); chi tiết trang: [giao-dien.md](../giao-dien.md). |

## 0. Cách đọc

- **Trang**: đường dẫn trên bản web, gốc `https://banin.id.vn`. `/lam-viec/` là trang mặc định (Chạy bước Excel). Trang điện thoại `/lam-viec/chup` không có thanh bên.
- **API chính**: tuyến máy chủ trung tâm mà chức năng dựa vào (không liệt kê hết). `{id}` = id địa bàn / phiên / dòng theo ngữ cảnh. Tuyến của máy thợ ghi ở mục 16.
- **Mã chính**: file nơi đặt logic chính — trang Vue (`ui/web/src/…`), router và mô-đun máy chủ (`trung_tam/…`), lõi dùng chung (`ui/core/…`, `scripts/…`). Mỗi trang Vue có file `ui/web/src/pages/<trang>.vue` — ghi một lần ở đầu từng mục.
- **Test**: pytest (`tests/…`, máy chủ trung tâm ở `tests/may_chu_trung_tam/`) và Vitest (`ui/web/tests/…`). Test so hai bản Python / Rust (`test_cua_rust_*`) không liệt kê.
- **Chưa có** ở cột Test: không tìm thấy test (tìm theo tên tuyến, tên hàm, nhãn). Danh sách ở mục 19.
- Đường dẫn file ở đây đúng tại ngày lập. Đổi tên / dời file thì sửa bảng này.

---

## 1. Khung giao diện dùng chung (`CHUNG`)

Mã chung: `ui/web/src/components/chung/AppShell.vue`, `ui/web/src/components/chung/ThanhBen.vue`.

| FR | Trang | API chính | Mã chính | Test |
|---|---|---|---|---|
| FR-CHUNG-01 | mọi trang | `GET /api/v1/dia-ban`, `GET /api/v1/toi` | `ui/web/src/components/chung/ChonDiaBanWeb.vue`, `ui/web/src/api/dia-ban-tt.ts`, `ui/web/src/components/chung/cap-don-vi.ts`, `trung_tam/routers/dia_ban.py` | `ui/web/tests/ban-web.test.ts`, `ui/web/tests/cap-don-vi.test.ts`, `ui/web/tests/nho-nguoi.test.ts`, `tests/may_chu_trung_tam/test_dong_bo.py` |
| FR-CHUNG-02 | mọi trang | — | `ui/web/src/components/chung/HopPhimTat.vue`, `ui/web/src/api/phim-trang.ts` | `ui/web/tests/phim-hoi.test.ts` (chỉ phím `?`; Tìm trang Ctrl K, phím `g`: **chưa có**) |
| FR-CHUNG-03 | mọi trang | — (mã lỗi trả về: may-chu-trung-tam.md mục 5) | `ui/web/src/api/thong-bao.ts`, `ui/web/src/api/loi-chua-bat.ts`, `ui/web/src/components/chung/HopThongBao.vue`, `ui/core/thong_bao.py`, `trung_tam/loi.py` | `ui/web/tests/loi-chua-bat.test.ts`, `ui/web/tests/trung-tam-thu-lai.test.ts`, `tests/test_thong_bao.py`, `tests/may_chu_trung_tam/test_chan_can_be.py` |
| FR-CHUNG-04 | mọi trang có bảng | — | `ui/web/src/components/chung/bang/BangDuLieu.vue`, `ui/web/src/components/chung/bang/bang-du-lieu.ts`, `ui/web/src/components/chung/Paginator.vue` | `ui/web/tests/bang-du-lieu.test.ts`, `ui/web/tests/thanh-phan-nuxt-ui.test.ts` |
| FR-CHUNG-05 | Rà soát, Sổ, Bản đồ, Tiến độ, Tiếp nhận | `GET /api/v1/su-kien` | `trung_tam/dong_bo.py`, `trung_tam/routers/su_kien.py`, `ui/web/src/api/trung-tam.ts` | `tests/may_chu_trung_tam/test_dong_bo.py`, `tests/may_chu_trung_tam/test_hai_tien_trinh.py`, `ui/web/tests/trung-tam-su-kien.test.ts` |
| FR-CHUNG-06 | thanh bên | `GET /api/v1/dia-ban/{id}/viec-ton` | `trung_tam/viec_ton.py`, `ui/web/src/api/viec-ton.ts`, `ui/web/src/api/bao-he-thong.ts`, `ui/web/src/components/chung/HuyHieuMuc.vue` | `tests/may_chu_trung_tam/test_viec_ton.py`, `ui/web/tests/viec-ton.test.ts`, `ui/web/tests/bao-viec.test.ts` |
| FR-CHUNG-07 | mọi trang | `GET /api/v1/web/ban` | `trung_tam/routers/web.py`, `ui/web/src/api/ban-web.ts`, `ui/web/src/api/tai-lai-chunk.ts` | `ui/web/tests/ban-web-moi.test.ts`, `ui/web/tests/tai-lai-chunk.test.ts`, `tests/may_chu_trung_tam/test_web.py` |
| FR-CHUNG-08 | — | — | — | **Chưa có** (Chưa làm) |
| FR-CHUNG-09 | — | — | — | **Chưa có** (Chưa làm) |

## 2. Tài khoản, đăng nhập, phân quyền (`TK`)

| FR | Trang | API chính | Mã chính | Test |
|---|---|---|---|---|
| FR-TK-01 | `/lam-viec/` (màn đăng nhập) | `POST /api/v1/dang-nhap/google` | `trung_tam/routers/dang_nhap.py`, `trung_tam/xac_thuc.py`, `ui/web/src/components/chung/DangNhapWeb.vue`, `ui/web/src/api/web.ts` | `tests/may_chu_trung_tam/test_danh_tinh.py`, `tests/may_chu_trung_tam/test_web.py`, `ui/web/tests/ban-web.test.ts` |
| FR-TK-02 | thanh bên (Đăng xuất), `/lam-viec/cai_dat` | `POST /api/v1/dang-xuat`, `GET /api/v1/toi` | `trung_tam/xac_thuc.py`, `ui/web/src/components/chung/TaiKhoanWeb.vue` | `tests/may_chu_trung_tam/test_danh_tinh.py`, `tests/may_chu_trung_tam/test_web.py` |
| FR-TK-03 | mọi trang | mọi tuyến theo địa bàn (`kiem_quyen`) | `trung_tam/xac_thuc.py`, `trung_tam/cap_dia_ban.py` | `tests/may_chu_trung_tam/test_danh_tinh.py`, `tests/may_chu_trung_tam/test_chu_don.py`, `tests/may_chu_trung_tam/test_tiep_nhan.py` |
| FR-TK-04 | màn đăng nhập, `/lam-viec/chup` (mã ghép) | `POST /api/v1/dang-nhap/google`, `POST /api/v1/dang-nhap/ma-ghep` (cả hai giới hạn 429 — `TUYEN_GIOI_HAN`) | `trung_tam/bao_mat.py` | `tests/may_chu_trung_tam/test_bao_mat.py`, `tests/may_chu_trung_tam/test_danh_tinh.py` (`test_dang_nhap_hong_ghi_nhat_ky`) |
| FR-TK-05 | `/lam-viec/tiep_nhan`, `/lam-viec/nhap_don` | `POST /api/v1/ma-ghep`, `POST /api/v1/dang-nhap/ma-ghep` | `trung_tam/routers/dang_nhap.py`, `scripts/may_chu/mang.py` | `tests/may_chu_trung_tam/test_danh_tinh.py`, `tests/may_chu_trung_tam/test_nhap_don_web.py`, `ui/web/tests/chup.test.ts` |

## 3. Tiếp nhận hồ sơ (`TN`)

Trang `/lam-viec/tiep_nhan` — `ui/web/src/pages/tiep_nhan.vue`, thân `ui/web/src/components/tiep_nhan/TiepNhanTrungTam.vue`, phần thuần `ui/web/src/components/tiep_nhan/trung-tam.ts`. Máy chủ: `trung_tam/routers/tiep_nhan.py`, `trung_tam/tiep_nhan.py`.

| FR | API chính | Mã chính (thêm) | Test |
|---|---|---|---|
| FR-TN-01 | `GET /api/v1/dia-ban/{id}/tiep-nhan`, `GET …/tiep-nhan/tim` | `ui/web/src/components/chung/CotTheoNgay.vue`, `scripts/may_chu/kiem_lo.py` | `tests/may_chu_trung_tam/test_tiep_nhan.py`, `ui/web/tests/tiep-nhan-trung-tam.test.ts` |
| FR-TN-02 | `PUT /api/v1/tiep-nhan/{id}/ma`, `POST /api/v1/tiep-nhan/{id}/trang/{trang_id}/doc-vung` | `scripts/may_chu/goi_y_ma.py` | `tests/may_chu_trung_tam/test_tiep_nhan.py`, `tests/may_chu_trung_tam/test_tiep_nhan_sua.py`, `tests/test_may_chu_goi_y_ma.py`, `tests/test_may_chu_nan_doc_vung.py` |
| FR-TN-03 | `POST /api/v1/tiep-nhan/{id}/trang/{trang_id}/xoay`, `…/sua`, `…/nan`, `DELETE …/trang/{trang_id}`, `POST /api/v1/tiep-nhan/{id}/doi-nhom` | `ui/web/src/components/tiep_nhan/ChamAnh.vue`, `scripts/may_chu/nan.py`, `scripts/may_chu/anh.py` | `tests/may_chu_trung_tam/test_tiep_nhan_sua.py`, `ui/web/tests/tiep-nhan-cham-anh.test.ts`, `ui/web/tests/image-viewer.test.ts` |
| FR-TN-04 | `DELETE /api/v1/tiep-nhan/{id}`, `POST /api/v1/dia-ban/{id}/tiep-nhan/don-anh` | `trung_tam/tiep_nhan.py` | `tests/may_chu_trung_tam/test_tiep_nhan.py`, `tests/may_chu_trung_tam/test_tiep_nhan_sua.py`, `ui/web/tests/tiep-nhan-trung-tam.test.ts` |
| FR-TN-05 | `GET /api/v1/dia-ban/{id}/tiep-nhan` | `trung_tam/tiep_nhan.py` | `tests/may_chu_trung_tam/test_tiep_nhan.py`, `tests/may_chu_trung_tam/test_tiep_nhan_sua.py` |
| FR-TN-06 | `GET /api/v1/dia-ban/{id}/tiep-nhan` | `ui/web/src/components/tiep_nhan/trung-tam.ts` | `ui/web/tests/tiep-nhan-trung-tam.test.ts` |
| FR-TN-07 | `POST /api/v1/dia-ban/{id}/tiep-nhan/chuyen` | `scripts/may_chu/chuyen.py`, `trung_tam/ho_so_quet.py` | `tests/may_chu_trung_tam/test_tiep_nhan.py`, `tests/may_chu_trung_tam/test_tiep_nhan_sua.py` |
| FR-TN-08 | `POST /api/v1/tiep-nhan/{id}/thu-hoi` | `trung_tam/tiep_nhan.py`, `trung_tam/lich_su.py` | `tests/may_chu_trung_tam/test_tiep_nhan_sua.py`, `tests/may_chu_trung_tam/test_tiep_nhan.py` |
| FR-TN-09 | `DELETE /api/v1/tiep-nhan/{id}` | `trung_tam/tiep_nhan.py` (`huy`, `xoa_duoc`) | `tests/may_chu_trung_tam/test_tiep_nhan.py` |
| FR-TN-10 | `POST /api/v1/dia-ban/{id}/tiep-nhan/don-anh` | `trung_tam/tiep_nhan.py` (`don_anh`, `NGAY_GIU_ANH`) | `tests/may_chu_trung_tam/test_tiep_nhan_sua.py` (`test_don_anh_cu`) |
| FR-TN-11 | `POST /api/v1/dia-ban/{id}/tripod/bat`, `…/tripod/chup`, `GET …/tripod` | `trung_tam/routers/tripod.py`, `trung_tam/tripod.py`, `scripts/may_chu/tripod.py`, `ui/web/src/components/tiep_nhan/tripod.ts` | `tests/test_may_chu_tripod.py`, `tests/may_chu_trung_tam/test_tiep_nhan_sua.py`, `ui/web/tests/tripod.test.ts` |
| FR-TN-12 | `POST /api/v1/dia-ban/{id}/tiep-nhan/chuyen` | `scripts/may_chu/cat_giay.py`, `scripts/may_chu/lam_ro.py` | `tests/test_may_chu_cat_giay.py`, `tests/test_may_chu_lam_ro.py` |
| FR-TN-13 | — | — | **Chưa có** (Chưa làm) |

## 4. Trang điện thoại (`DT`)

Trang `/lam-viec/chup` — `ui/web/src/components/chup/TrangChup.vue` (App.vue rẽ theo đường dẫn), `ui/web/src/components/chup/chup.ts`; mục *Hồ sơ* ở `ui/web/src/components/chup/MucHoSo.vue`.

| FR | API chính | Mã chính (thêm) | Test |
|---|---|---|---|
| FR-DT-01 | `POST /api/v1/dang-nhap/ma-ghep` | `ui/web/src/api/web.ts` | `ui/web/tests/chup.test.ts`, `ui/web/tests/dien-thoai-web.test.ts`, `tests/may_chu_trung_tam/test_web.py` |
| FR-DT-02 | `POST /api/v1/dia-ban/{id}/tiep-nhan`, `POST /api/v1/tiep-nhan/{id}/trang` | `ui/web/src/components/chup/MucHoSo.vue`, `ui/web/src/components/chup/cat_anh/cat_trang.ts` | `ui/web/tests/dien-thoai-web.test.ts`, `ui/web/tests/cat-anh.test.ts`, `tests/may_chu_trung_tam/test_tiep_nhan.py` |
| FR-DT-03 | `POST /api/v1/tiep-nhan/{id}/trang` | `ui/web/src/components/chup/hang-doi-gui.ts` | `ui/web/tests/hang-doi-gui.test.ts` |
| FR-DT-04 | `POST /api/v1/don-mo/{id}/anh`, `GET /api/v1/dia-ban/{id}/don-mo` | `ui/web/src/components/chup/MucDon.vue`, `ui/web/src/components/chup/KyToanMan.vue`, `trung_tam/routers/don_mo.py` | `ui/web/tests/chup.test.ts`, `ui/web/tests/dien-thoai-web.test.ts` |
| FR-DT-05 | `GET /api/v1/dia-ban/{id}/don/chua-ky`, `POST /api/v1/don/{id}/chu-ky-cho` | `ui/web/src/components/chup/MucKyBu.vue`, `trung_tam/routers/don_dkdd.py` | `ui/web/tests/dien-thoai-web.test.ts`, `tests/may_chu_trung_tam/test_tiep_nhan.py` |
| FR-DT-06 | `POST /api/v1/dia-ban/{id}/tripod/bat`, `…/tripod/tat`, `GET …/tripod/lenh`, `POST /api/v1/tripod/lenh/{lenh_id}/anh` | `ui/web/src/components/chup/MucTripod.vue` | `ui/web/tests/dien-thoai-web.test.ts`, `tests/test_may_chu_tripod.py` |
| FR-DT-07 | `GET /api/v1/tiep-nhan/{id}/nguon-gt`, `POST /api/v1/tiep-nhan/{id}/gt-tu/{nguon_id}` | `ui/web/src/components/chup/MucHoSo.vue`, `trung_tam/tiep_nhan.py` (`nguon_gt`, `chep_gt`) | `tests/may_chu_trung_tam/test_tiep_nhan.py`, `tests/may_chu_trung_tam/test_tiep_nhan_sua.py` (nút trên trang điện thoại: **chưa có** Vitest) |

## 5. Chạy bước Excel (`EX`)

Trang `/lam-viec/` — `ui/web/src/pages/index.vue` → `ui/web/src/components/may_tho/Buoc1TrungTam.vue`, lời gọi `ui/web/src/components/may_tho/may-tho.ts`. Máy chủ: `trung_tam/routers/tho.py` (nhóm tuyến Bước 1), `trung_tam/buoc_1.py`, `trung_tam/may_tho.py`.

| FR | API chính | Mã chính (thêm) | Test |
|---|---|---|---|
| FR-EX-01 | `PUT /api/v1/dia-ban/{id}/tep-excel`, `GET /api/v1/dia-ban/{id}/tep` | `ui/web/src/components/chung/Uploader.vue`, `trung_tam/tep_dia_ban.py` | `tests/may_chu_trung_tam/test_buoc_1.py`, `ui/web/tests/may-tho.test.ts`, `ui/web/tests/tai-len.test.ts` |
| FR-EX-02 | `GET /api/v1/dia-ban/{id}/buoc-1/ngu-canh`, `POST …/buoc-1/kiem`, `POST …/buoc-1` | `scripts/1_process_land_data.py`, `ui/core/commands.py`, `ui/web/src/components/chay_buoc/trang-thai.ts` | `tests/may_chu_trung_tam/test_buoc_1.py`, `tests/test_stage1.py`, `ui/web/tests/buoc-1-trung-tam.test.ts` |
| FR-EX-03 | `POST /api/v1/dia-ban/{id}/buoc-1` | `scripts/1_process_land_data.py` | `tests/test_tach_theo_thon.py`, `tests/may_chu_trung_tam/test_buoc_1.py` |
| FR-EX-04 | (việc `buoc_2` tự xếp) | `trung_tam/buoc_2.py`, `scripts/2_gcn_tracker.py` | `tests/may_chu_trung_tam/test_buoc_2.py`, `tests/test_buoc1_roi_buoc2.py` |
| FR-EX-05 | `GET /api/v1/viec/{id}/nhat-ky-truc-tiep`, `POST /api/v1/viec/{id}/huy` | `ui/web/src/components/may_tho/ViecDangChay.vue`, `ui/web/src/components/may_tho/nhat-ky-viec.ts`, `ui/web/src/components/chung/LogView.vue` | `tests/may_chu_trung_tam/test_buoc_1.py`, `ui/web/tests/buoc-1-trung-tam.test.ts`, `ui/web/tests/may-tho.test.ts` |
| FR-EX-06 | `GET /api/v1/dia-ban/{id}/tep`, `GET …/tep/tai`, `GET /api/v1/dia-ban/{id}/viec` | `ui/web/src/components/may_tho/KetQuaBuoc1.vue`, `ui/web/src/components/may_tho/ViecMayTho.vue`, `trung_tam/phan_loai_phu.py` | `tests/may_chu_trung_tam/test_buoc_1.py`, `ui/web/tests/may-tho.test.ts`, `ui/web/tests/viec-web.test.ts` |
| FR-EX-07 | `GET` / `PUT /api/v1/dia-ban/{id}/da-lam` | `trung_tam/routers/so_sach.py`, `trung_tam/so_sach.py`, `scripts/da_lam.py` | `tests/may_chu_trung_tam/test_so_sach.py`, `tests/test_da_lam.py` |
| FR-EX-08 | `POST /api/v1/dia-ban/{id}/buoc-1/google-sheet`, `GET` / `POST` / `DELETE …/buoc-1/google-sheet/chia-se` | `trung_tam/phan_loai_sheet.py` | `tests/may_chu_trung_tam/test_phan_loai_sheet.py`, `ui/web/tests/may-tho.test.ts` |
| FR-EX-09 | — | — | **Chưa có** (Chưa làm) |

## 6. Chạy bước OCR (`OCR`)

Trang `/lam-viec/luong_ocr` — `ui/web/src/pages/luong_ocr.vue` → `ui/web/src/components/may_tho/Ocr4TrungTam.vue`. Máy chủ: `trung_tam/routers/tho.py` (nhóm tuyến OCR), `trung_tam/ho_so_quet.py`, `trung_tam/may_tho.py`. Script chạy ở máy thợ: `scripts/4_ocr_processor.py`.

| FR | API chính | Mã chính (thêm) | Test |
|---|---|---|---|
| FR-OCR-01 | `PUT /api/v1/dia-ban/{id}/ho-so-quet`, `PUT …/ho-so-quet/zip` | `ui/web/src/components/may_tho/DuaHoSoQuet.vue`, `ui/web/src/api/tai-len.ts` | `tests/may_chu_trung_tam/test_may_tho_tai_len.py`, `ui/web/tests/may-tho.test.ts` |
| FR-OCR-02 | `GET /api/v1/dia-ban/{id}/ocr/tinh-trang`, `GET …/ho-so-quet` | `scripts/config.py`, `ui/core/commands.py` | `tests/may_chu_trung_tam/test_may_tho.py`, `tests/test_ocr_theo_don_vi.py`, `ui/web/tests/ocr-4-trung-tam.test.ts` |
| FR-OCR-03 | `POST /api/v1/dia-ban/{id}/ocr` | `scripts/4_ocr_processor.py` | `tests/may_chu_trung_tam/test_may_tho.py`, `tests/may_chu_trung_tam/test_may_tho_lo.py`, `tests/test_banin_buoc4_ocr.py`, `tests/test_ocr_lai_chua_xong.py`, `ui/web/tests/ocr-4-trung-tam.test.ts` |
| FR-OCR-04 | `POST /api/v1/dia-ban/{id}/ocr` (loại đơn) | `scripts/4_ocr_processor.py` | `tests/test_ocr_ddk.py`, `tests/may_chu_trung_tam/test_may_tho.py` |
| FR-OCR-05 | `POST /api/v1/dia-ban/{id}/ocr/tao-lai` | `scripts/4_ocr_processor.py` | `tests/may_chu_trung_tam/test_may_tho.py`, `ui/web/tests/may-tho.test.ts` |
| FR-OCR-06 | `GET /api/v1/may-tho/cua-toi`, `POST /api/v1/dia-ban/{id}/ocr` | `ui/web/src/components/may_tho/MayThoDich.vue`, `ui/web/src/components/may_tho/may-tho-cua-toi.ts` | `tests/may_chu_trung_tam/test_may_tho.py`, `ui/web/tests/may-tho.test.ts` |
| FR-OCR-07 | `GET /api/v1/dia-ban/{id}/viec`, `POST /api/v1/viec/{id}/huy`, `GET /api/v1/viec/{id}/nhat-ky-truc-tiep` | `ui/web/src/components/may_tho/ViecMayTho.vue`, `ui/web/src/components/chung/nhom-log.ts`, `ui/web/src/api/hang-viec.ts` | `tests/may_chu_trung_tam/test_viec.py` (hàng việc, hủy), `tests/may_chu_trung_tam/test_buoc_1.py` + `ui/web/tests/may-tho.test.ts` (`nhat-ky-truc-tiep`), `ui/web/tests/nhom-log.test.ts`, `ui/web/tests/hang-viec.test.ts`, `ui/web/tests/viec-web.test.ts` |
| FR-OCR-08 | — | — | **Chưa có** (Chưa làm) |

## 7. Rà soát OCR (`RS`)

Trang `/lam-viec/ra_soat_ocr` — `ui/web/src/pages/ra_soat_ocr.vue`, `ui/web/src/components/ra_soat_ocr/ra-soat.ts`, nguồn `ui/web/src/components/ra_soat_ocr/nguon.ts`. Máy chủ: `trung_tam/routers/ra_soat.py`, `trung_tam/ra_soat.py`; lõi `ui/core/ra_soat.py`, `scripts/ocr/review.py`.

| FR | API chính | Mã chính (thêm) | Test |
|---|---|---|---|
| FR-RS-01 | `GET /api/v1/dia-ban/{id}/phien-ocr`, `GET /api/v1/phien-ocr/{id}/ra-soat` | `ui/web/src/components/ra_soat_ocr/ThanhTrangThai.vue`, `ui/web/src/components/ra_soat_ocr/ChipVanDe.vue`, `ui/web/src/components/ra_soat_ocr/bang-ho-so.ts` | `tests/may_chu_trung_tam/test_ra_soat.py`, `ui/web/tests/ra-soat.test.ts`, `ui/web/tests/ra-soat-bang-ho-so.test.ts` |
| FR-RS-02 | `GET /api/v1/ra-soat-dong/{id}/trang-anh`, `GET /api/v1/ra-soat-dong/{id}/anh` | `trung_tam/routers/ra_soat_anh.py`, `ui/web/src/components/chung/ImageViewer.vue` | `tests/may_chu_trung_tam/test_ho_so.py`, `ui/web/tests/image-viewer.test.ts`, `ui/web/tests/image-viewer-van-ban.test.ts`, `ui/web/tests/trung-tam.test.ts` |
| FR-RS-03 | `PATCH /api/v1/ra-soat-dong/{id}` | `ui/web/src/components/ra_soat_ocr/FormDong.vue`, `ui/web/src/components/chung/OChon.vue` | `ui/web/tests/ra-soat-form-goi-y.test.ts`, `ui/web/tests/o-chon.test.ts`, `tests/test_ra_soat_core.py`, `tests/may_chu_trung_tam/test_ra_soat.py` |
| FR-RS-04 | `PATCH /api/v1/ra-soat-dong/{id}` | `ui/web/src/components/ra_soat_ocr/FormDong.vue` | `tests/may_chu_trung_tam/test_ra_soat.py`, `tests/test_review_update.py`, `ui/web/tests/ra-soat.test.ts` |
| FR-RS-05 | `POST /api/v1/ra-soat-dong/{id}/chep` | `ui/core/ra_soat.py` | `tests/may_chu_trung_tam/test_ra_soat.py`, `ui/web/tests/trung-tam.test.ts` |
| FR-RS-06 | `DELETE /api/v1/ra-soat-dong/{id}` | `ui/core/ra_soat.py` | `tests/may_chu_trung_tam/test_ra_soat.py`, `tests/test_ra_soat_core.py`, `ui/web/tests/ra-soat.test.ts` |
| FR-RS-07 | `PATCH /api/v1/ra-soat-dong/{id}` | `ui/web/src/components/ra_soat_ocr/LuoiHoSo.vue` | `ui/web/tests/ra-soat-luoi-cot.test.ts`, `ui/web/tests/ra-soat-luoi-doc.test.ts`, `ui/web/tests/ra-soat-luoi-vung.test.ts`, `ui/web/tests/ra-soat-bang-ho-so.test.ts` |
| FR-RS-08 | — (trình duyệt) | `ui/web/src/components/ra_soat_ocr/nhap-nho.ts`, `ui/web/src/components/chung/hoi-roi-trang.ts` | `ui/web/tests/ra-soat-nhap-nho.test.ts`, `ui/web/tests/hoi-roi-trang.test.ts` |
| FR-RS-09 | `PUT` / `DELETE /api/v1/dia-ban/{id}/dang-lam` | `trung_tam/dang_lam.py`, `ui/web/src/components/ra_soat_ocr/dang-lam.ts`, `ui/web/src/components/ra_soat_ocr/AvatarDangLam.vue` | `tests/may_chu_trung_tam/test_ra_soat.py`, `ui/web/tests/ra-soat-dang-lam.test.ts` |
| FR-RS-10 | `GET /api/v1/phien-ocr/{id}/lich-su`, `…/o-da-sua`, `…/dong-da-xoa`, `POST /api/v1/ra-soat-dong/{id}/khoi-phuc`, `POST /api/v1/phien-ocr/{id}/khoi-phuc-dong`, `…/khoi-phuc-luot` | `trung_tam/routers/lich_su.py`, `trung_tam/lich_su.py`, `ui/web/src/components/lich_su/LichSu.vue` | `tests/may_chu_trung_tam/test_lich_su.py`, `tests/may_chu_trung_tam/test_lich_su_api.py`, `ui/web/tests/lich-su.test.ts` |
| FR-RS-11 | `GET /api/v1/phien-ocr/{id}/ra-soat` | `ui/web/src/components/ra_soat_ocr/ra-soat.ts` | `ui/web/tests/ra-soat.test.ts` |
| FR-RS-12 | `GET /api/v1/phien-ocr/{id}/ra-soat` | `ui/core/ra_soat.py`, `scripts/da_lam.py` | `tests/may_chu_trung_tam/test_so_sach.py`, `tests/test_da_lam.py` |
| FR-RS-13 | `GET /api/v1/phien-ocr/{id}/chia-gop`, `POST …/chia-gop/chia`, `PUT …/chia-gop/nap`, `POST …/chia-gop/so-sanh`, `POST …/chia-gop/ghi` | `trung_tam/routers/ra_soat_chia_gop.py`, `trung_tam/chia_gop.py`, `ui/web/src/components/ra_soat_ocr/ChiaPhien.vue`, `ui/web/src/components/ra_soat_ocr/GopBang.vue` | `tests/may_chu_trung_tam/test_chia_gop.py`, `tests/test_chia_gop_ra_soat.py`, `ui/web/tests/chia-gop.test.ts`, `ui/web/tests/chia-gop-nguon.test.ts` |
| FR-RS-14 | `GET /api/v1/phien-ocr/{id}/so-nen` | `trung_tam/so_nen.py` | `tests/may_chu_trung_tam/test_so_nen.py`, `ui/web/tests/trung-tam-su-kien.test.ts` |
| FR-RS-15 | — | — | **Chưa có** (Chưa làm) |

## 8. Báo cáo Bước 5 và bàn giao (`BC`)

Hộp Báo cáo Bước 5 của trang `/lam-viec/ra_soat_ocr` — `ui/web/src/components/ra_soat_ocr/BaoCaoTrungTam.vue`, `ui/web/src/components/ra_soat_ocr/bao-cao-tt.ts`. Máy chủ: `trung_tam/routers/bao_cao.py`; script `scripts/5_export_ocr_report.py`.

| FR | API chính | Mã chính (thêm) | Test |
|---|---|---|---|
| FR-BC-01 | `POST` / `GET /api/v1/phien-ocr/{id}/bao-cao`, `GET /api/v1/phien-ocr/{id}/ban-giao`, `GET /api/v1/bao-cao/{id}/tai` | `scripts/5_export_ocr_report.py` | `tests/may_chu_trung_tam/test_bao_cao.py`, `ui/web/tests/bao-cao-tt.test.ts`, `ui/web/tests/bao-cao-trung-tam.test.ts` |
| FR-BC-02 | `GET` / `POST /api/v1/dia-ban/{id}/bao-cao-gom` | `scripts/5_export_ocr_report.py` | `tests/may_chu_trung_tam/test_bao_cao.py`, `ui/web/tests/bao-cao-tt.test.ts` |
| FR-BC-03 | `GET /api/v1/bao-cao/{id}/ho-so`, `POST …/ho-so/ve-tai`, `GET /api/v1/tai-zip-ho-so/{ve}` | `trung_tam/goi_zip.py`, `trung_tam/ve_tai.py` | `tests/may_chu_trung_tam/test_goi_zip.py`, `tests/test_xuat_ho_so.py`, `tests/may_chu_trung_tam/test_bao_cao.py` |
| FR-BC-04 | `GET /api/v1/bao-cao/{id}/thong-bao` | `scripts/thong_bao_kq.py` | `tests/test_thong_bao_kq.py`, `tests/may_chu_trung_tam/test_bao_cao.py` |
| FR-BC-05 | `POST` / `DELETE /api/v1/bao-cao/{id}/ban-giao`, `GET /api/v1/dia-ban/{id}/ban-giao` | `scripts/ban_giao.py`, `trung_tam/so_sach.py` | `tests/test_ban_giao.py`, `tests/may_chu_trung_tam/test_so_sach.py`, `tests/may_chu_trung_tam/test_bao_cao.py` |
| FR-BC-06 | `GET /api/v1/dia-ban/{id}/ban-giao-drive` | `trung_tam/ban_giao_drive.py`, `trung_tam/kho_drive.py` | `tests/may_chu_trung_tam/test_ban_giao_drive.py`, `ui/web/tests/bao-cao-tt.test.ts` |
| FR-BC-07 | (trong việc `bao_cao`) | `scripts/5_export_ocr_report.py`, `trung_tam/theo_doi.py` | `tests/may_chu_trung_tam/test_theo_doi.py`, `tests/may_chu_trung_tam/test_bao_cao.py` |

## 9. Sổ theo dõi (`STD`)

Trang `/lam-viec/so_theo_doi` — `ui/web/src/pages/so_theo_doi.vue`, nguồn `ui/web/src/components/so_theo_doi/nguon.ts`. Máy chủ: `trung_tam/routers/so_theo_doi.py`, `trung_tam/theo_doi.py`; lõi `ui/core/tracker_io.py`.

| FR | API chính | Mã chính (thêm) | Test |
|---|---|---|---|
| FR-STD-01 | `GET /api/v1/dia-ban/{id}/so-theo-doi` | `ui/core/tracker_io.py` | `tests/may_chu_trung_tam/test_theo_doi.py`, `tests/test_tracker_io.py`, `ui/web/tests/so-theo-doi-nguon.test.ts` |
| FR-STD-02 | `PATCH /api/v1/so-theo-doi/{id}` | `ui/web/src/components/chung/EditableGrid.vue`, `ui/web/src/components/chung/luoi-phim.ts` | `ui/web/tests/luoi-phim.test.ts`, `tests/may_chu_trung_tam/test_theo_doi.py` |
| FR-STD-03 | `PATCH /api/v1/so-theo-doi/{id}` | `ui/web/src/components/chung/dem-sua.ts`, `trung_tam/theo_doi.py` | `tests/may_chu_trung_tam/test_theo_doi.py`, `ui/web/tests/dem-sua.test.ts` |
| FR-STD-04 | — (trình duyệt) | `ui/web/src/components/chung/dem-sua.ts`, `ui/web/src/components/chung/dem-nho.ts` | `ui/web/tests/dem-sua.test.ts`, `ui/web/tests/so-theo-doi-nguon.test.ts` |
| FR-STD-05 | `GET /api/v1/so-theo-doi/{id}/ho-so`, `GET /api/v1/so-theo-doi/{id}/ho-so/tep/{tep_id}` | `ui/web/src/components/so_theo_doi/XemHoSo.vue` | `ui/web/tests/so-theo-doi-xem-ho-so.test.ts`, `tests/may_chu_trung_tam/test_theo_doi.py` |
| FR-STD-06 | `GET /api/v1/dia-ban/{id}/so-theo-doi` (xem theo thôn) | `trung_tam/theo_doi_thon.py`, `ui/web/src/components/so_theo_doi/TongHopThon.vue` | `tests/may_chu_trung_tam/test_so_theo_doi_thon.py` |
| FR-STD-07 | `POST /api/v1/dia-ban/{id}/so-theo-doi/google-sheet`, `GET` / `POST` / `DELETE …/so-theo-doi/chia-se` | `trung_tam/so_theo_doi_sheet.py`, `ui/web/src/components/so_theo_doi/ChiaSeSheet.vue` | `tests/may_chu_trung_tam/test_so_theo_doi_thon.py`, `ui/web/tests/so-theo-doi-nguon.test.ts` |
| FR-STD-08 | `GET /api/v1/dia-ban/{id}/lich-su?loai=theo_doi&ma=&tab=` | `ui/web/src/pages/so_theo_doi.vue` (cột Lịch sử), `ui/web/src/components/lich_su/LichSu.vue`, `trung_tam/routers/lich_su.py`, `trung_tam/lich_su_doc.py` | `tests/may_chu_trung_tam/test_lich_su_api.py` (`test_so_theo_doi_va_quy_chu`) |

## 10. Nhập đơn đăng ký (`ND`)

Trang `/lam-viec/nhap_don` — `ui/web/src/pages/nhap_don.vue`, logic form `ui/web/src/components/nhap_don/don.ts`, lời gọi `ui/web/src/components/nhap_don/don-tt.ts`. Máy chủ: `trung_tam/routers/nhap_don.py` (dựng giấy), `trung_tam/routers/don_dkdd.py` (đơn đã lưu), `trung_tam/routers/don_mo.py` (đơn đang mở); lõi `ui/core/don_dang_ky.py`, `ui/core/nhap_don_form.py`, `scripts/don_word.py`.

| FR | API chính | Mã chính (thêm) | Test |
|---|---|---|---|
| FR-ND-01 | `GET /api/v1/dia-ban/{id}/nhap-don/mac-dinh` | `ui/core/don_dang_ky.py`, `ui/web/src/components/chung/OChon.vue` | `tests/test_nhap_don.py`, `tests/may_chu_trung_tam/test_nhap_don_web.py`, `ui/web/tests/nhap-don.test.ts`, `ui/web/tests/nhap-don-trung-tam.test.ts` |
| FR-ND-02 | `POST /api/v1/dia-ban/{id}/nhap-don/xem-truoc`, `POST …/nhap-don/word`, `POST …/nhap-don/pdf` | `scripts/don_word.py`, `ui/web/src/components/chung/PrintFrame.vue` | `tests/may_chu_trung_tam/test_nhap_don_web.py`, `tests/test_don_word.py`, `ui/web/tests/print-frame.test.ts`, `ui/web/tests/nhap-don-web.test.ts` |
| FR-ND-03 | `POST /api/v1/dia-ban/{id}/nhap-don/xem-truoc` | `ui/web/src/components/nhap_don/bo-cuc.ts` | `ui/web/tests/nhap-don-bo-cuc.test.ts`, `ui/web/tests/nhap-don-sap-thua.test.ts`, `ui/web/tests/nhap-don-vung.test.ts`, `tests/test_nhap_don_bang_thua_ngang.py` |
| FR-ND-04 | `POST /api/v1/dia-ban/{id}/nhap-don/thua` | `ui/web/src/components/nhap_don/DauPhanLoai.vue` | `tests/may_chu_trung_tam/test_chu_don.py`, `ui/web/tests/nhap-don-web.test.ts` |
| FR-ND-05 | `POST /api/v1/dia-ban/{id}/nhap-don/phien`, `POST …/nhap-don/anh`, `POST /api/v1/don-mo/{id}/anh` | `ui/web/src/components/nhap_don/KhungKy.vue`, `ui/web/src/components/nhap_don/ky.ts`, `trung_tam/don_phien.py` | `ui/web/tests/khung-ky.test.ts`, `ui/web/tests/nhap-don-camscan.test.ts`, `tests/test_cccd_don.py`, `tests/may_chu_trung_tam/test_nhap_don_web.py` |
| FR-ND-06 | `POST /api/v1/dia-ban/{id}/nhap-don/dung-don`, `POST /api/v1/dia-ban/{id}/don`, `PUT /api/v1/dia-ban/{id}/tep/{sha256}` | `ui/web/src/components/nhap_don/don-tt.ts` | `tests/may_chu_trung_tam/test_nhap_don_web.py`, `ui/web/tests/nhap-don-web.test.ts` |
| FR-ND-07 | `POST /api/v1/dia-ban/{id}/nhap-don/luu-ho-so` | `ui/web/src/components/nhap_don/don-tt.ts` | `tests/may_chu_trung_tam/test_nhap_don_web.py`, `ui/web/tests/nhap-don-web.test.ts` |
| FR-ND-08 | `GET /api/v1/dia-ban/{id}/don`, `GET …/don/tim`, `POST …/nhap-don/mo-da-luu`, `GET …/nhap-don/da-luu/{don_id}/word`, `DELETE /api/v1/don/{id}` | `ui/web/src/components/nhap_don/DonTrungTam.vue`, `ui/web/src/components/nhap_don/da-luu.ts`, `trung_tam/chu_don.py` | `tests/may_chu_trung_tam/test_nhap_don_theo_ngay_web.py`, `tests/may_chu_trung_tam/test_chu_don.py`, `ui/web/tests/nhap-don-da-luu.test.ts`, `ui/web/tests/nhap-don-web.test.ts` |
| FR-ND-09 | `POST /api/v1/don/{id}/ky-bu` | `ui/web/src/components/nhap_don/don-tt.ts` | `tests/may_chu_trung_tam/test_nhap_don_web.py`, `ui/web/tests/nhap-don-web.test.ts` |
| FR-ND-10 | `POST /api/v1/don/{id}/bo-sung-cccd` | `ui/web/src/components/nhap_don/don-tt.ts` | `tests/may_chu_trung_tam/test_nhap_don_web.py`, `ui/web/tests/nhap-don-web.test.ts` |
| FR-ND-11 | `POST /api/v1/dia-ban/{id}/nhap-don/xem-truoc`, `…/word`, `…/pdf` | `ui/web/src/components/nhap_don/don.ts`, `scripts/don_word.py` | `tests/test_nhap_don_chung_quyen.py`, `ui/web/tests/nhap-don-chung-quyen.test.ts`, `tests/may_chu_trung_tam/test_nhap_don_web.py` |
| FR-ND-12 | `POST /api/v1/dia-ban/{id}/nhap-don/xem-truoc` (giấy thông báo) | `ui/core/don_dang_ky.py` | `tests/may_chu_trung_tam/test_nhap_don_web.py`, `tests/test_nhap_don.py` |
| FR-ND-13 | `POST /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua`, `…/phieu-ke-thua/word`, `…/phieu-ke-thua/pdf`, `…/phieu-ke-thua/doc` | `trung_tam/routers/nhap_don_phieu.py`, `ui/core/phieu_ke_thua.py`, `ui/web/src/components/nhap_don/PhieuKeThua.vue` | `tests/test_phieu_ke_thua.py`, `tests/may_chu_trung_tam/test_nhap_don_phieu_web.py`, `ui/web/tests/nhap-don-phieu.test.ts` |
| FR-ND-14 | `POST /api/v1/dia-ban/{id}/nhap-don/doi-chieu-chu/dung-ten-don`, `…/doi-chieu-chu/giu-nguyen` | `trung_tam/routers/doi_chieu_chu.py`, `ui/core/doi_chieu_chu.py`, `ui/web/src/components/nhap_don/DoiChieuChu.vue` | `tests/may_chu_trung_tam/test_chu_don.py`, `ui/web/tests/nhap-don-doi-chieu.test.ts` |
| FR-ND-15 | `GET /api/v1/dia-ban/{id}/don/in` | `trung_tam/routers/don_dkdd.py` | `tests/may_chu_trung_tam/test_tiep_nhan.py`, `ui/web/tests/nhap-don-web.test.ts` |
| FR-ND-16 | — (trình duyệt) | `ui/web/src/components/nhap_don/don.ts` | `ui/web/tests/nhap-don-camscan.test.ts`, `ui/web/tests/nhap-don-phim.test.ts`, `ui/web/tests/nho-nguoi.test.ts` |
| FR-ND-17 | `POST /api/v1/dia-ban/{id}/don/chuyen` | `trung_tam/routers/don_dkdd.py` | `tests/may_chu_trung_tam/test_nhap_don_web.py`, `tests/may_chu_trung_tam/test_tiep_nhan.py` |

## 11. Bản đồ và quy chủ (`BD`)

Trang `/lam-viec/ban_do` — `ui/web/src/pages/ban_do.vue`, `ui/web/src/components/chung/MapView.vue`, `ui/web/src/components/chung/ban-do/ban-do-leaflet.ts`, nguồn `ui/web/src/components/ban_do/nguon.ts`. Máy chủ: `trung_tam/routers/ban_do.py`, `trung_tam/ban_do.py` (tuyến gốc `/api/v1/dia-ban/{id}/ban-do`).

| FR | API chính | Mã chính (thêm) | Test |
|---|---|---|---|
| FR-BD-01 | `GET …/ban-do/tong-quan`, `GET …/ban-do/to`, `GET …/ban-do/nhieu-to` | `ui/web/src/components/ban_do/tong-quan.ts` | `tests/may_chu_trung_tam/test_ban_do.py`, `ui/web/tests/ban-do.test.ts`, `ui/web/tests/ban-do-tat-ca.test.ts` (khung trống khi chưa có bản đồ: **chưa có**) |
| FR-BD-02 | `GET …/ban-do/tong-quan`, `GET …/ban-do/can-quy-chu` | `ui/web/src/components/ban_do/nguon.ts` | `ui/web/tests/ban-do-thon.test.ts`, `tests/may_chu_trung_tam/test_ban_do.py` |
| FR-BD-03 | `GET …/ban-do/can-quy-chu` | `ui/web/src/components/ban_do/TheCanQuyChu.vue` | `tests/may_chu_trung_tam/test_ban_do.py`, `ui/web/tests/ban-do-thon.test.ts` |
| FR-BD-04 | `PUT …/ban-do/quy-chu`, `GET …/ban-do/thua` | `ui/web/src/components/chung/TheThua.vue`, `ui/web/src/components/chung/ban-do/tu-luu-quy-chu.ts`, `scripts/quy_chu.py` | `tests/test_quy_chu.py`, `tests/may_chu_trung_tam/test_ban_do.py`, `ui/web/tests/tu-luu-quy-chu.test.ts`, `ui/web/tests/ban-do-nguon.test.ts` |
| FR-BD-05 | `GET …/ban-do/tim-chu` | `ui/web/src/components/ban_do/nguon.ts` | `tests/may_chu_trung_tam/test_ban_do.py`, `ui/web/tests/ban-do-nguon.test.ts` |
| FR-BD-06 | `GET …/ban-do/to` (kèm bộ so sánh) | `ui/web/src/components/chung/ban-do/ban-do-leaflet.ts` | `tests/may_chu_trung_tam/test_ban_do.py`, `ui/web/tests/ban-do-nguon.test.ts`, `tests/test_tai_lieu_khop_ma.py` |
| FR-BD-07 | — (trình duyệt) | `ui/web/src/components/chung/ban-do/ban-do.css`, `ui/web/src/components/chung/MapView.vue` | `tests/test_ban_do_mau_nut.py`, `tests/test_tai_lieu_khop_ma.py`, `ui/web/tests/ban-do.test.ts` |
| FR-BD-08 | `GET /api/v1/su-kien` (sự kiện bản đồ, quy chủ) | `ui/web/src/components/ban_do/nguon.ts` | `ui/web/tests/ban-do-nguon.test.ts` |
| FR-BD-09 | `GET /api/v1/dia-ban/{id}/lich-su?loai=quy_chu&ma=` | `ui/web/src/components/chung/TheThua.vue` (nút cuối tab Quy chủ), `ui/web/src/pages/ban_do.vue`, `ui/web/src/components/lich_su/LichSu.vue`, `trung_tam/routers/lich_su.py` | `tests/may_chu_trung_tam/test_lich_su_api.py` (`test_so_theo_doi_va_quy_chu`) |

## 12. Tiến độ (`TD`)

Trang `/lam-viec/tien_do` — `ui/web/src/pages/tien_do.vue`, nguồn `ui/web/src/components/tien_do/nguon.ts`, tab `ui/web/src/components/tien_do/tab.ts`. Máy chủ: `trung_tam/routers/tien_do.py`; lõi `ui/core/tien_do_hien.py`.

| FR | API chính | Mã chính (thêm) | Test |
|---|---|---|---|
| FR-TD-01 | `GET /api/v1/dia-ban/{id}/tien-do` | `ui/core/tien_do_hien.py` | `tests/may_chu_trung_tam/test_tien_do.py`, `tests/test_tien_do.py`, `ui/web/tests/tien-do-nguon.test.ts` |
| FR-TD-02 | `GET /api/v1/dia-ban/{id}/tien-do` | `ui/core/tien_do_hien.py` | `tests/test_tien_do.py`, `ui/web/tests/tien-do-tab.test.ts` |
| FR-TD-03 | `GET /api/v1/dia-ban/{id}/tien-do` | `ui/core/tien_do_hien.py` | `tests/test_tien_do.py`, `ui/web/tests/tien-do-tab.test.ts` |
| FR-TD-04 | `GET /api/v1/dia-ban/{id}/tien-do` | `ui/core/tien_do_hien.py` | `tests/may_chu_trung_tam/test_tien_do.py`, `ui/web/tests/tien-do-tab.test.ts` |
| FR-TD-05 | `GET /api/v1/dia-ban/{id}/tien-do/theo-thoi-gian`, `POST /api/v1/tien-do/moc` | `ui/web/src/components/tien_do/moc.ts`, `ui/web/src/components/chung/BieuDo.vue` | `tests/may_chu_trung_tam/test_tien_do.py`, `ui/web/tests/bieu-do.test.ts`, `ui/web/tests/tien-do-nguon.test.ts` |
| FR-TD-06 | `GET /api/v1/tien-do/tong-quan` | `ui/core/tien_do_hien.py` | `tests/may_chu_trung_tam/test_tien_do.py` |
| FR-TD-07 | `GET /api/v1/su-kien` | `ui/web/src/components/tien_do/nguon.ts` | `ui/web/tests/tien-do-nguon.test.ts` |

## 13. Báo cáo ngày (`BCN`)

Tab của `/lam-viec/tien_do` (`?tab=bao_cao_ngay`; `/lam-viec/bao_cao_ngay` chuyển về đây) — `ui/web/src/components/tien_do/BaoCaoNgay.vue`, `ui/web/src/components/tien_do/bao-cao-ngay.ts`. Máy chủ: `trung_tam/routers/tien_do_bao_cao_ngay.py` (tuyến gốc `/api/v1/dia-ban/{id}/bao-cao-ngay`); script `scripts/bao_cao_ngay.py`.

| FR | API chính | Mã chính (thêm) | Test |
|---|---|---|---|
| FR-BCN-01 | `POST …/bao-cao-ngay/tao-file`, `GET …/bao-cao-ngay/trang-thai` | `scripts/bao_cao_ngay.py` | `tests/test_bao_cao_ngay.py`, `tests/may_chu_trung_tam/test_tien_do_bao_cao_ngay.py` |
| FR-BCN-02 | `POST …/bao-cao-ngay/cap-nhat`, `GET …/bao-cao-ngay/bao-cao` | `scripts/bao_cao_ngay.py` | `tests/test_bao_cao_ngay.py`, `tests/may_chu_trung_tam/test_tien_do_bao_cao_ngay.py`, `ui/web/tests/bao-cao-ngay.test.ts` |
| FR-BCN-03 | (lịch nền của máy chủ) | `trung_tam/lich_bao_cao_ngay.py` | `tests/may_chu_trung_tam/test_tien_do_bao_cao_ngay.py`, `tests/may_chu_trung_tam/test_nen.py` |
| FR-BCN-04 | `PUT …/bao-cao-ngay/nhap-tay`, `PUT …/bao-cao-ngay/ky-theo-doi` | `ui/web/src/components/tien_do/BangTinh.vue` | `tests/may_chu_trung_tam/test_tien_do_bao_cao_ngay.py`, `ui/web/tests/tien-do-nguon.test.ts` |
| FR-BCN-05 | `GET …/bao-cao-ngay/tai-file`, `POST …/bao-cao-ngay/google-sheet`, `GET` / `POST` / `DELETE …/bao-cao-ngay/chia-se` | `trung_tam/bao_cao_drive.py` | `tests/may_chu_trung_tam/test_bao_cao_drive.py`, `ui/web/tests/tien-do-nguon.test.ts` |

## 14. Đổi tên theo mã GCN (`DTG`)

Trang `/lam-viec/doi_ten_gcn` — `ui/web/src/pages/doi_ten_gcn.vue` → `ui/web/src/components/may_tho/DoiTenTrungTam.vue`. Máy chủ: `trung_tam/routers/tho.py` (nhóm tuyến đổi tên), `trung_tam/tho_doi_ten.py`; lõi `scripts/doi_ten_gcn.py` (chạy ở máy thợ).

| FR | API chính | Mã chính (thêm) | Test |
|---|---|---|---|
| FR-DTG-01 | `GET /api/v1/may-tho/doi-ten`, `GET /api/v1/may-tho/cua-toi` | `ui/web/src/components/may_tho/MayThoDich.vue` | `tests/may_chu_trung_tam/test_may_tho_doi_ten.py`, `ui/web/tests/doi-ten-trung-tam.test.ts` |
| FR-DTG-02 | `POST /api/v1/dia-ban/{id}/doi-ten/doc`, `POST /api/v1/viec/{id}/huy` | `scripts/doi_ten_gcn.py` | `tests/test_doi_ten_gcn.py`, `tests/may_chu_trung_tam/test_may_tho_doi_ten.py` |
| FR-DTG-03 | `POST /api/v1/viec/{id}/doi-ten/ke-hoach`, `GET /api/v1/viec/{id}/anh/{sha256}` | `scripts/doi_ten_gcn.py`, `ui/web/src/components/doi_ten/sua.ts` | `tests/test_doi_ten_gcn.py`, `ui/web/tests/doi-ten-sua.test.ts`, `ui/web/tests/doi-ten-trung-tam.test.ts` |
| FR-DTG-04 | `POST /api/v1/dia-ban/{id}/doi-ten/doi` | `scripts/doi_ten_gcn.py` | `tests/test_doi_ten_gcn.py`, `tests/may_chu_trung_tam/test_may_tho_doi_ten.py` |
| FR-DTG-05 | — (trình duyệt) | `ui/web/src/components/doi_ten/nho-sua.ts`, `ui/web/src/components/chung/hoi-roi-trang.ts` | `ui/web/tests/doi-ten-sua.test.ts`, `ui/web/tests/hoi-roi-trang.test.ts` |

## 15. Quản trị (`QT`)

Trang `/lam-viec/quan_tri/<mục>` — `ui/web/src/pages/quan_tri.vue`. Mục: `tong_quan`, `tinh`, `xa`, `thon`, `to`, `bo_ban_do`, `tt_nguoi_dung`, `tt_thiet_bi`, `tt_nhat_ky`. Máy chủ: `trung_tam/routers/quan_tri_dia_ban.py` (tuyến gốc `/api/v1/quan-tri-dia-ban`), `trung_tam/routers/quan_tri_ban_do.py`, `trung_tam/routers/quan_tri_nguoi.py`, `trung_tam/routers/nhat_ky.py`.

| FR | Mục | API chính | Mã chính (thêm) | Test |
|---|---|---|---|---|
| FR-QT-01 | mọi mục | `GET /api/v1/toi` | `ui/web/src/pages/quan_tri.vue`, `ui/web/src/components/quan_tri_dia_ban/quan-tri.ts` | `ui/web/tests/quan-tri-muc.test.ts`, `tests/may_chu_trung_tam/test_quan_tri_dia_ban.py` |
| FR-QT-02 | `tong_quan` | `GET /api/v1/quan-tri-dia-ban/tong-quan` | `ui/web/src/components/quan_tri_dia_ban/MucTongQuan.vue`, `trung_tam/quan_tri.py` | `tests/may_chu_trung_tam/test_quan_tri_dia_ban.py`, `ui/web/tests/quan-tri-dia-ban-cau-hinh.test.ts` |
| FR-QT-03 | `tinh` | `POST` / `PUT /api/v1/quan-tri-dia-ban/tinh` | `ui/web/src/components/quan_tri_dia_ban/MucTinh.vue` | `tests/may_chu_trung_tam/test_quan_tri_dia_ban.py`, `ui/web/tests/quan-tri-muc.test.ts` |
| FR-QT-04 | `xa` | `POST /api/v1/quan-tri-dia-ban/kiem-ten`, `POST …/tao`, `PUT …/xa`, `POST …/cat` | `ui/web/src/components/quan_tri_dia_ban/MucXa.vue`, `ui/web/src/components/quan_tri_dia_ban/HopThemDiaBan.vue` | `tests/may_chu_trung_tam/test_quan_tri_dia_ban.py`, `ui/web/tests/quan-tri-dia-ban-cau-hinh.test.ts` |
| FR-QT-05 | `thon` | `GET /api/v1/quan-tri-dia-ban/thon-moi-xa`, `POST …/thon/kiem`, `PUT …/thon` | `ui/web/src/components/quan_tri_dia_ban/MucThon.vue`, `ui/web/src/components/quan_tri_dia_ban/bang-thon.ts` | `tests/may_chu_trung_tam/test_quan_tri_dia_ban.py`, `ui/web/tests/bang-thon.test.ts` |
| FR-QT-06 | `to` | `GET` / `PUT /api/v1/quan-tri-dia-ban/to`, `GET` / `PUT …/quy-doi-to`, `POST …/quy-doi-to/thu` | `ui/web/src/components/quan_tri_dia_ban/MucTo.vue`, `ui/web/src/components/quan_tri_dia_ban/TabQuyDoiTo.vue`, `ui/web/src/components/quan_tri_dia_ban/to-ban-do.ts` | `tests/may_chu_trung_tam/test_quan_tri_dia_ban.py` |
| FR-QT-07 | `bo_ban_do` | `GET` / `POST` / `PUT` / `DELETE /api/v1/dia-ban/{id}/quan-tri-ban-do/bo`, `PUT …/bo-chinh`, `POST …/doc`, `DELETE …/to-khong-ro-nguon`, `PUT /api/v1/dia-ban/{id}/ban-do/dgn`, `POST /api/v1/dia-ban/{id}/ban-do/doc` | `ui/web/src/components/quan_tri_ban_do/MucBoBanDo.vue`, `trung_tam/quan_tri_ban_do.py`, `scripts/xuat_ban_do.py` | `tests/may_chu_trung_tam/test_quan_tri_ban_do.py`, `tests/may_chu_trung_tam/test_may_tho_ban_do.py`, `tests/test_rs_microstation.py`, `ui/web/tests/quan-tri-bo-ban-do-hop.test.ts`, `ui/web/tests/quan-tri-bo-ban-do-nguon.test.ts` |
| FR-QT-08 | `tt_nguoi_dung` | `GET` / `POST /api/v1/quan-tri/nguoi-dung`, `PATCH …/nguoi-dung/{id}`, `PUT` / `DELETE …/nguoi-dung/{id}/quyen/{dia_ban}` | `ui/web/src/components/quan_tri_trung_tam/MucNguoiDung.vue`, `ui/web/src/components/quan_tri_trung_tam/quan-tri-trung-tam.ts` | `tests/may_chu_trung_tam/test_danh_tinh.py`, `ui/web/tests/quan-tri-trung-tam.test.ts` |
| FR-QT-09 | `tt_thiet_bi` | `GET /api/v1/quan-tri/thiet-bi`, `POST …/thiet-bi/{id}/thu-hoi` | `ui/web/src/components/quan_tri_trung_tam/MucThietBi.vue` | `tests/may_chu_trung_tam/test_danh_tinh.py`, `ui/web/tests/quan-tri-trung-tam.test.ts` |
| FR-QT-10 | `tt_nhat_ky` | `GET /api/v1/nhat-ky`, `GET /api/v1/nhat-ky/loc`, `GET /api/v1/nhat-ky/{id}/chi-tiet`, `GET /api/v1/nhat-ky/xuat` | `ui/web/src/components/quan_tri_trung_tam/MucNhatKy.vue`, `trung_tam/nhat_ky_xem.py` | `tests/may_chu_trung_tam/test_nhat_ky_trang.py`, `ui/web/tests/quan-tri-trung-tam.test.ts` |
| FR-QT-11 | — | mọi tuyến ghi; lượt tải `tai_ve`; lượt xem giấy tờ `xem_giay_to` | `trung_tam/nhat_ky.py` | `tests/may_chu_trung_tam/test_nhat_ky_du.py` (mọi tuyến ghi có nhật ký hoặc nằm trong `MIEN`); `tai_ve`: `tests/may_chu_trung_tam/test_bao_cao.py` (báo cáo Bước 5), `tests/may_chu_trung_tam/test_tien_do_bao_cao_ngay.py` (Báo cáo ngày), `tests/may_chu_trung_tam/test_nhap_don_theo_ngay_web.py` (Word đơn đã lưu); `xem_giay_to`: `tests/may_chu_trung_tam/test_nhat_ky_xem.py` (mọi tuyến trả ảnh / PDF giấy tờ, gộp theo giờ), `tests/may_chu_trung_tam/test_tiep_nhan.py` (PDF đơn của người khác, đơn đang mở), `tests/may_chu_trung_tam/test_cua_rust_tep.py` (cửa Rust ghi trùng bản Python) |
| FR-QT-12 | — (dòng lệnh) | `PUT /api/v1/nhap/dia-ban`, `PUT /api/v1/nhap/dia-ban/{id}/phien-ocr/{ma_phien}`, `PUT /api/v1/nhap/tep/{sha256}`… | `trung_tam/day_len.py`, `trung_tam/routers/nhap.py` | `tests/may_chu_trung_tam/test_day_len.py` (nút trên giao diện: **chưa có** — Chưa làm) |

## 16. Máy thợ và hàng việc (`MT`)

Không có trang riêng; trạng thái máy thợ hiện ở thanh bên, trang Chạy bước OCR, Đổi tên theo mã GCN, mục Bộ bản đồ. Máy chủ: `trung_tam/routers/viec.py`, `trung_tam/viec.py`, `trung_tam/routers/tho.py`, `trung_tam/may_tho.py`. Máy thợ: `trung_tam/tho.py` (Python), `rust/crates/tho/src/cai.rs`, `rust/crates/tho/src/cap_nhat.rs` (Rust).

| FR | API chính | Mã chính (thêm) | Test |
|---|---|---|---|
| FR-MT-01 | `POST /api/v1/dia-ban/{id}/viec`, `POST /api/v1/viec/nhan`, `POST /api/v1/viec/{id}/gia-han`, `…/xong`, `…/loi`, `…/huy` | `trung_tam/viec.py` | `tests/may_chu_trung_tam/test_viec.py`, `tests/may_chu_trung_tam/test_kiem_cheo_viec_nen.py` |
| FR-MT-02 | `POST /api/v1/quan-tri/may-tho`, `GET /api/v1/tho/viec/{id}/goi`, `GET /api/v1/tho/tep/{sha256}`, `POST /api/v1/tho/viec/{id}/ocr-xong` | `trung_tam/xac_thuc.py`, `trung_tam/may_tho.py`, `trung_tam/tho.py` | `tests/may_chu_trung_tam/test_may_tho.py`, `tests/may_chu_trung_tam/test_danh_tinh.py`, `tests/test_tho_goi_la.py` |
| FR-MT-03 | `GET /api/v1/may-tho/cua-toi`, `PUT /api/v1/tho/thong-tin` | `ui/web/src/components/may_tho/may-tho-cua-toi.ts` | `tests/may_chu_trung_tam/test_may_tho.py`, `ui/web/tests/may-tho.test.ts`, `ui/web/tests/doi-ten-trung-tam.test.ts` |
| FR-MT-04 | `POST /api/v1/dang-nhap/ma-ghep`, `POST /api/v1/quan-tri/may-tho` | `rust/crates/tho/src/cai.rs` | `tests/test_banin_cai.py` |
| FR-MT-05 | `GET /api/v1/goi-ma/{loai}`, `GET /api/v1/tho/ban-rust` | `trung_tam/goi_ma.py`, `trung_tam/ban_tho.py`, `trung_tam/routers/goi_ma.py`, `rust/crates/tho/src/cap_nhat.rs` | `tests/may_chu_trung_tam/test_goi_ma.py`, `tests/may_chu_trung_tam/test_ban_tho.py`, `tests/test_tho_tu_cap_nhat.py` |
| FR-MT-06 | — | — | **Chưa có** (Chưa làm) |

## 17. App Bá Nin, trang đầu, cập nhật (`APP`)

| FR | Trang | API chính | Mã chính | Test |
|---|---|---|---|---|
| FR-APP-01 | `/` (trang đầu) | `GET /`, `GET /api/v1/ban-app/{nen}/bo-cai` | `trung_tam/routers/trang_dau.py`, `trung_tam/routers/ban_app.py` | `tests/may_chu_trung_tam/test_ban_app.py`, `tests/may_chu_trung_tam/test_web.py` |
| FR-APP-02 | `/lam-viec/cai_dat` | `GET /api/v1/ban-app/{nen}`, `GET /api/v1/ban-app/{nen}/tep/{ten}` | `trung_tam/routers/ban_app.py`, `ui/web/src/pages/cai_dat.vue`, `ui/web/src/components/cai_dat/KhoiApp.vue`, `ui/web/src/api/app-ba-nin.ts` | `tests/may_chu_trung_tam/test_ban_app.py`, `tests/may_chu_trung_tam/test_danh_tinh.py`, `ui/web/tests/app-ba-nin.test.ts` |
| FR-APP-03 | `/lam-viec/ban_do` (trong app) | `GET /api/v1/dia-ban/{id}/ban-do/to`, `…/nhieu-to` | `ui/web/src/api/ngoai-tuyen.ts`, `ui/web/src/api/tai-san-ban-do.ts` | `ui/web/tests/ngoai-tuyen.test.ts` |

## 18. Hỏi đáp, hướng dẫn (`HD`) — đã xoá

Trang `/lam-viec/huong_dan`, tuyến `/api/v1/hoi-dap/*`, `ui/web/src/pages/huong_dan.vue`, `ui/core/huong_dan.py`, `trung_tam/routers/hoi_dap.py` và test của chúng đã gỡ 29/12/2026. Bảng dưới giữ để tra mã FR cũ, không còn là truy vết hiện hành.

| FR | API chính | Mã chính (thêm) | Test |
|---|---|---|---|
| FR-HD-01 | `GET /api/v1/hoi-dap/huong-dan` | `ui/core/huong_dan.py` | `tests/may_chu_trung_tam/test_hoi_dap.py`, `ui/web/tests/huong-dan.test.ts` |
| FR-HD-02 | `GET /api/v1/hoi-dap/cau-hoi` | `ui/web/src/components/huong_dan/hoi-dap.ts` | `ui/web/tests/huong-dan.test.ts`, `tests/may_chu_trung_tam/test_hoi_dap.py` |
| FR-HD-03 | — | `ui/core/huong_dan.py`, `docs/HUONG_DAN_SU_DUNG.md` | `tests/test_huong_dan.py`, `tests/test_tai_lieu_khop_ma.py` |

---

## 19. Khoảng trống kiểm thử

### 19.1 FR chưa có test (7 — đều là việc *Chưa làm*)

| FR | Nội dung | Ghi chú |
|---|---|---|
| FR-CHUNG-08 | Tìm toàn cục theo mã GCN / tên chủ / tờ–thửa | Kế hoạch cải thiện CN-2 |
| FR-CHUNG-09 | Kiểm trùng xuyên trang | CN-5 |
| FR-TN-13 | Hoàn tác / lịch sử ở Tiếp nhận | CN-11 |
| FR-EX-09 | Tách theo tổ ngay trên trang | CN-4 |
| FR-OCR-08 | Tiền xử lý ảnh khi tin cậy thấp | CN-10 |
| FR-RS-15 | Tô ô cần xem theo độ tin cậy từng trường | CN-8 |
| FR-MT-06 | Nút tải `banin-cai.exe` trên bản web | may-chu-trung-tam.md mục 5n |

Viết test cùng lúc làm các FR này (CLAUDE.md: thêm / sửa test đi kèm thay đổi).

### 19.2 FR đã có nhưng một phần tiêu chí chưa có test

| FR | Phần chưa có test | Đề xuất |
|---|---|---|
| FR-CHUNG-02 | Tìm trang (Ctrl K), phím `g` + chữ sang trang. Chỉ phím `?` có test (`ui/web/tests/phim-hoi.test.ts`). | Vitest cho bảng lệnh và bảng phím sang trang. |
| FR-DT-07 | Nút **Dùng GT của hồ sơ khác** và danh sách chọn ở mục *Hồ sơ* của trang điện thoại (tuyến `nguon-gt`, `gt-tu` có test máy chủ). | Vitest cho `MucHoSo.vue`: hiện nút khi chưa có GT, chọn hồ sơ nguồn. |
| FR-BD-01 | Khung trống khi chưa có bộ bản đồ / chưa có tờ (nút **Mở Quản trị › Bộ bản đồ** cho quản trị viên, câu nhờ quản trị viên cho người khác). | Vitest dựng trang Bản đồ với tổng quan rỗng, hai vai. |
| FR-BD-03 | Công tắc *Ẩn đã quy chủ* (tuyến `can-quy-chu` có test, công tắc phía trình duyệt chưa thấy). | Vitest cho thẻ Cần quy chủ. |
| FR-QT-12 | Nút xếp việc đẩy dữ liệu trên giao diện (chưa làm). | Làm cùng CN-4. |

### 19.3 FR chỉ kiểm trên dữ liệu giả / thiết bị giả

Có test tự động nhưng chưa nghiệm thu trên dữ liệu hay thiết bị thật (README mục *Trạng thái các phần*). Đây là khoảng trống **nghiệm thu**, không phải thiếu test. Bảng khớp đúng 17 FR *Thí điểm* của [05-yeu-cau-chuc-nang.md](05-yeu-cau-chuc-nang.md) mục 19:

| FR | Còn thiếu |
|---|---|
| FR-DT-01, FR-DT-02, FR-DT-05, FR-DT-06, FR-DT-07 | Thử trên iPhone thật |
| FR-DT-04 | CCCD + ký mới thử trên trình duyệt cỡ điện thoại với dữ liệu giả; thử trên điện thoại thật |
| FR-RS-13 | Chia / Gộp với phiên thật |
| FR-ND-02 | In trên máy in thật; Edge trên Windows |
| FR-ND-13 | Phiếu kê thửa với chữ viết tay thật |
| FR-TN-12 | Cắt giấy / làm rõ PDF trên ảnh điện thoại thật (đang tắt mặc định) |
| FR-OCR-04 | OCR đơn ĐKĐĐ chưa có GCN trên dữ liệu thật |
| FR-APP-03 | Bản đồ không cần mạng trong app Bá Nin thật (mới Vitest + `cargo test`); đo dung lượng / thời gian lần tải đầu |
| FR-DTG-01 … FR-DTG-05 | Thư mục hồ sơ có GCN + GT riêng; quyết định nối vào luồng hay gỡ |

### 19.4 Không có kiểm đầu-cuối trên trình duyệt

Chưa có bộ test đầu-cuối chạy trình duyệt thật qua nhiều trang (kế hoạch cải thiện PC-6). Các luồng nhiều trang — Tiếp nhận → Chuyển vào OCR → Bước 4 → Rà soát → Bước 5 → bàn giao; Bước 1 → Sổ theo dõi → Bản đồ → Tiến độ — hiện chỉ kiểm từng đoạn (test API + Vitest).

## 20. Cần người dùng xác nhận

1. **Cột Test liệt kê test chính, không đủ hết.** Một FR có thể còn test khác (nhất là test so hai bản Python / Rust `test_cua_rust_*`, không liệt kê). Có cần bảng đầy đủ sinh tự động từ mã (kế hoạch cải thiện KT-8) thay cho bảng viết tay này không?
2. **Mục 19.2** dựa trên tìm theo tên tuyến / hàm / nhãn; có thể test nằm ở tên khác. Người bảo trì xác nhận trước khi viết test mới.
3. **Mục 19.3:** người dùng đã nghiệm thu phần nào trên thiết bị / dữ liệu thật mà README chưa cập nhật thì báo để gỡ khỏi bảng.
4. **Tuyến máy chủ còn giữ mà giao diện không gọi** (ví dụ `POST /api/v1/dia-ban/{id}/buoc-0` sau khi bỏ Bước 0 khỏi giao diện) không có FR. Giữ ngoài ma trận hay thêm mục "tuyến không có FR"?
5. **Bảng này viết tay** — đổi tên / dời file thì phải sửa tay. Có muốn thêm một test kiểm mọi đường dẫn trong `docs/nghiep-vu/09-ma-tran-truy-vet.md` còn tồn tại (như `tests/test_tai_lieu_khop_ma.py` làm với `docs/*.md`) không?
