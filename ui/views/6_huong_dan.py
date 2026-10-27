"""Trang Hỏi đáp (tên file và url `huong_dan` giữ nguyên — các trang khác liên kết tới): ô tìm câu hỏi, câu hỏi thường gặp gộp theo nhóm
(mỗi câu một expander), bên dưới là Hướng dẫn chi tiết nghiệp vụ Scan OCR và rà soát thu gọn (chọn mục, tải .md).
Nội dung ở ui/core/huong_dan.py (HOI_DAP, tim_hoi_dap, noi_dung)."""

import streamlit as st

from core import huong_dan, paths

dia_ban = paths.config.DIA_BAN or 'bac_ninh/viet_yen'

tim = st.text_input('Tìm câu hỏi', key='hd_tim', placeholder='Gõ vài chữ của câu hỏi hoặc câu trả lời, không cần dấu — ví dụ: ep chay lai, khoa, ban do',
                    help='Lọc theo chữ trong câu hỏi và câu trả lời; không phân biệt hoa thường, có dấu hay không').strip()
muc = huong_dan.tim_hoi_dap(tim)
if tim:
    st.caption(f'{len(muc)} câu khớp "{tim}"' if muc else f'Không có câu nào khớp "{tim}" — thử ít chữ hơn.')
else:
    st.caption(huong_dan.HOI_DAP_MO_DAU)
for nhom, ds in huong_dan.hoi_dap_theo_nhom(muc):
    st.subheader(nhom)
    for _, cau_hoi, tra_loi in ds:
        with st.expander(cau_hoi, expanded=bool(tim)):      # đang tìm thì mở sẵn câu khớp
            st.markdown(tra_loi)

st.divider()
with st.expander('📖 Hướng dẫn chi tiết — nghiệp vụ Scan OCR và rà soát', expanded=False):
    c1, c2 = st.columns([5, 1], vertical_alignment='center')
    chon = c1.segmented_control('Mục', [t for k, t in huong_dan.MUC if k != 'hoi_dap'], default=None, key='hd_muc',
                                help='Chọn một mục để xem riêng; bỏ chọn để xem toàn bộ')
    c2.download_button('Tải .md', huong_dan.noi_dung(dia_ban), file_name='Huong_dan_Scan_OCR_ra_soat.md', mime='text/markdown',
                       width='stretch', help='Cả hướng dẫn chi tiết lẫn Hỏi đáp')
    md = huong_dan.noi_dung(dia_ban, hoi_dap=False)          # Hỏi đáp đã vẽ ở trên
    if chon:
        # cắt đúng mục được chọn (mỗi mục bắt đầu bằng "## <tiêu đề>")
        for part in md.split('\n## '):
            if part.startswith(chon):
                st.markdown('## ' + part)
                break
    else:
        st.markdown(md)
