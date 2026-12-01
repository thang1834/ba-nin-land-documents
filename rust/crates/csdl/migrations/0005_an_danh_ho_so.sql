-- 0005 = Alembic dcb436a69fc2 (20261129_dcb436a69fc2_an_danh_ho_so.py): ẩn danh theo hồ sơ (BM-13, lệnh Xóa theo hồ sơ — trung_tam/xoa_ho_so.py).
-- Trigger nhat_ky_chi_them cho UPDATE chỉ đặt truoc / sau thành rỗng khi cờ banin.an_danh bật; lich_su_ghi / tn_lich_su_ghi không ghi khi
-- cờ đó bật. Thân nhat_ky_chi_them lấy nguyên văn từ revision; hai hàm lịch sử = pg_get_functiondef sau khi revision sửa tại chỗ.
SET LOCAL lock_timeout = '5s';

CREATE OR REPLACE FUNCTION nhat_ky_chi_them() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN
         IF lich_su_dang_don() THEN
           RETURN OLD;
         END IF;
         IF TG_OP = 'DELETE' AND TG_TABLE_NAME = 'nhat_ky' THEN
           IF coalesce(lich_su_bien('han_luu_nhat_ky') = 'on', false) THEN
             IF OLD.luc < now() - interval '24 months' THEN
               RETURN OLD;
             END IF;
           END IF;
         END IF;
         IF TG_OP = 'UPDATE' THEN
           IF coalesce(lich_su_bien('an_danh') = 'on', false) THEN
             IF NEW.truoc IS NULL AND NEW.sau IS NULL AND (to_jsonb(NEW) - 'truoc' - 'sau') = (to_jsonb(OLD) - 'truoc' - 'sau') THEN
               RETURN NEW;
             END IF;
           END IF;
         END IF;
         RAISE EXCEPTION 'Bảng % chỉ thêm — không sửa, không xóa.', TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege';
       END $$;

CREATE OR REPLACE FUNCTION public.lich_su_ghi()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
       DECLARE
         cot text[] := string_to_array(TG_ARGV[0], ',');
         jcot text[] := string_to_array(TG_ARGV[1], ',');
         cu jsonb := '{}'; moi jsonb := '{}'; r jsonb; v_truoc jsonb; v_sau jsonb; db bigint; po bigint; nd bigint;
       BEGIN
         IF lich_su_dang_don() OR coalesce(lich_su_bien('an_danh') = 'on', false) OR (TG_OP = 'INSERT' AND lich_su_bien('bo_them') = '1') THEN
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
         IF lich_su_bien('luot') IS NULL AND NOT EXISTS (
              SELECT 1 FROM nhat_ky WHERE luot = 'x' || txid_current() AND hanh_dong = 'sua_thang' AND sau ->> 'bang_csdl' = TG_TABLE_NAME) THEN
           INSERT INTO nhat_ky (dia_ban_id, hanh_dong, doi_tuong, sau)
           VALUES (db, 'sua_thang', 'csdl', jsonb_build_object('bang_csdl', TG_TABLE_NAME, 'role', session_user));
         END IF;
         RETURN NULL;
       END $function$;

CREATE OR REPLACE FUNCTION public.tn_lich_su_ghi()
 RETURNS trigger
 LANGUAGE plpgsql
AS $function$
       DECLARE
         cu jsonb; moi jsonb; r jsonb;
       BEGIN
         IF coalesce(lich_su_bien('an_danh') = 'on', false) THEN
           RETURN NULL;
         END IF;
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
       END $function$;
