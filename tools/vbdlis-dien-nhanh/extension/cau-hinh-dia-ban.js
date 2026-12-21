// Cấu hình VBDLIS theo địa bàn (Giai đoạn 3 — kế hoạch tích hợp VBDLIS A+B+C, issue #1080).
//
// Một nguồn cấu hình dùng chung với máy chủ: cùng lược đồ JSON với
// `trung_tam/vbdlis_cau_hinh.py` (CauHinhVbdlis) và cột `dia_ban.cau_hinh_vbdlis`
// (đọc qua GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh). MAC_DINH dưới đây chép đúng
// hai mẫu gieo sẵn phía máy chủ (MAU_CAM_LY / MAU_VIET_YEN) để extension chạy
// offline được; máy thợ ghi đè/thêm địa bàn bằng khóa "diaBan" trong
// cau-hinh.local.json (file trên máy, không lên git) hoặc khóa lưu trữ
// tbCauHinhDiaBan — cùng lược đồ, khóa theo ma_dvhc.
//
// File này thuần logic (không DOM, không chrome.*) để test bằng node:
//   node --test tools/vbdlis-dien-nhanh/tests/cau-hinh-dia-ban.test.js
// background.js nạp file này trước panel.js; panel đọc qua VBDLIS_CAU_HINH.
(function (goc) {
  'use strict';

  var CHE_DO_SO_BIEN_NHAN = ['thua_dau', 'noi_moi_thua'];
  var KIEU_CHU = ['ho_gia_dinh_chu_ho', 'ca_nhan'];
  var MDSD_DAT_O = ['giu_ont', 'doi_odt'];

  // Chép đúng MAU_CAM_LY / MAU_VIET_YEN trong trung_tam/vbdlis_cau_hinh.py.
  // Đổi giá trị ở máy chủ thì đổi cả ở đây (test đối chiếu hai phía).
  var MAC_DINH = [
    {
      ma_dvhc: '07519',
      ma_vbdlis: '7519',
      ten: 'Xã Cẩm Lý',
      quy_trinh: 'BNI_XA_KH2959_DK_KCG',
      dieu_kien: '3',
      nguon_goc: { dat_nn: '3', dat_o: '2' },
      thoi_han: { dat_nn: 'năm 2076', dat_o: 'Lâu dài' },
      so_bien_nhan: { mau: 'KH2959.{ma_dvhc}.{to}.{thua}', che_do: 'thua_dau' },
      kieu_chu: 'ho_gia_dinh_chu_ho',
      mdsd_dat_o: 'giu_ont',
      ghi_chu_kiem_lai: [
        'Các giá trị lấy theo flow Nghĩa Phương (panel.js XA_DEF.np) — chưa kiểm lại trên trang VBDLIS thật của Cẩm Lý (DOC-TRUOC §4).',
      ],
      phien_ban_cau_hinh: 1,
      ngay_kiem_lai: null,
    },
    {
      ma_dvhc: '07777',
      ma_vbdlis: 'Phường Việt Yên (Phường Bích Động - Thị xã Việt Yên cũ)',
      ten: 'Phường Việt Yên',
      quy_trinh: 'XA_KH2959',
      dieu_kien: 'Chưa đủ điều kiện cấp giấy',
      nguon_goc: {
        dat_nn: 'Công nhận QSDĐ như giao đất không thu tiền sử dụng đất',
        dat_o: 'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất',
      },
      thoi_han: { dat_nn: '50 năm', dat_o: 'Lâu dài' },
      so_bien_nhan: { mau: 'KH2959.{ma_dvhc}.{to}.{thua}', che_do: 'noi_moi_thua' },
      kieu_chu: 'ca_nhan',
      mdsd_dat_o: 'doi_odt',
      ghi_chu_kiem_lai: [
        'Số biên nhận nối mọi thửa — chỉ có trong ghi chú panel.js (npData) và ví dụ tên file, chưa có code mẫu nối nhiều thửa; kiểm lại dạng nối chính xác trên VBDLIS thật.',
        'Mã ĐVHC 07777 theo QĐ 19/2025/QĐ-TTg (phường Việt Yên).',
      ],
      phien_ban_cau_hinh: 1,
      ngay_kiem_lai: null,
    },
  ];

  // Địa bàn mặc định khi chưa chọn / lựa chọn cũ không nhận ra: Cẩm Lý —
  // đúng hành vi bản 1.0.0 (isNP() luôn true), không đổi luồng đang chạy.
  var MA_MAC_DINH = '07519';
  // Lựa chọn lưu ở bản cũ (S.opts.xa): 'np' = Cẩm Lý, 'vy' = Việt Yên.
  var MA_TU_LUA_CHON_CU = { np: '07519', vy: '07777' };

  function chuoi(v) {
    return v == null ? null : String(v).trim() || null;
  }

  // Lược đồ máy chủ (CauHinhVbdlis) cấm trường lạ ở mọi cấp (extra: forbid)
  // và không ép kiểu lặng lẽ — extension kiểm đúng như vậy để cấu hình hỏng
  // bị chặn ngay tại máy thợ thay vì chạy với giá trị đoán.
  var TRUONG = ['ma_dvhc', 'ma_vbdlis', 'ten', 'quy_trinh', 'dieu_kien', 'nguon_goc',
    'thoi_han', 'so_bien_nhan', 'kieu_chu', 'mdsd_dat_o', 'ghi_chu_kiem_lai',
    'phien_ban_cau_hinh', 'ngay_kiem_lai'];
  var TRUONG_CAP = ['dat_nn', 'dat_o'];
  var TRUONG_SBN = ['mau', 'che_do'];

  function laNgayThat(v) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v);
    if (!m) return false;
    var d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
    return d.getUTCFullYear() === +m[1] && d.getUTCMonth() === +m[2] - 1 && d.getUTCDate() === +m[3];
  }

  // Chuẩn hóa + kiểm tra một cấu hình địa bàn. Trả { cauHinh, loi }:
  // cauHinh = null khi có lỗi chặn (thiếu/sai ma_dvhc, sai enum…).
  function chuanHoaMot(raw) {
    var loi = [];
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
      return { cauHinh: null, loi: ['cấu hình địa bàn không phải một đối tượng JSON'] };
    }
    Object.keys(raw).forEach(function (k) {
      if (TRUONG.indexOf(k) < 0) loi.push('trường lạ không có trong lược đồ máy chủ: ' + k);
    });
    ['ma_dvhc', 'ma_vbdlis', 'ten', 'quy_trinh', 'dieu_kien', 'kieu_chu', 'mdsd_dat_o', 'ngay_kiem_lai']
      .forEach(function (k) {
        if (raw[k] != null && typeof raw[k] !== 'string')
          loi.push(k + ' phải là chuỗi hoặc null, nhận được: ' + JSON.stringify(raw[k]));
      });
    if (raw.phien_ban_cau_hinh != null &&
        (!Number.isInteger(raw.phien_ban_cau_hinh) || raw.phien_ban_cau_hinh < 0))
      loi.push('phien_ban_cau_hinh phải là số nguyên ≥ 0, nhận được: ' + JSON.stringify(raw.phien_ban_cau_hinh));
    if (typeof raw.ngay_kiem_lai === 'string' && raw.ngay_kiem_lai.trim() && !laNgayThat(raw.ngay_kiem_lai.trim()))
      loi.push('ngay_kiem_lai phải là ngày thật dạng yyyy-mm-dd, nhận được: ' + raw.ngay_kiem_lai);
    if (raw.ghi_chu_kiem_lai != null &&
        (!Array.isArray(raw.ghi_chu_kiem_lai) || raw.ghi_chu_kiem_lai.some(function (x) { return typeof x !== 'string'; })))
      loi.push('ghi_chu_kiem_lai phải là danh sách chuỗi');
    ['nguon_goc', 'thoi_han'].forEach(function (k) {
      var o = raw[k];
      if (o == null) return;
      if (typeof o !== 'object' || Array.isArray(o)) { loi.push(k + ' phải là đối tượng {dat_nn, dat_o}'); return; }
      Object.keys(o).forEach(function (kk) {
        if (TRUONG_CAP.indexOf(kk) < 0) loi.push('trường lạ trong ' + k + ': ' + kk);
        else if (o[kk] != null && typeof o[kk] !== 'string') loi.push(k + '.' + kk + ' phải là chuỗi hoặc null');
      });
    });
    var ma = chuoi(raw.ma_dvhc);
    if (!ma || !/^\d{5}$/.test(ma)) loi.push('ma_dvhc phải là 5 chữ số, nhận được: ' + JSON.stringify(raw.ma_dvhc));
    var ten = chuoi(raw.ten);
    if (!ten) loi.push('thiếu ten địa bàn');
    var enumOk = function (truong, danhSach) {
      var v = chuoi(raw[truong]);
      if (v && danhSach.indexOf(v) < 0) loi.push(truong + ' phải là một trong ' + danhSach.join(' | ') + ', nhận được: ' + v);
      return v;
    };
    if (raw.so_bien_nhan != null && (typeof raw.so_bien_nhan !== 'object' || Array.isArray(raw.so_bien_nhan)))
      loi.push('so_bien_nhan phải là đối tượng {mau, che_do}');
    var sbn = raw.so_bien_nhan && typeof raw.so_bien_nhan === 'object' && !Array.isArray(raw.so_bien_nhan) ? raw.so_bien_nhan : {};
    Object.keys(sbn).forEach(function (k) {
      if (TRUONG_SBN.indexOf(k) < 0) loi.push('trường lạ trong so_bien_nhan: ' + k);
      else if (sbn[k] != null && typeof sbn[k] !== 'string') loi.push('so_bien_nhan.' + k + ' phải là chuỗi hoặc null');
    });
    var cheDo = chuoi(sbn.che_do);
    if (cheDo && CHE_DO_SO_BIEN_NHAN.indexOf(cheDo) < 0)
      loi.push('so_bien_nhan.che_do phải là một trong ' + CHE_DO_SO_BIEN_NHAN.join(' | ') + ', nhận được: ' + cheDo);
    var cap = function (o) {
      o = o && typeof o === 'object' ? o : {};
      return { dat_nn: chuoi(o.dat_nn), dat_o: chuoi(o.dat_o) };
    };
    var cauHinh = {
      ma_dvhc: ma,
      ma_vbdlis: chuoi(raw.ma_vbdlis),
      ten: ten,
      quy_trinh: chuoi(raw.quy_trinh),
      dieu_kien: chuoi(raw.dieu_kien),
      nguon_goc: cap(raw.nguon_goc),
      thoi_han: cap(raw.thoi_han),
      so_bien_nhan: { mau: chuoi(sbn.mau), che_do: cheDo },
      kieu_chu: enumOk('kieu_chu', KIEU_CHU),
      mdsd_dat_o: enumOk('mdsd_dat_o', MDSD_DAT_O),
      ghi_chu_kiem_lai: Array.isArray(raw.ghi_chu_kiem_lai) ? raw.ghi_chu_kiem_lai.slice() : [],
      phien_ban_cau_hinh: Number.isFinite(raw.phien_ban_cau_hinh) ? raw.phien_ban_cau_hinh : 1,
      ngay_kiem_lai: chuoi(raw.ngay_kiem_lai),
    };
    return { cauHinh: loi.length ? null : cauHinh, loi: loi };
  }

  // Gộp danh sách ghi đè (cau-hinh.local.json / lưu trữ / máy chủ) lên mặc định,
  // khóa theo ma_dvhc: trùng mã thì thay, mã mới thì thêm. Mục sai bị bỏ qua
  // và ghi vào loi — không để một mục hỏng làm mất các địa bàn còn lại.
  function gop(macDinh, ghiDe) {
    var danhSach = [];
    var viTri = {};
    (macDinh || []).forEach(function (c) {
      var r = chuanHoaMot(c);
      if (r.cauHinh) {
        viTri[r.cauHinh.ma_dvhc] = danhSach.length;
        danhSach.push(r.cauHinh);
      }
    });
    var loi = [];
    (Array.isArray(ghiDe) ? ghiDe : []).forEach(function (c, i) {
      var r = chuanHoaMot(c);
      if (!r.cauHinh) {
        loi.push('mục ' + i + ': ' + r.loi.join('; '));
        return;
      }
      if (r.cauHinh.ma_dvhc in viTri) danhSach[viTri[r.cauHinh.ma_dvhc]] = r.cauHinh;
      else {
        viTri[r.cauHinh.ma_dvhc] = danhSach.length;
        danhSach.push(r.cauHinh);
      }
    });
    return { danhSach: danhSach, loi: loi };
  }

  // Lựa chọn đang lưu (S.opts.xa) → ma_dvhc. Nhận cả mã 5 số (bản mới) lẫn
  // 'np'/'vy' (bản cũ); không nhận ra thì về địa bàn mặc định.
  function maTuLuaChon(v) {
    var s = chuoi(v);
    if (s && /^\d{5}$/.test(s)) return s;
    return MA_TU_LUA_CHON_CU[s] || MA_MAC_DINH;
  }

  function timDiaBan(danhSach, luaChon) {
    var ma = maTuLuaChon(luaChon);
    var ds = danhSach && danhSach.length ? danhSach : MAC_DINH;
    for (var i = 0; i < ds.length; i++) if (ds[i].ma_dvhc === ma) return ds[i];
    for (var j = 0; j < ds.length; j++) if (ds[j].ma_dvhc === MA_MAC_DINH) return ds[j];
    return ds[0];
  }

  // Cấu hình địa bàn → bộ giá trị panel tự điền (thay XA_DEF hard-code cũ).
  function sangPanel(cfg) {
    cfg = cfg || {};
    var ng = cfg.nguon_goc || {};
    var th = cfg.thoi_han || {};
    return {
      maDvhc: cfg.ma_dvhc || '',
      ten: cfg.ten || '',
      phuong: cfg.ma_vbdlis || '',
      quyTrinh: cfg.quy_trinh || '',
      dieuKien: cfg.dieu_kien || '',
      nguonGoc: ng.dat_nn || '',
      datONguonGoc: ng.dat_o || '',
      thoiHan: th.dat_nn || '',
      datOThoiHan: th.dat_o || '',
      kieuChu: cfg.kieu_chu || '',
      mdsdDatO: cfg.mdsd_dat_o || '',
      cheDoBienNhan: (cfg.so_bien_nhan || {}).che_do || '',
      mauBienNhan: (cfg.so_bien_nhan || {}).mau || '',
    };
  }

  // Số biên nhận theo mẫu của địa bàn, chế độ thửa đầu.
  // Chế độ nối mọi thửa: dạng nối chính xác chưa được xác minh (câu hỏi chờ
  // Walter, issue #1080) nên trả null — giữ nguyên số trong dữ liệu, không tự đoán.
  function soBienNhanThuaDau(cfg, thuaDau) {
    if (!cfg || !thuaDau) return null;
    var sbn = cfg.so_bien_nhan || {};
    if (sbn.che_do !== 'thua_dau' || !sbn.mau) return null;
    var to = chuoi(thuaDau.soTo);
    var thua = chuoi(thuaDau.soThua);
    if (!to || !thua) return null;
    return sbn.mau
      .replace(/\{ma_dvhc\}/g, cfg.ma_dvhc || '')
      .replace(/\{to\}/g, to)
      .replace(/\{thua\}/g, thua);
  }

  // ---- mẫu tab "Trường" tách theo địa bàn (issue #1080) ----
  // Kho lưu trữ tbTpl/tbTplDel: bản cũ là một bảng phẳng {khóaMẫu: mẫu} dùng
  // chung mọi xã; bản mới bọc theo địa bàn {__theoDiaBan:1, theoDiaBan:{ma_dvhc:{…}}}
  // để sửa mẫu xã này không đè mẫu xã kia. Bảng phẳng cũ thuộc về địa bàn đang
  // chọn lúc nâng cấp (maCu) — đúng hành vi trước khi tách, không mất mẫu.
  function maAnToan(ma) {
    var m = chuoi(ma);
    return m && /^\d{5}$/.test(m) ? m : MA_MAC_DINH;
  }
  function laKhoTheoDiaBan(raw) {
    return !!(raw && typeof raw === 'object' && !Array.isArray(raw) && raw.__theoDiaBan === 1 &&
      raw.theoDiaBan && typeof raw.theoDiaBan === 'object' && !Array.isArray(raw.theoDiaBan));
  }
  // Bảng mẫu của một địa bàn từ giá trị kho (bản mới hoặc phẳng cũ).
  function mauCuaDiaBan(raw, ma, maCu) {
    var m = maAnToan(ma);
    if (laKhoTheoDiaBan(raw)) {
      var b = raw.theoDiaBan[m];
      return b && typeof b === 'object' && !Array.isArray(b) ? Object.assign({}, b) : {};
    }
    if (raw && typeof raw === 'object' && !Array.isArray(raw) && m === maAnToan(maCu)) return Object.assign({}, raw);
    return {};
  }
  // Giá trị kho mới sau khi ghi bảng mẫu của một địa bàn; địa bàn khác giữ nguyên.
  function khoMauCapNhat(raw, ma, mau, maCu) {
    var m = maAnToan(ma);
    var theo = {};
    if (laKhoTheoDiaBan(raw)) {
      Object.keys(raw.theoDiaBan).forEach(function (k) {
        if (/^\d{5}$/.test(k)) theo[k] = raw.theoDiaBan[k];
      });
    } else if (raw && typeof raw === 'object' && !Array.isArray(raw) && Object.keys(raw).length) {
      theo[maAnToan(maCu)] = Object.assign({}, raw);
    }
    theo[m] = mau && typeof mau === 'object' ? mau : {};
    return { __theoDiaBan: 1, theoDiaBan: theo };
  }
  // File xuất mẫu/sao lưu có ghi ma_dvhc thì chỉ nạp vào đúng địa bàn đó;
  // file cũ không ghi mã vẫn nạp như trước (không rõ của xã nào).
  function fileMauKhopDiaBan(j, ma) {
    var maFile = j && typeof j === 'object' ? chuoi(j.ma_dvhc) : null;
    return { khop: !maFile || maFile === maAnToan(ma), maFile: maFile };
  }

  var api = {
    MAC_DINH: MAC_DINH,
    MA_MAC_DINH: MA_MAC_DINH,
    CHE_DO_SO_BIEN_NHAN: CHE_DO_SO_BIEN_NHAN,
    KIEU_CHU: KIEU_CHU,
    MDSD_DAT_O: MDSD_DAT_O,
    chuanHoaMot: chuanHoaMot,
    gop: gop,
    maTuLuaChon: maTuLuaChon,
    timDiaBan: timDiaBan,
    sangPanel: sangPanel,
    soBienNhanThuaDau: soBienNhanThuaDau,
    laKhoTheoDiaBan: laKhoTheoDiaBan,
    mauCuaDiaBan: mauCuaDiaBan,
    khoMauCapNhat: khoMauCapNhat,
    fileMauKhopDiaBan: fileMauKhopDiaBan,
  };
  goc.VBDLIS_CAU_HINH = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof self !== 'undefined' ? self : globalThis);
