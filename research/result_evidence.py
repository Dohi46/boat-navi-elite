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

from html.parser import HTMLParser

class _CancellationHeading(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = None
        self.confirmed = False
    def handle_starttag(self, tag, attrs):
        if tag == 'h3' and 'title12_title' in dict(attrs).get('class', '').split():
            self.parts = []
    def handle_data(self, data):
        if self.parts is not None:
            self.parts.append(data)
    def handle_endtag(self, tag):
        if tag == 'h3' and self.parts is not None:
            self.confirmed |= ''.join(self.parts).strip() == 'レース中止'
            self.parts = None

def classify_official_html(raw, plain, kimarite, http):
    row = classify(plain, kimarite)
    if http == 200 and not kimarite:
        parser = _CancellationHeading()
        parser.feed(raw)
        if parser.confirmed:
            row.update(status='cancelled', missing_reason=None,
                       cancellation_evidence='h3.title12_title:レース中止')
    return row
