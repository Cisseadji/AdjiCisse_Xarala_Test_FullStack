import re
from rest_framework import serializers
from .models import Registration


class RegistrationSerializer(serializers.ModelSerializer):

    class Meta:
        model = Registration
        fields = "__all__"

        extra_kwargs = {
            "email": {"validators": []},
            "phone_whatsapp": {"validators": []},
        }

    def validate_email(self, value):
        return value.lower().strip()

    def validate_phone_whatsapp(self, value):
        pattern = r"^\+[1-9]\d{7,14}$"

        if not re.match(pattern, value):
            raise serializers.ValidationError(
                "Invalid international phone number."
            )

        return value