import io
import unittest
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator

from .app import application


class WSGITests(unittest.TestCase):
    def request(self, path='/', query='', method='GET', body=b'', content_type='application/x-www-form-urlencoded', length=None):
        environ = {}
        setup_testing_defaults(environ)
        environ.update(PATH_INFO=path, QUERY_STRING=query, REQUEST_METHOD=method,
                       CONTENT_TYPE=content_type, CONTENT_LENGTH=str(len(body)) if length is None else length,
                       **{'wsgi.input': io.BytesIO(body)})
        result = {}
        def start_response(status, headers, exc_info=None):
            result.update(status=status, headers=dict(headers))
        # Некорректный Content-Length нарушает WSGI-контракт уже на входе.
        app = application if length in {'-1', 'wrong'} else validator(application)
        response = app(environ, start_response)
        try:
            result['body'] = b''.join(response)
        finally:
            if hasattr(response, 'close'):
                response.close()
        return result

    def test_repeated_blank_unicode_and_escaped_get_post(self):
        response = self.request(query='tag=ai&tag=llm&empty=&q=%3Cscript%3E', method='POST',
                                body=urlencode([('text', 'Привет, ИИ!'), ('text', 'ещё')]).encode())
        html = response['body'].decode()
        self.assertTrue(response['status'].startswith('200'))
        for value in ('GET', 'POST', 'ai', 'llm', 'empty', 'Привет, ИИ!', 'ещё', '&lt;script&gt;'):
            self.assertIn(value, html)
        self.assertNotIn('<script>', html)
        self.assertEqual(response['headers']['Cache-Control'], 'no-store')

    def test_multipart_form(self):
        body = b'--boundary\r\nContent-Disposition: form-data; name="topic"\r\n\r\nAI\r\n--boundary--\r\n'
        response = self.request(method='POST', body=body, content_type='multipart/form-data; boundary=boundary')
        self.assertIn(b'<code>topic</code> = AI', response['body'])

    def test_equal_documents_and_dynamic_generation(self):
        static = self.request(path='/sample.html')
        first, second = self.request(path='/dynamic/'), self.request(path='/dynamic/')
        self.assertEqual([len(x['body']) for x in (static, first, second)], [8192]*3)
        self.assertNotEqual(first['headers']['X-Generated-At'], second['headers']['X-Generated-At'])

    def test_invalid_requests_and_limits(self):
        cases = [({'path':'/absent/'}, '404'), ({'method':'DELETE'}, '405'),
                 ({'method':'POST', 'length':'-1'}, '413'),
                 ({'method':'POST', 'length':'65537'}, '413'),
                 ({'method':'POST', 'length':'wrong'}, '400'),
                 ({'method':'POST', 'body':b'{}', 'content_type':'application/json'}, '415'),
                 ({'query':'&'.join('a=1' for _ in range(1001))}, '400')]
        for kwargs, code in cases:
            with self.subTest(kwargs=kwargs):
                self.assertTrue(self.request(**kwargs)['status'].startswith(code))

    def test_head_preserves_content_length_without_body(self):
        for path in ('/', '/sample.html', '/dynamic/'):
            response = self.request(path=path, method='HEAD')
            self.assertEqual(response['body'], b'')
            self.assertGreater(int(response['headers']['Content-Length']), 0)


if __name__ == '__main__':
    unittest.main()
