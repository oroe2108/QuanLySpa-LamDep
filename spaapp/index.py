import math
from flask import render_template, request
from spaapp import app

# Dữ liệu mẫu tạm cho bước thiết kế giao diện (sẽ thay bằng MySQL + dao.py ở bước sau)
SAMPLE_SERVICES = [
    {
        "id": 1,
        "ma_dich_vu": "DV01",
        "nhom": "Facial",
        "ten_dich_vu": "Massage mặt thư giãn",
        "mo_ta": "Chăm sóc da mặt dịu nhẹ, phù hợp cả làn da nhạy cảm.",
        "thoi_luong": 45,
        "gia": 300000,
    },
    {
        "id": 2,
        "ma_dich_vu": "DV02",
        "nhom": "Facial",
        "ten_dich_vu": "Facial cấp ẩm phục hồi chuyên sâu",
        "mo_ta": "Thanh lọc lỗ chân lông và cấp ẩm tầng sâu cho làn da căng mịn.",
        "thoi_luong": 75,
        "gia": 490000,
    },
    {
        "id": 3,
        "ma_dich_vu": "DV03",
        "nhom": "Head Spa",
        "ten_dich_vu": "Relax Head Spa thảo mộc",
        "mo_ta": "Gội đầu dưỡng sinh làm sạch da đầu, giảm căng thẳng thần kinh.",
        "thoi_luong": 45,
        "gia": 329000,
    },
    {
        "id": 4,
        "ma_dich_vu": "DV04",
        "nhom": "Head Spa",
        "ten_dich_vu": "Combo Cổ Vai Gáy & Gội đầu",
        "mo_ta": "Ấn huyệt trị liệu vùng cổ vai gáy kết hợp dưỡng sinh da đầu.",
        "thoi_luong": 70,
        "gia": 480000,
    },
    {
        "id": 5,
        "ma_dich_vu": "DV05",
        "nhom": "Body",
        "ten_dich_vu": "Massage Body tinh dầu",
        "mo_ta": "Massage toàn thân với tinh dầu thiên nhiên giúp giải tỏa nhức mỏi.",
        "thoi_luong": 60,
        "gia": 450000,
    },
    {
        "id": 6,
        "ma_dich_vu": "DV06",
        "nhom": "Body",
        "ten_dich_vu": "Massage Body đá nóng",
        "mo_ta": "Chườm đá nóng lưu thông khí huyết và phục hồi năng lượng cơ thể.",
        "thoi_luong": 90,
        "gia": 550000,
    },
    {
        "id": 7,
        "ma_dich_vu": "DV07",
        "nhom": "High Tech",
        "ten_dich_vu": "Điều trị mụn ánh sáng IPL",
        "mo_ta": "Làm dịu ổ viêm và kiểm soát bã nhờn bằng ánh sáng sinh học.",
        "thoi_luong": 60,
        "gia": 650000,
    },
    {
        "id": 8,
        "ma_dich_vu": "DV08",
        "nhom": "High Tech",
        "ten_dich_vu": "Nâng cơ trẻ hóa RF",
        "mo_ta": "Săn chắc đường nét khuôn mặt và kích thích tăng sinh collagen.",
        "thoi_luong": 90,
        "gia": 890000,
    },
]


@app.route("/", methods=["GET", "POST"])
def index():
    booking_msg = None
    if request.method == "POST":
        ten_khach = request.form.get("ten_khach")
        dich_vu = request.form.get("dich_vu")
        thoi_gian = request.form.get("thoi_gian")
        booking_msg = (
            f"Đã ghi nhận yêu cầu đặt lịch cho {ten_khach} "
            f"(Dịch vụ: {dich_vu}, Thời gian: {thoi_gian}). "
            f"(Bản demo giao diện — sẽ lưu MySQL ở bước tiếp theo)."
        )

    kw = request.args.get("kw", "").strip()
    category = request.args.get("category", "").strip()
    page = request.args.get("page", 1, type=int)

    filtered = SAMPLE_SERVICES
    if category:
        filtered = [s for s in filtered if s["nhom"].lower() == category.lower()]
    if kw:
        filtered = [s for s in filtered if kw.lower() in s["ten_dich_vu"].lower()]

    per_page = 4
    total = len(filtered)
    pages = max(1, math.ceil(total / per_page))
    start = (page - 1) * per_page
    services_page = filtered[start : start + per_page]

    return render_template(
        "index.html",
        services=services_page,
        all_services=SAMPLE_SERVICES,
        pages=pages,
        current_page=page,
        kw=kw,
        category=category,
        booking_msg=booking_msg,
    )


if __name__ == "__main__":
    app.run(debug=True)