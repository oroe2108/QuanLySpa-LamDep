from datetime import date, datetime
from functools import wraps

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, session, url_for

from spaapp import dao
from spaapp.models import (
    CauHinhHeThong,
    DichVu,
    HinhThucDat,
    TrangThaiLichHen,
    VaiTro,
    init_booking_data,
)


auth_bp = Blueprint("auth", __name__)
booking_bp = Blueprint("booking", __name__)


def _parse_datetime(raw_value):
    text = (raw_value or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _parse_date(raw_value):
    text = (raw_value or "").strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def _is_safe_next_url(next_url):
    return bool(next_url and next_url.startswith("/") and not next_url.startswith("//"))


def _default_home_for_user(user):
    if user.vai_tro in (VaiTro.LE_TAN, VaiTro.QUAN_LY):
        return url_for("booking.reception_appointments")
    if user.vai_tro == VaiTro.KY_THUAT_VIEN:
        return url_for("booking.technician_schedule")
    return url_for("booking.my_appointments")


def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        g.pop("_current_booking_user", None)
        g.pop("_current_booking_user_id", None)
        return None
    if getattr(g, "_current_booking_user_id", None) == user_id and hasattr(g, "_current_booking_user"):
        return g._current_booking_user

    user = dao.get_user_by_id(user_id)
    if user is not None and not user.trang_thai:
        session.pop("user_id", None)
        user = None
    g._current_booking_user = user
    g._current_booking_user_id = user.id if user is not None else None
    return user


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if user is None:
            flash("Vui lòng đăng nhập tài khoản để tiếp tục.", "warning")
            return redirect(url_for("auth.login", next=request.full_path if request.query_string else request.path))
        return fn(*args, **kwargs)

    return wrapper


def roles_required(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if user is None:
                flash("Vui lòng đăng nhập để truy cập chức năng này.", "warning")
                return redirect(url_for("auth.login", next=request.full_path if request.query_string else request.path))
            if user.vai_tro not in roles:
                abort(403)
            return fn(*args, **kwargs)

        return wrapper

    return decorator


@booking_bp.before_app_request
def _ensure_booking_tables_once():
    if request.endpoint == "static":
        return
    if not current_app.config.get("AUTO_INIT_BOOKING_DB", True):
        return
    if current_app.extensions.get("booking_initialized"):
        return
    init_booking_data()
    current_app.extensions["booking_initialized"] = True


@booking_bp.app_context_processor
def _inject_booking_context():
    cfg = None
    try:
        if current_app.extensions.get("booking_initialized") or not current_app.config.get("AUTO_INIT_BOOKING_DB", True):
            cfg = CauHinhHeThong.get_active()
    except Exception:
        cfg = None

    return {
        "current_user": get_current_user(),
        "VaiTro": VaiTro,
        "HinhThucDat": HinhThucDat,
        "TrangThaiLichHen": TrangThaiLichHen,
        "active_booking_config": cfg,
    }


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    next_url = request.args.get("next") or request.form.get("next") or ""
    if request.method == "POST":
        username = request.form.get("ten_dang_nhap")
        password = request.form.get("mat_khau")
        user, err = dao.authenticate_user(username, password)
        if err:
            flash(err, "danger")
            return render_template("auth/account.html", mode="login", next_url=next_url, username=username or ""), 400

        session["user_id"] = user.id
        flash(f"Xin chào {user.ho_ten} ({user.vai_tro.label})!", "success")
        if _is_safe_next_url(next_url):
            return redirect(next_url)
        return redirect(_default_home_for_user(user))

    return render_template("auth/account.html", mode="login", next_url=next_url, username="")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        ho_ten = request.form.get("ho_ten")
        sdt = request.form.get("sdt")
        email = request.form.get("email")
        ten_dang_nhap = request.form.get("ten_dang_nhap")
        mat_khau = request.form.get("mat_khau")
        xac_nhan_mk = request.form.get("xac_nhan_mat_khau")
        ngay_sinh = _parse_date(request.form.get("ngay_sinh"))

        if mat_khau != xac_nhan_mk:
            flash("Mật khẩu xác nhận không khớp.", "danger")
            return render_template("auth/account.html", mode="register", form=request.form), 400

        kh, err = dao.register_customer(
            ho_ten=ho_ten,
            sdt=sdt,
            email=email,
            ten_dang_nhap=ten_dang_nhap,
            mat_khau=mat_khau,
            ngay_sinh=ngay_sinh,
        )
        if err:
            flash(err, "danger")
            return render_template("auth/account.html", mode="register", form=request.form), 400

        session["user_id"] = kh.id
        flash("Đăng ký tài khoản thành công! Bạn đã được đăng nhập.", "success")
        return redirect(url_for("booking.online_booking"))

    return render_template("auth/account.html", mode="register", form={})


@auth_bp.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    user = get_current_user()
    if request.method == "POST":
        old_pw = request.form.get("mat_khau_cu")
        new_pw = request.form.get("mat_khau_moi")
        confirm_pw = request.form.get("xac_nhan_mat_khau")
        if new_pw != confirm_pw:
            flash("Mật khẩu mới và xác nhận mật khẩu không khớp.", "danger")
            return render_template("auth/account.html", mode="change_password"), 400

        ok, err = dao.change_password(user, old_pw, new_pw)
        if not ok:
            flash(err, "danger")
            return render_template("auth/account.html", mode="change_password"), 400

        flash("Đổi mật khẩu thành công.", "success")
        return redirect(_default_home_for_user(user))

    return render_template("auth/account.html", mode="change_password")


@auth_bp.route("/logout")
def logout():
    user = get_current_user()
    if user is not None:
        user.dangXuat()
    else:
        session.pop("user_id", None)
    flash("Bạn đã đăng xuất tài khoản.", "info")
    return redirect(url_for("index"))


@booking_bp.route("/booking", methods=["GET", "POST"])
@booking_bp.route("/booking/online", methods=["GET", "POST"])
def online_booking():
    user = get_current_user()
    services = dao.load_active_services()
    preselected_ids = dao.parse_service_ids(request.args.getlist("service_id"))
    default_time_str = datetime.now().replace(minute=0, second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M")

    if request.method == "POST":
        service_ids = dao.parse_service_ids(request.form.getlist("service_ids"))
        bat_dau = _parse_datetime(request.form.get("thoi_gian"))
        ghi_chu = request.form.get("ghi_chu")

        if user is not None and user.vai_tro == VaiTro.KHACH_HANG:
            kh = user
            email_input = (request.form.get("email") or "").strip()
            if email_input and not kh.email:
                kh.email = email_input
        else:
            kh, kh_err = dao.get_or_create_customer_profile(
                ho_ten=request.form.get("ten_khach"),
                sdt=request.form.get("sdt"),
                email=request.form.get("email"),
            )
            if kh_err:
                flash(kh_err, "danger")
                return (
                    render_template(
                        "booking/online_booking.html",
                        services=services,
                        selected_ids=service_ids,
                        form=request.form,
                        min_datetime=default_time_str,
                    ),
                    400,
                )

        lich_hen, err = dao.create_appointment(
            khach_hang=kh,
            service_ids=service_ids,
            bat_dau=bat_dau,
            hinh_thuc_dat=HinhThucDat.TRUC_TUYEN,
            ghi_chu=ghi_chu,
        )
        if err:
            flash(err, "danger")
            return (
                render_template(
                    "booking/online_booking.html",
                    services=services,
                    selected_ids=service_ids,
                    form=request.form,
                    min_datetime=default_time_str,
                ),
                400,
            )

        flash(
            f"Đăng ký lịch hẹn {lich_hen.ma_lich_hen} thành công! "
            f"Khung giờ {lich_hen.bat_dau.strftime('%H:%M')} - {lich_hen.ket_thuc.strftime('%H:%M')} "
            f"ngày {lich_hen.bat_dau.strftime('%d/%m/%Y')} đang chờ lễ tân phân công kỹ thuật viên và xác nhận.",
            "success",
        )
        if user is not None and user.vai_tro == VaiTro.KHACH_HANG:
            return redirect(url_for("booking.my_appointments"))
        return redirect(url_for("booking.online_booking", created=lich_hen.ma_lich_hen))

    created_code = request.args.get("created")
    return render_template(
        "booking/online_booking.html",
        services=services,
        selected_ids=preselected_ids,
        form={},
        min_datetime=default_time_str,
        created_code=created_code,
    )


@booking_bp.route("/booking/quick", methods=["POST"])
def quick_online_booking():
    """Handle homepage #booking form submission while leaving index() untouched."""
    user = get_current_user()
    raw_service = (request.form.get("dich_vu") or "").strip()
    service_ids = dao.parse_service_ids([raw_service])
    if not service_ids and raw_service:
        dv = DichVu.query.filter(DichVu.ten_dich_vu == raw_service, DichVu.active == True).first()
        if dv is not None:
            service_ids = [dv.id]

    bat_dau = _parse_datetime(request.form.get("thoi_gian"))
    ghi_chu = request.form.get("ghi_chu")

    if user is not None and user.vai_tro == VaiTro.KHACH_HANG:
        kh = user
        email_input = (request.form.get("email") or "").strip()
        if email_input and not kh.email:
            kh.email = email_input
    else:
        kh, kh_err = dao.get_or_create_customer_profile(
            ho_ten=request.form.get("ten_khach"),
            sdt=request.form.get("sdt"),
            email=request.form.get("email"),
        )
        if kh_err:
            flash(kh_err, "danger")
            return redirect(url_for("index") + "#booking")

    lich_hen, err = dao.create_appointment(
        khach_hang=kh,
        service_ids=service_ids,
        bat_dau=bat_dau,
        hinh_thuc_dat=HinhThucDat.TRUC_TUYEN,
        ghi_chu=ghi_chu,
    )
    if err:
        flash(err, "danger")
        return redirect(url_for("index") + "#booking")

    flash(
        f"Đã ghi nhận lịch hẹn {lich_hen.ma_lich_hen} cho {kh.ho_ten} "
        f"({lich_hen.bat_dau.strftime('%H:%M %d/%m/%Y')} - {lich_hen.ket_thuc.strftime('%H:%M')}). "
        f"Lễ tân sẽ xác nhận và gửi thông báo qua email.",
        "success",
    )
    return redirect(url_for("index") + "#booking")


@booking_bp.route("/my-appointments")
@login_required
def my_appointments():
    user = get_current_user()
    if user.vai_tro != VaiTro.KHACH_HANG:
        appointments = []
    else:
        appointments = dao.get_customer_appointments(user.id)
    return render_template("booking/my_appointments.html", appointments=appointments)


@booking_bp.route("/appointments/<int:lich_hen_id>/cancel", methods=["POST"])
@login_required
def cancel_appointment_view(lich_hen_id):
    user = get_current_user()
    ly_do = request.form.get("ly_do")
    lich_hen, err = dao.cancel_appointment(lich_hen_id, actor_user=user, ly_do=ly_do)
    if err:
        flash(err, "danger")
    else:
        flash(f"Đã hủy lịch hẹn {lich_hen.ma_lich_hen}.", "info")

    next_target = request.form.get("next")
    if _is_safe_next_url(next_target):
        return redirect(next_target)
    if user.vai_tro in (VaiTro.LE_TAN, VaiTro.QUAN_LY):
        return redirect(url_for("booking.reception_appointments"))
    return redirect(url_for("booking.my_appointments"))


@booking_bp.route("/reception/appointments")
@roles_required(VaiTro.LE_TAN, VaiTro.QUAN_LY)
def reception_appointments():
    kw = (request.args.get("kw") or "").strip()
    status = (request.args.get("status") or "").strip()
    date_str = (request.args.get("date") or "").strip()
    booking_type = (request.args.get("booking_type") or "").strip()

    appointments = dao.list_appointments_for_reception(
        kw=kw,
        status=status,
        date_str=date_str,
        booking_type=booking_type,
    )

    all_appointments = dao.list_appointments_for_reception()
    today = date.today()
    stats = {
        "total": len(all_appointments),
        "pending": sum(1 for a in all_appointments if a.trang_thai == TrangThaiLichHen.CHO_XAC_NHAN),
        "confirmed": sum(1 for a in all_appointments if a.trang_thai == TrangThaiLichHen.DA_XAC_NHAN),
        "today": sum(1 for a in all_appointments if a.bat_dau.date() == today),
    }

    return render_template(
        "booking/reception_list.html",
        appointments=appointments,
        stats=stats,
        kw=kw,
        status=status,
        date_str=date_str,
        booking_type=booking_type,
    )


@booking_bp.route("/reception/walk-in", methods=["GET", "POST"])
@roles_required(VaiTro.LE_TAN, VaiTro.QUAN_LY)
def reception_walkin():
    user = get_current_user()
    services = dao.load_active_services()
    technicians = dao.load_active_technicians()
    cfg = CauHinhHeThong.get_active()
    default_time_str = datetime.now().replace(second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M")

    if request.method == "POST":
        service_ids = dao.parse_service_ids(request.form.getlist("service_ids"))
        bat_dau = _parse_datetime(request.form.get("thoi_gian"))
        ktv_id = request.form.get("ky_thuat_vien_id") or None
        auto_confirm = bool(request.form.get("xac_nhan_ngay")) and bool(ktv_id)

        kh, kh_err = dao.get_or_create_customer_profile(
            ho_ten=request.form.get("ten_khach"),
            sdt=request.form.get("sdt"),
            email=request.form.get("email"),
        )
        if kh_err:
            flash(kh_err, "danger")
            return (
                render_template(
                    "booking/reception_walkin.html",
                    services=services,
                    technicians=technicians,
                    selected_ids=service_ids,
                    form=request.form,
                    default_time=default_time_str,
                    max_khach=cfg.gioi_han_khach_trong_ngay,
                ),
                400,
            )

        lich_hen, err = dao.create_appointment(
            khach_hang=kh,
            service_ids=service_ids,
            bat_dau=bat_dau,
            hinh_thuc_dat=HinhThucDat.TRUC_TIEP,
            ghi_chu=request.form.get("ghi_chu"),
            le_tan=user,
            ky_thuat_vien_id=ktv_id,
            auto_confirm=auto_confirm,
            allow_past_grace_minutes=15,
        )
        if err:
            flash(err, "danger")
            return (
                render_template(
                    "booking/reception_walkin.html",
                    services=services,
                    technicians=technicians,
                    selected_ids=service_ids,
                    form=request.form,
                    default_time=default_time_str,
                    max_khach=cfg.gioi_han_khach_trong_ngay,
                ),
                400,
            )

        msg = f"Đã tạo lịch tại quầy {lich_hen.ma_lich_hen} cho khách hàng {kh.ho_ten}."
        if auto_confirm:
            msg += " Đã phân công kỹ thuật viên, xác nhận và gửi thông báo."
        flash(msg, "success")
        return redirect(url_for("booking.reception_appointment_detail", lich_hen_id=lich_hen.id))

    return render_template(
        "booking/reception_walkin.html",
        services=services,
        technicians=technicians,
        selected_ids=[],
        form={},
        default_time=default_time_str,
        max_khach=cfg.gioi_han_khach_trong_ngay,
    )


@booking_bp.route("/reception/appointments/<int:lich_hen_id>")
@roles_required(VaiTro.LE_TAN, VaiTro.QUAN_LY)
def reception_appointment_detail(lich_hen_id):
    lich_hen = dao.get_appointment_by_id(lich_hen_id)
    if lich_hen is None:
        abort(404)

    availability = dao.get_technician_availability(
        lich_hen.bat_dau, lich_hen.ket_thuc, exclude_lich_id=lich_hen.id
    )
    return render_template(
        "booking/reception_detail.html",
        lich_hen=lich_hen,
        availability=availability,
    )


@booking_bp.route("/reception/appointments/<int:lich_hen_id>/edit", methods=["GET", "POST"])
@roles_required(VaiTro.LE_TAN, VaiTro.QUAN_LY)
def reception_edit_appointment(lich_hen_id):
    user = get_current_user()
    lich_hen = dao.get_appointment_by_id(lich_hen_id)
    if lich_hen is None:
        abort(404)

    services = dao.load_active_services()
    current_service_ids = [ct.dich_vu_id for ct in lich_hen.chi_tiets]

    if request.method == "POST":
        service_ids = dao.parse_service_ids(request.form.getlist("service_ids"))
        bat_dau = _parse_datetime(request.form.get("thoi_gian"))
        ghi_chu = request.form.get("ghi_chu")

        updated, err = dao.adjust_appointment(
            lich_hen_id=lich_hen.id,
            bat_dau=bat_dau,
            service_ids=service_ids,
            ghi_chu=ghi_chu,
            le_tan=user,
        )
        if err:
            flash(err, "danger")
            return (
                render_template(
                    "booking/reception_edit.html",
                    lich_hen=lich_hen,
                    services=services,
                    selected_ids=service_ids,
                    time_value=request.form.get("thoi_gian") or lich_hen.bat_dau.strftime("%Y-%m-%dT%H:%M"),
                    ghi_chu_value=ghi_chu or "",
                ),
                400,
            )

        flash(f"Đã điều chỉnh lịch hẹn {updated.ma_lich_hen} thành công.", "success")
        return redirect(url_for("booking.reception_appointment_detail", lich_hen_id=updated.id))

    return render_template(
        "booking/reception_edit.html",
        lich_hen=lich_hen,
        services=services,
        selected_ids=current_service_ids,
        time_value=lich_hen.bat_dau.strftime("%Y-%m-%dT%H:%M"),
        ghi_chu_value=lich_hen.ghi_chu or "",
    )


@booking_bp.route("/reception/appointments/<int:lich_hen_id>/assign", methods=["POST"])
@roles_required(VaiTro.LE_TAN, VaiTro.QUAN_LY)
def reception_assign_ktv(lich_hen_id):
    user = get_current_user()
    ktv_id = request.form.get("ky_thuat_vien_id")
    lich_hen, err = dao.assign_technician_to_appointment(lich_hen_id, ktv_id, le_tan=user)
    if err:
        flash(err, "danger")
    else:
        flash(
            f"Đã phân công kỹ thuật viên {lich_hen.ky_thuat_vien.ho_ten} cho lịch hẹn {lich_hen.ma_lich_hen}.",
            "success",
        )
    return redirect(url_for("booking.reception_appointment_detail", lich_hen_id=lich_hen_id))


@booking_bp.route("/reception/appointments/<int:lich_hen_id>/confirm", methods=["POST"])
@roles_required(VaiTro.LE_TAN, VaiTro.QUAN_LY)
def reception_confirm_appointment(lich_hen_id):
    user = get_current_user()
    ktv_id = request.form.get("ky_thuat_vien_id") or None
    lich_hen, err = dao.confirm_appointment(lich_hen_id, ktv_id=ktv_id, le_tan=user)
    if err:
        flash(err, "danger")
    else:
        flash(
            f"Đã xác nhận lịch hẹn {lich_hen.ma_lich_hen} (KTV: {lich_hen.ky_thuat_vien.ho_ten}) "
            f"và kích hoạt gửi thông báo xác nhận.",
            "success",
        )
    return redirect(url_for("booking.reception_appointment_detail", lich_hen_id=lich_hen_id))


@booking_bp.route("/reception/appointments/<int:lich_hen_id>/reject", methods=["POST"])
@roles_required(VaiTro.LE_TAN, VaiTro.QUAN_LY)
def reception_reject_appointment(lich_hen_id):
    user = get_current_user()
    ly_do = request.form.get("ly_do_tu_choi")
    lich_hen, err = dao.reject_appointment(lich_hen_id, ly_do=ly_do, le_tan=user)
    if err:
        flash(err, "danger")
    else:
        flash(f"Đã từ chối lịch hẹn {lich_hen.ma_lich_hen} và gửi thông báo cho khách.", "warning")
    return redirect(url_for("booking.reception_appointment_detail", lich_hen_id=lich_hen_id))


@booking_bp.route("/reception/appointments/<int:lich_hen_id>/progress", methods=["POST"])
@roles_required(VaiTro.LE_TAN, VaiTro.KY_THUAT_VIEN, VaiTro.QUAN_LY)
def update_progress_view(lich_hen_id):
    user = get_current_user()
    if user.vai_tro == VaiTro.KY_THUAT_VIEN:
        existing = dao.get_appointment_by_id(lich_hen_id)
        if existing is None or existing.ky_thuat_vien_id != user.id:
            abort(403)

    raw_status = request.form.get("trang_thai")
    try:
        target = TrangThaiLichHen(raw_status)
    except ValueError:
        flash("Trạng thái cập nhật không hợp lệ.", "danger")
        return redirect(request.referrer or url_for("index"))

    lich_hen, err = dao.update_appointment_progress(lich_hen_id, target)
    if err:
        flash(err, "danger")
    else:
        flash(f"Đã cập nhật lịch hẹn {lich_hen.ma_lich_hen} sang trạng thái {lich_hen.trang_thai.label}.", "success")

    next_target = request.form.get("next")
    if _is_safe_next_url(next_target):
        return redirect(next_target)
    user = get_current_user()
    if user.vai_tro == VaiTro.KY_THUAT_VIEN:
        return redirect(url_for("booking.technician_schedule"))
    return redirect(url_for("booking.reception_appointment_detail", lich_hen_id=lich_hen_id))


@booking_bp.route("/technician/schedule")
@roles_required(VaiTro.KY_THUAT_VIEN, VaiTro.QUAN_LY)
def technician_schedule():
    user = get_current_user()
    date_str = (request.args.get("date") or "").strip()
    if user.vai_tro == VaiTro.KY_THUAT_VIEN:
        appointments = dao.get_technician_schedule(user.id, date_str=date_str)
        target_date = _parse_date(date_str) or date.today()
        daily_count = user.demSoKhachTrongNgay(target_date)
    else:
        appointments = dao.list_appointments_for_reception(
            status=TrangThaiLichHen.DA_XAC_NHAN.value, date_str=date_str
        )
        daily_count = len(appointments)

    cfg = CauHinhHeThong.get_active()
    return render_template(
        "booking/technician_schedule.html",
        appointments=appointments,
        date_str=date_str,
        daily_count=daily_count,
        max_khach=cfg.gioi_han_khach_trong_ngay,
    )
