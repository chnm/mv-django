from django.test import TestCase
from django.urls import reverse


class SchemaDocsTestCase(TestCase):
    def test_schema_endpoint_returns_openapi(self):
        response = self.client.get(reverse("api-schema"))
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"openapi: 3", response.content)

    def test_docs_page_renders(self):
        response = self.client.get(reverse("api-docs"))
        self.assertEqual(response.status_code, 200)
