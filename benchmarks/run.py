"""Пять одинаковых по размеру HTTP-ответов, три прогона ApacheBench, без gzip/keepalive."""
import argparse
import json
from pathlib import Path
import platform
import re
import statistics
import subprocess
from datetime import datetime, timezone
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--nginx', default='http://127.0.0.1:8001')
    parser.add_argument('--gunicorn', default='http://127.0.0.1:8081')
    parser.add_argument('-n', type=int, default=5000)
    parser.add_argument('-c', type=int, default=20)
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--output', type=Path, default=Path(__file__).parent / 'results')
    args = parser.parse_args()
    if min(args.n, args.c, args.repeats) < 1 or args.c > args.n:
        parser.error('Нужны положительные n, c, repeats и c <= n')
    args.output.mkdir(parents=True, exist_ok=True)
    cases = {
        'nginx_static': args.nginx.rstrip('/') + '/sample.html',
        'gunicorn_static': args.gunicorn.rstrip('/') + '/sample.html',
        'gunicorn_dynamic': args.gunicorn.rstrip('/') + '/dynamic/',
        'nginx_proxy': args.nginx.rstrip('/') + '/benchmark/dynamic/',
        'nginx_cache': args.nginx.rstrip('/') + '/benchmark/cached/',
    }
    def fetch(url):
        with urlopen(Request(url, headers={'Accept-Encoding':'identity'}), timeout=10) as response:
            return response.read(), dict(response.headers)
    checks = {}
    for name, url in cases.items():
        body, headers = fetch(url)
        if len(body) != 8192:
            raise RuntimeError(f'{name}: ожидалось 8192 байта, получено {len(body)}')
        checks[name] = {'bytes':len(body), 'headers':headers}
    _, headers = fetch(cases['nginx_cache'])
    if headers.get('X-Cache') != 'HIT':
        raise RuntimeError('Кеш не прогрет: ожидался X-Cache: HIT')
    runs = {name: [] for name in cases}
    # Чередование порядка уменьшает влияние прогрева и изменения нагрузки машины.
    for repeat in range(args.repeats):
        order = list(cases)
        if repeat % 2:
            order.reverse()
        for name in order:
            command = ['ab','-n',str(args.n),'-c',str(args.c),'-H','Accept-Encoding: identity',cases[name]]
            result = subprocess.run(command, capture_output=True, text=True, check=True)
            (args.output / f'{name}-{repeat+1}.txt').write_text(
                '$ ' + ' '.join(command) + '\n\n' + result.stdout + '\n' + result.stderr)
            def number(pattern):
                match = re.search(pattern, result.stdout)
                if not match:
                    raise RuntimeError(f'Не найден показатель {pattern}')
                return float(match.group(1))
            if number(r'Failed requests:\s+(\d+)') or re.search(r'Non-2xx responses:\s+[1-9]', result.stdout):
                raise RuntimeError(f'{name}: неуспешные запросы')
            if number(r'Complete requests:\s+(\d+)') != args.n:
                raise RuntimeError(f'{name}: выполнены не все запросы')
            if number(r'Document Length:\s+(\d+)') != 8192:
                raise RuntimeError(f'{name}: различается размер документа')
            entry = {'rps':number(r'Requests per second:\s+([\d.]+)'),
                     'mean_ms':number(r'Time per request:\s+([\d.]+)\s+\[ms\] \(mean\)')}
            runs[name].append(entry)
            print(f'{name} #{repeat+1}: {entry["rps"]} req/s', flush=True)
    medians = {name:statistics.median(run['rps'] for run in data) for name,data in runs.items()}
    report = {'utc':datetime.now(timezone.utc).isoformat(), 'platform':platform.platform(),
              'requests_per_run':args.n,'concurrency':args.c,'repeats':args.repeats,
              'document_bytes':8192, 'compression':False,'keepalive':False,
              'checks':checks,'runs':runs,'median_rps':medians,
              'static_vs_wsgi':medians['nginx_static']/medians['gunicorn_dynamic'],
              'static_nginx_vs_gunicorn':medians['nginx_static']/medians['gunicorn_static'],
              'cache_speedup':medians['nginx_cache']/medians['nginx_proxy']}
    (args.output/'summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    rows = '\n'.join(f'| {name} | {value:.2f} |' for name,value in medians.items())
    (args.output/'README.md').write_text(
        f'# Замеры ЛР6\n\nДата UTC: {report["utc"]}.\n\n'
        f'ApacheBench: {args.n} запросов, параллельность {args.c}, {args.repeats} прогона каждого сценария. '
        'Ответы по 8192 байта, gzip и keepalive у клиента выключены. Все ответы 2xx, Failed requests = 0. '
        'Таблица показывает медиану req/s.\n\n| Сценарий | Запросов/с |\n|---|---:|\n'+rows+
        f'\n\nСтатика nginx относительно динамического WSGI: **{report["static_vs_wsgi"]:.2f}×**. '
        f'Статика nginx относительно статики Gunicorn: **{report["static_nginx_vs_gunicorn"]:.2f}×**. '
        f'Ускорение proxy_cache относительно прокси без кеша: **{report["cache_speedup"]:.2f}×**.\n\n'
        'Динамический документ генерируется отдельным WSGI-приложением без Django и БД; '
        'статический Gunicorn читает sample.html с диска на каждый запрос. Оба Gunicorn используют по 2 sync-worker. '
        'Перед замерами выполнен прогрев, порядок сценариев чередуется. '
        'Нагрузка создавалась на той же машине, nginx работал в Docker с host network, Gunicorn — локально. '
        'Это сравнение данного стенда, а не универсальная оценка скорости Django; '
        'соседние сервисы и TCP-соединения влияют на результат. Искусственных sleep в обработчиках нет. '
        'Полный вывод ab каждого прогона находится в соседних txt-файлах, параметры и заголовки — в summary.json.\n')


if __name__ == '__main__':
    main()
