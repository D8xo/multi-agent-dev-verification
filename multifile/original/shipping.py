def shipping_fee(subtotal):
    if subtotal == 0 or subtotal >= 5000:
        return 0
    return 600
