"""Availability evidence only. Never feed this page into a predictor."""
import re


def inspect_page(html, received, cutoff):
    if received.utcoffset() is None or cutoff.utcoffset() is None:
        raise ValueError('timezone required')
    block = html.partition('水面気象情報')[2].partition('weather1_corner')[0]
    def find(pattern):
        match = re.search(pattern, block)
        return match.group(1) if match else None
    return dict(received=received.isoformat(), observed_at=None,
                before_cutoff=received < cutoff, prediction_allowed=False,
                reference=find(r'(\d+R)時点'), wind_css=find(r'\bis-wind(\d+)\b'),
                speed_mps=find(r'風速</span>\s*<span[^>]*>(\d+)m<'),
                wave_cm=find(r'波高</span>\s*<span[^>]*>(\d+)cm<'))
