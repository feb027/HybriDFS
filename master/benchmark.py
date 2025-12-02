"""
HybriDFS Benchmark Logger

Modul untuk logging performa upload ke CSV.
"""
import csv
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from config import get_config


@dataclass
class BenchmarkEntry:
    """Data class untuk satu entry benchmark."""
    timestamp: datetime
    file_size_mb: float
    upload_time_sec: float
    throughput_mbps: float
    target_node: str


class BenchmarkLogger:
    """Logger untuk mencatat performa upload ke CSV file."""
    
    CSV_HEADERS = ['Timestamp', 'FileSize_MB', 'UploadTime_Sec', 'Throughput_MBps', 'Target_Node']
    
    def __init__(self, log_path: Optional[str] = None):
        """
        Inisialisasi benchmark logger.
        
        Args:
            log_path: Path ke file CSV. Kalau None, pakai dari config.
        """
        if log_path is None:
            config = get_config()
            log_path = config.BENCHMARK_LOG_PATH
        self.log_path = log_path
        self._ensure_csv_exists()
    
    def _ensure_csv_exists(self) -> None:
        """Buat file CSV dengan header kalau belum ada."""
        if not os.path.exists(self.log_path):
            with open(self.log_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(self.CSV_HEADERS)
    
    def calculate_throughput(self, size_mb: float, time_sec: float) -> float:
        """
        Hitung throughput dalam MB/s.
        """
        if time_sec <= 0:
            return 0.0
        return size_mb / time_sec
    
    def log_upload(self, file_size_mb: float, upload_time_sec: float, 
                   target_node: str, timestamp: Optional[datetime] = None) -> BenchmarkEntry:
        """
        Log data benchmark upload ke CSV.
        """
        if timestamp is None:
            timestamp = datetime.now()
        
        throughput = self.calculate_throughput(file_size_mb, upload_time_sec)
        
        entry = BenchmarkEntry(
            timestamp=timestamp,
            file_size_mb=file_size_mb,
            upload_time_sec=upload_time_sec,
            throughput_mbps=throughput,
            target_node=target_node
        )
        
        # Tulis ke CSV
        with open(self.log_path, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([
                entry.timestamp.isoformat(),
                entry.file_size_mb,
                entry.upload_time_sec,
                entry.throughput_mbps,
                entry.target_node
            ])
        
        return entry
    
    def get_entries(self) -> list[BenchmarkEntry]:
        """
        Baca semua entry dari CSV file.
        """
        entries = []
        if not os.path.exists(self.log_path):
            return entries
        
        with open(self.log_path, 'r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                entry = BenchmarkEntry(
                    timestamp=datetime.fromisoformat(row['Timestamp']),
                    file_size_mb=float(row['FileSize_MB']),
                    upload_time_sec=float(row['UploadTime_Sec']),
                    throughput_mbps=float(row['Throughput_MBps']),
                    target_node=row['Target_Node']
                )
                entries.append(entry)
        
        return entries
