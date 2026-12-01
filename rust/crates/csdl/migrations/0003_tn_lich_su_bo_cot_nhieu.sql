-- 0003 = Alembic d2f6b8a4c1e9 (20261129_d2f6b8a4c1e9_tn_lich_su_bo_cot_nhieu.py): thân hàm trigger tn_lich_su_ghi không chép các cột chỉ đổi theo lần ghi.
-- Thân hàm lấy nguyên văn từ revision (pg_get_functiondef so từng ký tự).
SET LOCAL lock_timeout = '5s';

CREATE OR REPLACE FUNCTION tn_lich_su_ghi() RETURNS trigger LANGUAGE plpgsql AS $$
       DECLARE
         cu jsonb; moi jsonb; r jsonb;
       BEGIN
         IF TG_OP <> 'INSERT' THEN
           cu := to_jsonb(OLD) - 'chuyen' - 'ma_ung_vien' - 'phien_ban' - 'sua_luc' - 'bia_rev' - 'ma_goi_y';
         END IF;
         IF TG_OP <> 'DELETE' THEN
           moi := to_jsonb(NEW) - 'chuyen' - 'ma_ung_vien' - 'phien_ban' - 'sua_luc' - 'bia_rev' - 'ma_goi_y';
         END IF;
         IF TG_OP = 'UPDATE' AND cu = moi THEN
           RETURN NULL;
         END IF;
         r := coalesce(moi, cu);
         INSERT INTO tn_lich_su (luot, ho_so_id, bang, viec, ban_ghi_id, truoc, sau)
         VALUES (coalesce(lich_su_bien('luot'), 'x' || txid_current()),
                 (CASE WHEN TG_TABLE_NAME = 'tn_ho_so' THEN r ->> 'id' ELSE r ->> 'ho_so_id' END)::bigint, TG_TABLE_NAME,
                 CASE TG_OP WHEN 'INSERT' THEN 'them' WHEN 'UPDATE' THEN 'sua' ELSE 'xoa' END, (r ->> 'id')::bigint, cu, moi);
         RETURN NULL;
       END $$;
