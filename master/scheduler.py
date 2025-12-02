"""
Background Scheduler untuk Master Node HybriDFS.
Menjalankan health check periodik untuk mendeteksi node yang offline.
"""
import threading
import time
import logging
from typing import Optional, Callable

from master.registry import NodeRegistry


logger = logging.getLogger(__name__)


class HealthCheckScheduler:
    """Scheduler untuk menjalankan health check secara periodik."""
    
    def __init__(self, registry: NodeRegistry, interval: int = 30):
        """
        Inisialisasi scheduler.
        
        Args:
            registry: NodeRegistry instance untuk cek kesehatan node
            interval: Interval health check dalam detik (default 30)
        """
        self.registry = registry
        self.interval = interval
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._on_check_callback: Optional[Callable[[int], None]] = None
    
    def start(self) -> None:
        """Mulai background health check thread."""
        if self._running:
            logger.warning("Health check scheduler sudah berjalan")
            return
        
        self._running = True
        self._thread = threading.Thread(target=self._health_check_loop, daemon=True)
        self._thread.start()
        logger.info(f"Health check scheduler dimulai (interval: {self.interval}s)")
    
    def stop(self) -> None:
        """Hentikan scheduler."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None
        logger.info("Health check scheduler dihentikan")
    
    def is_running(self) -> bool:
        """Cek apakah scheduler sedang berjalan."""
        return self._running
    
    def set_callback(self, callback: Callable[[int], None]) -> None:
        """Set callback yang dipanggil setelah health check."""
        self._on_check_callback = callback
    
    def _health_check_loop(self) -> None:
        """Loop utama untuk health check."""
        while self._running:
            try:
                # Jalankan health check
                offline_count = self.registry.check_node_health()
                
                if offline_count > 0:
                    logger.info(f"Health check: {offline_count} node(s) marked OFFLINE")
                
                # Panggil callback kalau ada
                if self._on_check_callback:
                    self._on_check_callback(offline_count)
                    
            except Exception as e:
                logger.error(f"Error di health check loop: {e}")
            
            # Tunggu interval sebelum check berikutnya
            time.sleep(self.interval)
    
    def run_once(self) -> int:
        """Jalankan health check sekali (untuk testing)."""
        return self.registry.check_node_health()
