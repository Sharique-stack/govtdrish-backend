from django.test import TestCase

from colleges.models import Lead

LEAD = {"name": "Test Student", "phone": "9000000000", "email": "", "college_name": "General"}


class LeadLockdownTests(TestCase):
    def test_anyone_can_submit_a_lead(self):
        response = self.client.post("/api/colleges/leads/", LEAD, content_type="application/json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Lead.objects.count(), 1)

    def test_leads_cannot_be_listed(self):
        Lead.objects.create(**LEAD)
        self.assertEqual(self.client.get("/api/colleges/leads/").status_code, 405)

    def test_leads_cannot_be_read_edited_or_deleted(self):
        lead = Lead.objects.create(**LEAD)
        url = f"/api/colleges/leads/{lead.pk}/"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.put(url, LEAD, content_type="application/json").status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertEqual(Lead.objects.count(), 1)


class CorsTests(TestCase):
    def test_production_origin_is_allowed(self):
        response = self.client.get("/api/colleges/", HTTP_ORIGIN="https://collegeguidance.govtdrish.com")
        self.assertEqual(response["Access-Control-Allow-Origin"], "https://collegeguidance.govtdrish.com")

    def test_unknown_origin_gets_no_cors_access(self):
        response = self.client.get("/api/colleges/", HTTP_ORIGIN="https://evil.example")
        self.assertNotIn("Access-Control-Allow-Origin", response)
