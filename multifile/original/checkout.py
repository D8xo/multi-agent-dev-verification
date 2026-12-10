from shipping import shipping_fee


def order_total(subtotal):
    return subtotal + shipping_fee(subtotal)
