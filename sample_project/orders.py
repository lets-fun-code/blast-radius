from billing.tax import calculate_tax


def send_invoice(amount, region):
    tax = calculate_tax(amount, region)
    print(f"Invoice total: {amount + tax}")


def process_order(amount, region):
    tax = calculate_tax(amount, region)
    send_invoice(amount, region)
    return amount + tax