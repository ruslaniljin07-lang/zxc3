"""Входной тест: разбор ошибок, XP без накрутки, серия дней, миграция."""
import sqlite3
from datetime import date, timedelta

from app import app as flask_app, db, ensure_schema
from models import User
from utils.gamification import touch_daily_streak
from utils.language_manager import get_entrance_test, load_language

QUESTIONS = get_entrance_test('python')


def _answers(correct_count):
    """Форма: первые correct_count ответов верные, остальные — нет."""
    form = {}
    for i, q in enumerate(QUESTIONS, 1):
        right = q['correct']
        form[f'q{i}'] = str(right if i <= correct_count else (right + 1) % len(q['options']))
    return form


def _xp(c):
    with c.session_transaction() as sess:
        uid = int(sess['_user_id'])
    with flask_app.app_context():
        return db.session.get(User, uid).xp


def test_result_page_shows_mistakes(user_client):
    form = _answers(len(QUESTIONS) - 2)
    form.pop('q%d' % len(QUESTIONS))          # последний вопрос без ответа
    r = user_client.post('/test/python', data=form)
    assert r.status_code == 302 and r.headers['Location'].endswith('/test/python/result')

    page = user_client.get('/test/python/result').get_data(as_text=True)
    total = len(QUESTIONS)
    assert f'Результат: {total - 2} из {total}' in page
    assert 'Ошибок: 1' in page and 'Без ответа: 1' in page
    assert f'href="#q{total - 1}"' in page and f'href="#q{total}"' in page
    wrong_q = QUESTIONS[total - 2]
    assert wrong_q['options'][wrong_q['correct']] in page
    assert 'правильный ответ' in page and 'твой ответ' in page
    assert page.count('review-q review-right') == total - 2


def test_result_page_without_test_redirects(user_client):
    r = user_client.get('/test/python/result')
    assert r.status_code == 302 and r.headers['Location'].endswith('/test/python')


def test_result_refresh_does_not_resubmit(user_client):
    user_client.post('/test/python', data=_answers(3))
    xp = _xp(user_client)
    for _ in range(3):
        assert user_client.get('/test/python/result').status_code == 200
    assert _xp(user_client) == xp


def test_entrance_retake_gives_xp_only_for_improvement(user_client):
    start = _xp(user_client)
    user_client.post('/test/python', data=_answers(3))
    after_first = _xp(user_client)
    assert after_first - start >= 3 * 20
    user_client.post('/test/python', data=_answers(3))
    user_client.post('/test/python', data=_answers(2))
    assert _xp(user_client) == after_first           # повтор не даёт XP
    user_client.post('/test/python', data=_answers(5))
    assert _xp(user_client) - after_first >= 2 * 20  # +2 верных ответа


def test_module_retake_no_xp_farming(user_client):
    module = next(m for m in load_language('python')['modules']
                  if (m.get('test') or {}).get('questions'))
    qs = module['test']['questions']
    form = {f'q{i}': str(q['correct']) for i, q in enumerate(qs, 1)}
    url = f'/module_test/python/{module["id"]}'
    user_client.post(url, data=form)
    xp = _xp(user_client)
    for _ in range(3):
        user_client.post(url, data=form)
    assert _xp(user_client) == xp


def test_resubmitting_solved_lesson_gives_no_xp(user_client):
    lesson = load_language('python')['modules'][0]['lessons'][0]
    task = lesson['tasks'][0]
    url = f'/lesson/python/{lesson["id"]}'
    user_client.post(url, data={'code': task['solution'], 'task_num': 1})
    xp = _xp(user_client)
    for _ in range(3):
        r = user_client.post(url, data={'code': task['solution'], 'task_num': 1})
        assert r.get_json()['success']
    assert _xp(user_client) == xp


def test_daily_streak():
    u = User(username='s', email='s@x', password_hash='x', xp=0, level=0,
             streak_count=0)
    u.id = 10 ** 6
    with flask_app.app_context():
        day = date(2026, 1, 1)
        assert touch_daily_streak(u, day) and u.streak_count == 1
        assert not touch_daily_streak(u, day) and u.streak_count == 1
        touch_daily_streak(u, day + timedelta(days=1))
        assert u.streak_count == 2
        touch_daily_streak(u, day + timedelta(days=5))   # пропуск — сначала
        assert u.streak_count == 1
        db.session.rollback()


def test_streak_not_increased_by_tests(user_client):
    with user_client.session_transaction() as sess:
        uid = int(sess['_user_id'])
    for _ in range(3):
        user_client.post('/test/python', data=_answers(2))
    with flask_app.app_context():
        assert db.session.get(User, uid).streak_count == 1


def test_migration_adds_columns(tmp_path):
    path = tmp_path / 'old.db'
    con = sqlite3.connect(path)
    con.executescript('''
        CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, email TEXT,
            password_hash TEXT, xp INT, level INT, streak_count INT, last_login TEXT);
        CREATE TABLE test_results (id INTEGER PRIMARY KEY, user_id INT, score INT,
            level INT, timestamp TEXT);
        CREATE TABLE lesson_progress (id INTEGER PRIMARY KEY, user_id INT);
    ''')
    con.close()
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    old_uri = flask_app.config['SQLALCHEMY_DATABASE_URI']
    engine = create_engine('sqlite:///' + str(path))
    with flask_app.app_context():
        real = db.session
        try:
            db.session = Session(engine)  # ensure_schema работает через db.session
            ensure_schema()
        finally:
            db.session.close()
            db.session = real
    con = sqlite3.connect(path)
    cols = lambda t: {r[1] for r in con.execute(f'PRAGMA table_info({t})')}
    assert {'best_code', 'module_id', 'language'} <= cols('lesson_progress')
    assert {'kind', 'module_id', 'total', 'language'} <= cols('test_results')
    assert {'last_active', 'current_language'} <= cols('users')
    assert flask_app.config['SQLALCHEMY_DATABASE_URI'] == old_uri
