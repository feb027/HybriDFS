"""
Integration tests untuk Multi-Node Setup HybriDFS.
Test worker registration, upload flow, dan fault tolerance.
"""
import pytest
import tempfile
import os
import time
from datetime import datetime, timedelta
from io import BytesIO

from master.app import create_app as create_master_app
from master.database import Database
from master.scheduler import HealthCheckScheduler


def create_test_master():
    """Buat Master app dengan database temp file untuk testing."""
    fd, db_path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    
    fd2, benchmark_path = tempfile.mkstemp(suffix='.csv')
    os.close(fd2)
    
    db = Database(db_path)
    db.initialize()
    
    app = create_master_app('testing', db=db)
    app.config['BENCHMARK_LOG_PATH'] = benchmark_path
    app.benchmark_logger.log_path = benchmark_path
    
    return app, db, db_path, benchmark_path


def cleanup_test_files(*paths):
    """Hapus temp files."""
    for path in paths:
        try:
            if os.path.isfile(path):
                os.unlink(path)
            elif os.path.isdir(path):
                import shutil
                shutil.rmtree(path)
        except OSError:
            pass


@pytest.mark.integration
class TestWorkerRegistrationFlow:
    """
    Integration test untuk worker registration flow.
    Validates: Requirements 1.1, 1.2, 1.3
    """
    
    def test_worker_register_ke_master_dan_muncul_di_node_list(self, tmp_path):
        """Worker yang register harus muncul di node list master."""
        master_app, db, db_path, benchmark_path = create_test_master()
        master_client = master_app.test_client()
        
        try:
            # Register worker ke master
            resp = master_client.post('/api/heartbeat', json={
                'node_id': 'worker-1',
                'node_ip': '192.168.1.100',
                'port': 6001,
                'free_space_gb': 100.0
            })
            
            assert resp.status_code == 201
            assert resp.get_json()['message'] == 'Node registered'
            
            # Cek node muncul di list
            resp = master_client.get('/api/nodes')
            assert resp.status_code == 200
            
            nodes = resp.get_json()['nodes']
            assert len(nodes) == 1
            assert nodes[0]['node_id'] == 'worker-1'
            assert nodes[0]['status'] == 'ONLINE'
            
        finally:
            cleanup_test_files(db_path, benchmark_path)
    
    def test_heartbeat_menjaga_node_tetap_online(self, tmp_path):
        """Heartbeat berulang harus menjaga node tetap ONLINE."""
        master_app, db, db_path, benchmark_path = create_test_master()
        master_client = master_app.test_client()
        
        try:
            # Register worker
            master_client.post('/api/heartbeat', json={
                'node_id': 'worker-1',
                'node_ip': '192.168.1.100',
                'port': 6001,
                'free_space_gb': 100.0
            })
            
            # Kirim heartbeat beberapa kali
            for i in range(3):
                resp = master_client.post('/api/heartbeat', json={
                    'node_id': 'worker-1',
                    'node_ip': '192.168.1.100',
                    'port': 6001,
                    'free_space_gb': 100.0 - i  # Update free space
                })
                assert resp.status_code == 200
                assert resp.get_json()['message'] == 'Heartbeat updated'
            
            # Verifikasi node masih ONLINE
            resp = master_client.get('/api/nodes')
            nodes = resp.get_json()['nodes']
            assert nodes[0]['status'] == 'ONLINE'
            
        finally:
            cleanup_test_files(db_path, benchmark_path)
    
    def test_multiple_worker_bisa_register(self, tmp_path):
        """Multiple worker bisa register ke master."""
        master_app, db, db_path, benchmark_path = create_test_master()
        master_client = master_app.test_client()
        
        try:
            # Register worker-1
            resp = master_client.post('/api/heartbeat', json={
                'node_id': 'worker-1',
                'node_ip': '192.168.1.100',
                'port': 6001,
                'free_space_gb': 100.0
            })
            assert resp.status_code == 201
            
            # Register worker-2
            resp = master_client.post('/api/heartbeat', json={
                'node_id': 'worker-2',
                'node_ip': '192.168.1.101',
                'port': 6002,
                'free_space_gb': 200.0
            })
            assert resp.status_code == 201
            
            # Verifikasi kedua node terdaftar
            resp = master_client.get('/api/nodes')
            nodes = resp.get_json()['nodes']
            assert len(nodes) == 2
            
            node_ids = {n['node_id'] for n in nodes}
            assert 'worker-1' in node_ids
            assert 'worker-2' in node_ids
            
        finally:
            cleanup_test_files(db_path, benchmark_path)


@pytest.mark.integration
class TestCompleteUploadFlow:
    """
    Integration test untuk complete upload flow.
    Validates: Requirements 2.1, 3.1, 3.3, 3.4
    """
    
    def test_upload_flow_client_master_worker_confirm(self, tmp_path):
        """Test flow lengkap: client -> master -> worker -> confirm."""
        master_app, db, db_path, benchmark_path = create_test_master()
        master_client = master_app.test_client()
        
        storage_path = str(tmp_path / 'storage')
        os.makedirs(storage_path, exist_ok=True)
        
        try:
            # 1. Register worker ke master
            master_client.post('/api/heartbeat', json={
                'node_id': 'worker-1',
                'node_ip': '127.0.0.1',
                'port': 6001,
                'free_space_gb': 100.0
            })
            
            # 2. Client request upload (file besar > 10MB)
            resp = master_client.post('/api/request_upload', json={
                'filename': 'bigfile.zip',
                'size_mb': 50.0
            })
            
            assert resp.status_code == 200
            data = resp.get_json()
            assert data['action'] == 'direct_transfer'
            assert 'upload_token' in data
            
            token = data['upload_token']
            
            # 3. Simulasi upload ke worker (konfirmasi langsung ke master)
            resp = master_client.post('/api/upload_confirm', json={
                'token': token,
                'filename': 'bigfile.zip',
                'size_mb': 50.0,
                'stored_on_node': 'worker-1',
                'upload_time_sec': 2.5
            })
            
            assert resp.status_code == 201
            assert 'file_id' in resp.get_json()
            
            # 4. Verifikasi metadata tersimpan
            resp = master_client.get('/api/files')
            files = resp.get_json()['files']
            assert len(files) == 1
            assert files[0]['filename'] == 'bigfile.zip'
            assert files[0]['stored_on_node'] == 'worker-1'
            
        finally:
            cleanup_test_files(db_path, benchmark_path, storage_path)
    
    def test_file_kecil_route_ke_master(self, tmp_path):
        """File kecil (<=10MB) harus route ke master."""
        master_app, db, db_path, benchmark_path = create_test_master()
        master_client = master_app.test_client()
        
        try:
            # Register worker
            master_client.post('/api/heartbeat', json={
                'node_id': 'worker-1',
                'node_ip': '127.0.0.1',
                'port': 6001,
                'free_space_gb': 100.0
            })
            
            # Request upload file kecil
            resp = master_client.post('/api/request_upload', json={
                'filename': 'small.txt',
                'size_mb': 5.0
            })
            
            assert resp.status_code == 200
            data = resp.get_json()
            assert data['action'] == 'local_upload'
            
        finally:
            cleanup_test_files(db_path, benchmark_path)
    
    def test_upload_tanpa_worker_return_error(self, tmp_path):
        """Upload file besar tanpa worker harus return error."""
        master_app, db, db_path, benchmark_path = create_test_master()
        master_client = master_app.test_client()
        
        try:
            # Request upload tanpa worker terdaftar
            resp = master_client.post('/api/request_upload', json={
                'filename': 'bigfile.zip',
                'size_mb': 50.0
            })
            
            assert resp.status_code == 503
            assert resp.get_json()['code'] == 'NO_WORKERS'
            
        finally:
            cleanup_test_files(db_path, benchmark_path)


@pytest.mark.integration
class TestFaultTolerance:
    """
    Integration test untuk fault tolerance.
    Validates: Requirements 1.4, 7.1, 7.2
    """
    
    def test_node_jadi_offline_setelah_timeout(self, tmp_path):
        """Node harus jadi OFFLINE setelah heartbeat timeout."""
        master_app, db, db_path, benchmark_path = create_test_master()
        master_client = master_app.test_client()
        
        try:
            # Register worker
            master_client.post('/api/heartbeat', json={
                'node_id': 'worker-1',
                'node_ip': '192.168.1.100',
                'port': 6001,
                'free_space_gb': 100.0
            })
            
            # Verifikasi node ONLINE
            resp = master_client.get('/api/nodes')
            assert resp.get_json()['nodes'][0]['status'] == 'ONLINE'
            
            # Simulasi timeout dengan mengubah last_heartbeat
            with db.connection() as conn:
                cursor = conn.cursor()
                old_time = datetime.now() - timedelta(seconds=120)
                cursor.execute(
                    "UPDATE nodes SET last_heartbeat = ? WHERE node_id = ?",
                    (old_time, 'worker-1')
                )
            
            # Jalankan health check
            master_app.registry.check_node_health()
            
            # Verifikasi node OFFLINE
            resp = master_client.get('/api/nodes')
            assert resp.get_json()['nodes'][0]['status'] == 'OFFLINE'
            
        finally:
            cleanup_test_files(db_path, benchmark_path)
    
    def test_node_offline_tidak_dipilih_untuk_routing(self, tmp_path):
        """Node OFFLINE tidak boleh dipilih untuk routing."""
        master_app, db, db_path, benchmark_path = create_test_master()
        master_client = master_app.test_client()
        
        try:
            # Register worker
            master_client.post('/api/heartbeat', json={
                'node_id': 'worker-1',
                'node_ip': '192.168.1.100',
                'port': 6001,
                'free_space_gb': 100.0
            })
            
            # Set node ke OFFLINE
            with db.connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "UPDATE nodes SET status = 'OFFLINE' WHERE node_id = ?",
                    ('worker-1',)
                )
            
            # Request upload file besar
            resp = master_client.post('/api/request_upload', json={
                'filename': 'bigfile.zip',
                'size_mb': 50.0
            })
            
            # Harus error karena tidak ada node ONLINE
            assert resp.status_code == 503
            assert resp.get_json()['code'] == 'NO_WORKERS'
            
        finally:
            cleanup_test_files(db_path, benchmark_path)
    
    def test_node_kembali_online_setelah_heartbeat(self, tmp_path):
        """Node OFFLINE harus kembali ONLINE setelah heartbeat."""
        master_app, db, db_path, benchmark_path = create_test_master()
        master_client = master_app.test_client()
        
        try:
            # Register worker
            master_client.post('/api/heartbeat', json={
                'node_id': 'worker-1',
                'node_ip': '192.168.1.100',
                'port': 6001,
                'free_space_gb': 100.0
            })
            
            # Set node ke OFFLINE
            with db.connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "UPDATE nodes SET status = 'OFFLINE' WHERE node_id = ?",
                    ('worker-1',)
                )
            
            # Verifikasi OFFLINE
            resp = master_client.get('/api/nodes')
            assert resp.get_json()['nodes'][0]['status'] == 'OFFLINE'
            
            # Kirim heartbeat lagi
            resp = master_client.post('/api/heartbeat', json={
                'node_id': 'worker-1',
                'node_ip': '192.168.1.100',
                'port': 6001,
                'free_space_gb': 100.0
            })
            assert resp.status_code == 200
            
            # Verifikasi kembali ONLINE
            resp = master_client.get('/api/nodes')
            assert resp.get_json()['nodes'][0]['status'] == 'ONLINE'
            
            # Sekarang routing harus berhasil
            resp = master_client.post('/api/request_upload', json={
                'filename': 'bigfile.zip',
                'size_mb': 50.0
            })
            assert resp.status_code == 200
            assert resp.get_json()['action'] == 'direct_transfer'
            
        finally:
            cleanup_test_files(db_path, benchmark_path)
    
    def test_health_check_scheduler_mark_stale_nodes(self, tmp_path):
        """Health check scheduler harus mark stale nodes sebagai OFFLINE."""
        master_app, db, db_path, benchmark_path = create_test_master()
        master_client = master_app.test_client()
        
        try:
            # Register 2 workers
            master_client.post('/api/heartbeat', json={
                'node_id': 'worker-1',
                'node_ip': '192.168.1.100',
                'port': 6001,
                'free_space_gb': 100.0
            })
            master_client.post('/api/heartbeat', json={
                'node_id': 'worker-2',
                'node_ip': '192.168.1.101',
                'port': 6002,
                'free_space_gb': 200.0
            })
            
            # Set worker-1 ke stale (heartbeat lama)
            with db.connection() as conn:
                cursor = conn.cursor()
                old_time = datetime.now() - timedelta(seconds=120)
                cursor.execute(
                    "UPDATE nodes SET last_heartbeat = ? WHERE node_id = ?",
                    (old_time, 'worker-1')
                )
            
            # Buat scheduler dan jalankan sekali
            scheduler = HealthCheckScheduler(master_app.registry, interval=30)
            offline_count = scheduler.run_once()
            
            assert offline_count == 1
            
            # Verifikasi worker-1 OFFLINE, worker-2 masih ONLINE
            resp = master_client.get('/api/nodes')
            nodes = {n['node_id']: n['status'] for n in resp.get_json()['nodes']}
            
            assert nodes['worker-1'] == 'OFFLINE'
            assert nodes['worker-2'] == 'ONLINE'
            
        finally:
            cleanup_test_files(db_path, benchmark_path)
