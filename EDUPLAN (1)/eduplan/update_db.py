import sqlite3
conn = sqlite3.connect('instance/eduplan.db')
conn.execute("ALTER TABLE timetables ADD COLUMN class_advisor TEXT")
conn.execute("ALTER TABLE timetables ADD COLUMN class_chair TEXT")
conn.execute("ALTER TABLE timetables ADD COLUMN student_rep TEXT")
conn.commit()
conn.close()