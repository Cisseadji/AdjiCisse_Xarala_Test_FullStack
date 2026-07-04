import logging
import hashlib
import hmac

from django.conf import settings
from django.db import transaction, IntegrityError

from rest_framework.views import APIView
from rest_framework.response import Response

from .models import Order, PaymentEvent
from .serializers import PaymentWebhookSerializer

logger = logging.getLogger(__name__)


class PaymentWebhookView(APIView):

    def post(self, request):

        logger.info("Payment webhook received.")

        # Validation des données
        serializer = PaymentWebhookSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        logger.info(
            f"Processing transaction {data['transaction_id']} for order {data['order_id']}"
        )

        # Vérification de la signature
        message = (
            f"{data['transaction_id']}"
            f"{data['order_id']}"
            f"{data['amount']}"
            f"{data['status']}"
        )

        expected_signature = hmac.new(
            settings.PAYMENT_SECRET.encode(),
            message.encode(),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(expected_signature, data["signature"]):

            logger.warning(
                f"Invalid signature for transaction {data['transaction_id']}"
            )

            return Response(
                {"error": "Invalid signature"},
                status=401
            )

        # Vérifier que la commande existe
        try:
            order = Order.objects.get(id=data["order_id"])

        except Order.DoesNotExist:

            logger.error(
                f"Order {data['order_id']} not found."
            )

            return Response(
                {"error": "Order not found"},
                status=404
            )

        # Vérifier le montant
        if order.amount != data["amount"]:

            logger.warning(
                f"Amount mismatch for order {order.id}: "
                f"expected={order.amount}, received={data['amount']}"
            )

            return Response(
                {"error": "Amount mismatch"},
                status=400
            )

        # Idempotence : création de l'événement, protégée contre
        # les replays concurrents via savepoint + contrainte unique DB.
        try:
            with transaction.atomic():
                payment_event, created = PaymentEvent.objects.get_or_create(
                    transaction_id=data["transaction_id"],
                    defaults={
                        "order": order,
                        "status": data["status"],
                    }
                )

        except IntegrityError:
            # Deux requêtes concurrentes (replay simultané par
            # l'agrégateur) ont tenté de créer le même événement.
            # La contrainte unique en DB tranche : ce n'est pas
            # une erreur serveur, c'est un doublon déjà géré ailleurs.
            logger.info(
                f"Concurrent replay detected for transaction "
                f"{data['transaction_id']}."
            )

            return Response(
                {"message": "Already processed"},
                status=200
            )

        if not created:

            logger.info(
                f"Transaction {data['transaction_id']} already processed."
            )

            return Response(
                {"message": "Already processed"},
                status=200
            )

        # Traitement métier : uniquement si l'événement vient
        # d'être créé (created=True), jamais sur un replay.
        try:

            with transaction.atomic():

                if data["status"] == "success":

                    order.status = "paid"
                    order.save()

                    logger.info(
                        f"Order {order.id} marked as paid."
                    )

                    # Simulation de livraison
                    logger.info(
                        f"Course delivered for order {order.id}"
                    )

                else:

                    order.status = "failed"
                    order.save()

                    logger.info(
                        f"Payment failed for order {order.id}"
                    )

        except Exception as e:

            logger.exception(
                f"Unexpected error while processing transaction "
                f"{data['transaction_id']}: {str(e)}"
            )

            return Response(
                {"error": "Internal server error"},
                status=500
            )

        logger.info(
            f"Transaction {data['transaction_id']} processed successfully."
        )

        return Response(
            {"message": "Payment processed"},
            status=200
        )