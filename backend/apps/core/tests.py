from unittest import mock

from django.db import connection
from django.test import TestCase, override_settings
from rest_framework import exceptions
from rest_framework.test import APIClient

from apps.core.exceptions import api_exception_handler


class HealthTests(TestCase):
    def test_health_reports_ok_with_database(self):
        res = APIClient().get("/api/v1/health/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "ok")
        self.assertEqual(res.json()["database"], "ok")

    def test_health_reports_503_when_database_is_down(self):
        with mock.patch.object(connection, "cursor", side_effect=Exception("down")):
            res = APIClient().get("/api/v1/health/")
        self.assertEqual(res.status_code, 503)
        self.assertEqual(res.json()["database"], "unavailable")

    def test_schema_is_served(self):
        res = APIClient().get("/api/v1/schema/")
        self.assertEqual(res.status_code, 200)


class ErrorShapeTests(TestCase):
    def test_validation_errors_are_wrapped(self):
        res = api_exception_handler(exceptions.ValidationError({"email": ["Enter a valid email."]}), {})
        self.assertEqual(res.data["error"]["code"], "validation_error")
        self.assertEqual(res.data["error"]["message"], "Enter a valid email.")
        self.assertIn("email", res.data["error"]["fields"])

    def test_other_errors_are_wrapped(self):
        res = api_exception_handler(exceptions.NotAuthenticated(), {})
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.data["error"]["code"], "not_authenticated")

    def test_unknown_api_routes_return_json_404(self):
        res = APIClient().get("/api/v1/nope/")
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.json()["error"]["code"], "not_found")
