# Deploy on Railway

1. Push this folder to a GitHub repository.
2. In Railway: New project → Deploy from GitHub repo.
3. Add PostgreSQL plugin; Railway sets DATABASE_URL automatically.
4. Variables: SECRET_KEY=long-random-string
5. Settings → Deploy: Start Command = gunicorn wsgi:app --bind 0.0.0.0:$PORT
6. Generate domain under Settings → Networking.
7. Login: admin / admin123 — change password after first login.
