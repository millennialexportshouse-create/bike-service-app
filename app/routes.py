from datetime import datetime, date, timedelta
from functools import wraps
from io import BytesIO
import base64

from flask import (
    Blueprint, render_template, request, redirect, url_for,
    flash, session, abort, send_file
)
from app import db
from app.models import (
    User, Customer, MembershipPackage, Membership, ServiceRecord,
    SparePart, SparePartSale, SparePartSaleItem
)

# Blueprints
auth_bp = Blueprint("auth", __name__)
main_bp = Blueprint("main", __name__)
customers_bp = Blueprint("customers", __name__, url_prefix="/customers")
memberships_bp = Blueprint("memberships", __name__, url_prefix="/memberships")
packages_bp = Blueprint("packages", __name__, url_prefix="/packages")
spareparts_bp = Blueprint("spareparts", __name__, url_prefix="/spareparts")
sales_bp = Blueprint("sales", __name__, url_prefix="/sales")
reports_bp = Blueprint("reports", __name__, url_prefix="/reports")
public_bp = Blueprint("public", __name__, url_prefix="/status")


def register_blueprints(app):
    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(customers_bp)
    app.register_blueprint(memberships_bp)
    app.register_blueprint(packages_bp)
    app.register_blueprint(spareparts_bp)
    app.register_blueprint(sales_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(public_bp)


# -------------------- Auth helpers --------------------
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please login to continue.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return f(*args, **kwargs)
    return decorated


def add_months(start: date, months: int) -> date:
    month = start.month - 1 + months
    year = start.year + month // 12
    month = month % 12 + 1
    days_in_month = [31,
        29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28,
        31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1]
    day = min(start.day, days_in_month)
    return date(year, month, day)



def get_active_membership(customer_id):
    """Return current active membership for customer, or None."""
    if not customer_id:
        return None
    return (
        Membership.query
        .filter(
            Membership.customer_id == customer_id,
            Membership.is_active == True,
            Membership.end_date >= date.today(),
        )
        .order_by(Membership.end_date.desc())
        .first()
    )


def membership_spare_discount_percent(membership):
    if not membership or not membership.package:
        return 0.0
    try:
        return float(membership.package.spare_parts_discount_percent or 0)
    except (TypeError, ValueError):
        return 0.0



def generate_qr_base64(data: str) -> str:
    """Return base64 PNG of QR code for embedding in HTML."""
    try:
        import qrcode
        from qrcode.image.pil import PilImage
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=2,
            image_factory=PilImage,
        )
        qr.add_data(data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        return base64.b64encode(buf.read()).decode("ascii")
    except Exception as exc:
        # Keep empty so template can fall back to client-side QR
        print(f"[QR] generation failed: {exc}")
        return ""


def generate_qr_png_bytes(data: str):
    """Return raw PNG bytes for a QR code, or None on failure."""
    try:
        import qrcode
        from qrcode.image.pil import PilImage
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=2,
            image_factory=PilImage,
        )
        qr.add_data(data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        return buf.read()
    except Exception as exc:
        print(f"[QR] PNG generation failed: {exc}")
        return None


# -------------------- Auth --------------------
@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("main.index"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username, is_active=True).first()
        if user and user.check_password(password):
            session["user_id"] = user.user_id
            session["username"] = user.username
            session["full_name"] = user.full_name or user.username
            session["role"] = user.role
            flash(f"Welcome, {session['full_name']}!", "success")
            next_url = request.args.get("next") or url_for("main.index")
            return redirect(next_url)
        flash("Invalid username or password.", "danger")
    return render_template("auth/login.html")


@auth_bp.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("auth.login"))


# -------------------- Dashboard --------------------
@main_bp.route("/")
@login_required
def index():
    total_customers = Customer.query.count()
    active_memberships = Membership.query.filter(
        Membership.is_active == True,
        Membership.end_date >= date.today()
    ).count()
    expiring_soon = Membership.query.filter(
        Membership.is_active == True,
        Membership.end_date >= date.today(),
        Membership.end_date <= date.today() + timedelta(days=30)
    ).count()
    today_services = ServiceRecord.query.filter(
        db.func.date(ServiceRecord.service_date) == date.today()
    ).count()
    recent = (
        ServiceRecord.query
        .order_by(ServiceRecord.service_date.desc())
        .limit(8)
        .all()
    )
    return render_template(
        "index.html",
        total_customers=total_customers,
        active_memberships=active_memberships,
        expiring_soon=expiring_soon,
        today_services=today_services,
        recent=recent,
    )


# -------------------- Customers --------------------
@customers_bp.route("/")
@login_required
def list_customers():
    search = request.args.get("search", "").strip()
    q = Customer.query
    if search:
        like = f"%{search}%"
        q = q.filter(db.or_(
            Customer.full_name.ilike(like),
            Customer.mobile.ilike(like),
            Customer.bike_number.ilike(like),
        ))
    customers = q.order_by(Customer.created_date.desc()).all()
    return render_template("customers/list.html", customers=customers, search=search)


@customers_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_customer():
    if request.method == "POST":
        mobile = request.form.get("mobile", "").strip()
        if Customer.query.filter_by(mobile=mobile).first():
            flash("This mobile number is already registered.", "danger")
            return render_template("customers/form.html", customer=None, form=request.form)
        customer = Customer(
            full_name=request.form["full_name"].strip(),
            mobile=mobile,
            email=request.form.get("email") or None,
            address=request.form.get("address") or None,
            bike_number=request.form["bike_number"].strip(),
            bike_model=request.form.get("bike_model") or None,
        )
        db.session.add(customer)
        db.session.commit()
        flash("Customer created successfully.", "success")
        return redirect(url_for("customers.detail", id=customer.customer_id))
    return render_template("customers/form.html", customer=None, form=None)


@customers_bp.route("/<int:id>")
@login_required
def detail(id):
    customer = Customer.query.get_or_404(id)
    memberships = customer.memberships.order_by(Membership.purchase_date.desc()).all()
    active = next((m for m in memberships if m.is_currently_active), None)
    services = customer.service_records.order_by(ServiceRecord.service_date.desc()).limit(20).all()
    sales = customer.spare_part_sales.order_by(SparePartSale.sale_date.desc()).limit(10).all()
    return render_template(
        "customers/detail.html",
        customer=customer, memberships=memberships,
        active_membership=active, services=services, sales=sales,
    )


@customers_bp.route("/<int:id>/edit", methods=["GET", "POST"])
@login_required
def edit_customer(id):
    customer = Customer.query.get_or_404(id)
    if request.method == "POST":
        mobile = request.form.get("mobile", "").strip()
        existing = Customer.query.filter(
            Customer.mobile == mobile, Customer.customer_id != id
        ).first()
        if existing:
            flash("This mobile number is already registered.", "danger")
            return render_template("customers/form.html", customer=customer, form=request.form)
        customer.full_name = request.form["full_name"].strip()
        customer.mobile = mobile
        customer.email = request.form.get("email") or None
        customer.address = request.form.get("address") or None
        customer.bike_number = request.form["bike_number"].strip()
        customer.bike_model = request.form.get("bike_model") or None
        db.session.commit()
        flash("Customer updated.", "success")
        return redirect(url_for("customers.detail", id=id))
    return render_template("customers/form.html", customer=customer, form=None)


@customers_bp.route("/<int:id>/delete", methods=["POST"])
@login_required
def delete_customer(id):
    customer = Customer.query.get_or_404(id)
    if customer.memberships.count() > 0:
        flash("Cannot delete customer who has membership records.", "danger")
        return redirect(url_for("customers.detail", id=id))
    db.session.delete(customer)
    db.session.commit()
    flash("Customer deleted.", "success")
    return redirect(url_for("customers.list_customers"))


# -------------------- Memberships --------------------
@memberships_bp.route("/")
@login_required
def list_memberships():
    memberships = Membership.query.order_by(Membership.purchase_date.desc()).all()
    return render_template("memberships/list.html", memberships=memberships)


@memberships_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_membership():
    customers = Customer.query.order_by(Customer.full_name).all()
    packages = MembershipPackage.query.filter_by(is_active=True).order_by(MembershipPackage.price).all()
    preselect = request.args.get("customer_id", type=int)

    if request.method == "POST":
        package = MembershipPackage.query.get(request.form.get("package_id", type=int))
        if not package:
            flash("Invalid package.", "danger")
            return render_template("memberships/form.html", customers=customers, packages=packages, preselect=preselect)
        start = datetime.strptime(request.form["start_date"], "%Y-%m-%d").date()
        end = add_months(start, package.duration_months)
        membership = Membership(
            customer_id=request.form.get("customer_id", type=int),
            package_id=package.package_id,
            start_date=start, end_date=end,
            total_washes=package.free_washes, remaining_washes=package.free_washes,
            total_services=package.free_services, remaining_services=package.free_services,
            amount_paid=package.price,
            payment_mode=request.form.get("payment_mode"),
            remarks=request.form.get("remarks") or None,
            is_active=True,
        )
        db.session.add(membership)
        db.session.commit()
        flash(f"Membership purchased. Valid till {end.strftime('%d-%b-%Y')}.", "success")
        return redirect(url_for("memberships.invoice", id=membership.membership_id))
    return render_template("memberships/form.html", customers=customers, packages=packages, preselect=preselect)


@memberships_bp.route("/<int:id>")
@login_required
def membership_detail(id):
    membership = Membership.query.get_or_404(id)
    services = membership.service_records.order_by(ServiceRecord.service_date.desc()).all()
    sales = membership.spare_part_sales.order_by(SparePartSale.sale_date.desc()).all()
    return render_template("memberships/detail.html", membership=membership, services=services, sales=sales)



@memberships_bp.route("/<int:id>/edit", methods=["GET", "POST"])
@login_required
def edit_membership(id):
    membership = Membership.query.get_or_404(id)
    packages = MembershipPackage.query.order_by(MembershipPackage.price).all()
    customers = Customer.query.order_by(Customer.full_name).all()

    if request.method == "POST":
        membership.customer_id = request.form.get("customer_id", type=int) or membership.customer_id
        package_id = request.form.get("package_id", type=int)
        if package_id:
            membership.package_id = package_id
        try:
            membership.start_date = datetime.strptime(request.form["start_date"], "%Y-%m-%d").date()
            membership.end_date = datetime.strptime(request.form["end_date"], "%Y-%m-%d").date()
        except (KeyError, ValueError):
            flash("Invalid dates.", "danger")
            return render_template(
                "memberships/edit.html",
                membership=membership, packages=packages, customers=customers,
            )
        membership.total_washes = int(request.form.get("total_washes") or membership.total_washes)
        membership.remaining_washes = int(request.form.get("remaining_washes") or 0)
        membership.total_services = int(request.form.get("total_services") or membership.total_services)
        membership.remaining_services = int(request.form.get("remaining_services") or 0)
        membership.amount_paid = float(request.form.get("amount_paid") or membership.amount_paid)
        membership.payment_mode = request.form.get("payment_mode") or membership.payment_mode
        membership.remarks = request.form.get("remarks") or None
        membership.is_active = request.form.get("is_active") == "on"
        db.session.commit()
        flash("Membership updated.", "success")
        return redirect(url_for("memberships.membership_detail", id=id))

    return render_template(
        "memberships/edit.html",
        membership=membership, packages=packages, customers=customers,
    )


@memberships_bp.route("/<int:id>/invoice")
@login_required
def invoice(id):
    membership = Membership.query.get_or_404(id)
    # Public status URL that QR will encode (used by server + client QR)
    status_url = url_for(
        "public.membership_status",
        membership_id=membership.membership_id,
        _external=True,
    )
    qr_b64 = generate_qr_base64(status_url)
    return render_template(
        "memberships/invoice.html",
        membership=membership,
        qr_b64=qr_b64,
        status_url=status_url,
    )


@memberships_bp.route("/<int:id>/qr.png")
@login_required
def membership_qr_png(id):
    """Serve QR as PNG image (fallback if base64 embed fails)."""
    membership = Membership.query.get_or_404(id)
    status_url = url_for(
        "public.membership_status",
        membership_id=membership.membership_id,
        _external=True,
    )
    png = generate_qr_png_bytes(status_url)
    if not png:
        abort(404)
    return send_file(BytesIO(png), mimetype="image/png", download_name=f"membership-{id}-qr.png")


@memberships_bp.route("/<int:id>/record", methods=["GET", "POST"])
@login_required
def record_service(id):
    membership = Membership.query.get_or_404(id)
    if not membership.is_currently_active:
        flash("This membership is expired or inactive.", "danger")
        return redirect(url_for("customers.detail", id=membership.customer_id))

    if request.method == "POST":
        service_type = request.form.get("service_type")
        description = request.form.get("description") or None
        serviced_by = request.form.get("serviced_by") or None
        is_free = True
        amount = 0

        if service_type == "Wash":
            if membership.remaining_washes > 0:
                membership.remaining_washes -= 1
            else:
                is_free = False
                amount = 150
        elif service_type == "Service":
            if membership.remaining_services > 0:
                membership.remaining_services -= 1
            else:
                is_free = False
                amount = 500
        else:
            flash("Invalid service type.", "danger")
            return redirect(url_for("memberships.record_service", id=id))

        record = ServiceRecord(
            membership_id=membership.membership_id,
            customer_id=membership.customer_id,
            service_type=service_type,
            description=description,
            is_free=is_free,
            amount_charged=amount,
            serviced_by=serviced_by,
        )
        db.session.add(record)
        db.session.commit()
        status = "Free" if is_free else f"Paid ₹{amount}"
        flash(
            f"{service_type} recorded ({status}). "
            f"Remaining → Washes: {membership.remaining_washes}, Services: {membership.remaining_services}",
            "success",
        )
        return redirect(url_for("customers.detail", id=membership.customer_id))
    return render_template("memberships/record.html", membership=membership)


# Fully editable service record
@memberships_bp.route("/service/<int:service_id>/edit", methods=["GET", "POST"])
@login_required
def edit_service(service_id):
    record = ServiceRecord.query.get_or_404(service_id)
    membership = record.membership

    if request.method == "POST":
        old_type = record.service_type
        old_free = record.is_free
        new_type = request.form.get("service_type")
        new_desc = request.form.get("description") or None
        new_by = request.form.get("serviced_by") or None
        new_free = request.form.get("is_free") == "on"
        new_amount = float(request.form.get("amount_charged") or 0)
        service_date_str = request.form.get("service_date")

        # Adjust quotas if type or free-status changed
        def restore_quota(stype, was_free):
            if was_free:
                if stype == "Wash":
                    membership.remaining_washes += 1
                elif stype == "Service":
                    membership.remaining_services += 1

        def consume_quota(stype, is_free_flag):
            if is_free_flag:
                if stype == "Wash" and membership.remaining_washes > 0:
                    membership.remaining_washes -= 1
                    return True
                if stype == "Service" and membership.remaining_services > 0:
                    membership.remaining_services -= 1
                    return True
                return False
            return True

        # Restore old quota
        restore_quota(old_type, old_free)

        # Apply new
        if new_free:
            ok = consume_quota(new_type, True)
            if not ok:
                # revert restore
                consume_quota(old_type, old_free)
                flash("Not enough remaining free quota for this change.", "danger")
                return render_template("memberships/edit_service.html", record=record, membership=membership)
            new_amount = 0
        else:
            # paid – no quota change beyond restore
            pass

        record.service_type = new_type
        record.description = new_desc
        record.serviced_by = new_by
        record.is_free = new_free
        record.amount_charged = new_amount
        if service_date_str:
            try:
                record.service_date = datetime.strptime(service_date_str, "%Y-%m-%dT%H:%M")
            except ValueError:
                try:
                    record.service_date = datetime.strptime(service_date_str, "%Y-%m-%d %H:%M")
                except ValueError:
                    pass

        db.session.commit()
        flash("Service record updated.", "success")
        return redirect(url_for("memberships.membership_detail", id=membership.membership_id))

    return render_template("memberships/edit_service.html", record=record, membership=membership)


@memberships_bp.route("/service/<int:service_id>/delete", methods=["POST"])
@login_required
def delete_service(service_id):
    record = ServiceRecord.query.get_or_404(service_id)
    membership = record.membership
    # Restore quota if it was free
    if record.is_free:
        if record.service_type == "Wash":
            membership.remaining_washes += 1
        elif record.service_type == "Service":
            membership.remaining_services += 1
    db.session.delete(record)
    db.session.commit()
    flash("Service record deleted and quota restored if applicable.", "success")
    return redirect(url_for("memberships.membership_detail", id=membership.membership_id))


# -------------------- Packages --------------------
@packages_bp.route("/")
@login_required
def list_packages():
    packages = MembershipPackage.query.order_by(MembershipPackage.price).all()
    return render_template("packages/list.html", packages=packages)


@packages_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_package():
    if request.method == "POST":
        pkg = MembershipPackage(
            package_name=request.form["package_name"].strip(),
            duration_months=int(request.form["duration_months"]),
            free_washes=int(request.form.get("free_washes") or 0),
            free_services=int(request.form.get("free_services") or 0),
            price=float(request.form["price"]),
            spare_parts_discount_percent=float(request.form.get("spare_parts_discount_percent") or 0),
            description=request.form.get("description") or None,
            is_active=request.form.get("is_active") == "on",
        )
        db.session.add(pkg)
        db.session.commit()
        flash("Package created.", "success")
        return redirect(url_for("packages.list_packages"))
    return render_template("packages/form.html", package=None)


@packages_bp.route("/<int:id>/edit", methods=["GET", "POST"])
@login_required
def edit_package(id):
    package = MembershipPackage.query.get_or_404(id)
    if request.method == "POST":
        package.package_name = request.form["package_name"].strip()
        package.duration_months = int(request.form["duration_months"])
        package.free_washes = int(request.form.get("free_washes") or 0)
        package.free_services = int(request.form.get("free_services") or 0)
        package.price = float(request.form["price"])
        package.spare_parts_discount_percent = float(request.form.get("spare_parts_discount_percent") or 0)
        package.description = request.form.get("description") or None
        package.is_active = request.form.get("is_active") == "on"
        db.session.commit()
        flash("Package updated.", "success")
        return redirect(url_for("packages.list_packages"))
    return render_template("packages/form.html", package=package)


# -------------------- Spare Parts --------------------
@spareparts_bp.route("/")
@login_required
def list_parts():
    parts = SparePart.query.order_by(SparePart.part_name).all()
    return render_template("spareparts/list.html", parts=parts)


@spareparts_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_part():
    if request.method == "POST":
        part = SparePart(
            part_name=request.form["part_name"].strip(),
            part_code=request.form.get("part_code") or None,
            price=float(request.form["price"]),
            stock_qty=int(request.form.get("stock_qty") or 0),
            is_active=request.form.get("is_active") == "on",
        )
        db.session.add(part)
        db.session.commit()
        flash("Spare part added.", "success")
        return redirect(url_for("spareparts.list_parts"))
    return render_template("spareparts/form.html", part=None)


@spareparts_bp.route("/<int:id>/edit", methods=["GET", "POST"])
@login_required
def edit_part(id):
    part = SparePart.query.get_or_404(id)
    if request.method == "POST":
        part.part_name = request.form["part_name"].strip()
        part.part_code = request.form.get("part_code") or None
        part.price = float(request.form["price"])
        part.stock_qty = int(request.form.get("stock_qty") or 0)
        part.is_active = request.form.get("is_active") == "on"
        db.session.commit()
        flash("Spare part updated.", "success")
        return redirect(url_for("spareparts.list_parts"))
    return render_template("spareparts/form.html", part=part)


# -------------------- Spare Parts Sales --------------------
@sales_bp.route("/")
@login_required
def list_sales():
    sales = SparePartSale.query.order_by(SparePartSale.sale_date.desc()).limit(50).all()
    return render_template("sales/list.html", sales=sales)


@sales_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_sale():
    customers = Customer.query.order_by(Customer.full_name).all()
    parts = SparePart.query.filter_by(is_active=True).order_by(SparePart.part_name).all()
    preselect = request.args.get("customer_id", type=int)

    if request.method == "POST":
        customer_id = request.form.get("customer_id", type=int)
        membership_id = request.form.get("membership_id", type=int) or None
        payment_mode = request.form.get("payment_mode")
        remarks = request.form.get("remarks") or None

        part_ids = request.form.getlist("part_id[]")
        quantities = request.form.getlist("quantity[]")

        if not part_ids:
            flash("Add at least one part.", "danger")
            return render_template("sales/form.html", customers=customers, parts=parts, preselect=preselect)

        # Auto-link active membership and discount if not provided
        active_mem = get_active_membership(customer_id)
        if not membership_id and active_mem:
            membership_id = active_mem.membership_id
        mem_obj = Membership.query.get(membership_id) if membership_id else active_mem
        disc_pct = membership_spare_discount_percent(mem_obj)

        sale = SparePartSale(
            customer_id=customer_id,
            membership_id=membership_id if membership_id else None,
            payment_mode=payment_mode,
            remarks=remarks,
            subtotal=0,
            discount_percent=disc_pct,
            discount_amount=0,
            total_amount=0,
        )
        db.session.add(sale)
        db.session.flush()

        subtotal = 0
        for pid, qty_str in zip(part_ids, quantities):
            part = SparePart.query.get(int(pid))
            qty = int(qty_str or 1)
            if not part or qty <= 0:
                continue
            if part.stock_qty < qty:
                db.session.rollback()
                flash(f"Insufficient stock for {part.part_name}. Available: {part.stock_qty}", "danger")
                return render_template("sales/form.html", customers=customers, parts=parts, preselect=preselect)
            amount = float(part.price) * qty
            item = SparePartSaleItem(
                sale_id=sale.sale_id,
                part_id=part.part_id,
                quantity=qty,
                unit_price=part.price,
                amount=amount,
            )
            part.stock_qty -= qty
            db.session.add(item)
            subtotal += amount

        disc_amt = round(subtotal * disc_pct / 100.0, 2)
        sale.subtotal = subtotal
        sale.discount_percent = disc_pct
        sale.discount_amount = disc_amt
        sale.total_amount = round(subtotal - disc_amt, 2)
        db.session.commit()
        msg = f"Sale recorded. Subtotal ₹{subtotal:,.0f}"
        if disc_pct > 0:
            msg += f" − {disc_pct:g}% member discount ₹{disc_amt:,.0f}"
        msg += f" = Total ₹{float(sale.total_amount):,.0f}"
        flash(msg, "success")
        return redirect(url_for("sales.sale_detail", id=sale.sale_id))

    return render_template("sales/form.html", customers=customers, parts=parts, preselect=preselect)


@sales_bp.route("/<int:id>")
@login_required
def sale_detail(id):
    sale = SparePartSale.query.get_or_404(id)
    return render_template("sales/detail.html", sale=sale)


@sales_bp.route("/<int:id>/print")
@login_required
def sale_invoice(id):
    sale = SparePartSale.query.get_or_404(id)
    return render_template("sales/invoice.html", sale=sale)


# -------------------- Reports (Admin) --------------------

@sales_bp.route("/<int:id>/edit", methods=["GET", "POST"])
@login_required
def edit_sale(id):
    sale = SparePartSale.query.get_or_404(id)
    customers = Customer.query.order_by(Customer.full_name).all()
    parts = SparePart.query.filter_by(is_active=True).order_by(SparePart.part_name).all()

    if request.method == "POST":
        # Restore stock from old items
        for item in list(sale.items):
            if item.part:
                item.part.stock_qty += item.quantity
            db.session.delete(item)
        db.session.flush()

        sale.customer_id = request.form.get("customer_id", type=int) or sale.customer_id
        mid = request.form.get("membership_id", type=int)
        sale.membership_id = mid if mid else None
        sale.payment_mode = request.form.get("payment_mode") or sale.payment_mode
        sale.remarks = request.form.get("remarks") or None

        part_ids = request.form.getlist("part_id[]")
        quantities = request.form.getlist("quantity[]")
        if not part_ids:
            db.session.rollback()
            flash("Add at least one part.", "danger")
            return render_template(
                "sales/edit.html", sale=sale, customers=customers, parts=parts
            )

        subtotal = 0
        for pid, qty_str in zip(part_ids, quantities):
            part = SparePart.query.get(int(pid))
            qty = int(qty_str or 1)
            if not part or qty <= 0:
                continue
            if part.stock_qty < qty:
                db.session.rollback()
                flash(f"Insufficient stock for {part.part_name}. Available: {part.stock_qty}", "danger")
                sale = SparePartSale.query.get_or_404(id)
                return render_template(
                    "sales/edit.html", sale=sale, customers=customers, parts=parts
                )
            amount = float(part.price) * qty
            item = SparePartSaleItem(
                sale_id=sale.sale_id,
                part_id=part.part_id,
                quantity=qty,
                unit_price=part.price,
                amount=amount,
            )
            part.stock_qty -= qty
            db.session.add(item)
            subtotal += amount

        mem_obj = None
        if sale.membership_id:
            mem_obj = Membership.query.get(sale.membership_id)
        if not mem_obj:
            mem_obj = get_active_membership(sale.customer_id)
            if mem_obj:
                sale.membership_id = mem_obj.membership_id
        disc_pct = membership_spare_discount_percent(mem_obj)
        disc_amt = round(subtotal * disc_pct / 100.0, 2)
        sale.subtotal = subtotal
        sale.discount_percent = disc_pct
        sale.discount_amount = disc_amt
        sale.total_amount = round(subtotal - disc_amt, 2)
        db.session.commit()
        flash("Sale updated.", "success")
        return redirect(url_for("sales.sale_detail", id=sale.sale_id))

    return render_template("sales/edit.html", sale=sale, customers=customers, parts=parts)


@sales_bp.route("/<int:id>/delete", methods=["POST"])
@login_required
def delete_sale(id):
    sale = SparePartSale.query.get_or_404(id)
    for item in sale.items:
        if item.part:
            item.part.stock_qty += item.quantity
    db.session.delete(sale)
    db.session.commit()
    flash("Sale deleted and stock restored.", "success")
    return redirect(url_for("sales.list_sales"))


@reports_bp.route("/")
@login_required
def reports_home():
    return render_template("reports/index.html")


@reports_bp.route("/membership-status")
@login_required
def membership_status_report():
    search = request.args.get("search", "").strip()
    status_filter = request.args.get("status", "all")  # all / active / expired

    q = Membership.query.join(Customer).join(MembershipPackage)
    if search:
        like = f"%{search}%"
        q = q.filter(db.or_(
            Customer.full_name.ilike(like),
            Customer.mobile.ilike(like),
            Customer.bike_number.ilike(like),
        ))
    memberships = q.order_by(Membership.end_date.desc()).all()

    if status_filter == "active":
        memberships = [m for m in memberships if m.is_currently_active]
    elif status_filter == "expired":
        memberships = [m for m in memberships if not m.is_currently_active]

    return render_template(
        "reports/membership_status.html",
        memberships=memberships, search=search, status_filter=status_filter
    )


@reports_bp.route("/expiring")
@login_required
def expiring_report():
    days = request.args.get("days", 30, type=int)
    memberships = Membership.query.filter(
        Membership.is_active == True,
        Membership.end_date >= date.today(),
        Membership.end_date <= date.today() + timedelta(days=days)
    ).order_by(Membership.end_date).all()
    return render_template("reports/expiring.html", memberships=memberships, days=days)


# -------------------- Public Membership Status (QR) --------------------
@public_bp.route("/<int:membership_id>")
def membership_status(membership_id):
    """Public page – no login required. Opened via QR code."""
    membership = Membership.query.get_or_404(membership_id)
    services = membership.service_records.order_by(ServiceRecord.service_date.desc()).all()
    sales = membership.spare_part_sales.order_by(SparePartSale.sale_date.desc()).all()
    return render_template(
        "public/status.html",
        membership=membership, services=services, sales=sales
    )
