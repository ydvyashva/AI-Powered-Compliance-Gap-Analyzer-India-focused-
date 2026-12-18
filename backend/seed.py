import os
os.environ.setdefault("DATABASE_URL","sqlite:///./complyindia.db")
from app.db import Base, engine, SessionLocal
from app.models import Organization, User, Membership
from app.auth import hash_password
Base.metadata.create_all(engine)
db=SessionLocal()
if not db.query(User).filter(User.email=="demo@complyindia.local").first():
    user=User(name="Demo User",email="demo@complyindia.local",password_hash=hash_password("demo123"))
    db.add(user);db.flush()
    org=Organization(name="Acme Consulting",industry="Consulting",processes_personal_data=True)
    db.add(org);db.flush()
    db.add(Membership(user_id=user.id,organization_id=org.id,role="Owner"))
    db.commit()
print("Seed complete: demo@complyindia.local / demo123")
