from datetime import datetime, date
from werkzeug.security import generate_password_hash, check_password_hash
from app import db


class User(db.Model):
    """Admin / staff login."""
    __tablename__ = "users"

    user_id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    full_name = db.Column(db.String(100))
    role = db.Column(db.String(20), default="Admin")
    is_active = db.Column(db.Boolean, default=True)
    created_date = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class Customer(db.Model):
    __tablename__ = "customers"

    customer_id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(100), nullable=False)
    mobile = db.Column(db.String(15), nullable=False, unique=True)
    email = db.Column(db.String(100))
    address = db.Column(db.String(250))
    bike_number = db.Column(db.String(20), nullable=False)
    bike_model = db.Column(db.String(50))
    created_date = db.Column(db.DateTime, default=datetime.utcnow)

    memberships = db.relationship("Membership", back_populates="customer", lazy="dynamic")
    service_records = db.relationship("ServiceRecord", back_populates="customer", lazy="dynamic")
    spare_part_sales = db.relationship("SparePartSale", back_populates="customer", lazy="dynamic")


class MembershipPackage(db.Model):
    __tablename__ = "membership_packages"

    package_id = db.Column(db.Integer, primary_key=True)
    package_name = db.Column(db.String(100), nullable=False)
    duration_months = db.Column(db.Integer, nullable=False)
    free_washes = db.Column(db.Integer, default=0)
    free_services = db.Column(db.Integer, default=0)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    spare_parts_discount_percent = db.Column(db.Numeric(5, 2), default=0)  # % off spare parts / oil / hardware
    description = db.Column(db.String(500))
    is_active = db.Column(db.Boolean, default=True)

    memberships = db.relationship("Membership", back_populates="package", lazy="dynamic")


class Membership(db.Model):
    __tablename__ = "memberships"

    membership_id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.customer_id"), nullable=False)
    package_id = db.Column(db.Integer, db.ForeignKey("membership_packages.package_id"), nullable=False)
    purchase_date = db.Column(db.DateTime, default=datetime.utcnow)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    total_washes = db.Column(db.Integer, default=0)
    remaining_washes = db.Column(db.Integer, default=0)
    total_services = db.Column(db.Integer, default=0)
    remaining_services = db.Column(db.Integer, default=0)
    amount_paid = db.Column(db.Numeric(10, 2), default=0)
    payment_mode = db.Column(db.String(50))
    is_active = db.Column(db.Boolean, default=True)
    remarks = db.Column(db.String(300))

    customer = db.relationship("Customer", back_populates="memberships")
    package = db.relationship("MembershipPackage", back_populates="memberships")
    service_records = db.relationship("ServiceRecord", back_populates="membership", lazy="dynamic")
    spare_part_sales = db.relationship("SparePartSale", back_populates="membership", lazy="dynamic")

    @property
    def is_currently_active(self):
        return self.is_active and self.end_date >= date.today()


class ServiceRecord(db.Model):
    __tablename__ = "service_records"

    service_id = db.Column(db.Integer, primary_key=True)
    membership_id = db.Column(db.Integer, db.ForeignKey("memberships.membership_id"), nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.customer_id"), nullable=False)
    service_date = db.Column(db.DateTime, default=datetime.utcnow)
    service_type = db.Column(db.String(50), nullable=False)
    description = db.Column(db.String(500))
    is_free = db.Column(db.Boolean, default=True)
    amount_charged = db.Column(db.Numeric(10, 2), default=0)
    serviced_by = db.Column(db.String(100))

    membership = db.relationship("Membership", back_populates="service_records")
    customer = db.relationship("Customer", back_populates="service_records")


class SparePart(db.Model):
    __tablename__ = "spare_parts"

    part_id = db.Column(db.Integer, primary_key=True)
    part_name = db.Column(db.String(100), nullable=False)
    part_code = db.Column(db.String(50))
    price = db.Column(db.Numeric(10, 2), nullable=False)
    stock_qty = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)

    sale_items = db.relationship("SparePartSaleItem", back_populates="part", lazy="dynamic")


class SparePartSale(db.Model):
    __tablename__ = "spare_part_sales"

    sale_id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.customer_id"), nullable=False)
    membership_id = db.Column(db.Integer, db.ForeignKey("memberships.membership_id"), nullable=True)
    sale_date = db.Column(db.DateTime, default=datetime.utcnow)
    subtotal = db.Column(db.Numeric(10, 2), default=0)  # before discount
    discount_percent = db.Column(db.Numeric(5, 2), default=0)
    discount_amount = db.Column(db.Numeric(10, 2), default=0)
    total_amount = db.Column(db.Numeric(10, 2), default=0)  # after discount
    payment_mode = db.Column(db.String(50))
    remarks = db.Column(db.String(300))

    customer = db.relationship("Customer", back_populates="spare_part_sales")
    membership = db.relationship("Membership", back_populates="spare_part_sales")
    items = db.relationship("SparePartSaleItem", back_populates="sale", cascade="all, delete-orphan")


class SparePartSaleItem(db.Model):
    __tablename__ = "spare_part_sale_items"

    sale_item_id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey("spare_part_sales.sale_id"), nullable=False)
    part_id = db.Column(db.Integer, db.ForeignKey("spare_parts.part_id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)

    sale = db.relationship("SparePartSale", back_populates="items")
    part = db.relationship("SparePart", back_populates="sale_items")
