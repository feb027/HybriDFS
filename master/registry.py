"""
Node Registry untuk Master Node HybriDFS.
Mengelola registrasi worker node dan health check.
"""
from datetime import datetime, timedelta
from typing import List, Optional

from master.database import Database
from master.models import WorkerNode


class NodeRegistry:
    """Registry untuk mengelola worker nodes."""
    
    def __init__(self, db: Database, heartbeat_timeout_sec: int = 60):
        self.db = db
        self.heartbeat_timeout_sec = heartbeat_timeout_sec
    
    def register_node(self, node_id: str, ip_address: str, port: int, 
                      free_space_gb: float) -> bool:
        """
        Daftarkan atau update worker node.
        Return True kalau berhasil.
        """
        now = datetime.now()
        
        with self.db.connection() as conn:
            cursor = conn.cursor()
            
            # Cek apakah node sudah ada
            cursor.execute(
                "SELECT node_id FROM nodes WHERE node_id = ?",
                (node_id,)
            )
            existing = cursor.fetchone()
            
            if existing:
                # Update node yang sudah ada
                cursor.execute('''
                    UPDATE nodes 
                    SET ip_address = ?, port = ?, free_space_gb = ?, 
                        status = 'ONLINE', last_heartbeat = ?
                    WHERE node_id = ?
                ''', (ip_address, port, free_space_gb, now, node_id))
            else:
                # Insert node baru
                cursor.execute('''
                    INSERT INTO nodes (node_id, ip_address, port, free_space_gb, 
                                       status, last_heartbeat)
                    VALUES (?, ?, ?, ?, 'ONLINE', ?)
                ''', (node_id, ip_address, port, free_space_gb, now))
        
        return True

    def update_heartbeat(self, node_id: str, free_space_gb: Optional[float] = None) -> bool:
        """
        Update timestamp heartbeat node.
        Return True kalau node ditemukan dan diupdate.
        """
        now = datetime.now()
        
        with self.db.connection() as conn:
            cursor = conn.cursor()
            
            # Cek apakah node ada
            cursor.execute(
                "SELECT node_id FROM nodes WHERE node_id = ?",
                (node_id,)
            )
            if not cursor.fetchone():
                return False
            
            # Update heartbeat dan status
            if free_space_gb is not None:
                cursor.execute('''
                    UPDATE nodes 
                    SET last_heartbeat = ?, status = 'ONLINE', free_space_gb = ?
                    WHERE node_id = ?
                ''', (now, free_space_gb, node_id))
            else:
                cursor.execute('''
                    UPDATE nodes 
                    SET last_heartbeat = ?, status = 'ONLINE'
                    WHERE node_id = ?
                ''', (now, node_id))
        
        return True
    
    def get_node(self, node_id: str) -> Optional[WorkerNode]:
        """Ambil node berdasarkan ID."""
        row = self.db.fetch_one(
            "SELECT * FROM nodes WHERE node_id = ?",
            (node_id,)
        )
        
        if not row:
            return None
        
        return self._row_to_node(row)
    
    def get_online_nodes(self) -> List[WorkerNode]:
        """Ambil semua node yang statusnya ONLINE."""
        rows = self.db.fetch_all(
            "SELECT * FROM nodes WHERE status = 'ONLINE'"
        )
        return [self._row_to_node(row) for row in rows]
    
    def get_all_nodes(self) -> List[WorkerNode]:
        """Ambil semua node."""
        rows = self.db.fetch_all("SELECT * FROM nodes")
        return [self._row_to_node(row) for row in rows]
    
    def check_node_health(self) -> int:
        """
        Cek kesehatan semua node.
        Mark node sebagai OFFLINE kalau heartbeat > timeout.
        Return jumlah node yang di-mark OFFLINE.
        """
        cutoff_time = datetime.now() - timedelta(seconds=self.heartbeat_timeout_sec)
        
        with self.db.connection() as conn:
            cursor = conn.cursor()
            
            # Mark stale nodes sebagai OFFLINE
            cursor.execute('''
                UPDATE nodes 
                SET status = 'OFFLINE'
                WHERE status = 'ONLINE' AND last_heartbeat < ?
            ''', (cutoff_time,))
            
            return cursor.rowcount
    
    def _row_to_node(self, row) -> WorkerNode:
        """Konversi database row ke WorkerNode."""
        last_heartbeat = None
        if row['last_heartbeat']:
            # Parse datetime string dari SQLite
            try:
                last_heartbeat = datetime.fromisoformat(str(row['last_heartbeat']))
            except (ValueError, TypeError):
                # Fallback kalau format berbeda
                last_heartbeat = datetime.strptime(
                    str(row['last_heartbeat']), 
                    '%Y-%m-%d %H:%M:%S.%f'
                )
        
        return WorkerNode(
            node_id=row['node_id'],
            ip_address=row['ip_address'],
            port=row['port'],
            free_space_gb=row['free_space_gb'],
            status=row['status'],
            last_heartbeat=last_heartbeat
        )
