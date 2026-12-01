import sqlite3; print(sqlite3.connect('miro.db').execute('SELECT * FROM users').fetchall())  
