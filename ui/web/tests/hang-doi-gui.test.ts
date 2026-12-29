// Hàng đợi gửi ảnh bền của mục Hồ sơ trang Điện thoại (components/chup/hang-doi-gui.ts — 28/11/2026, CN-7). IndexedDB giả tự viết
// (chỉ phần mô-đun dùng: open / onupgradeneeded, transaction, put / get / getAll / delete); dữ liệu giữ trong IdbGia nên mở kho lần hai
// = tải lại trang.
import { afterEach, describe, expect, it } from 'vitest'
import { LoiApi } from '../src/api/client'
import { datNgonNgu } from '../src/ngon-ngu'
import {
  _datKhoCho, cauLoiCho, choGuiLai, CHO_GUI_MS, docQuaHan, donCho, donKhiDangNhap, guiHangDoi, HAN_CHO_MS, type KhoCho, kieuLoi, moKhoCho,
  type MucCho, type MucChoMoi, themCho, xoaHetCho,
} from '../src/components/chup/hang-doi-gui'

/* eslint-disable @typescript-eslint/no-explicit-any -- IndexedDB giả trong test: chỉ dựng đủ phần mã dùng, không theo kiểu DOM */
class IdbGia {
  cac = new Map<string, Map<number, unknown>>()
  moHong = false
  ghiHong = false
  open(ten: string) {
    const r: any = { result: null, error: null }
    queueMicrotask(() => {
      if (this.moHong) {
        r.error = new Error('SecurityError')
        r.onerror?.()
        return
      }
      const moi = !this.cac.has(ten)
      if (moi) this.cac.set(ten, new Map())
      const bang = this.cac.get(ten)!
      r.result = {
        objectStoreNames: { contains: () => !moi },
        createObjectStore: () => ({}),
        transaction: () => this.giaoDich(bang),
      }
      if (moi) r.onupgradeneeded?.()
      r.onsuccess?.()
    })
    return r
  }
  private giaoDich(bang: Map<number, unknown>) {
    const tx: any = { error: null }
    const yc = (f: () => unknown) => {
      const r: any = {}
      queueMicrotask(() => {
        try {
          r.result = f()
          queueMicrotask(() => tx.oncomplete?.())
        } catch (e) {
          tx.error = e
          queueMicrotask(() => tx.onerror?.())
        }
      })
      return r
    }
    tx.objectStore = () => ({
      put: (v: { id: number }) => yc(() => {
        if (this.ghiHong) throw new Error('QuotaExceededError')
        bang.set(v.id, structuredClone(v))
      }),
      get: (id: number) => yc(() => bang.get(id)),
      getAll: () => yc(() => [...bang.values()]),
      delete: (id: number) => yc(() => { bang.delete(id) }),
    })
    return tx
  }
}
const idbGia = () => new IdbGia() as unknown as IDBFactory & IdbGia

const BAY = 1_800_000_000_000
const anh = (chu: string) => new Blob([chu], { type: 'image/jpeg' })
const muc = (p: Partial<MucChoMoi> = {}): MucChoMoi =>
  ({ nguoi: 'a@gmail.com', diaBan: 5, hoSo: 7, nhan: 'AA 1', loai: 'GCN', op: 'op-1', thay: null, anh: anh('x'), tao: BAY, ...p })
const loi = (status: number, ma = 'loi', cau = 'Lỗi') => new LoiApi(status, ma, cau)

afterEach(() => { _datKhoCho(null); datNgonNgu('vi') })

describe('câu lỗi ảnh chờ theo ngôn ngữ (#1046 đợt 145)', () => {
  it('lỗi dừng lưu kèm mã/trạng thái/câu gốc: đổi ngôn ngữ sau đó vẫn hiện đúng bản dịch; bản ghi cũ giữ câu đã lưu', async () => {
    const kho = await moKhoCho(idbGia())
    await themCho(kho, muc({ op: 'a1' }), BAY)
    await themCho(kho, muc({ op: 'a2', hoSo: 8 }), BAY)
    const guiThu = async (m: MucCho) => {
      if (m.op === 'a1') throw loi(409, 'khong_dang_chup', 'Hồ sơ đã hủy — chụp hồ sơ mới.')
      throw new Error('hỏng phía trình duyệt')
    }
    await guiHangDoi(kho, 'a@gmail.com', guiThu)
    const ds = await kho.tatCa()
    expect(ds.map(m => cauLoiCho(m))).toEqual(['Hồ sơ đã hủy — chụp hồ sơ mới.', 'Không gửi được ảnh này.'])
    datNgonNgu('en')
    expect(ds.map(m => cauLoiCho(m))).toEqual(['This dossier is no longer being photographed.', 'Could not send this photo.'])
    // bản ghi cũ (chỉ có câu đã lưu, không mã) hiện nguyên văn; không lỗi → rỗng
    expect(cauLoiCho({ loi: 'câu cũ' })).toBe('câu cũ')
    expect(cauLoiCho({})).toBe('')
    // Thử lại bỏ lỗi thì bỏ cả chi tiết mã
    await kho.datLoi(ds[0]!.id, undefined)
    const sau = (await kho.tatCa())[0]!
    expect([sau.loi, sau.loiMa, sau.loiStatus, sau.loiGoc]).toEqual([undefined, undefined, undefined, undefined])
  })
})

describe('hàng đợi gửi ảnh', () => {
  it('thêm → lỗi tạm thì còn trong hàng → tải lại trang vẫn còn → có mạng gửi đúng thứ tự, đúng op', async () => {
    const idb = idbGia()
    const kho = await moKhoCho(idb)
    expect(kho.ben).toBe(true)
    await themCho(kho, muc({ op: 'op-1', anh: anh('trang 1') }), BAY)
    await themCho(kho, muc({ op: 'op-2', anh: anh('trang 2'), thay: 41 }), BAY)                 // cùng mili giây: id vẫn tăng
    await themCho(kho, muc({ op: 'op-3', hoSo: 8 }), BAY - 5000)                            // đồng hồ lùi: vẫn xếp sau
    const ds0 = await kho.tatCa()
    expect(ds0.map(m => m.op)).toEqual(['op-1', 'op-2', 'op-3'])
    expect(ds0[1]!.thay).toBe(41)
    expect(await ds0[0]!.anh.text()).toBe('trang 1')
    // mất mạng ở ảnh đầu: dừng lượt, không đụng ảnh nào
    const gui: string[] = []
    let mang = false
    const guiThu = async (m: MucCho) => {
      gui.push(m.op)
      if (!mang) throw loi(0, 'mat_ket_noi_trung_tam')
    }
    const kq1 = await guiHangDoi(kho, 'a@gmail.com', guiThu)
    expect(kq1.tam?.status).toBe(0)
    expect(kq1.daGui).toEqual([])
    expect(gui).toEqual(['op-1'])
    // tải lại trang: mở kho mới trên cùng IndexedDB → vẫn đủ ba ảnh, đúng thứ tự
    const kho2 = await moKhoCho(idb)
    expect((await kho2.tatCa()).map(m => m.op)).toEqual(['op-1', 'op-2', 'op-3'])
    // có mạng: gửi lại op-1 (cùng op), rồi op-2, op-3; gửi xong thì xóa
    mang = true
    const kq2 = await guiHangDoi(kho2, 'a@gmail.com', guiThu)
    expect(gui).toEqual(['op-1', 'op-1', 'op-2', 'op-3'])
    expect(kq2.daGui.map(m => m.op)).toEqual(['op-1', 'op-2', 'op-3'])
    expect(await kho2.tatCa()).toEqual([])
    expect(await (await moKhoCho(idb)).tatCa()).toEqual([])
  })

  it('lỗi vĩnh viễn dừng đúng ảnh: ảnh sau của cùng hồ sơ chờ, hồ sơ khác vẫn gửi; Thử lại / Bỏ', async () => {
    const kho = await moKhoCho(idbGia())
    await themCho(kho, muc({ op: 'a1' }), BAY)
    await themCho(kho, muc({ op: 'a2' }), BAY)
    await themCho(kho, muc({ op: 'b1', hoSo: 8 }), BAY)
    const gui: string[] = []
    let huy = true
    const guiThu = async (m: MucCho) => {
      gui.push(m.op)
      if (m.op === 'a1' && huy) throw loi(409, 'khong_dang_chup', 'Hồ sơ đã hủy — chụp hồ sơ mới.')
    }
    const kq = await guiHangDoi(kho, 'a@gmail.com', guiThu)
    expect(gui).toEqual(['a1', 'b1'])                                 // a2 chờ sau a1 (giữ thứ tự trang), không gửi lặp a1
    expect(kq.dung.map(d => [d.m.op, d.loi])).toEqual([['a1', 'Hồ sơ đã hủy — chụp hồ sơ mới.']])
    expect((await kho.tatCa()).map(m => [m.op, m.loi])).toEqual([['a1', 'Hồ sơ đã hủy — chụp hồ sơ mới.'], ['a2', undefined]])
    // lượt sau (nhịp, có mạng lại): ảnh dừng không tự gửi
    await guiHangDoi(kho, 'a@gmail.com', guiThu)
    expect(gui).toEqual(['a1', 'b1'])
    // Thử lại: bỏ lỗi → gửi a1 rồi a2
    huy = false
    const a1 = (await kho.tatCa())[0]!
    await kho.datLoi(a1.id, undefined)
    await guiHangDoi(kho, 'a@gmail.com', guiThu)
    expect(gui).toEqual(['a1', 'b1', 'a1', 'a2'])
    expect(await kho.tatCa()).toEqual([])
    // Bỏ: ảnh dừng xóa khỏi hàng, ảnh sau của hồ sơ đó gửi tiếp
    huy = true
    await themCho(kho, muc({ op: 'a1' }), BAY)
    await themCho(kho, muc({ op: 'a3' }), BAY)
    await guiHangDoi(kho, 'a@gmail.com', guiThu)
    await kho.xoa((await kho.tatCa())[0]!.id)
    await guiHangDoi(kho, 'a@gmail.com', guiThu)
    expect(gui.slice(-2)).toEqual(['a1', 'a3'])
    expect(await kho.tatCa()).toEqual([])
  })

  it('hết phiên (401) dừng cả lượt và giữ ảnh; chỉ gửi ảnh của người đang đăng nhập', async () => {
    const kho = await moKhoCho(idbGia())
    await themCho(kho, muc({ op: 'b', nguoi: 'b@gmail.com' }), BAY)
    await themCho(kho, muc({ op: 'a1' }), BAY)
    await themCho(kho, muc({ op: 'a2' }), BAY)
    const gui: string[] = []
    const kq = await guiHangDoi(kho, 'a@gmail.com', async m => {
      gui.push(m.op)
      throw loi(401, 'chua_dang_nhap')
    })
    expect(kq.hetPhien).toBe(true)
    expect(gui).toEqual(['a1'])
    expect(await kho.tatCa()).toHaveLength(3)
  })

  it('trang mở liền quá hạn lưu: lượt gửi lại (hẹn giờ / online) bỏ ảnh quá hạn, không gửi; ảnh còn hạn vẫn gửi', async () => {
    const kho = await moKhoCho(idbGia())
    await themCho(kho, muc({ op: 'cu', tao: BAY }), BAY)
    await themCho(kho, muc({ op: 'moi', tao: BAY + HAN_CHO_MS }), BAY + HAN_CHO_MS)
    await themCho(kho, muc({ op: 'b', nguoi: 'b@gmail.com', tao: BAY }), BAY)
    docQuaHan()
    const gui: string[] = []
    // một ngày sau lúc chụp ảnh đầu (+1 ms): lần mở trang đã qua, chỉ còn lượt gửi lại theo hẹn giờ
    const kq = await guiHangDoi(kho, 'a@gmail.com', async m => { gui.push(m.op) }, undefined, () => BAY + HAN_CHO_MS + 1)
    expect(gui).toEqual(['moi'])
    expect(kq.daGui.map(m => m.op)).toEqual(['moi'])
    expect(docQuaHan()).toBe(1)
    expect((await kho.tatCa()).map(m => m.op)).toEqual(['b'])            // ảnh của người khác không do lượt gửi này dọn
  })

  it('dọn: ảnh người khác, ảnh quá hạn (đếm để báo), đăng nhập người khác, đăng xuất xóa hết', async () => {
    const idb = idbGia()
    const kho = await moKhoCho(idb)
    await themCho(kho, muc({ op: 'a-cu', tao: BAY - HAN_CHO_MS - 1 }), BAY)
    await themCho(kho, muc({ op: 'a-moi', tao: BAY - HAN_CHO_MS + 60_000 }), BAY)
    await themCho(kho, muc({ op: 'b', nguoi: 'b@gmail.com' }), BAY)
    expect(await donCho(kho, 'a@gmail.com', BAY)).toBe(1)
    expect(docQuaHan()).toBe(1)
    expect(docQuaHan()).toBe(0)
    expect((await kho.tatCa()).map(m => m.op)).toEqual(['a-moi'])    // ảnh của B không còn trên máy
    // người khác đăng nhập (api/web.ts datPhienWeb) → ảnh của A bị bỏ, kể cả sau khi tải lại trang
    _datKhoCho(kho)
    await donKhiDangNhap('b@gmail.com')
    expect(await (await moKhoCho(idb)).tatCa()).toEqual([])
    // Đăng xuất: bỏ hết
    await themCho(kho, muc({ op: 'b1', nguoi: 'b@gmail.com' }), BAY)
    await xoaHetCho()
    expect(await (await moKhoCho(idb)).tatCa()).toEqual([])
  })

  it('IndexedDB hỏng → lùi về bộ nhớ (ben false), vẫn gửi được', async () => {
    const khongCo = await moKhoCho(undefined)
    expect(khongCo.ben).toBe(false)
    const moHong = idbGia()
    moHong.moHong = true
    const k1 = await moKhoCho(moHong)
    expect(k1.ben).toBe(false)
    await themCho(k1, muc({ op: 'x' }), BAY)
    const gui: string[] = []
    await guiHangDoi(k1, 'a@gmail.com', async m => { gui.push(m.op) })
    expect(gui).toEqual(['x'])
    // ghi hỏng giữa chừng (hết chỗ): ảnh cũ vẫn trong IndexedDB, ảnh mới vào bộ nhớ, thứ tự giữ nguyên
    const idb = idbGia()
    const k2: KhoCho = await moKhoCho(idb)
    await themCho(k2, muc({ op: 'ben' }), BAY)
    idb.ghiHong = true
    await themCho(k2, muc({ op: 'nho' }), BAY)
    expect(k2.ben).toBe(false)
    expect((await k2.tatCa()).map(m => m.op)).toEqual(['ben', 'nho'])
    expect((await (await moKhoCho(idb)).tatCa()).map(m => m.op)).toEqual(['ben'])
  })

  it('loại lỗi và nhịp gửi lại giãn dần, theo Retry-After', () => {
    expect([0, 408, 429, 502, 503, 504].map(s => kieuLoi(loi(s)))).toEqual(Array(6).fill('tam'))
    expect(kieuLoi(loi(401))).toBe('het_phien')
    expect([400, 403, 404, 409, 413, 422, 500].map(s => kieuLoi(loi(s)))).toEqual(Array(7).fill('dung'))
    expect(kieuLoi(new TypeError('x'))).toBe('dung')
    expect([1, 2, 3, 4, 5, 9].map(n => choGuiLai(n))).toEqual([...CHO_GUI_MS, CHO_GUI_MS.at(-1)])
    expect(choGuiLai(1, 30)).toBe(30_000)                                // 503 qua_tai Retry-After: 30
    expect(choGuiLai(1, 99_999)).toBe(5 * 60_000)                        // trần
  })
})
