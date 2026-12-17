# Đóng góp — Bá Nin Land Documents

Quy ước đầy đủ ở [CLAUDE.md](CLAUDE.md); tài liệu kỹ thuật ở [docs/README.md](docs/README.md).

## Nhánh và PR

- Nhánh `claude/<mô-tả>` từ `origin/main`; commit tiếng Việt `<Khu vực>: …`.
- PR nhỏ theo một việc; Kiểm nhanh xanh thì tự gộp (merge commit), không xoá nhánh tự động.
- Xoá file/nhánh, deploy, chạy Kiểm tổng: cần người phụ trách chốt trước.

## Kiểm tra trước khi đẩy

```bash
python -X utf8 -m pytest tests/ -q          # Python (chỉ dữ liệu giả)
cd ui/web && npm ci && npm run check       # Vue: dựng + vue-tsc + Vitest
cd rust && cargo fmt --check && cargo clippy --workspace --all-targets -- -D warnings
```

Thêm/bỏ test thì cập nhật số test trong `README.md` cùng PR. Sửa hành vi thì cập nhật tài liệu tương ứng trong `docs/` cùng lần sửa.

## Dữ liệu

Không commit dữ liệu thật (CCCD, GCN, Excel địa chính có tên người), khoá API hay `.secrets/`. Test chỉ dùng dữ liệu giả.
