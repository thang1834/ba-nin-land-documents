// Test khử HTML bộ ghi thao tác (CodeQL js/bad-tag-filter +
// js/incomplete-multi-character-sanitization ở recorder.js).
// Chạy: node --test tools/vbdlis-dien-nhanh/tests/recorder-sanitize.test.js
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');

const SAN = require('../extension/recorder-sanitize.js');

test('bỏ script/style/svg/comment, giữ cấu trúc còn lại', () => {
  const out = SAN.sanitizeHtml(
    '<div class="x"><script>alert(1)</script><style>.a{}</style>' +
      '<svg><path d="M0"/></svg><!-- ghi chú --><span>Chào</span></div>'
  );
  assert.equal(out, '<div class="x"><svg/><span>Chào</span></div>');
});

test('thẻ lồng ghép lại sau một lượt xóa vẫn bị bỏ (lặp tới ổn định)', () => {
  for (const h of [
    '<scr<script>ipt>alert(1)</script>',
    '<script<script>>alert(1)</script>',
    '<<script>script>alert(1)<</script>/script>',
    '<sty<style>le>.a{}</style>',
  ]) {
    const out = SAN.sanitizeHtml(h);
    assert.ok(!/<\s*(script|style)\b/i.test(out), `${h} -> ${out}`);
    assert.ok(!out.includes('alert(1)') || !/<script/i.test(out), `${h} -> ${out}`);
  }
});

test('thẻ script/style/comment chưa đóng bị cắt tới cuối', () => {
  assert.equal(SAN.sanitizeHtml('<p>a</p><script>alert(1)'), '<p>a</p>');
  assert.equal(SAN.sanitizeHtml('<p>a</p><style>.a{'), '<p>a</p>');
  assert.equal(SAN.sanitizeHtml('<p>a</p><!-- chưa đóng'), '<p>a</p>');
  assert.equal(SAN.sanitizeHtml('<SCRIPT SRC="x.js">'), '');
});

test('bỏ thuộc tính sự kiện và URL javascript:', () => {
  const out = SAN.sanitizeHtml(
    '<button onclick="evil()" onmouseover=\'evil()\'>Bấm</button>' +
      '<a href="javascript:evil()">x</a><a href="https://example.com">y</a>'
  );
  assert.ok(!/on\w+\s*=/i.test(out), out);
  assert.ok(!/javascript:/i.test(out), out);
  assert.ok(out.includes('href="https://example.com"'), out);
});

test('bỏ value ô mật khẩu/mã một lần, giữ value ô thường', () => {
  const out = SAN.sanitizeHtml(
    '<input type="password" value="bi-mat"><input autocomplete="one-time-code" value="123456">' +
      '<input type="text" value="Nguyen Van A">'
  );
  assert.ok(!out.includes('bi-mat'), out);
  assert.ok(!out.includes('123456'), out);
  assert.ok(out.includes('value="Nguyen Van A"'), out);
});

test('che số dài và cắt data URI / thuộc tính quá dài như trước', () => {
  const out = SAN.sanitizeHtml(
    `<span>0912 345 678</span><img src="data:image/png;base64,${'A'.repeat(80)}">`
  );
  assert.ok(!out.includes('0912 345 678'), out);
  assert.ok(out.includes('src="data:…"'), out);
  assert.equal(SAN.mask('CCCD 012345678901'), 'CCCD 012•••••••01');
});
