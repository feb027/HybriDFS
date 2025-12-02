"""
Property test untuk Master Node Flask API HybriDFS.
Property 10: File Metadata Persistence
Property 11: File List Completeness
"""
import pytest
import tempfile
import os
from datetime import datetime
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

# Filename strategy - karakter aman untuk nama file
valid_filename = st.text(
    min_size=1, max_size=100,
    alphabet=st.characters(whitelist_categories=('L', 'N', 'Pd'))
).filter(lambda x: x.strip()).map(lambda x: x + '.txt')

valid_file_size = st.floats(min_value=0.001, max_value=1000.0, allow_nan=False, allow_infinity=False)
valid_upload_time = st.floats(min_value=0.001, max_value=3600.0, allow_nan=False, allow_infinity=False)


def create_test_app():
    """Buat Flask app dengan database temp file untuk testing."""
    fd, db_path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    
    # Buat temp file untuk benchmark log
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
class TestFileMetadataPersistence:
    """
    Feature: hybridfs, Property 10: File Metadata Persistence
    Validates: Requirements 3.3, 3.4
    
    *For any* successful file upload confirmation, the Master Node SHALL 
    store complete metadata with all required fields: filename, size_mb, 
    stored_on_node, and upload_timestamp.
    """
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        filename=valid_filename,
        size_mb=valid_file_size,
        upload_time=valid_upload_time
    )
    @settings(max_examples=100, deadline=None)
    def test_upload_confirm_harus_simpan_metadata_lengkap(
        self, node_id, ip, port, free_space, filename, size_mb, upload_time
    ):
        """Upload confirm harus simpan semua field metadata."""
        client, app, db, db_path, benchmark_path = create_test_app()
        try:
            # Register worker node dulu
            client.post('/api/heartbeat', json={
                'node_id': node_id,
                'node_ip': ip,
                'port': port,
                'free_space_gb': free_space
            })
            
            # Request upload untuk dapat token
            resp = client.post('/api/request_upload', json={
                'filename': filename,
                'size_mb': size_mb
            })
            assert resp.status_code == 200
            token = resp.get_json()['upload_token']
            
            # Konfirmasi upload
            resp = client.post('/api/upload_confirm', json={
                'token': token,
                'filename': filename,
                'size_mb': size_mb,
                'stored_on_node': node_id,
                'upload_time_sec': upload_time
            })
            
            assert resp.status_code == 201
            data = resp.get_json()
            assert 'file_id' in data
            
            # Verifikasi metadata tersimpan di database
            file_id = data['file_id']
            row = db.fetch_one("SELECT * FROM files WHERE file_id = ?", (file_id,))
            
            assert row is not None
            assert row['filename'] == filename
            assert abs(row['size_mb'] - size_mb) < 0.001
            assert row['stored_on_node'] == node_id
            assert row['upload_timestamp'] is not None
        finally:
            cleanup_test_files(db_path, benchmark_path)
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        filename=valid_filename,
        size_mb=valid_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_file_detail_harus_return_metadata_lengkap(
        self, node_id, ip, port, free_space, filename, size_mb
    ):
        """GET /api/files/<id> harus return semua field metadata."""
        client, app, db, db_path, benchmark_path = create_test_app()
        try:
            # Register worker node
            client.post('/api/heartbeat', json={
                'node_id': node_id,
                'node_ip': ip,
                'port': port,
                'free_space_gb': free_space
            })
            
            # Request upload untuk dapat token
            resp = client.post('/api/request_upload', json={
                'filename': filename,
                'size_mb': size_mb
            })
            token = resp.get_json()['upload_token']
            
            # Konfirmasi upload
            resp = client.post('/api/upload_confirm', json={
                'token': token,
                'filename': filename,
                'size_mb': size_mb,
                'stored_on_node': node_id,
                'upload_time_sec': 1.0
            })
            file_id = resp.get_json()['file_id']
            
            # Get file detail
            resp = client.get(f'/api/files/{file_id}')
            
            assert resp.status_code == 200
            data = resp.get_json()
            
            # Verifikasi semua field ada
            assert data['file_id'] == file_id
            assert data['filename'] == filename
            assert abs(data['size_mb'] - size_mb) < 0.001
            assert data['stored_on_node'] == node_id
            assert data['upload_timestamp'] is not None
        finally:
            cleanup_test_files(db_path, benchmark_path)


@pytest.mark.property
class TestFileListCompleteness:
    """
    Feature: hybridfs, Property 11: File List Completeness
    Validates: Requirements 4.1, 4.2, 4.3
    
    *For any* file list request, the response SHALL contain all stored 
    files with complete metadata (filename, size_mb, stored_on_node, 
    upload_timestamp).
    """
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        filenames=st.lists(valid_filename, min_size=1, max_size=5, unique=True),
        sizes=st.lists(valid_file_size, min_size=1, max_size=5)
    )
    @settings(max_examples=100, deadline=None)
    def test_file_list_harus_return_semua_file(
        self, node_id, ip, port, free_space, filenames, sizes
    ):
        """GET /api/files harus return semua file yang tersimpan."""
        client, app, db, db_path, benchmark_path = create_test_app()
        try:
            # Register worker node
            client.post('/api/heartbeat', json={
                'node_id': node_id,
                'node_ip': ip,
                'port': port,
                'free_space_gb': free_space
            })
            
            # Upload beberapa file
            uploaded_files = []
            for i, filename in enumerate(filenames):
                size_mb = sizes[i % len(sizes)]
                
                # Request upload
                resp = client.post('/api/request_upload', json={
                    'filename': filename,
                    'size_mb': size_mb
                })
                token = resp.get_json()['upload_token']
                
                # Konfirmasi upload
                resp = client.post('/api/upload_confirm', json={
                    'token': token,
                    'filename': filename,
                    'size_mb': size_mb,
                    'stored_on_node': node_id,
                    'upload_time_sec': 1.0
                })
                file_id = resp.get_json()['file_id']
                uploaded_files.append({
                    'file_id': file_id,
                    'filename': filename,
                    'size_mb': size_mb
                })
            
            # Get file list
            resp = client.get('/api/files')
            
            assert resp.status_code == 200
            data = resp.get_json()
            
            # Verifikasi jumlah file
            assert len(data['files']) == len(uploaded_files)
            
            # Verifikasi semua file ada dengan metadata lengkap
            returned_ids = {f['file_id'] for f in data['files']}
            for uploaded in uploaded_files:
                assert uploaded['file_id'] in returned_ids
            
            # Verifikasi setiap file punya metadata lengkap
            for file_data in data['files']:
                assert 'file_id' in file_data
                assert 'filename' in file_data
                assert 'size_mb' in file_data
                assert 'stored_on_node' in file_data
                assert 'upload_timestamp' in file_data
        finally:
            cleanup_test_files(db_path, benchmark_path)
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        filename=valid_filename,
        size_mb=valid_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_file_list_metadata_harus_akurat(
        self, node_id, ip, port, free_space, filename, size_mb
    ):
        """Metadata di file list harus sama dengan yang disimpan."""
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
            resp = client.post('/api/upload_confirm', json={
                'token': token,
                'filename': filename,
                'size_mb': size_mb,
                'stored_on_node': node_id,
                'upload_time_sec': 1.0
            })
            file_id = resp.get_json()['file_id']
            
            # Get file list
            resp = client.get('/api/files')
            data = resp.get_json()
            
            # Cari file yang baru diupload
            file_data = next(f for f in data['files'] if f['file_id'] == file_id)
            
            # Verifikasi metadata akurat
            assert file_data['filename'] == filename
            assert abs(file_data['size_mb'] - size_mb) < 0.001
            assert file_data['stored_on_node'] == node_id
        finally:
            cleanup_test_files(db_path, benchmark_path)
    
    def test_file_list_kosong_return_empty_array(self):
        """File list kosong harus return array kosong."""
        client, app, db, db_path, benchmark_path = create_test_app()
        try:
            resp = client.get('/api/files')
            
            assert resp.status_code == 200
            data = resp.get_json()
            assert data['files'] == []
        finally:
            cleanup_test_files(db_path, benchmark_path)
