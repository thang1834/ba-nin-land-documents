"""Sổ theo dõi xem theo thôn / thôn cũ trên máy chủ trung tâm (20/11/2026 — người dùng: "xem theo thôn, thôn cũ (như bước tách của
Bước 1) để coi thôn nào còn thiếu nhà nào, thửa nào chưa thu GCN hoặc đơn ĐKĐĐ").

Thửa thuộc thôn nào: ĐÚNG quy tắc Bước 1 chế độ Tách theo thôn / Tách theo thôn cũ (scripts/config.village_by_sheet, old_village_by_new_village,
village_of_parcel — báo cáo ngày đếm Tổng phân khai bằng chính các hàm đó), thôn lấy từ bảng thon (tên theo thứ tự, to_ban_do, old_village —
như thon.json). Tờ 2 cấp = cột "Số tờ bản đồ" của sổ, tờ 3 cấp = "Số tờ bản đồ (3 cấp)". Thửa ở tờ chung của nhiều thôn tính cho mọi
thôn có tờ đó; thôn cũ tách (khai ở nhiều thôn mới) tính cho mọi thôn mới khai nó; thửa không về thôn nào → nhóm "Chưa gán thôn" /
"Chưa gán thôn cũ" (tên file chưa gán của Bước 1).

Còn thiếu = chưa nộp hồ sơ GCN/GT VÀ chưa nộp đơn ĐKĐĐ (cột da_nop_gcn / da_nop_don của sổ — tracker_io.certificate_submitted / form_submitted);
người dùng chốt 20/11/2026: thửa có một trong hai là đủ."""

from sqlalchemy import select

from trung_tam import mo_hinh as M
from trung_tam import theo_doi as TD

FIELDS = ('thon', 'thon_cu')
COLUMN_SHEET, COLUMN_TO3 = 'Số tờ bản đồ', 'Số tờ bản đồ (3 cấp)'


def _modules():
    """→ (config, module 1_process_land_data) — quy tắc chia thôn và tên nhóm chưa gán dùng chung với Bước 1."""
    TD.error()
    import importlib

    import config
    return config, importlib.import_module('1_process_land_data')


def unassigned(mode, commune_level=''):
    """Tên nhóm thửa không về thôn nào: 'Chưa gán thôn' / 'Chưa gán thôn cũ' (tên file chưa gán của Bước 1); phường: 'Chưa gán TDP'
    (commune_level_name — config.village_owner, 28/11/2026)."""
    cfg, step1 = _modules()
    if mode == 'thon_cu':
        return step1.PENDING_ASSIGN_OLD_VILLAGE
    return step1.PENDING_ASSIGN_VILLAGE.replace('thôn', cfg.village_owner(commune_level))


class HamletAssignment:
    """Thôn của một địa bàn (bảng thon) → nhóm của từng thửa theo tờ 2 cấp / 3 cấp."""

    def __init__(self, session, locality_id):
        from trung_tam import cap_dia_ban
        cfg, _ = _modules()
        self._cfg = cfg
        self.commune_level = cap_dia_ban.commune_level_id(session, locality_id)
        rows = session.execute(select(M.Hamlet.ten, M.Hamlet.to_ban_do, M.Hamlet.thon_cu).where(M.Hamlet.dia_ban_id == locality_id)
                           .order_by(M.Hamlet.thu_tu, M.Hamlet.id)).all()
        sheet = {t: list(dict.fromkeys(x for x in map(cfg.normalize_sheet, sheets or []) if x)) for t, sheets, _ in rows}
        self.hamlet_sheet = {t: v for t, v in sheet.items() if v}
        self.old_hamlets = {t: {c: [x for x in map(cfg.normalize_sheet, v or []) if x] for c, v in old.items()} for t, _, old in rows if old}
        self._by_sheet = cfg.village_by_sheet(self.hamlet_sheet)
        self._old_to_new = cfg.old_village_by_new_village(self.hamlet_sheet, self.old_hamlets)
        self._cache = {}

    def unassigned(self, mode):
        return unassigned(mode, self.commune_level)

    def has_hamlet(self, mode='thon'):
        """Địa bàn có khai tờ của thôn (mode='thon') / có thôn cũ ở thôn đã khai tờ (mode='old_village') không."""
        return bool(self._old_to_new) if mode == 'thon_cu' else bool(self.hamlet_sheet)

    def group_name(self, mode):
        """Tên các nhóm theo thứ tự (thôn: thứ tự bảng thon; thôn cũ: theo thôn mới rồi thứ tự khai) — chưa kể nhóm chưa gán."""
        if mode == 'thon_cu':
            return list(dict.fromkeys(c for th in self.hamlet_sheet for c in self.old_hamlets.get(th, {})))
        return list(self.hamlet_sheet)

    def group_of(self, sheet, sheet3, mode):
        """{nhóm: [kèm]} của một thửa — kèm là thôn cũ (theo thôn) / thôn mới (theo thôn cũ) như cột cuối của file tách Bước 1."""
        key = (sheet or '', sheet3 or '', mode)
        if key not in self._cache:
            c = self._cfg
            villages = self._by_sheet.get(c.normalize_sheet(sheet or '')) or []
            self._cache[key] = (c.village_of_parcel(villages, c.normalize_sheet(sheet3 or ''), self.old_hamlets, self._old_to_new, mode == 'thon_cu')
                            or {self.unassigned(mode): list(villages)})
        return self._cache[key]

    def count_hamlets(self, rows, mode):
        """rows: [(tờ, tờ 3 cấp, đã nộp GCN, đã nộp đơn)] → [{ten, tong, gcn, don, thieu}] theo thứ tự ten_nhom (nhóm không có thửa
        vẫn hiện 0), nhóm chưa gán cuối khi có thửa."""
        counts = {t: [0, 0, 0, 0] for t in self.group_name(mode)}
        for sheet, sheet3, gcn, form in rows:
            for t in self.group_of(sheet, sheet3, mode):
                x = counts.setdefault(t, [0, 0, 0, 0])
                x[0] += 1
                x[1] += bool(gcn)
                x[2] += bool(form)
                x[3] += not gcn and not form
        unassigned_value = self.unassigned(mode)
        order = [t for t in counts if t != unassigned_value] + ([unassigned_value] if unassigned_value in counts else [])
        return [{'ten': t, 'tong': counts[t][0], 'gcn': counts[t][1], 'don': counts[t][2], 'thieu': counts[t][3]} for t in order]

    def aggregate(self, session, locality_id, tab, mode):
        """Số thửa / đã nộp GCN / đã nộp đơn / còn thiếu của từng nhóm trên CẢ sheet `tab` (không theo các ô lọc khác)."""
        values = M.ParcelTracking.gia_tri
        rows = session.execute(select(values[COLUMN_SHEET].astext, values[COLUMN_TO3].astext, M.ParcelTracking.da_nop_gcn, M.ParcelTracking.da_nop_don)
                             .where(M.ParcelTracking.dia_ban_id == locality_id, M.ParcelTracking.tab == tab)).all()
        return self.count_hamlets(rows, mode)

    def filter_hamlets(self, mode, name):
        """Bộ lọc cho theo_doi.doc: (cột cần đọc, hàm dòng → thửa thuộc nhóm `name` không)."""
        return [COLUMN_SHEET, COLUMN_TO3], lambda row: name in self.group_of(row.get(COLUMN_SHEET), row.get(COLUMN_TO3), mode)
