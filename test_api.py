import unittest
import tempfile
import threading
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from pathlib import Path
import server

class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        server.DB = str(Path(cls.tmp.name) / 'test.db')
        server.PG = False
        server.initialize()
        cls.http = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.url = 'http://127.0.0.1:' + str(cls.http.server_port)
        cls.call('POST', '/api/register', {'username':'student','password':'study12345'})
        cls.token = cls.call('POST', '/api/login', {'username':'student','password':'study12345'})[1]['token']

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.tmp.cleanup()

    @classmethod
    def call(cls, method, path, data=None, auth=True):
        headers = {'Content-Type':'application/json'}
        if auth and hasattr(cls, 'token'): headers['Authorization'] = 'Bearer ' + cls.token
        req = Request(cls.url + path, data=json.dumps(data).encode() if data is not None else None, headers=headers, method=method)
        try: response = urlopen(req)
        except HTTPError as error: response = error
        with response: return response.status, json.load(response)

    def test_auth(self):
        self.assertEqual(self.call('GET','/api/books', auth=False)[0], 401)
        self.assertEqual(self.call('POST','/api/login', {'username':'student','password':'bad'})[0],401)

    def test_crud(self):
        records = [
            ('authors', {'name':'Автор'}, {'name':'Інший автор'}),
            ('readers', {'name':'Читач','email':'a@example.test'}, {'name':'Інший читач','email':'b@example.test'}),
        ]
        for entity, data, update in records:
            status, row = self.call('POST','/api/' + entity, data)
            self.assertEqual(status,201)
            path = '/api/' + entity + '/' + str(row['id'])
            self.assertEqual(self.call('GET',path)[0],200)
            self.assertEqual(self.call('PUT',path,update)[0],200)
            self.assertEqual(self.call('GET',path)[1]['name'], update['name'])
            self.assertEqual(self.call('DELETE',path)[0],200)
            self.assertEqual(self.call('GET',path)[0],404)

    def test_book_and_loan(self):
        a = self.call('POST','/api/authors',{'name':'Автор книги'})[1]['id']
        r = self.call('POST','/api/readers',{'name':'Олена','email':'loan@example.test'})[1]['id']
        b = self.call('POST','/api/books',{'title':'Книга','author_id':a})[1]['id']
        book = '/api/books/' + str(b)
        self.assertEqual(self.call('PUT',book,{'title':'Нова назва','author_id':a})[0],200)
        self.assertEqual(self.call('GET',book)[1]['title'],'Нова назва')
        data = {'book_id':b,'reader_id':r,'due_date':'2027-01-15','returned':0}
        status, row = self.call('POST','/api/loans',data)
        self.assertEqual(status,201)
        loan = '/api/loans/' + str(row['id'])
        self.assertEqual(self.call('GET',loan)[0],200)
        self.assertEqual(self.call('POST','/api/loans',data)[0],400)
        self.assertEqual(self.call('DELETE',book)[0],409)
        data['returned'] = 1
        self.assertEqual(self.call('PUT',loan,data)[0],200)
        self.assertEqual(self.call('DELETE',loan)[0],200)
        self.assertEqual(self.call('DELETE',book)[0],200)

    def test_validation(self):
        self.assertEqual(self.call('POST','/api/authors',{'name':' '})[0],400)
        self.assertEqual(self.call('POST','/api/books',{'title':'Нема автора','author_id':99999})[0],409)
        self.assertEqual(self.call('GET','/api/books/99999')[0],404)

    def test_search(self):
        self.call('POST','/api/authors',{'name':'UniqueAuthor'})
        code, rows = self.call('GET','/api/authors?q=UniqueAuthor&page=1')
        self.assertEqual(code,200)
        self.assertTrue(rows)
        self.assertTrue(all('UniqueAuthor' in row['name'] for row in rows))

if __name__ == '__main__': unittest.main(verbosity=2)
