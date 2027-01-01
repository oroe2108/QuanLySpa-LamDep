import math
from flask import render_template, request
from unicodedata import category

from spaapp import app, dao
@app.route("/")
def index():
    services = dao.load_services(kw=request.args.get("kw"),
                                 category=request.args.get("category"),
                                 page=int(request.args.get("page", 1)))
    all_services = dao.load_services(page=None)
    page_size = app.config["PAGE_SIZE"]

    return render_template("index.html",
                           services=services,
                           all_services=all_services,
                           pages=math.ceil(dao.count_services(kw=request.args.get("kw"),
                                                              category=request.args.get("category")) / page_size),
                           current_page=int(request.args.get("page", 1)),
                           kw=request.args.get("kw") or "",
                           category=request.args.get("category") or "")

from spaapp.booking_routes import auth_bp, booking_bp

app.register_blueprint(auth_bp)
app.register_blueprint(booking_bp)

if __name__ == "__main__":
    app.run(debug=True)