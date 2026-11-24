"""Phần của máy thợ bản Rust (`banin-tho`, rust/crates/tho) còn dựa vào lõi Python — máy thợ Rust gọi bằng tiến trình con, mỗi lệnh ghi
kết quả JSON vào --ra (lỗi → mã thoát khác 0: máy thợ báo việc lỗi, thử lại được). Bản Python (trung_tam/tho.py) KHÔNG dùng file này.

  python -X utf8 -m trung_tam.tho_phu truoc --goc <vùng tạm> --ma-dia-ban <mã> --ma-phien <mã> --tam <file> --ra <file JSON>
      trước Bước 4 của việc `ocr`: thư mục phiên trong vùng tạm (cfg.duong_dan + thu_muc_dot) → {dot}; bảng rà soát của phiên
      (tho.doc_cac_bang) cất vào --tam (pickle, chỉ máy thợ đọc lại ở lệnh `sau`).
  python -X utf8 -m trung_tam.tho_phu sau --tam <file> --doi-json <file JSON> [--ghi-de] --ra <file JSON>
      sau Bước 4: {bang (tho.doi_bang — phần khác của các bảng), thay_bang, ho_so}. --doi-json: [JSON hồ sơ (ho_so/<Mã>/<Mã>.json) vừa
      đổi]; có thì ho_so = {lo: [hồ sơ gửi PUT …/phien-ocr/{id}/ho-so], bam_cua: {sha256: file PDF}, bo_qua: [dòng nhật ký]} — phần đọc
      của day_len.day_ho_so (chi_ma: mã của các JSON đó), phần gửi máy thợ Rust làm.
  python -X utf8 -m trung_tam.tho_phu tom-tat --nhat-ky <file> --ra <file JSON>
      may_tho.tom_tat_nhat_ky của nhật ký (việc chạy script lỗi mà không ra gì: dong_loi cho khung kết quả).
  python -X utf8 -m trung_tam.tho_phu llm --ra <file JSON>
      tho.kiem_9router() — dự phòng khi bản Rust không chắc kiểm 9router như bản Python (URL không phải http://…)."""

import argparse
import json
import pickle
import sys
from pathlib import Path


def truoc(goc, ma_dia_ban, ma_phien, tam):
    from trung_tam import so_sach as SS
    from trung_tam import tho
    cfg, _, _ = SS.loi()
    dot = cfg.thu_muc_dot(ma_phien, dot_dir=cfg.duong_dan(Path(goc), ma_dia_ban)['DOT_DIR'])['DOT']
    with open(tam, 'wb') as f:
        pickle.dump({'dot': str(dot), 'bang': tho.doc_cac_bang(dot)}, f)
    return {'dot': str(dot)}


def ho_so_de_gui(dot, chi_ma):
    """Phần đọc của day_len.day_ho_so (bo_qua_tep=False): hồ sơ có mã trong chi_ma → (lô gửi, {sha256: file}, dòng bỏ qua)."""
    from trung_tam import day_len
    from trung_tam import ho_so as HS
    from trung_tam import ra_soat as RS
    _, review = RS.loi()
    _, images = HS._loi_anh()
    ds, loi_doc = HS.doc_thu_muc_ho_so(dot)
    lo, bam_cua = [], {}
    for ma_hs, ket_qua, cac_pdf in ds:
        if ma_hs not in chi_ma:
            continue
        tep = []
        for f in cac_pdf:
            sha256, _ = day_len.bam_file(f)
            bam_cua[sha256] = str(f)
            tep.append({'ten': f.name, 'sha256': sha256, 'so_trang': images.so_trang(f)})
        lo.append({'ma': ma_hs, 'ket_qua': review.sach_sau(ket_qua), 'tep': tep})
    return {'lo': lo, 'bam_cua': bam_cua, 'bo_qua': [f'  bỏ qua — {cau}' for cau in loi_doc]}


def sau(tam, doi_json, ghi_de):
    from trung_tam import tho
    # --tam do chính lệnh `truoc` ghi trong thư mục tạm của việc (ngoài goc/ — nơi giải gói của máy chủ), cùng một lượt máy thợ: pickle
    # giữ đúng kiểu ô (ngày, tập ô vàng) để so như bản Python, không đọc file từ nơi khác
    with open(tam, 'rb') as f:
        cu = pickle.load(f)
    dot = Path(cu['dot'])
    ho_so = None
    if doi_json:
        chi_ma = {str(json.loads((dot / k).read_text(encoding='utf-8')).get('ma_ho_so') or '').strip() for k in doi_json}
        ho_so = ho_so_de_gui(dot, chi_ma)
    thay = bool(ghi_de) and bool(cu['bang'])
    return {'bang': tho.doi_bang(cu['bang'], tho.doc_cac_bang(dot), thay), 'thay_bang': thay, 'ho_so': ho_so}


def tom_tat(nhat_ky):
    from trung_tam import may_tho as MT
    return MT.tom_tat_nhat_ky(Path(nhat_ky).read_text(encoding='utf-8'))


def llm():
    from trung_tam import tho
    return tho.kiem_9router()


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam.tho_phu', description='Phần Python của máy thợ bản Rust (banin-tho)')
    p.add_argument('lenh', choices=('truoc', 'sau', 'tom-tat', 'llm'))
    p.add_argument('--ra', required=True)
    p.add_argument('--goc')
    p.add_argument('--ma-dia-ban')
    p.add_argument('--ma-phien')
    p.add_argument('--tam')
    p.add_argument('--doi-json')
    p.add_argument('--ghi-de', action='store_true')
    p.add_argument('--nhat-ky')
    a = p.parse_args(argv)
    if a.lenh == 'truoc':
        kq = truoc(a.goc, a.ma_dia_ban, a.ma_phien, a.tam)
    elif a.lenh == 'sau':
        kq = sau(a.tam, json.loads(Path(a.doi_json).read_text(encoding='utf-8')), a.ghi_de)
    elif a.lenh == 'tom-tat':
        kq = tom_tat(a.nhat_ky)
    else:
        kq = llm()
    Path(a.ra).write_text(json.dumps(kq, ensure_ascii=False), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
