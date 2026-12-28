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