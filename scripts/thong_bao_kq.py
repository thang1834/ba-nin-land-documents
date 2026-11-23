"""
Thông báo kết quả đăng ký đất đai hàng loạt — Bước 5 --thong-bao (16/11/2026, người dùng: "Có, thêm vào Bước 5").

Mỗi hồ sơ đơn ĐKĐĐ chưa có GCN (dòng đơn — ocr/don_dkdd.la_dong_ddk) có dòng trong BIEU 01 của báo cáo vừa xuất được một THÔNG BÁO KẾT
QUẢ ĐĂNG KÝ ĐẤT ĐAI, dựng bằng đúng hàm của trang Nhập đơn (ui/core/don_dang_ky.tao_thong_bao — nội dung xác nhận, nơi nhận mặc định như
trang đó). Mọi thông báo gộp MỘT file Word để in (mỗi thông báo một trang mới): ThongBao_KetQua_<phần sau BaoCao_ThuThap_OCR_ của tên báo
cáo>.docx cạnh file báo cáo. Hồ sơ GCN (đã có giấy chứng nhận) không có thông báo.

Dữ liệu của từng hồ sơ:
  - đơn đã lưu ở trang Nhập đơn (sổ đơn data/<địa bàn>/nhap_don/<ngày>/<id>/don.json, cùng mã hồ sơ) → đúng các ô đã in trên đơn người
    dân ký (mẫu đơn, năm sinh, giấy tờ nộp kèm, diện tích chung, thời hạn, nguồn gốc…); ngày đăng ký trong nội dung xác nhận = ngày lưu đơn;
  - không có (đơn giấy quét) → các dòng của hồ sơ trong báo cáo (giá trị đã rà soát): H, năm của J, I, L; mỗi dòng một thửa T/U, X, AA,
    Z, AB + thời điểm / thời hạn máy đọc trên đơn; một dòng có ONT/ODT → mẫu đất ở, một dòng khác → nông nghiệp 1 thửa, nhiều dòng →
    nhiều thửa (bảng các thửa). 18/11/2026 (225 / 961 dòng đơn của báo cáo cả xã trống Z, gần hết trống thời hạn → thông báo in ô trống):
    Z trống → mã loại đất của thửa (V/W, không có thì T/U) trong danh sách phân loại Bước 1 của địa bàn (như trang Nhập đơn điền sẵn);
    thời hạn máy không đọc được → theo đúng công thức cột AD của mẫu báo cáo: ONT / ODT "Lâu dài", loại khác đến ngày HAN_NONG_NGHIEP.

Trình bày: mỗi thông báo vừa một trang A4 khi được (don_dang_ky.tao_thong_bao co chữ dần), bảng nhiều thửa thì hai trang; file Word gộp
mỗi thông báo một section bắt đầu ở trang lẻ (gop) — in hai mặt không thông báo nào nằm ở mặt sau tờ của người khác.

Số thông báo (<số>/TB-ĐKĐĐ) đánh tự động theo thứ tự hồ sơ trong BIEU 01, mỗi năm (năm của ngày thông báo) đếm riêng, tiếp sau số lớn
nhất đã cấp của năm đó; --tb-so-dau cho số bắt đầu (số nào đã cấp thì bỏ qua, không cấp trùng). Sổ số đã cấp:
data/<địa bàn>/thong_bao/so_thong_bao.json {'cap': [{'nam', 'so', 'ma', 'phien', 'ngay', 'tep', 'luc'}]} — ghi sau khi file Word đã lưu.
Hồ sơ đã có số (xuất lại) giữ số và ngày cũ. Máy chủ trung tâm dựng lại sổ này từ các báo cáo đã cất (trung_tam/bo_chay.py).

Bản Rust (`banin thong-bao`, rust/crates/banin/src/thong_bao.rs; docs/ke-hoach-rust.md GĐ3): BANIN_LENH_RUST có `thong-bao` và
BANIN_LENH_RUST_TEP trỏ nhị phân (scripts/lenh_rust.py) thì xuat() đưa các dòng qua file JSON cho lệnh đó làm trọn phần trên (cùng dòng in,
file Word, sổ số, tóm tắt); lệnh nhường (mã lenh_rust.MA_NHUONG — chưa in, chưa ghi gì) hay lỗi, hoặc dòng có kiểu không chắc trùng → làm
bằng Python như cũ. Mặc định tắt.
"""

import json
import logging
import os
import re
import subprocess
import sys
import tempfile
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path

import config
import lenh_rust
import loi_rust_tep
from ocr import don_dkdd, validate

FILE_SO = 'so_thong_bao.json'
HAN_NONG_NGHIEP = '15/10/2063'           # = cột AD (Thời hạn sử dụng) của mẫu BaoCao_ThuThap_OCR: loại đất khác ONT / ODT "Đến hết 15/10/2063"
TIEN_TO_BAO_CAO = 'BaoCao_ThuThap_OCR_'
TIEN_TO = 'ThongBao_KetQua_'


def duong_dan(dd=None):
    """Sổ số thông báo đã cấp của địa bàn (dd: config.duong_dan / can_dia_ban; None = địa bàn đang chọn)."""
    return Path((dd or config.can_dia_ban())['DIA_BAN_DIR']) / 'thong_bao' / FILE_SO


def _core():
    """ui/core/don_dang_ky (dựng thông báo) + so_don (sổ đơn đã lưu) — như bao_cao_ngay._tien_do."""
    ui = str(Path(config.PROJECT_ROOT) / 'ui')
    if ui not in sys.path:
        sys.path.insert(0, ui)
    from core import don_dang_ky, so_don
    return don_dang_ky, so_don


def doc_so(p):
    """Sổ số đã cấp → [mục]; chưa có → []; hỏng → ValueError (câu cho người dùng): không đoán số khi không đọc được sổ."""
    p = Path(p)
    if not p.exists():
        return []
    try:
        cap = json.loads(p.read_text(encoding='utf-8')).get('cap')
        if not isinstance(cap, list):
            raise ValueError('thiếu danh sách "cap"')
        return [c for c in cap if isinstance(c, dict) and isinstance(c.get('so'), int) and isinstance(c.get('nam'), int)]
    except (OSError, ValueError, AttributeError) as e:
        raise ValueError(f'Không đọc được sổ số thông báo {p.name} ({type(e).__name__}: {e}) — sửa hoặc đổi tên file đó '
                         '(đổi tên thì số đếm lại từ 1, xem số đã cấp trong file cũ để nhập ô Số bắt đầu)') from None


def cap_so(so_ds, cac_ma, ngay, so_dau=None):
    """Số cho các hồ sơ cac_ma (theo thứ tự) → ({mã: mục sổ}, [mục mới cấp], [số bỏ qua vì đã cấp]). Hồ sơ đã có trong sổ → mục cũ
    (giữ số + ngày). Mới: năm = năm của ngay; bắt đầu so_dau hoặc số lớn nhất đã cấp của năm + 1; số đã cấp của năm thì bỏ qua."""
    da = {}
    for c in so_ds:
        da[config.khoa_ma_ho_so(c.get('ma') or '')] = c                          # mục sau cùng của một mã thắng
    dung = {c['so'] for c in so_ds if c['nam'] == ngay.year}
    tiep = so_dau if so_dau else max(dung, default=0) + 1
    out, moi, bo_qua = {}, [], []
    for ma in cac_ma:
        cu = da.get(config.khoa_ma_ho_so(ma))
        if cu is not None:
            out[ma] = cu
            continue
        while tiep in dung:
            bo_qua.append(tiep)
            tiep += 1
        out[ma] = {'nam': ngay.year, 'so': tiep, 'ma': ma, 'ngay': ngay.isoformat()}
        moi.append(out[ma])
        dung.add(tiep)
        tiep += 1
    return out, moi, bo_qua


def don_da_luu(goc):
    """Sổ đơn đã lưu của trang Nhập đơn (data/<địa bàn>/nhap_don/) → {khóa mã hồ sơ: bản ghi don.json còn hiệu lực, mới nhất}."""
    _, SD = _core()
    out = {}
    for f in sorted(Path(goc).glob(f'*/*/{SD.TEP}')) if goc else []:
        try:
            r = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if not isinstance(r, dict) or r.get('trang_thai') != SD.DA_LUU or not r.get('ma'):
            continue
        k = config.khoa_ma_ho_so(r['ma'])
        if k not in out or str(r.get('cap_nhat_luc') or r.get('tao_luc') or '') >= str(out[k].get('cap_nhat_luc') or out[k].get('tao_luc') or ''):
            out[k] = r
    return out


def du_lieu_don(r, mau_hop_le):
    """Bản ghi sổ đơn → (mẫu, dict ô đơn như tao_thong_bao nhận, chữ ngày đăng ký dd/mm/yyyy) hoặc None (mẫu lạ / thiếu dữ liệu)."""
    d = r.get('du_lieu')
    if r.get('mau') not in mau_hop_le or not isinstance(d, dict):
        return None
    d = dict(d)
    nd = d.pop('thoi_diem_ngay', '')
    if nd:                                    # ô Sử dụng từ thời điểm kiểu ngày (như nhap_don.chuan_bi)
        try:
            d['thoi_diem'] = date.fromisoformat(str(nd))
        except ValueError:
            pass
    try:
        ngay_dk = date.fromisoformat(str(r.get('tao_luc') or '')[:10]).strftime('%d/%m/%Y')
    except ValueError:
        ngay_dk = ''
    return r['mau'], d, ngay_dk


def _chu(v):
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return v.strftime('%d/%m/%Y') if isinstance(v, date) else str(v)


def loai_dat_buoc_1():
    """Danh sách phân loại Bước 1 của địa bàn (phiên mới nhất mỗi TDP, gộp như trang Bản đồ) → hàm (tờ, thửa) → mã loại đất ('' khi
    không có); không đọc được → hàm luôn trả ''. (Máy chủ trung tâm không có file Bước 1 → '')."""
    try:
        _core()
        from core import ban_do as BD, paths
        gd1 = BD.nap_gd1_theo_tdp([(tdp, BD.duong_dan_gd1(ds[0])) for tdp, ds in paths.list_tdp(ca_chua_gan=True).items()])
    except Exception:  # noqa: BLE001 — thiếu / hỏng file Bước 1 chỉ làm mất phần điền thêm, không làm hỏng thông báo
        return lambda to, thua: ''

    def tra(to, thua):
        to, thua = _chu(to).strip(), _chu(thua).strip()
        return str((gd1.get(BD.ma_to_thua(to, thua)) or {}).get('Mã loại đất') or '') if to and thua else ''
    return tra


def thoi_han_mac_dinh(loai_dat):
    """Thời hạn khi đơn không ghi (máy không đọc được): như cột AD của mẫu báo cáo — có ONT / ODT → "Lâu dài", loại khác → HAN_NONG_NGHIEP,
    không có loại đất → ''."""
    ma = [m.strip().upper() for m in str(loai_dat or '').split('+') if m.strip()]
    return '' if not ma else 'Lâu dài' if any(m in validate.DAT_O for m in ma) else HAN_NONG_NGHIEP


def bu_o_trong(t, tra_loai, to_thua_bd=(None, None)):
    """Một thửa của thông báo (dict 'to', 'thua', 'loai_dat', 'thoi_han' — dòng bảng thửa hay đơn một thửa): loại đất trống → mã của thửa
    trong danh sách Bước 1 (tờ / thửa bản đồ địa chính `to_thua_bd` trước, rồi tờ / thửa của đơn); thời hạn trống → thoi_han_mac_dinh. Sửa tại
    chỗ → 1 khi đã lấy loại đất từ Bước 1, không thì 0."""
    bu = 0
    if not _chu(t.get('loai_dat')).strip() and tra_loai and _chu(t.get('thua')).strip():
        t['loai_dat'] = tra_loai(*to_thua_bd) or tra_loai(t.get('to'), t.get('thua'))
        bu = int(bool(t['loai_dat']))
    if not _chu(t.get('thoi_han')).strip() and _chu(t.get('thua')).strip():
        t['thoi_han'] = thoi_han_mac_dinh(t.get('loai_dat'))
    return bu


def du_lieu_dong(dong, tra_loai=None):
    """Các dòng của MỘT hồ sơ đơn trong báo cáo (giá trị đã rà soát) → (mẫu, dict ô đơn, số thửa lấy loại đất từ Bước 1) — đơn giấy
    không có trong sổ đơn. tra_loai: loai_dat_buoc_1 (None: không điền thêm)."""
    r0 = dong[0]
    j = r0.get('J')
    nam = str(j.year) if isinstance(j, date) else (_chu(j) if re.fullmatch(r'\d{4}', _chu(j)) else '')
    i = _chu(r0.get('I'))
    d = {'ho_ten': _chu(r0.get('H')), 'nam_sinh': nam, 'cccd': '' if i == validate.I_CHET else i, 'dia_chi': _chu(r0.get('L')),
         'giay_to': ['CCCD'] if any(r.get('_file_gt') for r in dong) else []}
    thua, bu = [], 0
    for r in dong:
        t = {'thua': _chu(r.get('U')), 'to': _chu(r.get('T')), 'dia_chi': _chu(r.get('X')), 'dien_tich': _chu(r.get('AA')).replace('.', ','),
             'loai_dat': _chu(r.get('Z')).strip(), 'thoi_han': _chu(r.get('_thoi_han')).strip(), 'nguon_goc': _chu(r.get('AB'))}
        bu += bu_o_trong(t, tra_loai, (r.get('V'), r.get('W')))
        thua.append(t)
    if len(dong) > 1:
        d['cac_thua'] = thua
        return 'nnN', d, bu
    t = thua[0]
    d.update({'thua': t['thua'], 'to': t['to'], 'dia_chi_thua': t['dia_chi'], 'dien_tich': t['dien_tich'], 'loai_dat': t['loai_dat'],
              'thoi_diem': _chu(r0.get('_thoi_diem')), 'thoi_han': t['thoi_han'], 'nguon_goc': t['nguon_goc']})
    dat_o = any(m.strip().upper() in validate.DAT_O for m in t['loai_dat'].split('+'))
    return ('dat_o' if dat_o else 'nn1'), d, bu


@loi_rust_tep.chon_gop()
def gop(docs):
    """Nhiều Document (cùng khổ / lề — tao_thong_bao) → một Document, mỗi thông báo một section bắt đầu ở TRANG LẺ (18/11/2026, người dùng
    in hai mặt): thông báo hai trang nằm trọn một tờ, thông báo sau luôn ở mặt trước tờ mới — Word / LibreOffice tự chèn trang trắng khi
    in, không thông báo nào in vào mặt sau tờ của người khác."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt
    dau = docs[0]
    sect = dau.element.body.find(qn('w:sectPr'))
    loai = sect.find(qn('w:type'))
    if loai is None:
        loai = OxmlElement('w:type')
        sect.insert(0, loai)
    loai.set(qn('w:val'), 'oddPage')
    for d in docs[1:]:
        p = dau.add_paragraph()                                 # đoạn mang sectPr khép section của thông báo trước
        pf = p.paragraph_format
        pf.space_before = pf.space_after = Pt(0)
        pf.line_spacing = Pt(1)
        pf.keep_with_next = False
        sect.addprevious(p._p)
        p._p.get_or_add_pPr().append(deepcopy(sect))
        for el in list(d.element.body):
            if el.tag != qn('w:sectPr'):
                sect.addprevious(deepcopy(el))
    return dau


def ten_file(bao_cao):
    """Tên file thông báo theo tên báo cáo: BaoCao_ThuThap_OCR_<x>.xlsx → ThongBao_KetQua_<x>.docx."""
    return TIEN_TO + Path(bao_cao).stem.removeprefix(TIEN_TO_BAO_CAO) + '.docx'


def _ma_json(v):
    """Giá trị một dòng → JSON cho `banin thong-bao` (ngày: {'$ngay': 'YYYY-MM-DD'}); kiểu khác (datetime, tuple, số numpy…) → TypeError:
    làm bằng Python."""
    t = type(v)
    if v is None or t in (str, bool, int, float):
        return v
    if t is date:
        return {'$ngay': v.isoformat()}
    if t is list:
        return [_ma_json(x) for x in v]
    if t is dict and all(type(k) is str for k in v) and '$ngay' not in v:
        return {k: _ma_json(x) for k, x in v.items()}
    raise TypeError(t.__name__)


def _xuat_rust(rows, bao_cao, ngay, so_dau, dd):
    """xuat() bằng `banin thong-bao` khi bật → (Path | None, tóm tắt); None = làm bằng Python (chưa bật, dd riêng, chưa chọn địa bàn, dòng
    kiểu lạ, lệnh nhường hay lỗi — các trường hợp này lệnh chưa in, chưa ghi gì)."""
    tep = lenh_rust.nhi_phan('thong-bao')
    if not tep or dd is not None or not config.DIA_BAN:
        return None
    try:                                # chữ không mã hóa UTF-8 được (nửa cặp surrogate) cũng làm bằng Python
        noi_dung = json.dumps([_ma_json(r) for r in rows], ensure_ascii=False, allow_nan=False).encode('utf-8')
    except (TypeError, ValueError):
        return None
    # BANIN_GOC = gốc mẫu Word (config.MAU_ROOT, thường là PROJECT_ROOT): lệnh đọc mẫu đất ở từ <gốc>/data/templates như WORD_DAT_O
    env = {**os.environ, config.DATA_ROOT_ENV: str(config.DATA_ROOT), 'BANIN_GOC': str(config.MAU_ROOT)}
    try:
        with tempfile.TemporaryDirectory(prefix='banin_tb_') as tam:
            f_dong, f_tom = Path(tam) / 'dong.json', Path(tam) / 'tom_tat.json'
            f_dong.write_bytes(noi_dung)
            lenh = [tep, 'thong-bao', '--dong', str(f_dong), '--bao-cao', str(bao_cao), '--dia-ban', config.DIA_BAN, '--tom-tat', str(f_tom)]
            lenh += ['--tb-ngay', ngay.isoformat()] if ngay else []
            lenh += ['--tb-so-dau', str(so_dau)] if so_dau is not None else []
            r = subprocess.run(lenh, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
            kq = json.loads(f_tom.read_text(encoding='utf-8')) if r.returncode == 0 else None
    except (OSError, ValueError):
        r, kq = None, None
    if r is None or r.returncode == lenh_rust.MA_NHUONG:
        return None
    if kq is None:
        cuoi = (r.stderr.strip().splitlines() or [''])[-1][:200]
        logging.getLogger('lenh_rust').warning('banin thong-bao thoát mã %d (%s) — chạy bản Python', r.returncode, cuoi)
        return None
    sys.stdout.write(r.stdout)
    return (Path(bao_cao).parent / ten_file(bao_cao) if kq['co_tep'] else None), kq['tom_tat']


def xuat(rows, bao_cao, ngay=None, so_dau=None, dd=None):
    """Bước 5 [7]: thông báo kết quả cho hồ sơ đơn ĐKĐĐ có dòng trong `rows` (dòng BIEU 01, thứ tự STT) → file cạnh `bao_cao`; lỗi chỉ
    cảnh báo — báo cáo đã ghi. → (Path | None, tóm tắt cho _kiem.json). Bật bản Rust (BANIN_LENH_RUST=thong-bao) thì lệnh đó làm."""
    rust = _xuat_rust(rows, bao_cao, ngay, so_dau, dd)
    if rust is not None:
        return rust
    print('\n[7] Thông báo kết quả đăng ký đất đai (hồ sơ đơn ĐKĐĐ chưa có GCN)...')
    ngay = ngay or date.today()
    theo_ma = {}
    for r in rows:
        if don_dkdd.la_dong_ddk(r):
            theo_ma.setdefault(r['_ma_ho_so'], []).append(r)
    if not theo_ma:
        print('   - báo cáo không có hồ sơ đơn ĐKĐĐ — không có thông báo (hồ sơ đã có GCN không cần thông báo kết quả đăng ký)')
        return None, {'ho_so': 0}
    dd = dd or config.can_dia_ban()
    so_path = duong_dan(dd)
    try:
        so_ds = doc_so(so_path)
    except ValueError as e:
        print(f'   ⚠ {e}; báo cáo vẫn đã ghi')
        return None, {'loi': str(e)}
    DD, _ = _core()
    da_luu = don_da_luu(dd.get('NHAP_DON_DIR'))
    so, moi, bo_qua = cap_so(so_ds, list(theo_ma), ngay, so_dau)
    tra_loai = loai_dat_buoc_1()
    docs, tu_don, loi, ok, bu_loai, con_trong = [], 0, [], set(), 0, []
    for ma, dong in theo_ma.items():
        s = so[ma]
        r = da_luu.get(config.khoa_ma_ho_so(ma))
        x = du_lieu_don(r, DD.MAU) if r else None
        if x:
            mau, d, ngay_dk = x
            d = {**d, 'cac_thua': [dict(t) for t in d['cac_thua']]} if d.get('cac_thua') else d
            bu_loai += sum(bu_o_trong(t, tra_loai) for t in (d.get('cac_thua') if mau == 'nnN' else [d]) or [])
        else:
            (mau, d, bu), ngay_dk = du_lieu_dong(dong, tra_loai), ''
            bu_loai += bu
        if any(_chu(t.get('thua')).strip() and not _chu(t.get('loai_dat')).strip() for t in (d.get('cac_thua') if mau == 'nnN' else [d]) or []):
            con_trong.append(f'{ma} (số {s["so"]})')
        try:
            ngay_tb = date.fromisoformat(s['ngay'])
        except (TypeError, ValueError):
            ngay_tb = ngay
        try:
            docs.append(DD.tao_thong_bao(mau, d, {'so': str(s['so']), 'ngay': ngay_tb, 'ngay_dk': ngay_dk}))
            ok.add(ma)
            tu_don += bool(x)
        except Exception as e:  # noqa: BLE001 — một hồ sơ hỏng không làm mất thông báo của hồ sơ khác
            loi.append(f'{ma}: {type(e).__name__}: {e}')
    if not docs:
        print('   ⚠ Không dựng được thông báo nào:')
        _chi_tiet(loi)
        return None, {'ho_so': len(theo_ma), 'loi': loi}
    out = Path(bao_cao).parent / ten_file(bao_cao)
    try:
        gop(docs).save(out)
    except OSError as e:
        print(f'   ⚠ Không ghi được {out.name} ({type(e).__name__}: {e}) — file đang mở trong Word? Số chưa cấp; báo cáo vẫn đã ghi')
        return None, {'ho_so': len(theo_ma), 'loi': f'{type(e).__name__}: {e}'}
    luc = datetime.now().isoformat(timespec='seconds')
    phien = {ma: str(dong[0].get('_phien') or '') for ma, dong in theo_ma.items()}
    cap = [{**c, 'phien': phien.get(c['ma'], ''), 'tep': out.name, 'luc': luc} for c in moi if c['ma'] in ok]
    if cap:
        try:
            config.ghi_json(so_path, {'cap': so_ds + cap})
        except OSError as e:
            print(f'   ⚠ Không ghi được sổ số {so_path.name} ({type(e).__name__}: {e}) — lần xuất sau có thể cấp lại các số này')
    dung_lai = [so[m] for m in theo_ma if m in ok and so[m] not in moi]
    cac_so = sorted(c['so'] for c in cap)
    print(f'   ✓ {len(docs)} thông báo → {out.name}'
          + (f'; cấp mới số {_khoang(cac_so)}/{DD.SO_TB} ngày {ngay.strftime("%d/%m/%Y")}' if cap else '')
          + (f'; {len(dung_lai)} hồ sơ đã có số từ lần xuất trước — giữ số và ngày cũ' if dung_lai else ''))
    print(f'   - {tu_don} hồ sơ lấy thông tin từ đơn đã lưu ở trang Nhập đơn, {len(docs) - tu_don} hồ sơ theo bảng rà soát (đơn giấy)')
    if bu_loai:
        print(f'   - {bu_loai} thửa trống loại đất (Z / ô Mục đích của đơn) → lấy mục đích theo danh sách phân loại Bước 1')
    if con_trong:
        print(f'   ⚠ {len(con_trong)} thông báo còn thửa trống mục đích sử dụng (không có loại đất, không có trong danh sách Bước 1) — điền '
              'Z trong bảng rà soát (đơn đã lưu: ô Mục đích ở trang Nhập đơn) rồi xuất lại:')
        _chi_tiet(con_trong[:30] + ([f'… và {len(con_trong) - 30} thông báo khác'] if len(con_trong) > 30 else []))
    if bo_qua:
        print(f'   - bỏ qua số đã cấp trước: {_khoang(bo_qua)}')
    if loi:
        print(f'   ⚠ {len(loi)} hồ sơ không dựng được thông báo (không cấp số):')
        _chi_tiet(loi)
    # giu_so (18/11/2026): số đã cấp ở lần xuất trước mà báo cáo này dùng lại — máy chủ dựng sổ số từ cap + giu_so của các báo cáo đã cất,
    # nên báo cáo cũ (nơi ghi cap) bị xóa hay không đẩy lên thì máy chủ vẫn biết các số này, không cấp trùng
    giu = [{k: c[k] for k in ('nam', 'so', 'ma', 'ngay', 'phien') if k in c} for c in dung_lai]
    return out, {'tep': out.name, 'ho_so': len(docs), 'ngay': ngay.isoformat(), 'cap': cap, 'dung_lai': len(dung_lai), 'giu_so': giu,
                 'tu_don_da_luu': tu_don, 'loai_dat_buoc_1': bu_loai, 'con_trong_muc_dich': len(con_trong), 'loi': loi}


def _khoang(so):
    """[1, 2, 3, 7] → '1–3, 7'."""
    so, out = sorted(so), []
    for s in so:
        if out and s == out[-1][1] + 1:
            out[-1][1] = s
        else:
            out.append([s, s])
    return ', '.join(str(a) if a == b else f'{a}–{b}' for a, b in out)


def _chi_tiet(dong):
    for d in dong:
        print(f'      ↳ {d}')
