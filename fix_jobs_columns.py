from backend.db import engine
from sqlalchemy import text

with engine.connect() as conn:
    result = conn.execute(text('PRAGMA table_info(jobs)'))
    cols = [row[1] for row in result.fetchall()]
    print('Existing columns:', cols)
    
    missing = [
        ('submitted_for_review_at', 'DATETIME'),
        ('reviewed_at', 'DATETIME'),
        ('reviewed_by', 'VARCHAR(36)'),
        ('review_notes', 'TEXT DEFAULT ""'),
        ('expires_at', 'DATETIME'),
        ('auto_expire_enabled', 'BOOLEAN DEFAULT 1'),
        ('expiry_notified', 'BOOLEAN DEFAULT 0'),
    ]
    
    for col, col_type in missing:
        if col not in cols:
            try:
                conn.execute(text('ALTER TABLE jobs ADD COLUMN ' + col + ' ' + col_type))
                print('Added: ' + col)
            except Exception as e:
                print('Error adding ' + col + ': ' + str(e))
        else:
            print('Already exists: ' + col)
    conn.commit()
print('Done')