import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from pathlib import Path

db = SQLAlchemy()


def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get(
        "SECRET_KEY", "bike-service-secret-change-in-production"
    )
    database_url = os.environ.get("DATABASE_URL")
    if database_url:
        if database_url.startswith("postgres://"):
            database_url = database_url.replace("postgres://", "postgresql://", 1)
        app.config["SQLALCHEMY_DATABASE_URI"] = database_url
    else:
        db_path = Path(__file__).resolve().parent.parent / "instance" / "bikeservice.db"
        db_path.parent.mkdir(parents=True, exist_ok=True)
        app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)

    from app import models  # noqa: F401
    from app.routes import register_blueprints
    register_blueprints(app)

    with app.app_context():
        db.create_all()
        ensure_schema()
        seed_data()

    return app



def ensure_schema():
    """Add new columns on existing DBs (SQLite / Postgres)."""
    from sqlalchemy import text, inspect
    insp = inspect(db.engine)
    tables = insp.get_table_names()
    with db.engine.begin() as conn:
        if "membership_packages" in tables:
            cols = {c["name"] for c in insp.get_columns("membership_packages")}
            if "spare_parts_discount_percent" not in cols:
                conn.execute(text(
                    "ALTER TABLE membership_packages "
                    "ADD COLUMN spare_parts_discount_percent NUMERIC(5,2) DEFAULT 0"
                ))
        if "spare_part_sales" in tables:
            cols = {c["name"] for c in insp.get_columns("spare_part_sales")}
            if "subtotal" not in cols:
                conn.execute(text(
                    "ALTER TABLE spare_part_sales ADD COLUMN subtotal NUMERIC(10,2) DEFAULT 0"
                ))
            if "discount_percent" not in cols:
                conn.execute(text(
                    "ALTER TABLE spare_part_sales ADD COLUMN discount_percent NUMERIC(5,2) DEFAULT 0"
                ))
            if "discount_amount" not in cols:
                conn.execute(text(
                    "ALTER TABLE spare_part_sales ADD COLUMN discount_amount NUMERIC(10,2) DEFAULT 0"
                ))


def seed_data():
    from app.models import MembershipPackage, User

    if MembershipPackage.query.count() == 0:
        packages = [
            MembershipPackage(
                package_name="Silver", duration_months=6,
                free_washes=6, free_services=1, price=2499,
                spare_parts_discount_percent=5,
                description="6 months membership with 6 free washes, 1 free service, 5% spare parts discount",
                is_active=True,
            ),
            MembershipPackage(
                package_name="Gold", duration_months=12,
                free_washes=12, free_services=2, price=4499,
                spare_parts_discount_percent=10,
                description="12 months membership with 12 free washes, 2 free services, 10% spare parts discount",
                is_active=True,
            ),
            MembershipPackage(
                package_name="Platinum", duration_months=12,
                free_washes=24, free_services=4, price=7999,
                spare_parts_discount_percent=15,
                description="Premium 12 months with 24 free washes, 4 free services, 15% spare parts discount",
                is_active=True,
            ),
        ]
        db.session.add_all(packages)
        db.session.commit()

    if User.query.count() == 0:
        admin = User(username="admin", full_name="Administrator", role="Admin")
        admin.set_password("admin123")
        db.session.add(admin)
        db.session.commit()
