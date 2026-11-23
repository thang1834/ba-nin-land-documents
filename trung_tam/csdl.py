"""Kết nối CSDL: một engine cho cả tiến trình, mỗi yêu cầu một phiên (Session) — xong không lỗi thì commit, lỗi thì rollback.

Tuyến lấy phiên bằng `phien: Session = PHIEN`; mọi thay đổi của một yêu cầu (bản ghi, nhật ký, sự kiện) nằm trong một giao dịch.
PHIEN dùng scope='function': commit chạy XONG trước khi gửi phản hồi — commit hỏng (vi phạm ràng buộc, mất kết nối) thì người gọi
nhận lỗi, không nhận 200 cho thứ chưa ghi. Test thay phiên bằng phiên gắn vào giao dịch ngoài để rollback sau mỗi test
(tests/may_chu_trung_tam/conftest.py)."""

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request


def tao_engine(url):
    # pool_pre_ping: máy chủ chạy lâu, PostgreSQL khởi động lại / mạng chập thì kết nối cũ trong pool bị bỏ thay vì lỗi yêu cầu đầu
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)


def tao_nha_may(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)


def phien_csdl(request: Request):
    """Dependency: phiên của yêu cầu, commit khi tuyến trả về bình thường."""
    phien = request.app.state.nha_may_phien()
    try:
        yield phien
        phien.commit()
    except BaseException:
        phien.rollback()
        raise
    finally:
        phien.close()


PHIEN = Depends(phien_csdl, scope='function')


def nha(phien):
    """Trả kết nối về bể giữa yêu cầu — trước khi chờ lâu (thân yêu cầu, long-poll). Phiên dùng tiếp được: câu sau mở giao dịch mới, ngữ
    cảnh lịch sử (lich_su) được đặt lại; bản ghi đã đọc tách khỏi phiên — cần sửa thì đọc lại. Gọi trong nhóm luồng: câu SQL sau đó phải
    xin kết nối từ bể, chạy trên vòng sự kiện thì bể cạn là đứng cả máy chủ."""
    phien.commit()
    phien.close()


def cau_hinh_alembic(ket_noi=None):
    """Config Alembic của trung_tam/alembic.ini; ket_noi: chạy migration trên kết nối sẵn có (test, lệnh quản trị) thay vì tự mở."""
    from pathlib import Path

    from alembic.config import Config
    cfg = Config(str(Path(__file__).resolve().parent / 'alembic.ini'))
    if ket_noi is not None:
        cfg.attributes['connection'] = ket_noi
    return cfg
