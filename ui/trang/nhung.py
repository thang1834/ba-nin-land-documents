"""Nhúng HTML tự chứa (khung log của trang Chạy bước, khung ảnh của trang Rà soát OCR) vào trang trong một iframe.
Streamlit mới có st.iframe và báo khấu hao st.components.v1.html trên console mỗi lượt ("will be removed after 2026-06-01");
bản cũ chưa có st.iframe → lùi về components.html. Cùng một chuỗi HTML, cùng chiều cao, không thanh cuộn ngoài (HTML tự cuộn)."""

import streamlit as st


def html(noi_dung, height):
    """Vẽ `noi_dung` (chuỗi HTML đầy đủ) cao `height` px."""
    if hasattr(st, 'iframe'):
        st.iframe(noi_dung, height=height)
    else:
        import streamlit.components.v1 as components
        components.html(noi_dung, height=height, scrolling=False)
