# ТСПП — лабораторна робота №8

# Навчальна бібліотека
Варіант 1. Чотири предметні таблиці: authors, books, readers, loans.
Додаткова таблиця users потрібна для входу.

## Простий локальний запуск
Потрібен Python 3.10 або новіший. У цій папці:
```
python seed.py
python server.py
```
Відкрити http://127.0.0.1:8088. Спочатку зареєструвати логін та пароль
(не менше 8 символів), потім увійти. Навчальні записи додає seed.py.
Без DATABASE_URL працює SQLite: це спрощений режим для перевірки.
За вимогами лабораторної основний варіант СУБД — PostgreSQL.

## PostgreSQL і Docker
Потрібен Docker із Compose:
```
docker compose up --build -d
docker compose exec app python seed.py
```
Відкрити ту саму адресу. Дані PostgreSQL зберігаються у томі library-data.
Зупинення без видалення даних: `docker compose down`.
Пароль у compose.yaml є навчальним; доступ опубліковано лише на 127.0.0.1.
Без Docker: встановити PostgreSQL, створити базу library, виконати
`pip install -r requirements.txt`, задати DATABASE_URL і запустити server.py.
PowerShell: `$env:DATABASE_URL='postgresql://USER:PASSWORD@localhost:5432/library'`.
Схема автоматично створюється із schema.sql під час першого запуску.

## API
POST /api/register — {"username":"student","password":"study12345"}.
POST /api/login — ті самі поля; відповідь містить token.
Для інших запитів передавати `Authorization: Bearer TOKEN`.
POST /api/logout — завершує поточну сесію.
Для кожної сутності authors, books, readers, loans:
GET /api/ENTITY — список; GET /api/ENTITY/ID — один запис;
POST /api/ENTITY — створення; PUT /api/ENTITY/ID — повна заміна полів;
DELETE /api/ENTITY/ID — видалення.
Фільтр: ?q=текст; пагінація: ?page=1 (до 20 рядків).
Пошук за назвою книги, ім’ям автора/читача або датою видачі.

Поля JSON:
- authors: name;
- books: title, author_id;
- readers: name, email;
- loans: book_id, reader_id, due_date (YYYY-MM-DD), returned (0/1).

Приклади (після заміни TOKEN):
```
curl -H "Authorization: Bearer TOKEN" http://127.0.0.1:8088/api/books
curl.exe -X POST -H "Content-Type: application/json" -H "Authorization: Bearer TOKEN" --data-binary @author-example.json http://127.0.0.1:8088/api/authors
```
Приклад успішного створення: {"id":1}, код 201.
Помилки: 400 — неправильні дані; 401 — потрібен вхід;
404 — запис відсутній; 409 — конфлікт або пов’язані записи.
Спочатку додати автора й читача, потім книгу й видачу.
Повернення книги: змінити returned на 1 у записі видачі.
Кожний рядок books представляє один фізичний примірник.

## Перевірка
`python -m unittest -v test_api.py` — 5 інтеграційних тестів на окремій SQLite.
Тести не змінюють робочу базу. PostgreSQL і Docker потрібно перевіряти окремо.
Сесії зберігаються в пам’яті та зникають після перезапуску сервера.
Усі зареєстровані облікові записи мають однаковий навчальний доступ.
Програма призначена для локальної демонстрації.
