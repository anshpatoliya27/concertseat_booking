import uuid
from payments.models import Payment


def process_simulated_payment(booking, idempotency_key=None, simulate_failure=False):
    """
    Isolated simulated payment processor.
    Kept separate from real gateway integration so it can be swapped cleanly.
    """
    if simulate_failure:
        return Payment.objects.create(
            booking=booking,
            amount=booking.total_amount,
            status=Payment.Status.FAILED,
            provider_ref=f"SIM-FAIL-{uuid.uuid4().hex[:10].upper()}",
            failure_reason="Simulated card authorization declined.",
            idempotency_key=idempotency_key,
        )

    return Payment.objects.create(
        booking=booking,
        amount=booking.total_amount,
        status=Payment.Status.SUCCEEDED,
        provider_ref=f"SIM-PAY-{uuid.uuid4().hex[:10].upper()}",
        idempotency_key=idempotency_key,
    )
