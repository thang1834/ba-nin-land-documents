# Khu Bản đồ

Xem và tra cứu bản đồ địa chính MicroStation (.dgn) ngay trong Bá Nin Quét, thay cho mở MicroStation trên Windows. Chỉ đọc:
không ghi gì vào thư mục bản đồ.

## Dùng

- Công tắc khu trên thanh công cụ có ô thứ ba "Bản đồ", hoặc Tệp › Bản đồ (⇧⌘K).
- Thư mục bản đồ: thư mục chứa các thư mục xã (`Cẩm Lý/`, `Vũ Xá/`, …) và sổ cấp giấy `<xã>.xlsx`. Mặc định là
  `~/Documents/jobs/cds_bn/Bản đồ` nếu có; đổi ở nút thư mục trên thanh công cụ hoặc Cài đặt › Chung.
- Thanh bên: tờ theo xã (tờ nằm thẳng trong thư mục xã trước, thư mục con gập lại). Ô tìm nhận `100/25`,
  `tờ 100 thửa 25`, số thửa trần (trong xã của tờ đang xem), tên chủ có dấu hay không dấu, số seri.
- Bản đồ: kéo hoặc cuộn hai ngón để di, chụm hoặc cuộn bánh xe để phóng quanh con trỏ, bấm đúp để phóng to, phím
  `+` `-` `0`. Góc dưới trái là toạ độ VN-2000 dưới con trỏ (X Bắc, Y Đông), góc dưới phải là thước tỉ lệ.
- Bấm vào thửa: ranh được tô, bên phải là số thửa, diện tích (trên nhãn và tính theo ranh khi lệch), loại đất, tên
  chủ trên bản đồ, các dòng sổ cấp giấy, bảng toạ độ đỉnh theo chiều kim đồng hồ từ đỉnh Tây Bắc kèm độ dài cạnh
  (nút chép dán được vào Excel). Số phát hành có nút tìm bản quét GCN ở khu Quét hồ sơ.
- Nút Level: bật tắt từng level như Level Display. Mở tờ là tắt sẵn các level file đang tắt trong mọi view mở.
- Nút nền tối: vẽ như MicroStation; mặc định nền trắng như bản in, màu quá sáng được sẫm lại.

## iPhone

- Khu **Bản đồ** (thanh dưới): tờ theo xã, ô tìm ở đầu trang như bản Mac; chạm tờ hay kết quả là mở bản đồ.
- Nút **…** góc trên (thay nút "+" cũ): **Lấy bản đồ từ <Mac>** (khi đã ghép Mac), **Chép từ app Tệp** (thư mục xã,
  thư mục bản đồ gốc hay từng file .dgn, sổ .xlsx), **Xóa mọi bản đồ**. Màn trống "Chưa có bản đồ" có sẵn hai nút ấy.
- **Bản đồ của giao diện Bá Nin**: Mac đã ghép đưa các bộ bản đồ .dgn của giao diện web Bá Nin
  (`<thư mục Bá Nin>/data/<tỉnh>/<xã>/dau_vao/ban_do/<mã bộ>/`), mỗi bộ thành một thư mục xã trên iPhone mang tên có dấu
  của bộ trong `data/<tỉnh>/<xã>/ban_do/bo_ban_do.json` ("Cẩm Lý", "Vũ Xá", "Đan Hội-Ở", "Đan hội-NN"). Sổ cấp giấy
  `<tên bộ>.xlsx` trong thư mục bản đồ của app Mac (nếu trùng tên bộ) đi kèm, để iPhone tìm được tên chủ, seri. Địa bàn
  đang làm (`data/cau_hinh.json`) đi trước; bộ trùng tên bộ đã có thì thêm mã bộ vào tên; bộ trống, `raw/`, `sao_luu/`
  bỏ qua. Đo 14/11/2026: 210 tờ + 2 sổ, 114 MB.
- **Tự lấy**: mở khu Bản đồ, app về trước (cách nhau ít nhất 10 phút) và ngay sau khi ghép Mac, iPhone hỏi Mac rồi chỉ tải
  tờ mới hay tờ đổi (so cỡ và giờ sửa), xóa tờ Mac thôi đưa. Không thấy Mac thì im lặng. Tờ người dùng vuốt xóa không tự
  quay lại; bấm **Lấy bản đồ từ <Mac>** thì tải lại cả tờ đã xóa và báo kết quả. **Xóa mọi bản đồ** thì thôi tự lấy cho tới
  lần bấm lấy sau.
- Sổ các file đã lấy: `Application Support/SmartDoc/MapFromMac.json`. File chép từ app Tệp không có trong sổ nên không bao
  giờ bị xóa theo Mac. Đang tải mà chuyển nền thì xin thêm ít thời gian; hết giờ thì dừng, lần sau tải tiếp.
- Mac: **Cài đặt › Đồng bộ › Bản đồ cho iPhone › Thư mục Bá Nin** (thư mục có `data/`), kèm số tờ iPhone sẽ nhận. Chưa
  chọn thì app đoán từ nguồn cập nhật dựng sẵn (`…/ba-nin-quet/release/latest.json` → thư mục cha) hay
  `~/Documents/jobs/ba-nin-land-documents`. Mac chỉ đọc, không ghi gì vào thư mục Bá Nin.
- Đường đồng bộ (cổng 8790, cùng mã ghép): `GET /sync/maps` → `MapShareList` (đường dẫn trên iPhone, cỡ, giờ sửa);
  `GET /sync/map?path=` → nội dung file, chỉ file có trong danh sách. Mac bản cũ trả 404: iPhone báo cần cập nhật app Mac.

App iPhone: `MapLibrary.swift` (trạng thái), `MapImport.swift` (chép từ app Tệp), `MapFromMac.swift` (lấy từ Mac),
`MapListView.swift`, `MapSheetView.swift`, `MapCanvas.swift`.

## Phần lõi (`Packages/SmartDocCore`)

| File | Việc |
|---|---|
| `MapTypes.swift` | Kiểu chung: `DgnDrawing`, `DgnElement`, `DgnText`, `CadastralParcel`, `ParcelRegisterEntry`, `MapSheetFile`, `MapSearchHit` |
| `DgnReader.swift` | Chọn bộ đọc theo chữ ký đầu file |
| `DgnV7Reader.swift`, `DgnV7Geometry.swift` | DGN V7 (ISFF): số VAX, TCB, bảng màu, complex, cell, shared cell, liên kết phần lẻ UOR 0x51A9 |
| `DgnCompoundFile.swift` | File OLE2/CFB (dùng chung, đọc được cả .xls/.doc) |
| `DgnV8Reader.swift` | DGN V8 (tự giải mã, xem dưới) |
| `VietnameseLegacyText.swift` | Chữ TCVN3 (ABC) sang Unicode |
| `Cadastral*.swift` | Nhãn thửa và ranh thửa (đồ thị phẳng, duyệt mặt) |
| `MapCatalog.swift`, `ParcelRegister.swift` | Danh mục tờ, số tờ từ tên file, sổ cấp giấy Excel |
| `MapSearchIndex.swift`, `MapIndexer.swift`, `MapIndexCache.swift` | Chỉ mục tra cứu, bộ nhớ đệm nén trong `Application Support/SmartDocScanner/MapIndex/` |
| `MapShare.swift` | Bản đồ Mac đưa iPhone: tìm thư mục Bá Nin, liệt kê bộ / tờ, so với sổ đã lấy, tải qua `FormSyncHub` |

App: `MapModel.swift` (trạng thái), `MapScene.swift` (dựng sẵn đường và chữ để vẽ), `MapCanvas.swift` (khung vẽ AppKit),
`MapWorkspace.swift` (giao diện).

## Dữ liệu thật đo được (12/11/2026)

- 498 file .dgn: 271 V8 (Cẩm Lý gần như toàn V8), 227 V7. Bộ đọc V8 đọc 271/271 trong 0,71 s (release), V7 đọc
  227/227 trong 0,54 s. GDAL của QGIS chỉ đọc V7, và bỏ dở 5 file V7.
- Toạ độ VN-2000 kinh tuyến trục 107° (Bắc Giang cũ): x khoảng 429–437 nghìn, y khoảng 2 342–2 350 nghìn mét.
- V8: 233 file 1000 UOR/m, gốc (−5e8, −1e9) UOR; 38 file 100 UOR/m, gốc 0. V7: 28 tờ ở thư mục con có gốc toàn cục đặt
  nhầm, bộ đọc bỏ gốc khi bỏ đi thì bản vẽ mới vào vùng VN-2000.
- Chữ: 572 nghìn chữ 8 bit TCVN3, 211 nghìn chữ Unicode (137 file V8).
- Thửa: 92 812 thửa trên cả 498 tờ. 216 tờ nằm thẳng trong thư mục xã: 55 984 thửa, có ranh 85,7 %, diện tích 89,2 %, loại
  đất 88,6 %, tên chủ 65,7 %; Cẩm Lý V8 (118 tờ) ranh 90 %, diện tích 96 %, loại đất 94 %. Diện tích theo ranh lệch nhãn
  trên 5 % ở khoảng 2 % số thửa có ranh. Tờ đồn điền in ("đất ruộng đh") chỉ khoảng 46 % có ranh vì nét không khép kín.
- Chỉ mục: dựng cả 498 tờ trong 4 s (bản release, lần đầu), bộ nhớ đệm 6,4 MB, nạp lại 0,3 s. Dòng sổ cấp giấy ghép được
  vào thửa trên bản đồ: 1 439/1 469.
- 148/271 tờ V8 có level tắt (level 11 ký hiệu loại đất, bộ nhãn thứ hai ở level 49–55 của Đan Hội, ranh trùng ở 59–61).
- Sổ cấp giấy: Cẩm Lý 13 thôn 848 dòng (không có cột seri), Vũ Xá 6 thôn 623 dòng (cột seri trống), Đan Hội mẫu trống.
  Tìm theo seri vì thế chưa có dữ liệu để thử.

## Định dạng DGN V8 (giải mã cho bộ đọc này)

Số little-endian, offset tính từ đầu phần tử.

- Gói OLE. `/Dgn~H`: 20 byte rồi zlib. Model mặc định `/Dgn-Md/#000000/`: `Dgn~Mh` (zlib; 4096 byte rồi phần tử loại 66),
  `Dgn^G/$N` phần tử đồ hoạ, `Dgn^C/$N` phần tử điều khiển. Từ điển `/Dgn^Nm/$N`: TCB (9), bảng màu (5), định nghĩa
  shared cell (34), bảng (95/96), view (98), mặt nạ level (99).
- Mỗi luồng `$N`: 16 byte đầu (u32 số phần tử, u32 2 hoặc 3, 0, 0) rồi zlib. Nối `$1..$N` theo số trước khi duyệt: phần
  tử phức có thể vắt qua hai luồng.
- Đơn vị: phần tử 66 trong `Dgn~Mh`: +100 double UOR mỗi đơn vị lưu, +116/+124/+132 gốc toàn cục (UOR).
  Mét = (UOR − gốc) / UOR mỗi đơn vị.
- Đầu chung: +4 u8 loại; +6 u16 cờ (0x1000 đồ hoạ, 0x2000 có thành phần theo sau, 0x4000 là thành phần); +8 u32 số
  word theo sau (dài 4 + 2·word byte); +12 u32 vị trí linkage (4 + 2·giá trị); +16 u32 mã level nội bộ; +20 u64 mã phần
  tử; +28 double thời điểm sửa.
- Hiển thị: +36 graphic group; +44 thuộc tính (0x80 ẩn); +48 kiểu nét (0x7FFFFFFF theo level); +52 độ dày; +56 màu
  (0xFFFFFFFF theo level, > 255 là màu mở rộng chưa giải); dữ liệu riêng từ +108.
- Line: 4 double. Line string/shape: +108 n, điểm từ +116 (16 byte, 3D 24 byte). Elip: +108 a, b, góc, cx, cy. Cung:
  góc đầu, góc quét, a, b, góc xoay, cx, cy. Chữ: +108 phông, +112 căn lề, +114 số byte, +124 hệ số cao (×6/1000 ra UOR),
  +148 góc, +156/+164 gốc (góc dưới trái, như V7), chữ từ +174: 8 bit, hoặc `FF FE 01 00` + Latin-1, hoặc `FF FE` +
  UTF-16LE. Cell 2D: +108 tổng phần tử con, +148 ma trận 2×2, +180 gốc; tên ở linkage chuỗi số 1. Shared cell: +164
  ma trận 3×3 theo hàng, +236 gốc.
- Linkage chuỗi 0x56D2: u32 số thứ tự chuỗi, u32 số byte, chuỗi (`FF FD` + UTF-16LE khi Unicode).
- Bảng level (95): +36 mã nội bộ, +60 màu, +96 số level người dùng thấy, tên ở linkage. Level tắt nằm ở mặt nạ của
  view: view (98) +252 cờ (0x10000 đang mở); mặt nạ (99) +56 u64 kiểu V7 và linkage 0x5710 hai bit mỗi level (0 là tắt).

## Chưa làm

- Màu mở rộng (> 255) tạm lấy 8 bit thấp; kiểu nét riêng vẽ nét liền; kích thước, tag, B-spline V8 chưa đọc.
- Sổ địa chính, sổ mục kê `.xls` (BIFF) của Đan Hội chưa đọc (đã có `DgnCompoundFile` để mở gói).
- Chưa ghép nhiều tờ thành một bản đồ liền; chưa đo khoảng cách, chưa in.
