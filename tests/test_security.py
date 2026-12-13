import re


def test_csrf_blocks_post_without_token(app):
    app.config.update(CSRF_ENABLED=True, CSRF_STRICT_TESTING=True)
    try:
        c = app.test_client()
        r = c.post('/login', data={'username': 'x', 'password': 'y'})
        assert r.status_code in (400, 403)
        page = c.get('/login').get_data(as_text=True)
        token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
        r = c.post('/login', data={'username': 'x', 'password': 'y',
                                   'csrf_token': token})
        assert r.status_code == 200  # токен принят, логин неверный
    finally:
        app.config.update(CSRF_ENABLED=False, CSRF_STRICT_TESTING=False)


def test_rate_limit_login(app):
    app.config['RATE_LIMIT_ENABLED'] = True
    try:
        c = app.test_client()
        codes = [c.post('/login', data={'username': 'nobody_x', 'password': 'bad'}).status_code
                 for _ in range(30)]
        assert 429 in codes
    finally:
        app.config['RATE_LIMIT_ENABLED'] = False


def test_security_headers(client):
    h = client.get('/').headers
    assert h.get('X-Content-Type-Options') == 'nosniff'
    assert 'X-Frame-Options' in h or 'frame-ancestors' in h.get('Content-Security-Policy', '')


def test_huge_request_rejected(client):
    r = client.post('/login', data={'username': 'a' * (600 * 1024), 'password': 'x'})
    assert r.status_code == 413


def test_sql_injection_login(client):
    r = client.post('/login', data={'username': "' OR 1=1 --", 'password': "' OR 1=1 --"})
    assert r.status_code == 200
    assert client.get('/dashboard').status_code == 302
