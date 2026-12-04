from server import connect, query, initialize
initialize()
conn = connect()
try:
    if query(conn, 'SELECT COUNT(*) AS n FROM authors').fetchone()['n'] == 0:
        author = query(conn, 'INSERT INTO authors(name) VALUES(?) RETURNING id', ('Леся Українка',)).fetchone()['id']
        query(conn, 'INSERT INTO books(title,author_id) VALUES(?,?)', ('Лісова пісня', author))
        query(conn, 'INSERT INTO readers(name,email) VALUES(?,?)', ('Навчальний читач', 'reader@example.test'))
        conn.commit()
        print('Демонстраційні дані додано.')
    else:
        print('Дані вже існують; повторне додавання пропущено.')
finally:
    conn.close()
