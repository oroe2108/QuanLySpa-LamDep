from sqlalchemy import Boolean, Column, Float, Integer, String, Text
from spaapp import db, app

class BaseModel(db.Model):
    __abstract__ = True

    id = Column(Integer, primary_key=True, autoincrement=True)

class DichVu(BaseModel):
    __tablename__ = "dich_vu"

    dich_vu_id = Column(String(20), nullable=False, unique=True)
    nhom = Column(String(50), nullable=False)
    ten_dich_vu = Column(String(100), nullable=False)
    mo_ta = Column(Text, nullable=True)
    thoi_luong = Column(Integer, nullable=False)
    gia = Column(Float, nullable=False, default=0.0)
    active = Column(Boolean, default=True)

    def __str__(self):
        return self.dich_vu_id


# --- Mở rộng chức năng Đặt lịch (đồng bộ theo Sơ đồ lớp ClassDiagram_SpaLamDep) ---
import enum
import os
import smtplib
import uuid
from abc import ABC, abstractmethod
from datetime import date, datetime, time, timedelta
from email.message import EmailMessage

from flask import current_app, has_app_context, has_request_context, session
from sqlalchemy import Date, DateTime, Enum as SAEnum, ForeignKey
from sqlalchemy.orm import relationship
from werkzeug.security import check_password_hash, generate_password_hash


class VaiTro(enum.Enum):
    KHACH_HANG = "KHACH_HANG"
    LE_TAN = "LE_TAN"
    KY_THUAT_VIEN = "KY_THUAT_VIEN"
    THU_NGAN = "THU_NGAN"
    QUAN_LY = "QUAN_LY"

    @property
    def label(self):
        labels = {
            VaiTro.KHACH_HANG: "Khách hàng",
            VaiTro.LE_TAN: "Lễ tân",
            VaiTro.KY_THUAT_VIEN: "Kỹ thuật viên",
            VaiTro.THU_NGAN: "Thu ngân",
            VaiTro.QUAN_LY: "Quản lý Spa",
        }
        return labels.get(self, self.value)


class HinhThucDat(enum.Enum):
    TRUC_TUYEN = "TRUC_TUYEN"
    TRUC_TIEP = "TRUC_TIEP"

    @property
    def label(self):
        return "Trực tuyến" if self == HinhThucDat.TRUC_TUYEN else "Tại quầy"


class TrangThaiLichHen(enum.Enum):
    CHO_XAC_NHAN = "CHO_XAC_NHAN"
    DA_XAC_NHAN = "DA_XAC_NHAN"
    DANG_THUC_HIEN = "DANG_THUC_HIEN"
    HOAN_THANH = "HOAN_THANH"
    DA_HUY = "DA_HUY"
    TU_CHOI = "TU_CHOI"

    @property
    def label(self):
        labels = {
            TrangThaiLichHen.CHO_XAC_NHAN: "Chờ xác nhận",
            TrangThaiLichHen.DA_XAC_NHAN: "Đã xác nhận",
            TrangThaiLichHen.DANG_THUC_HIEN: "Đang thực hiện",
            TrangThaiLichHen.HOAN_THANH: "Hoàn thành",
            TrangThaiLichHen.DA_HUY: "Đã hủy",
            TrangThaiLichHen.TU_CHOI: "Từ chối",
        }
        return labels.get(self, self.value)

    @property
    def badge_class(self):
        classes = {
            TrangThaiLichHen.CHO_XAC_NHAN: "bg-warning text-dark",
            TrangThaiLichHen.DA_XAC_NHAN: "bg-success",
            TrangThaiLichHen.DANG_THUC_HIEN: "bg-primary",
            TrangThaiLichHen.HOAN_THANH: "bg-info text-dark",
            TrangThaiLichHen.DA_HUY: "bg-secondary",
            TrangThaiLichHen.TU_CHOI: "bg-danger",
        }
        return classes.get(self, "bg-secondary")


INACTIVE_APPOINTMENT_STATUSES = (TrangThaiLichHen.DA_HUY, TrangThaiLichHen.TU_CHOI)


class CauHinhHeThong(BaseModel):
    __tablename__ = "cau_hinh_he_thong"

    ngay_ap_dung = Column(DateTime, default=datetime.now, nullable=False)
    dang_hieu_luc = Column(Boolean, default=True, nullable=False)
    vat = Column(Float, default=0.1, nullable=False)
    gioi_han_khach_trong_ngay = Column(Integer, default=5, nullable=False)
    ty_le_giam_toi_da = Column(Float, default=0.2, nullable=False)
    thoi_luong_min = Column(Integer, default=15, nullable=False)
    thoi_luong_max = Column(Integer, default=120, nullable=False)

    @classmethod
    def get_active(cls):
        """Return the active system configuration or a fallback instance with default rules."""
        cfg = (
            cls.query.filter(cls.dang_hieu_luc == True)
            .order_by(cls.ngay_ap_dung.desc(), cls.id.desc())
            .first()
        )
        if cfg is None:
            return cls(
                vat=0.1,
                gioi_han_khach_trong_ngay=5,
                ty_le_giam_toi_da=0.2,
                thoi_luong_min=15,
                thoi_luong_max=120,
            )
        return cfg

    def capNhatCauHinh(self, vat, max_k, max_g, tl_min, tl_max):
        self.vat = float(vat)
        self.gioi_han_khach_trong_ngay = int(max_k)
        self.ty_le_giam_toi_da = float(max_g)
        self.thoi_luong_min = int(tl_min)
        self.thoi_luong_max = int(tl_max)

    @classmethod
    def taoPhienBanMoi(cls, ngay_ap_dung=None):
        cls.query.filter(cls.dang_hieu_luc == True).update({"dang_hieu_luc": False})
        phien_ban = cls(ngay_ap_dung=ngay_ap_dung or datetime.now(), dang_hieu_luc=True)
        db.session.add(phien_ban)
        return phien_ban


class HangKhachHang(BaseModel):
    __tablename__ = "hang_khach_hang"

    ten_hang = Column(String(50), nullable=False, unique=True)
    ty_le_giam_gia = Column(Float, default=0.0, nullable=False)
    dieu_kien_toi_thieu = Column(Float, default=0.0, nullable=False)
    trien_khai = Column(Boolean, default=True, nullable=False)

    def duDieuKienLenHang(self, tong_chi):
        return bool(self.trien_khai and float(tong_chi or 0) >= self.dieu_kien_toi_thieu)


class User(BaseModel):
    __tablename__ = "nguoi_dung"

    ho_ten = Column(String(100), nullable=False)
    ngay_thang_nam_sinh = Column(Date, nullable=True)
    sdt = Column(String(20), nullable=True, index=True)
    email = Column(String(120), nullable=True, index=True)
    ten_dang_nhap = Column(String(50), unique=True, nullable=True)
    mat_khau = Column(String(255), nullable=True)
    vai_tro = Column(SAEnum(VaiTro), default=VaiTro.KHACH_HANG, nullable=False)
    trang_thai = Column(Boolean, default=True, nullable=False)

    __mapper_args__ = {
        "polymorphic_on": vai_tro,
    }

    def set_password(self, raw_password):
        self.mat_khau = generate_password_hash(raw_password)

    def check_password(self, raw_password):
        if not self.mat_khau:
            return False
        return check_password_hash(self.mat_khau, raw_password)

    def dangNhap(self, ten_dn, mk):
        return bool(
            self.trang_thai
            and self.ten_dang_nhap == (ten_dn or "").strip()
            and self.check_password(mk)
        )

    def doiMatKhau(self, mk_cu, mk_moi):
        if not self.check_password(mk_cu) or not mk_moi or len(mk_moi) < 4:
            return False
        self.set_password(mk_moi)
        return True

    def dangXuat(self):
        if has_request_context():
            session.pop("user_id", None)


def _create_appointment_record(khach_hang, ds_dv, tg, hinh_thuc_dat, ghi_chu=None, le_tan=None):
    total_minutes = sum(int(dv.thoi_luong or 0) for dv in ds_dv)
    lich_hen = LichHen(
        ma_lich_hen=f"TMP-{uuid.uuid4().hex[:12]}",
        bat_dau=tg,
        ket_thuc=tg + timedelta(minutes=total_minutes),
        hinh_thuc_dat=hinh_thuc_dat,
        trang_thai=TrangThaiLichHen.CHO_XAC_NHAN,
        ghi_chu=(ghi_chu or "").strip() or None,
        khach_hang_id=khach_hang.id,
        le_tan_id=le_tan.id if isinstance(le_tan, LeTan) else None,
    )
    db.session.add(lich_hen)
    db.session.flush()
    lich_hen.ma_lich_hen = f"LH{lich_hen.id:04d}"

    for dv in ds_dv:
        db.session.add(
            ChiTietLichHen(
                lich_hen_id=lich_hen.id,
                dich_vu_id=dv.id,
                so_luong=1,
                don_gia_luc_dat=float(dv.gia),
                thoi_luong_du_kien=int(dv.thoi_luong),
            )
        )
    db.session.flush()
    return lich_hen


class KhachHang(User):
    __tablename__ = "khach_hang"

    id = Column(Integer, ForeignKey("nguoi_dung.id"), primary_key=True)
    hang_khach_id = Column(Integer, ForeignKey("hang_khach_hang.id"), nullable=True)
    hang_khach = relationship("HangKhachHang")

    __mapper_args__ = {
        "polymorphic_identity": VaiTro.KHACH_HANG,
    }

    def dangKy(self, ten, ten_dn, mk):
        self.ho_ten = (ten or "").strip()
        self.ten_dang_nhap = (ten_dn or "").strip()
        self.vai_tro = VaiTro.KHACH_HANG
        self.set_password(mk)
        db.session.add(self)

    def datLichTrucTuyen(self, ds_dv, tg, ghi_chu=None):
        return _create_appointment_record(
            khach_hang=self,
            ds_dv=ds_dv,
            tg=tg,
            hinh_thuc_dat=HinhThucDat.TRUC_TUYEN,
            ghi_chu=ghi_chu,
        )

    def huyLichHen(self, id_lich, ly_do=None):
        lich_hen = db.session.get(LichHen, int(id_lich))
        if lich_hen is None or lich_hen.khach_hang_id != self.id or not lich_hen.co_the_huy:
            return False
        reason_text = (ly_do or "").strip() or "Khách hàng yêu cầu hủy lịch."
        lich_hen.capNhatTrangThai(TrangThaiLichHen.DA_HUY, ly_do=reason_text)
        attach_default_observers(lich_hen)
        lich_hen.notifyObservers(su_kien="HUY")
        return True


class NhanVien(User):
    __tablename__ = "nhan_vien"

    id = Column(Integer, ForeignKey("nguoi_dung.id"), primary_key=True)
    ma_nv = Column(String(20), unique=True, nullable=False)
    ngay_vao_lam = Column(Date, nullable=True)
    dang_lam_viec = Column(Boolean, default=True, nullable=False)

    __mapper_args__ = {
        "polymorphic_abstract": True,
    }


class LeTan(NhanVien):
    __tablename__ = "le_tan"

    id = Column(Integer, ForeignKey("nhan_vien.id"), primary_key=True)

    __mapper_args__ = {
        "polymorphic_identity": VaiTro.LE_TAN,
    }

    def moHoSoKhach(self, ho_ten, sdt, email=None):
        cleaned_sdt = "".join((sdt or "").split())
        existing = KhachHang.query.filter_by(sdt=cleaned_sdt).first()
        if existing is not None:
            if email and not existing.email:
                existing.email = email
            if existing.ten_dang_nhap is None and ho_ten:
                existing.ho_ten = ho_ten.strip()
            db.session.flush()
            return existing

        default_tier = HangKhachHang.query.filter_by(ten_hang="Thành viên").first()
        kh = KhachHang(
            ho_ten=(ho_ten or "").strip(),
            sdt=cleaned_sdt,
            email=(email or "").strip() or None,
            vai_tro=VaiTro.KHACH_HANG,
            hang_khach=default_tier,
        )
        db.session.add(kh)
        db.session.flush()
        return kh

    def taoLichTrucTiep(self, kh, ds_dv, tg, ghi_chu=None):
        return _create_appointment_record(
            khach_hang=kh,
            ds_dv=ds_dv,
            tg=tg,
            hinh_thuc_dat=HinhThucDat.TRUC_TIEP,
            ghi_chu=ghi_chu,
            le_tan=self,
        )

    def dieuChinhLich(self, id_lich, tg_moi, ds_dv=None, ghi_chu=None):
        lich_hen = db.session.get(LichHen, int(id_lich))
        if lich_hen is None or not lich_hen.co_the_dieu_chinh:
            return False

        services = ds_dv if ds_dv is not None else [ct.dich_vu for ct in lich_hen.chi_tiets if ct.dich_vu]
        total_minutes = sum(int(dv.thoi_luong or 0) for dv in services)
        ket_thuc_moi = tg_moi + timedelta(minutes=total_minutes)

        if lich_hen.ky_thuat_vien is not None:
            ktv = lich_hen.ky_thuat_vien
            if not ktv.kiemTraGioRanh(tg_moi, ket_thuc_moi, exclude_lich_id=lich_hen.id):
                lich_hen._last_error = f"Không thể điều chỉnh sang khung giờ mới vì kỹ thuật viên {ktv.ho_ten} bị trùng giờ."
                return False
            cfg = CauHinhHeThong.get_active()
            so_khach = ktv.demSoKhachTrongNgay(tg_moi.date(), exclude_lich_id=lich_hen.id)
            if so_khach >= cfg.gioi_han_khach_trong_ngay:
                lich_hen._last_error = (
                    f"Không thể điều chỉnh sang ngày {tg_moi.strftime('%d/%m/%Y')} vì kỹ thuật viên {ktv.ho_ten} "
                    f"đã đạt giới hạn {so_khach}/{cfg.gioi_han_khach_trong_ngay} khách/ngày."
                )
                return False

        lich_hen.bat_dau = tg_moi
        lich_hen.ket_thuc = ket_thuc_moi
        lich_hen.le_tan_id = self.id
        if ghi_chu is not None:
            lich_hen.ghi_chu = (ghi_chu or "").strip() or None

        if ds_dv is not None:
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
        return True

    def phanCongKTV(self, lh, ktv):
        if lh is None or not lh.co_the_dieu_chinh:
            return False
        return lh.ganKyThuatVien(ktv, le_tan=self)

    def xacNhanLichHen(self, lh):
        if lh is None or lh.ky_thuat_vien is None:
            return False
        if not lh.kiemTraDieuKienDat(lh.ky_thuat_vien):
            return False
        lh.le_tan_id = self.id
        lh.capNhatTrangThai(TrangThaiLichHen.DA_XAC_NHAN, ly_do=None)
        attach_default_observers(lh)
        lh.notifyObservers(su_kien="XAC_NHAN")
        return True


class KyThuatVien(NhanVien):
    __tablename__ = "ky_thuat_vien"

    id = Column(Integer, ForeignKey("nhan_vien.id"), primary_key=True)
    chuyen_mon = Column(Text, nullable=True)

    __mapper_args__ = {
        "polymorphic_identity": VaiTro.KY_THUAT_VIEN,
    }

    @property
    def ds_chuyen_mon(self):
        return [item.strip() for item in (self.chuyen_mon or "").split(",") if item.strip()]

    def kiemTraGioRanh(self, tg, tl, exclude_lich_id=None):
        """Return True if this technician has no overlapping active appointment.
        `tl` may be an end `datetime`, integer minutes, or `timedelta`."""
        if isinstance(tl, datetime):
            ket_thuc = tl
        elif isinstance(tl, timedelta):
            ket_thuc = tg + tl
        else:
            ket_thuc = tg + timedelta(minutes=int(tl or 0))

        query = LichHen.query.filter(
            LichHen.ky_thuat_vien_id == self.id,
            ~LichHen.trang_thai.in_(INACTIVE_APPOINTMENT_STATUSES),
            LichHen.bat_dau < ket_thuc,
            LichHen.ket_thuc > tg,
        )
        if exclude_lich_id is not None:
            query = query.filter(LichHen.id != exclude_lich_id)
        return query.count() == 0

    def demSoKhachTrongNgay(self, ngay, exclude_lich_id=None):
        """Count active appointments assigned to this technician on the given date."""
        target_date = ngay.date() if isinstance(ngay, datetime) else ngay
        day_start = datetime.combine(target_date, time.min)
        day_end = day_start + timedelta(days=1)

        query = LichHen.query.filter(
            LichHen.ky_thuat_vien_id == self.id,
            ~LichHen.trang_thai.in_(INACTIVE_APPOINTMENT_STATUSES),
            LichHen.bat_dau >= day_start,
            LichHen.bat_dau < day_end,
        )
        if exclude_lich_id is not None:
            query = query.filter(LichHen.id != exclude_lich_id)
        return query.count()


class ThuNgan(NhanVien):
    __tablename__ = "thu_ngan"

    id = Column(Integer, ForeignKey("nhan_vien.id"), primary_key=True)

    __mapper_args__ = {
        "polymorphic_identity": VaiTro.THU_NGAN,
    }


class QuanLySpa(NhanVien):
    __tablename__ = "quan_ly_spa"

    id = Column(Integer, ForeignKey("nhan_vien.id"), primary_key=True)

    __mapper_args__ = {
        "polymorphic_identity": VaiTro.QUAN_LY,
    }


class LichHen(BaseModel):
    __tablename__ = "lich_hen"

    ma_lich_hen = Column(String(30), unique=True, nullable=False)
    bat_dau = Column(DateTime, nullable=False, index=True)
    ket_thuc = Column(DateTime, nullable=False, index=True)
    hinh_thuc_dat = Column(SAEnum(HinhThucDat), default=HinhThucDat.TRUC_TUYEN, nullable=False)
    trang_thai = Column(SAEnum(TrangThaiLichHen), default=TrangThaiLichHen.CHO_XAC_NHAN, nullable=False, index=True)
    ghi_chu = Column(Text, nullable=True)
    ly_do_tu_choi = Column(Text, nullable=True)
    ngay_tao = Column(DateTime, default=datetime.now, nullable=False)

    khach_hang_id = Column(Integer, ForeignKey("khach_hang.id"), nullable=False, index=True)
    le_tan_id = Column(Integer, ForeignKey("le_tan.id"), nullable=True)
    ky_thuat_vien_id = Column(Integer, ForeignKey("ky_thuat_vien.id"), nullable=True, index=True)

    khach_hang = relationship("KhachHang", foreign_keys=[khach_hang_id], backref="lich_hens")
    le_tan = relationship("LeTan", foreign_keys=[le_tan_id], backref="lich_hens_xu_ly")
    ky_thuat_vien = relationship("KyThuatVien", foreign_keys=[ky_thuat_vien_id], backref="lich_hens_phu_trach")
    chi_tiets = relationship("ChiTietLichHen", back_populates="lich_hen", cascade="all, delete-orphan")
    thong_baos = relationship("ThongBaoLichHen", back_populates="lich_hen", cascade="all, delete-orphan")

    def _get_observers(self):
        if not hasattr(self, "_observers") or self._observers is None:
            self._observers = []
        return self._observers

    def attach(self, o):
        observers = self._get_observers()
        if o not in observers:
            observers.append(o)

    def notifyObservers(self, su_kien="XAC_NHAN"):
        return [observer.guiThongBao(self, su_kien=su_kien) for observer in self._get_observers()]

    @property
    def tong_thoi_luong(self):
        return sum((ct.thoi_luong_du_kien or 0) * (ct.so_luong or 1) for ct in self.chi_tiets)

    @property
    def tong_tam_tinh(self):
        return sum(ct.tinhTamTinh() for ct in self.chi_tiets)

    @property
    def co_the_huy(self):
        return self.trang_thai in (TrangThaiLichHen.CHO_XAC_NHAN, TrangThaiLichHen.DA_XAC_NHAN)

    @property
    def co_the_dieu_chinh(self):
        return self.trang_thai in (TrangThaiLichHen.CHO_XAC_NHAN, TrangThaiLichHen.DA_XAC_NHAN)

    def kiemTraDieuKienDat(self, ktv):
        """Validate technician availability, time conflict, and daily customer limit."""
        self._last_error = None
        if ktv is None or not ktv.trang_thai or not ktv.dang_lam_viec:
            self._last_error = "Kỹ thuật viên không hợp lệ hoặc đang tạm ngưng làm việc."
            return False

        if not ktv.kiemTraGioRanh(self.bat_dau, self.ket_thuc, exclude_lich_id=self.id):
            self._last_error = (
                f"Kỹ thuật viên {ktv.ho_ten} bị trùng giờ trong khung "
                f"{self.bat_dau.strftime('%H:%M')} - {self.ket_thuc.strftime('%H:%M')} ngày {self.bat_dau.strftime('%d/%m/%Y')}."
            )
            return False

        cfg = CauHinhHeThong.get_active()
        max_khach = cfg.gioi_han_khach_trong_ngay
        so_khach = ktv.demSoKhachTrongNgay(self.bat_dau.date(), exclude_lich_id=self.id)
        if so_khach >= max_khach:
            self._last_error = (
                f"Kỹ thuật viên {ktv.ho_ten} đã đạt giới hạn {so_khach}/{max_khach} khách trong ngày "
                f"{self.bat_dau.strftime('%d/%m/%Y')}."
            )
            return False

        return True

    def ganKyThuatVien(self, ktv, le_tan=None):
        """Assign technician if time-slot and daily-quota checks pass."""
        if not self.kiemTraDieuKienDat(ktv):
            return False
        self.ky_thuat_vien_id = ktv.id
        self.ky_thuat_vien = ktv
        if isinstance(le_tan, LeTan):
            self.le_tan_id = le_tan.id
            self.le_tan = le_tan
        return True

    def capNhatTrangThai(self, tt, ly_do=None):
        self.trang_thai = tt
        if ly_do is not None:
            self.ly_do_tu_choi = ly_do


class ChiTietLichHen(BaseModel):
    __tablename__ = "chi_tiet_lich_hen"

    lich_hen_id = Column(Integer, ForeignKey("lich_hen.id"), nullable=False)
    dich_vu_id = Column(Integer, ForeignKey("dich_vu.id"), nullable=False)
    so_luong = Column(Integer, default=1, nullable=False)
    don_gia_luc_dat = Column(Float, nullable=False)
    thoi_luong_du_kien = Column(Integer, nullable=False)

    lich_hen = relationship("LichHen", back_populates="chi_tiets")
    dich_vu = relationship("DichVu")

    def tinhTamTinh(self):
        return (self.so_luong or 1) * (self.don_gia_luc_dat or 0.0)


class ThongBaoLichHen(BaseModel):
    __tablename__ = "thong_bao_lich_hen"

    lich_hen_id = Column(Integer, ForeignKey("lich_hen.id"), nullable=False)
    kenh = Column(String(30), nullable=False)
    nguoi_nhan = Column(String(150), nullable=True)
    tieu_de = Column(String(200), nullable=False)
    noi_dung = Column(Text, nullable=False)
    trang_thai_gui = Column(String(30), nullable=False)
    chi_tiet_loi = Column(Text, nullable=True)
    thoi_gian_gui = Column(DateTime, default=datetime.now, nullable=False)

    lich_hen = relationship("LichHen", back_populates="thong_baos")


def _get_mail_setting(key, default=None):
    if has_app_context() and key in current_app.config:
        return current_app.config.get(key)
    return os.environ.get(key, default)


def _build_notification_copy(lh, su_kien):
    khach_ten = lh.khach_hang.ho_ten if lh.khach_hang else "Quý khách"
    ktv_ten = lh.ky_thuat_vien.ho_ten if lh.ky_thuat_vien else "Chưa phân công"
    services_text = ", ".join(
        f"{ct.dich_vu.ten_dich_vu} (x{ct.so_luong})" if ct.dich_vu else f"Dịch vụ #{ct.dich_vu_id}"
        for ct in lh.chi_tiets
    )
    time_range = f"{lh.bat_dau.strftime('%H:%M')} - {lh.ket_thuc.strftime('%H:%M')} ngày {lh.bat_dau.strftime('%d/%m/%Y')}"

    titles = {
        "XAC_NHAN": f"[Spa Thiên Đường] Xác nhận lịch hẹn {lh.ma_lich_hen}",
        "DIEU_CHINH": f"[Spa Thiên Đường] Cập nhật thời gian/dịch vụ lịch hẹn {lh.ma_lich_hen}",
        "TU_CHOI": f"[Spa Thiên Đường] Thông báo từ chối lịch hẹn {lh.ma_lich_hen}",
        "HUY": f"[Spa Thiên Đường] Xác nhận hủy lịch hẹn {lh.ma_lich_hen}",
    }
    tieu_de = titles.get(su_kien, f"[Spa Thiên Đường] Cập nhật lịch hẹn {lh.ma_lich_hen}")

    lines = [
        f"Xin chào {khach_ten},",
        "",
        f"Lịch hẹn {lh.ma_lich_hen} ({lh.hinh_thuc_dat.label}) của bạn hiện có trạng thái: {lh.trang_thai.label}.",
        f"- Thời gian: {time_range}",
        f"- Dịch vụ: {services_text}",
        f"- Tạm tính: {lh.tong_tam_tinh:,.0f}đ",
        f"- Kỹ thuật viên phụ trách: {ktv_ten}",
    ]
    if lh.ly_do_tu_choi:
        lines.append(f"- Lý do / Ghi chú phản hồi: {lh.ly_do_tu_choi}")
    lines.extend(["", "Trân trọng,", "Spa Thiên Đường"])
    return tieu_de, "\n".join(lines)


class ThongBaoObserver(ABC):
    @abstractmethod
    def guiThongBao(self, lh, su_kien="XAC_NHAN"):
        """Send or record a notification for the appointment."""


class ThongBaoEmail(ThongBaoObserver):
    """GmailService implementation using SMTP when configured, with DB/console fallback."""

    def guiThongBao(self, lh, su_kien="XAC_NHAN"):
        recipient = lh.khach_hang.email if lh.khach_hang else None
        tieu_de, noi_dung = _build_notification_copy(lh, su_kien)

        mail_server = _get_mail_setting("MAIL_SERVER", "smtp.gmail.com")
        mail_port = int(_get_mail_setting("MAIL_PORT", 587) or 587)
        mail_username = _get_mail_setting("MAIL_USERNAME")
        mail_password = _get_mail_setting("MAIL_PASSWORD")
        mail_sender = _get_mail_setting("MAIL_SENDER") or mail_username or "no-reply@spathien-duong.local"
        use_tls = str(_get_mail_setting("MAIL_USE_TLS", "true")).lower() in ("1", "true", "yes")
        suppress = bool(_get_mail_setting("MAIL_SUPPRESS_SEND", False))

        trang_thai_gui = "DA_LUU_LOG"
        chi_tiet_loi = None

        if not recipient:
            chi_tiet_loi = "Khách hàng chưa cung cấp email; chỉ lưu log thông báo."
        elif suppress or not mail_username or not mail_password:
            chi_tiet_loi = "Chưa cấu hình MAIL_USERNAME/MAIL_PASSWORD (Gmail SMTP); đã lưu log và xuất console."
            print(f"[GmailService - Fallback Console] To: {recipient} | Subject: {tieu_de}\n{noi_dung}")
        else:
            try:
                msg = EmailMessage()
                msg["Subject"] = tieu_de
                msg["From"] = mail_sender
                msg["To"] = recipient
                msg.set_content(noi_dung)

                with smtplib.SMTP(mail_server, mail_port, timeout=10) as smtp:
                    if use_tls:
                        smtp.starttls()
                    smtp.login(mail_username, mail_password)
                    smtp.send_message(msg)
                trang_thai_gui = "DA_GUI"
            except Exception as exc:
                trang_thai_gui = "LOI_GUI"
                chi_tiet_loi = str(exc)
                print(f"[GmailService - SMTP Error] To: {recipient} | Error: {exc}")

        log = ThongBaoLichHen(
            lich_hen_id=lh.id,
            kenh="EMAIL",
            nguoi_nhan=recipient or "Không có email",
            tieu_de=tieu_de,
            noi_dung=noi_dung,
            trang_thai_gui=trang_thai_gui,
            chi_tiet_loi=chi_tiet_loi,
        )
        db.session.add(log)
        return log


class ThongBaoHeThong(ThongBaoObserver):
    """In-app notification logger stored in thong_bao_lich_hen."""

    def guiThongBao(self, lh, su_kien="XAC_NHAN"):
        recipient = lh.khach_hang.ho_ten if lh.khach_hang else "Khách hàng"
        tieu_de, noi_dung = _build_notification_copy(lh, su_kien)
        log = ThongBaoLichHen(
            lich_hen_id=lh.id,
            kenh="HE_THONG",
            nguoi_nhan=recipient,
            tieu_de=tieu_de,
            noi_dung=noi_dung,
            trang_thai_gui="DA_GUI",
        )
        db.session.add(log)
        return log


def attach_default_observers(lh):
    """Attach standard system and GmailService observers to an appointment."""
    lh.attach(ThongBaoHeThong())
    lh.attach(ThongBaoEmail())


DEFAULT_SERVICES = [
    {
        "dich_vu_id": "DV01",
        "nhom": "Facial",
        "ten_dich_vu": "Massage mặt thư giãn",
        "mo_ta": "Chăm sóc da mặt dịu nhẹ, phù hợp cả làn da nhạy cảm.",
        "thoi_luong": 45,
        "gia": 300000,
    },
    {
        "dich_vu_id": "DV02",
        "nhom": "Facial",
        "ten_dich_vu": "Facial cấp ẩm phục hồi chuyên sâu",
        "mo_ta": "Thanh lọc lỗ chân lông và cấp ẩm tầng sâu cho làn da căng mịn.",
        "thoi_luong": 75,
        "gia": 490000,
    },
    {
        "dich_vu_id": "DV03",
        "nhom": "Head Spa",
        "ten_dich_vu": "Relax Head Spa thảo mộc",
        "mo_ta": "Gội đầu dưỡng sinh làm sạch da đầu, giảm căng thẳng thần kinh.",
        "thoi_luong": 45,
        "gia": 329000,
    },
    {
        "dich_vu_id": "DV04",
        "nhom": "Head Spa",
        "ten_dich_vu": "Combo Cổ Vai Gáy & Gội đầu",
        "mo_ta": "Ấn huyệt trị liệu vùng cổ vai gáy kết hợp dưỡng sinh da đầu.",
        "thoi_luong": 70,
        "gia": 480000,
    },
    {
        "dich_vu_id": "DV05",
        "nhom": "Body",
        "ten_dich_vu": "Massage Body tinh dầu",
        "mo_ta": "Massage toàn thân với tinh dầu thiên nhiên giúp giải tỏa nhức mỏi.",
        "thoi_luong": 60,
        "gia": 450000,
    },
    {
        "dich_vu_id": "DV06",
        "nhom": "Body",
        "ten_dich_vu": "Massage Body đá nóng",
        "mo_ta": "Chườm đá nóng lưu thông khí huyết và phục hồi năng lượng cơ thể.",
        "thoi_luong": 90,
        "gia": 550000,
    },
    {
        "dich_vu_id": "DV07",
        "nhom": "High Tech",
        "ten_dich_vu": "Điều trị mụn ánh sáng IPL",
        "mo_ta": "Làm dịu ổ viêm và kiểm soát bã nhờn bằng ánh sáng sinh học.",
        "thoi_luong": 60,
        "gia": 650000,
    },
    {
        "dich_vu_id": "DV08",
        "nhom": "High Tech",
        "ten_dich_vu": "Nâng cơ trẻ hóa RF",
        "mo_ta": "Săn chắc đường nét khuôn mặt và kích thích tăng sinh collagen.",
        "thoi_luong": 90,
        "gia": 890000,
    },
]


def init_booking_data():
    """Idempotently create booking tables and seed baseline config, services, and demo accounts."""
    db.create_all()

    if DichVu.query.count() == 0:
        for item in DEFAULT_SERVICES:
            db.session.add(DichVu(**item))

    if CauHinhHeThong.query.filter_by(dang_hieu_luc=True).count() == 0:
        db.session.add(
            CauHinhHeThong(
                dang_hieu_luc=True,
                vat=0.1,
                gioi_han_khach_trong_ngay=5,
                ty_le_giam_toi_da=0.2,
                thoi_luong_min=15,
                thoi_luong_max=120,
            )
        )

    default_tier = HangKhachHang.query.filter_by(ten_hang="Thành viên").first()
    if default_tier is None:
        default_tier = HangKhachHang(
            ten_hang="Thành viên",
            ty_le_giam_gia=0.0,
            dieu_kien_toi_thieu=0.0,
            trien_khai=True,
        )
        db.session.add(default_tier)
        db.session.flush()

    for tier_name, rate, threshold in [
        ("Bạc", 0.05, 2000000),
        ("Vàng", 0.10, 5000000),
        ("Kim cương", 0.15, 10000000),
    ]:
        if HangKhachHang.query.filter_by(ten_hang=tier_name).first() is None:
            db.session.add(
                HangKhachHang(
                    ten_hang=tier_name,
                    ty_le_giam_gia=rate,
                    dieu_kien_toi_thieu=threshold,
                    trien_khai=True,
                )
            )

    if User.query.filter_by(ten_dang_nhap="khachhang").first() is None:
        kh = KhachHang(
            ho_ten="Trần Thu Hằng",
            sdt="0901234567",
            email="thuhang@example.com",
            ten_dang_nhap="khachhang",
            vai_tro=VaiTro.KHACH_HANG,
            hang_khach=default_tier,
        )
        kh.set_password("123456")
        db.session.add(kh)

    if User.query.filter_by(ten_dang_nhap="letan").first() is None:
        lt = LeTan(
            ho_ten="Nguyễn Minh Anh",
            sdt="0909000001",
            email="letan@spathien-duong.local",
            ten_dang_nhap="letan",
            vai_tro=VaiTro.LE_TAN,
            ma_nv="NV001",
            ngay_vao_lam=date(2025, 1, 10),
        )
        lt.set_password("123456")
        db.session.add(lt)

    ktv_seeds = [
        ("ktv1", "Lê Thảo Vy", "0909000002", "ktv1@spathien-duong.local", "NV002", "Facial, Head Spa"),
        ("ktv2", "Phạm Ngọc Lan", "0909000003", "ktv2@spathien-duong.local", "NV003", "Body, High Tech"),
        ("ktv3", "Trần Bảo Ngọc", "0909000004", "ktv3@spathien-duong.local", "NV004", "Facial, Body, Head Spa, High Tech"),
    ]
    for username, ho_ten, sdt, email, ma_nv, chuyen_mon in ktv_seeds:
        if User.query.filter_by(ten_dang_nhap=username).first() is None:
            ktv = KyThuatVien(
                ho_ten=ho_ten,
                sdt=sdt,
                email=email,
                ten_dang_nhap=username,
                vai_tro=VaiTro.KY_THUAT_VIEN,
                ma_nv=ma_nv,
                ngay_vao_lam=date(2025, 2, 1),
                chuyen_mon=chuyen_mon,
            )
            ktv.set_password("123456")
            db.session.add(ktv)

    if User.query.filter_by(ten_dang_nhap="quanly").first() is None:
        ql = QuanLySpa(
            ho_ten="Quản trị viên Spa",
            sdt="0909000005",
            email="quanly@spathien-duong.local",
            ten_dang_nhap="quanly",
            vai_tro=VaiTro.QUAN_LY,
            ma_nv="NV005",
            ngay_vao_lam=date(2024, 6, 1),
        )
        ql.set_password("123456")
        db.session.add(ql)

    db.session.commit()

if __name__ == '__main__':
    with app.app_context():
        db.create_all()

        service = [
            {
                "id": 1,
                "dich_vu_id": "DV01",
                "nhom": "Facial",
                "ten_dich_vu": "Massage mặt thư giãn",
                "mo_ta": "Chăm sóc da mặt dịu nhẹ, phù hợp cả làn da nhạy cảm.",
                "thoi_luong": 45,
                "gia": 300000,
            },
            {
                "id": 2,
                "dich_vu_id": "DV02",
                "nhom": "Facial",
                "ten_dich_vu": "Facial cấp ẩm phục hồi chuyên sâu",
                "mo_ta": "Thanh lọc lỗ chân lông và cấp ẩm tầng sâu cho làn da căng mịn.",
                "thoi_luong": 75,
                "gia": 490000,
            },
            {
                "id": 3,
                "dich_vu_id": "DV03",
                "nhom": "Head Spa",
                "ten_dich_vu": "Relax Head Spa thảo mộc",
                "mo_ta": "Gội đầu dưỡng sinh làm sạch da đầu, giảm căng thẳng thần kinh.",
                "thoi_luong": 45,
                "gia": 329000,
            },
            {
                "id": 4,
                "dich_vu_id": "DV04",
                "nhom": "Head Spa",
                "ten_dich_vu": "Combo Cổ Vai Gáy & Gội đầu",
                "mo_ta": "Ấn huyệt trị liệu vùng cổ vai gáy kết hợp dưỡng sinh da đầu.",
                "thoi_luong": 70,
                "gia": 480000,
            },
            {
                "id": 5,
                "dich_vu_id": "DV05",
                "nhom": "Body",
                "ten_dich_vu": "Massage Body tinh dầu",
                "mo_ta": "Massage toàn thân với tinh dầu thiên nhiên giúp giải tỏa nhức mỏi.",
                "thoi_luong": 60,
                "gia": 450000,
            },
            {
                "id": 6,
                "dich_vu_id": "DV06",
                "nhom": "Body",
                "ten_dich_vu": "Massage Body đá nóng",
                "mo_ta": "Chườm đá nóng lưu thông khí huyết và phục hồi năng lượng cơ thể.",
                "thoi_luong": 90,
                "gia": 550000,
            },
            {
                "id": 7,
                "dich_vu_id": "DV07",
                "nhom": "High Tech",
                "ten_dich_vu": "Điều trị mụn ánh sáng IPL",
                "mo_ta": "Làm dịu ổ viêm và kiểm soát bã nhờn bằng ánh sáng sinh học.",
                "thoi_luong": 60,
                "gia": 650000,
            },
            {
                "id": 8,
                "dich_vu_id": "DV08",
                "nhom": "High Tech",
                "ten_dich_vu": "Nâng cơ trẻ hóa RF",
                "mo_ta": "Săn chắc đường nét khuôn mặt và kích thích tăng sinh collagen.",
                "thoi_luong": 90,
                "gia": 890000,
            },
        ]
        for x in service:
            s = DichVu(dich_vu_id=x['dich_vu_id'], nhom=x['nhom'],ten_dich_vu=x['ten_dich_vu'],mo_ta=x['mo_ta'],thoi_luong=x['thoi_luong'],gia=x['gia'])
            db.session.add(s)

        db.session.commit()
        init_booking_data()