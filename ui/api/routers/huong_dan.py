"""Trang Hỏi đáp (mã trang / url `huong_dan` giữ nguyên — 07 D.90). Phần Hỏi đáp của 07-tien-do-bao-cao-hoi-dap-quan-tri.md + "Bổ sung
sau soát". Trang Streamlit tương ứng: ui/views/6_huong_dan.py. Nội dung và thuật toán tìm ở ui/core/huong_dan.py (dùng lại nguyên).

- Miễn cả cổng kho lẫn cổng địa bàn (07 D.55): mở được khi chế độ kho chưa đăng nhập và khi chưa chọn địa bàn; không gọi kho.
- Bản phát hành (BAN_PHAT_HANH): máy chủ KHÔNG trả 4 câu CAU_QUAN_TRI và đoạn "Máy quản trị — trang Quản trị kho" của mục 3b (07 D.56)
  — lọc ở máy chủ, không gửi về trình duyệt.
- Tìm ở máy chủ bằng đúng tim_hoi_dap (không dấu, casefold, mọi từ là chuỗi con của Markdown thô câu hỏi + trả lời — 07 B.29, D.84).
- Hướng dẫn chi tiết trả sẵn từng mục theo khóa MUC (không cắt chuỗi ở trình duyệt); mục 3 chèn địa bàn đang chọn, chưa chọn →
  bac_ninh/viet_yen (07 D.89, A.12) — SPA tải lại khi ngữ cảnh đổi.
"""

from core import huong_dan
from fastapi import APIRouter, Depends, Query

import config

from api.ngu_canh import NC, nc_doc

router = APIRouter(prefix='/api/hoi-dap', tags=['hoi-dap'])
DIA_BAN_VI_DU = 'bac_ninh/viet_yen'
_nc = nc_doc(can_dia_ban=False, can_kho=False)


def _quan_tri():
    return not config.BAN_PHAT_HANH


@router.get('/cau-hoi')
def cau_hoi(tim: str = Query('', max_length=200), nc: NC = Depends(_nc)):
    """Câu hỏi thường gặp theo nhóm (thứ tự NHOM_HOI_DAP, nhóm rỗng ẩn) — Markdown thô; `tim` lọc như ô Tìm câu hỏi."""
    tim = tim.strip()
    muc = huong_dan.tim_hoi_dap(tim, _quan_tri())
    return {'tim': tim, 'mo_dau': huong_dan.HOI_DAP_MO_DAU, 'so_cau': len(muc),
            'nhom': [{'ten': n, 'cau': [{'cau_hoi': q, 'tra_loi': a} for _, q, a in ds]} for n, ds in huong_dan.hoi_dap_theo_nhom(muc)]}


def chia_muc(md):
    """Markdown của noi_dung(hoi_dap=False) → [{khoa, tieu_de, markdown}] theo MUC (mỗi mục bắt đầu bằng đúng một '## <tiêu đề>')."""
    phan = {}
    for p in ('\n' + md.strip()).split('\n## ')[1:]:
        tieu_de = p.split('\n', 1)[0].strip()
        phan[tieu_de] = '## ' + p.rstrip()
    return [{'khoa': k, 'tieu_de': t, 'markdown': phan[t]} for k, t in huong_dan.MUC if k != 'hoi_dap' and t in phan]


@router.get('/huong-dan')
def huong_dan_chi_tiet(nc: NC = Depends(_nc)):
    """Hướng dẫn chi tiết — nghiệp vụ Scan OCR và rà soát: chín mục (không có 9. Hỏi đáp, đã ở trên — 07 D.86)."""
    dia_ban = nc.dia_ban or DIA_BAN_VI_DU
    return {'dia_ban': dia_ban, 'muc': chia_muc(huong_dan.noi_dung(dia_ban, hoi_dap=False, quan_tri=_quan_tri()))}
