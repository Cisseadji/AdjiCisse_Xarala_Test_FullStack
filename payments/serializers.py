from rest_framework import serializers

class PaymentWebhookSerializer(serializers.Serializer):

    transaction_id = serializers.CharField()

    order_id = serializers.IntegerField()

    status = serializers.ChoiceField(
    choices=["success", "failed"]
)

    amount = serializers.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    signature = serializers.CharField()

    timestamp = serializers.DateTimeField()