def overlap_minutes(start_a, end_a, start_b, end_b):
    return max(0, min(end_a, end_b) - start_b)
