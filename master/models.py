"""
Data model untuk Master Node HybriDFS.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
import re


@dataclass
class WorkerNode:
    """Representasi worker node."""
    node_id: str
    ip_address: str
    port: int
    free_space_gb: float
    status: str = 'OFFLINE'
    last_heartbeat: Optional[datetime] = None
    
    def __post_init__(self):
        if self.status not in ('ONLINE', 'OFFLINE'):
            raise ValueError(f"Status tidak valid: {self.status}")
    
    def is_online(self) -> bool:
        return self.status == 'ONLINE'
    
    def has_space_for(self, size_mb: float) -> bool:
        """Cek apakah node punya cukup ruang."""
        size_gb = size_mb / 1024.0
        return self.free_space_gb >= size_gb


@dataclass
class FileMetadata:
    """Metadata file yang tersimpan."""
    file_id: int
    filename: str
    size_mb: float
    stored_on_node: str
    upload_timestamp: datetime
    
    def to_dict(self) -> dict:
        return {
            'file_id': self.file_id,
            'filename': self.filename,
            'size_mb': self.size_mb,
            'stored_on_node': self.stored_on_node,
            'upload_timestamp': self.upload_timestamp.isoformat() if self.upload_timestamp else None
        }


@dataclass
class UploadToken:
    """Token otorisasi upload."""
    token: str
    filename: str
    target_node: str
    created_at: datetime
    expires_at: datetime
    used: bool = False
    
    def is_valid(self) -> bool:
        """Token valid kalau belum dipakai dan belum expired."""
        return not self.used and datetime.now() < self.expires_at
    
    def is_expired(self) -> bool:
        return datetime.now() >= self.expires_at


@dataclass
class RoutingDecision:
    """Keputusan routing untuk upload file."""
    action: str  # 'direct_transfer' atau 'local_upload'
    target_node_ip: Optional[str]
    target_port: Optional[int]
    upload_token: str
    
    def __post_init__(self):
        if self.action not in ('direct_transfer', 'local_upload'):
            raise ValueError(f"Action tidak valid: {self.action}")
        
        if self.action == 'direct_transfer':
            if not self.target_node_ip or not self.target_port:
                raise ValueError("direct_transfer butuh target_node_ip dan target_port")
    
    def to_dict(self) -> dict:
        return {
            'action': self.action,
            'target_node_ip': self.target_node_ip,
            'target_port': self.target_port,
            'upload_token': self.upload_token
        }


@dataclass
class BenchmarkEntry:
    """Entry log benchmark."""
    timestamp: datetime
    file_size_mb: float
    upload_time_sec: float
    throughput_mbps: float
    target_node: str


def validate_registration_request(data: dict) -> tuple[bool, Optional[str]]:
    """
    Validasi request registrasi worker node.
    Return (is_valid, error_message).
    """
    required_fields = ['node_id', 'node_ip', 'port', 'free_space_gb']
    for field in required_fields:
        if field not in data:
            return False, f"Field wajib tidak ada: {field}"
    
    # node_id harus string non-empty
    node_id = data.get('node_id')
    if not isinstance(node_id, str) or not node_id.strip():
        return False, "node_id harus string non-empty"
    
    # node_ip harus format IP valid
    node_ip = data.get('node_ip')
    if not isinstance(node_ip, str):
        return False, "node_ip harus string"
    
    ip_pattern = r'^(\d{1,3}\.){3}\d{1,3}$'
    if not re.match(ip_pattern, node_ip):
        return False, "node_ip format tidak valid"
    
    # Validasi tiap oktet 0-255
    octets = node_ip.split('.')
    for octet in octets:
        if not 0 <= int(octet) <= 255:
            return False, "node_ip oktet harus 0-255"
    
    # port harus integer positif
    port = data.get('port')
    if not isinstance(port, int) or port <= 0:
        return False, "port harus integer positif"
    
    # free_space_gb harus non-negatif
    free_space = data.get('free_space_gb')
    if not isinstance(free_space, (int, float)) or free_space < 0:
        return False, "free_space_gb harus non-negatif"
    
    return True, None
