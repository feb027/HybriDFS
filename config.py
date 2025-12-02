"""
HybriDFS Configuration Module

Central configuration for Master and Worker nodes.
"""
import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Base configuration."""
    DEBUG = False
    TESTING = False
    
    # Database
    DATABASE_PATH = os.getenv('DATABASE_PATH', 'hybridfs.db')
    
    # Smart Routing threshold (MB)
    LARGE_FILE_THRESHOLD_MB = 10.0
    
    # Heartbeat settings
    HEARTBEAT_INTERVAL_SEC = 30
    HEARTBEAT_TIMEOUT_SEC = 60
    
    # Token settings
    TOKEN_EXPIRY_SEC = 300  # 5 minutes
    
    # Benchmark log
    BENCHMARK_LOG_PATH = os.getenv('BENCHMARK_LOG_PATH', 'benchmark_log.csv')


class DevelopmentConfig(Config):
    """Development configuration."""
    DEBUG = True


class TestingConfig(Config):
    """Testing configuration."""
    TESTING = True
    DATABASE_PATH = ':memory:'
    BENCHMARK_LOG_PATH = 'test_benchmark_log.csv'


class ProductionConfig(Config):
    """Production configuration."""
    pass


# Configuration mapping
config_by_name = {
    'development': DevelopmentConfig,
    'testing': TestingConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}


def get_config(env_name: str = None) -> Config:
    """Get configuration by environment name."""
    if env_name is None:
        env_name = os.getenv('FLASK_ENV', 'default')
    return config_by_name.get(env_name, DevelopmentConfig)
