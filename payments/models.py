from django.db import models


class Order(models.Model):

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("paid", "Paid"),
        ("failed", "Failed"),
    ]

    amount = models.DecimalField(max_digits=10, decimal_places=2)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending"
    )

    def __str__(self):
        return f"Order {self.id}"


class PaymentEvent(models.Model):

    transaction_id = models.CharField(
        max_length=100,
        unique=True
    )

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE
    )

    status = models.CharField(max_length=20)

    received_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.transaction_id