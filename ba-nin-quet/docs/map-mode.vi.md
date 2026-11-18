# Khu Bản đồ

Xem và tra cứu bản đồ địa chính MicroStation (.dgn) ngay trong Bá Nin Quét, thay cho mở MicroStation trên Windows. Chỉ đọc:
không ghi gì vào thư mục bản đồ.

## Dùng

- Mục **Bản đồ** ở thanh dưới, hoặc Xem › Bản đồ (⇧⌘K). Thanh dưới nổi trên bản đồ; nút chụp tròn giữa thanh sang khu Scan rồi mở camera iPhone vào lô hôm nay.
- Thư mục bản đồ: thư mục chứa các thư mục xã (`Cẩm Lý/`, `Vũ Xá/`, …) và sổ cấp giấy `<xã>.xlsx`. Mặc định là
  `~/Documents/jobs/cds_bn/Bản đồ` nếu có; đổi ở nút thư mục trên thanh công cụ hoặc Cài đặt › Chung.
- Mở lại app rồi vào khu Bản đồ: tờ xem lần trước tự mở; app cũng mở lại ở khu Bản đồ nếu lần trước đang ở đó. Nút Thông
  tin thửa (⌥⌘I) nhớ bật / tắt. Level, Nền bản đồ và nền tối chỉ hiện khi đang xem một tờ; chưa có thư mục bản đồ thì thanh công cụ
  không có nút nào của khu Bản đồ.
- Thanh bên: danh sách tờ 2 cấp (mục *Tờ 2 cấp* dưới). Thư mục bản đồ không có bộ nào thuộc bảng quy đổi thì danh sách
  theo xã như trước (tờ nằm thẳng trong thư mục xã trước, thư mục con gập lại). Ô tìm nhận `100/25`, `tờ 100 thửa 25`, số
  thửa trần (trong xã của tờ đang xem), tên chủ có dấu hay không dấu, số seri; số tờ gõ vào là số tờ 2 cấp.
- Bản đồ: kéo hoặc cuộn hai ngón để di, chụm hoặc cuộn bánh xe để phóng quanh con trỏ, bấm đúp để phóng to, phím
  `+` `-` `0`, mũi tên để di một phần năm khung (đã bấm vào bản đồ). Góc dưới trái là toạ độ VN-2000 dưới con trỏ (X Bắc, Y Đông), góc dưới phải là thước tỉ lệ.
- Bấm vào thửa: ranh được tô, bên phải là số thửa, diện tích (trên nhãn và tính theo ranh khi lệch), loại đất, tên
  chủ trên bản đồ, các dòng sổ cấp giấy, bảng toạ độ đỉnh theo chiều kim đồng hồ từ đỉnh Tây Bắc kèm độ dài cạnh
  (nút chép dán được vào Excel). Số phát hành có nút tìm bản quét GCN ở khu Quét hồ sơ.
- Nút Level: bật tắt từng level như Level Display. Mở tờ là tắt sẵn các level file đang tắt trong mọi view mở.
- Nút nền tối: vẽ như MicroStation; mặc định nền trắng như bản in, màu quá sáng được sẫm lại.
- Nút **Nền bản đồ** (biểu tượng bản đồ trên thanh công cụ): ảnh nền dưới các thửa. Xem mục *Ảnh nền* dưới.

## Ảnh nền (Mac, iPhone)

- Chọn: Mac ở nút **Nền bản đồ** trên thanh công cụ, iPhone ở nút **…** › **Nền bản đồ**. Có **Không nền** (mặc định),
  nhóm **Apple** (Bản đồ, Vệ tinh, Vệ tinh có nhãn) và nhóm **Google** (Bản đồ, Vệ tinh, Vệ tinh có nhãn). Lựa chọn nhớ
  qua `UserDefaults "mapBasemap"`. Có ảnh nền thì nút nền tối tắt; nền vệ tinh vẽ nét màu sáng như nền tối, nền bản đồ
  đường vẽ nét màu tối như nền trắng.
- Đặt ảnh: toạ độ VN-2000 của tờ đổi sang WGS84 cùng phép của giao diện web (`scripts/ban_do/toa_do.py`, pyproj):
  kinh tuyến trục 107° (Bắc Giang), k = 0,9999, bảy tham số VN-2000 → WGS84 theo QĐ 05/2007/QĐ-BTNMT. Lệch pyproj dưới
  1 cm (`MapGeodesyTests`). Ảnh lấy theo ô Web Mercator; mỗi ô vẽ thành hình bình hành qua ba góc đã đổi sang VN-2000
  (lưới VN-2000 lệch kinh tuyến chừng 0,3° ở Việt Yên). Tờ không có toạ độ VN-2000 (vẽ quanh gốc 0) thì không có nền.
- Apple: `MKMapSnapshotter` chụp từng ô 512 điểm (ảnh gấp đôi điểm ảnh), tối đa ba ô một lúc. Chụp rộng thêm 1/8 cạnh mỗi
  phía rồi cắt bỏ, vì MapKit in logo "Bản đồ" và chữ pháp lý ở góc mỗi ảnh. Nền Bản đồ dùng màu dịu, bỏ điểm quan tâm;
  Vệ tinh có nhãn bỏ điểm quan tâm. Ảnh chỉ giữ trong bộ nhớ (MapKit không cho lưu ra đĩa).
- Google: ô 256 điểm (`mt0…mt3.google.com/vt/lyrs=m|s|y&scale=2`, ảnh 512 điểm ảnh), tối đa sáu ô một lúc, bộ đệm đĩa
  `Caches/<mã gói>/MapTiles` (tối đa 512 MB, theo hạn Google ghi trong ô). Cùng nguồn ô với trang Bản đồ của giao diện web; không
  dùng khóa API nên Google có thể đổi hay chặn bất cứ lúc nào.
- Mức ô theo mức phóng (Apple tới mức 19, Google tới mức 20; phóng hơn thì phóng ảnh lên), quá 48 ô trên màn thì lùi một
  mức. Ô chưa về thì vẽ tạm ảnh của ô cha đã có; ô xin sau lấy trước. Mất mạng thì không có nền, 15 giây sau xin lại.
- Mac vẽ nền trong `MapCanvasView.draw`; iPhone vẽ trong từng ô của `CATiledLayer` (luồng nền) và ảnh về thì vẽ lại phần
  ô đó phủ. Kho chung: `MapBasemapStore` (lõi).

## Tờ 2 cấp (như trang Bản đồ trên web)

Từ 15/11/2026 Mac và iPhone xếp tờ như cách xem **Tờ 2 cấp** của trang Bản đồ trên giao diện web Bá Nin (người dùng:
"cấu trúc bản đồ trên web đang khác với app"). Cách xếp theo thư mục đã bỏ (người dùng 15/11: "bỏ theo thư mục kia đi,
giờ theo cái kia, xong ẩn nó đi"), không còn ô chọn cách xem; chỉ khi thư mục bản đồ không có bộ nào thuộc bảng quy đổi thì
danh sách mới theo thư mục xã như trước.

- **Số tờ**: xã Cẩm Lý mới gộp ba xã cũ, đánh một dãy tờ 1–250 như `QUY_DOI_TO['bac_ninh/cam_ly']` của web: Cẩm Lý cũ giữ
  số (tờ 1–129), Vũ Xá cũ cộng 129 (tờ 1–47 → 130–176), Đan Hội cũ cộng 176 (tờ 1–74 → 177–250). Đo 15/11/2026: thư mục
  bản đồ của Mac và các bộ iPhone lấy từ Mac đều ra 198 tờ, trùng đúng danh sách tờ 2 cấp của web.
- **Bộ**: mỗi thư mục xã là một bộ của một xã cũ. Bảng nhận cả tên bộ của web (iPhone lấy từ Mac theo tên ấy) lẫn tên thư
  mục của Mac: "Cẩm Lý", "Vũ Xá", "Đan Hội-Ở" (= thư mục "Đan Hội" của Mac), "Đan Hội-NN" (= "Đan hội-NN" của web, thư mục
  "đất ruộng đh" của Mac). Thư mục khác bắt đầu bằng tên xã cũ ("Đan Hội 2") thành bộ mang tên thư mục, như web nhận bộ
  chưa ghi xã cũ. Thư mục không thuộc xã nào (`Symb`, file nằm thẳng ở gốc) không có trong danh sách.
- **Danh sách**: chia theo xã cũ ("Vũ Xá cũ · tờ 130–176"), mỗi dòng "Tờ 140", bên cạnh "tờ cũ 11" khi số khác và "2 bộ"
  khi tờ có bản vẽ ở hai bộ. Chỉ tính tờ nằm thẳng trong thư mục bộ (web không có thư mục con); bản sửa trong thư mục con
  (`cu/`, `BanDO/`…) và file không ra số tờ (`tong.dgn`) không có trong danh sách.
- **Lớp chính**: tờ có ở nhiều bộ thì bộ đứng trước trong bảng là lớp chính, như thứ tự bộ của web (Đan Hội-Ở trước Đan
  Hội-NN); trong một bộ, tên theo kiểu Finder ("dc63" trước "to 63"). Tiêu đề bản đồ là "Tờ 236", dòng phụ là nguồn
  ("Đan Hội 60 · Đan Hội-Ở · dc60in"); thẻ thửa ghi "Tờ 236 · Đan Hội 60 · Đan Hội-Ở".
- **So với bộ** (như ô cùng tên của web): tờ có bản vẽ khác thì vẽ chồng ranh thửa của bản vẽ ấy, nét đứt kèm số thửa
  dưới nhãn của tờ đang xem. Mặc định là bản đầu tiên ở bộ khác (bản cùng bộ như "to 63", "DC 98-CU BO" chỉ so khi chọn
  tay); chọn **Không so sánh** thì nhớ cho các tờ sau. Mac: ô **So với bộ** góc trên trái bản đồ. iPhone: dòng "So với …"
  dưới thanh tiêu đề (chạm để đổi) và nút **…** › **So với bộ**. Màu nét là màu bộ của web; bộ màu xanh lam, đen, xám, nâu
  nhạt (Đan Hội-NN, Cẩm Lý, Vũ Xá) vẽ cam vì lẫn với nét ranh xanh, đen của bản vẽ MicroStation (web vẽ tờ chính nét xám
  nên không lẫn). Ranh của bộ so lấy ở chỉ mục, tờ chưa có trong chỉ mục thì đọc file.
- **Tìm**: số tờ gõ vào là số tờ 2 cấp và tìm trong cả xã mới dù đang xem xã nào: `140/5` là thửa 5 tờ 11 Vũ Xá cũ, `tờ
  236` ra các bản vẽ của tờ 236 (lớp chính trước); "3/5" không còn ra thửa của tờ 3 Vũ Xá cũ. Kết quả ghi số tờ 2 cấp, dòng
  phụ thêm nguồn ("Vũ Xá 11"). Dòng sổ cấp giấy (ghi tờ cũ) cũng đổi ra số tờ 2 cấp.
- **Bảng quy đổi** nằm trong mã (`MapMergePlan.camLy`, `Packages/SmartDocCore/Sources/SmartDocCore/MapMerge.swift`), chép
  từ `scripts/config.py` của web: đổi bảng của web (thêm xã cũ, đổi khoảng tờ) thì sửa cả ở đây. Chưa làm: "Hiện tất cả tờ"
  (nạp mọi tờ lên một bản đồ) và bấm thửa của bộ so sánh.

## iPhone

- Khu **Bản đồ** (thanh dưới): danh sách tờ 2 cấp (mục trên), ô tìm luôn ở đầu trang (cả khi cuộn) như bản Mac; chạm tờ
  hay kết quả là mở bản đồ. Gõ tờ/thửa rồi bấm **Tìm** trên bàn phím là mở ngay kết quả đầu của đúng chữ vừa gõ. Chạm lại
  Bản đồ trên thanh dưới là về danh sách tờ. Danh sách tờ 2 cấp không vuốt xóa từng tờ; xóa bằng **Xóa mọi bản đồ** (vuốt
  xóa còn ở danh sách theo xã, khi kho không có bộ nào thuộc bảng quy đổi).
- Màn tờ: chạm thửa thì tô ranh và hiện thẻ thửa ở đáy; thửa bị thẻ, thanh trên hay mép màn che thì bản đồ tự kéo vừa đủ
  cho thấy trọn thửa, không đổi mức phóng. Xem cả tờ và đưa thửa tìm được vào giữa tính trong phần giữa thanh trên và
  thanh tab. Nút **…**: Nền bản đồ, Nền tối, Level.
- Nút **…** góc trên (thay nút "+" cũ): **Lấy bản đồ từ máy chủ** (khi đã ghép máy chủ Bá Nin và chọn địa bàn), **Lấy bản
  đồ từ <Mac>** (khi đã ghép Mac), **Chép từ app Tệp** (thư mục xã, thư mục bản đồ gốc hay từng file .dgn, sổ .xlsx),
  **Xóa mọi bản đồ**. Màn trống "Chưa có bản đồ" có một nút: **Lấy từ máy chủ** khi đã ghép máy chủ, không thì **Lấy từ
  <Mac>** khi đã ghép Mac, không nữa thì **Chép từ app Tệp** (việc khác ở nút **…**). Việc nào đang chạy thì nút và mục
  của nó trong **…** ẩn đi, dòng tiến độ ở đáy thay chỗ.
- **Bản đồ từ máy chủ trung tâm** (18/11/2026, người dùng: "iphone lấy bản đồ từ máy chủ nhé"; như bản Android): ghép ở
  **Cài đặt › Máy chủ Bá Nin** — trên máy tính mở trang Tiếp nhận hồ sơ (bản web hay app Bá Nin), bấm **Ghép điện thoại**,
  iPhone bấm **Quét mã ghép** (hay dán liên kết `https://<máy chủ>/?ghep=<mã>` / mã) trong 10 phút; iPhone vào bằng tài
  khoản của người tạo mã (`POST /api/v1/dang-nhap/ma-ghep`, thiết bị loại `ios`; phiên trong Keychain, tài khoản ở
  `Application Support/SmartDoc/TrungTam.json`), chọn **Địa bàn** (mã ghép mang địa bàn của trang thì chọn sẵn). Tờ lấy
  theo cách xem mặc định của máy chủ (tờ 2 cấp khi địa bàn có bảng xã cũ, không thì bộ chính — `GET
  /api/v1/dia-ban/{id}/ban-do/dien-thoai`, rồi `…/dien-thoai/to?so_to=…` mỗi lần 20 tờ), thửa kèm chủ đã ghép (xác minh →
  Bước 1 + quy chủ → bản vẽ). Mỗi tờ thành file `<tờ>.bnto` (JSON nguyên văn của máy chủ) trong thư mục xã **"<xã> · máy
  chủ"**; màn tờ vẽ ranh thửa + số thửa (không có chữ, ký hiệu khác của bản vẽ .dgn), tìm thửa / tên chủ như tờ .dgn.
  Thư mục này không thuộc bảng quy đổi nên ở cách xem tờ 2 cấp nó nằm sau các mục xã cũ, theo thư mục (số tờ đã là tờ 2
  cấp). Tự lấy như Mac (mở khu Bản đồ, app về trước, cách nhau ít nhất 10 phút): chỉ tải tờ có `phien_ban` khác lần trước
  (bản vẽ đổi, Bước 1 / quy chủ đổi) hay mất file (tờ vuốt xóa tay cũng tải lại), xóa tờ máy chủ thôi có; đổi địa bàn thì bỏ thư mục địa bàn cũ. Sổ:
  `Application Support/SmartDoc/MapFromServer.json`. Máy chủ trả 401 (phiên hết, thiết bị bị thu hồi) thì iPhone tự đăng
  xuất, báo ghép lại.
- **Bản đồ của giao diện Bá Nin**: Mac đã ghép đưa các bộ bản đồ .dgn của giao diện web Bá Nin
  (`<thư mục Bá Nin>/data/<tỉnh>/<xã>/dau_vao/ban_do/<mã bộ>/`), mỗi bộ thành một thư mục xã trên iPhone mang tên có dấu
  của bộ trong `data/<tỉnh>/<xã>/ban_do/bo_ban_do.json` ("Cẩm Lý", "Vũ Xá", "Đan Hội-Ở", "Đan hội-NN"). Sổ cấp giấy
  `<tên bộ>.xlsx` trong thư mục bản đồ của app Mac (nếu trùng tên bộ) đi kèm, để iPhone tìm được tên chủ, seri. Địa bàn
  đang làm (`data/cau_hinh.json`) đi trước; bộ trùng tên bộ đã có thì thêm mã bộ vào tên; bộ trống, `raw/`, `sao_luu/`
  bỏ qua. Đo 14/11/2026: 210 tờ + 2 sổ, 114 MB.
- **Tự lấy**: mở khu Bản đồ, app về trước (cách nhau ít nhất 10 phút) và ngay sau khi ghép Mac, iPhone hỏi Mac rồi chỉ tải
  tờ mới hay tờ đổi (so cỡ và giờ sửa), xóa tờ Mac thôi đưa. Không thấy Mac thì im lặng. Tờ người dùng vuốt xóa không tự
  quay lại; bấm **Lấy bản đồ từ <Mac>** thì tải lại cả tờ đã xóa; app chỉ báo khi lỗi hay Mac chưa có bản đồ, lấy xong thì
  danh sách tờ tự đổi. **Xóa mọi bản đồ** thì thôi tự lấy cho tới
  lần bấm lấy sau.
- Sổ các file đã lấy: `Application Support/SmartDoc/MapFromMac.json`. File chép từ app Tệp không có trong sổ nên không bao
  giờ bị xóa theo Mac. Đang tải mà chuyển nền thì xin thêm ít thời gian; hết giờ thì dừng, lần sau tải tiếp.
- Mac: **Cài đặt › Đồng bộ › Bản đồ cho iPhone › Thư mục Bá Nin** (thư mục có `data/`), kèm số tờ iPhone sẽ nhận. Chưa
  chọn thì app đoán từ nguồn cập nhật dựng sẵn (`…/ba-nin-quet/release/latest.json` → thư mục cha) hay
  `~/Documents/jobs/ba-nin-land-documents`. Mac chỉ đọc, không ghi gì vào thư mục Bá Nin.
- Đường đồng bộ (cổng 8790, cùng mã ghép): `GET /sync/maps` → `MapShareList` (đường dẫn trên iPhone, cỡ, giờ sửa);
  `GET /sync/map?path=` → nội dung file, chỉ file có trong danh sách. Mac bản cũ trả 404: iPhone báo cần cập nhật app Mac.

App iPhone: `MapLibrary.swift` (trạng thái), `MapImport.swift` (chép từ app Tệp), `MapFromMac.swift` (lấy từ Mac),
`MapFromServer.swift` (lấy từ máy chủ trung tâm), `CentralServer.swift` + `CentralServerView.swift` (ghép máy chủ, Cài đặt ›
Máy chủ Bá Nin), `MapListView.swift`, `MapSheetView.swift`, `MapCanvas.swift`.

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
| `MapMerge.swift` | Tờ 2 cấp: bảng quy đổi (`MapMergePlan.camLy`), danh mục tờ 2 cấp, đổi kết quả tìm sang số tờ 2 cấp, cách xem đã chọn |
| `MapOverlay.swift` | Lớp so sánh: ranh thửa bộ khác nét đứt, số thửa, vẽ chung cho Mac và iPhone |
| `MapShare.swift` | Bản đồ Mac đưa iPhone: tìm thư mục Bá Nin, liệt kê bộ / tờ, so với sổ đã lấy, tải qua `FormSyncHub` |
| `ServerMap.swift` | Tờ của máy chủ trung tâm (`.bnto`): đọc, dựng bản vẽ + thửa như tờ .dgn (`MapSheetReader` chọn theo đuôi), danh sách / kế hoạch tải theo `phien_ban`, liên kết mã ghép |
| `MapGeodesy.swift` | VN-2000 ↔ WGS84 (Mercator ngang chuỗi Krüger, bảy tham số), ô Web Mercator, đặt ô vào lưới VN-2000, chọn ô theo mức phóng |
| `MapBasemap.swift` | Lựa chọn ảnh nền (`MapBasemap`), kho ảnh `MapBasemapStore`: chụp MapKit, tải ô Google, vẽ nền vào khung |

App: `MapModel.swift` (trạng thái), `MapScene.swift` (dựng sẵn đường và chữ để vẽ), `MapCanvas.swift` (khung vẽ AppKit),
`MapWorkspace.swift` (giao diện).

Chạy thử bản Debug trên Mac không cần chạm: `SMARTDOC_MAP_SHEET=<tên tờ>` (vd `DC 100`) vào khu Bản đồ và mở tờ đó khi
danh mục đọc xong.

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
- Vẽ trên Mac (15/11/2026, M3 Pro, tờ DC 30 Cẩm Lý 54 nghìn đoạn, khung 1100×860): nét và chữ vẽ sẵn thành ảnh rộng hơn
  khung 15 % mỗi bên, kéo / phóng chỉ dời ảnh, ảnh đúng khung vẽ lại ở nền. Kéo khi xem cả tờ 287 → 4 ms một khung, kéo ở
  4× 33 → 4 ms, chọn thửa 291 → 2 ms; mở tờ, Xem cả tờ giữ khoảng 295 ms. Ảnh vẽ sẵn tốn khoảng 35 MB khi khung toàn màn
  hình retina.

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
