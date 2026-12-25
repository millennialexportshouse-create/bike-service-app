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
        seed_data()

    return app


def seed_data():
    from app.models import MembershipPackage, User

    if MembershipPackage.query.count() == 0:
        packages = [
            MembershipPackage(
                package_name="Silver", duration_months=6,
                free_washes=6, free_services=1, price=2499,
                description="6 months membership with 6 free washes and 1 free service",
                is_active=True,
            ),
            MembershipPackage(
                package_name="Gold", duration_months=12,
                free_washes=12, free_services=2, price=4499,
                description="12 months membership with 12 free washes and 2 free services",
                is_active=True,
            ),
            MembershipPackage(
                package_name="Platinum", duration_months=12,
                free_washes=24, free_services=4, price=7999,
                description="Premium 12 months with 24 free washes and 4 free services",
                is_active=True,
            ),
        ]
        db.session.add_all(packages)
        db.session.commit()

    if User.query.count() == 0:
        admin = User(username="admin", full_name="Administrator", role="Admin")
        admin.set_password("BuRK#2026&Scooty")
        db.session.add(admin)
        db.session.commit()
<!--
# TEMP: reset admin password once — remove after login works
    admin = User.query.filter_by(username="admin").first()
    if admin:
        admin.set_password("BuRK#2026&Scooty")
        db.session.commit()
-->
