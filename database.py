import os
import threading
import oracledb

_POOL = None
_POOL_LOCK = threading.Lock()
_COMMIT_KANCALARI = []


class _SenkronBaglanti:
    """Oracle bağlantısını sarar; her başarılı commit() sonrası otomatik senkron kancalarını çalıştırır."""

    def __init__(self, raw_conn):
        self._conn = raw_conn

    def commit(self):
        self._conn.commit()
        for kanca in list(_COMMIT_KANCALARI):
            try:
                kanca()
            except Exception as e:
                print(f"⚠️ Commit sonrası senkron kanca uyarısı: {e}")

    def rollback(self):
        return self._conn.rollback()

    def cursor(self, *args, **kwargs):
        return self._conn.cursor(*args, **kwargs)

    def close(self):
        return self._conn.close()

    def __enter__(self):
        self._conn.__enter__()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return self._conn.__exit__(exc_type, exc_val, exc_tb)

    def __getattr__(self, name):
        return getattr(self._conn, name)


def commit_sonrasi_kanca_kaydet(fn):
    """Her DB commit işleminden sonra tetiklenecek callback kaydeder."""
    if callable(fn) and fn not in _COMMIT_KANCALARI:
        _COMMIT_KANCALARI.append(fn)


def _pool_olustur():
    global _POOL
    if _POOL is not None:
        return _POOL
    with _POOL_LOCK:
        if _POOL is None:
            _POOL = oracledb.create_pool(
                user=os.environ.get("ORACLE_USER", "c##career_planning_assistant"),
                password=os.environ.get("ORACLE_PASSWORD", "Oracle1234"),
                dsn=os.environ.get("ORACLE_DSN", "localhost:1521/FREE"),
                min=1,
                max=12,
                increment=1,
                wait_timeout=15000,
            )
    return _POOL


def get_db_connection(senkron_izle: bool = True):
    try:
        pool = _pool_olustur()
        raw_conn = pool.acquire()
        if senkron_izle and _COMMIT_KANCALARI:
            return _SenkronBaglanti(raw_conn)
        return raw_conn
    except Exception as e:
        print(f"Veritabanı bağlantı hatası: {e}")
        return None
