"""Run from the backend folder:  python -m scripts.seed_data"""

from app.services.seed import seed_database

seed_database()
print("Demo data created.")
