"""
Property test untuk Node Registry HybriDFS.
Property 2: Heartbeat Updates Node Status
Property 3: Stale Node Detection
"""
import pytest
import tempfile
import os
from datetime import datetime, timedelta
from hypothesis import given, strategies as st, settings

from master.database import Database
from master.registry import NodeRegistry


# Strategies untuk data valid
valid_node_id = st.text(min_size=1, max_size=50, alphabet=st.characters(
    whitelist_categories=('L', 'N', 'Pd')
)).filter(lambda x: x.strip())

valid_ip_octet = st.integers(min_value=0, max_value=255)
valid_ip = st.tuples(valid_ip_octet, valid_ip_octet, valid_ip_octet, valid_ip_octet).map(
    lambda t: f"{t[0]}.{t[1]}.{t[2]}.{t[3]}"
)

valid_port = st.integers(min_value=1024, max_value=65535)
valid_free_space = st.floats(min_value=0.0, max_value=10000.0, allow_nan=False, allow_infinity=False)


def create_test_registry():
    """Buat registry dengan database temp file untuk testing."""
    # Pakai temp file karena in-memory SQLite buat koneksi baru tiap kali
    fd, db_path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    
    db = Database(db_path)
    db.initialize()
    registry = NodeRegistry(db, heartbeat_timeout_sec=60)
    
    return registry, db, db_path


def cleanup_test_db(db_path):
    """Hapus temp database file."""
    try:
        os.unlink(db_path)
    except OSError:
        pass


@pytest.mark.property
class TestHeartbeatUpdatesNodeStatus:
    """
    Feature: hybridfs, Property 2: Heartbeat Updates Node Status
    Validates: Requirements 1.3, 7.3
    
    *For any* valid heartbeat received by the Master Node, 
    the corresponding node's status SHALL be ONLINE and 
    last_heartbeat timestamp SHALL be updated to current time.
    """
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space
    )
    @settings(max_examples=100, deadline=None)
    def test_heartbeat_harus_set_status_online(self, node_id, ip, port, free_space):
        """Heartbeat harus set status node ke ONLINE."""
        registry, db, db_path = create_test_registry()
        try:
            # Register node dulu
            registry.register_node(node_id, ip, port, free_space)
            
            # Kirim heartbeat
            result = registry.update_heartbeat(node_id)
            
            # Verifikasi
            assert result is True
            node = registry.get_node(node_id)
            assert node is not None
            assert node.status == 'ONLINE'
        finally:
            cleanup_test_db(db_path)

    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space
    )
    @settings(max_examples=100, deadline=None)
    def test_heartbeat_harus_update_timestamp(self, node_id, ip, port, free_space):
        """Heartbeat harus update last_heartbeat ke waktu sekarang."""
        registry, db, db_path = create_test_registry()
        try:
            # Register node
            registry.register_node(node_id, ip, port, free_space)
            
            # Ambil timestamp awal
            node_before = registry.get_node(node_id)
            time_before = node_before.last_heartbeat
            
            # Kirim heartbeat
            registry.update_heartbeat(node_id)
            
            # Verifikasi timestamp diupdate
            node_after = registry.get_node(node_id)
            assert node_after.last_heartbeat >= time_before
        finally:
            cleanup_test_db(db_path)
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        new_free_space=valid_free_space
    )
    @settings(max_examples=100, deadline=None)
    def test_heartbeat_harus_update_free_space(self, node_id, ip, port, 
                                              free_space, new_free_space):
        """Heartbeat dengan free_space baru harus update nilai tersebut."""
        registry, db, db_path = create_test_registry()
        try:
            # Register node
            registry.register_node(node_id, ip, port, free_space)
            
            # Kirim heartbeat dengan free_space baru
            registry.update_heartbeat(node_id, free_space_gb=new_free_space)
            
            # Verifikasi free_space diupdate
            node = registry.get_node(node_id)
            assert node.free_space_gb == new_free_space
        finally:
            cleanup_test_db(db_path)
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space
    )
    @settings(max_examples=100, deadline=None)
    def test_node_offline_jadi_online_setelah_heartbeat(self, node_id, 
                                                         ip, port, free_space):
        """Node OFFLINE harus jadi ONLINE setelah heartbeat (Req 7.3)."""
        registry, db, db_path = create_test_registry()
        try:
            # Register node
            registry.register_node(node_id, ip, port, free_space)
            
            # Set node ke OFFLINE secara manual
            with db.connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "UPDATE nodes SET status = 'OFFLINE' WHERE node_id = ?",
                    (node_id,)
                )
            
            # Verifikasi node OFFLINE
            node = registry.get_node(node_id)
            assert node.status == 'OFFLINE'
            
            # Kirim heartbeat
            registry.update_heartbeat(node_id)
            
            # Verifikasi node jadi ONLINE
            node = registry.get_node(node_id)
            assert node.status == 'ONLINE'
        finally:
            cleanup_test_db(db_path)


@pytest.mark.property
class TestStaleNodeDetection:
    """
    Feature: hybridfs, Property 3: Stale Node Detection
    Validates: Requirements 1.4
    
    *For any* node with last_heartbeat older than 60 seconds, 
    after running health check, the node's status SHALL be OFFLINE.
    """
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        stale_seconds=st.integers(min_value=61, max_value=3600)
    )
    @settings(max_examples=100, deadline=None)
    def test_node_stale_harus_jadi_offline(self, node_id, ip, port, free_space, stale_seconds):
        """Node dengan heartbeat > 60 detik harus di-mark OFFLINE."""
        registry, db, db_path = create_test_registry()
        try:
            # Register node
            registry.register_node(node_id, ip, port, free_space)
            
            # Set last_heartbeat ke waktu lampau (stale)
            stale_time = datetime.now() - timedelta(seconds=stale_seconds)
            with db.connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "UPDATE nodes SET last_heartbeat = ? WHERE node_id = ?",
                    (stale_time, node_id)
                )
            
            # Verifikasi node masih ONLINE sebelum health check
            node = registry.get_node(node_id)
            assert node.status == 'ONLINE'
            
            # Jalankan health check
            registry.check_node_health()
            
            # Verifikasi node sekarang OFFLINE
            node = registry.get_node(node_id)
            assert node.status == 'OFFLINE'
        finally:
            cleanup_test_db(db_path)
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        fresh_seconds=st.integers(min_value=0, max_value=59)
    )
    @settings(max_examples=100, deadline=None)
    def test_node_fresh_tetap_online(self, node_id, ip, port, free_space, fresh_seconds):
        """Node dengan heartbeat < 60 detik harus tetap ONLINE."""
        registry, db, db_path = create_test_registry()
        try:
            # Register node
            registry.register_node(node_id, ip, port, free_space)
            
            # Set last_heartbeat ke waktu baru-baru ini (fresh)
            fresh_time = datetime.now() - timedelta(seconds=fresh_seconds)
            with db.connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "UPDATE nodes SET last_heartbeat = ? WHERE node_id = ?",
                    (fresh_time, node_id)
                )
            
            # Jalankan health check
            registry.check_node_health()
            
            # Verifikasi node masih ONLINE
            node = registry.get_node(node_id)
            assert node.status == 'ONLINE'
        finally:
            cleanup_test_db(db_path)
    
    @given(
        node_ids=st.lists(valid_node_id, min_size=2, max_size=5, unique=True),
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space
    )
    @settings(max_examples=100, deadline=None)
    def test_hanya_node_stale_yang_jadi_offline(self, node_ids, ip, port, free_space):
        """Hanya node stale yang di-mark OFFLINE, node fresh tetap ONLINE."""
        registry, db, db_path = create_test_registry()
        try:
            # Register semua node
            for i, node_id in enumerate(node_ids):
                registry.register_node(node_id, ip, port + i, free_space)
            
            # Set node pertama sebagai stale (>60 detik)
            stale_time = datetime.now() - timedelta(seconds=120)
            with db.connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "UPDATE nodes SET last_heartbeat = ? WHERE node_id = ?",
                    (stale_time, node_ids[0])
                )
            
            # Jalankan health check
            registry.check_node_health()
            
            # Verifikasi node pertama OFFLINE
            stale_node = registry.get_node(node_ids[0])
            assert stale_node.status == 'OFFLINE'
            
            # Verifikasi node lainnya masih ONLINE
            for node_id in node_ids[1:]:
                node = registry.get_node(node_id)
                assert node.status == 'ONLINE'
        finally:
            cleanup_test_db(db_path)
