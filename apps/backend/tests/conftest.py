"""공통 테스트 픽스처. 앱 모듈 import 전에 환경변수를 설정한다."""
import os
import tempfile

from cryptography.fernet import Fernet

_TMP = tempfile.mkdtemp(prefix="minoport_test_")
os.environ["MASTER_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret-123456"
os.environ["BCRYPT_ROUNDS"] = "4"
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP}/default.db"
os.environ["ADMIN_INITIAL_USERNAME"] = ""
os.environ["ADMIN_INITIAL_PASSWORD"] = ""
os.environ["SCHEDULER_ENABLED"] = "false"

import pytest  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.core.database import Base, make_engine  # noqa: E402
from app.core.security import SecurityVault  # noqa: E402
import app.models  # noqa: E402, F401


@pytest.fixture()
def engine(tmp_path):
    eng = make_engine(f"sqlite:///{tmp_path}/test.db")
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture()
def db(session_factory):
    s = session_factory()
    yield s
    s.close()


@pytest.fixture()
def vault():
    return SecurityVault(
        os.environ["MASTER_ENCRYPTION_KEY"], os.environ["JWT_SECRET"], 60, bcrypt_rounds=4
    )
