"""Privacy guard: refuse a prompt that looks like it carries private household data before it goes to an outside AI provider.
Generic patterns only (addresses, network details, health and money words). Household names are NOT in this repo: the owner lists them in the
`guard_words` option. stdlib only. check() returns None when the text may go, or a short reason code (never the matched text)."""
import re

_IPV4 = re.compile(r'(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])')
_IPV6 = re.compile(r'(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{1,4}:){4,7}[0-9A-Fa-f]{1,4}(?![0-9A-Fa-f:])')
_MAC = re.compile(r'(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f])')
_EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
_POSTCODE = re.compile(r'\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b')                      # UK postcode, upper case as written on mail
_STREET = re.compile(r'\b\d{1,4}[A-Za-z]?\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s+(?:Street|Road|Avenue|Lane|Close|Drive|Way|Crescent|Gardens|Court|Terrace|Place)\b')
_HEALTH = re.compile(r'\b(?:diagnos\w*|prescription|prescribed|medication|symptoms?|blood pressure|blood test|my doctor|my gp|therapy|therapist|'
                     r'mental health|diabet\w*|cancer|chemo\w*|pregnan\w*|nhs number|medical record)\b', re.I)
_MONEY = re.compile(r'\b(?:bank account|account number|sort code|iban|credit card|card number|cvv|mortgage|my salary|my wages|payslip|overdraft|'
                    r'my balance|national insurance|tax code|my debt|my savings)\b|\b\d{2}-\d{2}-\d{2}\b|\b\d{8}\b(?=.*\b(?:account|sort)\b)', re.I)


def _words(raw):
    """The `guard_words` option: a list, or a comma/newline separated string -> lower case words of 3+ characters."""
    if isinstance(raw, str):
        raw = re.split(r'[,\n]', raw)
    return [w.strip().lower() for w in (raw or []) if isinstance(w, str) and len(w.strip()) >= 3]


def check(text, words=None):
    """-> None (allowed) or a reason code: network, email, address, health, money or name."""
    if not isinstance(text, str):
        return None
    if _IPV4.search(text) or _IPV6.search(text) or _MAC.search(text):
        return 'network'
    if _EMAIL.search(text):
        return 'email'
    if _POSTCODE.search(text) or _STREET.search(text):
        return 'address'
    if _HEALTH.search(text):
        return 'health'
    if _MONEY.search(text):
        return 'money'
    low = text.lower()
    for w in _words(words):
        if re.search(r'(?<![a-z0-9])' + re.escape(w) + r'(?![a-z0-9])', low):
            return 'name'
    return None
