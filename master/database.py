"""
Modul database Master Node HybriDFS.
Koneksi SQLite dan inisialisasi schema.
"""
import sqlite3
from contextlib import contextmanager
from typing import Optional
import threading

_local = threading.local()


def get_connection(db_path: str) -> sqlite3.Connection:
    """Buat koneksi database baru."""
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def get_db_connection(db_path: str):
    """Context manager untuk koneksi database."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_database(db_path: str) -> None:
    """Inisialisasi schema database (nodes, files, upload_tokens)."""
    with get_db_connection(db_path) as conn:
        cursor = conn.cursor()
        
        # Tabel registry worker node
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS nodes (
                node_id TEXT PRIMARY KEY,
                ip_address TEXT NOT NULL,
                port INTEGER NOT NULL,
                free_space_gb REAL DEFAULT 0,
                status TEXT DEFAULT 'OFFLINE' CHECK(status IN ('ONLINE', 'OFFLINE')),
                last_heartbeat DATETIME
            )
        ''')
        
        # Tabel metadata file
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS files (
                file_id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                size_mb REAL NOT NULL,
                stored_on_node TEXT NOT NULL,
                upload_timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (stored_on_node) REFERENCES nodes(node_id)
            )
        ''')
        
        # Tabel token upload
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS upload_tokens (
                token TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                target_node TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                expires_at DATETIME NOT NULL,
                used INTEGER DEFAULT 0
            )
        ''')


class Database:
    """Wrapper database untuk Master Node."""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._initialized = False
    
    def initialize(self) -> None:
        """Inisialisasi schema kalau belum."""
        if not self._initialized:
            init_database(self.db_path)
            self._initialized = True
    
    @contextmanager
    def connection(self):
        """Ambil koneksi database."""
        with get_db_connection(self.db_path) as conn:
            yield conn
    
    def execute(self, query: str, params: tuple = ()) -> sqlite3.Cursor:
        """Eksekusi query, return cursor."""
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return cursor
    
    def fetch_one(self, query: str, params: tuple = ()) -> Optional[sqlite3.Row]:
        """Eksekusi query, ambil satu hasil."""
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return cursor.fetchone()
    
    def fetch_all(self, query: str, params: tuple = ()) -> list:
        """Eksekusi query, ambil semua hasil."""
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return cursor.fetchall()
