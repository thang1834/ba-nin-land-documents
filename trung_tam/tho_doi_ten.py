"""Bộ chạy con của máy thợ cho Đổi tên theo mã GCN (trung_tam/tho.py gọi bằng tiến trình con — dừng được cả cây khi mất việc). Dùng lại
nguyên lõi scripts/doi_ten_gcn.py như trang Đổi tên theo mã GCN trên máy (ui/api/routers/doi_ten_gcn.py): bộ nhớ đọc mã nằm ở
data/_he_thong/doi_ten/ của chính máy thợ, nên kế hoạch tính lại lúc đổi khớp đúng lần đọc (và khớp trang Đổi tên trên máy đó).

  python -X utf8 -m trung_tam.tho_doi_ten doc --thu-muc <thư mục> --ra <file JSON> [--llm] [--song-song N] [--gcn] [--doc-lai]
      đọc mã các PDF chưa đọc ("[i/N] <tên>" mỗi file xong; --doc-lai: Đọc lại từ đầu — bỏ kết quả máy đọc đã nhớ trước, giữ mã đã
      duyệt), rồi ghi {nhat_ky, llm_hong, so_luong: {goi_y, toi_da} (số luồng đọc song song của máy này), cau_may (dòng cấu hình máy
      thợ — dt.cau_may), canh_bao_doc (dt.canh_bao_doc: không ghi được nhật ký, model OCR không trả lời, không đọc song song được),
      …trang_thai()}
  python -X utf8 -m trung_tam.tho_doi_ten doi --thu-muc <thư mục> --ra <file JSON> --sua <file JSON> [--gcn]
      tính lại kế hoạch với sửa của người dùng ({khóa dòng: {ma?, doi?}}) rồi đổi tên → {ket_qua: [[tên cũ, tên mới, lỗi]], nhat_ky,
      canh_bao, thanh_cong, loi: [câu từng file hỏng] (dt.cau_ket_qua_doi — cùng câu với trang trên máy), …trang_thai() SAU khi đổi}.
      Không có dòng nào để đổi → mã thoát 2 kèm câu ✗.
trang_thai(): {ke_hoach (dòng ke_hoach() theo thứ tự tên — mang đủ khóa NEN nên máy chủ tính lại được theo ô sửa bằng dt.tinh_lai,
không cần thư mục), thu_tu (khóa dòng theo thứ tự hiện trên bảng — dt.thu_tu_bang: dòng cần xem lên trên), trung_da_co (tên đang có
trong _trung), nhat_ky_doc (kết quả đọc từng file), tom_tat_doc (dt.tom_tat_nhat_ky_doc), nhat_ky_doi_ten {dong (NHAT_KY_TOI_DA dòng
mới nhất), so_dong, so_lan}}. Dừng giữa lúc đọc (việc bị hủy → máy thợ dừng cả cây tiến trình): bộ nhớ đọc mã ghi sau TỪNG file nên
phần đã đọc được giữ, lần Đọc mã sau chỉ đọc phần còn lại.

Bản Rust (28/11/2026, mặc định tắt): BANIN_LENH_RUST có `doi-ten-gcn` + BANIN_LENH_RUST_TEP (scripts/lenh_rust.py) thì main chạy
`banin doi-ten-gcn <cùng tham số>` (rust/crates/banin/src/doi_ten_gcn/: `doc` không --llm — RapidOCR + pdfium Rust —, `doi`); lệnh
nhường (mã lenh_rust.MA_NHUONG — --llm, dạng chưa chắc trùng — trước khi ghi gì) thì chạy tiếp bản Python này; mã lenh_rust.MA_NHUONG_TIEP (bản
Rust đã đọc một phần rồi gặp dạng lạ giữa lượt) thì bản Python đọc nốt phần còn lại — bỏ --doc-lai, phần đã đọc nằm trong bộ nhớ."""

import argparse
import json
import sys
from pathlib import Path

GOC_DU_AN = Path(__file__).resolve().parent.parent
NHAT_KY_TOI_DA = 500                    # số dòng nhật ký đổi tên gửi lên máy chủ (mới nhất trước) — cả nhật ký vẫn nằm trong thư mục


def _scripts():
    duong = str(GOC_DU_AN / 'scripts')
    if duong not in sys.path:
        sys.path.insert(0, duong)


def _dt():
    _scripts()
    import doi_ten_gcn
    return doi_ten_gcn


def sua_sach(sua, ten_co):
    """Như ui/api/routers/doi_ten_gcn.sua_sach: chỉ khóa dòng của file đang có, chỉ hai trường ma / doi."""
    out = {}
    for khoa, s in (sua or {}).items():
        if not isinstance(s, dict) or (khoa not in ten_co and khoa.rpartition('|')[0] not in ten_co):
            continue
        d = {k: s[k] for k in ('ma', 'doi') if s.get(k) is not None}
        if d:
            out[khoa] = d
    return out


def trang_thai(dt, thu_muc, gcn):
    """Phần kết quả cả hai lệnh cùng trả (xem docstring đầu file) — trang trên app dựng bảng, khối đổi tên và hai nhật ký từ đây."""
    kho = dt.doc_kho_nho(thu_muc)
    try:
        nk = dt.doc_nhat_ky(thu_muc)
    except OSError:
        nk = []
    kh = dt.ke_hoach(thu_muc, kho, gcn=gcn)
    tt, dong = dt.nhat_ky_doc(thu_muc, kho)
    return {'ke_hoach': kh, 'thu_tu': dt.thu_tu_bang(kh), 'trung_da_co': sorted(dt.ten_trong_trung(thu_muc)),
            'nhat_ky_doc': dong, 'tom_tat_doc': dt.tom_tat_nhat_ky_doc(tt),
            'nhat_ky_doi_ten': {'dong': nk[:NHAT_KY_TOI_DA], 'so_dong': len(nk), 'so_lan': len({d['File nhật ký'] for d in nk})}}


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam.tho_doi_ten')
    p.add_argument('lenh', choices=('doc', 'doi'))
    p.add_argument('--thu-muc', required=True)
    p.add_argument('--ra', required=True)
    p.add_argument('--sua', default=None)
    p.add_argument('--llm', action='store_true')
    p.add_argument('--gcn', action='store_true')
    p.add_argument('--song-song', type=int, default=1)
    p.add_argument('--doc-lai', action='store_true')
    argv = sys.argv[1:] if argv is None else list(argv)
    _scripts()
    import lenh_rust
    ma = lenh_rust.chay_lenh('doi-ten-gcn', argv, GOC_DU_AN)
    if ma == lenh_rust.MA_NHUONG_TIEP:          # bản Rust đã đọc một phần rồi nhường: đọc nốt, không đọc lại từ đầu
        argv = [x for x in argv if x != '--doc-lai']
    elif ma is not None:
        return ma
    a = p.parse_args(argv)
    dt = _dt()
    thu_muc = Path(a.thu_muc)
    if a.lenh == 'doc':
        def sau(i, n, ten, _muc):
            print(f'   • [{i + 1}/{n}] {ten}', flush=True)
        if a.doc_lai:
            dt.doc_lai_tu_dau(thu_muc)
        thong_ke = {}
        _, llm_hong = dt.doc_thu_muc(thu_muc, llm=a.llm, sau=sau, song_song=a.song_song, thong_ke=thong_ke)
        may, toc_do = dt.cau_hinh_may(), dt.doc_toc_do()
        goi_y, toi_da = dt.goi_y_song_song(may, None, toc_do)
        ra = {'nhat_ky': thong_ke.get('nhat_ky'), 'llm_hong': llm_hong, 'so_luong': {'goi_y': goi_y, 'toi_da': toi_da},
              'cau_may': dt.cau_may(may, toc_do, goi_y, toi_da, chu='Máy thợ'), 'canh_bao_doc': dt.canh_bao_doc(thong_ke, llm_hong, 'Đọc mã'),
              **trang_thai(dt, thu_muc, a.gcn)}
        print(f'✅ Đọc xong {len(ra["ke_hoach"])} dòng kế hoạch', flush=True)
    else:
        sua = json.loads(Path(a.sua).read_text(encoding='utf-8')) if a.sua else {}
        tep = {t.name for t in dt.ds_pdf(thu_muc)}
        kh = dt.ke_hoach(thu_muc, dt.doc_kho_nho(thu_muc), sua_sach(sua, tep), a.gcn)
        if not any(d['doi'] for d in kh):
            print('✗ Chưa có file nào để đổi tên — tick dòng cần đổi hoặc sửa mã.', flush=True)
            return 2
        canh_bao = ''
        try:
            kq, ten_nk = dt.doi_ten(thu_muc, kh)
        except dt.DaDoiChuaGhiDu as e:
            kq, ten_nk, canh_bao = e.kq, e.ten_nk, str(e)
        except (OSError, ValueError) as e:
            print(f'✗ Chưa đổi tên file nào — không ghi được vào thư mục này ({type(e).__name__}).', flush=True)
            return 1
        cau = dt.cau_ket_qua_doi(kh, kq, ten_nk, canh_bao)
        try:
            sau = trang_thai(dt, thu_muc, a.gcn)
        except (OSError, ValueError):               # file ĐÃ đổi: không đọc lại được thư mục thì vẫn phải báo kết quả đổi (trang nhắc Đọc mã lại)
            sau = {}
        ra = {'ket_qua': [list(k) for k in kq], 'nhat_ky': ten_nk, 'canh_bao': canh_bao, 'thanh_cong': cau['thanh_cong'], 'loi': cau['loi'], **sau}
        print(f'✅ Đã xử lý {sum(1 for k in kq if not k[2])} / {len(kq)} file', flush=True)
    Path(a.ra).write_text(json.dumps(ra, ensure_ascii=False, default=str), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
