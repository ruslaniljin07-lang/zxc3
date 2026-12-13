def _reg(c, name='alice1', email='alice1@example.com', pw='CodigoTest9', confirm=None):
    return c.post('/register', data={'username': name, 'email': email,
                                     'password': pw, 'confirm': confirm or pw})


def test_register_login_logout(client):
    r = _reg(client, 'bob_tester', 'bob_tester@example.com')
    assert r.status_code == 302
    r = client.post('/login', data={'username': 'bob_tester', 'password': 'CodigoTest9'})
    assert r.status_code == 302
    assert client.get('/dashboard').status_code == 200
    client.get('/logout')
    assert client.get('/dashboard').status_code == 302


def test_wrong_password(client):
    _reg(client, 'carol_t', 'carol_t@example.com')
    r = client.post('/login', data={'username': 'carol_t', 'password': 'WrongPass1'})
    assert r.status_code == 200
    assert client.get('/dashboard').status_code == 302


def test_duplicate_and_weak(client):
    _reg(client, 'dave_t', 'dave_t@example.com')
    r = _reg(client, 'dave_t', 'other@example.com')
    assert r.status_code == 200 and 'уже существует' in r.get_data(as_text=True)
    r = _reg(client, 'eve_t1', 'eve_t1@example.com', pw='123')
    assert r.status_code == 200
    r = _reg(client, 'frank_t', 'frank_t@example.com', confirm='Different9')
    assert r.status_code == 200
    r = client.post('/login', data={'username': 'frank_t', 'password': 'CodigoTest9'})
    assert r.status_code == 200  # такого пользователя не создали


def test_login_open_redirect_not_possible(client):
    _reg(client, 'gina_t', 'gina_t@example.com')
    r = client.post('/login?next=https://evil.example', data={
        'username': 'gina_t', 'password': 'CodigoTest9'})
    assert 'evil.example' not in r.headers.get('Location', '')
