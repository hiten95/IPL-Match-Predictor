import unittest
from app import create_app


class ApiDocs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = create_app().test_client()
        cls.spec = cls.client.get("/openapi.json").get_json()

    def test_contract(self):
        try:
            from openapi_spec_validator import validate
        except ImportError:
            self.skipTest("OpenAPI validator is installed in CI")
        validate(self.spec)

    def test_examples(self):
        self.assertIn(b"SwaggerUIBundle", self.client.get("/docs").data)
        schemas = self.spec["components"]["schemas"]
        for path, methods in self.spec["paths"].items():
            for method, operation in methods.items():
                payload = schemas["Match"]["example"] if method == "post" else None
                response = self.client.open(path, method=method.upper(), json=payload)
                self.assertEqual(response.status_code, 200)
                schema = schemas[operation["operationId"]]
                self.assertTrue(set(schema["required"]) <= response.json.keys())
                self.assertTrue(response.json.keys() <= schema["properties"].keys())

    def test_errors(self):
        for payload in [{}, {"team_a":"Deccan Chargers","team_b":"Mumbai Indians"},
                        {"team_a":"Mumbai Indians","team_b":"Mumbai Indians"},
                        dict(self.spec["components"]["schemas"]["Match"]["example"],toss="invalid")]:
            response = self.client.post("/predict", json=payload)
            self.assertEqual(response.status_code,400)
            self.assertIn("error", response.json)
