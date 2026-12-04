import os
import unittest
from unittest.mock import MagicMock, patch

import app as survey_app


VALID_RESPONSE = {
    "fullName": "Test Person",
    "department": "Finance & Accounting",
    "position": "Analyst",
    "deviceType": "Laptop",
    "deviceId": "lp-024",
    "pcTelegram": "No",
    "pcTelegramReason": "Should be cleared",
    "usesCompanyPhone": "Yes",
    "phoneAccount": "Should be cleared",
    "phoneReason": "Should be cleared",
}


class SurveyApiTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(
            os.environ,
            {
                "SECRET_KEY": "test-secret",
                "SURVEY_PIN": "test-pin",
                "ADMIN_PASSWORD": "test-admin",
            },
        )
        self.environment.start()
        survey_app.app.secret_key = "test-secret"
        survey_app.app.config.update(TESTING=True)
        self.client = survey_app.app.test_client()

    def tearDown(self):
        self.environment.stop()

    def test_survey_submission_requires_survey_pin(self):
        response = self.client.post("/api/responses", json=VALID_RESPONSE)
        self.assertEqual(response.status_code, 401)

    def test_response_list_requires_organizer_password(self):
        response = self.client.get("/api/responses")
        self.assertEqual(response.status_code, 401)

    def test_survey_and_organizer_codes_are_separate(self):
        response = self.client.post("/api/survey/login", json={"pin": "test-admin"})
        self.assertEqual(response.status_code, 401)

        response = self.client.post("/api/admin/login", json={"password": "test-pin"})
        self.assertEqual(response.status_code, 401)

    def test_login_grants_only_its_own_access(self):
        response = self.client.post("/api/survey/login", json={"pin": "test-pin"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/responses").status_code, 401)

        admin_client = survey_app.app.test_client()
        response = admin_client.post(
            "/api/admin/login", json={"password": "test-admin"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(admin_client.post("/api/responses", json=VALID_RESPONSE).status_code, 401)

    def test_record_validation_clears_phone_fields_for_ineligible_department(self):
        record = survey_app.record_from_payload(VALID_RESPONSE)
        self.assertEqual(record["device_id"], "LP-024")
        self.assertEqual(record["pc_telegram_reason"], "")
        self.assertEqual(record["uses_company_phone"], "N/A (Dept)")
        self.assertEqual(record["phone_account"], "")
        self.assertEqual(record["phone_reason"], "")

    def test_record_validation_requires_phone_account_when_phone_is_used(self):
        response = dict(VALID_RESPONSE)
        response.update(
            {
                "department": "Sales",
                "pcTelegram": "Yes",
                "usesCompanyPhone": "Yes",
                "phoneAccount": "",
            }
        )
        with self.assertRaises(survey_app.RequestError):
            survey_app.record_from_payload(response)

    def test_completed_response_requires_purposes_for_yes_answers(self):
        response = dict(VALID_RESPONSE)
        response.update(
            {
                "department": "Sales",
                "pcTelegram": "Yes",
                "pcTelegramReason": "",
                "usesCompanyPhone": "Yes",
                "phoneAccount": "Work line",
                "phoneReason": "",
            }
        )
        with self.assertRaises(survey_app.RequestError):
            survey_app.record_from_payload(response)

    def test_admin_patch_allows_intermediate_yes_answer_before_details(self):
        response = dict(VALID_RESPONSE)
        response.update(
            {
                "department": "Sales",
                "pcTelegram": "Yes",
                "usesCompanyPhone": "Yes",
                "phoneAccount": "",
                "phoneReason": "",
            }
        )
        record = survey_app.record_from_payload(response, require_complete=False)
        self.assertEqual(record["uses_company_phone"], "Yes")
        self.assertEqual(record["phone_account"], "")

    def test_admin_patch_endpoint_accepts_intermediate_phone_answer(self):
        self.client.post("/api/admin/login", json={"password": "test-admin"})
        current = {
            "id": 17,
            "timestamp": "2026-01-01 00:00",
            "fullName": "Test Person",
            "department": "Sales",
            "position": "Analyst",
            "deviceType": "Laptop",
            "deviceId": "LP-024",
            "pcTelegram": "No",
            "pcTelegramReason": "",
            "usesCompanyPhone": "No",
            "phoneAccount": "",
            "phoneReason": "",
        }
        updated = dict(current, usesCompanyPhone="Yes")
        connection = MagicMock()
        connection.__enter__.return_value = connection
        cursor = MagicMock()
        cursor.fetchone.side_effect = [current, updated]
        connection.execute.return_value = cursor

        with patch.object(survey_app, "get_connection", return_value=connection):
            response = self.client.patch(
                "/api/responses/17", json={"usesCompanyPhone": "Yes"}
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["usesCompanyPhone"], "Yes")


if __name__ == "__main__":
    unittest.main()
