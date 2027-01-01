from spaapp import app
from spaapp.models import DichVu

def load_services(kw=None, category=None, page=1, per_page=4):
    query = DichVu.query.filter(DichVu.active == True)

    if category:
        query = query.filter(DichVu.nhom == category)
    if kw:
        query = query.filter(DichVu.ten_dich_vu.contains(kw))

    query = query.order_by(DichVu.id.asc())
    page_size = app.config["PAGE_SIZE"]
    return (query.slice((page - 1) * page_size, page * page_size) if page is not None else query).all()

def count_services(kw=None, category=None):
    query = DichVu.query.filter(DichVu.active == True)

    if category:
        query = query.filter(DichVu.nhom == category)
    if kw:
        query = query.filter(DichVu.ten_dich_vu.contains(kw))

    return query.count()


# --- Mở rộng DAO đặt lịch (gọi phương thức từ models theo Sơ đồ lớp) ---
from datetime import datetime, time, timedelta
from sqlalchemy import or_

from spaapp import db
from spaapp.models import (
    CauHinhHeThong,
    ChiTietLichHen,
    HangKhachHang,
    HinhThucDat,
    KhachHang,
    KyThuatVien,
    LeTan,
    LichHen,
    TrangThaiLichHen,
    User,
    VaiTro,
    attach_default_observers,
)


def _clean_phone(sdt):
    return "".join((sdt or "").split())


def get_user_by_id(user_id):
    if not user_id:
        return None
    return db.session.get(User, int(user_id))


def authenticate_user(username, password):
    username = (username or "").strip()
    if not username or not password:
        return None, "Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu."

    user = User.query.filter_by(ten_dang_nhap=username).first()
    if user is None or not user.dangNhap(username, password):
        if user is not None and not user.trang_thai:
            return None, "Tài khoản đã bị khóa. Vui lòng liên hệ quản trị viên."
        return None, "Tên đăng nhập hoặc mật khẩu không đúng."
    return user, None


def register_customer(ho_ten, sdt, email, ten_dang_nhap, mat_khau, ngay_sinh=None):
    ho_ten = (ho_ten or "").strip()
    sdt = _clean_phone(sdt)
    email = (email or "").strip() or None
    ten_dang_nhap = (ten_dang_nhap or "").strip()

    if not ho_ten or not sdt or not ten_dang_nhap or not mat_khau:
        return None, "Vui lòng điền đầy đủ họ tên, số điện thoại, tên đăng nhập và mật khẩu."
    if len(mat_khau) < 4:
        return None, "Mật khẩu phải có ít nhất 4 ký tự."
    if User.query.filter_by(ten_dang_nhap=ten_dang_nhap).first() is not None:
        return None, "Tên đăng nhập đã tồn tại. Vui lòng chọn tên khác."

    default_tier = HangKhachHang.query.filter_by(ten_hang="Thành viên").first()
    guest_profile = KhachHang.query.filter(
        KhachHang.sdt == sdt,
        KhachHang.ten_dang_nhap.is_(None),
    ).first()

    if guest_profile is not None:
        if email:
            guest_profile.email = email
        if ngay_sinh:
            guest_profile.ngay_thang_nam_sinh = ngay_sinh
        guest_profile.dangKy(ho_ten, ten_dang_nhap, mat_khau)
        if guest_profile.hang_khach_id is None and default_tier is not None:
            guest_profile.hang_khach = default_tier
        db.session.commit()
        return guest_profile, None

    kh = KhachHang(
        sdt=sdt,
        email=email,
        ngay_thang_nam_sinh=ngay_sinh,
        hang_khach=default_tier,
    )
    kh.dangKy(ho_ten, ten_dang_nhap, mat_khau)
    db.session.commit()
    return kh, None


def change_password(user, old_password, new_password):
    if user is None:
        return False, "Bạn cần đăng nhập để thực hiện thao tác này."
    if not user.check_password(old_password):
        return False, "Mật khẩu hiện tại không chính xác."
    if not user.doiMatKhau(old_password, new_password):
        return False, "Mật khẩu mới phải có ít nhất 4 ký tự."
    db.session.commit()
    return True, None


def get_or_create_customer_profile(ho_ten, sdt, email=None, le_tan=None):
    ho_ten = (ho_ten or "").strip()
    sdt = _clean_phone(sdt)
    email = (email or "").strip() or None

    if not ho_ten or not sdt:
        return None, "Vui lòng nhập đầy đủ họ tên và số điện thoại khách hàng."

    if isinstance(le_tan, LeTan):
        return le_tan.moHoSoKhach(ho_ten, sdt, email=email), None

    existing = KhachHang.query.filter_by(sdt=sdt).first()
    if existing is not None:
        if email and not existing.email:
            existing.email = email
        if existing.ten_dang_nhap is None and ho_ten:
            existing.ho_ten = ho_ten
        db.session.flush()
        return existing, None

    default_tier = HangKhachHang.query.filter_by(ten_hang="Thành viên").first()
    kh = KhachHang(
        ho_ten=ho_ten,
        sdt=sdt,
        email=email,
        vai_tro=VaiTro.KHACH_HANG,
        hang_khach=default_tier,
    )
    db.session.add(kh)
    db.session.flush()
    return kh, None


def parse_service_ids(raw_values):
    ids = []
    for val in raw_values or []:
        try:
            parsed = int(val)
            if parsed > 0 and parsed not in ids:
                ids.append(parsed)
        except (TypeError, ValueError):
            continue
    return ids


def load_active_services(service_ids=None):
    query = DichVu.query.filter(DichVu.active == True).order_by(DichVu.id.asc())
    if service_ids is not None:
        if not service_ids:
            return []
        query = query.filter(DichVu.id.in_(service_ids))
    return query.all()


def load_active_technicians():
    return (
        KyThuatVien.query.filter(
            KyThuatVien.trang_thai == True,
            KyThuatVien.dang_lam_viec == True,
        )
        .order_by(KyThuatVien.ma_nv.asc())
        .all()
    )


def get_technician_availability(bat_dau, ket_thuc, exclude_lich_id=None):
    cfg = CauHinhHeThong.get_active()
    limit = cfg.gioi_han_khach_trong_ngay
    result = []

    for ktv in load_active_technicians():
        so_khach = ktv.demSoKhachTrongNgay(bat_dau.date(), exclude_lich_id=exclude_lich_id)
        gio_ranh = ktv.kiemTraGioRanh(bat_dau, ket_thuc, exclude_lich_id=exclude_lich_id)
        con_slot = so_khach < limit
        kha_dung = gio_ranh and con_slot

        if not gio_ranh:
            ly_do = "Trùng giờ với lịch hẹn khác"
        elif not con_slot:
            ly_do = f"Đã đủ giới hạn {so_khach}/{limit} khách/ngày"
        else:
            ly_do = f"Sẵn sàng ({so_khach}/{limit} khách/ngày)"

        result.append(
            {
                "ktv": ktv,
                "so_khach": so_khach,
                "gioi_han": limit,
                "gio_ranh": gio_ranh,
                "con_slot": con_slot,
                "kha_dung": kha_dung,
                "ly_do": ly_do,
            }
        )
    return result


def _resolve_services_and_window(service_ids, bat_dau, allow_past_grace_minutes=0):
    if not isinstance(bat_dau, datetime):
        return None, None, "Thời gian hẹn không hợp lệ."

    now_limit = datetime.now() - timedelta(minutes=allow_past_grace_minutes)
    if bat_dau < now_limit:
        return None, None, "Thời gian đặt lịch không được nằm trong quá khứ."

    ids = parse_service_ids(service_ids)
    services = load_active_services(ids)
    if not services:
        return None, None, "Vui lòng chọn ít nhất một dịch vụ hợp lệ."

    total_minutes = sum(int(dv.thoi_luong or 0) for dv in services)
    if total_minutes <= 0:
        return None, None, "Tổng thời lượng dịch vụ phải lớn hơn 0 phút."

    ket_thuc = bat_dau + timedelta(minutes=total_minutes)
    return services, ket_thuc, None


def create_appointment(
    khach_hang,
    service_ids,
    bat_dau,
    hinh_thuc_dat=HinhThucDat.TRUC_TUYEN,
    ghi_chu=None,
    le_tan=None,
    ky_thuat_vien_id=None,
    auto_confirm=False,
    allow_past_grace_minutes=0,
):
    if khach_hang is None:
        return None, "Không xác định được hồ sơ khách hàng."

    services, _, err = _resolve_services_and_window(
        service_ids, bat_dau, allow_past_grace_minutes=allow_past_grace_minutes
    )
    if err:
        return None, err

    if hinh_thuc_dat == HinhThucDat.TRUC_TIEP and isinstance(le_tan, LeTan):
        lich_hen = le_tan.taoLichTrucTiep(khach_hang, services, bat_dau, ghi_chu=ghi_chu)
    else:
        lich_hen = khach_hang.datLichTrucTuyen(services, bat_dau, ghi_chu=ghi_chu)
        lich_hen.hinh_thuc_dat = hinh_thuc_dat
        if isinstance(le_tan, LeTan):
            lich_hen.le_tan_id = le_tan.id

    if ky_thuat_vien_id:
        ktv = db.session.get(KyThuatVien, int(ky_thuat_vien_id))
        assigned = (
            le_tan.phanCongKTV(lich_hen, ktv)
            if isinstance(le_tan, LeTan)
            else lich_hen.ganKyThuatVien(ktv)
        )
        if not assigned:
            reason = getattr(lich_hen, "_last_error", None) or "Không thể phân công kỹ thuật viên."
            db.session.rollback()
            return None, reason

        if auto_confirm:
            if isinstance(le_tan, LeTan):
                le_tan.xacNhanLichHen(lich_hen)
            else:
                lich_hen.capNhatTrangThai(TrangThaiLichHen.DA_XAC_NHAN)
                attach_default_observers(lich_hen)
                lich_hen.notifyObservers(su_kien="XAC_NHAN")

    db.session.commit()
    return lich_hen, None


def get_appointment_by_id(lich_hen_id):
    if not lich_hen_id:
        return None
    return db.session.get(LichHen, int(lich_hen_id))


def get_customer_appointments(khach_hang_id):
    return (
        LichHen.query.filter(LichHen.khach_hang_id == khach_hang_id)
        .order_by(LichHen.bat_dau.desc(), LichHen.id.desc())
        .all()
    )


def cancel_appointment(lich_hen_id, actor_user, ly_do=None):
    lich_hen = get_appointment_by_id(lich_hen_id)
    if lich_hen is None:
        return None, "Không tìm thấy lịch hẹn."

    if actor_user is None:
        return None, "Bạn cần đăng nhập để thực hiện thao tác này."

    if actor_user.vai_tro == VaiTro.KHACH_HANG:
        if lich_hen.khach_hang_id != actor_user.id:
            return None, "Bạn không có quyền hủy lịch hẹn của khách hàng khác."
        if not actor_user.huyLichHen(lich_hen_id, ly_do=ly_do):
            return None, f"Không thể hủy lịch hẹn ở trạng thái '{lich_hen.trang_thai.label}'."
        db.session.commit()
        return lich_hen, None

    if not lich_hen.co_the_huy:
        return None, f"Không thể hủy lịch hẹn ở trạng thái '{lich_hen.trang_thai.label}'."

    reason_text = (ly_do or "").strip() or "Hủy lịch hẹn."
    lich_hen.capNhatTrangThai(TrangThaiLichHen.DA_HUY, ly_do=reason_text)
    if isinstance(actor_user, LeTan):
        lich_hen.le_tan_id = actor_user.id

    attach_default_observers(lich_hen)
    lich_hen.notifyObservers(su_kien="HUY")
    db.session.commit()
    return lich_hen, None


def list_appointments_for_reception(kw=None, status=None, date_str=None, booking_type=None):
    query = LichHen.query.join(KhachHang, LichHen.khach_hang_id == KhachHang.id)

    if kw:
        keyword = kw.strip()
        query = query.filter(
            or_(
                LichHen.ma_lich_hen.contains(keyword),
                KhachHang.ho_ten.contains(keyword),
                KhachHang.sdt.contains(keyword),
            )
        )

    if status:
        try:
            st_enum = status if isinstance(status, TrangThaiLichHen) else TrangThaiLichHen(status)
            query = query.filter(LichHen.trang_thai == st_enum)
        except ValueError:
            pass

    if booking_type:
        try:
            ht_enum = booking_type if isinstance(booking_type, HinhThucDat) else HinhThucDat(booking_type)
            query = query.filter(LichHen.hinh_thuc_dat == ht_enum)
        except ValueError:
            pass

    if date_str:
        try:
            target_date = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
            day_start = datetime.combine(target_date, time.min)
            day_end = day_start + timedelta(days=1)
            query = query.filter(LichHen.bat_dau >= day_start, LichHen.bat_dau < day_end)
        except ValueError:
            pass

    return query.order_by(LichHen.bat_dau.desc(), LichHen.id.desc()).all()


def adjust_appointment(lich_hen_id, bat_dau, service_ids, ghi_chu=None, le_tan=None):
    lich_hen = get_appointment_by_id(lich_hen_id)
    if lich_hen is None:
        return None, "Không tìm thấy lịch hẹn."

    if not lich_hen.co_the_dieu_chinh:
        return None, f"Không thể điều chỉnh lịch hẹn ở trạng thái '{lich_hen.trang_thai.label}'."

    services, ket_thuc, err = _resolve_services_and_window(
        service_ids, bat_dau, allow_past_grace_minutes=15
    )
    if err:
        return None, err

    if isinstance(le_tan, LeTan):
        ok = le_tan.dieuChinhLich(lich_hen_id, bat_dau, ds_dv=services, ghi_chu=ghi_chu)
        if not ok:
            return None, getattr(lich_hen, "_last_error", None) or "Không thể điều chỉnh lịch hẹn."
        db.session.commit()
        return lich_hen, None

    if lich_hen.ky_thuat_vien is not None:
        ktv = lich_hen.ky_thuat_vien
        if not ktv.kiemTraGioRanh(bat_dau, ket_thuc, exclude_lich_id=lich_hen.id):
            return (
                None,
                f"Không thể điều chỉnh sang khung giờ mới vì kỹ thuật viên {ktv.ho_ten} bị trùng giờ.",
            )
        cfg = CauHinhHeThong.get_active()
        so_khach = ktv.demSoKhachTrongNgay(bat_dau.date(), exclude_lich_id=lich_hen.id)
        if so_khach >= cfg.gioi_han_khach_trong_ngay:
            return (
                None,
                f"Không thể điều chỉnh sang ngày {bat_dau.strftime('%d/%m/%Y')} vì kỹ thuật viên {ktv.ho_ten} "
                f"đã đạt giới hạn {so_khach}/{cfg.gioi_han_khach_trong_ngay} khách/ngày.",
            )

    lich_hen.bat_dau = bat_dau
    lich_hen.ket_thuc = ket_thuc
    lich_hen.ghi_chu = (ghi_chu or "").strip() or None

    lich_hen.chi_tiets.clear()
    db.session.flush()
    for dv in services:
        lich_hen.chi_tiets.append(
            ChiTietLichHen(
                dich_vu_id=dv.id,
                so_luong=1,
                don_gia_luc_dat=float(dv.gia),
                thoi_luong_du_kien=int(dv.thoi_luong),
            )
        )
    db.session.flush()

    if lich_hen.trang_thai == TrangThaiLichHen.DA_XAC_NHAN:
        attach_default_observers(lich_hen)
        lich_hen.notifyObservers(su_kien="DIEU_CHINH")

    db.session.commit()
    return lich_hen, None


def assign_technician_to_appointment(lich_hen_id, ktv_id, le_tan=None):
    lich_hen = get_appointment_by_id(lich_hen_id)
    if lich_hen is None:
        return None, "Không tìm thấy lịch hẹn."

    if not lich_hen.co_the_dieu_chinh:
        return None, f"Không thể phân công cho lịch hẹn ở trạng thái '{lich_hen.trang_thai.label}'."

    if not ktv_id:
        return None, "Vui lòng chọn kỹ thuật viên để phân công."

    ktv = db.session.get(KyThuatVien, int(ktv_id))
    ok = (
        le_tan.phanCongKTV(lich_hen, ktv)
        if isinstance(le_tan, LeTan)
        else lich_hen.ganKyThuatVien(ktv)
    )
    if not ok:
        return None, getattr(lich_hen, "_last_error", None) or "Không thể phân công kỹ thuật viên."

    db.session.commit()
    return lich_hen, None


def confirm_appointment(lich_hen_id, ktv_id=None, le_tan=None):
    lich_hen = get_appointment_by_id(lich_hen_id)
    if lich_hen is None:
        return None, "Không tìm thấy lịch hẹn."

    if lich_hen.trang_thai not in (TrangThaiLichHen.CHO_XAC_NHAN, TrangThaiLichHen.DA_XAC_NHAN):
        return None, f"Không thể xác nhận lịch hẹn ở trạng thái '{lich_hen.trang_thai.label}'."

    target_ktv = db.session.get(KyThuatVien, int(ktv_id)) if ktv_id else lich_hen.ky_thuat_vien
    if target_ktv is None:
        return None, "Vui lòng phân công kỹ thuật viên trước khi xác nhận lịch hẹn."

    assigned = (
        le_tan.phanCongKTV(lich_hen, target_ktv)
        if isinstance(le_tan, LeTan)
        else lich_hen.ganKyThuatVien(target_ktv)
    )
    if not assigned:
        return None, getattr(lich_hen, "_last_error", None) or "Không thể phân công kỹ thuật viên."

    if isinstance(le_tan, LeTan):
        le_tan.xacNhanLichHen(lich_hen)
    else:
        lich_hen.capNhatTrangThai(TrangThaiLichHen.DA_XAC_NHAN, ly_do=None)
        attach_default_observers(lich_hen)
        lich_hen.notifyObservers(su_kien="XAC_NHAN")

    db.session.commit()
    return lich_hen, None


def reject_appointment(lich_hen_id, ly_do, le_tan=None):
    lich_hen = get_appointment_by_id(lich_hen_id)
    if lich_hen is None:
        return None, "Không tìm thấy lịch hẹn."

    if lich_hen.trang_thai not in (TrangThaiLichHen.CHO_XAC_NHAN, TrangThaiLichHen.DA_XAC_NHAN):
        return None, f"Không thể từ chối lịch hẹn ở trạng thái '{lich_hen.trang_thai.label}'."

    reason = (ly_do or "").strip()
    if not reason:
        return None, "Vui lòng nhập lý do từ chối lịch hẹn."

    if isinstance(le_tan, LeTan):
        lich_hen.le_tan_id = le_tan.id

    lich_hen.capNhatTrangThai(TrangThaiLichHen.TU_CHOI, ly_do=reason)
    attach_default_observers(lich_hen)
    lich_hen.notifyObservers(su_kien="TU_CHOI")
    db.session.commit()
    return lich_hen, None


def update_appointment_progress(lich_hen_id, target_status):
    lich_hen = get_appointment_by_id(lich_hen_id)
    if lich_hen is None:
        return None, "Không tìm thấy lịch hẹn."

    allowed = {
        TrangThaiLichHen.DA_XAC_NHAN: (TrangThaiLichHen.DANG_THUC_HIEN, TrangThaiLichHen.HOAN_THANH),
        TrangThaiLichHen.DANG_THUC_HIEN: (TrangThaiLichHen.HOAN_THANH,),
    }
    if target_status not in allowed.get(lich_hen.trang_thai, ()):
        return None, f"Chuyển trạng thái từ '{lich_hen.trang_thai.label}' sang '{target_status.label}' không hợp lệ."

    lich_hen.capNhatTrangThai(target_status)
    db.session.commit()
    return lich_hen, None


def get_technician_schedule(ktv_id, date_str=None):
    query = LichHen.query.filter(
        LichHen.ky_thuat_vien_id == ktv_id,
        LichHen.trang_thai.in_(
            (
                TrangThaiLichHen.DA_XAC_NHAN,
                TrangThaiLichHen.DANG_THUC_HIEN,
                TrangThaiLichHen.HOAN_THANH,
            )
        ),
    )
    if date_str:
        try:
            target_date = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
            day_start = datetime.combine(target_date, time.min)
            day_end = day_start + timedelta(days=1)
            query = query.filter(LichHen.bat_dau >= day_start, LichHen.bat_dau < day_end)
        except ValueError:
            pass
    return query.order_by(LichHen.bat_dau.asc()).all()