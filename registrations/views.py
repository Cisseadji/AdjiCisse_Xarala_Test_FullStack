import logging

from django.db import transaction, IntegrityError
from django.db.models import Q

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Registration
from .serializers import RegistrationSerializer
from .services import send_registration_webhook

logger = logging.getLogger(__name__)


class RegistrationView(APIView):

    def post(self, request):

        logger.info("Registration request received.")

        # Anti-bot : champ honeypot (caché en CSS côté frontend,
        # jamais rempli par un humain, souvent rempli par un bot).
        if request.data.get("website"):
            logger.warning("Honeypot triggered, silently dropping submission.")
            return Response(
                {"message": "Registration received"},
                status=status.HTTP_201_CREATED
            )

        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data

        logger.info(f"Processing registration for {data['email']}")

        # Anti-doublon applicatif : évite une requête d'écriture inutile
        # dans le cas courant (pas de concurrence).
        duplicate = Registration.objects.filter(
            Q(email=data["email"]) |
            Q(phone_whatsapp=data["phone_whatsapp"])
        ).first()

        if duplicate:
            logger.info(f"Duplicate registration detected for {data['email']}.")
            return Response(
                {"message": "Already registered"},
                status=status.HTTP_200_OK
            )

        try:
            # Savepoint imbriqué : si l'IntegrityError survient ici,
            # seul ce bloc est annulé, pas une transaction englobante.
            with transaction.atomic():
                registration = serializer.save()

        except IntegrityError:
            # Filet de sécurité : deux requêtes concurrentes ont pu
            # passer le check ci-dessus avant qu'aucune ne soit
            # sauvegardée. La contrainte unique en DB tranche.
            logger.info(
                f"Duplicate registration caught at DB level for {data['email']}."
            )
            return Response(
                {"message": "Already registered"},
                status=status.HTTP_200_OK
            )

        except Exception as e:
            logger.exception(str(e))
            return Response(
                {"error": "Internal server error"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        logger.info(f"Registration {registration.id} created.")

        transaction.on_commit(
            lambda: send_registration_webhook({
                "id": registration.id,
                "name": registration.name,
                "email": registration.email,
                "phone": registration.phone_whatsapp,
                "city": registration.city,
            })
        )

        return Response(
            RegistrationSerializer(registration).data,
            status=status.HTTP_201_CREATED
        )