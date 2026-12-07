"""Conservative result evidence; never infer cancellation from missing payout."""
import re

def classify(plain, kimarite):
    candidates = [x for x in ('開催中止','レース中止','中止となりました','不成立') if x in plain]
    return {'status': 'result' if kimarite else 'unresolved',
            'cancellation_text_candidates': candidates,
            'missing_reason': None if kimarite else ('cancellation_candidate_unverified' if candidates else 'kimarite_value_not_found')}

def pending_keys(expected, confirmed):
    """Only retry missing keys; callers must validate evidence before confirming."""
    return sorted(set(expected) - set(confirmed))
