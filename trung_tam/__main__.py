"""python -m trung_tam [--dia-chi 127.0.0.1] [--cong 8600] — chạy máy chủ trung tâm bằng uvicorn.

Trên máy chủ thật đặt sau Caddy (HTTPS) và nghe 127.0.0.1; trước khi chạy bản mới: `alembic -c trung_tam/alembic.ini upgrade head`."""

import argparse
import logging

import uvicorn

from trung_tam.ung_dung import tao_ung_dung


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam', description='Máy chủ trung tâm Bá Nin (API + PostgreSQL)')
    p.add_argument('--dia-chi', default='127.0.0.1', help='địa chỉ nghe (mặc định 127.0.0.1 — ra mạng qua Caddy)')
    p.add_argument('--cong', type=int, default=8600, help='cổng (mặc định 8600)')
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    uvicorn.run(tao_ung_dung(), host=a.dia_chi, port=a.cong, workers=1, log_level='info')


if __name__ == '__main__':
    main()
