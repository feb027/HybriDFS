"""
Smart Router untuk Master Node HybriDFS.
Menentukan target upload berdasarkan ukuran file.
"""
from typing import Optional

from master.models import RoutingDecision, WorkerNode
from master.registry import NodeRegistry
from master.token_manager import TokenManager


# Threshold ukuran file untuk routing ke worker (dalam MB)
SIZE_THRESHOLD_MB = 10.0


class SmartRouter:
    """Router untuk menentukan target upload file."""
    
    def __init__(self, registry: NodeRegistry, token_manager: TokenManager):
        """
        Inisialisasi SmartRouter.
        
        Args:
            registry: NodeRegistry untuk akses data worker nodes
            token_manager: TokenManager untuk generate upload token
        """
        self.registry = registry
        self.token_manager = token_manager
    
    def decide_target(self, filename: str, size_mb: float) -> Optional[RoutingDecision]:
        """
        Tentukan target upload berdasarkan ukuran file.
        
        - size_mb > 10: Route ke Worker Node (direct_transfer)
        - size_mb <= 10: Route ke Master Node (local_upload)
        
        Args:
            filename: Nama file yang akan diupload
            size_mb: Ukuran file dalam MB
            
        Returns:
            RoutingDecision atau None kalau tidak ada worker tersedia untuk file besar
        """
        if size_mb > SIZE_THRESHOLD_MB:
            # File besar, route ke worker node
            return self._route_to_worker(filename, size_mb)
        else:
            # File kecil, upload ke master
            return self._route_to_master(filename)
    
    def _route_to_worker(self, filename: str, size_mb: float) -> Optional[RoutingDecision]:
        """Route file besar ke worker node."""
        worker = self.select_worker(size_mb)
        
        if not worker:
            # Tidak ada worker tersedia
            return None
        
        # Generate token untuk upload
        token = self.token_manager.generate_token(filename, worker.node_id)
        
        return RoutingDecision(
            action='direct_transfer',
            target_node_ip=worker.ip_address,
            target_port=worker.port,
            upload_token=token
        )

    def _route_to_master(self, filename: str) -> RoutingDecision:
        """Route file kecil ke master node."""
        # Generate token untuk local upload (target_node = 'master')
        token = self.token_manager.generate_token(filename, 'master')
        
        return RoutingDecision(
            action='local_upload',
            target_node_ip=None,
            target_port=None,
            upload_token=token
        )
    
    def select_worker(self, size_mb: float = 0) -> Optional[WorkerNode]:
        """
        Pilih worker node yang optimal untuk upload.
        
        Kriteria:
        - Status ONLINE
        - Free space cukup untuk file
        - Prioritas: node dengan free space terbesar
        
        Args:
            size_mb: Ukuran file dalam MB (untuk cek kapasitas)
            
        Returns:
            WorkerNode yang dipilih atau None kalau tidak ada yang tersedia
        """
        online_nodes = self.registry.get_online_nodes()
        
        if not online_nodes:
            return None
        
        # Filter node yang punya cukup ruang
        eligible_nodes = [
            node for node in online_nodes 
            if node.has_space_for(size_mb)
        ]
        
        if not eligible_nodes:
            return None
        
        # Pilih node dengan free space terbesar
        return max(eligible_nodes, key=lambda n: n.free_space_gb)
    
    def get_available_workers(self) -> list:
        """Ambil semua worker yang tersedia untuk routing."""
        return self.registry.get_online_nodes()
