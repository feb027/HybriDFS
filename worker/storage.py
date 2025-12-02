"""
File Storage untuk Worker Node HybriDFS.
Mengelola penyimpanan dan pengambilan file di local disk.
"""
import os
import uuid
import shutil
from typing import Optional
from pathlib import Path


class FileStorage:
    """Kelas untuk menyimpan dan mengambil file di worker node."""
    
    def __init__(self, storage_path: str = None):
        """Inisialisasi storage dengan path direktori."""
        if storage_path is None:
            storage_path = os.getenv('STORAGE_PATH', './storage')
        self.storage_path = Path(storage_path)
        self._ensure_storage_dir()
    
    def _ensure_storage_dir(self) -> None:
        """Buat direktori storage kalau belum ada."""
        self.storage_path.mkdir(parents=True, exist_ok=True)
    
    def _get_file_path(self, file_id: str) -> Path:
        """Dapatkan path lengkap untuk file_id."""
        return self.storage_path / file_id
    
    def store_file(self, file_data: bytes, filename: str) -> str:
        """
        Simpan file dan return file_id unik.
        File disimpan dengan nama file_id untuk menghindari konflik.
        """
        # Generate unique file_id
        file_id = str(uuid.uuid4())
        
        # Simpan file
        file_path = self._get_file_path(file_id)
        with open(file_path, 'wb') as f:
            f.write(file_data)
        
        # Simpan metadata filename di file terpisah
        meta_path = self.storage_path / f"{file_id}.meta"
        with open(meta_path, 'w', encoding='utf-8') as f:
            f.write(filename)
        
        return file_id
    
    def get_file(self, file_id: str) -> Optional[bytes]:
        """Ambil file berdasarkan file_id. Return None kalau tidak ada."""
        file_path = self._get_file_path(file_id)
        if not file_path.exists():
            return None
        
        with open(file_path, 'rb') as f:
            return f.read()
    
    def get_filename(self, file_id: str) -> Optional[str]:
        """Ambil nama file asli dari metadata."""
        meta_path = self.storage_path / f"{file_id}.meta"
        if not meta_path.exists():
            return None
        
        with open(meta_path, 'r', encoding='utf-8') as f:
            return f.read().strip()
    
    def delete_file(self, file_id: str) -> bool:
        """Hapus file berdasarkan file_id. Return True kalau berhasil."""
        file_path = self._get_file_path(file_id)
        meta_path = self.storage_path / f"{file_id}.meta"
        
        deleted = False
        if file_path.exists():
            file_path.unlink()
            deleted = True
        
        if meta_path.exists():
            meta_path.unlink()
        
        return deleted
    
    def file_exists(self, file_id: str) -> bool:
        """Cek apakah file ada."""
        return self._get_file_path(file_id).exists()
    
    def get_file_size(self, file_id: str) -> Optional[int]:
        """Dapatkan ukuran file dalam bytes."""
        file_path = self._get_file_path(file_id)
        if not file_path.exists():
            return None
        return file_path.stat().st_size
    
    def get_free_space_gb(self) -> float:
        """Dapatkan free space di storage path dalam GB."""
        try:
            stat = shutil.disk_usage(self.storage_path)
            return stat.free / (1024 ** 3)  # Convert bytes ke GB
        except Exception:
            return 0.0
    
    def list_files(self) -> list:
        """List semua file_id yang tersimpan."""
        files = []
        for item in self.storage_path.iterdir():
            # Skip file metadata (.meta)
            if item.is_file() and not item.name.endswith('.meta'):
                files.append(item.name)
        return files
