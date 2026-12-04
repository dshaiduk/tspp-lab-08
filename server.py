"""Навчальна бібліотека: HTTP API, сесії та дві СУБД."""
import os
import json
import sqlite3
import hashlib
import secrets
import hmac
from datetime import date
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).parent
DB = os.getenv('DATABASE_URL', 'library.db')
PG = DB.startswith('postgresql://')
FIELDS = {
    'authors': ['name'],
    'books': ['title', 'author_id'],
    'readers': ['name', 'email'],
    'loans': ['book_id', 'reader_id', 'due_date', 'returned'],
}
SESSIONS = {}

def connect():
    if PG:
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(DB, row_factory=dict_row)
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn

def query(conn, sql, args=()):
    return conn.execute(sql.replace('?', '%s') if PG else sql, args)

def initialize():
    conn = connect()
    schema = (ROOT / 'schema.sql').read_text(encoding='utf-8')
    if not PG:
        schema = schema.replace('SERIAL PRIMARY KEY', 'INTEGER PRIMARY KEY AUTOINCREMENT')
    for statement in schema.split(';'):
        if statement.strip():
            conn.execute(statement)
    conn.commit()
    conn.close()

def valid(entity, data):
    if set(data) != set(FIELDS[entity]):
        raise ValueError('Заповніть усі поля форми.')
    result = {}
    for key, value in data.items():
        if key.endswith('_id') or key == 'returned':
            if type(value) is not int or value < (0 if key == 'returned' else 1):
                raise ValueError('Потрібне коректне ціле число.')
            if key == 'returned' and value not in (0, 1):
                raise ValueError('Повернення: 0 або 1.')
        else:
            if not isinstance(value, str) or not value.strip() or len(value) > 200:
                raise ValueError('Текст має містити від 1 до 200 символів.')
            value = value.strip()
            if key == 'email' and ('@' not in value or '.' not in value.split('@')[-1]):
                raise ValueError('Некоректна електронна адреса.')
            if key == 'due_date':
                date.fromisoformat(value)
        result[key] = value
    return result

class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body):
        raw = json.dumps(body, ensure_ascii=False, default=str).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def body(self):
        size = int(self.headers.get('Content-Length', 0))
        if size < 1 or size > 16000:
            raise ValueError('Некоректний розмір запиту.')
        obj = json.loads(self.rfile.read(size))
        if not isinstance(obj, dict):
            raise ValueError('Потрібен JSON-об’єкт.')
        return obj

    def do_GET(self):
        if urlparse(self.path).path == '/':
            raw = (ROOT / 'index.html').read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        else:
            self.handle_api('GET')

    def do_POST(self): self.handle_api('POST')
    def do_PUT(self): self.handle_api('PUT')
    def do_DELETE(self): self.handle_api('DELETE')

    def handle_api(self, method):
        conn = connect()
        try:
            parsed = urlparse(self.path)
            parts = parsed.path.strip('/').split('/')
            if parts == ['api', 'register'] and method == 'POST':
                data = self.body()
                username, password = data.get('username'), data.get('password')
                if not isinstance(username, str) or not username.strip() or len(username) > 50:
                    raise ValueError('Вкажіть логін до 50 символів.')
                if not isinstance(password, str) or not 8 <= len(password) <= 128:
                    raise ValueError('Пароль: від 8 до 128 символів.')
                salt = secrets.token_hex(16)
                digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 120000).hex()
                query(conn, 'INSERT INTO users(username,salt,digest) VALUES(?,?,?)', (username.strip(), salt, digest))
                conn.commit()
                return self.reply(201, {'message': 'Користувача створено.'})
            if parts == ['api', 'login'] and method == 'POST':
                data = self.body()
                password = data.get('password', '')
                if not isinstance(password, str): raise ValueError('Некоректний пароль.')
                row = query(conn, 'SELECT * FROM users WHERE username=?', (data.get('username'),)).fetchone()
                if row:
                    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), row['salt'].encode(), 120000).hex()
                    if hmac.compare_digest(digest, row['digest']):
                        token = secrets.token_urlsafe(32)
                        SESSIONS[token] = row['id']
                        return self.reply(200, {'token': token})
                return self.reply(401, {'error': 'Неправильний логін або пароль.'})
            token = self.headers.get('Authorization', '').removeprefix('Bearer ')
            if token not in SESSIONS:
                return self.reply(401, {'error': 'Спочатку увійдіть.'})
            if parts == ['api', 'logout'] and method == 'POST':
                del SESSIONS[token]
                return self.reply(200, {'message': 'Вихід виконано.'})
            if len(parts) not in (2, 3) or parts[0] != 'api' or parts[1] not in FIELDS:
                return self.reply(404, {'error': 'Маршрут не знайдено.'})
            entity = parts[1]
            item_id = int(parts[2]) if len(parts) == 3 else None
            if method == 'GET':
                if item_id:
                    row = query(conn, f'SELECT * FROM {entity} WHERE id=?', (item_id,)).fetchone()
                    return self.reply(200, dict(row)) if row else self.reply(404, {'error': 'Запис не знайдено.'})
                params = parse_qs(parsed.query)
                page = max(1, int(params.get('page', ['1'])[0]))
                search = params.get('q', [''])[0]
                key = 'title' if entity == 'books' else 'due_date' if entity == 'loans' else 'name'
                rows = query(conn, f'SELECT * FROM {entity} WHERE {key} LIKE ? ORDER BY id LIMIT 20 OFFSET ?', ('%' + search + '%', (page - 1) * 20)).fetchall()
                return self.reply(200, [dict(x) for x in rows])
            if method == 'DELETE' and item_id:
                cursor = query(conn, f'DELETE FROM {entity} WHERE id=?', (item_id,))
                conn.commit()
                return self.reply(200, {'deleted': item_id}) if cursor.rowcount else self.reply(404, {'error': 'Запис не знайдено.'})
            if method in ('POST', 'PUT'):
                if (method == 'POST' and item_id is not None) or (method == 'PUT' and item_id is None):
                    return self.reply(405, {'error': 'Некоректна операція.'})
                data = valid(entity, self.body())
                if entity == 'loans' and data['returned'] == 0:
                    # Блокування книги запобігає двом одночасним видачам у PostgreSQL.
                    sql = 'SELECT id FROM books WHERE id=?' + (' FOR UPDATE' if PG else '')
                    query(conn, sql, (data['book_id'],)).fetchone()
                    active = query(conn, 'SELECT id FROM loans WHERE book_id=? AND returned=0 AND id<>?', (data['book_id'], item_id or 0)).fetchone()
                    if active: raise ValueError('Книга вже видана.')
                keys = list(data)
                values = list(data.values())
                if method == 'POST':
                    placeholders = ','.join('?' for _ in keys)
                    row = query(conn, f'INSERT INTO {entity}({",".join(keys)}) VALUES({placeholders}) RETURNING id', values).fetchone()
                    item_id = row['id']
                else:
                    cursor = query(conn, f'UPDATE {entity} SET ' + ','.join(k + '=?' for k in keys) + ' WHERE id=?', values + [item_id])
                    if not cursor.rowcount: return self.reply(404, {'error': 'Запис не знайдено.'})
                conn.commit()
                return self.reply(201 if method == 'POST' else 200, {'id': item_id})
            self.reply(405, {'error': 'Метод не підтримується.'})
        except (ValueError, TypeError, json.JSONDecodeError) as error:
            conn.rollback()
            self.reply(400, {'error': str(error)})
        except Exception as error:
            conn.rollback()
            if isinstance(error, sqlite3.IntegrityError) or (PG and error.__class__.__name__ in ('UniqueViolation', 'ForeignKeyViolation', 'CheckViolation')):
                self.reply(409, {'error': 'Запис дублюється або пов’язаний з іншими даними.'})
            else:
                self.log_error('%r', error)
                self.reply(500, {'error': 'Помилка сервера.'})
        finally:
            conn.close()

if __name__ == '__main__':
    initialize()
    address = ('127.0.0.1', int(os.getenv('PORT', '8088')))
    if os.getenv('BIND_ALL') == '1': address = ('0.0.0.0', address[1])
    print(f'Бібліотека: http://127.0.0.1:{address[1]}', flush=True)
    ThreadingHTTPServer(address, Handler).serve_forever()
