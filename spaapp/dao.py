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