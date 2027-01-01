import os
import sys
import unittest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from flask import Flask
from spaapp import app as real_app, db
from spaapp import dao
from spaapp.models import (
    CauHinhHeThong,
    DichVu,
    HinhThucDat,
    KhachHang,
    KyThuatVien,
    LeTan,
    LichHen,
    ThongBaoLichHen,
    TrangThaiLichHen,
    VaiTro,
    init_booking_data,
)


def _reset_app_for_sqlite():
    """Rebind the existing spaapp Flask app + SQLAlchemy extension to an isolated in-memory SQLite DB for tests."""
    real_app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        AUTO_INIT_BOOKING_DB=False,
        MAIL_SUPPRESS_SEND=True,
        SECRET_KEY="TEST_SECRET_KEY",
    )
    # Dispose any pre-created engine bound to MySQL and re-register with SQLite URI.
    if "sqlalchemy" in real_app.extensions:
        ext = real_app.extensions.pop("sqlalchemy")
        for engine in getattr(ext, "_app_engines", {}).get(real_app, {}).values():
            engine.dispose()
    db.init_app(real_app)

    # Ensure blueprints are registered via spaapp.index
    import spaapp.index  # noqa: F401
    return real_app


class BookingSystemTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _reset_app_for_sqlite()

    def setUp(self):
        self.app.config["MAIL_SUPPRESS_SEND"] = True
        self.app.config.pop("MAIL_USERNAME", None)
        self.app.config.pop("MAIL_PASSWORD", None)
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.drop_all()
        init_booking_data()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def _login(self, username, password="123456"):
        return self.client.post(
            "/login",
            data={"ten_dang_nhap": username, "mat_khau": password},
            follow_redirects=False,
        )

    def _future_dt(self, days=2, hour=10, minute=0):
        base = datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0)
        return base + timedelta(days=days)

    def test_existing_homepage_services_intact(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("DV01", html)
        self.assertIn("Massage mặt thư giãn", html)

        resp_search = self.client.get("/?kw=IPL")
        self.assertEqual(resp_search.status_code, 200)
        self.assertIn("DV07", resp_search.get_data(as_text=True))

    def test_auth_register_login_change_password_and_guest_link(self):
        # Guest quick booking first
        future_str = self._future_dt(days=3, hour=9, minute=0).strftime("%Y-%m-%dT%H:%M")
        dv1 = DichVu.query.filter_by(dich_vu_id="DV01").first()
        resp_quick = self.client.post(
            "/booking/quick",
            data={
                "ten_khach": "Khách Mới",
                "sdt": "0988777666",
                "email": "khachmoi@example.com",
                "dich_vu": str(dv1.id),
                "thoi_gian": future_str,
                "ghi_chu": "Da nhạy cảm",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp_quick.status_code, 200)
        self.assertIn("LH0001", resp_quick.get_data(as_text=True))

        # Register using same phone -> claims existing guest profile & bookings
        resp_reg = self.client.post(
            "/register",
            data={
                "ho_ten": "Khách Mới Đã ĐK",
                "sdt": "0988777666",
                "email": "khachmoi@example.com",
                "ten_dang_nhap": "khachmoi",
                "mat_khau": "abcd1234",
                "xac_nhan_mat_khau": "abcd1234",
            },
            follow_redirects=False,
        )
        self.assertEqual(resp_reg.status_code, 302)

        resp_mine = self.client.get("/my-appointments")
        self.assertEqual(resp_mine.status_code, 200)
        self.assertIn("LH0001", resp_mine.get_data(as_text=True))

        # Change password
        resp_pw = self.client.post(
            "/change-password",
            data={
                "mat_khau_cu": "abcd1234",
                "mat_khau_moi": "newpass99",
                "xac_nhan_mat_khau": "newpass99",
            },
            follow_redirects=False,
        )
        self.assertEqual(resp_pw.status_code, 302)

        self.client.get("/logout")
        bad_login = self._login("khachmoi", "abcd1234")
        self.assertEqual(bad_login.status_code, 400)
        good_login = self._login("khachmoi", "newpass99")
        self.assertEqual(good_login.status_code, 302)

    def test_online_booking_multi_service_view_and_cancel(self):
        # /my-appointments requires login
        anon_resp = self.client.get("/my-appointments", follow_redirects=False)
        self.assertEqual(anon_resp.status_code, 302)
        self.assertIn("/login", anon_resp.location)

        self._login("khachhang")
        dv1 = DichVu.query.filter_by(dich_vu_id="DV01").first()  # 45m, 300k
        dv5 = DichVu.query.filter_by(dich_vu_id="DV05").first()  # 60m, 450k
        start_dt = self._future_dt(days=2, hour=14, minute=0)

        resp_book = self.client.post(
            "/booking",
            data={
                "service_ids": [str(dv1.id), str(dv5.id)],
                "thoi_gian": start_dt.strftime("%Y-%m-%dT%H:%M"),
                "ghi_chu": "Làm nhẹ tay",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp_book.status_code, 200)
        html = resp_book.get_data(as_text=True)
        self.assertIn("LH0001", html)
        self.assertIn("105 phút", html)
        self.assertIn("750,000đ", html)

        lh = LichHen.query.filter_by(ma_lich_hen="LH0001").first()
        self.assertEqual(lh.hinh_thuc_dat, HinhThucDat.TRUC_TUYEN)
        self.assertEqual(lh.trang_thai, TrangThaiLichHen.CHO_XAC_NHAN)
        self.assertEqual(lh.ket_thuc, start_dt + timedelta(minutes=105))

        # Cannot book in the past
        past_resp = self.client.post(
            "/booking",
            data={
                "service_ids": [str(dv1.id)],
                "thoi_gian": (datetime.now() - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
            },
        )
        self.assertEqual(past_resp.status_code, 400)

        # Cancel appointment
        cancel_resp = self.client.post(
            f"/appointments/{lh.id}/cancel",
            data={"ly_do": "Bận việc đột xuất"},
            follow_redirects=True,
        )
        self.assertEqual(cancel_resp.status_code, 200)
        db.session.refresh(lh)
        self.assertEqual(lh.trang_thai, TrangThaiLichHen.DA_HUY)

    def test_time_conflict_and_daily_guest_limit_and_confirmation_email(self):
        dv5 = DichVu.query.filter_by(dich_vu_id="DV05").first()  # 60 mins
        ktv1 = KyThuatVien.query.filter_by(ten_dang_nhap="ktv1").first()
        letan = LeTan.query.filter_by(ten_dang_nhap="letan").first()
        kh = KhachHang.query.filter_by(ten_dang_nhap="khachhang").first()

        day_start = self._future_dt(days=4, hour=8, minute=0)

        # Create 5 non-overlapping appointments and assign all 5 to ktv1
        created = []
        for idx in range(5):
            slot = day_start + timedelta(minutes=idx * 60)  # 08:00, 09:00, 10:00, 11:00, 12:00 (exact back-to-back!)
            lh, err = dao.create_appointment(
                khach_hang=kh,
                service_ids=[dv5.id],
                bat_dau=slot,
                hinh_thuc_dat=HinhThucDat.TRUC_TUYEN,
            )
            self.assertIsNone(err)
            confirmed, c_err = dao.confirm_appointment(lh.id, ktv_id=ktv1.id, le_tan=letan)
            self.assertIsNone(c_err)
            self.assertEqual(confirmed.trang_thai, TrangThaiLichHen.DA_XAC_NHAN)
            created.append(confirmed)

        # Check notifications created (HE_THONG + EMAIL)
        self.assertEqual(ThongBaoLichHen.query.filter_by(lich_hen_id=created[0].id).count(), 2)

        # Overlapping slot with 09:30 - 10:30 on another KTV? First test time overlap on ktv1 on next day
        next_day = self._future_dt(days=5, hour=10, minute=0)
        lh_a, _ = dao.create_appointment(kh, [dv5.id], next_day)
        lh_b, _ = dao.create_appointment(kh, [dv5.id], next_day + timedelta(minutes=30))
        _, err_a = dao.confirm_appointment(lh_a.id, ktv_id=ktv1.id, le_tan=letan)
        self.assertIsNone(err_a)
        _, err_overlap = dao.assign_technician_to_appointment(lh_b.id, ktv1.id, le_tan=letan)
        self.assertIsNotNone(err_overlap)
        self.assertIn("trùng giờ", err_overlap)

        # 6th non-overlapping slot on day 4 must fail daily guest limit (5/5)
        sixth_slot = day_start + timedelta(hours=6)  # 14:00 - 15:00
        lh_6, _ = dao.create_appointment(kh, [dv5.id], sixth_slot)
        _, err_limit = dao.confirm_appointment(lh_6.id, ktv_id=ktv1.id, le_tan=letan)
        self.assertIsNotNone(err_limit)
        self.assertIn("giới hạn", err_limit)

        # Cancel one of the 5 appointments -> now 4/5 active -> 6th appointment succeeds!
        _, cancel_err = dao.cancel_appointment(created[0].id, actor_user=letan, ly_do="Khách đổi lịch")
        self.assertIsNone(cancel_err)
        confirmed_6, err_6_after = dao.confirm_appointment(lh_6.id, ktv_id=ktv1.id, le_tan=letan)
        self.assertIsNone(err_6_after)
        self.assertEqual(confirmed_6.trang_thai, TrangThaiLichHen.DA_XAC_NHAN)

    def test_reception_walkin_adjust_reject_and_smtp_mock(self):
        # Customer forbidden from reception routes
        self._login("khachhang")
        self.assertEqual(self.client.get("/reception/appointments").status_code, 403)
        self.client.get("/logout")

        # Receptionist creates walk-in booking and auto-confirms with SMTP configured (mocked)
        self._login("letan")
        dv1 = DichVu.query.filter_by(dich_vu_id="DV01").first()
        dv2 = DichVu.query.filter_by(dich_vu_id="DV02").first()
        ktv2 = KyThuatVien.query.filter_by(ten_dang_nhap="ktv2").first()
        slot = self._future_dt(days=2, hour=15, minute=0)

        self.app.config.update(
            MAIL_SUPPRESS_SEND=False,
            MAIL_USERNAME="spa@gmail.com",
            MAIL_PASSWORD="app-password",
        )
        mock_smtp = MagicMock()
        with patch("spaapp.models.smtplib.SMTP", return_value=mock_smtp) as smtp_cls:
            mock_smtp.__enter__.return_value = mock_smtp
            resp_walkin = self.client.post(
                "/reception/walkin" if False else "/reception/walk-in",
                data={
                    "ten_khach": "Lê Minh Tâm",
                    "sdt": "0912345678",
                    "email": "tam@example.com",
                    "thoi_gian": slot.strftime("%Y-%m-%dT%H:%M"),
                    "ky_thuat_vien_id": str(ktv2.id),
                    "xac_nhan_ngay": "1",
                    "service_ids": [str(dv1.id)],
                },
                follow_redirects=True,
            )
            self.assertEqual(resp_walkin.status_code, 200)
            self.assertTrue(smtp_cls.called)
            self.assertTrue(mock_smtp.send_message.called)

        lh = LichHen.query.first()
        self.assertEqual(lh.hinh_thuc_dat, HinhThucDat.TRUC_TIEP)
        self.assertEqual(lh.trang_thai, TrangThaiLichHen.DA_XAC_NHAN)
        email_log = ThongBaoLichHen.query.filter_by(lich_hen_id=lh.id, kenh="EMAIL").first()
        self.assertEqual(email_log.trang_thai_gui, "DA_GUI")

        # Adjust appointment time & services (with SMTP mock still reset to fallback log)
        self.app.config["MAIL_SUPPRESS_SEND"] = True
        new_slot = self._future_dt(days=2, hour=16, minute=30)
        resp_edit = self.client.post(
            f"/reception/appointments/{lh.id}/edit",
            data={
                "thoi_gian": new_slot.strftime("%Y-%m-%dT%H:%M"),
                "service_ids": [str(dv1.id), str(dv2.id)],
                "ghi_chu": "Đổi sang combo 120 phút",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp_edit.status_code, 200)
        db.session.refresh(lh)
        self.assertEqual(lh.bat_dau, new_slot)
        self.assertEqual(lh.tong_thoi_luong, 120)

        # Create another booking assigned to ktv2 at 19:00, then ensure adjusting lh into 18:30-20:30 fails overlap check
        kh = KhachHang.query.filter_by(ten_dang_nhap="khachhang").first()
        lh_other, _ = dao.create_appointment(kh, [dv1.id], self._future_dt(days=2, hour=19, minute=0))
        _, err_conf_other = dao.confirm_appointment(lh_other.id, ktv_id=ktv2.id)
        self.assertIsNone(err_conf_other)

        resp_edit_conflict = self.client.post(
            f"/reception/appointments/{lh.id}/edit",
            data={
                "thoi_gian": self._future_dt(days=2, hour=18, minute=30).strftime("%Y-%m-%dT%H:%M"),
                "service_ids": [str(dv1.id), str(dv2.id)],
                "ghi_chu": "Cố đổi vào giờ trùng",
            },
        )
        self.assertEqual(resp_edit_conflict.status_code, 400)
        self.assertIn("trùng giờ", resp_edit_conflict.get_data(as_text=True))

        # Reception filters
        resp_filter = self.client.get(
            f"/reception/appointments?kw=LH0001&status={TrangThaiLichHen.DA_XAC_NHAN.value}&booking_type={HinhThucDat.TRUC_TIEP.value}"
        )
        self.assertEqual(resp_filter.status_code, 200)
        self.assertIn("LH0001", resp_filter.get_data(as_text=True))

        # Reject another booking & confirm without KTV fails
        lh_reject, _ = dao.create_appointment(kh, [dv1.id], self._future_dt(days=3, hour=11, minute=0))
        _, err_no_ktv = dao.confirm_appointment(lh_reject.id)
        self.assertIsNotNone(err_no_ktv)
        resp_rej = self.client.post(
            f"/reception/appointments/{lh_reject.id}/reject",
            data={"ly_do_tu_choi": "Kín lịch kỹ thuật viên khung giờ này"},
            follow_redirects=True,
        )
        self.assertEqual(resp_rej.status_code, 200)
        db.session.refresh(lh_reject)
        self.assertEqual(lh_reject.trang_thai, TrangThaiLichHen.TU_CHOI)
        self.assertIn("Kín lịch", lh_reject.ly_do_tu_choi)

    def test_ownership_and_availability_helper_guards(self):
        dv1 = DichVu.query.filter_by(dich_vu_id="DV01").first()
        kh_default = KhachHang.query.filter_by(ten_dang_nhap="khachhang").first()
        other_kh, _ = dao.register_customer("Khách B", "0933111222", None, "khachb", "123456")
        ktv1 = KyThuatVien.query.filter_by(ten_dang_nhap="ktv1").first()

        slot = self._future_dt(days=2, hour=13, minute=0)
        lh, _ = dao.create_appointment(kh_default, [dv1.id], slot)
        dao.confirm_appointment(lh.id, ktv_id=ktv1.id)

        # Availability check reports ktv1 busy on [13:15, 14:00)
        avail = dao.get_technician_availability(slot + timedelta(minutes=15), slot + timedelta(minutes=60))
        ktv1_info = next(x for x in avail if x["ktv"].id == ktv1.id)
        self.assertFalse(ktv1_info["kha_dung"])
        self.assertFalse(ktv1_info["gio_ranh"])

        # Another customer cannot cancel kh_default's appointment
        _, err_owner = dao.cancel_appointment(lh.id, actor_user=other_kh, ly_do="Thử hủy hộ")
        self.assertIsNotNone(err_owner)
        db.session.refresh(lh)
        self.assertEqual(lh.trang_thai, TrangThaiLichHen.DA_XAC_NHAN)

        # Completed appointment cannot be cancelled
        dao.update_appointment_progress(lh.id, TrangThaiLichHen.HOAN_THANH)
        _, err_done = dao.cancel_appointment(lh.id, actor_user=kh_default, ly_do="Hủy muộn")
        self.assertIsNotNone(err_done)
        db.session.refresh(lh)
        self.assertEqual(lh.trang_thai, TrangThaiLichHen.HOAN_THANH)

    def test_class_diagram_methods_direct(self):
        dv1 = DichVu.query.filter_by(dich_vu_id="DV01").first()  # 45p
        kh = KhachHang.query.filter_by(ten_dang_nhap="khachhang").first()
        letan = LeTan.query.filter_by(ten_dang_nhap="letan").first()
        ktv1 = KyThuatVien.query.filter_by(ten_dang_nhap="ktv1").first()

        self.assertTrue(kh.dangNhap("khachhang", "123456"))
        self.assertFalse(kh.dangNhap("khachhang", "wrong"))
        self.assertTrue(kh.hang_khach.duDieuKienLenHang(0))

        slot = self._future_dt(days=3, hour=9, minute=0)
        lh = kh.datLichTrucTuyen([dv1], slot, ghi_chu="Test trực tiếp")
        db.session.commit()
        self.assertEqual(lh.chi_tiets[0].tinhTamTinh(), 300000)

        self.assertTrue(ktv1.kiemTraGioRanh(slot, 45))
        self.assertTrue(letan.phanCongKTV(lh, ktv1))
        self.assertTrue(letan.xacNhanLichHen(lh))
        db.session.commit()
        self.assertEqual(ktv1.demSoKhachTrongNgay(slot.date()), 1)
        self.assertFalse(ktv1.kiemTraGioRanh(slot + timedelta(minutes=15), 30))

        kh_walkin = letan.moHoSoKhach("Khách Walkin", "0999888777", email="walk@example.com")
        lh2 = letan.taoLichTrucTiep(kh_walkin, [dv1], slot + timedelta(hours=2))
        db.session.commit()
        self.assertEqual(lh2.hinh_thuc_dat, HinhThucDat.TRUC_TIEP)
        self.assertTrue(letan.dieuChinhLich(lh2.id, slot + timedelta(hours=3)))
        self.assertTrue(kh_walkin.huyLichHen(lh2.id))
        db.session.commit()
        self.assertEqual(lh2.trang_thai, TrangThaiLichHen.DA_HUY)

    def test_technician_schedule_and_progress(self):
        dv1 = DichVu.query.filter_by(dich_vu_id="DV01").first()
        kh = KhachHang.query.filter_by(ten_dang_nhap="khachhang").first()
        ktv1 = KyThuatVien.query.filter_by(ten_dang_nhap="ktv1").first()
        ktv2 = KyThuatVien.query.filter_by(ten_dang_nhap="ktv2").first()
        letan = LeTan.query.filter_by(ten_dang_nhap="letan").first()

        lh, _ = dao.create_appointment(kh, [dv1.id], self._future_dt(days=1, hour=10, minute=0))
        dao.confirm_appointment(lh.id, ktv_id=ktv1.id, le_tan=letan)

        # ktv2 cannot update ktv1's appointment
        self._login("ktv2")
        forbidden = self.client.post(
            f"/reception/appointments/{lh.id}/progress",
            data={"trang_thai": TrangThaiLichHen.DANG_THUC_HIEN.value},
        )
        self.assertEqual(forbidden.status_code, 403)
        self.client.get("/logout")

        # ktv1 sees appointment in /technician/schedule and updates progress
        self._login("ktv1")
        sched = self.client.get("/technician/schedule")
        self.assertEqual(sched.status_code, 200)
        self.assertIn(lh.ma_lich_hen, sched.get_data(as_text=True))

        self.client.post(
            f"/reception/appointments/{lh.id}/progress",
            data={"trang_thai": TrangThaiLichHen.DANG_THUC_HIEN.value},
        )
        db.session.refresh(lh)
        self.assertEqual(lh.trang_thai, TrangThaiLichHen.DANG_THUC_HIEN)

        self.client.post(
            f"/reception/appointments/{lh.id}/progress",
            data={"trang_thai": TrangThaiLichHen.HOAN_THANH.value},
        )
        db.session.refresh(lh)
        self.assertEqual(lh.trang_thai, TrangThaiLichHen.HOAN_THANH)


if __name__ == "__main__":
    unittest.main(verbosity=2)
