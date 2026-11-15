"""Bộ chạy con của máy thợ cho Đổi tên theo mã GCN (trung_tam/tho.py gọi bằng tiến trình con — dừng được cả cây khi mất việc). Dùng lại
nguyên lõi scripts/doi_ten_gcn.py như trang Đổi tên theo mã GCN trên máy (ui/api/routers/doi_ten_gcn.py): bộ nhớ đọc mã nằm ở
data/_he_thong/doi_ten/ của chính máy thợ, nên kế hoạch tính lại lúc đổi khớp đúng lần đọc (và khớp trang Đổi tên trên máy đó).

  python -X utf8 -m trung_tam.tho_doi_ten doc --thu-muc <thư mục> --ra <file JSON> [--llm] [--song-song N] [--gcn]
      đọc mã các PDF chưa đọc ("[i/N] <tên>" mỗi file xong), rồi ghi kế hoạch {ke_hoach: [dòng ke_hoach()], nhat_ky, llm_hong}
  python -X utf8 -m trung_tam.tho_doi_ten doi --thu-muc <thư mục> --ra <file JSON> --sua <file JSON> [--gcn]
      tính lại kế hoạch với sửa của người dùng ({khóa dòng: {ma?, doi?}}) rồi đổi tên → {ket_qua: [[tên cũ, tên mới, lỗi]], nhat_ky,
      canh_bao}. Không có dòng nào để đổi → mã thoát 2 kèm câu ✗."""

import argparse
import json
import sys
from pathlib import Path

GOC_DU_AN = Path(__file__).resolve().parent.parent


def _dt():
    duong = str(GOC_DU_AN / 'scripts')
    if duong not in sys.path:
        sys.path.insert(0, duong)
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


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam.tho_doi_ten')
    p.add_argument('lenh', choices=('doc', 'doi'))
    p.add_argument('--thu-muc', required=True)
    p.add_argument('--ra', required=True)
    p.add_argument('--sua', default=None)
    p.add_argument('--llm', action='store_true')
    p.add_argument('--gcn', action='store_true')
    p.add_argument('--song-song', type=int, default=1)
    a = p.parse_args(argv)
    dt = _dt()
    thu_muc = Path(a.thu_muc)
    if a.lenh == 'doc':
        def sau(i, n, ten, _muc):
            print(f'   • [{i + 1}/{n}] {ten}', flush=True)
        thong_ke = {}
        _, llm_hong = dt.doc_thu_muc(thu_muc, llm=a.llm, sau=sau, song_song=a.song_song, thong_ke=thong_ke)
        kh = dt.ke_hoach(thu_muc, dt.doc_kho_nho(thu_muc), gcn=a.gcn)
        ra = {'ke_hoach': kh, 'nhat_ky': thong_ke.get('nhat_ky'), 'llm_hong': llm_hong}
        print(f'✅ Đọc xong {len(kh)} dòng kế hoạch', flush=True)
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
        ra = {'ket_qua': [list(k) for k in kq], 'nhat_ky': ten_nk, 'canh_bao': canh_bao}
        print(f'✅ Đã xử lý {sum(1 for k in kq if not k[2])} / {len(kq)} file', flush=True)
    Path(a.ra).write_text(json.dumps(ra, ensure_ascii=False), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
