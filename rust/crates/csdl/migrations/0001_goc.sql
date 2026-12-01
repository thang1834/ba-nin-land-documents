-- Migration gốc: lược đồ của Alembic head c5e1a9d3f7b2 (trung_tam/migrations), sinh bằng rust/crates/csdl/sinh_goc.py
-- (pg_dump --schema-only). Không sửa file này khi đã chạy trên máy chủ: sqlx kiểm checksum.

CREATE FUNCTION public.lich_su_bien(ten text) RETURNS text
    LANGUAGE sql STABLE
    AS $$ SELECT nullif(current_setting('banin.' || ten, true), '') $$;

CREATE FUNCTION public.lich_su_dang_don() RETURNS boolean
    LANGUAGE sql STABLE
    AS $$ SELECT coalesce(lich_su_bien('don_nhat_ky') = 'on', false) AND 'thu' = ANY(string_to_array(current_database()::text, '_')) $$;

CREATE FUNCTION public.lich_su_ghi() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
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
         IF lich_su_bien('luot') IS NULL AND NOT EXISTS (
              SELECT 1 FROM nhat_ky WHERE luot = 'x' || txid_current() AND hanh_dong = 'sua_thang' AND sau ->> 'bang_csdl' = TG_TABLE_NAME) THEN
           INSERT INTO nhat_ky (dia_ban_id, hanh_dong, doi_tuong, sau)
           VALUES (db, 'sua_thang', 'csdl', jsonb_build_object('bang_csdl', TG_TABLE_NAME, 'role', session_user));
         END IF;
         RETURN NULL;
       END $$;

CREATE FUNCTION public.lich_su_khac(a jsonb, b jsonb) RETURNS jsonb
    LANGUAGE sql IMMUTABLE
    AS $$
         SELECT coalesce(jsonb_object_agg(key, value), '{}'::jsonb) FROM jsonb_each(a) WHERE (b -> key) IS DISTINCT FROM value $$;

CREATE FUNCTION public.lich_su_phang(r jsonb, cot text[], jcot text[], tien_to text) RETURNS jsonb
    LANGUAGE sql IMMUTABLE
    AS $$
         SELECT coalesce(jsonb_object_agg(x.k, x.v), '{}'::jsonb) FROM (
           SELECT key AS k, value AS v FROM jsonb_each(r) WHERE key = ANY(cot) AND value <> 'null'::jsonb
           UNION ALL
           SELECT tien_to || e.key, e.value FROM unnest(jcot) AS j,
                  LATERAL jsonb_each(CASE WHEN jsonb_typeof(r -> j) = 'object' THEN r -> j ELSE '{}'::jsonb END) AS e
           WHERE e.value <> 'null'::jsonb) AS x $$;

CREATE FUNCTION public.nhat_ky_chi_them() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
       BEGIN
         IF lich_su_dang_don() THEN
           RETURN OLD;
         END IF;
         RAISE EXCEPTION 'Bảng % chỉ thêm — không sửa, không xóa.', TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege';
       END $$;

CREATE FUNCTION public.nhat_ky_dien() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
       BEGIN
         NEW.email := coalesce(NEW.email, (SELECT email FROM nguoi_dung WHERE id = NEW.nguoi_dung_id), lich_su_bien('email'));
         NEW.nguon := coalesce(NEW.nguon, lich_su_bien('nguon'), CASE WHEN NEW.nguoi_dung_id IS NULL THEN 'khac' ELSE 'tay' END);
         NEW.luot := coalesce(NEW.luot, lich_su_bien('luot'), 'x' || txid_current());
         NEW.ma := coalesce(NEW.ma, left(coalesce(NEW.sau ->> 'ma_ho_so', NEW.truoc ->> 'ma_ho_so', NEW.sau ->> 'ma', NEW.truoc ->> 'ma',
                                                  NEW.sau ->> 'ma_dong', NEW.truoc ->> 'ma_dong', NEW.truoc ->> 'ma_to_thua'), 300));
         RETURN NEW;
       END $$;

CREATE FUNCTION public.tn_lich_su_ghi() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
       DECLARE
         cu jsonb; moi jsonb; r jsonb;
       BEGIN
         IF TG_OP <> 'INSERT' THEN
           cu := to_jsonb(OLD) - 'chuyen' - 'ma_ung_vien';
         END IF;
         IF TG_OP <> 'DELETE' THEN
           moi := to_jsonb(NEW) - 'chuyen' - 'ma_ung_vien';
         END IF;
         IF TG_OP = 'UPDATE' AND cu - 'phien_ban' - 'sua_luc' - 'bia_rev' - 'ma_goi_y' = moi - 'phien_ban' - 'sua_luc' - 'bia_rev' - 'ma_goi_y' THEN
           RETURN NULL;
         END IF;
         r := coalesce(moi, cu);
         INSERT INTO tn_lich_su (luot, ho_so_id, bang, viec, ban_ghi_id, truoc, sau)
         VALUES (coalesce(lich_su_bien('luot'), 'x' || txid_current()),
                 (CASE WHEN TG_TABLE_NAME = 'tn_ho_so' THEN r ->> 'id' ELSE r ->> 'ho_so_id' END)::bigint, TG_TABLE_NAME,
                 CASE TG_OP WHEN 'INSERT' THEN 'them' WHEN 'UPDATE' THEN 'sua' ELSE 'xoa' END, (r ->> 'id')::bigint, cu, moi);
         RETURN NULL;
       END $$;

CREATE TABLE public.ban_giao (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    bao_cao character varying(500) NOT NULL,
    ma_ho_so character varying(250) NOT NULL,
    khoa_ma character varying(250) NOT NULL,
    phien character varying(120) DEFAULT ''::character varying NOT NULL,
    thon character varying(200) DEFAULT ''::character varying NOT NULL,
    ngay date NOT NULL,
    ghi_chu text DEFAULT ''::text NOT NULL,
    so_dong integer,
    dau character varying(40) DEFAULT ''::character varying NOT NULL,
    may character varying(200) DEFAULT ''::character varying NOT NULL,
    nguoi_dung_id bigint,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.ban_giao_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.ban_giao_id_seq OWNED BY public.ban_giao.id;

CREATE TABLE public.bao_cao (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    phien_ocr_id bigint,
    viec_id bigint,
    ten character varying(300) NOT NULL,
    duong_dan character varying(500) NOT NULL,
    tep_id bigint NOT NULL,
    tham_so jsonb DEFAULT '{}'::jsonb NOT NULL,
    kiem jsonb DEFAULT '{}'::jsonb NOT NULL,
    nguoi_tao_id bigint,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    cac_phien jsonb DEFAULT '[]'::jsonb NOT NULL
);

CREATE SEQUENCE public.bao_cao_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.bao_cao_id_seq OWNED BY public.bao_cao.id;

CREATE TABLE public.bo_ban_do (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    ma character varying(60) NOT NULL,
    ten character varying(200) NOT NULL,
    mau character varying(20) NOT NULL,
    xa_cu character varying(200),
    thu_tu integer DEFAULT 0 NOT NULL,
    chinh boolean DEFAULT false NOT NULL,
    sua_luc timestamp with time zone DEFAULT now() NOT NULL,
    bo_luc timestamp with time zone,
    sua_web_luc timestamp with time zone
);

CREATE SEQUENCE public.bo_ban_do_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.bo_ban_do_id_seq OWNED BY public.bo_ban_do.id;

CREATE TABLE public.da_lam_dong (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    dong integer NOT NULL,
    ma character varying(250) DEFAULT ''::character varying NOT NULL,
    khoa_ma character varying(250),
    to_thua character varying(60),
    chu text,
    dia_chi text
);

CREATE SEQUENCE public.da_lam_dong_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.da_lam_dong_id_seq OWNED BY public.da_lam_dong.id;

CREATE TABLE public.da_lam_nguon (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    ten character varying(300) NOT NULL,
    sheet character varying(100) NOT NULL,
    tep_id bigint,
    so_dong integer DEFAULT 0 NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.da_lam_nguon_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.da_lam_nguon_id_seq OWNED BY public.da_lam_nguon.id;

CREATE UNLOGGED TABLE public.dang_lam (
    dia_ban_id bigint NOT NULL,
    nguoi_dung_id bigint NOT NULL,
    tab character varying(64) NOT NULL,
    ten text NOT NULL,
    phien_ocr_id bigint NOT NULL,
    phien text NOT NULL,
    bang text NOT NULL,
    ma_ho_so text NOT NULL,
    ma_dong text NOT NULL,
    luc timestamp with time zone NOT NULL
);

CREATE TABLE public.dia_ban (
    id bigint NOT NULL,
    ma character varying(120) NOT NULL,
    ten_tinh character varying(200) NOT NULL,
    ten_xa character varying(200) NOT NULL,
    ma_xa character varying(10),
    phien_ban integer DEFAULT 1 NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    sua_luc timestamp with time zone DEFAULT now() NOT NULL,
    cau_hinh jsonb DEFAULT '{}'::jsonb NOT NULL,
    cat_luc timestamp with time zone
);

CREATE SEQUENCE public.dia_ban_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.dia_ban_id_seq OWNED BY public.dia_ban.id;

CREATE TABLE public.doi_chieu_giu (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    bam character varying(64) NOT NULL,
    ma_to_thua character varying(80) NOT NULL,
    nguoi_dung_id bigint,
    luc timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.doi_chieu_giu_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.doi_chieu_giu_id_seq OWNED BY public.doi_chieu_giu.id;

CREATE TABLE public.don_dkdd (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    ma_khach character varying(80) NOT NULL,
    ma character varying(60) NOT NULL,
    khoa_ma character varying(60) NOT NULL,
    thon character varying(200) NOT NULL,
    ho_ten character varying(200) DEFAULT ''::character varying NOT NULL,
    mau character varying(10) DEFAULT ''::character varying NOT NULL,
    form jsonb DEFAULT '{}'::jsonb NOT NULL,
    so_thua integer DEFAULT 0 NOT NULL,
    ngay_luu date NOT NULL,
    ky_bu_luc timestamp with time zone,
    trang_thai character varying(20) DEFAULT 'da_luu'::character varying NOT NULL,
    nguon character varying(20) NOT NULL,
    tep_don_id bigint,
    tep_cccd_id bigint,
    tep_chu_ky_id bigint,
    tep_truoc_id bigint,
    tep_sau_id bigint,
    nguoi_dung_id bigint,
    thiet_bi_id bigint,
    chuyen jsonb,
    phien_ban integer DEFAULT 1 NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    sua_luc timestamp with time zone DEFAULT now() NOT NULL,
    chu_ky_cho_tep_id bigint,
    chu_ky_cho_luc timestamp with time zone,
    chu_ky_cho_boi character varying(200) DEFAULT ''::character varying NOT NULL,
    dien_chu jsonb,
    CONSTRAINT ck_don_dkdd_nguon_hop_le CHECK ((nguon IN ('may_tinh', 'dien_thoai'))),
    CONSTRAINT ck_don_dkdd_trang_thai_hop_le CHECK ((trang_thai IN ('da_luu', 'da_chuyen', 'huy')))
);

CREATE SEQUENCE public.don_dkdd_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.don_dkdd_id_seq OWNED BY public.don_dkdd.id;

CREATE TABLE public.don_mo (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    nguoi_dung_id bigint NOT NULL,
    thiet_bi_id bigint,
    mo_luc timestamp with time zone DEFAULT now() NOT NULL,
    dong_luc timestamp with time zone,
    anh jsonb DEFAULT '{}'::jsonb NOT NULL,
    ket_qua jsonb DEFAULT '{}'::jsonb NOT NULL,
    phien_ban integer DEFAULT 1 NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    sua_luc timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.don_mo_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.don_mo_id_seq OWNED BY public.don_mo.id;

CREATE UNLOGGED TABLE public.gioi_han_dang_nhap (
    tuyen text NOT NULL,
    ip text NOT NULL,
    lan timestamp with time zone[] DEFAULT '{}'::timestamp with time zone[] NOT NULL,
    luc timestamp with time zone NOT NULL
);

CREATE UNLOGGED TABLE public.gop_ket_qua_so (
    token character varying(40) NOT NULL,
    kq jsonb NOT NULL,
    tao_luc timestamp with time zone NOT NULL
);

CREATE TABLE public.gop_nap_bang (
    id bigint NOT NULL,
    token character varying(40) NOT NULL,
    nguoi_dung_id bigint NOT NULL,
    phien_ocr_id bigint NOT NULL,
    bang character varying(200) NOT NULL,
    thu_tu integer NOT NULL,
    ten_tep character varying(300) NOT NULL,
    thong_tin jsonb DEFAULT '{}'::jsonb NOT NULL,
    dong jsonb DEFAULT '[]'::jsonb NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.gop_nap_bang_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.gop_nap_bang_id_seq OWNED BY public.gop_nap_bang.id;

CREATE TABLE public.ho_so (
    id bigint NOT NULL,
    phien_ocr_id bigint NOT NULL,
    ma character varying(250) NOT NULL,
    ket_qua jsonb DEFAULT '{}'::jsonb NOT NULL,
    phien_ban integer DEFAULT 1 NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    sua_luc timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.ho_so_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.ho_so_id_seq OWNED BY public.ho_so.id;

CREATE TABLE public.ho_so_quet (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    loai character varying(10) DEFAULT 'gcn'::character varying NOT NULL,
    don_vi character varying(200) NOT NULL,
    duong character varying(600) NOT NULL,
    tep_id bigint NOT NULL,
    nguoi_tao_id bigint,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_ho_so_quet_loai_hop_le CHECK ((loai IN ('gcn', 'ddk')))
);

CREATE SEQUENCE public.ho_so_quet_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.ho_so_quet_id_seq OWNED BY public.ho_so_quet.id;

CREATE TABLE public.ho_so_tep (
    id bigint NOT NULL,
    ho_so_id bigint NOT NULL,
    ten character varying(300) NOT NULL,
    tep_id bigint NOT NULL,
    so_trang integer DEFAULT 0 NOT NULL
);

CREATE SEQUENCE public.ho_so_tep_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.ho_so_tep_id_seq OWNED BY public.ho_so_tep.id;

CREATE TABLE public.khoa_lap (
    id bigint NOT NULL,
    nguoi_dung_id bigint NOT NULL,
    khoa character varying(100) NOT NULL,
    bam_than character varying(64) NOT NULL,
    ma_http integer NOT NULL,
    than_phan_hoi jsonb,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.khoa_lap_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.khoa_lap_id_seq OWNED BY public.khoa_lap.id;

CREATE TABLE public.lich_su (
    id bigint NOT NULL,
    luc timestamp with time zone DEFAULT now() NOT NULL,
    bang character varying(40) NOT NULL,
    viec character varying(10) NOT NULL,
    ban_ghi_id bigint,
    dia_ban_id bigint,
    phien_ocr_id bigint,
    nhom character varying(200),
    ma character varying(300),
    ma_ho_so character varying(250),
    truoc jsonb,
    sau jsonb,
    nguoi_dung_id bigint,
    email character varying(320),
    thiet_bi_id bigint,
    nguon character varying(20) NOT NULL,
    luot character varying(60) NOT NULL
);

CREATE SEQUENCE public.lich_su_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.lich_su_id_seq OWNED BY public.lich_su.id;

CREATE TABLE public.ma_ghep (
    id bigint NOT NULL,
    bam character varying(64) NOT NULL,
    nguoi_dung_id bigint NOT NULL,
    tao_boi_thiet_bi_id bigint,
    dia_ban_id bigint,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    het_han_luc timestamp with time zone NOT NULL,
    dung_luc timestamp with time zone,
    thiet_bi_id bigint,
    muc_dich character varying(20) DEFAULT 'dien_thoai'::character varying NOT NULL
);

CREATE SEQUENCE public.ma_ghep_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.ma_ghep_id_seq OWNED BY public.ma_ghep.id;

CREATE TABLE public.nguoi_dung (
    id bigint NOT NULL,
    email character varying(320) NOT NULL,
    ho_ten character varying(200) DEFAULT ''::character varying NOT NULL,
    vai character varying(20) DEFAULT 'nhan_vien'::character varying NOT NULL,
    khoa boolean DEFAULT false NOT NULL,
    phien_ban integer DEFAULT 1 NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    sua_luc timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_nguoi_dung_email_chu_thuong CHECK (((email)::text = lower((email)::text))),
    CONSTRAINT ck_nguoi_dung_vai_hop_le CHECK ((vai IN ('admin', 'nhan_vien')))
);

CREATE SEQUENCE public.nguoi_dung_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.nguoi_dung_id_seq OWNED BY public.nguoi_dung.id;

CREATE TABLE public.nhat_ky (
    id bigint NOT NULL,
    luc timestamp with time zone DEFAULT now() NOT NULL,
    nguoi_dung_id bigint,
    thiet_bi_id bigint,
    dia_ban_id bigint,
    hanh_dong character varying(40) NOT NULL,
    doi_tuong character varying(60) NOT NULL,
    doi_tuong_id character varying(120),
    truoc jsonb,
    sau jsonb,
    email character varying(320),
    nguon character varying(20),
    luot character varying(60),
    ma character varying(300)
);

CREATE SEQUENCE public.nhat_ky_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.nhat_ky_id_seq OWNED BY public.nhat_ky.id;

CREATE UNLOGGED TABLE public.phan_loai_da_mo (
    dia_ban_id bigint NOT NULL,
    phien text NOT NULL,
    luc timestamp with time zone NOT NULL
);

CREATE TABLE public.phan_loai_thua (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    tdp character varying(200) DEFAULT ''::character varying NOT NULL,
    thu_tu_tdp integer DEFAULT 0 NOT NULL,
    phien character varying(120) DEFAULT ''::character varying NOT NULL,
    ma_to_thua character varying(80) NOT NULL,
    gia_tri jsonb DEFAULT '{}'::jsonb NOT NULL
);

CREATE SEQUENCE public.phan_loai_thua_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.phan_loai_thua_id_seq OWNED BY public.phan_loai_thua.id;

CREATE TABLE public.phien_dang_nhap (
    id bigint NOT NULL,
    thiet_bi_id bigint NOT NULL,
    bam character varying(64) NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    het_han_luc timestamp with time zone NOT NULL,
    ket_thuc_luc timestamp with time zone,
    bam_cu character varying(64),
    xoay_luc timestamp with time zone,
    chi_dien_thoai boolean DEFAULT false NOT NULL,
    chi_cai_may_tho boolean DEFAULT false NOT NULL
);

CREATE SEQUENCE public.phien_dang_nhap_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.phien_dang_nhap_id_seq OWNED BY public.phien_dang_nhap.id;

CREATE TABLE public.phien_ocr (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    ma character varying(120) NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    manifest jsonb,
    tong_ket jsonb,
    vao_phien jsonb
);

CREATE SEQUENCE public.phien_ocr_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.phien_ocr_id_seq OWNED BY public.phien_ocr.id;

CREATE TABLE public.quy_chu_sua (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    ma_to_thua character varying(80) NOT NULL,
    gia_tri jsonb DEFAULT '{}'::jsonb NOT NULL,
    nguoi_dung_id bigint,
    phien_ban integer DEFAULT 1 NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    sua_luc timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.quy_chu_sua_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.quy_chu_sua_id_seq OWNED BY public.quy_chu_sua.id;

CREATE TABLE public.quy_chu_thua (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    ma_to_thua character varying(80) NOT NULL,
    gia_tri jsonb DEFAULT '{}'::jsonb NOT NULL
);

CREATE SEQUENCE public.quy_chu_thua_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.quy_chu_thua_id_seq OWNED BY public.quy_chu_thua.id;

CREATE TABLE public.quyen_dia_ban (
    id bigint NOT NULL,
    nguoi_dung_id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    vai character varying(10) NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_quyen_dia_ban_vai_hop_le CHECK ((vai IN ('sua', 'xem')))
);

CREATE SEQUENCE public.quyen_dia_ban_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.quyen_dia_ban_id_seq OWNED BY public.quyen_dia_ban.id;

CREATE TABLE public.ra_soat_dong (
    id bigint NOT NULL,
    phien_ocr_id bigint NOT NULL,
    bang character varying(200) NOT NULL,
    ma_dong character varying(300) NOT NULL,
    ma_ho_so character varying(250) NOT NULL,
    trang_thai character varying(20) DEFAULT 'Chưa kiểm'::character varying NOT NULL,
    ghi_chu text DEFAULT ''::text NOT NULL,
    gia_tri jsonb DEFAULT '{}'::jsonb NOT NULL,
    may jsonb DEFAULT '{}'::jsonb NOT NULL,
    phien_ban integer DEFAULT 1 NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    sua_luc timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_ra_soat_dong_trang_thai_hop_le CHECK ((trang_thai IN ('Chưa kiểm', 'Đã kiểm', 'Loại bỏ')))
);

CREATE SEQUENCE public.ra_soat_dong_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.ra_soat_dong_id_seq OWNED BY public.ra_soat_dong.id;

CREATE UNLOGGED TABLE public.sheet_nho (
    khoa character varying(40) NOT NULL,
    dia_ban_id bigint NOT NULL,
    id_sheet text NOT NULL,
    dau text,
    luc timestamp with time zone NOT NULL
);

CREATE TABLE public.su_kien (
    id bigint NOT NULL,
    luc timestamp with time zone DEFAULT now() NOT NULL,
    dia_ban_id bigint,
    loai character varying(40) NOT NULL,
    doi_tuong character varying(60) NOT NULL,
    doi_tuong_id character varying(120),
    du_lieu jsonb
);

CREATE SEQUENCE public.su_kien_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.su_kien_id_seq OWNED BY public.su_kien.id;

CREATE TABLE public.tep (
    id bigint NOT NULL,
    sha256 character varying(64) NOT NULL,
    co bigint NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.tep_dia_ban (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    duong character varying(600) NOT NULL,
    tep_id bigint NOT NULL,
    phien_ban integer DEFAULT 1 NOT NULL,
    nguoi_sua_id bigint,
    viec_id bigint,
    sua_luc timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.tep_dia_ban_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.tep_dia_ban_id_seq OWNED BY public.tep_dia_ban.id;

CREATE SEQUENCE public.tep_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.tep_id_seq OWNED BY public.tep.id;

CREATE TABLE public.tep_tai_len (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    tep_id bigint NOT NULL,
    nguoi_dung_id bigint,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.tep_tai_len_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.tep_tai_len_id_seq OWNED BY public.tep_tai_len.id;

CREATE TABLE public.theo_doi_thua (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    tab character varying(30) NOT NULL,
    ma_to_thua character varying(80) NOT NULL,
    thu_tu integer NOT NULL,
    gia_tri jsonb DEFAULT '{}'::jsonb NOT NULL,
    khoa_tim text DEFAULT ''::text NOT NULL,
    da_nop_gcn boolean DEFAULT false NOT NULL,
    da_nop_don boolean DEFAULT false NOT NULL,
    phien_ban integer DEFAULT 1 NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    sua_luc timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.theo_doi_thua_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.theo_doi_thua_id_seq OWNED BY public.theo_doi_thua.id;

CREATE TABLE public.thiet_bi (
    id bigint NOT NULL,
    nguoi_dung_id bigint NOT NULL,
    ten character varying(200) NOT NULL,
    loai character varying(20) NOT NULL,
    ban_app integer,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    dung_cuoi_luc timestamp with time zone DEFAULT now() NOT NULL,
    thu_hoi_luc timestamp with time zone,
    thong_tin jsonb,
    CONSTRAINT ck_thiet_bi_loai_hop_le CHECK ((loai IN ('windows', 'mac', 'android', 'ios', 'khac', 'tho', 'web')))
);

CREATE SEQUENCE public.thiet_bi_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.thiet_bi_id_seq OWNED BY public.thiet_bi.id;

CREATE TABLE public.thon (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    ten character varying(200) NOT NULL,
    thu_tu integer DEFAULT 0 NOT NULL,
    to_ban_do jsonb DEFAULT '[]'::jsonb NOT NULL,
    thon_cu jsonb DEFAULT '[]'::jsonb NOT NULL,
    phien_ban integer DEFAULT 1 NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    sua_luc timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.thon_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.thon_id_seq OWNED BY public.thon.id;

CREATE TABLE public.tien_do_moc (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    ngay date NOT NULL,
    du_lieu jsonb DEFAULT '{}'::jsonb NOT NULL,
    sua_luc timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE public.tien_do_moc_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.tien_do_moc_id_seq OWNED BY public.tien_do_moc.id;

CREATE TABLE public.tinh (
    ma character varying(60) NOT NULL,
    ten character varying(200) NOT NULL,
    cap character varying(20) DEFAULT ''::character varying NOT NULL,
    sua_luc timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.tn_ho_so (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    ngay date NOT NULL,
    thon character varying(200) NOT NULL,
    ma character varying(60),
    khoa_ma character varying(60),
    ma_nguon character varying(20) DEFAULT ''::character varying NOT NULL,
    can_kiem boolean DEFAULT false NOT NULL,
    ly_do_kiem character varying(40) DEFAULT ''::character varying NOT NULL,
    trang_thai character varying(20) DEFAULT 'dang_chup'::character varying NOT NULL,
    mo_lai boolean DEFAULT false NOT NULL,
    nguoi_dung_id bigint,
    thiet_bi_id bigint,
    ten_thiet_bi character varying(200) DEFAULT ''::character varying NOT NULL,
    hoan_tat_luc timestamp with time zone,
    chuyen jsonb,
    phien_ban integer DEFAULT 1 NOT NULL,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    sua_luc timestamp with time zone DEFAULT now() NOT NULL,
    gt_chep_tu bigint,
    ma_goi_y character varying(60),
    ma_ung_vien jsonb DEFAULT '[]'::jsonb NOT NULL,
    bia_rev integer DEFAULT 0 NOT NULL,
    CONSTRAINT ck_tn_ho_so_trang_thai_hop_le CHECK ((trang_thai IN ('dang_chup', 'cho_chuyen', 'trung', 'loi_chuyen', 'da_chuyen', 'huy')))
);

CREATE SEQUENCE public.tn_ho_so_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.tn_ho_so_id_seq OWNED BY public.tn_ho_so.id;

CREATE TABLE public.tn_lich_su (
    id bigint NOT NULL,
    luc timestamp with time zone DEFAULT now() NOT NULL,
    luot character varying(60) NOT NULL,
    ho_so_id bigint NOT NULL,
    bang character varying(20) NOT NULL,
    viec character varying(10) NOT NULL,
    ban_ghi_id bigint NOT NULL,
    truoc jsonb,
    sau jsonb
);

CREATE SEQUENCE public.tn_lich_su_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.tn_lich_su_id_seq OWNED BY public.tn_lich_su.id;

CREATE TABLE public.tn_trang (
    id bigint NOT NULL,
    ho_so_id bigint NOT NULL,
    loai character varying(4) NOT NULL,
    stt integer NOT NULL,
    tep_id bigint NOT NULL,
    rong integer NOT NULL,
    cao integer NOT NULL,
    xoay integer DEFAULT 0 NOT NULL,
    canh_bao jsonb DEFAULT '[]'::jsonb NOT NULL,
    op character varying(80),
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    goc jsonb,
    CONSTRAINT ck_tn_trang_loai_hop_le CHECK ((loai IN ('GCN', 'GT')))
);

CREATE SEQUENCE public.tn_trang_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.tn_trang_id_seq OWNED BY public.tn_trang.id;

CREATE TABLE public.to_ban_do (
    id bigint NOT NULL,
    bo_id bigint NOT NULL,
    so_to character varying(30) NOT NULL,
    sha256 character varying(64) NOT NULL,
    noi_dung bytea NOT NULL,
    so_thua integer DEFAULT 0 NOT NULL,
    sua_luc timestamp with time zone DEFAULT now() NOT NULL,
    goc jsonb
);

CREATE SEQUENCE public.to_ban_do_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.to_ban_do_id_seq OWNED BY public.to_ban_do.id;

CREATE UNLOGGED TABLE public.tripod (
    dia_ban_id bigint NOT NULL,
    nguoi_dung_id bigint NOT NULL,
    thiet_bi_id bigint,
    ten text NOT NULL,
    thong_so jsonb NOT NULL,
    lan_cuoi timestamp with time zone NOT NULL,
    lenh_id character varying(32),
    lenh_thiet_bi_id bigint,
    lenh jsonb,
    lenh_luc timestamp with time zone,
    lenh_giao boolean DEFAULT false NOT NULL,
    lenh_xong boolean DEFAULT false NOT NULL,
    lenh_ket_qua jsonb,
    lenh_loi text DEFAULT ''::text NOT NULL
);

CREATE UNLOGGED TABLE public.ve_tai (
    bam character varying(64) NOT NULL,
    loai character varying(20) NOT NULL,
    du_lieu jsonb NOT NULL,
    het_han_luc timestamp with time zone NOT NULL
);

CREATE TABLE public.viec (
    id bigint NOT NULL,
    dia_ban_id bigint NOT NULL,
    phien_ocr_id bigint,
    loai character varying(40) NOT NULL,
    khoa_trung character varying(200),
    tham_so jsonb DEFAULT '{}'::jsonb NOT NULL,
    trang_thai character varying(20) DEFAULT 'cho'::character varying NOT NULL,
    nguoi_tao_id bigint,
    thiet_bi_nhan_id bigint,
    han_thue timestamp with time zone,
    so_lan_nhan integer DEFAULT 0 NOT NULL,
    tien_do integer DEFAULT 0 NOT NULL,
    thong_bao text DEFAULT ''::text NOT NULL,
    ket_qua jsonb,
    loi text,
    tao_luc timestamp with time zone DEFAULT now() NOT NULL,
    bat_dau_luc timestamp with time zone,
    xong_luc timestamp with time zone,
    khong_truoc timestamp with time zone,
    nhat_ky_truc_tiep jsonb,
    CONSTRAINT ck_viec_trang_thai_hop_le CHECK ((trang_thai IN ('cho', 'dang_lam', 'xong', 'loi', 'huy')))
);

CREATE SEQUENCE public.viec_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.viec_id_seq OWNED BY public.viec.id;

ALTER TABLE ONLY public.ban_giao ALTER COLUMN id SET DEFAULT nextval('public.ban_giao_id_seq'::regclass);

ALTER TABLE ONLY public.bao_cao ALTER COLUMN id SET DEFAULT nextval('public.bao_cao_id_seq'::regclass);

ALTER TABLE ONLY public.bo_ban_do ALTER COLUMN id SET DEFAULT nextval('public.bo_ban_do_id_seq'::regclass);

ALTER TABLE ONLY public.da_lam_dong ALTER COLUMN id SET DEFAULT nextval('public.da_lam_dong_id_seq'::regclass);

ALTER TABLE ONLY public.da_lam_nguon ALTER COLUMN id SET DEFAULT nextval('public.da_lam_nguon_id_seq'::regclass);

ALTER TABLE ONLY public.dia_ban ALTER COLUMN id SET DEFAULT nextval('public.dia_ban_id_seq'::regclass);

ALTER TABLE ONLY public.doi_chieu_giu ALTER COLUMN id SET DEFAULT nextval('public.doi_chieu_giu_id_seq'::regclass);

ALTER TABLE ONLY public.don_dkdd ALTER COLUMN id SET DEFAULT nextval('public.don_dkdd_id_seq'::regclass);

ALTER TABLE ONLY public.don_mo ALTER COLUMN id SET DEFAULT nextval('public.don_mo_id_seq'::regclass);

ALTER TABLE ONLY public.gop_nap_bang ALTER COLUMN id SET DEFAULT nextval('public.gop_nap_bang_id_seq'::regclass);

ALTER TABLE ONLY public.ho_so ALTER COLUMN id SET DEFAULT nextval('public.ho_so_id_seq'::regclass);

ALTER TABLE ONLY public.ho_so_quet ALTER COLUMN id SET DEFAULT nextval('public.ho_so_quet_id_seq'::regclass);

ALTER TABLE ONLY public.ho_so_tep ALTER COLUMN id SET DEFAULT nextval('public.ho_so_tep_id_seq'::regclass);

ALTER TABLE ONLY public.khoa_lap ALTER COLUMN id SET DEFAULT nextval('public.khoa_lap_id_seq'::regclass);

ALTER TABLE ONLY public.lich_su ALTER COLUMN id SET DEFAULT nextval('public.lich_su_id_seq'::regclass);

ALTER TABLE ONLY public.ma_ghep ALTER COLUMN id SET DEFAULT nextval('public.ma_ghep_id_seq'::regclass);

ALTER TABLE ONLY public.nguoi_dung ALTER COLUMN id SET DEFAULT nextval('public.nguoi_dung_id_seq'::regclass);

ALTER TABLE ONLY public.nhat_ky ALTER COLUMN id SET DEFAULT nextval('public.nhat_ky_id_seq'::regclass);

ALTER TABLE ONLY public.phan_loai_thua ALTER COLUMN id SET DEFAULT nextval('public.phan_loai_thua_id_seq'::regclass);

ALTER TABLE ONLY public.phien_dang_nhap ALTER COLUMN id SET DEFAULT nextval('public.phien_dang_nhap_id_seq'::regclass);

ALTER TABLE ONLY public.phien_ocr ALTER COLUMN id SET DEFAULT nextval('public.phien_ocr_id_seq'::regclass);

ALTER TABLE ONLY public.quy_chu_sua ALTER COLUMN id SET DEFAULT nextval('public.quy_chu_sua_id_seq'::regclass);

ALTER TABLE ONLY public.quy_chu_thua ALTER COLUMN id SET DEFAULT nextval('public.quy_chu_thua_id_seq'::regclass);

ALTER TABLE ONLY public.quyen_dia_ban ALTER COLUMN id SET DEFAULT nextval('public.quyen_dia_ban_id_seq'::regclass);

ALTER TABLE ONLY public.ra_soat_dong ALTER COLUMN id SET DEFAULT nextval('public.ra_soat_dong_id_seq'::regclass);

ALTER TABLE ONLY public.su_kien ALTER COLUMN id SET DEFAULT nextval('public.su_kien_id_seq'::regclass);

ALTER TABLE ONLY public.tep ALTER COLUMN id SET DEFAULT nextval('public.tep_id_seq'::regclass);

ALTER TABLE ONLY public.tep_dia_ban ALTER COLUMN id SET DEFAULT nextval('public.tep_dia_ban_id_seq'::regclass);

ALTER TABLE ONLY public.tep_tai_len ALTER COLUMN id SET DEFAULT nextval('public.tep_tai_len_id_seq'::regclass);

ALTER TABLE ONLY public.theo_doi_thua ALTER COLUMN id SET DEFAULT nextval('public.theo_doi_thua_id_seq'::regclass);

ALTER TABLE ONLY public.thiet_bi ALTER COLUMN id SET DEFAULT nextval('public.thiet_bi_id_seq'::regclass);

ALTER TABLE ONLY public.thon ALTER COLUMN id SET DEFAULT nextval('public.thon_id_seq'::regclass);

ALTER TABLE ONLY public.tien_do_moc ALTER COLUMN id SET DEFAULT nextval('public.tien_do_moc_id_seq'::regclass);

ALTER TABLE ONLY public.tn_ho_so ALTER COLUMN id SET DEFAULT nextval('public.tn_ho_so_id_seq'::regclass);

ALTER TABLE ONLY public.tn_lich_su ALTER COLUMN id SET DEFAULT nextval('public.tn_lich_su_id_seq'::regclass);

ALTER TABLE ONLY public.tn_trang ALTER COLUMN id SET DEFAULT nextval('public.tn_trang_id_seq'::regclass);

ALTER TABLE ONLY public.to_ban_do ALTER COLUMN id SET DEFAULT nextval('public.to_ban_do_id_seq'::regclass);

ALTER TABLE ONLY public.viec ALTER COLUMN id SET DEFAULT nextval('public.viec_id_seq'::regclass);

ALTER TABLE ONLY public.ban_giao
    ADD CONSTRAINT pk_ban_giao PRIMARY KEY (id);

ALTER TABLE ONLY public.bao_cao
    ADD CONSTRAINT pk_bao_cao PRIMARY KEY (id);

ALTER TABLE ONLY public.bo_ban_do
    ADD CONSTRAINT pk_bo_ban_do PRIMARY KEY (id);

ALTER TABLE ONLY public.da_lam_dong
    ADD CONSTRAINT pk_da_lam_dong PRIMARY KEY (id);

ALTER TABLE ONLY public.da_lam_nguon
    ADD CONSTRAINT pk_da_lam_nguon PRIMARY KEY (id);

ALTER TABLE ONLY public.dang_lam
    ADD CONSTRAINT pk_dang_lam PRIMARY KEY (dia_ban_id, nguoi_dung_id, tab);

ALTER TABLE ONLY public.dia_ban
    ADD CONSTRAINT pk_dia_ban PRIMARY KEY (id);

ALTER TABLE ONLY public.doi_chieu_giu
    ADD CONSTRAINT pk_doi_chieu_giu PRIMARY KEY (id);

ALTER TABLE ONLY public.don_dkdd
    ADD CONSTRAINT pk_don_dkdd PRIMARY KEY (id);

ALTER TABLE ONLY public.don_mo
    ADD CONSTRAINT pk_don_mo PRIMARY KEY (id);

ALTER TABLE ONLY public.gioi_han_dang_nhap
    ADD CONSTRAINT pk_gioi_han_dang_nhap PRIMARY KEY (tuyen, ip);

ALTER TABLE ONLY public.gop_ket_qua_so
    ADD CONSTRAINT pk_gop_ket_qua_so PRIMARY KEY (token);

ALTER TABLE ONLY public.gop_nap_bang
    ADD CONSTRAINT pk_gop_nap_bang PRIMARY KEY (id);

ALTER TABLE ONLY public.ho_so
    ADD CONSTRAINT pk_ho_so PRIMARY KEY (id);

ALTER TABLE ONLY public.ho_so_quet
    ADD CONSTRAINT pk_ho_so_quet PRIMARY KEY (id);

ALTER TABLE ONLY public.ho_so_tep
    ADD CONSTRAINT pk_ho_so_tep PRIMARY KEY (id);

ALTER TABLE ONLY public.khoa_lap
    ADD CONSTRAINT pk_khoa_lap PRIMARY KEY (id);

ALTER TABLE ONLY public.lich_su
    ADD CONSTRAINT pk_lich_su PRIMARY KEY (id);

ALTER TABLE ONLY public.ma_ghep
    ADD CONSTRAINT pk_ma_ghep PRIMARY KEY (id);

ALTER TABLE ONLY public.nguoi_dung
    ADD CONSTRAINT pk_nguoi_dung PRIMARY KEY (id);

ALTER TABLE ONLY public.nhat_ky
    ADD CONSTRAINT pk_nhat_ky PRIMARY KEY (id);

ALTER TABLE ONLY public.phan_loai_da_mo
    ADD CONSTRAINT pk_phan_loai_da_mo PRIMARY KEY (dia_ban_id, phien);

ALTER TABLE ONLY public.phan_loai_thua
    ADD CONSTRAINT pk_phan_loai_thua PRIMARY KEY (id);

ALTER TABLE ONLY public.phien_dang_nhap
    ADD CONSTRAINT pk_phien_dang_nhap PRIMARY KEY (id);

ALTER TABLE ONLY public.phien_ocr
    ADD CONSTRAINT pk_phien_ocr PRIMARY KEY (id);

ALTER TABLE ONLY public.quy_chu_sua
    ADD CONSTRAINT pk_quy_chu_sua PRIMARY KEY (id);

ALTER TABLE ONLY public.quy_chu_thua
    ADD CONSTRAINT pk_quy_chu_thua PRIMARY KEY (id);

ALTER TABLE ONLY public.quyen_dia_ban
    ADD CONSTRAINT pk_quyen_dia_ban PRIMARY KEY (id);

ALTER TABLE ONLY public.ra_soat_dong
    ADD CONSTRAINT pk_ra_soat_dong PRIMARY KEY (id);

ALTER TABLE ONLY public.sheet_nho
    ADD CONSTRAINT pk_sheet_nho PRIMARY KEY (khoa, dia_ban_id);

ALTER TABLE ONLY public.su_kien
    ADD CONSTRAINT pk_su_kien PRIMARY KEY (id);

ALTER TABLE ONLY public.tep
    ADD CONSTRAINT pk_tep PRIMARY KEY (id);

ALTER TABLE ONLY public.tep_dia_ban
    ADD CONSTRAINT pk_tep_dia_ban PRIMARY KEY (id);

ALTER TABLE ONLY public.tep_tai_len
    ADD CONSTRAINT pk_tep_tai_len PRIMARY KEY (id);

ALTER TABLE ONLY public.theo_doi_thua
    ADD CONSTRAINT pk_theo_doi_thua PRIMARY KEY (id);

ALTER TABLE ONLY public.thiet_bi
    ADD CONSTRAINT pk_thiet_bi PRIMARY KEY (id);

ALTER TABLE ONLY public.thon
    ADD CONSTRAINT pk_thon PRIMARY KEY (id);

ALTER TABLE ONLY public.tien_do_moc
    ADD CONSTRAINT pk_tien_do_moc PRIMARY KEY (id);

ALTER TABLE ONLY public.tinh
    ADD CONSTRAINT pk_tinh PRIMARY KEY (ma);

ALTER TABLE ONLY public.tn_ho_so
    ADD CONSTRAINT pk_tn_ho_so PRIMARY KEY (id);

ALTER TABLE ONLY public.tn_lich_su
    ADD CONSTRAINT pk_tn_lich_su PRIMARY KEY (id);

ALTER TABLE ONLY public.tn_trang
    ADD CONSTRAINT pk_tn_trang PRIMARY KEY (id);

ALTER TABLE ONLY public.to_ban_do
    ADD CONSTRAINT pk_to_ban_do PRIMARY KEY (id);

ALTER TABLE ONLY public.tripod
    ADD CONSTRAINT pk_tripod PRIMARY KEY (dia_ban_id, nguoi_dung_id);

ALTER TABLE ONLY public.ve_tai
    ADD CONSTRAINT pk_ve_tai PRIMARY KEY (bam);

ALTER TABLE ONLY public.viec
    ADD CONSTRAINT pk_viec PRIMARY KEY (id);

ALTER TABLE ONLY public.ban_giao
    ADD CONSTRAINT uq_ban_giao_dia_ban_id_bao_cao_khoa_ma UNIQUE (dia_ban_id, bao_cao, khoa_ma);

ALTER TABLE ONLY public.bao_cao
    ADD CONSTRAINT uq_bao_cao_dia_ban_id_duong_dan UNIQUE (dia_ban_id, duong_dan);

ALTER TABLE ONLY public.da_lam_nguon
    ADD CONSTRAINT uq_da_lam_nguon_dia_ban_id UNIQUE (dia_ban_id);

ALTER TABLE ONLY public.dia_ban
    ADD CONSTRAINT uq_dia_ban_ma UNIQUE (ma);

ALTER TABLE ONLY public.doi_chieu_giu
    ADD CONSTRAINT uq_doi_chieu_giu_dia_ban_id_bam UNIQUE (dia_ban_id, bam);

ALTER TABLE ONLY public.don_dkdd
    ADD CONSTRAINT uq_don_dkdd_dia_ban_id_ma_khach UNIQUE (dia_ban_id, ma_khach);

ALTER TABLE ONLY public.ho_so
    ADD CONSTRAINT uq_ho_so_phien_ocr_id_ma UNIQUE (phien_ocr_id, ma);

ALTER TABLE ONLY public.ho_so_quet
    ADD CONSTRAINT uq_ho_so_quet_dia_ban_id_loai_don_vi_duong UNIQUE (dia_ban_id, loai, don_vi, duong);

ALTER TABLE ONLY public.ho_so_tep
    ADD CONSTRAINT uq_ho_so_tep_ho_so_id_ten UNIQUE (ho_so_id, ten);

ALTER TABLE ONLY public.khoa_lap
    ADD CONSTRAINT uq_khoa_lap_nguoi_dung_id_khoa UNIQUE (nguoi_dung_id, khoa);

ALTER TABLE ONLY public.ma_ghep
    ADD CONSTRAINT uq_ma_ghep_bam UNIQUE (bam);

ALTER TABLE ONLY public.nguoi_dung
    ADD CONSTRAINT uq_nguoi_dung_email UNIQUE (email);

ALTER TABLE ONLY public.phan_loai_thua
    ADD CONSTRAINT uq_phan_loai_thua_dia_ban_id_tdp_ma_to_thua UNIQUE (dia_ban_id, tdp, ma_to_thua);

ALTER TABLE ONLY public.phien_dang_nhap
    ADD CONSTRAINT uq_phien_dang_nhap_bam UNIQUE (bam);

ALTER TABLE ONLY public.phien_ocr
    ADD CONSTRAINT uq_phien_ocr_dia_ban_id_ma UNIQUE (dia_ban_id, ma);

ALTER TABLE ONLY public.quy_chu_sua
    ADD CONSTRAINT uq_quy_chu_sua_dia_ban_id_ma_to_thua UNIQUE (dia_ban_id, ma_to_thua);

ALTER TABLE ONLY public.quy_chu_thua
    ADD CONSTRAINT uq_quy_chu_thua_dia_ban_id_ma_to_thua UNIQUE (dia_ban_id, ma_to_thua);

ALTER TABLE ONLY public.quyen_dia_ban
    ADD CONSTRAINT uq_quyen_dia_ban_nguoi_dung_id_dia_ban_id UNIQUE (nguoi_dung_id, dia_ban_id);

ALTER TABLE ONLY public.ra_soat_dong
    ADD CONSTRAINT uq_ra_soat_dong_phien_ocr_id_bang_ma_dong UNIQUE (phien_ocr_id, bang, ma_dong);

ALTER TABLE ONLY public.tep_dia_ban
    ADD CONSTRAINT uq_tep_dia_ban_dia_ban_id_duong UNIQUE (dia_ban_id, duong);

ALTER TABLE ONLY public.tep
    ADD CONSTRAINT uq_tep_sha256 UNIQUE (sha256);

ALTER TABLE ONLY public.tep_tai_len
    ADD CONSTRAINT uq_tep_tai_len_dia_ban_id_tep_id UNIQUE (dia_ban_id, tep_id);

ALTER TABLE ONLY public.theo_doi_thua
    ADD CONSTRAINT uq_theo_doi_thua_dia_ban_id_tab_ma_to_thua UNIQUE (dia_ban_id, tab, ma_to_thua);

ALTER TABLE ONLY public.thon
    ADD CONSTRAINT uq_thon_dia_ban_id_ten UNIQUE (dia_ban_id, ten);

ALTER TABLE ONLY public.tien_do_moc
    ADD CONSTRAINT uq_tien_do_moc_dia_ban_id_ngay UNIQUE (dia_ban_id, ngay);

ALTER TABLE ONLY public.tn_trang
    ADD CONSTRAINT uq_tn_trang_ho_so_id_op UNIQUE (ho_so_id, op);

ALTER TABLE ONLY public.to_ban_do
    ADD CONSTRAINT uq_to_ban_do_bo_id_so_to UNIQUE (bo_id, so_to);

CREATE INDEX ix_ban_giao_dia_ban_id_khoa_ma ON public.ban_giao USING btree (dia_ban_id, khoa_ma);

CREATE INDEX ix_bao_cao_phien_ocr_id_id ON public.bao_cao USING btree (phien_ocr_id, id);

CREATE INDEX ix_da_lam_dong_dia_ban_id_khoa_ma ON public.da_lam_dong USING btree (dia_ban_id, khoa_ma);

CREATE INDEX ix_da_lam_dong_dia_ban_id_to_thua ON public.da_lam_dong USING btree (dia_ban_id, to_thua);

CREATE INDEX ix_don_dkdd_dia_ban_id_khoa_ma ON public.don_dkdd USING btree (dia_ban_id, khoa_ma);

CREATE INDEX ix_don_dkdd_dia_ban_id_ngay_luu ON public.don_dkdd USING btree (dia_ban_id, ngay_luu);

CREATE INDEX ix_don_mo_dia_ban_id_nguoi_dung_id_mo_luc ON public.don_mo USING btree (dia_ban_id, nguoi_dung_id, mo_luc);

CREATE INDEX ix_gioi_han_dang_nhap_luc ON public.gioi_han_dang_nhap USING btree (luc);

CREATE INDEX ix_gop_nap_bang_token_thu_tu ON public.gop_nap_bang USING btree (token, thu_tu);

CREATE INDEX ix_ho_so_quet_tep_id ON public.ho_so_quet USING btree (tep_id);

CREATE INDEX ix_ho_so_tep_tep_id ON public.ho_so_tep USING btree (tep_id);

CREATE INDEX ix_khoa_lap_tao_luc ON public.khoa_lap USING btree (tao_luc);

CREATE INDEX ix_lich_su_bang_ban_ghi_id ON public.lich_su USING btree (bang, ban_ghi_id);

CREATE INDEX ix_lich_su_dia_ban_id_bang_ma ON public.lich_su USING btree (dia_ban_id, bang, ma);

CREATE INDEX ix_lich_su_luot ON public.lich_su USING btree (luot);

CREATE INDEX ix_lich_su_phien_ocr_id_ma_ho_so ON public.lich_su USING btree (phien_ocr_id, ma_ho_so);

CREATE INDEX ix_nhat_ky_dia_ban_id_luc ON public.nhat_ky USING btree (dia_ban_id, luc);

CREATE INDEX ix_nhat_ky_dia_ban_id_ma ON public.nhat_ky USING btree (dia_ban_id, ma);

CREATE INDEX ix_nhat_ky_doi_tuong_doi_tuong_id ON public.nhat_ky USING btree (doi_tuong, doi_tuong_id);

CREATE INDEX ix_nhat_ky_luot ON public.nhat_ky USING btree (luot);

CREATE INDEX ix_nhat_ky_nguoi_dung_id_luc ON public.nhat_ky USING btree (nguoi_dung_id, luc);

CREATE INDEX ix_phien_dang_nhap_bam_cu ON public.phien_dang_nhap USING btree (bam_cu);

CREATE INDEX ix_phien_dang_nhap_thiet_bi_id ON public.phien_dang_nhap USING btree (thiet_bi_id);

CREATE INDEX ix_quyen_dia_ban_dia_ban_id ON public.quyen_dia_ban USING btree (dia_ban_id);

CREATE INDEX ix_ra_soat_dong_phien_ocr_id_bang_ma_ho_so ON public.ra_soat_dong USING btree (phien_ocr_id, bang, ma_ho_so);

CREATE INDEX ix_su_kien_dia_ban_id_id ON public.su_kien USING btree (dia_ban_id, id);

CREATE INDEX ix_tep_dia_ban_tep_id ON public.tep_dia_ban USING btree (tep_id);

CREATE INDEX ix_tep_tai_len_tep_id ON public.tep_tai_len USING btree (tep_id);

CREATE INDEX ix_theo_doi_thua_dia_ban_id_tab_thu_tu ON public.theo_doi_thua USING btree (dia_ban_id, tab, thu_tu);

CREATE INDEX ix_thiet_bi_nguoi_dung_id ON public.thiet_bi USING btree (nguoi_dung_id);

CREATE INDEX ix_tn_ho_so_dia_ban_id_khoa_ma ON public.tn_ho_so USING btree (dia_ban_id, khoa_ma);

CREATE INDEX ix_tn_ho_so_dia_ban_id_ngay ON public.tn_ho_so USING btree (dia_ban_id, ngay);

CREATE INDEX ix_tn_lich_su_ho_so_id_luot ON public.tn_lich_su USING btree (ho_so_id, luot);

CREATE INDEX ix_tn_trang_ho_so_id_loai_stt ON public.tn_trang USING btree (ho_so_id, loai, stt);

CREATE INDEX ix_tn_trang_tep_id ON public.tn_trang USING btree (tep_id);

CREATE INDEX ix_viec_dia_ban_id_id ON public.viec USING btree (dia_ban_id, id);

CREATE INDEX ix_viec_trang_thai_id ON public.viec USING btree (trang_thai, id);

CREATE UNIQUE INDEX uq_bo_ban_do_dang_dung_ma ON public.bo_ban_do USING btree (dia_ban_id, ma) WHERE (bo_luc IS NULL);

CREATE UNIQUE INDEX uq_viec_khoa_trung_dang_mo ON public.viec USING btree (dia_ban_id, khoa_trung) WHERE (trang_thai IN ('cho', 'dang_lam'));

CREATE TRIGGER don_dkdd_lich_su AFTER INSERT OR DELETE OR UPDATE ON public.don_dkdd FOR EACH ROW EXECUTE FUNCTION public.lich_su_ghi('ma,thon,ho_ten,mau,so_thua,ngay_luu,ky_bu_luc,trang_thai,nguon,tep_don_id,tep_cccd_id,tep_chu_ky_id,tep_truoc_id,tep_sau_id', 'form', 'form.');

CREATE TRIGGER lich_su_chi_them BEFORE DELETE OR UPDATE ON public.lich_su FOR EACH ROW EXECUTE FUNCTION public.nhat_ky_chi_them();

CREATE TRIGGER lich_su_khong_xoa_het BEFORE TRUNCATE ON public.lich_su FOR EACH STATEMENT EXECUTE FUNCTION public.nhat_ky_chi_them();

CREATE TRIGGER nhat_ky_chi_them BEFORE DELETE OR UPDATE ON public.nhat_ky FOR EACH ROW EXECUTE FUNCTION public.nhat_ky_chi_them();

CREATE TRIGGER nhat_ky_dien BEFORE INSERT ON public.nhat_ky FOR EACH ROW EXECUTE FUNCTION public.nhat_ky_dien();

CREATE TRIGGER nhat_ky_khong_xoa_het BEFORE TRUNCATE ON public.nhat_ky FOR EACH STATEMENT EXECUTE FUNCTION public.nhat_ky_chi_them();

CREATE TRIGGER quy_chu_sua_lich_su AFTER INSERT OR DELETE OR UPDATE ON public.quy_chu_sua FOR EACH ROW EXECUTE FUNCTION public.lich_su_ghi('ma_to_thua', 'gia_tri', '');

CREATE TRIGGER ra_soat_dong_lich_su AFTER INSERT OR DELETE OR UPDATE ON public.ra_soat_dong FOR EACH ROW EXECUTE FUNCTION public.lich_su_ghi('phien_ocr_id,bang,ma_dong,ma_ho_so,trang_thai,ghi_chu', 'gia_tri,may', '');

CREATE TRIGGER theo_doi_thua_lich_su AFTER INSERT OR DELETE OR UPDATE ON public.theo_doi_thua FOR EACH ROW EXECUTE FUNCTION public.lich_su_ghi('tab,ma_to_thua', 'gia_tri', '');

CREATE TRIGGER tn_ho_so_lich_su AFTER UPDATE ON public.tn_ho_so FOR EACH ROW EXECUTE FUNCTION public.tn_lich_su_ghi();

CREATE TRIGGER tn_trang_lich_su AFTER INSERT OR DELETE OR UPDATE ON public.tn_trang FOR EACH ROW EXECUTE FUNCTION public.tn_lich_su_ghi();

ALTER TABLE ONLY public.ban_giao
    ADD CONSTRAINT fk_ban_giao_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.ban_giao
    ADD CONSTRAINT fk_ban_giao_nguoi_dung_id_nguoi_dung FOREIGN KEY (nguoi_dung_id) REFERENCES public.nguoi_dung(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.bao_cao
    ADD CONSTRAINT fk_bao_cao_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.bao_cao
    ADD CONSTRAINT fk_bao_cao_nguoi_tao_id_nguoi_dung FOREIGN KEY (nguoi_tao_id) REFERENCES public.nguoi_dung(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.bao_cao
    ADD CONSTRAINT fk_bao_cao_phien_ocr_id_phien_ocr FOREIGN KEY (phien_ocr_id) REFERENCES public.phien_ocr(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.bao_cao
    ADD CONSTRAINT fk_bao_cao_tep_id_tep FOREIGN KEY (tep_id) REFERENCES public.tep(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.bao_cao
    ADD CONSTRAINT fk_bao_cao_viec_id_viec FOREIGN KEY (viec_id) REFERENCES public.viec(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.bo_ban_do
    ADD CONSTRAINT fk_bo_ban_do_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.da_lam_dong
    ADD CONSTRAINT fk_da_lam_dong_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.da_lam_nguon
    ADD CONSTRAINT fk_da_lam_nguon_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.da_lam_nguon
    ADD CONSTRAINT fk_da_lam_nguon_tep_id_tep FOREIGN KEY (tep_id) REFERENCES public.tep(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.doi_chieu_giu
    ADD CONSTRAINT fk_doi_chieu_giu_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.doi_chieu_giu
    ADD CONSTRAINT fk_doi_chieu_giu_nguoi_dung_id_nguoi_dung FOREIGN KEY (nguoi_dung_id) REFERENCES public.nguoi_dung(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.don_dkdd
    ADD CONSTRAINT fk_don_dkdd_chu_ky_cho_tep_id_tep FOREIGN KEY (chu_ky_cho_tep_id) REFERENCES public.tep(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.don_dkdd
    ADD CONSTRAINT fk_don_dkdd_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.don_dkdd
    ADD CONSTRAINT fk_don_dkdd_nguoi_dung_id_nguoi_dung FOREIGN KEY (nguoi_dung_id) REFERENCES public.nguoi_dung(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.don_dkdd
    ADD CONSTRAINT fk_don_dkdd_tep_cccd_id_tep FOREIGN KEY (tep_cccd_id) REFERENCES public.tep(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.don_dkdd
    ADD CONSTRAINT fk_don_dkdd_tep_chu_ky_id_tep FOREIGN KEY (tep_chu_ky_id) REFERENCES public.tep(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.don_dkdd
    ADD CONSTRAINT fk_don_dkdd_tep_don_id_tep FOREIGN KEY (tep_don_id) REFERENCES public.tep(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.don_dkdd
    ADD CONSTRAINT fk_don_dkdd_tep_sau_id_tep FOREIGN KEY (tep_sau_id) REFERENCES public.tep(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.don_dkdd
    ADD CONSTRAINT fk_don_dkdd_tep_truoc_id_tep FOREIGN KEY (tep_truoc_id) REFERENCES public.tep(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.don_dkdd
    ADD CONSTRAINT fk_don_dkdd_thiet_bi_id_thiet_bi FOREIGN KEY (thiet_bi_id) REFERENCES public.thiet_bi(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.don_mo
    ADD CONSTRAINT fk_don_mo_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.don_mo
    ADD CONSTRAINT fk_don_mo_nguoi_dung_id_nguoi_dung FOREIGN KEY (nguoi_dung_id) REFERENCES public.nguoi_dung(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.don_mo
    ADD CONSTRAINT fk_don_mo_thiet_bi_id_thiet_bi FOREIGN KEY (thiet_bi_id) REFERENCES public.thiet_bi(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.gop_nap_bang
    ADD CONSTRAINT fk_gop_nap_bang_nguoi_dung_id_nguoi_dung FOREIGN KEY (nguoi_dung_id) REFERENCES public.nguoi_dung(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.gop_nap_bang
    ADD CONSTRAINT fk_gop_nap_bang_phien_ocr_id_phien_ocr FOREIGN KEY (phien_ocr_id) REFERENCES public.phien_ocr(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.ho_so
    ADD CONSTRAINT fk_ho_so_phien_ocr_id_phien_ocr FOREIGN KEY (phien_ocr_id) REFERENCES public.phien_ocr(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.ho_so_quet
    ADD CONSTRAINT fk_ho_so_quet_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.ho_so_quet
    ADD CONSTRAINT fk_ho_so_quet_nguoi_tao_id_nguoi_dung FOREIGN KEY (nguoi_tao_id) REFERENCES public.nguoi_dung(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.ho_so_quet
    ADD CONSTRAINT fk_ho_so_quet_tep_id_tep FOREIGN KEY (tep_id) REFERENCES public.tep(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.ho_so_tep
    ADD CONSTRAINT fk_ho_so_tep_ho_so_id_ho_so FOREIGN KEY (ho_so_id) REFERENCES public.ho_so(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.ho_so_tep
    ADD CONSTRAINT fk_ho_so_tep_tep_id_tep FOREIGN KEY (tep_id) REFERENCES public.tep(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.khoa_lap
    ADD CONSTRAINT fk_khoa_lap_nguoi_dung_id_nguoi_dung FOREIGN KEY (nguoi_dung_id) REFERENCES public.nguoi_dung(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.ma_ghep
    ADD CONSTRAINT fk_ma_ghep_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.ma_ghep
    ADD CONSTRAINT fk_ma_ghep_nguoi_dung_id_nguoi_dung FOREIGN KEY (nguoi_dung_id) REFERENCES public.nguoi_dung(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.ma_ghep
    ADD CONSTRAINT fk_ma_ghep_tao_boi_thiet_bi_id_thiet_bi FOREIGN KEY (tao_boi_thiet_bi_id) REFERENCES public.thiet_bi(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.ma_ghep
    ADD CONSTRAINT fk_ma_ghep_thiet_bi_id_thiet_bi FOREIGN KEY (thiet_bi_id) REFERENCES public.thiet_bi(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.phan_loai_thua
    ADD CONSTRAINT fk_phan_loai_thua_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.phien_dang_nhap
    ADD CONSTRAINT fk_phien_dang_nhap_thiet_bi_id_thiet_bi FOREIGN KEY (thiet_bi_id) REFERENCES public.thiet_bi(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.phien_ocr
    ADD CONSTRAINT fk_phien_ocr_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.quy_chu_sua
    ADD CONSTRAINT fk_quy_chu_sua_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.quy_chu_sua
    ADD CONSTRAINT fk_quy_chu_sua_nguoi_dung_id_nguoi_dung FOREIGN KEY (nguoi_dung_id) REFERENCES public.nguoi_dung(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.quy_chu_thua
    ADD CONSTRAINT fk_quy_chu_thua_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.quyen_dia_ban
    ADD CONSTRAINT fk_quyen_dia_ban_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.quyen_dia_ban
    ADD CONSTRAINT fk_quyen_dia_ban_nguoi_dung_id_nguoi_dung FOREIGN KEY (nguoi_dung_id) REFERENCES public.nguoi_dung(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.ra_soat_dong
    ADD CONSTRAINT fk_ra_soat_dong_phien_ocr_id_phien_ocr FOREIGN KEY (phien_ocr_id) REFERENCES public.phien_ocr(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.su_kien
    ADD CONSTRAINT fk_su_kien_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.tep_dia_ban
    ADD CONSTRAINT fk_tep_dia_ban_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.tep_dia_ban
    ADD CONSTRAINT fk_tep_dia_ban_nguoi_sua_id_nguoi_dung FOREIGN KEY (nguoi_sua_id) REFERENCES public.nguoi_dung(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.tep_dia_ban
    ADD CONSTRAINT fk_tep_dia_ban_tep_id_tep FOREIGN KEY (tep_id) REFERENCES public.tep(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.tep_dia_ban
    ADD CONSTRAINT fk_tep_dia_ban_viec_id_viec FOREIGN KEY (viec_id) REFERENCES public.viec(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.tep_tai_len
    ADD CONSTRAINT fk_tep_tai_len_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.tep_tai_len
    ADD CONSTRAINT fk_tep_tai_len_nguoi_dung_id_nguoi_dung FOREIGN KEY (nguoi_dung_id) REFERENCES public.nguoi_dung(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.tep_tai_len
    ADD CONSTRAINT fk_tep_tai_len_tep_id_tep FOREIGN KEY (tep_id) REFERENCES public.tep(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.theo_doi_thua
    ADD CONSTRAINT fk_theo_doi_thua_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.thiet_bi
    ADD CONSTRAINT fk_thiet_bi_nguoi_dung_id_nguoi_dung FOREIGN KEY (nguoi_dung_id) REFERENCES public.nguoi_dung(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.thon
    ADD CONSTRAINT fk_thon_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.tien_do_moc
    ADD CONSTRAINT fk_tien_do_moc_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.tn_ho_so
    ADD CONSTRAINT fk_tn_ho_so_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.tn_ho_so
    ADD CONSTRAINT fk_tn_ho_so_gt_chep_tu_tn_ho_so FOREIGN KEY (gt_chep_tu) REFERENCES public.tn_ho_so(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.tn_ho_so
    ADD CONSTRAINT fk_tn_ho_so_nguoi_dung_id_nguoi_dung FOREIGN KEY (nguoi_dung_id) REFERENCES public.nguoi_dung(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.tn_ho_so
    ADD CONSTRAINT fk_tn_ho_so_thiet_bi_id_thiet_bi FOREIGN KEY (thiet_bi_id) REFERENCES public.thiet_bi(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.tn_trang
    ADD CONSTRAINT fk_tn_trang_ho_so_id_tn_ho_so FOREIGN KEY (ho_so_id) REFERENCES public.tn_ho_so(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.tn_trang
    ADD CONSTRAINT fk_tn_trang_tep_id_tep FOREIGN KEY (tep_id) REFERENCES public.tep(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.to_ban_do
    ADD CONSTRAINT fk_to_ban_do_bo_id_bo_ban_do FOREIGN KEY (bo_id) REFERENCES public.bo_ban_do(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.viec
    ADD CONSTRAINT fk_viec_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES public.dia_ban(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.viec
    ADD CONSTRAINT fk_viec_nguoi_tao_id_nguoi_dung FOREIGN KEY (nguoi_tao_id) REFERENCES public.nguoi_dung(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.viec
    ADD CONSTRAINT fk_viec_phien_ocr_id_phien_ocr FOREIGN KEY (phien_ocr_id) REFERENCES public.phien_ocr(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.viec
    ADD CONSTRAINT fk_viec_thiet_bi_nhan_id_thiet_bi FOREIGN KEY (thiet_bi_nhan_id) REFERENCES public.thiet_bi(id) ON DELETE SET NULL;
