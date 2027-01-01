from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from contextlib import contextmanager
import redis
from app.config import get_settings
from app.metrics import DB_ACTIVE_CONNECTIONS

settings = get_settings()

# PostgreSQL Database
engine = create_engine(
    settings.database_url,
    pool_size=settings.database_pool_size,
    max_overflow=settings.database_max_overflow,
    pool_pre_ping=True,  # Verify connections before using
    pool_timeout=10,  # waiting for a free pool slot errors after 10s instead of 30s
    # libpq socket timeouts: a dead peer (PgBouncer/RDS gone, NLB/SG dropping
    # packets) raises OperationalError instead of blocking a worker thread forever.
    connect_args={
        "connect_timeout": 5,         # seconds to establish TCP + auth
        "keepalives": 1,
        "keepalives_idle": 30,        # start probing after 30s idle
        "keepalives_interval": 10,
        "keepalives_count": 3,        # idle dead conn detected in ~60s
        "tcp_user_timeout": 30000,    # ms; unacked writes (mid-query dead conn) error after 30s
    },
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# Redis Cache
_redis_kwargs = dict(
    host=settings.redis_host,
    port=settings.redis_port,
    db=settings.redis_db,
    password=settings.redis_password if settings.redis_password else None,
    decode_responses=True,
    socket_connect_timeout=5,
    socket_timeout=5,
)

if settings.redis_ssl:
    _redis_kwargs["ssl"] = True
    _redis_kwargs["ssl_cert_reqs"] = "required"

redis_client = redis.Redis(**_redis_kwargs)


def get_db():
    """Dependency for database session."""
    db = SessionLocal()
    DB_ACTIVE_CONNECTIONS.set(engine.pool.checkedout())
    try:
        yield db
    finally:
        db.close()
        DB_ACTIVE_CONNECTIONS.set(engine.pool.checkedout())


def get_redis():
    """Dependency for Redis client."""
    return redis_client


@contextmanager
def get_db_context():
    """Context manager for database session."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()