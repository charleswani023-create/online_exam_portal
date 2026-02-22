import sqlite3
from werkzeug.security import generate_password_hash

db = sqlite3.connect("database.db")
cur = db.cursor()

cur.execute("""
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT,
    password TEXT,
    role TEXT
)
""")

cur.execute("""
CREATE TABLE results (
    id INTEGER PRIMARY KEY,
    username TEXT,
    score INTEGER
)
""")

cur.execute("INSERT INTO users VALUES (NULL,?,?,?)",
            ("student", generate_password_hash("1234"), "student"))

db.commit()
db.close()
