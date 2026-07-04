from unittest.mock import patch

from rest_framework import status
from rest_framework.test import APITestCase

from .models import Registration
from django.test import override_settings
from django.core.cache import cache


@override_settings(
    REST_FRAMEWORK={
        "DEFAULT_THROTTLE_CLASSES": [],
    }
)
class RegistrationTests(APITestCase):

    def setUp(self):
        cache.clear()  # réinitialise les compteurs de throttle entre les tests
        self.url = "/api/registrations/"
        self.payload = {
            "name": "Adji Cisse",
            "email": "adji@example.com",
            "phone_whatsapp": "+221771234567",
            "city": "Dakar"
        }

    @patch("registrations.views.send_registration_webhook")
    def test_success_registration(self, mock_webhook):

        mock_webhook.return_value = True

        response = self.client.post(
            self.url,
            self.payload,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        self.assertEqual(
            Registration.objects.count(),
            1
        )

    @patch("registrations.views.send_registration_webhook")
    def test_duplicate_email(self, mock_webhook):

        mock_webhook.return_value = True

        Registration.objects.create(
            name="Test",
            email="adji@example.com",
            phone_whatsapp="+221700000000",
            city="Dakar"
        )

        response = self.client.post(
            self.url,
            self.payload,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            response.data["message"],
            "Already registered"
        )

    @patch("registrations.views.send_registration_webhook")
    def test_duplicate_phone(self, mock_webhook):

        mock_webhook.return_value = True

        Registration.objects.create(
            name="Test",
            email="test@example.com",
            phone_whatsapp="+221771234567",
            city="Dakar"
        )

        response = self.client.post(
            self.url,
            self.payload,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

    def test_invalid_phone(self):

        payload = self.payload.copy()

        payload["phone_whatsapp"] = "771234567"

        response = self.client.post(
            self.url,
            payload,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

    @patch("registrations.views.send_registration_webhook")
    def test_rate_limit(self, mock_webhook):

        mock_webhook.return_value = True

        for i in range(10):

            payload = {
                "name": f"User {i}",
                "email": f"user{i}@example.com",
                "phone_whatsapp": f"+2217700000{i:02d}",
                "city": "Dakar"
            }

            self.client.post(
                self.url,
                payload,
                format="json"
            )

        payload = {
            "name": "Last User",
            "email": "last@example.com",
            "phone_whatsapp": "+221779999999",
            "city": "Dakar"
        }

        response = self.client.post(
            self.url,
            payload,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_429_TOO_MANY_REQUESTS
        )

    @patch("registrations.views.send_registration_webhook")
    def test_honeypot_bot_detected(self, mock_webhook):

        mock_webhook.return_value = True

        payload = self.payload.copy()
        payload["website"] = "http://bot-fill.com"  # un humain ne remplit jamais ça

        response = self.client.post(
            self.url,
            payload,
            format="json"
        )

        # On répond 201 pour ne pas révéler la détection au bot,
        # mais aucune inscription n'est réellement créée.
        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        self.assertEqual(
            Registration.objects.count(),
            0
        )

        mock_webhook.assert_not_called()

    @patch("registrations.views.Registration.objects.filter")
    @patch("registrations.views.send_registration_webhook")
    def test_race_condition_integrity_error(self, mock_webhook, mock_filter):

        mock_webhook.return_value = True

        # Simule le cas où le check applicatif préalable ne trouve
        # rien (comme si deux requêtes concurrentes le passaient
        # toutes les deux en même temps).
        mock_filter.return_value.first.return_value = None

        Registration.objects.create(
            name="Existing",
            email=self.payload["email"],
            phone_whatsapp="+221799999999",
            city="Dakar"
        )

        response = self.client.post(
            self.url,
            self.payload,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            response.data["message"],
            "Already registered"
        )

        self.assertEqual(
            Registration.objects.count(),
            1
        )