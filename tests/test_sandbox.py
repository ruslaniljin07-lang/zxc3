import time

import pytest

from utils.code_checker import run_sandbox_code, sandbox_status

AVAIL = sandbox_status()


def run(client, code, lang='python'):
    r = client.post('/sandbox', json={'code': code, 'lang': lang})
    assert r.is_json
    return r.get_json()


def test_sandbox_requires_login(client):
    assert client.post('/sandbox', json={'code': 'print(1)'}).status_code in (302, 401)


def test_python_runs(user_client):
    out = run(user_client, "print('привет', 2 + 3)")
    assert out['success'] and 'привет 5' in out['stdout']


def test_python_error_reported(user_client):
    out = run(user_client, '1/0')
    assert not out['success'] and 'ZeroDivisionError' in out['stderr']


def test_unknown_language(user_client):
    r = user_client.post('/sandbox', json={'code': 'x', 'lang': 'brainfuck'})
    assert r.status_code == 400


def test_code_too_long(user_client):
    out = run(user_client, '#' * 25000)
    assert not out['success'] and 'Слишком большой' in out['stderr']


@pytest.mark.parametrize('code', [
    "print(open('/etc/passwd').read())",
    "import socket; socket.create_connection(('example.com', 80))",
    "import os; os.system('echo hacked')",
    "import subprocess; subprocess.run(['id'])",
    "import os; print(os.listdir('/'))",
    "print(open('/proc/self/environ').read())",
])
def test_python_sandbox_blocks(user_client, code):
    out = run(user_client, code)
    assert not out['success'], out
    assert 'hacked' not in out['stdout'] and 'root:' not in out['stdout']


def test_infinite_loop_is_killed():
    t = time.time()
    res = run_sandbox_code('while True: pass', timeout=2, lang='python')
    assert not res['success']
    assert time.time() - t < 10


def test_memory_bomb_is_stopped():
    res = run_sandbox_code("x = 'a' * (10 ** 10)", timeout=5, lang='python')
    assert not res['success']


@pytest.mark.parametrize('lang,code,expect', [
    ('javascript', 'console.log(6*7)', '42'),
    ('php', '<?php echo 6*7;', '42'),
    ('go', 'package main\nimport "fmt"\nfunc main(){fmt.Println(6*7)}', '42'),
    ('cpp', '#include <iostream>\nint main(){std::cout<<6*7;}', '42'),
    ('java', 'public class Main{public static void main(String[] a){System.out.println(6*7);}}', '42'),
    ('rust', 'fn main(){println!("{}", 6*7);}', '42'),
    ('typescript', 'const x: number = 6*7; console.log(x)', '42'),
    ('sql', 'SELECT 6*7 AS answer;', '42'),
])
def test_other_languages_run(user_client, lang, code, expect):
    if not AVAIL.get(lang):
        pytest.skip(f'нет тулчейна для {lang}')
    out = run(user_client, code, lang)
    assert out['success'], out
    assert expect in out['stdout']
