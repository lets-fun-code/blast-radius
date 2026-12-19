def get_rate(region):
    return 0.18 if region == "IN" else 0.10


def calculate_tax(amount, region):
    return amount * get_rate(region)