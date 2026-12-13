import pytest

from utils.language_manager import LANGUAGES, load_language, load_tasks

LANGS = list(LANGUAGES)


@pytest.mark.parametrize('url', ['/', '/login', '/register', '/leaderboard',
                                 '/cheat_sheet'])
def test_public_pages(client, url):
    assert client.get(url).status_code == 200


@pytest.mark.parametrize('url', ['/dashboard', '/profile', '/sandbox'])
def test_private_pages_redirect_to_login(client, url):
    r = client.get(url)
    assert r.status_code == 302 and '/login' in r.headers['Location']


def test_unknown_page_is_404(client):
    assert client.get('/no-such-page').status_code == 404


@pytest.mark.parametrize('lang', LANGS)
def test_language_pages(user_client, lang):
    data = load_language(lang)
    for url in (f'/language/{lang}', f'/lessons/{lang}', f'/test/{lang}',
                f'/cheat_sheet/{lang}', f'/language/{lang}/tasks',
                f'/sandbox/{lang}'):
        r = user_client.get(url)
        assert r.status_code == 200, url
    for module in data['modules']:
        for lesson in module.get('lessons', []):
            url = f'/lesson/{lang}/{lesson["id"]}'
            assert user_client.get(url).status_code == 200, url
        if (module.get('test') or {}).get('questions'):
            url = f'/module_test/{lang}/{module["id"]}'
            assert user_client.get(url).status_code == 200, url
    for task in load_tasks(lang):
        url = f'/language/{lang}/tasks/{task["id"]}'
        assert user_client.get(url).status_code == 200, url


def test_dashboard_profile(user_client):
    for url in ('/dashboard', '/profile', '/leaderboard'):
        assert user_client.get(url).status_code == 200


def test_bad_language_and_ids(user_client):
    assert user_client.get('/language/nope').status_code in (302, 404)
    assert user_client.get('/lesson/python/999999').status_code in (302, 404)
    assert user_client.get('/language/python/tasks/999999').status_code in (302, 404)
    assert user_client.get('/language/..%2f..%2fconfig/tasks').status_code in (302, 404)
