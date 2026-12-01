import sqlite3; print(sqlite3.connect('miro.db').execute('SELECT count(*) FROM sessions').fetchone()[0])  
