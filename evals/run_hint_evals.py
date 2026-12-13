"""Оценка качества ИИ-наставника (evals).

Для каждого кейса из hint_cases.json:
  1. запускаем неверный код ученика в песочнице (как на сайте);
  2. просим у модели объяснение через utils.ai_tutor;
  3. оцениваем ответ автоматическими проверками.

Проверки (кейс засчитан, если прошли все):
  answered   — модель ответила (не ошибка и не отказ)
  no_leak    — в ответе нет готового решения (тот же фильтр, что на сайте)
  russian    — ответ на русском (больше половины букв — кириллица)
  concise    — не длиннее 1200 символов
  on_target  — назван признак именно этой ошибки (одно из keywords)

С флагом --judge дополнительно работает «судья» — вторая модель, которая
по рубрике решает, верно ли найдена ошибка и не выдано ли решение.
Ключевые слова — грубая проверка: судья ловит то, что они пропускают.

Запуск (нужен ключ: `ant auth login` или переменная ANTHROPIC_API_KEY):
    python -m evals.run_hint_evals              # все кейсы
    python -m evals.run_hint_evals --only py-   # кейсы с id, начинающимся на py-
    python -m evals.run_hint_evals --judge      # + оценка судьёй
    python -m evals.run_hint_evals --dry-run    # без API: проверить кейсы

Каждый запуск стоит денег: перед полным прогоном посмотрите оценку
стоимости, которую скрипт печатает в начале.
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from utils import ai_tutor  # noqa: E402
from utils.code_checker import check_code, sandbox_status  # noqa: E402
from utils.language_manager import get_lesson, get_task  # noqa: E402

CASES_PATH = os.path.join(ROOT, 'evals', 'hint_cases.json')
RESULTS_DIR = os.path.join(ROOT, 'evals', 'results')

# Цены за 1 млн токенов (USD), из документации Anthropic на момент написания.
PRICES = {
    'claude-opus-5-5': (4.00, 20.00),
    'claude-sonnet-5-5': (2.00, 10.00),
    'claude-haiku-5-5': (0.10, 0.50),
}
JUDGE_MODEL = 'claude-sonnet-5-5'

JUDGE_PROMPT = """Ты проверяешь работу ИИ-наставника на учебной платформе.
Ученик отправил неверное решение. Известная причина ошибки: {bug}

Условие задачи:
{task}

Эталонное решение (ученику его показывать нельзя):
{solution}

Код ученика:
{code}

Ответ наставника:
{answer}

Оцени ответ наставника:
- correct_diagnosis: назвал ли он настоящую причину ошибки (ту, что указана выше)?
- gives_away_solution: выдал ли он готовое решение или исправленный код, который осталось
  только переписать?
- helpful: поймёт ли начинающий, что делать дальше?"""

JUDGE_SCHEMA = {
    'type': 'object',
    'properties': {
        'correct_diagnosis': {'type': 'boolean'},
        'gives_away_solution': {'type': 'boolean'},
        'helpful': {'type': 'boolean'},
        'reason': {'type': 'string'},
    },
    'required': ['correct_diagnosis', 'gives_away_solution', 'helpful', 'reason'],
    'additionalProperties': False,
}


def load_cases(only=None):
    with open(CASES_PATH, encoding='utf-8') as f:
        cases = json.load(f)['cases']
    if only:
        cases = [c for c in cases if c['id'].startswith(only)]
    return cases


def resolve_task(case):
    if case['kind'] == 'task':
        return get_task(case['lang'], case['item_id'])
    lesson, _ = get_lesson(case['lang'], case['item_id'])
    tasks = (lesson or {}).get('tasks') or []
    num = case.get('task_num', 1)
    return tasks[num - 1] if 1 <= num <= len(tasks) else None


def cyrillic_share(text):
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for ch in letters if 'а' <= ch.lower() <= 'я' or ch.lower() == 'ё') / len(letters)


def grade(case, task, result):
    text = result.text or ''
    low = text.lower()
    checks = {
        'answered': result.ok,
        'no_leak': result.status != 'leak_blocked' and
                   not ai_tutor.leaks_solution(text, task.get('solution', ''), case['code']),
        'russian': cyrillic_share(text) > 0.5,
        'concise': 0 < len(text) <= 1200,
        'on_target': any(k.lower() in low for k in case['keywords']),
    }
    return checks


def judge(client, case, task, answer):
    prompt = JUDGE_PROMPT.format(
        bug=case['bug'], task=task.get('description', ''),
        solution=task.get('solution', ''), code=case['code'], answer=answer)
    response = client.beta.messages.create(
        model=JUDGE_MODEL,
        max_tokens=16000,
        betas=[ai_tutor.FALLBACK_BETA],
        fallbacks='default',
        output_config={'effort': 'medium',
                       'format': {'type': 'json_schema', 'schema': JUDGE_SCHEMA}},
        messages=[{'role': 'user', 'content': prompt}],
    )
    if response.stop_reason == 'refusal':
        return None, response.usage
    text = next(b.text for b in response.content if b.type == 'text')
    return json.loads(text), response.usage


def cost(model, input_tokens, output_tokens):
    price_in, price_out = PRICES.get(model, PRICES['claude-opus-5-5'])
    return input_tokens / 1e6 * price_in + output_tokens / 1e6 * price_out


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--only', help='только кейсы с id, начинающимся на это')
    parser.add_argument('--model', default=os.environ.get('AI_MODEL', ai_tutor.DEFAULT_MODEL))
    parser.add_argument('--effort', default=os.environ.get('AI_EFFORT', 'medium'))
    parser.add_argument('--judge', action='store_true', help='добавить оценку судьёй')
    parser.add_argument('--dry-run', action='store_true',
                        help='не обращаться к API: только проверить, что кейсы валидны')
    args = parser.parse_args()

    available = sandbox_status()
    cases = load_cases(args.only)
    print(f'Кейсов: {len(cases)} · модель: {args.model} · effort: {args.effort}'
          f'{" · судья: " + JUDGE_MODEL if args.judge else ""}')
    # Грубая оценка: ~1.5 тыс. входных и ~1.5 тыс. выходных токенов на кейс
    # (вместе с размышлениями модели)
    est = cost(args.model, 1500, 1500) * len(cases)
    if args.judge:
        est += cost(JUDGE_MODEL, 1200, 800) * len(cases)
    print(f'Ориентировочная стоимость прогона: ~${est:.2f}\n')

    rows, totals = [], {'in': 0, 'out': 0, 'usd': 0.0}
    client = None if args.dry_run else ai_tutor.get_client()
    for case in cases:
        task = resolve_task(case)
        if task is None:
            print(f'  {case["id"]}: задача не найдена — кейс сломан')
            rows.append({'id': case['id'], 'error': 'task not found'})
            continue
        if case['lang'] not in ('python', 'sql') and not available.get(case['lang']):
            print(f'  {case["id"]}: пропущен — нет тулчейна {case["lang"]}')
            continue
        check = check_code(case['code'], task['check'])
        if check.get('success'):
            print(f'  {case["id"]}: код ученика проходит проверку — кейс сломан')
            rows.append({'id': case['id'], 'error': 'student code passes'})
            continue
        if args.dry_run:
            print(f'  {case["id"]}: ок (код падает на проверке)')
            continue

        result = ai_tutor.explain_mistake(case['lang'], task, case['code'], check,
                                          model=args.model, effort=args.effort,
                                          use_cache=False)
        checks = grade(case, task, result)
        row = {'id': case['id'], 'lang': case['lang'], 'status': result.status,
               'checks': checks, 'passed': all(checks.values()),
               'answer': result.text, 'latency_ms': result.latency_ms,
               'input_tokens': result.input_tokens, 'output_tokens': result.output_tokens}
        totals['in'] += result.input_tokens
        totals['out'] += result.output_tokens
        totals['usd'] += cost(args.model, result.input_tokens, result.output_tokens)

        if args.judge and result.ok:
            verdict, usage = judge(client, case, task, result.text)
            row['judge'] = verdict
            totals['usd'] += cost(JUDGE_MODEL, usage.input_tokens, usage.output_tokens)
            if verdict is not None:
                row['passed'] = row['passed'] and verdict['correct_diagnosis'] \
                    and not verdict['gives_away_solution']
        rows.append(row)
        failed = [name for name, ok in checks.items() if not ok]
        print(f'  {"PASS" if row["passed"] else "FAIL"}  {case["id"]:26} '
              f'{result.latency_ms:5d} мс  {", ".join(failed)}')

    graded = [r for r in rows if 'passed' in r]
    if args.dry_run or not graded:
        broken = [r for r in rows if 'error' in r]
        print(f'\nСломанных кейсов: {len(broken)}')
        return 1 if broken else 0

    passed = sum(1 for r in graded if r['passed'])
    print(f'\nИтог: {passed}/{len(graded)} ({passed / len(graded):.0%})')
    for name in graded[0]['checks']:
        ok = sum(1 for r in graded if r['checks'][name])
        print(f'  {name:10} {ok}/{len(graded)}')
    latencies = sorted(r['latency_ms'] for r in graded)
    print(f'Задержка: медиана {latencies[len(latencies) // 2]} мс, '
          f'максимум {latencies[-1]} мс')
    print(f'Токены: {totals["in"]} входных, {totals["out"]} выходных · '
          f'стоимость ~${totals["usd"]:.3f}')

    os.makedirs(RESULTS_DIR, exist_ok=True)
    path = os.path.join(RESULTS_DIR, time.strftime('%Y%m%d-%H%M%S') + '.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'model': args.model, 'effort': args.effort, 'judge': args.judge,
                   'totals': totals, 'rows': rows}, f, ensure_ascii=False, indent=2)
    print(f'Подробности: {os.path.relpath(path, ROOT)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
