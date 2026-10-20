from backend.db import SessionLocal
from backend import models as m
from backend.api.billing import get_subscription
from backend.subscription_service import SubscriptionService
from sqlalchemy import select

with SessionLocal() as db:
    user = db.scalar(select(m.User).where(m.User.email == 'admin@candidora.com'))
    
    try:
        result = get_subscription(user=user, db=db)
        print(f'Result: {result}')
    except Exception as e:
        print(f'Error: {type(e).__name__}: {e}')
        import traceback
        traceback.print_exc()