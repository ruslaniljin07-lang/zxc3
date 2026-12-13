"""Эталонные решения уроков и банка задач должны проходить свои проверки.

По умолчанию берётся по 2 задачи каждого вида на язык (быстро).
Все решения: pytest -m slow
"""
import pytest

from utils.code_checker import check_code, sandbox_status
from utils.language_manager import LANGUAGES, load_language, load_tasks

AVAIL = sandbox_status()


def _lesson_tasks(lang):
    out = []
    for m in load_language(lang)['modules']:
        for lesson in m.get('lessons', []):
            for n, t in enumerate(lesson.get('tasks') or [], 1):
                out.append((f'{lang}-lesson{lesson["id"]}-{n}', t))
    return out


def _cases(limit):
    cases = []
    for lang in LANGUAGES:
        items = _lesson_tasks(lang) + [(f'{lang}-bank{t["id"]}', t) for t in load_tasks(lang)]
        if limit:
            items = _lesson_tasks(lang)[:limit] + [
                (f'{lang}-bank{t["id"]}', t) for t in load_tasks(lang)[:limit]]
        cases += [(lang, name, t) for name, t in items]
    return cases


def _run(lang, name, task):
    if lang != 'python' and lang != 'sql' and not AVAIL.get(lang):
        pytest.skip(f'нет тулчейна для {lang}')
    res = check_code(task['solution'], task['check'])
    assert res.get('success'), f'{name}: {(res.get("stderr") or "")[:300]}'


@pytest.mark.parametrize('lang,name,task', _cases(2), ids=lambda v: v if isinstance(v, str) else '')
def test_reference_solutions_sample(lang, name, task):
    _run(lang, name, task)


@pytest.mark.slow
@pytest.mark.parametrize('lang,name,task', _cases(0), ids=lambda v: v if isinstance(v, str) else '')
def test_reference_solutions_all(lang, name, task):
    _run(lang, name, task)
