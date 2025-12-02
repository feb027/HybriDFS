"""
Property test untuk Web Dashboard HybriDFS.
Property 14: Dashboard Node Display
"""
import pytest
import tempfile
import os
from hypothesis import given, strategies as st, settings

from master.app import create_app
from master.database import Database


# Strategies untuk data valid
valid_node_id = st.text(min_size=1, max_size=50, alphabet=st.characters(
    whitelist_categories=('L', 'N', 'Pd')
)).filter(lambda x: x.strip())

valid_ip_octet = st.integers(min_value=0, max_value=255)
valid_ip = st.tuples(valid_ip_octet, valid_ip_octet, valid_ip_octet, valid_ip_octet).map(
    lambda t: f"{t[0]}.{t[1]}.{t[2]}.{t[3]}"
)

valid_port = st.integers(min_value=1024, max_value=65535)
valid_free_space = st.floats(min_value=1.0, max_value=10000.0, allow_nan=False, allow_infinity=False)

valid_filename = st.text(
    min_size=1, max_size=50,
    alphabet=st.characters(whitelist_categories=('L', 'N'))
).filter(lambda x: x.strip()).map(lambda x: x + '.txt')

valid_file_size = st.floats(min_value=0.001, max_value=1000.0, allow_nan=False, allow_infinity=False)


def create_test_app():
    """Buat Flask app dengan database temp file untuk testing."""
    fd, db_path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    
    fd2, benchmark_path = tempfile.mkstemp(suffix='.csv')
    os.close(fd2)
    
    db = Database(db_path)
    db.initialize()
    
    app = create_app('testing', db=db)
    app.config['BENCHMARK_LOG_PATH'] = benchmark_path
    app.benchmark_logger.log_path = benchmark_path
    
    client = app.test_client()
    
    return client, app, db, db_path, benchmark_path


def cleanup_test_files(*paths):
    """Hapus temp files."""
    for path in paths:
        try:
            os.unlink(path)
        except OSError:
            pass


@pytest.mark.property
class TestDashboardNodeDisplay:
    """
    Feature: hybridfs, Property 14: Dashboard Node Display
    Validates: Requirements 6.1
    
    *For any* set of registered nodes, the dashboard render SHALL include 
    all nodes with their current status displayed.
    """
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space
    )
    @settings(max_examples=100, deadline=None)
    def test_dashboard_harus_tampilkan_node_terdaftar(
        self, node_id, ip, port, free_space
    ):
        """Dashboard harus menampilkan semua node yang terdaftar."""
        client, app, db, db_path, benchmark_path = create_test_app()
        try:
            # Register worker node
            client.post('/api/heartbeat', json={
                'node_id': node_id,
                'node_ip': ip,
                'port': port,
                'free_space_gb': free_space
            })
            
            # Akses dashboard
            resp = client.get('/dashboard')
            
            assert resp.status_code == 200
            html = resp.data.decode('utf-8')
            
            # Verifikasi node_id muncul di HTML
            assert node_id in html
            # Verifikasi IP muncul
            assert ip in html
            # Verifikasi port muncul
            assert str(port) in html
        finally:
            cleanup_test_files(db_path, benchmark_path)
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space
    )
    @settings(max_examples=100, deadline=None)
    def test_dashboard_harus_tampilkan_status_online(
        self, node_id, ip, port, free_space
    ):
        """Node yang baru heartbeat harus tampil dengan status ONLINE."""
        client, app, db, db_path, benchmark_path = create_test_app()
        try:
            # Register worker node (otomatis ONLINE)
            client.post('/api/heartbeat', json={
                'node_id': node_id,
                'node_ip': ip,
                'port': port,
                'free_space_gb': free_space
            })
            
            # Akses dashboard
            resp = client.get('/dashboard')
            html = resp.data.decode('utf-8')
            
            # Verifikasi status ONLINE muncul
            assert 'ONLINE' in html
            # Verifikasi class CSS untuk status online
            assert 'status-online' in html or 'online' in html.lower()
        finally:
            cleanup_test_files(db_path, benchmark_path)
    
    @given(
        nodes=st.lists(
            st.tuples(valid_node_id, valid_ip, valid_port, valid_free_space),
            min_size=1,
            max_size=5,
            unique_by=lambda x: x[0]  # Unique by node_id
        )
    )
    @settings(max_examples=50, deadline=None)
    def test_dashboard_harus_tampilkan_semua_node(self, nodes):
        """Dashboard harus menampilkan semua node yang terdaftar."""
        client, app, db, db_path, benchmark_path = create_test_app()
        try:
            # Register semua nodes
            for node_id, ip, port, free_space in nodes:
                client.post('/api/heartbeat', json={
                    'node_id': node_id,
                    'node_ip': ip,
                    'port': port,
                    'free_space_gb': free_space
                })
            
            # Akses dashboard
            resp = client.get('/dashboard')
            html = resp.data.decode('utf-8')
            
            # Verifikasi semua node_id muncul
            for node_id, ip, port, free_space in nodes:
                assert node_id in html, f"Node {node_id} tidak muncul di dashboard"
        finally:
            cleanup_test_files(db_path, benchmark_path)
    
    def test_dashboard_kosong_tanpa_node(self):
        """Dashboard tanpa node harus tampil dengan pesan kosong."""
        client, app, db, db_path, benchmark_path = create_test_app()
        try:
            resp = client.get('/dashboard')
            
            assert resp.status_code == 200
            html = resp.data.decode('utf-8')
            
            # Verifikasi pesan kosong muncul
            assert 'Belum ada worker node' in html or 'nodes-table' not in html
        finally:
            cleanup_test_files(db_path, benchmark_path)


@pytest.mark.property
class TestDashboardFileDisplay:
    """
    Test tambahan untuk tampilan file di dashboard.
    Validates: Requirements 6.2
    """
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        filename=valid_filename,
        size_mb=valid_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_dashboard_harus_tampilkan_file_uploaded(
        self, node_id, ip, port, free_space, filename, size_mb
    ):
        """Dashboard harus menampilkan file yang sudah diupload."""
        client, app, db, db_path, benchmark_path = create_test_app()
        try:
            # Register worker node
            client.post('/api/heartbeat', json={
                'node_id': node_id,
                'node_ip': ip,
                'port': port,
                'free_space_gb': free_space
            })
            
            # Request upload
            resp = client.post('/api/request_upload', json={
                'filename': filename,
                'size_mb': size_mb
            })
            token = resp.get_json()['upload_token']
            
            # Konfirmasi upload
            client.post('/api/upload_confirm', json={
                'token': token,
                'filename': filename,
                'size_mb': size_mb,
                'stored_on_node': node_id,
                'upload_time_sec': 1.0
            })
            
            # Akses dashboard
            resp = client.get('/dashboard')
            html = resp.data.decode('utf-8')
            
            # Verifikasi filename muncul
            assert filename in html
            # Verifikasi storage location muncul
            assert node_id in html
        finally:
            cleanup_test_files(db_path, benchmark_path)
    
    def test_dashboard_kosong_tanpa_file(self):
        """Dashboard tanpa file harus tampil dengan pesan kosong."""
        client, app, db, db_path, benchmark_path = create_test_app()
        try:
            resp = client.get('/dashboard')
            
            assert resp.status_code == 200
            html = resp.data.decode('utf-8')
            
            # Verifikasi pesan kosong muncul
            assert 'Belum ada file' in html or 'files-table' not in html
        finally:
            cleanup_test_files(db_path, benchmark_path)
