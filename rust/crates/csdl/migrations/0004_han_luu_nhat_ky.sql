-- 0004 = Alembic 2c4f374671d6 (20261129_2c4f374671d6_han_luu_nhat_ky.py): hạn lưu nhật ký 24 tháng — trigger nhat_ky_chi_them cho xóa dòng quá hạn khi cờ
-- banin.han_luu_nhat_ky bật, thêm hàm nhat_ky_xoa_qua_han. Thân hàm lấy nguyên văn từ revision.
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
         RAISE EXCEPTION 'Bảng % chỉ thêm — không sửa, không xóa.', TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege';
       END $$;

CREATE FUNCTION nhat_ky_xoa_qua_han(thu boolean DEFAULT false) RETURNS bigint LANGUAGE plpgsql AS $$
       DECLARE
         n bigint;
       BEGIN
         IF thu THEN
           SELECT count(*) INTO n FROM nhat_ky WHERE luc < now() - interval '24 months';
           RETURN n;
         END IF;
         PERFORM set_config('banin.han_luu_nhat_ky', 'on', true);
         DELETE FROM nhat_ky WHERE luc < now() - interval '24 months';
         GET DIAGNOSTICS n = ROW_COUNT;
         PERFORM set_config('banin.han_luu_nhat_ky', '', true);
         RETURN n;
       END $$;
