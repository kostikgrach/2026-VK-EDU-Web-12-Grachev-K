"""Стандартный WSGI, без импорта Django. GET/POST и документы для замеров."""
from email.parser import BytesParser
from email.policy import default
from html import escape
from pathlib import Path
from time import time_ns
from urllib.parse import parse_qsl

SAMPLE = Path(__file__).resolve().parent.parent / 'core/static/sample.html'
DOCUMENT_SIZE = 8192
MAX_BODY = 64 * 1024


def respond(start_response, status, body, headers=(), head=False):
    start_response(status, [('Content-Type', 'text/html; charset=utf-8'),
                            ('Content-Length', str(len(body))), *headers])
    return [b'' if head else body]


def parameters_html(title, pairs):
    items = ''.join(f'<li><code>{escape(key)}</code> = {escape(value)}</li>' for key, value in pairs)
    return f'<h2>{title}</h2><ul>{items or "<li>Нет параметров</li>"}</ul>'


def application(environ, start_response):
    method = environ.get('REQUEST_METHOD', 'GET')
    path = environ.get('PATH_INFO', '/')
    if method not in {'GET', 'HEAD', 'POST'}:
        return respond(start_response, '405 Method Not Allowed', b'Method not allowed', [('Allow', 'GET, HEAD, POST')])
    if path == '/sample.html' and method in {'GET', 'HEAD'}:
        return respond(start_response, '200 OK', SAMPLE.read_bytes(), head=method == 'HEAD')
    if path == '/dynamic/' and method in {'GET', 'HEAD'}:
        stamp = str(time_ns())
        body = (f'<!doctype html><html lang="ru"><meta charset="utf-8"><title>WSGI dynamic</title>'
                f'<h1>Динамический документ WSGI</h1><p>Создан: {stamp}</p>').encode()
        body += b'<!--' + b'x' * (DOCUMENT_SIZE - len(body) - 7) + b'-->'
        return respond(start_response, '200 OK', body,
                       [('Cache-Control', 'public, max-age=60'), ('X-Generated-At', stamp)], head=method == 'HEAD')
    if path != '/':
        return respond(start_response, '404 Not Found', b'Not found', head=method == 'HEAD')
    try:
        get_pairs = parse_qsl(environ.get('QUERY_STRING', ''), keep_blank_values=True, max_num_fields=1000)
    except ValueError:
        return respond(start_response, '400 Bad Request', b'Too many GET parameters')
    post_pairs = []
    if method == 'POST':
        try:
            length = int(environ.get('CONTENT_LENGTH') or 0)
        except ValueError:
            return respond(start_response, '400 Bad Request', b'Invalid Content-Length')
        if length < 0 or length > MAX_BODY:
            return respond(start_response, '413 Content Too Large', b'Body exceeds 64 KiB')
        content_type = environ.get('CONTENT_TYPE', '')
        body = environ['wsgi.input'].read(length)
        if content_type.split(';', 1)[0].strip() == 'application/x-www-form-urlencoded':
            try:
                post_pairs = parse_qsl(body.decode('utf-8'), keep_blank_values=True, max_num_fields=1000)
            except (UnicodeError, ValueError):
                return respond(start_response, '400 Bad Request', b'Invalid form')
        elif content_type.startswith('multipart/form-data'):
            message = BytesParser(policy=default).parsebytes(
                ('Content-Type: ' + content_type + '\r\nMIME-Version: 1.0\r\n\r\n').encode() + body)
            if not message.is_multipart():
                return respond(start_response, '400 Bad Request', b'Invalid multipart form')
            for part in message.iter_parts():
                name = part.get_param('name', header='content-disposition')
                if name is not None:
                    value = part.get_filename() or (part.get_payload(decode=True) or b'').decode('utf-8', errors='replace')
                    post_pairs.append((name, value))
        elif body:
            return respond(start_response, '415 Unsupported Media Type', b'Use an HTML form')
    html = ('<!doctype html><html lang="ru"><meta charset="utf-8"><title>WSGI GET и POST</title>'
            '<h1>Параметры запроса WSGI</h1>' + parameters_html('GET', get_pairs) + parameters_html('POST', post_pairs) +
            '<form method="post"><label>Сообщение <input name="message" value="Привет, ИИ!"></label>'
            '<button>Отправить POST</button></form></html>')
    return respond(start_response, '200 OK', html.encode(), [('Cache-Control', 'no-store')], head=method == 'HEAD')
