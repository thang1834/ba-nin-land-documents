"""Bộ quét nhãn cho file Vue (tests/quet_nhan_vue.py) — thay phần quét ui/**/*.py của test_tai_lieu_khop_ma cho trang mới."""

from pathlib import Path

import pytest
from quet_nhan_vue import nhan_tep, nhan_vue

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.ma_nguon          # đọc mã nguồn Vue (bản đóng gói không có)

MAU = """<script setup lang="ts">
const NHAN_CHAY = '▶ Cập nhật hôm nay'
const x = `Đang chạy ${nhan}`
</script>
<template>
  <UButton :label="NHAN_CHAY" />
  <UButton label="⬇ Tải file báo cáo" />
  <ConfirmPopover xac-nhan="Xác nhận dừng" canh-bao="Dừng giữa chừng" />
  <p>Chưa cập nhật   lần nào</p>
  <UButton title="↻ Tính lại">{{ bien }}</UButton>
</template>"""


def test_quet_nhan_mot_tep_vue():
    n = nhan_tep(MAU, '.vue')
    assert {'▶ Cập nhật hôm nay', '⬇ Tải file báo cáo', 'Xác nhận dừng', 'Dừng giữa chừng', 'Chưa cập nhật lần nào',
            '↻ Tính lại'} <= n
    assert 'NHAN_CHAY' not in n and not any('${' in s for s in n)          # biểu thức, chuỗi mẫu có ${} không phải nhãn


def test_quet_nhan_trang_that():
    n = nhan_vue(ROOT)
    assert {'▶ Cập nhật hôm nay', '⏹ Dừng', 'Xác nhận dừng', '⬇ Tải file báo cáo', '💾 Lưu số nhập tay'} <= n
