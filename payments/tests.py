import hashlib
import hmac
from decimal import Decimal
from unittest.mock import patch

from django.conf import settings
from django.db import IntegrityError
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Order


class PaymentWebhookTests(APITestCase):

    def setUp(self):
        self.order = Order.objects.create(
            amount=Decimal("15000.00")
        )

        self.url = "/api/webhooks/payment/"

    def generate_signature(self, payload):
        message = (
            f"{payload['transaction_id']}"
            f"{payload['order_id']}"
            f"{payload['amount']}"
            f"{payload['status']}"
        )

        return hmac.new(
            settings.PAYMENT_SECRET.encode(),
            message.encode(),
            hashlib.sha256
        ).hexdigest()

    def build_payload(self):

        payload = {
            "transaction_id": "TX001",
            "order_id": self.order.id,
            "status": "success",
            "amount": "15000.00",
            "timestamp": "2026-07-04T12:00:00Z",
        }

        payload["signature"] = self.generate_signature(payload)

        return payload

    def test_success_payment(self):

        payload = self.build_payload()

        response = self.client.post(
            self.url,
            payload,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.order.refresh_from_db()

        self.assertEqual(self.order.status, "paid")

    def test_invalid_signature(self):

        payload = self.build_payload()

        payload["signature"] = "BAD_SIGNATURE"

        response = self.client.post(
            self.url,
            payload,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )

    def test_amount_mismatch(self):

        payload = self.build_payload()

        payload["amount"] = "10000.00"

        payload["signature"] = self.generate_signature(payload)

        response = self.client.post(
            self.url,
            payload,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

    def test_duplicate_webhook(self):

        payload = self.build_payload()

        first = self.client.post(
            self.url,
            payload,
            format="json"
        )

        second = self.client.post(
            self.url,
            payload,
            format="json"
        )

        self.assertEqual(
            first.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            second.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            second.data["message"],
            "Already processed"
        )

    def test_failed_payment_updates_order_status(self):

        payload = {
            "transaction_id": "TX002",
            "order_id": self.order.id,
            "status": "failed",
            "amount": "15000.00",
            "timestamp": "2026-07-04T12:00:00Z",
        }

        payload["signature"] = self.generate_signature(payload)

        response = self.client.post(
            self.url,
            payload,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.order.refresh_from_db()

        self.assertEqual(self.order.status, "failed")

    @patch("payments.views.PaymentEvent.objects.get_or_create")
    def test_concurrent_replay_integrity_error(self, mock_get_or_create):

        mock_get_or_create.side_effect = IntegrityError(
            "duplicate transaction_id"
        )

        payload = self.build_payload()

        response = self.client.post(
            self.url,
            payload,
            format="json"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            response.data["message"],
            "Already processed"
        )