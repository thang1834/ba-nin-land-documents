# QUY TẮC GIT: NHÁNH · COMMIT · PR · GỘP

Quy trình Git cho kho `thang1834/ba-nin-land-documents` — áp dụng cho người và mọi phiên Claude Code. Đi cùng [CLAUDE.md](../../CLAUDE.md) (tài liệu đi cùng code, kiểm tra) và [docs/bao-tri.md](../../docs/bao-tri.md) mục 3b (CI). Viết theo cách kho đang làm thật (13/11/2026); chỗ nào khác hai file đó thì hai file đó thắng.

---

## 1. Mô hình nhánh

**Một nhánh lâu dài, mọi thay đổi qua PR** (trunk-based):

| Nhánh | Vai trò | Ai ghi |
|---|---|---|
| `main` | Bản chạy thật. Máy chính `git pull` từ đây; đưa lên máy chủ trung tâm (`trung_tam/trien_khai/dua_len.py`) từ đây. | Chỉ qua **gộp PR** — trừ hai ngoại lệ dưới. |
| `claude/<mô-tả>` | Một việc / một PR. Tách từ `origin/main`, gộp về `main`. | Người hoặc phiên Claude làm việc đó. |
| `python-cuoi` | Bản Python đầy đủ cuối cùng — **giữ vĩnh viễn** để khi cần chạy lại bằng Python (người dùng chốt 28/11/2026). Tạo từ commit `main` cuối còn đủ Python, ngay **trước** PR gỡ mã Python đầu tiên; chưa tạo khi `main` còn Python. | Không ai ghi sau khi tạo: không xóa, không gộp ngược vào `main`, không force push. |

- **Không có** `develop`, `release/*`, `hotfix/*`, `feature/*`. Sửa gấp cũng là một nhánh `claude/…` + PR như thường.
- Kho riêng tư gói GitHub Free **không có bảo vệ nhánh**: GitHub không chặn đẩy thẳng `main` hay gộp khi CI đỏ. Các quy tắc dưới là kỷ luật tự giữ.
- **Hai ngoại lệ duy nhất được commit thẳng vào `main`:**
  1. Bot `github-actions[bot]` (workflow `Dựng dist`) commit `Dựng lại ui/web/dist (CI, nguồn <sha>)` sau mỗi lần gộp có đổi `ui/web/`.
  2. Dựng `dist` bằng tay khi workflow đó đỏ ([bao-tri.md](../../docs/bao-tri.md) mục 3b).

---

## 2. Đặt tên nhánh

**Format:** `claude/<khu-vuc>-<mo-ta-ngan>`

- Tiền tố **`claude/`** cho mọi nhánh (kể cả nhánh tạo tay) — kho chỉ có một loại nhánh, không chia feature / bugfix.
- Phần mô tả: **tiếng Việt không dấu**, chữ thường, nối bằng `-`, khoảng ≤ 40 ký tự. Mở đầu bằng khu vực / trang để dễ tìm:

```
claude/ban-do-tat-ca-to          # Bản đồ
claude/nhap-don-chon-nam         # Nhập đơn
claude/doi-ten-tach-gcn          # Đổi tên theo mã GCN
claude/ra-soat-form-bo-cuc       # Rà soát OCR
claude/quan-tri-tinh-xa-thon     # Quản trị
claude/dien-thoai-gd2            # Trang điện thoại, giai đoạn 2
claude/bang-buoc-5               # việc nhiều bước: hậu tố -buoc-N / -gdN
claude/ba-nin-quet-<mo-ta>       # app ba-nin-quet/ (mục 9)
```

- Tên ngẫu nhiên do worktree tự đặt (`claude/great-tereshkova-426ccc`, `worktree-…`): **đổi tên trước lần đẩy đầu tiên** — `git branch -m claude/<mo-ta>`. Đã đẩy / đã có PR thì để nguyên.
- Không dấu, không khoảng trắng, không ký tự đặc biệt (tên nhánh đi vào đường dẫn worktree và URL).

---

## 3. Bắt đầu một nhánh

```bash
git fetch origin
git switch -c claude/<mo-ta> origin/main
```

- Tách từ **`origin/main` vừa fetch**, không từ `main` local (có thể đang chậm) và không từ nhánh khác chưa gộp. Việc mới thật sự cần nhánh chưa gộp thì tách từ nhánh đó và ghi trong PR "chờ #N gộp trước".
- **Thư mục đang chạy thật trên máy chính** chỉ đứng ở `main` và chỉ `git pull` — không sửa code, không đổi nhánh ở đó (máy chủ giao diện nạp lại code ở mỗi lần F5, đổi nhánh là người vận hành chạy code dở).
- **Làm song song = mỗi phiên một worktree** (Claude Code tự tạo dưới `.claude/worktrees/`). Mỗi worktree tự `cd ui/web && npm ci` (không dùng chung `node_modules`). `data/` không theo git — worktree không có dữ liệu thật; thử bằng dữ liệu giả, `GTDD_DATA_ROOT` hoặc `.thu/`.
- Đang có thay đổi chưa commit thì không đổi nhánh: commit tạm (mục 4.1) hoặc `git stash`.
- Trên Mac, vài file trong `data/` luôn hiện *modified* chỉ vì khác quyền file (`old mode 100644 / new mode 100755`). Bị chặn đổi nhánh / kéo vì chúng thì dùng `git -c core.fileMode=false switch …` (hay `merge` / `pull`), **không** sửa `git config`, không commit chúng.

---

## 4. Commit

### 4.1 Message — tiếng Việt, theo khu vực (không dùng Conventional Commits)

```
<Khu vực>: <thay đổi, nhìn từ phía người dùng>

<Vì sao, số đo, điều đã thử và bỏ — tùy chọn, khuyến khích>

Co-Authored-By: <model> <noreply@anthropic.com>     ← phiên Claude
```

- **Khu vực** = tên trang / bước / thành phần như người dùng gọi: `Bản đồ`, `Nhập đơn`, `Rà soát OCR`, `Đổi tên theo mã GCN`, `Sổ theo dõi`, `Quản trị`, `Trang điện thoại`, `Tiếp nhận`, `Bước 1`, `Kho Drive`, `Đóng gói`, `CI`, `README`, `Bá Nin Quét …`.
- Tiếng Việt có dấu, kể kết quả: "bỏ thông báo nổi khi nạp đơn đã lưu", "thêm …", "sửa …". Nhiều ý trong một dòng nối bằng `;` hoặc `,`.
- Một dòng, không chấm cuối, cố giữ dưới ~100 ký tự. Tham chiếu ngắn để cuối trong ngoặc: `(bước 3 kế hoạch bảng)`, `(rà soát T1-304)`.
- Thân: **vì sao** và **số đo** (trước / sau, máy đo, lô thử), không kể lại diff.

Ví dụ thật của kho:

```
Bản đồ: Hiện tất cả tờ nạp nhanh hơn, hết giật khi phóng / kéo
Nhập đơn: bỏ thông báo nổi khi nạp đơn đã lưu vào form
Đóng gói: thư mục dựng .dong_goi/ trong thư mục dự án thay C:\GTDD_DONG_GOI, đi qua tên ngắn 8.3
Đổi tên theo mã GCN: số tiến trình đọc GPU tính theo bộ nhớ card của từng máy (card 8 GB → 4)

Đo trên RTX 3070 8 GB, lô 37 file / 1.078 trang: 2 tiến trình 712 giây → 4 tiến trình 444 giây, …
```

Message đặc biệt:

| Trường hợp | Message |
|---|---|
| Cất việc dở để đổi nhánh (chỉ trên nhánh của mình) | `tam: <việc> (chưa xong)` — không dùng `WIP`; commit cuối của PR không được là commit `tam:` |
| Trộn `main` vào nhánh | để message mặc định `Merge remote-tracking branch 'origin/main' into claude/<…>` |
| Sửa thêm sau khi trộn (thường số test README) | `Trộn origin/main (sau #259); số test README 1660` |
| Bot dựng `dist` | `Dựng lại ui/web/dist (CI, nguồn <sha>)` — chỉ bot ghi |
| Dựng `dist` tay khi workflow đỏ | `Dựng lại ui/web/dist (dựng tay, nguồn <sha>)` |

### 4.2 Không bao giờ commit

| File | Lý do |
|---|---|
| `data/*` (trừ `data/templates/`, `data/README.md`, `data/chuan/README.md`), `data/cau_hinh.json` | Hồ sơ thật: họ tên, CCCD, GCN. `.gitignore` đã chặn — **đừng `git add -f`**. |
| `data/templates/excel/*.xlsx` ngoài bản trắng | Báo cáo thật. |
| `.secrets/` (khóa API, `google_client.json`, token `*.dpapi`) | Bí mật. |
| `ui/web/dist/` **trong PR** | CI dựng sau khi gộp (mục 6.3). `npm run build` trên máy sửa file `dist` đang theo dõi → trả về trước khi commit: `git checkout -- ui/web/dist`. |
| File `data/` chỉ đổi quyền (Mac) | Nội dung không đổi (mục 3). |
| `.claude/launch.json` khi chỉ thêm cấu hình riêng một máy (`giao-dien-mac`, `…-8505`) | Chỉ commit khi đổi cấu hình dùng chung. |
| `.thu/`, `.dong_goi/`, `dist/`, `graphify-out/`, `.venv/`, `ui/web/node_modules/`, `.claude/settings.local.json`, `~$*` | Rác dựng / thử / máy. |

Mẫu Excel / Word trong `data/templates/` chỉ commit khi **cố ý thay mẫu** ([bao-tri.md](../../docs/bao-tri.md) mục 6) và ghi rõ trong message.

### 4.3 Cách stage

- `git add <file>` từng file. **Không `git add -A` / `git add .`** — sẽ kéo theo `dist`, file đổi quyền, `launch.json`.
- Trước commit: `git status` + `git diff --staged`.
- Mỗi commit một ý; mỗi PR một việc người dùng nhìn thấy được.

---

## 5. Trước khi mở PR

1. **Cập nhật nhánh bằng merge, không rebase:**
   ```bash
   git fetch origin
   git merge origin/main
   ```
   Nhánh đã đẩy, nhiều phiên làm song song (~10 PR / ngày) — rebase rồi force push dễ đè việc người khác. Xung đột → mục 7.
2. **Tài liệu đi cùng code** theo [CLAUDE.md](../../CLAUDE.md): README (số test), `docs/*`, `docs/HUONG_DAN_SU_DUNG.md` + `ui/core/huong_dan.py`, `--help`.
3. **Test:** `python -X utf8 -m pytest tests/ -q` (cả bộ ~13–18 phút — chạy ít nhất các file liên quan; để CI chạy cả bộ thì ghi rõ trong PR). Sửa `ui/web/`: `cd ui/web && npm ci && npm run check`.
4. `graphify update .`
5. Thư viện Python: `requirements.txt` (sàn) và `constraints.txt` (bản ghim) cùng lần.
6. Soát diff cả nhánh: `git diff --stat origin/main...HEAD` — không có `ui/web/dist`, `data/`, `.secrets/`.

---

## 6. Pull Request

### 6.1 Mở PR

```bash
git push -u origin claude/<mo-ta>
gh pr create --base main --title "<Khu vực>: <thay đổi>" --body-file <file>
```

- Base luôn là `main`.
- **Title** cùng kiểu dòng đầu commit (tiếng Việt, `<Khu vực>: …`). PR một commit thì lấy luôn dòng đầu commit.
- PR sửa `ba-nin-quet/` **tách riêng** khỏi phần Python / web (mục 9).

### 6.2 Mô tả PR

Bỏ mục nào không có gì để nói; giữ thứ tự:

```markdown
## Vì sao
<Người dùng báo / yêu cầu gì — trích nguyên câu nếu có. Nguyên nhân tìm được.>

## Thay đổi
- <Theo trang / khu vực, nhìn từ phía người dùng; tên nút / ô đúng chữ trên giao diện.>

## Tự quyết, chưa hỏi lại người dùng
- <Chỗ tự chốt và hệ quả.>

## Kiểm
- pytest: <file test, số qua>; cả bộ <số> test: <đã chạy | để CI chạy>
- ui/web: dựng, vue-tsc, Vitest <số> test
- Trình duyệt / dữ liệu giả: <đã thử gì, kết quả>
- Chưa thử: <…>

## Sau khi gộp
<Chờ "Dựng dist" xanh rồi git pull | Đưa lên máy chủ trung tâm | Cập nhật máy thợ — danh sách ở CLAUDE.md mục Giao diện đang chạy>

🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

### 6.3 CI

- **`Kiểm`** (`kiem.yml`: *Giao diện Vue* `npm run check` + *pytest* cả bộ + `ruff check` + *Kiểm phụ thuộc* — cargo-deny theo `rust/deny.toml`, pip-audit, npm audit; quy ước tuổi tối thiểu 7 ngày khi nâng bản ở [bao-tri.md](../../docs/bao-tri.md) mục 3c) và **`Rust`** (`rust.yml`) chạy trên **máy chạy riêng** Windows. Từ 25/11/2026 **chạy theo đợt** (người dùng chốt, tạm thời tới khi hạn mức GitHub Actions sang kỳ mới thì trả lại như cũ): không tự chạy mỗi PR — chạy tay một lượt trên `main` sau mỗi đợt gộp và trước khi đưa lên máy chủ (`gh workflow run kiem.yml --ref main`, `gh workflow run rust.yml --ref main`). Máy chạy riêng tắt → việc nằm chờ (bấm *Re-run* khi bật lại).
- Trước khi gộp: chạy trên máy các test liên quan (kể cả `tests/test_tai_lieu_khop_ma.py`); lượt CI đợt đỏ → sửa trên `main` bằng PR trước khi đưa lên.
- **`Dựng dist`** (`dung-dist.yml`) chạy sau khi gộp, không chạy trên PR.

---

## 7. Gộp và sau khi gộp

### 7.1 Gộp

- Gộp trên GitHub bằng **Create a merge commit** — `gh pr merge <số> --merge`. Commit gộp để mặc định: `Merge pull request #N from thang1834/claude/<…>`.
- **❌ Không** *Squash and merge*, **không** *Rebase and merge* — cài đặt kho vẫn bật hai nút này, bấm nhầm là mất lịch sử nhánh.
- Gộp nhiều PR liền nhau: gộp từng cái; PR sau báo xung đột (thường số test README) thì làm lại mục 5 bước 1 rồi mới gộp.
- **Người dùng quyết định gộp.** Phiên Claude chỉ gộp khi được bảo.

### 7.2 Sau khi gộp

1. PR có đổi `ui/web/` → chờ workflow **Dựng dist** xanh (~2–3 phút); `main` có thêm commit của bot.
2. Máy chính, thư mục chạy thật: `git pull` (nếu git báo file `ui/web/dist` sẽ bị ghi đè → `git checkout -- ui/web/dist` rồi kéo lại).
3. Đưa lên máy chủ trung tâm / cập nhật máy thợ nếu PR ghi vậy ở mục *Sau khi gộp*.
4. Xóa nhánh (kho **không** tự xóa sau khi gộp):
   ```bash
   git push origin --delete claude/<mo-ta>
   git branch -d claude/<mo-ta>
   ```
   hoặc gộp kèm xóa: `gh pr merge <số> --merge --delete-branch`.
5. `Dựng dist` đỏ → dựng tay: `cd ui/web ; npm ci ; npm run build`, rồi `git add -f ui/web/dist`, commit thẳng `main` (mục 4.1).

---

## 8. Xung đột

```bash
git merge origin/main          # dừng ở file xung đột
git status
# sửa từng file, rồi:
git add <file-đã-gỡ>
git commit                     # giữ message merge mặc định
git merge --abort              # bỏ nếu gỡ sai
```

| Chỗ hay xung đột | Cách gỡ |
|---|---|
| Số test trong `README.md` | Sau khi trộn, đếm lại: `python -X utf8 -m pytest tests/ --collect-only -q -rs`, ghi số mới (`test_tai_lieu_khop_ma` kiểm số này) — có dòng `SKIPPED` (file test bị bỏ vì thiếu thư viện, vd `cv2`) hay mã thoát ≠ 0 thì số sai, cài đủ thư viện rồi đếm lại. |
| Bảng mốc quyết định `docs/bao-tri.md` mục 7 | Giữ dòng của cả hai phía, xếp theo ngày. |
| `ui/web/dist/**` (đánh dấu `binary`, không gộp được) | Nhánh không nên có `dist`; lấy bản của main: `git checkout origin/main -- ui/web/dist`. |
| `ui/web/package-lock.json`, `constraints.txt` | Lấy bản main, rồi cài / ghim lại đúng gói nhánh mình thêm (`npm install <gói>@<bản>`, sửa dòng ghim) — không sửa tay lock. |
| Mã, tài liệu | Đọc cả hai phía, không chọn mù một bên; chạy lại test liên quan; không chắc thì hỏi người làm PR kia. |

---

## 9. App `ba-nin-quet/` (Bá Nin Quét)

- Tên **Bá Nin Quét** từ 13/11/2026 (trước là SmartDoc Scanner, thư mục `smartdoc-scanner/`, nhánh `claude/smartdoc-…`, khu vực commit `SmartDoc …`). Mã gói app điện thoại `com.thangdz1834.banin` từ 20/11/2026 (Android + iPhone, trước `com.stephhoang.smartdoc.phone`). Mã định danh nội bộ khác vẫn mang chữ SmartDoc (bundle ID app Mac, gói Kotlin, thư mục dữ liệu, `_smartdoc-sync`, `SmartDocCore`, `SmartDoc.Core`, `SMARTDOC_*`) — không đổi.

- Nhập ngày 13/11/2026 bằng `git subtree` từ repo `stephhoang30/smartdoc-scanner` (commit `24189dd`, bản 1.0.109); **từ đó phát triển tiếp trong kho này**. Không `git subtree pull` / `push` với repo cũ trừ khi người dùng bảo.
- Nhánh `claude/ba-nin-quet-<mo-ta>`, PR **chỉ sửa trong `ba-nin-quet/`** — để `kiem.yml` bỏ qua đúng (`paths-ignore`) và lịch sử app gọn. Đổi đồng thời cả app và phần ba-nin thì tách hai PR.
- Commit cùng kiểu mục 4.1, khu vực `Bá Nin Quét` (vd `Bá Nin Quét iPhone: …`, `Bá Nin Quét Windows: …`).
- Kiểm: `swift test --package-path ba-nin-quet/Packages/SmartDocCore` (Windows: `dotnet test ba-nin-quet/App/Windows/SmartDoc.Core.Tests`). Tài liệu: `ba-nin-quet/README.md`, `ba-nin-quet/docs/`. `build/`, `release/` của app bị `.gitignore` của app bỏ qua — không commit bản dựng.

---

## 10. Lệnh nguy hiểm

| Lệnh | Hậu quả | Quy tắc |
|---|---|---|
| `git push --force` / `--force-with-lease` lên `main` | Mất commit gộp của người khác, mất commit `dist` của bot. | **CẤM.** |
| `git push --force-with-lease` lên nhánh `claude/…` | Ghi đè nhánh đã đẩy. | Chỉ nhánh của mình, chưa ai khác đẩy vào; ưu tiên không viết lại lịch sử đã đẩy. |
| `git clean -x` / `-X` (vd `git clean -fdx`) trong thư mục dự án | **Xóa cả file bị `.gitignore`**: `data/` (hồ sơ thật), `.secrets/`, `.venv/`. Không lấy lại được. | **CẤM.** `git clean -fd` (không `-x`) cũng phải xem `git clean -nd` trước. |
| `git stash --all` | Cất cả `data/`, `.secrets/` vào stash. | Không dùng; cần cất file chưa theo dõi thì `git stash -u`. |
| `git reset --hard`, `git checkout -- .`, `git restore .` | Mất thay đổi chưa commit (cả việc dở của phiên khác trên checkout dùng chung). | Chỉ khi chắc chắn; thường chỉ cần `git checkout -- ui/web/dist`. |
| `git branch -D` | Xóa nhánh chưa gộp. | Chỉ khi chắc chắn bỏ. |
| `git rebase` nhánh đã đẩy | Phải force push. | Không dùng — cập nhật nhánh bằng `git merge origin/main`. |

---

## 11. Quy tắc riêng cho phiên Claude Code

- Commit / đẩy / mở PR **khi người dùng yêu cầu** ("commit đi", "tạo PR"); **gộp PR chỉ khi người dùng bảo gộp**.
- Không đẩy thẳng `main`, không force push `main`, không sửa `git config` (cần thì `git -c <khóa>=<giá trị> <lệnh>` cho riêng lệnh đó), không `--no-verify`, không `--amend` commit đã đẩy.
- Trước commit: `git status` + `git diff`, **liệt kê file sẽ stage**, `git add <file>` từng file; trả `ui/web/dist` về nếu đã `npm run build`.
- Message theo mục 4.1, kết thúc `Co-Authored-By: <model> <noreply@anthropic.com>`; mô tả PR theo mục 6.2, kết thúc dòng 🤖.
- Thư mục dự án chính có thể là **checkout dùng chung** (máy chủ giao diện đang chạy, phiên khác đang sửa): làm trong worktree riêng; không đổi nhánh / reset checkout dùng chung khi chưa hỏi.
- Chia sub-agent làm song song: mỗi nhánh phụ một nhóm file không giao nhau; chỉ phiên chính chạy `npm run build` và giữ `ui/web/dist`.
- Báo rõ trong câu trả lời và trong PR (mục *Sau khi gộp*) khi thay đổi cần đưa lên máy chủ trung tâm hay cập nhật máy thợ.
