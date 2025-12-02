"""
Heartbeat Service untuk Worker Node HybriDFS.
Mengirim heartbeat periodik ke Master Node.
"""
import os
import time
import threading
import logging
import requests
from typing import Optional, Callable

from worker.storage import FileStorage


logger = logging.getLogger(__name__)


class HeartbeatService:
    """Service untuk mengirim heartbeat ke Master Node secara periodik."""
    
    def __init__(
        self,
        master_url: str,
        node_id: str,
        node_ip: str,
        node_port: int,
        storage: FileStorage = None,
        interval: int = 30
    ):
        """
        Inisialisasi heartbeat service.
        
        Args:
            master_url: URL Master Node (contoh: http://192.168.1.100:5000)
            node_id: ID unik worker node
            node_ip: IP address worker node
            node_port: Port worker node
            storage: FileStorage instance untuk cek free space
            interval: Interval heartbeat dalam detik (default 30)
        """
        self.master_url = master_url.rstrip('/')
        self.node_id = node_id
        self.node_ip = node_ip
        self.node_port = node_port
        self.storage = storage or FileStorage()
        self.interval = interval
        
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._retry_count = 3
        self._retry_delays = [1, 2, 4]  # Exponential backoff
    
    def start(self) -> None:
        """Mulai background heartbeat thread."""
        if self._running:
            logger.warning("Heartbeat service sudah berjalan")
            return
        
        self._running = True
        self._thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
        self._thread.start()
        logger.info(f"Heartbeat service dimulai (interval: {self.interval}s)")
    
    def stop(self) -> None:
        """Hentikan heartbeat service."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None
        logger.info("Heartbeat service dihentikan")
    
    def is_running(self) -> bool:
        """Cek apakah service sedang berjalan."""
        return self._running
    
    def _heartbeat_loop(self) -> None:
        """Loop utama untuk mengirim heartbeat."""
        while self._running:
            try:
                success = self.send_heartbeat()
                if not success:
                    logger.warning("Gagal mengirim heartbeat")
            except Exception as e:
                logger.error(f"Error di heartbeat loop: {e}")
            
            # Tunggu interval sebelum heartbeat berikutnya
            time.sleep(self.interval)
    
    def send_heartbeat(self) -> bool:
        """
        Kirim heartbeat ke Master Node.
        Return True kalau berhasil, False kalau gagal.
        """
        payload = self._build_heartbeat_payload()
        
        # Coba kirim dengan retry dan exponential backoff
        for attempt in range(self._retry_count):
            try:
                response = requests.post(
                    f"{self.master_url}/api/heartbeat",
                    json=payload,
                    timeout=10
                )
                
                if response.status_code == 200:
                    logger.debug(f"Heartbeat berhasil dikirim ke {self.master_url}")
                    return True
                else:
                    logger.warning(
                        f"Heartbeat ditolak: {response.status_code} - {response.text}"
                    )
            except requests.RequestException as e:
                logger.warning(f"Heartbeat gagal (attempt {attempt + 1}): {e}")
                
                # Tunggu sebelum retry (kecuali attempt terakhir)
                if attempt < self._retry_count - 1:
                    time.sleep(self._retry_delays[attempt])
        
        return False
    
    def _build_heartbeat_payload(self) -> dict:
        """Buat payload untuk heartbeat request."""
        return {
            'node_id': self.node_id,
            'node_ip': self.node_ip,
            'port': self.node_port,
            'free_space_gb': self.get_free_space()
        }
    
    def get_free_space(self) -> float:
        """Dapatkan free disk space dalam GB."""
        return self.storage.get_free_space_gb()
    
    def send_registration(self) -> bool:
        """
        Kirim registrasi awal ke Master Node.
        Sama seperti heartbeat tapi dipanggil saat startup.
        """
        return self.send_heartbeat()
