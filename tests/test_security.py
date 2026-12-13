import os
import sqlite3
import tempfile
import unittest

from app import database, make_password_hash, verify_password


class PasswordSecurityTests(unittest.TestCase):
    def test_correct_password_is_accepted(self):
        salt, digest, iterations = make_password_hash("Rafiq-Strong-2026")
        self.assertTrue(verify_password("Rafiq-Strong-2026", salt, digest, iterations))

    def test_wrong_password_is_rejected(self):
        salt, digest, iterations = make_password_hash("Rafiq-Strong-2026")
        self.assertFalse(verify_password("wrong-password", salt, digest, iterations))

    def test_each_password_hash_uses_a_new_salt(self):
        first = make_password_hash("same-password")
        second = make_password_hash("same-password")
        self.assertNotEqual(first[0], second[0])
        self.assertNotEqual(first[1], second[1])

    def test_security_table_is_created_in_local_database(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "rafiq.db")
            db = database(path)
            names = {
                row[0] for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            db.close()
            self.assertIn("app_security", names)
            self.assertIn("tasks", names)
            self.assertIn("notes", names)


if __name__ == "__main__":
    unittest.main()
