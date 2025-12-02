"""
Property test untuk validasi data model HybriDFS.
Property 1: Registration Request Completeness
"""
import pytest
from hypothesis import given, strategies as st, settings

from master.models import validate_registration_request


# Strategy untuk data valid
valid_node_id = st.text(min_size=1, max_size=50).filter(lambda x: x.strip())

valid_ip_octet = st.integers(min_value=0, max_value=255)
valid_ip = st.tuples(valid_ip_octet, valid_ip_octet, valid_ip_octet, valid_ip_octet).map(
    lambda t: f"{t[0]}.{t[1]}.{t[2]}.{t[3]}"
)

valid_port = st.integers(min_value=1, max_value=65535)
valid_free_space = st.floats(min_value=0.0, max_value=10000.0, allow_nan=False, allow_infinity=False)


@pytest.mark.property
class TestRegistrationRequestCompleteness:
    """
    Property 1: Registration Request Completeness
    Validates: Requirements 1.1
    """
    
    @given(
        node_id=valid_node_id,
        node_ip=valid_ip,
        port=valid_port,
        free_space_gb=valid_free_space
    )
    @settings(max_examples=100)
    def test_valid_request_diterima(self, node_id, node_ip, port, free_space_gb):
        """Request valid dengan semua field harus diterima."""
        data = {
            'node_id': node_id,
            'node_ip': node_ip,
            'port': port,
            'free_space_gb': free_space_gb
        }
        
        is_valid, error = validate_registration_request(data)
        assert is_valid, f"Request valid ditolak: {error}"

    @given(node_ip=valid_ip, port=valid_port, free_space_gb=valid_free_space)
    @settings(max_examples=100)
    def test_tanpa_node_id_ditolak(self, node_ip, port, free_space_gb):
        """Request tanpa node_id harus ditolak."""
        data = {'node_ip': node_ip, 'port': port, 'free_space_gb': free_space_gb}
        is_valid, error = validate_registration_request(data)
        assert not is_valid
        assert 'node_id' in error.lower()

    @given(node_id=valid_node_id, port=valid_port, free_space_gb=valid_free_space)
    @settings(max_examples=100)
    def test_tanpa_node_ip_ditolak(self, node_id, port, free_space_gb):
        """Request tanpa node_ip harus ditolak."""
        data = {'node_id': node_id, 'port': port, 'free_space_gb': free_space_gb}
        is_valid, error = validate_registration_request(data)
        assert not is_valid
        assert 'node_ip' in error.lower()

    @given(node_id=valid_node_id, node_ip=valid_ip, free_space_gb=valid_free_space)
    @settings(max_examples=100)
    def test_tanpa_port_ditolak(self, node_id, node_ip, free_space_gb):
        """Request tanpa port harus ditolak."""
        data = {'node_id': node_id, 'node_ip': node_ip, 'free_space_gb': free_space_gb}
        is_valid, error = validate_registration_request(data)
        assert not is_valid
        assert 'port' in error.lower()

    @given(node_id=valid_node_id, node_ip=valid_ip, port=valid_port)
    @settings(max_examples=100)
    def test_tanpa_free_space_ditolak(self, node_id, node_ip, port):
        """Request tanpa free_space_gb harus ditolak."""
        data = {'node_id': node_id, 'node_ip': node_ip, 'port': port}
        is_valid, error = validate_registration_request(data)
        assert not is_valid
        assert 'free_space_gb' in error.lower()


    @given(
        node_id=st.text(max_size=50).filter(lambda x: not x.strip()),
        node_ip=valid_ip,
        port=valid_port,
        free_space_gb=valid_free_space
    )
    @settings(max_examples=100)
    def test_node_id_kosong_ditolak(self, node_id, node_ip, port, free_space_gb):
        """node_id kosong/whitespace harus ditolak."""
        data = {
            'node_id': node_id,
            'node_ip': node_ip,
            'port': port,
            'free_space_gb': free_space_gb
        }
        is_valid, _ = validate_registration_request(data)
        assert not is_valid

    @given(
        node_id=valid_node_id,
        node_ip=st.text(min_size=1, max_size=20).filter(
            lambda x: not x.replace('.', '').isdigit() or x.count('.') != 3
        ),
        port=valid_port,
        free_space_gb=valid_free_space
    )
    @settings(max_examples=100)
    def test_ip_format_invalid_ditolak(self, node_id, node_ip, port, free_space_gb):
        """IP dengan format invalid harus ditolak."""
        data = {
            'node_id': node_id,
            'node_ip': node_ip,
            'port': port,
            'free_space_gb': free_space_gb
        }
        is_valid, _ = validate_registration_request(data)
        assert not is_valid

    @given(
        node_id=valid_node_id,
        node_ip=valid_ip,
        port=st.integers(max_value=0),
        free_space_gb=valid_free_space
    )
    @settings(max_examples=100)
    def test_port_non_positif_ditolak(self, node_id, node_ip, port, free_space_gb):
        """Port non-positif harus ditolak."""
        data = {
            'node_id': node_id,
            'node_ip': node_ip,
            'port': port,
            'free_space_gb': free_space_gb
        }
        is_valid, _ = validate_registration_request(data)
        assert not is_valid

    @given(
        node_id=valid_node_id,
        node_ip=valid_ip,
        port=valid_port,
        free_space_gb=st.floats(max_value=-0.001, allow_nan=False, allow_infinity=False)
    )
    @settings(max_examples=100)
    def test_free_space_negatif_ditolak(self, node_id, node_ip, port, free_space_gb):
        """free_space_gb negatif harus ditolak."""
        data = {
            'node_id': node_id,
            'node_ip': node_ip,
            'port': port,
            'free_space_gb': free_space_gb
        }
        is_valid, _ = validate_registration_request(data)
        assert not is_valid
