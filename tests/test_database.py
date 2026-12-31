import json
import unittest
from unittest.mock import patch

import psycopg

from evals.run import database_value, reset_test_database
from tools.database import DATABASE_URL, READER_DATABASE_URL, add_application, application_name, run_sql, update_application


class DatabaseTest(unittest.TestCase):
    def setUp(self):
        if "job_search_test" not in DATABASE_URL:
            raise RuntimeError("Tests reset the database, so they only run against job_search_test.")
        reset_test_database()

    def count(self):
        return database_value("select count(*) from applications")

    def test_run_sql_can_read(self):
        result = json.loads(run_sql("select company from applications where id = 1"))
        self.assertEqual(result["rows"], [{"company": "Lumen Labs"}])

    def test_run_sql_cannot_delete(self):
        self.assertIn("read-only transaction", run_sql("delete from applications"))
        self.assertEqual(self.count(), 6)

    def test_run_sql_cannot_escape_the_read_only_transaction(self):
        result = run_sql("commit; begin read write; delete from applications; commit")
        self.assertIn("permission denied", result)
        self.assertEqual(self.count(), 6)

    def test_reader_role_cannot_write(self):
        for query in ("delete from applications", "update applications set status = 'offer'", "drop table notes"):
            with self.subTest(query), psycopg.connect(READER_DATABASE_URL) as conn:
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    conn.execute(query)

    def test_slow_queries_are_stopped(self):
        with patch("tools.database.QUERY_TIMEOUT_MS", 100):
            self.assertIn("statement timeout", run_sql("select pg_sleep(2)"))

    def test_made_up_status_is_refused(self):
        self.assertIn("error", json.loads(update_application(1, status="ghosted")))
        self.assertEqual(database_value("select status from applications where id = 1"), "recruiter screen")

    def test_impossible_date_is_refused(self):
        result = json.loads(add_application("Acme", "Engineer", "saved", next_step_due="2026-02-30"))
        self.assertIn("real date", result["error"])
        self.assertEqual(self.count(), 6)

    def test_saved_job_has_no_applied_date(self):
        self.assertIsNone(json.loads(add_application("Acme", "Engineer", "saved"))["applied_on"])
        self.assertIsNone(json.loads(add_application("Acme", "Engineer", "interviewing"))["applied_on"])
        self.assertIsNotNone(json.loads(add_application("Acme", "Engineer", "applied"))["applied_on"])

    def test_company_summary_is_saved_and_kept(self):
        row = json.loads(add_application("Acme", "Engineer", "saved", company_summary="Makes robot arms."))
        self.assertEqual(row["company_summary"], "Makes robot arms.")
        row = json.loads(update_application(row["id"], status="applied"))
        self.assertEqual(row["company_summary"], "Makes robot arms.")
        self.assertIsNone(json.loads(add_application("Acme", "Engineer", "saved"))["company_summary"])
        row = json.loads(update_application(1, company_summary="Makes lamps."))
        self.assertEqual((row["company_summary"], row["status"]), ("Makes lamps.", "recruiter screen"))

    def test_last_contact_date_is_saved_and_kept(self):
        row = json.loads(update_application(3, last_contact_on="2026-12-29"))
        self.assertEqual((row["last_contact_on"], row["status"]), ("2026-12-29", "applied"))
        self.assertEqual(json.loads(update_application(3, status="interviewing"))["last_contact_on"], "2026-12-29")
        self.assertIn("must be real", update_application(3, last_contact_on="2026-02-30"))

    def test_contact_is_saved_and_kept(self):
        row = json.loads(add_application("Acme", "Engineer", "saved", contact="Sam Lee, recruiter"))
        self.assertEqual(row["contact"], "Sam Lee, recruiter")
        self.assertEqual(json.loads(update_application(row["id"], status="applied"))["contact"], "Sam Lee, recruiter")
        row = json.loads(update_application(1, contact="Kai Moss, hiring manager"))
        self.assertEqual((row["contact"], row["status"]), ("Kai Moss, hiring manager", "recruiter screen"))

    def test_the_name_for_an_id(self):
        self.assertEqual(application_name(1), "Lumen Labs, Senior AI Engineer")
        self.assertIsNone(application_name(999))

    def test_clearing_a_next_step_changes_nothing_else(self):
        row = json.loads(update_application(4, clear_next_step=True))
        self.assertIsNone(row["next_step"])
        self.assertIsNone(row["next_step_due"])
        self.assertEqual(row["status"], "interviewing")
