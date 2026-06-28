import sqlite3
conn = sqlite3.connect('instance/eduplan.db')
conn.execute("ALTER TABLE subjects ADD COLUMN semester INTEGER DEFAULT 1")
conn.commit()
conn.close()