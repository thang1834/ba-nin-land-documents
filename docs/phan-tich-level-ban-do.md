# Phân tích level bản đồ DGN — các bộ của Cẩm Lý

Lập ngày 05/11/2026. Số liệu lấy từ dữ liệu thô (`data/bac_ninh/cam_ly/ban_do/<bộ>/raw/`) sau lần dựng lại cùng ngày: **Cẩm Lý** 127 tờ, **Vũ Xá** 45 tờ, **Đan Hội-Ở** 21 tờ, **Đan hội-NN** 15 tờ. Cách app dùng level: [cac-buoc.md](cac-buoc.md) mục *Chọn level ranh thửa*.

Bổ sung 14/11/2026 (ảnh tờ 80, 83, 117): Level 62 = khung trong (tờ 117 vẽ bằng 4 nét rời); Level 45 = ranh và tên xứ đồng; Level 59 / 60 = chữ và ranh "Khu trích đo đất dân cư" / bao thổ cư; Level 5 = số thửa hệ cũ; Level 49 ở tờ 41 là cả một tờ khác (khung xoay, số 194+) dán đè; thửa tách chỉnh lý vẽ ở Level 2, 7, 8, 22, 27 tùy tờ. Từ ngày này app dựng ranh từ level 10 / 23 / 31 / 32 và chỉ thêm level khác khi khép được thửa khớp nhãn.

Cách đọc bảng:

- **Mục đích** suy ra từ hình nét (dài, ngắn, nhiều đỉnh, đứng / ngang tuyệt đối) và chữ mẫu trên level. Dòng ghi *(đoán)* là chưa chắc, cần người vận hành xem lại trong MicroStation.
- **App dùng** cho biết số tờ mà level được lấy làm ranh, và số tờ bị bỏ theo từng lý do:
  - *ký hiệu*: ≥ 80 % nét ngắn hơn 2 m;
  - *đồng mức*: Level 25/26 có nét nhiều đỉnh;
  - *khung/bảng*: mọi cạnh đều đứng / ngang tuyệt đối;
  - *cắt ngang*: bỏ level thì thêm ≥ 3 thửa khớp diện tích nhãn;
  - *bỏ cạnh khung*: chỉ bỏ các cạnh đứng / ngang của level, phần còn lại vẫn làm ranh.
- Level chỉ có chữ thì không làm ranh. App vẫn đọc chữ của mọi level để ghép số thửa, loại đất, diện tích, chủ, địa chỉ. Riêng nhãn độ cao của tờ có đồng mức thì bỏ.
- Cùng một số level có lúc mang tên khác nhau ("10" và "Level 10", "_0" là level Default). Mỗi tờ do một đơn vị vẽ nên quy ước không thống nhất hẳn. Vì vậy app xét từng tờ theo hình nét, không cố định theo tên level.

## 1. Bộ Cẩm Lý (bộ chính, 127 tờ)

| Level | Mục đích | Nét / chữ (tổng các tờ) | App dùng |
|---|---|---|---|
| Level 10, "10" | **Ranh thửa chính** | 93 400 nét, 1 833 km | Ranh ở 129 / 130 tờ có |
| Level 31, "31" | **Thủy hệ**: mép ao, mương, ngòi (chữ "Ao", "Ngòi Ba Đa") | 12 300 nét | Ranh ở 64 tờ |
| Level 23, "23", Level 24, Level 32 | Ranh phụ, không chữ: mép đường, bờ *(đoán)* | 6 000 nét | Ranh ở 74 tờ. Cắt ngang thửa ở 3 tờ |
| Level 60, "60" | Ranh khu đo, đường bao thửa rừng (tờ 1). Ở vài tờ là bảng tọa độ đỉnh thửa | 2 200 nét | Ranh ở 65 tờ. Cắt ngang ở 1 tờ (tờ 71: đường thẳng 1 km) |
| Level 40, "40" | **Địa giới xã** ("xã Đan Hội", "xã Cẩm Lý"), trùng ranh thửa ở mép xã | 150 nét | Ranh ở 42 tờ |
| Level 58 | Tên đường / mương. Ở tờ 1 là **đường chia thửa 3** (đường đỏ trong ảnh bạn gửi) | 22 nét, 713 chữ | Ranh ở 5 tờ |
| Level 14, "14" | **Nhà** (đường viền nhà; loại nhà "g", "b1" ghi ở Level 15), "giáp tờ số…" | 6 260 nét | Ranh ở 45 tờ. Cắt ngang ở 24 tờ (nhà chạm ranh làm lệch diện tích thửa) |
| Level 33, "33" | Ao, ghi chú. Nét viền ao / công trình *(đoán)* | 1 400 nét | Ranh ở 26 tờ. Cắt ngang ở 29 tờ |
| Level 45, "45" | **Ranh xứ đồng** + tên xứ đồng ("Khu Sau Làng", "Cống Đá") | 3 400 nét | Cắt ngang ở 44 tờ. Không phải ranh thửa |
| Level 9 | "Ranh giới theo GCN" (nét đứt) | 4 400 nét, 78 % ngắn | Ký hiệu ở 28 tờ, cắt ngang ở 17 tờ, ranh ở 36 tờ |
| Level 8, 16, 29, 30, 46, 49, 50 | Hành lang giao thông, mương, đường đất, ghi chú tọa độ… | vài trăm nét mỗi level | Phần lớn làm ranh. Cắt ngang ở 2–7 tờ mỗi level |
| Level 25 | **Đường đồng mức con** | 1 600 nét, 659 km, nhiều đỉnh | Đồng mức ở 34 tờ |
| Level 26 | **Đường đồng mức cái** (chữ "25.0", "50.0") | 620 nét | Đồng mức ở 31 tờ |
| Level 27 | **Ghi chú độ cao đồng mức** ("250", "300") | 349 chữ | Bỏ khỏi ghép nhãn (trước đây thành số thửa "300", "350" ở tờ 1) |
| Level 28 | **Điểm độ cao** ("256,9" + dấu chấm), tên đường / mương | 232 chữ | Bỏ khỏi ghép nhãn ở tờ có đồng mức |
| Level 11 | **Ký hiệu loại đất** (lúa, cây…) | 284 000 nét, đều < 2 m | Ký hiệu ở cả 121 tờ |
| Level 4, "4", "0" | Gạch ký hiệu ngắn. Chữ Level 4 là số thửa hệ cũ (7076…) | 57 000 nét < 2 m | Ký hiệu |
| Level 19 | Tên chủ sử dụng ("UBND xã", tên người). Nét là ký hiệu ngắn | 13 800 nét < 2 m | Ký hiệu |
| Level 13 | **Nhãn thửa**: số thửa, loại đất, diện tích. Nét là gạch phân số / đường dẫn nhãn | 109 000 chữ | Level số thửa ở 102 tờ. Bỏ cạnh khung ở 98 tờ |
| Level 1 | Nhãn thửa kiểu cũ ("72.4 / LUA", tên chủ) | 10 600 chữ | Level số thửa ở 16 tờ |
| Level 5, "5" | Số thửa **hệ cũ** (6315, 8635… đánh cả xã) + diện tích đất ở ("80.0m²") | 21 000 chữ | Không chọn làm số thửa khi tờ ghi "Tổng số thửa" |
| Level 2, 3, 12, 41 | Mã loại đất (LUC, LUK, DTL…) | chữ | Ghép loại đất |
| Level 6 | Kích thước cạnh ("5.00", "14.00") | chữ | Không ghép vào thửa |
| Level 7, 15 | Ghi chú đất ở ("ONT: 70.0"), loại nhà ("g", "b1") | chữ | Ghi chú |
| Level 17 | Số nhỏ 2–7: số tầng nhà / số hiệu điểm *(đoán)* | 6 900 chữ | Ghi chú |
| Level 18, 20, 21, "20" | Tên chủ, tên thôn | chữ | Chủ / địa chỉ |
| Level 22, 42, "22", "42" | Tên thôn, tên xứ đồng | chữ | Địa chỉ |
| Level 44, "44" | Số hiệu mảnh bản đồ ("349434-9-b") | chữ | Không ghép |
| Level 57, 59 | "giáp xã…", "giáp tờ số…", "Khu trích đo…" | chữ | Không ghép |
| Level 55 | **Bảng chỉnh lý** (219 ô, số 166, 187…) | 9 tờ | Khung/bảng ở 6 tờ (trước đây tờ 9 ra 208 "thửa" từ ô bảng) |
| Level 62, "62" | **Khung tờ** | 320 nét | Khung một hình bỏ từ trước |
| Level 63, "_0" | **Khung, lưới km, chữ tọa độ, bảng ghi chú thửa nhỏ, sơ đồ phân mảnh**; ở vài tờ có cả mép đường | 79 000 nét | Bỏ cạnh khung ở 120 tờ. Nét xiên còn lại làm ranh |
| Level 64–77, GPMB, "Tuong xay", NhanDiaChinhThua… | Level lẻ của 1–3 tờ (vẽ bằng phần mềm khác): ranh, tường, nhãn | ít | Theo các luật trên |

## 2. Bộ Vũ Xá (45 tờ)

Quy ước gọn và thống nhất nhất.

| Level | Mục đích | App dùng |
|---|---|---|
| Level 10 | **Ranh thửa** (22 000 nét) | Ranh ở cả 45 tờ |
| Level 30, 31, 46, 62, 22, 27, 35, 44 | Ranh phụ: thủy hệ, giao thông, ranh khu *(đoán)* | Ranh. Level 54 / 62 cắt ngang ở vài tờ |
| Level 14 | Nhà *(đoán)* | Ranh ở 15 tờ, cắt ngang ở 6 tờ |
| Level 13 | **Nhãn thửa** (số thửa ở cả 45 tờ) | Level số thửa, bỏ cạnh khung |
| Level 11, 12, 19 | Ký hiệu (nét < 2 m). Chữ Level 12 là số hiệu "KV38", "2207" | Ký hiệu |
| Level 2 | Mã loại đất | Ghép |
| Level 4 | Số thửa hệ cũ / diện tích | Chữ |
| Level 5, 6 | Tên chủ sử dụng | Chủ |
| Level 7, 48 | Tên thôn, xứ đồng | Địa chỉ |
| Level 25 | Tên xứ đồng ("Rộc Soi, thôn Vũ Trù Làng"). Ở Vũ Xá không phải đồng mức | Chữ |
| Level 26 | Kích thước, diện tích phụ | Chữ |
| Level 28, 39 | Tên đường, tên mương / sông | Ghi chú |
| Level 45, 47 | Tên huyện, tên xã | Chữ |
| Level 54 | Số hiệu mảnh + nét | Cắt ngang ở 3 tờ |
| Level 63 | Khung, lưới, chữ tọa độ | Bỏ cạnh khung |

## 3. Bộ Đan Hội-Ở (21 tờ)

Mỗi tờ một kiểu, nhiều level dùng lẫn: nhãn thửa ở Level 13, 5, 0, 12… tùy tờ.

| Level | Mục đích | App dùng |
|---|---|---|
| Level 10, 9, 23, 24, 33, 61, 25, 26 | Ranh thửa (mỗi tờ một vài level) | Ranh |
| Level 1 | **Lưới km** (1 260 km nét đứng / ngang) + chữ tọa độ | Khung/bảng ở 7 tờ |
| Level 4, 11, "0" | Ký hiệu (nét < 2 m) | Ký hiệu |
| Level 13, 5, 3, 12, 14 | Nhãn thửa (số thửa ở level khác nhau tùy tờ) | Level số thửa theo tờ |
| Level 15, 16, 18, 20, 51, 2, 6, 7, 8 | Ghi chú, nhà, ranh phụ | Ranh, hoặc bỏ khi cắt ngang (1–4 tờ mỗi level) |
| Level 19, 21 | Bảng / lưới ở vài tờ, nhãn ở tờ khác | Khung/bảng ở 1–2 tờ |
| Level 59, 63 | Khung, lưới, "Bảng ghi chú các thửa đất nhỏ" | Bỏ cạnh khung |
| Level 60 | Kích thước cạnh ("0,50", "2,30") | Chữ |
| Level 47, 43, 45 | Tên xã, tỉnh, huyện | Chữ |
| Level 52, 53, 56, 49, 54 | Tên thôn, xóm, chủ, xứ đồng, lô | Chữ |

## 4. Bộ Đan hội-NN (15 tờ)

| Level | Mục đích | App dùng |
|---|---|---|
| Level 10 | **Ranh thửa** | Ranh ở cả 15 tờ |
| Level 3, 22, 35, 40, 61… | Ranh phụ | Ranh |
| Level 11 | Hình thoi 1,25 m quanh mỗi số thửa (ký hiệu) | Ký hiệu ở 14 tờ |
| Level 4 | Ký hiệu | Ký hiệu |
| Level 1 | Lưới km | Khung/bảng ở 3 tờ |
| Level 19 | Bảng (số 299, 300, 301) | Khung/bảng ở 4 tờ |
| Level 53 | **Nhãn thửa** (số thửa ở 9 tờ) + tên chủ | Level số thửa |
| Level 13, 5 | Nhãn thửa ở các tờ còn lại | Level số thửa |
| Level 28, 39, 43, 47, 48, 51, 52, 54, 55, 60 | Tên đường, mương, tỉnh, xã, ghi chú, lô, kích thước | Chữ |
| Level 63 | Khung, lưới | Bỏ cạnh khung |

## 5. Còn cần người vận hành xem lại

- **Level 9 "Ranh giới theo GCN"** (Cẩm Lý, 81 tờ): ranh theo giấy chứng nhận, vẽ chồng lên ranh hiện trạng.
  - Ở 17 tờ, level này cắt ngang thửa đã khớp diện tích nhãn nên app bỏ.
  - Nếu cần xem riêng ranh theo GCN thì phải làm một lớp riêng trên trang Bản đồ (chưa có).
- **Level 14 (nhà)**: ở 24 tờ, nhà chạm ranh làm lệch diện tích thửa nên app bỏ. Ở 38 tờ app giữ, mỗi nhà thành một đa giác không nhãn nằm trong thửa.
- **Đường, mương nối thành mạng không có nét cắt ngang** (tờ 99): không tách được từng thửa giao thông. Phần này để trống như trước.
- **Đa giác không nhãn** (thửa chưa quy chủ, thửa giao thông / thủy lợi chưa ghi số, nhà ở các tờ giữ Level 14). Đã bỏ 2 147 mảnh vụn dưới 1 m² ở Cẩm Lý. Số còn lại theo bộ:
  - Cẩm Lý: 4 821 (2 213 từ 50 m² trở lên), bên cạnh 34 578 thửa có số;
  - Vũ Xá: 438;
  - Đan Hội-Ở: 1 492;
  - Đan hội-NN: 75.
