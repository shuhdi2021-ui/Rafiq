import os
import sqlite3
import tempfile
import unittest
from datetime import datetime

from app import database


class DatabaseIntegrityTests(unittest.TestCase):
    def test_tasks_and_notes_persist_after_reopen(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "rafiq.db")
            db = database(path)
            db.execute(
                "INSERT INTO tasks(title,details,due,priority,created) VALUES(?,?,?,?,?)",
                ("اختبار مهمة", "تفاصيل", "", "مهم", datetime.now().isoformat())
            )
            db.execute(
                "INSERT INTO notes(title,body,updated) VALUES(?,?,?)",
                ("اختبار ملاحظة", "محتوى محفوظ", datetime.now().isoformat())
            )
            db.commit()
            db.close()

            reopened = database(path)
            self.assertEqual(
                reopened.execute("SELECT title FROM tasks").fetchone()[0],
                "اختبار مهمة"
            )
            self.assertEqual(
                reopened.execute("SELECT body FROM notes").fetchone()[0],
                "محتوى محفوظ"
            )
            reopened.close()

    def test_sqlite_backup_api_preserves_all_required_tables_and_data(self):
        with tempfile.TemporaryDirectory() as folder:
            source_path = os.path.join(folder, "source.db")
            backup_path = os.path.join(folder, "backup.db")
            source = database(source_path)
            source.execute(
                "INSERT INTO tasks(title,created) VALUES(?,?)",
                ("مهمة النسخة", datetime.now().isoformat())
            )
            source.execute(
                "INSERT INTO notes(title,body,updated) VALUES(?,?,?)",
                ("ملاحظة النسخة", "محتوى", datetime.now().isoformat())
            )
            source.execute(
                "INSERT INTO app_security(id,salt,password_hash,iterations) VALUES(1,?,?,?)",
                (b"salt", b"hash", 310000)
            )
            source.commit()

            destination = sqlite3.connect(backup_path)
            source.backup(destination)
            destination.close()
            source.close()

            restored = sqlite3.connect(backup_path)
            self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            tables = {
                row[0] for row in restored.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            self.assertTrue({"tasks", "notes", "app_security"}.issubset(tables))
            self.assertEqual(
                restored.execute("SELECT title FROM tasks").fetchone()[0],
                "مهمة النسخة"
            )
            self.assertEqual(
                restored.execute("SELECT body FROM notes").fetchone()[0],
                "محتوى"
            )
            restored.close()


if __name__ == "__main__":
    unittest.main()
