// Test cấu hình địa bàn của extension (Giai đoạn 3, issue #1080).
// Chạy: node --test tools/vbdlis-dien-nhanh/tests/cau-hinh-dia-ban.test.js
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const CH = require('../extension/cau-hinh-dia-ban.js');
const camLy = CH.timDiaBan(CH.MAC_DINH, '07519');
const vietYen = CH.timDiaBan(CH.MAC_DINH, '07777');

test('mặc định có Cẩm Lý + Việt Yên, mặc định chọn Cẩm Lý như bản 1.0.0', () => {
  assert.deepEqual(CH.MAC_DINH.map((c) => c.ma_dvhc), ['07519', '07777']);
  assert.equal(CH.timDiaBan(CH.MAC_DINH, undefined).ma_dvhc, '07519');
  assert.equal(CH.timDiaBan(CH.MAC_DINH, '99999').ma_dvhc, '07519');
});

test('lựa chọn cũ np/vy vẫn nhận, mã 5 số nhận thẳng', () => {
  assert.equal(CH.maTuLuaChon('np'), '07519');
  assert.equal(CH.maTuLuaChon('vy'), '07777');
  assert.equal(CH.maTuLuaChon('07777'), '07777');
  assert.equal(CH.timDiaBan(CH.MAC_DINH, 'vy').ten, 'Phường Việt Yên');
});

test('sangPanel Cẩm Lý khớp giá trị hard-code XA_DEF.np của bản 1.0.0', () => {
  assert.deepEqual(CH.sangPanel(camLy), {
    maDvhc: '07519',
    ten: 'Xã Cẩm Lý',
    phuong: '7519',
    quyTrinh: 'BNI_XA_KH2959_DK_KCG',
    dieuKien: '3',
    nguonGoc: '3',
    datONguonGoc: '2',
    thoiHan: 'năm 2076',
    datOThoiHan: 'Lâu dài',
    kieuChu: 'ho_gia_dinh_chu_ho',
    mdsdDatO: 'giu_ont',
    cheDoBienNhan: 'thua_dau',
    mauBienNhan: 'KH2959.{ma_dvhc}.{to}.{thua}',
  });
});

test('sangPanel Việt Yên khớp XA_DEF.vy của bản 1.0.0', () => {
  const x = CH.sangPanel(vietYen);
  assert.equal(x.phuong, 'Phường Việt Yên (Phường Bích Động - Thị xã Việt Yên cũ)');
  assert.equal(x.quyTrinh, 'XA_KH2959');
  assert.equal(x.dieuKien, 'Chưa đủ điều kiện cấp giấy');
  assert.equal(x.nguonGoc, 'Công nhận QSDĐ như giao đất không thu tiền sử dụng đất');
  assert.equal(x.datONguonGoc, 'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất');
  assert.equal(x.thoiHan, '50 năm');
  assert.equal(x.kieuChu, 'ca_nhan');
  assert.equal(x.mdsdDatO, 'doi_odt');
  assert.equal(x.cheDoBienNhan, 'noi_moi_thua');
});

test('số biên nhận thửa đầu theo mẫu địa bàn; nối mọi thửa chưa xác minh thì null', () => {
  assert.equal(CH.soBienNhanThuaDau(camLy, { soTo: '12', soThua: '34' }), 'KH2959.07519.12.34');
  assert.equal(CH.soBienNhanThuaDau(camLy, { soTo: '', soThua: '34' }), null);
  // Dạng nối mọi thửa của Việt Yên chưa được xác minh (issue #1080) — không tự đoán.
  assert.equal(CH.soBienNhanThuaDau(vietYen, { soTo: '12', soThua: '34' }), null);
});

test('chuanHoaMot chặn mã sai / enum sai, giữ nguyên cấu hình hợp lệ', () => {
  assert.equal(CH.chuanHoaMot({ ma_dvhc: '7519', ten: 'X' }).cauHinh, null);
  assert.equal(CH.chuanHoaMot({ ma_dvhc: '01234', ten: 'X', kieu_chu: 'la' }).cauHinh, null);
  assert.equal(CH.chuanHoaMot({ ma_dvhc: '01234', ten: 'X', so_bien_nhan: { che_do: 'la' } }).cauHinh, null);
  const ok = CH.chuanHoaMot({ ma_dvhc: '01234', ten: 'Xã Mẫu', quy_trinh: 'QT' });
  assert.equal(ok.cauHinh.ma_dvhc, '01234');
  assert.deepEqual(ok.loi, []);
});

test('chuanHoaMot khớp lược đồ máy chủ: trường lạ / ngày giả / phiên bản / ép kiểu', () => {
  const base = { ma_dvhc: '01234', ten: 'Xã Mẫu' };
  assert.equal(CH.chuanHoaMot({ ...base, truong_la: 1 }).cauHinh, null);
  assert.equal(CH.chuanHoaMot({ ...base, nguon_goc: { dat_nn: '3', la: 'x' } }).cauHinh, null);
  assert.equal(CH.chuanHoaMot({ ...base, so_bien_nhan: { mau: 'M', la: 1 } }).cauHinh, null);
  assert.equal(CH.chuanHoaMot({ ...base, ngay_kiem_lai: '2026-13-40' }).cauHinh, null);
  assert.equal(CH.chuanHoaMot({ ...base, ngay_kiem_lai: '2026-02-30' }).cauHinh, null);
  assert.ok(CH.chuanHoaMot({ ...base, ngay_kiem_lai: '2024-02-29' }).cauHinh);
  assert.equal(CH.chuanHoaMot({ ...base, phien_ban_cau_hinh: -1 }).cauHinh, null);
  assert.equal(CH.chuanHoaMot({ ...base, phien_ban_cau_hinh: 1.5 }).cauHinh, null);
  assert.equal(CH.chuanHoaMot({ ...base, phien_ban_cau_hinh: '5' }).cauHinh, null);
  assert.equal(CH.chuanHoaMot({ ...base, ma_vbdlis: 7519 }).cauHinh, null);
  assert.equal(CH.chuanHoaMot({ ...base, ghi_chu_kiem_lai: [1] }).cauHinh, null);
  assert.equal(CH.chuanHoaMot({ ...base, nguon_goc: '3' }).cauHinh, null);
});

test('gop: ghi đè theo ma_dvhc, thêm xã mới, mục hỏng bị bỏ qua kèm lỗi', () => {
  const { danhSach, loi } = CH.gop(CH.MAC_DINH, [
    { ...camLy, thoi_han: { dat_nn: 'năm 2080', dat_o: 'Lâu dài' } },
    { ma_dvhc: '01234', ten: 'Xã Mẫu', kieu_chu: 'ca_nhan', mdsd_dat_o: 'giu_ont' },
    { ma_dvhc: 'sai', ten: 'Hỏng' },
  ]);
  assert.equal(danhSach.length, 3);
  assert.equal(CH.timDiaBan(danhSach, '07519').thoi_han.dat_nn, 'năm 2080');
  assert.equal(CH.timDiaBan(danhSach, '01234').ten, 'Xã Mẫu');
  assert.equal(loi.length, 1);
});

test('MAC_DINH khớp mẫu gieo sẵn phía máy chủ (trung_tam/vbdlis_cau_hinh.py)', () => {
  const py = fs.readFileSync(path.join(__dirname, '../../../trung_tam/vbdlis_cau_hinh.py'), 'utf8');
  for (const cfg of CH.MAC_DINH) {
    for (const v of [cfg.ma_dvhc, cfg.ma_vbdlis, cfg.ten, cfg.quy_trinh, cfg.dieu_kien,
      cfg.nguon_goc.dat_nn, cfg.nguon_goc.dat_o, cfg.thoi_han.dat_nn, cfg.thoi_han.dat_o,
      cfg.so_bien_nhan.mau, cfg.so_bien_nhan.che_do, cfg.kieu_chu, cfg.mdsd_dat_o]) {
      assert.ok(py.includes(v), `máy chủ thiếu giá trị ${JSON.stringify(v)} của ${cfg.ten}`);
    }
  }
});

test('mẫu tab Trường tách theo địa bàn: ghi xã này không đè xã kia, bảng phẳng cũ thuộc địa bàn đang chọn', () => {
  const mauCL = { chu: { key: 'chu', items: [] } };
  const mauVY = { chu: { key: 'chu', items: [{ label: 'x' }] } };
  // kho phẳng cũ (trước 1.2.0) đang chọn Cẩm Lý → mẫu thuộc Cẩm Lý, Việt Yên trống
  assert.deepEqual(CH.mauCuaDiaBan(mauCL, '07519', '07519'), mauCL);
  assert.deepEqual(CH.mauCuaDiaBan(mauCL, '07777', '07519'), {});
  // ghi mẫu Việt Yên: Cẩm Lý giữ nguyên; ghi tiếp Cẩm Lý: Việt Yên giữ nguyên
  let kho = CH.khoMauCapNhat(mauCL, '07777', mauVY, '07519');
  assert.equal(CH.laKhoTheoDiaBan(kho), true);
  assert.deepEqual(CH.mauCuaDiaBan(kho, '07519', '07519'), mauCL);
  assert.deepEqual(CH.mauCuaDiaBan(kho, '07777', '07519'), mauVY);
  kho = CH.khoMauCapNhat(kho, '07519', {}, '07519');
  assert.deepEqual(CH.mauCuaDiaBan(kho, '07519', '07519'), {});
  assert.deepEqual(CH.mauCuaDiaBan(kho, '07777', '07519'), mauVY);
  // kho rỗng/hỏng/mã lạ không vỡ, mã lạ về mặc định Cẩm Lý
  assert.deepEqual(CH.mauCuaDiaBan(null, '07777', '07519'), {});
  assert.deepEqual(CH.mauCuaDiaBan(kho, '__proto__', '07519'), {});
  assert.deepEqual(CH.mauCuaDiaBan(CH.khoMauCapNhat(null, '__proto__', mauCL, '07519'), '07519', '07519'), mauCL);
});

test('file mẫu có ma_dvhc chỉ khớp đúng địa bàn; file cũ không mã vẫn nạp', () => {
  assert.deepEqual(CH.fileMauKhopDiaBan({ ma_dvhc: '07777' }, '07519'), { khop: false, maFile: '07777' });
  assert.deepEqual(CH.fileMauKhopDiaBan({ ma_dvhc: '07519' }, '07519'), { khop: true, maFile: '07519' });
  assert.deepEqual(CH.fileMauKhopDiaBan({}, '07519'), { khop: true, maFile: null });
  assert.deepEqual(CH.fileMauKhopDiaBan(null, '07519'), { khop: true, maFile: null });
});

test('panel không còn XA_DEF/isNP, manifest khớp PANEL_VERSION 1.2.0', () => {
  const panel = fs.readFileSync(path.join(__dirname, '../extension/panel.js'), 'utf8');
  assert.ok(!panel.includes('XA_DEF'));
  assert.ok(!/const isNP/.test(panel));
  assert.ok(panel.includes("PANEL_VERSION = 'CL-1.2.0'"));
  assert.ok(panel.includes('tplGhiKho'));
  const manifest = JSON.parse(fs.readFileSync(path.join(__dirname, '../extension/manifest.json'), 'utf8'));
  assert.equal(manifest.version, '1.2.0');
  assert.equal(manifest.name, 'VBDLIS Điền Nhanh');
  const bg = fs.readFileSync(path.join(__dirname, '../extension/background.js'), 'utf8');
  assert.equal(bg.split("files: ['cau-hinh-dia-ban.js', 'panel.js']").length - 1, 2);
});
