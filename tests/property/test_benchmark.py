"""
Property test untuk Benchmark Logger HybriDFS.
Property 12: Benchmark Logging Completeness
Property 13: Throughput Calculation Correctness
"""
import pytest
import tempfile
import os
import csv
from datetime import datetime
from hypothesis import given, strategies as st, settings, assume

from master.benchmark import BenchmarkLogger, BenchmarkEntry


# Strategies untuk data valid
valid_node_id = st.text(min_size=1, max_size=50, alphabet=st.characters(
    whitelist_categories=('L', 'N', 'Pd')
)).filter(lambda x: x.strip())

valid_file_size = st.floats(min_value=0.001, max_value=10000.0, allow_nan=False, allow_infinity=False)
valid_upload_time = st.floats(min_value=0.001, max_value=3600.0, allow_nan=False, allow_infinity=False)


def create_test_logger():
    """Buat benchmark logger dengan temp file untuk testing."""
    fd, log_path = tempfile.mkstemp(suffix='.csv')
    os.close(fd)
    # Hapus file dulu supaya logger buat baru dengan header
    os.unlink(log_path)
    logger = BenchmarkLogger(log_path)
    return logger, log_path


def cleanup_test_log(log_path):
    """Hapus temp log file."""
    try:
        os.unlink(log_path)
    except OSError:
        pass


@pytest.mark.property
class TestBenchmarkLoggingCompleteness:
    """
    Feature: hybridfs, Property 12: Benchmark Logging Completeness
    Validates: Requirements 5.1, 5.2
    
    *For any* completed file upload, the benchmark log entry SHALL contain 
    all required fields: Timestamp, FileSize_MB, UploadTime_Sec, 
    Throughput_MBps, and Target_Node.
    """
    
    @given(
        file_size_mb=valid_file_size,
        upload_time_sec=valid_upload_time,
        target_node=valid_node_id
    )
    @settings(max_examples=100, deadline=None)
    def test_log_entry_harus_punya_semua_field(self, file_size_mb, upload_time_sec, target_node):
        """Entry benchmark harus punya semua field yang diperlukan."""
        logger, log_path = create_test_logger()
        try:
            # Log upload
            entry = logger.log_upload(file_size_mb, upload_time_sec, target_node)
            
            # Verifikasi entry punya semua field
            assert entry.timestamp is not None
            assert entry.file_size_mb == file_size_mb
            assert entry.upload_time_sec == upload_time_sec
            assert entry.throughput_mbps is not None
            assert entry.target_node == target_node
        finally:
            cleanup_test_log(log_path)
    
    @given(
        file_size_mb=valid_file_size,
        upload_time_sec=valid_upload_time,
        target_node=valid_node_id
    )
    @settings(max_examples=100, deadline=None)
    def test_csv_harus_punya_semua_kolom(self, file_size_mb, upload_time_sec, target_node):
        """File CSV harus punya semua kolom yang diperlukan."""
        logger, log_path = create_test_logger()
        try:
            # Log upload
            logger.log_upload(file_size_mb, upload_time_sec, target_node)
            
            # Baca CSV dan verifikasi kolom
            with open(log_path, 'r', newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                headers = reader.fieldnames
                
                # Verifikasi semua header ada
                assert 'Timestamp' in headers
                assert 'FileSize_MB' in headers
                assert 'UploadTime_Sec' in headers
                assert 'Throughput_MBps' in headers
                assert 'Target_Node' in headers
        finally:
            cleanup_test_log(log_path)
    
    @given(
        file_size_mb=valid_file_size,
        upload_time_sec=valid_upload_time,
        target_node=valid_node_id
    )
    @settings(max_examples=100, deadline=None)
    def test_csv_row_harus_punya_semua_nilai(self, file_size_mb, upload_time_sec, target_node):
        """Setiap row di CSV harus punya nilai untuk semua kolom."""
        logger, log_path = create_test_logger()
        try:
            # Log upload
            logger.log_upload(file_size_mb, upload_time_sec, target_node)
            
            # Baca CSV dan verifikasi nilai
            with open(log_path, 'r', newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                
                assert len(rows) == 1
                row = rows[0]
                
                # Verifikasi semua nilai non-empty
                assert row['Timestamp'] != ''
                assert row['FileSize_MB'] != ''
                assert row['UploadTime_Sec'] != ''
                assert row['Throughput_MBps'] != ''
                assert row['Target_Node'] != ''
        finally:
            cleanup_test_log(log_path)
    
    @given(
        entries=st.lists(
            st.tuples(valid_file_size, valid_upload_time, valid_node_id),
            min_size=1,
            max_size=10
        )
    )
    @settings(max_examples=100, deadline=None)
    def test_multiple_log_harus_tersimpan_semua(self, entries):
        """Multiple log entries harus tersimpan semua di CSV."""
        logger, log_path = create_test_logger()
        try:
            # Log multiple uploads
            for file_size, upload_time, node in entries:
                logger.log_upload(file_size, upload_time, node)
            
            # Baca CSV dan verifikasi jumlah row
            with open(log_path, 'r', newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                
                assert len(rows) == len(entries)
        finally:
            cleanup_test_log(log_path)
    
    @given(
        file_size_mb=valid_file_size,
        upload_time_sec=valid_upload_time,
        target_node=valid_node_id
    )
    @settings(max_examples=100, deadline=None)
    def test_timestamp_harus_valid_iso_format(self, file_size_mb, upload_time_sec, target_node):
        """Timestamp di CSV harus dalam format ISO yang valid."""
        logger, log_path = create_test_logger()
        try:
            # Log upload
            logger.log_upload(file_size_mb, upload_time_sec, target_node)
            
            # Baca CSV dan parse timestamp
            with open(log_path, 'r', newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                row = next(reader)
                
                # Harus bisa di-parse sebagai ISO datetime
                parsed = datetime.fromisoformat(row['Timestamp'])
                assert isinstance(parsed, datetime)
        finally:
            cleanup_test_log(log_path)


@pytest.mark.property
class TestThroughputCalculationCorrectness:
    """
    Feature: hybridfs, Property 13: Throughput Calculation Correctness
    Validates: Requirements 5.3
    
    *For any* benchmark entry, Throughput_MBps SHALL equal FileSize_MB 
    divided by UploadTime_Sec (within floating point tolerance).
    """
    
    @given(
        file_size_mb=valid_file_size,
        upload_time_sec=valid_upload_time
    )
    @settings(max_examples=100, deadline=None)
    def test_throughput_harus_sama_dengan_size_dibagi_time(self, file_size_mb, upload_time_sec):
        """Throughput = FileSize_MB / UploadTime_Sec."""
        logger, log_path = create_test_logger()
        try:
            # Hitung expected throughput
            expected_throughput = file_size_mb / upload_time_sec
            
            # Hitung via logger
            actual_throughput = logger.calculate_throughput(file_size_mb, upload_time_sec)
            
            # Verifikasi dengan toleransi floating point
            assert abs(actual_throughput - expected_throughput) < 1e-9
        finally:
            cleanup_test_log(log_path)
    
    @given(
        file_size_mb=valid_file_size,
        upload_time_sec=valid_upload_time,
        target_node=valid_node_id
    )
    @settings(max_examples=100, deadline=None)
    def test_throughput_di_entry_harus_benar(self, file_size_mb, upload_time_sec, target_node):
        """Throughput di BenchmarkEntry harus sesuai kalkulasi."""
        logger, log_path = create_test_logger()
        try:
            # Log upload
            entry = logger.log_upload(file_size_mb, upload_time_sec, target_node)
            
            # Hitung expected
            expected_throughput = file_size_mb / upload_time_sec
            
            # Verifikasi
            assert abs(entry.throughput_mbps - expected_throughput) < 1e-9
        finally:
            cleanup_test_log(log_path)
    
    @given(
        file_size_mb=valid_file_size,
        upload_time_sec=valid_upload_time,
        target_node=valid_node_id
    )
    @settings(max_examples=100, deadline=None)
    def test_throughput_di_csv_harus_benar(self, file_size_mb, upload_time_sec, target_node):
        """Throughput yang tersimpan di CSV harus sesuai kalkulasi."""
        logger, log_path = create_test_logger()
        try:
            # Log upload
            logger.log_upload(file_size_mb, upload_time_sec, target_node)
            
            # Baca dari CSV
            with open(log_path, 'r', newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                row = next(reader)
                
                csv_throughput = float(row['Throughput_MBps'])
                csv_size = float(row['FileSize_MB'])
                csv_time = float(row['UploadTime_Sec'])
                
                # Verifikasi throughput = size / time
                expected = csv_size / csv_time
                assert abs(csv_throughput - expected) < 1e-9
        finally:
            cleanup_test_log(log_path)
    
    @given(
        file_size_mb=valid_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_throughput_dengan_time_nol_return_nol(self, file_size_mb):
        """Throughput dengan time=0 harus return 0 (avoid division by zero)."""
        logger, log_path = create_test_logger()
        try:
            # Hitung throughput dengan time = 0
            throughput = logger.calculate_throughput(file_size_mb, 0)
            
            # Harus return 0, bukan error
            assert throughput == 0.0
        finally:
            cleanup_test_log(log_path)
    
    @given(
        file_size_mb=valid_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_throughput_dengan_time_negatif_return_nol(self, file_size_mb):
        """Throughput dengan time negatif harus return 0."""
        logger, log_path = create_test_logger()
        try:
            # Hitung throughput dengan time negatif
            throughput = logger.calculate_throughput(file_size_mb, -1.0)
            
            # Harus return 0
            assert throughput == 0.0
        finally:
            cleanup_test_log(log_path)
    
    @given(
        file_size_mb=valid_file_size,
        upload_time_sec=valid_upload_time,
        target_node=valid_node_id
    )
    @settings(max_examples=100, deadline=None)
    def test_get_entries_harus_return_data_yang_sama(self, file_size_mb, upload_time_sec, target_node):
        """get_entries() harus return data yang sama dengan yang di-log."""
        logger, log_path = create_test_logger()
        try:
            # Log upload
            original_entry = logger.log_upload(file_size_mb, upload_time_sec, target_node)
            
            # Baca kembali
            entries = logger.get_entries()
            
            # Verifikasi
            assert len(entries) == 1
            read_entry = entries[0]
            
            assert read_entry.file_size_mb == original_entry.file_size_mb
            assert read_entry.upload_time_sec == original_entry.upload_time_sec
            assert abs(read_entry.throughput_mbps - original_entry.throughput_mbps) < 1e-9
            assert read_entry.target_node == original_entry.target_node
        finally:
            cleanup_test_log(log_path)
