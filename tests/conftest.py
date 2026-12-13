import os
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# отдельная БД на прогон тестов — боевую базу не трогаем
_tmp = tempfile.mkdtemp(prefix='codigo_test_')
os.environ['DATABASE_URL'] = 'sqlite:///' + os.path.join(_tmp, 'test.db')
os.environ['SECURITY_LOG'] = '0'

from app import app as flask_app, db  # noqa: E402


def pytest_configure(config):
    config.addinivalue_line('markers', 'slow: долгие проверки (все эталонные решения)')


@pytest.fixture(scope='session')
def app():
    flask_app.config.update(TESTING=True, CSRF_ENABLED=False,
                            RATE_LIMIT_ENABLED=False)
    with flask_app.app_context():
        db.create_all()
    return flask_app


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def user_client(app):
    """Клиент с зарегистрированным и вошедшим пользователем."""
    import uuid
    name = 'u' + uuid.uuid4().hex[:10]
    c = app.test_client()
    c.post('/register', data={'username': name, 'email': name + '@example.com',
                              'password': 'CodigoTest9', 'confirm': 'CodigoTest9'})
    r = c.post('/login', data={'username': name, 'password': 'CodigoTest9'})
    assert r.status_code == 302, 'вход в фикстуре не удался'
    return c
