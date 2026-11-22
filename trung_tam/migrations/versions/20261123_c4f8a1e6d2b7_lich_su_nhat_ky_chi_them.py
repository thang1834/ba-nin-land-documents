"""Nhật ký chỉ thêm + lịch sử từng ô (23/11/2026 — người dùng: "Lên Plan thực hiện phần auditlog luôn. Cả lịch sử chỉnh sửa trong phần rà
soát ocr nữa"):
- bảng `lich_su`: mỗi lần một dòng của ra_soat_dong / theo_doi_thua / quy_chu_sua / don_dkdd được thêm, sửa, xóa là một dòng — trigger của
  PostgreSQL ghi, nên mọi đường sửa (tuyến API, máy thợ, lệnh trên máy chủ, psql, bản Rust) đều có. `truoc` / `sau` phẳng theo ô; lần sửa
  chỉ giữ ô đổi;
- `nhat_ky`: thêm email, nguon, luot, ma (trigger tự điền khi thêm); bỏ khóa ngoại (xóa người / thiết bị / địa bàn không làm mất tên
  trong nhật ký);
- hai bảng chỉ thêm: UPDATE / DELETE / TRUNCATE bị chặn ngay trong CSDL (trừ CSDL thử, xem lich_su_dang_don);
- nối lịch sử cũ: các dòng nhat_ky của rà soát, sổ theo dõi, quy chủ chép sang lich_su.
Ngữ cảnh (ai, máy nào, nguồn, lượt) lấy từ các biến phiên banin.* mà ứng dụng đặt đầu giao dịch (trung_tam/lich_su.py).

Revision ID: c4f8a1e6d2b7
Revises: b6e2d9a4c7f1
Create Date: 2026-11-23 08:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'c4f8a1e6d2b7'
down_revision: Union[str, Sequence[str], None] = 'b6e2d9a4c7f1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# bảng: (cột đơn, cột JSONB trải ra từng ô, tiền tố của ô JSONB)
BANG = {
    'ra_soat_dong': ('phien_ocr_id,bang,ma_dong,ma_ho_so,trang_thai,ghi_chu', 'gia_tri,may', ''),
    'theo_doi_thua': ('tab,ma_to_thua', 'gia_tri', ''),
    'quy_chu_sua': ('ma_to_thua', 'gia_tri', ''),
    'don_dkdd': ('ma,thon,ho_ten,mau,so_thua,ngay_luu,ky_bu_luc,trang_thai,nguon,tep_don_id,tep_cccd_id,tep_chu_ky_id,tep_truoc_id,tep_sau_id', 'form', 'form.'),
}

HAM = [
    # biến phiên → chữ, trống coi như không có
    """CREATE FUNCTION lich_su_bien(ten text) RETURNS text LANGUAGE sql STABLE AS
       $$ SELECT nullif(current_setting('banin.' || ten, true), '') $$""",
    # chỉ CSDL thử (tên có khúc "thu") mới dọn được, và phải bật tường minh trong giao dịch
    """CREATE FUNCTION lich_su_dang_don() RETURNS boolean LANGUAGE sql STABLE AS
       $$ SELECT coalesce(lich_su_bien('don_nhat_ky') = 'on', false) AND 'thu' = ANY(string_to_array(current_database()::text, '_')) $$""",
    """CREATE FUNCTION nhat_ky_chi_them() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN
         IF lich_su_dang_don() THEN
           RETURN OLD;
         END IF;
         RAISE EXCEPTION 'Bảng % chỉ thêm — không sửa, không xóa.', TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege';
       END $$""",
    """CREATE FUNCTION nhat_ky_dien() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN
         NEW.email := coalesce(NEW.email, (SELECT email FROM nguoi_dung WHERE id = NEW.nguoi_dung_id), lich_su_bien('email'));
         NEW.nguon := coalesce(NEW.nguon, lich_su_bien('nguon'), CASE WHEN NEW.nguoi_dung_id IS NULL THEN 'khac' ELSE 'tay' END);
         NEW.luot := coalesce(NEW.luot, lich_su_bien('luot'), 'x' || txid_current());
         NEW.ma := coalesce(NEW.ma, left(coalesce(NEW.sau ->> 'ma_ho_so', NEW.truoc ->> 'ma_ho_so', NEW.sau ->> 'ma', NEW.truoc ->> 'ma',
                                                  NEW.sau ->> 'ma_dong', NEW.truoc ->> 'ma_dong', NEW.truoc ->> 'ma_to_thua'), 300));
         RETURN NEW;
       END $$""",
    """CREATE FUNCTION lich_su_phang(r jsonb, cot text[], jcot text[], tien_to text) RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$
         SELECT coalesce(jsonb_object_agg(x.k, x.v), '{}'::jsonb) FROM (
           SELECT key AS k, value AS v FROM jsonb_each(r) WHERE key = ANY(cot) AND value <> 'null'::jsonb
           UNION ALL
           SELECT tien_to || e.key, e.value FROM unnest(jcot) AS j,
                  LATERAL jsonb_each(CASE WHEN jsonb_typeof(r -> j) = 'object' THEN r -> j ELSE '{}'::jsonb END) AS e
           WHERE e.value <> 'null'::jsonb) AS x $$""",
    # ô của a khác b (kể cả b không có)
    """CREATE FUNCTION lich_su_khac(a jsonb, b jsonb) RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$
         SELECT coalesce(jsonb_object_agg(key, value), '{}'::jsonb) FROM jsonb_each(a) WHERE (b -> key) IS DISTINCT FROM value $$""",
    """CREATE FUNCTION lich_su_ghi() RETURNS trigger LANGUAGE plpgsql AS $$
       DECLARE
         cot text[] := string_to_array(TG_ARGV[0], ',');
         jcot text[] := string_to_array(TG_ARGV[1], ',');
         cu jsonb := '{}'; moi jsonb := '{}'; r jsonb; v_truoc jsonb; v_sau jsonb; db bigint; po bigint; nd bigint;
       BEGIN
         IF lich_su_dang_don() OR (TG_OP = 'INSERT' AND lich_su_bien('bo_them') = '1') THEN
           RETURN NULL;
         END IF;
         IF TG_OP <> 'INSERT' THEN
           r := to_jsonb(OLD);
           cu := lich_su_phang(r, cot, jcot, TG_ARGV[2]);
         END IF;
         IF TG_OP <> 'DELETE' THEN
           r := to_jsonb(NEW);
           moi := lich_su_phang(r, cot, jcot, TG_ARGV[2]);
         END IF;
         IF TG_OP = 'UPDATE' THEN
           v_truoc := lich_su_khac(cu, moi);
           v_sau := lich_su_khac(moi, cu);
           IF v_truoc = '{}' AND v_sau = '{}' THEN
             RETURN NULL;
           END IF;
         ELSIF TG_OP = 'INSERT' THEN
           v_sau := moi;
         ELSE
           v_truoc := cu;
         END IF;
         db := (r ->> 'dia_ban_id')::bigint;
         po := (r ->> 'phien_ocr_id')::bigint;
         IF db IS NULL AND po IS NOT NULL THEN
           SELECT dia_ban_id INTO db FROM phien_ocr WHERE id = po;
         END IF;
         nd := lich_su_bien('nguoi_dung_id')::bigint;
         INSERT INTO lich_su (bang, viec, ban_ghi_id, dia_ban_id, phien_ocr_id, nhom, ma, ma_ho_so, truoc, sau,
                              nguoi_dung_id, email, thiet_bi_id, nguon, luot)
         VALUES (TG_TABLE_NAME, CASE TG_OP WHEN 'INSERT' THEN 'them' WHEN 'UPDATE' THEN 'sua' ELSE 'xoa' END, (r ->> 'id')::bigint, db, po,
                 coalesce(r ->> 'bang', r ->> 'tab'), coalesce(r ->> 'ma_dong', r ->> 'ma_to_thua', r ->> 'ma'),
                 CASE WHEN TG_TABLE_NAME = 'don_dkdd' THEN r ->> 'ma' ELSE r ->> 'ma_ho_so' END, v_truoc, v_sau,
                 nd, lich_su_bien('email'), lich_su_bien('thiet_bi_id')::bigint,
                 coalesce(lich_su_bien('nguon'), CASE WHEN nd IS NULL THEN 'khac' ELSE 'tay' END),
                 coalesce(lich_su_bien('luot'), 'x' || txid_current()));
         RETURN NULL;
       END $$""",
]

# Lịch sử trước 23/11/2026: nhat_ky đã giữ trước / sau từng ô của các lần sửa tay. Dòng rà soát còn trong bảng thì lấy phiên / bảng theo id;
# dòng đã bị thay (nhập đè) hay xóa thì theo mã dòng khi mã đó chỉ có ở một bảng của địa bàn.
CHEP_RA_SOAT = """
INSERT INTO lich_su (luc, bang, viec, ban_ghi_id, dia_ban_id, phien_ocr_id, nhom, ma, ma_ho_so, truoc, sau, nguoi_dung_id, email,
                     thiet_bi_id, nguon, luot)
SELECT n.luc, 'ra_soat_dong', n.hanh_dong, n.doi_tuong_id::bigint, n.dia_ban_id, coalesce(d.phien_ocr_id, m.phien_ocr_id),
       coalesce(d.bang, m.bang), x.ma_dong, coalesce(d.ma_ho_so, n.sau ->> 'ma_ho_so', n.truoc ->> 'ma_ho_so', split_part(x.ma_dong, '#', 1)),
       CASE n.hanh_dong WHEN 'them' THEN NULL WHEN 'sua' THEN jsonb_strip_nulls(n.truoc - 'ma_dong')
            ELSE jsonb_strip_nulls((n.truoc - 'gia_tri' - 'may') || coalesce(n.truoc -> 'gia_tri', '{}') || coalesce(n.truoc -> 'may', '{}')) END,
       CASE n.hanh_dong WHEN 'xoa' THEN NULL WHEN 'sua' THEN jsonb_strip_nulls(n.sau)
            ELSE jsonb_strip_nulls((n.sau - 'gia_tri' - 'may') || coalesce(n.sau -> 'gia_tri', '{}') || coalesce(n.sau -> 'may', '{}')) END,
       n.nguoi_dung_id, n.email, n.thiet_bi_id, n.nguon, n.luot
FROM nhat_ky n
CROSS JOIN LATERAL (SELECT coalesce(n.truoc ->> 'ma_dong', n.sau ->> 'ma_dong') AS ma_dong) x
LEFT JOIN ra_soat_dong d ON d.id::text = n.doi_tuong_id
LEFT JOIN LATERAL (SELECT min(r.phien_ocr_id) AS phien_ocr_id, min(r.bang) AS bang FROM ra_soat_dong r JOIN phien_ocr p ON p.id = r.phien_ocr_id
                   WHERE d.id IS NULL AND p.dia_ban_id = n.dia_ban_id AND r.ma_dong = x.ma_dong HAVING count(*) = 1) m ON true
WHERE n.doi_tuong = 'ra_soat_dong' AND n.hanh_dong IN ('them', 'sua', 'xoa') AND x.ma_dong IS NOT NULL ORDER BY n.id"""

CHEP_THUA = """
INSERT INTO lich_su (luc, bang, viec, ban_ghi_id, dia_ban_id, nhom, ma, truoc, sau, nguoi_dung_id, email, thiet_bi_id, nguon, luot)
SELECT n.luc, b.ten, n.hanh_dong, coalesce(t.id, q.id), n.dia_ban_id, t.tab, b.ma, jsonb_strip_nulls(n.truoc - 'ma_to_thua'),
       jsonb_strip_nulls(n.sau), n.nguoi_dung_id, n.email, n.thiet_bi_id, n.nguon, n.luot
FROM nhat_ky n
CROSS JOIN LATERAL (SELECT CASE n.doi_tuong WHEN 'quy_chu' THEN 'quy_chu_sua' ELSE 'theo_doi_thua' END AS ten,
                           CASE n.doi_tuong WHEN 'quy_chu' THEN n.doi_tuong_id ELSE n.truoc ->> 'ma_to_thua' END AS ma) b
LEFT JOIN theo_doi_thua t ON n.doi_tuong = 'theo_doi_thua' AND t.id::text = n.doi_tuong_id
LEFT JOIN quy_chu_sua q ON n.doi_tuong = 'quy_chu' AND q.dia_ban_id = n.dia_ban_id AND q.ma_to_thua = n.doi_tuong_id
WHERE n.doi_tuong IN ('quy_chu', 'theo_doi_thua') AND n.hanh_dong = 'sua' AND b.ma IS NOT NULL ORDER BY n.id"""


def upgrade() -> None:
    op.create_table(
        'lich_su',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('bang', sa.String(40), nullable=False),
        sa.Column('viec', sa.String(10), nullable=False),
        sa.Column('ban_ghi_id', sa.BigInteger(), nullable=True),
        sa.Column('dia_ban_id', sa.BigInteger(), nullable=True),
        sa.Column('phien_ocr_id', sa.BigInteger(), nullable=True),
        sa.Column('nhom', sa.String(200), nullable=True),
        sa.Column('ma', sa.String(300), nullable=True),
        sa.Column('ma_ho_so', sa.String(250), nullable=True),
        sa.Column('truoc', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('sau', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('nguoi_dung_id', sa.BigInteger(), nullable=True),
        sa.Column('email', sa.String(320), nullable=True),
        sa.Column('thiet_bi_id', sa.BigInteger(), nullable=True),
        sa.Column('nguon', sa.String(20), nullable=False),
        sa.Column('luot', sa.String(60), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_lich_su')))
    op.create_index(op.f('ix_lich_su_bang_ban_ghi_id'), 'lich_su', ['bang', 'ban_ghi_id'])
    op.create_index(op.f('ix_lich_su_phien_ocr_id_ma_ho_so'), 'lich_su', ['phien_ocr_id', 'ma_ho_so'])
    op.create_index(op.f('ix_lich_su_dia_ban_id_bang_ma'), 'lich_su', ['dia_ban_id', 'bang', 'ma'])
    op.create_index(op.f('ix_lich_su_luot'), 'lich_su', ['luot'])

    for ten, kieu in (('email', sa.String(320)), ('nguon', sa.String(20)), ('luot', sa.String(60)), ('ma', sa.String(300))):
        op.add_column('nhat_ky', sa.Column(ten, kieu, nullable=True))
    op.execute("""UPDATE nhat_ky SET email = (SELECT email FROM nguoi_dung WHERE id = nhat_ky.nguoi_dung_id), luot = 'nk' || id,
                         nguon = CASE WHEN nguoi_dung_id IS NULL THEN 'khac' ELSE 'tay' END,
                         ma = left(coalesce(sau ->> 'ma_ho_so', truoc ->> 'ma_ho_so', sau ->> 'ma', truoc ->> 'ma', sau ->> 'ma_dong',
                                            truoc ->> 'ma_dong', truoc ->> 'ma_to_thua'), 300)""")
    for cot, bang in (('dia_ban_id', 'dia_ban'), ('nguoi_dung_id', 'nguoi_dung'), ('thiet_bi_id', 'thiet_bi')):
        op.drop_constraint(op.f(f'fk_nhat_ky_{cot}_{bang}'), 'nhat_ky', type_='foreignkey')
    op.create_index(op.f('ix_nhat_ky_luot'), 'nhat_ky', ['luot'])
    op.create_index(op.f('ix_nhat_ky_dia_ban_id_ma'), 'nhat_ky', ['dia_ban_id', 'ma'])

    op.execute(CHEP_RA_SOAT)
    op.execute(CHEP_THUA)

    for ham in HAM:
        op.execute(ham)
    op.execute('CREATE TRIGGER nhat_ky_dien BEFORE INSERT ON nhat_ky FOR EACH ROW EXECUTE FUNCTION nhat_ky_dien()')
    for bang in ('nhat_ky', 'lich_su'):
        op.execute(f'CREATE TRIGGER {bang}_chi_them BEFORE UPDATE OR DELETE ON {bang} FOR EACH ROW EXECUTE FUNCTION nhat_ky_chi_them()')
        op.execute(f'CREATE TRIGGER {bang}_khong_xoa_het BEFORE TRUNCATE ON {bang} FOR EACH STATEMENT EXECUTE FUNCTION nhat_ky_chi_them()')
    for bang, (cot, jcot, tien_to) in BANG.items():
        op.execute(f"CREATE TRIGGER {bang}_lich_su AFTER INSERT OR UPDATE OR DELETE ON {bang} FOR EACH ROW "
                   f"EXECUTE FUNCTION lich_su_ghi('{cot}', '{jcot}', '{tien_to}')")


def downgrade() -> None:
    for bang in BANG:
        op.execute(f'DROP TRIGGER {bang}_lich_su ON {bang}')
    op.execute('DROP TRIGGER nhat_ky_dien ON nhat_ky')
    for bang in ('nhat_ky', 'lich_su'):
        op.execute(f'DROP TRIGGER {bang}_chi_them ON {bang}')
        op.execute(f'DROP TRIGGER {bang}_khong_xoa_het ON {bang}')
    for ham in ('lich_su_ghi()', 'lich_su_khac(jsonb, jsonb)', 'lich_su_phang(jsonb, text[], text[], text)', 'nhat_ky_dien()',
                'nhat_ky_chi_them()', 'lich_su_dang_don()', 'lich_su_bien(text)'):
        op.execute(f'DROP FUNCTION {ham}')
    op.drop_index(op.f('ix_nhat_ky_dia_ban_id_ma'), table_name='nhat_ky')
    op.drop_index(op.f('ix_nhat_ky_luot'), table_name='nhat_ky')
    for cot, bang in (('dia_ban_id', 'dia_ban'), ('nguoi_dung_id', 'nguoi_dung'), ('thiet_bi_id', 'thiet_bi')):
        op.execute(f'UPDATE nhat_ky SET {cot} = NULL WHERE {cot} NOT IN (SELECT id FROM {bang})')
        op.create_foreign_key(op.f(f'fk_nhat_ky_{cot}_{bang}'), 'nhat_ky', bang, [cot], ['id'], ondelete='SET NULL')
    for ten in ('ma', 'luot', 'nguon', 'email'):
        op.drop_column('nhat_ky', ten)
    op.drop_table('lich_su')
