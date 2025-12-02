"""
Property test untuk Token Manager HybriDFS.
Property 8: Valid Token Acceptance
Property 9: Invalid Token Rejection
"""
import pytest
import tempfile
import os
from datetime import datetime, timedelta
from hypothesis import given, strategies as st, settings

from master.database import Database
from master.token_manager import TokenManager


# Strategies untuk data valid
valid_filename = st.text(min_size=1, max_size=100, alphabet=st.characters(
    whitelist_categories=('L', 'N', 'Pd', 'Pc')
)).filter(lambda x: x.strip())

valid_node_id = st.text(min_size=1, max_size=50, alphabet=st.characters(
    whitelist_categories=('L', 'N', 'Pd')
)).filter(lambda x: x.strip())


def create_test_token_manager(token_expiry_sec: int = 300):
    """Buat TokenManager dengan database temp file untuk testing."""
    fd, db_path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    
    db = Database(db_path)
    db.initialize()
    token_manager = TokenManager(db, token_expiry_sec=token_expiry_sec)
    
    return token_manager, db, db_path


def cleanup_test_db(db_path):
    """Hapus temp database file."""
    try:
        os.unlink(db_path)
    except OSError:
        pass


@pytest.mark.property
class TestValidTokenAcceptance:
    """
    Feature: hybridfs, Property 8: Valid Token Acceptance
    Validates: Requirements 3.1
    
    *For any* file upload request with a valid (non-expired, unused) upload_token, 
    the Worker Node SHALL accept and store the file, returning success response.
    """

    @given(
        filename=valid_filename,
        target_node=valid_node_id
    )
    @settings(max_examples=100, deadline=None)
    def test_token_baru_harus_valid(self, filename, target_node):
        """Token yang baru digenerate harus valid."""
        token_manager, db, db_path = create_test_token_manager()
        try:
            # Generate token
            token = token_manager.generate_token(filename, target_node)
            
            # Validasi token
            result = token_manager.validate_token(token)
            
            # Token harus valid
            assert result is not None
            assert result.token == token
            assert result.filename == filename
            assert result.target_node == target_node
            assert result.used is False
        finally:
            cleanup_test_db(db_path)
    
    @given(
        filename=valid_filename,
        target_node=valid_node_id
    )
    @settings(max_examples=100, deadline=None)
    def test_token_harus_unik(self, filename, target_node):
        """Setiap token yang digenerate harus unik."""
        token_manager, db, db_path = create_test_token_manager()
        try:
            # Generate beberapa token
            tokens = set()
            for _ in range(10):
                token = token_manager.generate_token(filename, target_node)
                tokens.add(token)
            
            # Semua token harus unik
            assert len(tokens) == 10
        finally:
            cleanup_test_db(db_path)
    
    @given(
        filename=valid_filename,
        target_node=valid_node_id
    )
    @settings(max_examples=100, deadline=None)
    def test_token_valid_punya_data_lengkap(self, filename, target_node):
        """Token valid harus punya semua data yang diperlukan."""
        token_manager, db, db_path = create_test_token_manager()
        try:
            # Generate token
            token = token_manager.generate_token(filename, target_node)
            
            # Validasi dan cek data
            result = token_manager.validate_token(token)
            
            assert result is not None
            assert result.token is not None and len(result.token) > 0
            assert result.filename == filename
            assert result.target_node == target_node
            assert result.created_at is not None
            assert result.expires_at is not None
            assert result.expires_at > result.created_at
        finally:
            cleanup_test_db(db_path)
    
    @given(
        filename=valid_filename,
        target_node=valid_node_id
    )
    @settings(max_examples=100, deadline=None)
    def test_token_belum_expired_harus_valid(self, filename, target_node):
        """Token yang belum expired harus tetap valid."""
        token_manager, db, db_path = create_test_token_manager(token_expiry_sec=3600)
        try:
            # Generate token dengan expiry 1 jam
            token = token_manager.generate_token(filename, target_node)
            
            # Token harus valid
            result = token_manager.validate_token(token)
            assert result is not None
            assert result.is_valid() is True
        finally:
            cleanup_test_db(db_path)


@pytest.mark.property
class TestInvalidTokenRejection:
    """
    Feature: hybridfs, Property 9: Invalid Token Rejection
    Validates: Requirements 3.2
    
    *For any* file upload request with invalid, expired, or already-used upload_token, 
    the Worker Node SHALL reject with 401 status code.
    """
    
    @given(
        random_token=st.text(min_size=36, max_size=36)
    )
    @settings(max_examples=100, deadline=None)
    def test_token_tidak_ada_harus_ditolak(self, random_token):
        """Token yang tidak ada di database harus ditolak."""
        token_manager, db, db_path = create_test_token_manager()
        try:
            # Validasi token random yang tidak ada
            result = token_manager.validate_token(random_token)
            
            # Harus None (ditolak)
            assert result is None
        finally:
            cleanup_test_db(db_path)
    
    @given(
        filename=valid_filename,
        target_node=valid_node_id
    )
    @settings(max_examples=100, deadline=None)
    def test_token_sudah_dipakai_harus_ditolak(self, filename, target_node):
        """Token yang sudah dipakai harus ditolak."""
        token_manager, db, db_path = create_test_token_manager()
        try:
            # Generate token
            token = token_manager.generate_token(filename, target_node)
            
            # Validasi pertama harus berhasil
            result1 = token_manager.validate_token(token)
            assert result1 is not None
            
            # Invalidasi token (tandai sudah dipakai)
            token_manager.invalidate_token(token)
            
            # Validasi kedua harus gagal
            result2 = token_manager.validate_token(token)
            assert result2 is None
        finally:
            cleanup_test_db(db_path)
    
    @given(
        filename=valid_filename,
        target_node=valid_node_id
    )
    @settings(max_examples=100, deadline=None)
    def test_token_expired_harus_ditolak(self, filename, target_node):
        """Token yang sudah expired harus ditolak."""
        # Buat token manager dengan expiry sangat pendek
        token_manager, db, db_path = create_test_token_manager(token_expiry_sec=1)
        try:
            # Generate token
            token = token_manager.generate_token(filename, target_node)
            
            # Set expires_at ke waktu lampau secara manual
            past_time = datetime.now() - timedelta(seconds=10)
            with db.connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "UPDATE upload_tokens SET expires_at = ? WHERE token = ?",
                    (past_time, token)
                )
            
            # Validasi harus gagal
            result = token_manager.validate_token(token)
            assert result is None
        finally:
            cleanup_test_db(db_path)
    
    @given(
        filename=valid_filename,
        target_node=valid_node_id
    )
    @settings(max_examples=100, deadline=None)
    def test_invalidate_token_harus_berhasil(self, filename, target_node):
        """Invalidasi token yang ada harus berhasil."""
        token_manager, db, db_path = create_test_token_manager()
        try:
            # Generate token
            token = token_manager.generate_token(filename, target_node)
            
            # Invalidasi harus return True
            result = token_manager.invalidate_token(token)
            assert result is True
            
            # Cek token sudah di-mark used
            token_data = token_manager.get_token(token)
            assert token_data is not None
            assert token_data.used is True
        finally:
            cleanup_test_db(db_path)
    
    @given(
        random_token=st.text(min_size=36, max_size=36)
    )
    @settings(max_examples=100, deadline=None)
    def test_invalidate_token_tidak_ada_harus_gagal(self, random_token):
        """Invalidasi token yang tidak ada harus return False."""
        token_manager, db, db_path = create_test_token_manager()
        try:
            # Invalidasi token random
            result = token_manager.invalidate_token(random_token)
            
            # Harus False karena token tidak ada
            assert result is False
        finally:
            cleanup_test_db(db_path)
