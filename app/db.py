import os
from contextlib import contextmanager

@contextmanager
def connect():
    import psycopg
    from psycopg.rows import dict_row
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=5) as conn:
        yield conn

def actor(conn, user_id):
    # Local à la transaction, pas à la session ; jamais une valeur fournie par le client.
    conn.execute("SELECT set_config('cloudguard.actor_id', %s, true)", (str(user_id),))
