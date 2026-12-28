from sqlalchemy import text
from app.database import engine

print("Connecting to:", engine.url.render_as_string(hide_password=True))

try:
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1")).scalar()
        print("✅ Connected! SELECT 1 =", result)

    with engine.connect() as conn:
        result = conn.execute(text("SELECT version()")).scalar()
        print("PostgreSQL version:", result.split(",")[0])
except Exception as e:
    print("❌ Connection failed:", e) 
    