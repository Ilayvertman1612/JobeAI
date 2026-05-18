"""
Shared display helpers for JobeAI dashboard pages.

All functions are pure (no Streamlit calls) so they can be
imported anywhere without side-effects.
"""

_FLAG_MAP: dict[str, str] = {
    "US": "🇺🇸", "GB": "🇬🇧", "CA": "🇨🇦", "AU": "🇦🇺",
    "DE": "🇩🇪", "FR": "🇫🇷", "NL": "🇳🇱", "BE": "🇧🇪",
    "AT": "🇦🇹", "CH": "🇨🇭", "IT": "🇮🇹", "PL": "🇵🇱",
    "SE": "🇸🇪", "NZ": "🇳🇿", "SG": "🇸🇬", "IN": "🇮🇳",
    "BR": "🇧🇷", "MX": "🇲🇽", "ZA": "🇿🇦", "JP": "🇯🇵",
    "ES": "🇪🇸", "PT": "🇵🇹", "IL": "🇮🇱", "AE": "🇦🇪",
    "HK": "🇭🇰", "KR": "🇰🇷", "TW": "🇹🇼", "NG": "🇳🇬",
    "REMOTE": "🌐",
}


def get_flag(country_code: str) -> str:
    """Return the flag emoji for a given ISO 2-letter country code."""
    if not country_code:
        return "🌐"
    return _FLAG_MAP.get(str(country_code).upper(), "🏳️")


def strip_html(text: str, max_length: int = 200) -> str:
    """Strip all HTML tags and entities from text, truncate to max_length."""
    if not text:
        return ""

    import re
    import html

    text = str(text)

    # Decode entities FIRST so &lt;div&gt; becomes <div> before tag-stripping
    text = html.unescape(text)

    # Remove script and style blocks entirely
    text = re.sub(
        r'<(script|style)[^>]*>.*?</(script|style)>',
        ' ', text, flags=re.DOTALL | re.IGNORECASE
    )

    # Replace block elements with spaces for readability
    text = re.sub(
        r'<(br|p|div|li|tr|h[1-6])[^>]*>',
        ' ', text, flags=re.IGNORECASE
    )

    # Remove ALL remaining HTML tags
    text = re.sub(r'<[^>]+>', '', text)

    # Second pass: catch any entities that were nested inside decoded tags
    text = html.unescape(text)

    # Clean up whitespace
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n\s*\n', '\n', text)
    text = text.strip()

    # Truncate cleanly at word boundary
    if len(text) > max_length:
        text = text[:max_length]
        last_space = text.rfind(' ')
        if last_space > max_length * 0.8:
            text = text[:last_space]
        text = text.rstrip('.,;:') + '...'

    return text if text else "No description available"
