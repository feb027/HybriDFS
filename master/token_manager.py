"""
Token Manager untuk Master Node HybriDFS.
Mengelola generate, validasi, dan invalidasi upload token.
"""
import uuid
from datetime import datetime, timedelta
from typing import Optional

from master.database import Database
from master.models import UploadToken


class TokenManager:
    """Manager untuk upload token."""
    
    def __init__(self, db: Database, token_expiry_sec: int = 300):
        """
        Inisialisasi TokenManager.
        
        Args:
            token_expiry_sec: Waktu expired token dalam detik (default 5 menit)
        """
        self.db = db
        self.token_expiry_sec = token_expiry_sec
    
    def generate_token(self, filename: str, target_node: str) -> str:
        """
        Generate unique upload token.
            
        Returns:
            Token string yang unik
        """
        token = str(uuid.uuid4())
        now = datetime.now()
        expires_at = now + timedelta(seconds=self.token_expiry_sec)
        
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO upload_tokens (token, filename, target_node, 
                                           created_at, expires_at, used)
                VALUES (?, ?, ?, ?, ?, 0)
            ''', (token, filename, target_node, now, expires_at))
        
        return token

    def validate_token(self, token: str) -> Optional[UploadToken]:
        """
        Validasi token dan return data kalau valid.
        """
        row = self.db.fetch_one(
            "SELECT * FROM upload_tokens WHERE token = ?",
            (token,)
        )
        
        if not row:
            return None
        
        upload_token = self._row_to_token(row)
        
        # Cek apakah token masih valid
        if not upload_token.is_valid():
            return None
        
        return upload_token
    
    def invalidate_token(self, token: str) -> bool:
        """
        Invalidasi token setelah digunakan.
        """
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE upload_tokens SET used = 1 WHERE token = ?",
                (token,)
            )
            return cursor.rowcount > 0
    
    def get_token(self, token: str) -> Optional[UploadToken]:
        """
        Ambil token tanpa validasi (untuk debugging/admin).
        """
        row = self.db.fetch_one(
            "SELECT * FROM upload_tokens WHERE token = ?",
            (token,)
        )
        
        if not row:
            return None
        
        return self._row_to_token(row)
    
    def cleanup_expired_tokens(self) -> int:
        """
        Hapus token yang sudah expired.
        """
        now = datetime.now()
        
        with self.db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM upload_tokens WHERE expires_at < ?",
                (now,)
            )
            return cursor.rowcount
    
    def _row_to_token(self, row) -> UploadToken:
        """Konversi database row ke UploadToken."""
        created_at = self._parse_datetime(row['created_at'])
        expires_at = self._parse_datetime(row['expires_at'])
        
        return UploadToken(
            token=row['token'],
            filename=row['filename'],
            target_node=row['target_node'],
            created_at=created_at,
            expires_at=expires_at,
            used=bool(row['used'])
        )
    
    def _parse_datetime(self, value) -> datetime:
        """Parse datetime dari SQLite."""
        if isinstance(value, datetime):
            return value
        
        try:
            return datetime.fromisoformat(str(value))
        except (ValueError, TypeError):
            # Fallback format
            return datetime.strptime(str(value), '%Y-%m-%d %H:%M:%S.%f')
