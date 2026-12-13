from decimal import ROUND_HALF_UP, Decimal


def line_total(variant, quantity: int) -> Decimal:
    return (variant.price * quantity).quantize(Decimal("0.01"))


def cart_subtotal(items) -> Decimal:
    return sum((line_total(item.variant, item.quantity) for item in items), Decimal("0.00"))


def discount_percentage(regular_price: Decimal, promotional_price: Decimal) -> Decimal:
    return ((regular_price - promotional_price) * Decimal("100") / regular_price).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
