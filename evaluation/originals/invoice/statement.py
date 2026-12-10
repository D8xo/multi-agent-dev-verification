from meter import billable_units


def invoice_units(usage, carry):
    return carry + billable_units(usage)
