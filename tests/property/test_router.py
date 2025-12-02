"""
Property test untuk Smart Router HybriDFS.
Property 4: Large File Routing
Property 5: Small File Routing
Property 6: Node Selection Validity
Property 7: Routing Response Completeness
"""
import pytest
import tempfile
import os
from hypothesis import given, strategies as st, settings, assume

from master.database import Database
from master.registry import NodeRegistry
from master.token_manager import TokenManager
from master.router import SmartRouter, SIZE_THRESHOLD_MB


# Strategies untuk data valid
valid_node_id = st.text(min_size=1, max_size=50, alphabet=st.characters(
    whitelist_categories=('L', 'N', 'Pd')
)).filter(lambda x: x.strip())

valid_ip_octet = st.integers(min_value=0, max_value=255)
valid_ip = st.tuples(valid_ip_octet, valid_ip_octet, valid_ip_octet, valid_ip_octet).map(
    lambda t: f"{t[0]}.{t[1]}.{t[2]}.{t[3]}"
)

valid_port = st.integers(min_value=1024, max_value=65535)
valid_free_space = st.floats(min_value=0.1, max_value=10000.0, allow_nan=False, allow_infinity=False)
valid_filename = st.text(min_size=1, max_size=100, alphabet=st.characters(
    whitelist_categories=('L', 'N', 'Pd', 'Pc')
)).filter(lambda x: x.strip())

# File size strategies
large_file_size = st.floats(min_value=10.01, max_value=10000.0, allow_nan=False, allow_infinity=False)
small_file_size = st.floats(min_value=0.001, max_value=10.0, allow_nan=False, allow_infinity=False)


def create_test_router():
    """Buat router dengan database temp file untuk testing."""
    fd, db_path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    
    db = Database(db_path)
    db.initialize()
    registry = NodeRegistry(db, heartbeat_timeout_sec=60)
    token_manager = TokenManager(db, token_expiry_sec=300)
    router = SmartRouter(registry, token_manager)
    
    return router, registry, token_manager, db, db_path


def cleanup_test_db(db_path):
    """Hapus temp database file."""
    try:
        os.unlink(db_path)
    except OSError:
        pass


@pytest.mark.property
class TestLargeFileRouting:
    """
    Feature: hybridfs, Property 4: Large File Routing
    Validates: Requirements 2.1
    
    *For any* upload request with size_mb > 10 and at least one ONLINE 
    worker node available, the routing decision SHALL have action="direct_transfer" 
    with valid target_node_ip and target_port.
    """
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        filename=valid_filename,
        size_mb=large_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_file_besar_harus_route_ke_worker(self, node_id, ip, port, 
                                               free_space, filename, size_mb):
        """File >10MB harus di-route ke worker node."""
        # Pastikan free space cukup untuk file
        assume(free_space >= size_mb / 1024.0)
        
        router, registry, token_manager, db, db_path = create_test_router()
        try:
            # Register worker node
            registry.register_node(node_id, ip, port, free_space)
            
            # Request routing
            decision = router.decide_target(filename, size_mb)
            
            # Verifikasi
            assert decision is not None
            assert decision.action == 'direct_transfer'
            assert decision.target_node_ip == ip
            assert decision.target_port == port
        finally:
            cleanup_test_db(db_path)
    
    @given(
        filename=valid_filename,
        size_mb=large_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_file_besar_tanpa_worker_return_none(self, filename, size_mb):
        """File besar tanpa worker tersedia harus return None."""
        router, registry, token_manager, db, db_path = create_test_router()
        try:
            # Tidak ada worker yang diregister
            decision = router.decide_target(filename, size_mb)
            
            # Verifikasi return None
            assert decision is None
        finally:
            cleanup_test_db(db_path)


@pytest.mark.property
class TestSmallFileRouting:
    """
    Feature: hybridfs, Property 5: Small File Routing
    Validates: Requirements 2.2
    
    *For any* upload request with size_mb <= 10, the routing decision 
    SHALL allow local upload to Master Node.
    """
    
    @given(
        filename=valid_filename,
        size_mb=small_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_file_kecil_harus_route_ke_master(self, filename, size_mb):
        """File <=10MB harus di-route ke master node (local_upload)."""
        router, registry, token_manager, db, db_path = create_test_router()
        try:
            # Request routing (tanpa worker pun harus berhasil)
            decision = router.decide_target(filename, size_mb)
            
            # Verifikasi
            assert decision is not None
            assert decision.action == 'local_upload'
            assert decision.target_node_ip is None
            assert decision.target_port is None
        finally:
            cleanup_test_db(db_path)
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        filename=valid_filename,
        size_mb=small_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_file_kecil_tetap_ke_master_walau_ada_worker(self, node_id, ip, port,
                                                          free_space, filename, size_mb):
        """File kecil tetap ke master meskipun ada worker tersedia."""
        router, registry, token_manager, db, db_path = create_test_router()
        try:
            # Register worker node
            registry.register_node(node_id, ip, port, free_space)
            
            # Request routing
            decision = router.decide_target(filename, size_mb)
            
            # Verifikasi tetap local_upload
            assert decision is not None
            assert decision.action == 'local_upload'
        finally:
            cleanup_test_db(db_path)
    
    @given(
        filename=valid_filename
    )
    @settings(max_examples=100, deadline=None)
    def test_file_tepat_10mb_ke_master(self, filename):
        """File tepat 10MB harus ke master (boundary test)."""
        router, registry, token_manager, db, db_path = create_test_router()
        try:
            # Request routing dengan ukuran tepat 10MB
            decision = router.decide_target(filename, SIZE_THRESHOLD_MB)
            
            # Verifikasi local_upload
            assert decision is not None
            assert decision.action == 'local_upload'
        finally:
            cleanup_test_db(db_path)



@pytest.mark.property
class TestNodeSelectionValidity:
    """
    Feature: hybridfs, Property 6: Node Selection Validity
    Validates: Requirements 2.3, 7.2
    
    *For any* routing decision that selects a worker node, the selected node 
    SHALL have status=ONLINE and free_space_gb >= requested file size. 
    OFFLINE nodes SHALL never be selected.
    """
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        filename=valid_filename,
        size_mb=large_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_hanya_node_online_yang_dipilih(self, node_id, ip, port, 
                                            free_space, filename, size_mb):
        """Hanya node ONLINE yang boleh dipilih untuk routing."""
        assume(free_space >= size_mb / 1024.0)
        
        router, registry, token_manager, db, db_path = create_test_router()
        try:
            # Register node
            registry.register_node(node_id, ip, port, free_space)
            
            # Pilih worker
            selected = router.select_worker(size_mb)
            
            # Verifikasi node ONLINE
            assert selected is not None
            assert selected.status == 'ONLINE'
        finally:
            cleanup_test_db(db_path)
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        filename=valid_filename,
        size_mb=large_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_node_offline_tidak_dipilih(self, node_id, ip, port, 
                                         free_space, filename, size_mb):
        """Node OFFLINE tidak boleh dipilih untuk routing (Req 7.2)."""
        router, registry, token_manager, db, db_path = create_test_router()
        try:
            # Register node
            registry.register_node(node_id, ip, port, free_space)
            
            # Set node ke OFFLINE
            with db.connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "UPDATE nodes SET status = 'OFFLINE' WHERE node_id = ?",
                    (node_id,)
                )
            
            # Coba pilih worker
            selected = router.select_worker(size_mb)
            
            # Verifikasi tidak ada yang dipilih
            assert selected is None
        finally:
            cleanup_test_db(db_path)
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        filename=valid_filename,
        size_mb=large_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_node_tanpa_cukup_space_tidak_dipilih(self, node_id, ip, port, 
                                                   filename, size_mb):
        """Node tanpa cukup free space tidak boleh dipilih."""
        router, registry, token_manager, db, db_path = create_test_router()
        try:
            # Register node dengan free space sangat kecil
            tiny_space = 0.001  # 1MB, pasti kurang untuk file besar
            registry.register_node(node_id, ip, port, tiny_space)
            
            # Coba pilih worker untuk file besar
            selected = router.select_worker(size_mb)
            
            # Verifikasi tidak ada yang dipilih
            assert selected is None
        finally:
            cleanup_test_db(db_path)
    
    @given(
        node_ids=st.lists(valid_node_id, min_size=2, max_size=5, unique=True),
        ip=valid_ip,
        port=valid_port,
        filename=valid_filename,
        size_mb=large_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_pilih_node_dengan_space_terbesar(self, node_ids, ip, port, 
                                               filename, size_mb):
        """Harus pilih node dengan free space terbesar."""
        router, registry, token_manager, db, db_path = create_test_router()
        try:
            # Register beberapa node dengan free space berbeda
            max_space = 0
            max_space_node = None
            
            for i, node_id in enumerate(node_ids):
                # Beri free space yang cukup dan berbeda-beda
                space = 100.0 + (i * 50.0)  # 100, 150, 200, ...
                registry.register_node(node_id, ip, port + i, space)
                
                if space > max_space:
                    max_space = space
                    max_space_node = node_id
            
            # Pilih worker
            selected = router.select_worker(size_mb)
            
            # Verifikasi node dengan space terbesar yang dipilih
            assert selected is not None
            assert selected.node_id == max_space_node
            assert selected.free_space_gb == max_space
        finally:
            cleanup_test_db(db_path)



@pytest.mark.property
class TestRoutingResponseCompleteness:
    """
    Feature: hybridfs, Property 7: Routing Response Completeness
    Validates: Requirements 2.4
    
    *For any* successful routing decision for direct_transfer, the response 
    SHALL contain non-null target_node_ip, positive target_port, and 
    unique non-empty upload_token.
    """
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        filename=valid_filename,
        size_mb=large_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_direct_transfer_harus_punya_target_ip(self, node_id, ip, port,
                                                    free_space, filename, size_mb):
        """Response direct_transfer harus punya target_node_ip non-null."""
        assume(free_space >= size_mb / 1024.0)
        
        router, registry, token_manager, db, db_path = create_test_router()
        try:
            # Register worker
            registry.register_node(node_id, ip, port, free_space)
            
            # Request routing
            decision = router.decide_target(filename, size_mb)
            
            # Verifikasi
            assert decision is not None
            assert decision.action == 'direct_transfer'
            assert decision.target_node_ip is not None
            assert len(decision.target_node_ip) > 0
        finally:
            cleanup_test_db(db_path)
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        filename=valid_filename,
        size_mb=large_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_direct_transfer_harus_punya_port_positif(self, node_id, ip, port,
                                                       free_space, filename, size_mb):
        """Response direct_transfer harus punya target_port positif."""
        assume(free_space >= size_mb / 1024.0)
        
        router, registry, token_manager, db, db_path = create_test_router()
        try:
            # Register worker
            registry.register_node(node_id, ip, port, free_space)
            
            # Request routing
            decision = router.decide_target(filename, size_mb)
            
            # Verifikasi
            assert decision is not None
            assert decision.target_port is not None
            assert decision.target_port > 0
        finally:
            cleanup_test_db(db_path)
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        filename=valid_filename,
        size_mb=large_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_direct_transfer_harus_punya_token_unik(self, node_id, ip, port,
                                                     free_space, filename, size_mb):
        """Response direct_transfer harus punya upload_token unik non-empty."""
        assume(free_space >= size_mb / 1024.0)
        
        router, registry, token_manager, db, db_path = create_test_router()
        try:
            # Register worker
            registry.register_node(node_id, ip, port, free_space)
            
            # Request routing dua kali
            decision1 = router.decide_target(filename, size_mb)
            decision2 = router.decide_target(filename, size_mb)
            
            # Verifikasi token non-empty
            assert decision1 is not None
            assert decision1.upload_token is not None
            assert len(decision1.upload_token) > 0
            
            # Verifikasi token unik
            assert decision2 is not None
            assert decision1.upload_token != decision2.upload_token
        finally:
            cleanup_test_db(db_path)
    
    @given(
        filename=valid_filename,
        size_mb=small_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_local_upload_harus_punya_token(self, filename, size_mb):
        """Response local_upload juga harus punya upload_token."""
        router, registry, token_manager, db, db_path = create_test_router()
        try:
            # Request routing untuk file kecil
            decision = router.decide_target(filename, size_mb)
            
            # Verifikasi token ada
            assert decision is not None
            assert decision.upload_token is not None
            assert len(decision.upload_token) > 0
        finally:
            cleanup_test_db(db_path)
    
    @given(
        node_id=valid_node_id,
        ip=valid_ip,
        port=valid_port,
        free_space=valid_free_space,
        filename=valid_filename,
        size_mb=large_file_size
    )
    @settings(max_examples=100, deadline=None)
    def test_token_tersimpan_di_database(self, node_id, ip, port,
                                          free_space, filename, size_mb):
        """Token yang dihasilkan harus tersimpan di database."""
        assume(free_space >= size_mb / 1024.0)
        
        router, registry, token_manager, db, db_path = create_test_router()
        try:
            # Register worker
            registry.register_node(node_id, ip, port, free_space)
            
            # Request routing
            decision = router.decide_target(filename, size_mb)
            
            # Verifikasi token tersimpan
            assert decision is not None
            stored_token = token_manager.get_token(decision.upload_token)
            assert stored_token is not None
            assert stored_token.filename == filename
        finally:
            cleanup_test_db(db_path)
