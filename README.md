# Bike Service Membership System (Python)

Platform-independent web app: **Python + Flask + SQLite + Bootstrap 5**

## New / Updated Features

1. **Login / Authentication** – Admin login required for all management screens  
2. **Fully editable Service / Wash records** – Edit type, free/paid, amount, date; quota adjusts automatically  
3. **Membership Invoice with QR Code** – QR encodes Membership ID / public status URL  
4. **Public Membership Status page** – Customer scans QR → sees remaining washes/services, history, spare parts (no login)  
5. **Reports menu** – Membership status search + Expiring soon report  
6. **Spare Parts Sales** – Multi-item sale, stock deduction, link to customer/membership  

## Default Login

```
Username: admin
Password: admin123
```

## Quick Start

```bash
cd BikeServicePython
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
python run.py
```

Open: http://127.0.0.1:5000

You will be redirected to login.

## How QR works

1. Purchase a membership → you are taken to **Invoice** page  
2. Invoice shows a QR code  
3. Customer scans QR → opens `/status/<membership_id>` (public, no login)  
4. Page shows remaining washes/services, full service history, and spare parts purchased  

You can also open Invoice anytime from Membership Detail → **Invoice + QR**.

## Project Structure

```
BikeServicePython/
├── app/
│   ├── models.py        # User, Customer, Membership, Service, SparePart, Sale...
│   ├── routes.py        # All routes including auth, public status, reports, sales
│   ├── templates/
│   │   ├── auth/login.html
│   │   ├── memberships/invoice.html, edit_service.html
│   │   ├── public/status.html
│   │   ├── sales/
│   │   └── reports/
│   └── static/
├── instance/bikeservice.db   # auto-created
├── requirements.txt
└── run.py
```

## Notes

- Paid rates: Wash ₹150, Service ₹500 (change in `routes.py`)  
- Delete `instance/bikeservice.db` to reset everything  
- Change admin password after first login by updating the User record or re-seeding  
