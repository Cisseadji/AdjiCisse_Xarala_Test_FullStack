import logging
import time
import requests
from django.conf import settings

logger = logging.getLogger(__name__)


def send_registration_webhook(data):

    retries = 3

    for attempt in range(1, retries + 1):

        try:
            response = requests.post(
                settings.REGISTRATION_WEBHOOK_URL,
                json=data,
                timeout=5
            )
            response.raise_for_status()

            logger.info("Webhook sent successfully.")
            return True

        except requests.RequestException as e:

            logger.warning(
                f"Webhook attempt {attempt}/{retries} failed: {str(e)}"
            )

            if attempt < retries:
                time.sleep(2 ** attempt)  # backoff exponentiel

    logger.error("Webhook failed after retries.")
    return False