"""
Master Node Flask API HybriDFS.
"""
from datetime import datetime
from typing import Optional

from flask import Flask, jsonify, render_template, request

from config import get_config
from master.benchmark import BenchmarkLogger
from master.database import Database
from master.models import FileMetadata, validate_registration_request
from master.registry import NodeRegistry
from master.router import SmartRouter
from master.scheduler import HealthCheckScheduler
from master.token_manager import TokenManager


def create_app(config_name: str = None, db: Database = None) -> Flask:
    """Factory function untuk buat Flask app."""
    app = Flask(__name__)
    config = get_config(config_name)
    app.config.from_object(config)
    
    if db is None:
        db = Database(config.DATABASE_PATH)
        db.initialize()
    
    registry = NodeRegistry(db, config.HEARTBEAT_TIMEOUT_SEC)
    token_manager = TokenManager(db, config.TOKEN_EXPIRY_SEC)
    router = SmartRouter(registry, token_manager)
    benchmark_logger = BenchmarkLogger(config.BENCHMARK_LOG_PATH)
    
    app.db = db
    app.registry = registry
    app.token_manager = token_manager
    app.router = router
    app.benchmark_logger = benchmark_logger
    
    # Health check scheduler (tidak auto-start di testing)
    app.health_scheduler = None
    if not config.TESTING:
        app.health_scheduler = HealthCheckScheduler(
            registry=registry,
            interval=config.HEARTBEAT_INTERVAL_SEC
        )
        app.health_scheduler.start()

    @app.route('/api/heartbeat', methods=['POST'])
    def heartbeat():
        """Terima heartbeat dari worker node."""
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'Invalid payload', 'code': 'INVALID_PAYLOAD'}), 400
        
        is_valid, error_msg = validate_registration_request(data)
        if not is_valid:
            return jsonify({'error': error_msg, 'code': 'INVALID_PAYLOAD'}), 400
        
        node_id = data['node_id']
        node_ip = data['node_ip']
        port = data['port']
        free_space_gb = data['free_space_gb']
        
        existing_node = registry.get_node(node_id)
        
        if existing_node:
            registry.update_heartbeat(node_id, free_space_gb)
            return jsonify({'status': 'ok', 'message': 'Heartbeat updated'}), 200
        else:
            registry.register_node(node_id, node_ip, port, free_space_gb)
            return jsonify({'status': 'ok', 'message': 'Node registered'}), 201

    @app.route('/api/request_upload', methods=['POST'])
    def request_upload():
        """Handle request upload, tentukan target berdasarkan ukuran file."""
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'Invalid payload', 'code': 'INVALID_PAYLOAD'}), 400
        
        filename = data.get('filename')
        size_mb = data.get('size_mb')
        
        if not filename or not isinstance(filename, str):
            return jsonify({'error': 'filename is required', 'code': 'INVALID_PAYLOAD'}), 400
        
        if size_mb is None or not isinstance(size_mb, (int, float)) or size_mb <= 0:
            return jsonify({'error': 'size_mb must be positive number', 'code': 'INVALID_PAYLOAD'}), 400
        
        decision = router.decide_target(filename, size_mb)
        
        if decision is None:
            return jsonify({'error': 'No worker nodes available', 'code': 'NO_WORKERS'}), 503
        
        return jsonify(decision.to_dict()), 200

    @app.route('/api/upload_confirm', methods=['POST'])
    def upload_confirm():
        """Konfirmasi upload, simpan metadata dan log benchmark."""
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'Invalid payload', 'code': 'INVALID_PAYLOAD'}), 400
        
        token = data.get('token')
        filename = data.get('filename')
        size_mb = data.get('size_mb')
        stored_on_node = data.get('stored_on_node')
        upload_time_sec = data.get('upload_time_sec', 0)
        
        if not all([token, filename, size_mb, stored_on_node]):
            return jsonify({'error': 'Missing required fields', 'code': 'INVALID_PAYLOAD'}), 400
        
        upload_token = token_manager.validate_token(token)
        if not upload_token:
            return jsonify({'error': 'Invalid or expired token', 'code': 'INVALID_TOKEN'}), 401
        
        token_manager.invalidate_token(token)
        
        now = datetime.now()
        with db.connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO files (filename, size_mb, stored_on_node, upload_timestamp)
                VALUES (?, ?, ?, ?)
            ''', (filename, size_mb, stored_on_node, now))
            file_id = cursor.lastrowid
        
        if upload_time_sec > 0:
            benchmark_logger.log_upload(size_mb, upload_time_sec, stored_on_node)
        
        return jsonify({'status': 'ok', 'file_id': file_id, 'message': 'Upload confirmed'}), 201

    @app.route('/api/files', methods=['GET'])
    def list_files():
        """List semua file yang tersimpan."""
        rows = db.fetch_all("SELECT * FROM files ORDER BY upload_timestamp DESC")
        
        files = []
        for row in rows:
            upload_ts = _parse_datetime(row['upload_timestamp'])
            file_meta = FileMetadata(
                file_id=row['file_id'],
                filename=row['filename'],
                size_mb=row['size_mb'],
                stored_on_node=row['stored_on_node'],
                upload_timestamp=upload_ts
            )
            files.append(file_meta.to_dict())
        
        return jsonify({'files': files}), 200
    
    @app.route('/api/files/<int:file_id>', methods=['GET'])
    def get_file(file_id: int):
        """Ambil detail file berdasarkan ID."""
        row = db.fetch_one("SELECT * FROM files WHERE file_id = ?", (file_id,))
        
        if not row:
            return jsonify({'error': 'File not found', 'code': 'FILE_NOT_FOUND'}), 404
        
        upload_ts = _parse_datetime(row['upload_timestamp'])
        file_meta = FileMetadata(
            file_id=row['file_id'],
            filename=row['filename'],
            size_mb=row['size_mb'],
            stored_on_node=row['stored_on_node'],
            upload_timestamp=upload_ts
        )
        
        result = file_meta.to_dict()
        
        node = registry.get_node(row['stored_on_node'])
        if node:
            result['node_info'] = {
                'ip_address': node.ip_address,
                'port': node.port,
                'status': node.status
            }
        
        return jsonify(result), 200

    @app.route('/api/nodes', methods=['GET'])
    def list_nodes():
        """List semua worker nodes."""
        nodes = registry.get_all_nodes()
        
        result = []
        for node in nodes:
            result.append({
                'node_id': node.node_id,
                'ip_address': node.ip_address,
                'port': node.port,
                'free_space_gb': node.free_space_gb,
                'status': node.status,
                'last_heartbeat': node.last_heartbeat.isoformat() if node.last_heartbeat else None
            })
        
        return jsonify({'nodes': result}), 200

    @app.route('/dashboard', methods=['GET'])
    def dashboard():
        """Web dashboard untuk monitoring nodes dan files."""
        # Ambil semua nodes
        nodes = registry.get_all_nodes()
        nodes_data = []
        for node in nodes:
            nodes_data.append({
                'node_id': node.node_id,
                'ip_address': node.ip_address,
                'port': node.port,
                'free_space_gb': node.free_space_gb,
                'status': node.status,
                'last_heartbeat': node.last_heartbeat.strftime('%Y-%m-%d %H:%M:%S') if node.last_heartbeat else None
            })
        
        # Ambil semua files
        rows = db.fetch_all("SELECT * FROM files ORDER BY upload_timestamp DESC")
        files_data = []
        for row in rows:
            upload_ts = _parse_datetime(row['upload_timestamp'])
            files_data.append({
                'file_id': row['file_id'],
                'filename': row['filename'],
                'size_mb': row['size_mb'],
                'stored_on_node': row['stored_on_node'],
                'upload_timestamp': upload_ts.strftime('%Y-%m-%d %H:%M:%S') if upload_ts else '-'
            })
        
        return render_template('dashboard.html', nodes=nodes_data, files=files_data)

    @app.route('/api/validate_token', methods=['POST'])
    def validate_token():
        """Validasi upload token dari Worker Node."""
        data = request.get_json()
        
        if not data or 'token' not in data:
            return jsonify({'error': 'Token required', 'code': 'INVALID_PAYLOAD'}), 400
        
        token = data['token']
        upload_token = token_manager.validate_token(token)
        
        if not upload_token:
            return jsonify({'error': 'Invalid or expired token', 'code': 'INVALID_TOKEN'}), 401
        
        return jsonify({
            'valid': True,
            'filename': upload_token.filename,
            'target_node': upload_token.target_node
        }), 200
    
    def _parse_datetime(value) -> Optional[datetime]:
        """Parse datetime dari SQLite."""
        if value is None:
            return None
        if isinstance(value, datetime):
            return value
        try:
            return datetime.fromisoformat(str(value))
        except (ValueError, TypeError):
            try:
                return datetime.strptime(str(value), '%Y-%m-%d %H:%M:%S.%f')
            except ValueError:
                return datetime.strptime(str(value), '%Y-%m-%d %H:%M:%S')
    
    return app


if __name__ == '__main__':
    app = create_app('development')
    app.run(host='0.0.0.0', port=5000, debug=True)
