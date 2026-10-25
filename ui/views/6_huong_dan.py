"""Trang Hướng dẫn: nghiệp vụ Scan OCR và rà soát cho người vận hành / người kiểm (nội dung ở ui/core/huong_dan.py)."""

import streamlit as st

from core import huong_dan, paths

dia_ban = paths.config.DIA_BAN or 'bac_ninh/viet_yen'
md = huong_dan.noi_dung(dia_ban)

c1, c2 = st.columns([5, 1], vertical_alignment='center')
chon = c1.segmented_control('Mục', [t for _, t in huong_dan.MUC], default=None, key='hd_muc',
                            help='Chọn một mục để xem riêng; bỏ chọn để xem toàn bộ')
c2.download_button('Tải .md', md, file_name='Huong_dan_Scan_OCR_ra_soat.md', mime='text/markdown', width='stretch')

if chon:
    # cắt đúng mục được chọn (mỗi mục bắt đầu bằng "## <tiêu đề>")
    parts = md.split('\n## ')
    for part in parts:
        if part.startswith(chon):
            st.markdown('## ' + part)
            break
else:
    st.markdown(md)
