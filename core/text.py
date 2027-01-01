"""Reading what people and exports write, and writing amounts back.

Every parser returns (value, problem). A blank or "unknown" cell gives (None, None): nobody said. Words that cannot be
read safely give (None, "why"), so an odd cell becomes a question for the person and never a "no".
"""
import hashlib
import re
import unicodedata
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

SYMBOLS = {"USD": "$", "CAD": "$", "AUD": "$", "NZD": "$", "SGD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "INR": "₹"}
BLANK = {"", "-", "--", "—", "–", "?", "n/a", "na", "null", "nan", "unknown", "not stated", "not specified", "tbd", "tba", "ask", "call",
         "call for price", "contact for price", "price on request", "upon request"}
STREET_WORDS = {"st": "street", "ave": "avenue", "av": "avenue", "rd": "road", "blvd": "boulevard", "dr": "drive", "ln": "lane", "pl": "place",
                "sq": "square", "ct": "court", "pkwy": "parkway", "ter": "terrace", "hwy": "highway", "str": "strasse",
                "n": "north", "s": "south", "e": "east", "w": "west"}
# The part after the marker must look like a unit, so 'Rue Ste Catherine' and 'Apartment Row' stay whole.
UNIT_TAIL = re.compile(r"(?:^|\s+)(?:#\s*|(?:apartment|apt|unit|suite|ste|flat)\b\.?\s*#?\s*)((?=[\w-]*\d)[^\W_][\w-]*|ph\w?|[^\W\d_]{1,2})\s*$", re.I)
COMMA_DECIMALS = ("bg", "ca", "cs", "da", "de", "el", "es", "et", "fi", "fr", "hr", "hu", "id", "it", "lt", "lv", "nb", "nl", "no", "pl", "pt", "ro", "ru", "sk",
                  "sl", "sr", "sv", "tr", "uk", "vi")
DATE_FORMATS = ("%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y")


def clean(value):
    """One line of text with no control characters, or None."""
    if value is None:
        return None
    text = "".join(" " if unicodedata.category(c) in ("Cc", "Zl", "Zp") else c for c in str(value))
    return re.sub(r"\s+", " ", text).strip() or None


def blank(value):
    text = clean(value)
    return text is None or text.casefold() in BLANK


def plain(text):
    """Lower case, accents removed."""
    text = str(text).casefold().replace("ß", "ss").replace("ø", "o").replace("æ", "ae").replace("ł", "l")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def make_id(*parts):
    """A contract id. Text that ASCII cannot carry, or that is too long, gets a short hash so two names never collide."""
    text = " ".join(str(p) for p in parts if p not in (None, ""))
    ascii_text = plain(text)
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    if len(slug) > 100 or not slug or any(c.isalnum() and not c.isascii() for c in ascii_text):
        slug = f"{slug[:80].strip('-')}-{short_hash(text)}".strip("-")
    return slug


def short_hash(*parts):
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode()).hexdigest()[:10]


def money_text(amount, currency):
    if amount is None:
        return "not stated"
    number = f"{amount:,.0f}" if float(amount).is_integer() else f"{amount:,.2f}"
    return f"{SYMBOLS[currency]}{number}" if currency in SYMBOLS else f"{currency} {number}"


# ---- matching ----------------------------------------------------------------

def unit_label(value):
    """'Apt #4B' -> '4B'."""
    text = clean(value)
    return text and (re.sub(r"^(?:(?:apartment|apt|unit|suite|ste|flat)\b\.?\s*)?#?\s*", "", text, flags=re.I) or None)


def unit_key(value):
    """'#014G', '14G' and 'Apt 14g' are one unit. '1-2' and '12' are not."""
    text = plain(unit_label(value) or "")
    text = re.sub(r"(?<=\d)[\s./-]+(?=\d)", "-", text)
    text = re.sub(r"[^\w-]|_|(?<!\d)-|-(?!\d)", "", text)
    return text.lstrip("0") or text


def split_address(address):
    """('12 Elm Street, Harbor City', '4B') from '12 Elm Street #4B, Harbor City'."""
    parts, unit = [p.strip() for p in clean(address).split(",")], None
    for i in range(min(2, len(parts))):
        found = UNIT_TAIL.search(parts[i])
        if found and unit is None:
            unit, parts[i] = found.group(1), parts[i][:found.start()].strip()
    return ", ".join(p for p in parts if p), unit


def address_key(address):
    """(street, words of the town, postal codes), spelled one way."""
    parts = split_address(address)[0].split(",")
    street, rest = parts[0], parts[1:]
    # '12, rue Cler' and 'The Willows, 5 Elm Road': the first part alone would match homes on other streets.
    if rest and (re.fullmatch(r"\s*\d+\s*\w?\s*", street) or not re.search(r"\d", street)):
        street, rest = f"{street} {rest[0]}", rest[1:]
    words = re.findall(r"[^\W_]+", plain(street))
    out = []
    for i, w in enumerate(words):
        if w == "st" and i + 1 < len(words) and (i == 0 or words[i - 1].isdigit()):
            w = "saint"     # 'St Marks Place', '12 St Marks Place'
        elif len(w) > 5 and w.endswith("str"):
            w += "asse"     # 'Lindenstr.' and 'Lindenstrasse'
        out.append(STREET_WORDS.get(w, w))
    codes = frozenset(w for part in rest for w in re.findall(r"[^\W_]+", plain(part)) if re.fullmatch(r"\d{4,}", w))
    town = frozenset(w for w in re.findall(r"[^\W_]+", plain(rest[0])) if len(w) > 2 and w not in codes) if rest else frozenset()
    return " ".join(out), town, codes


def same_address(a, b):
    """The same street line, and no town or postal code that contradicts. Unsure means different: two entries for one
    building can be joined later, but two homes merged into one cannot be told apart."""
    (street_a, town_a, codes_a), (street_b, town_b, codes_b) = address_key(a), address_key(b)
    return bool(street_a) and street_a == street_b and (not town_a or not town_b or town_a <= town_b or town_b <= town_a) \
        and (not codes_a or not codes_b or bool(codes_a & codes_b))


# ---- values --------------------------------------------------------------------

def number(value, locale="en-US"):
    """Reads 1250, '1,250.50', '1.250,50' and '1 250'. None when the text is not exactly one number.

    A lone separator with three digits after it is read the way the locale writes thousands: '1.250' is 1250 in German
    and 1.25 in English.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value if abs(value) < 1e12 else None     # also refuses NaN and infinity
    text = re.sub(r"(?<=\d)[\s\u00a0\u202f'](?=\d{3}(?!\d))", "", str(value).strip())
    if not re.fullmatch(r"\d+([.,]\d+)*", text) or len(text) > 20:
        return None
    marks = re.findall(r"[.,]", text)
    group, decimal = (".", ",") if locale.split("-")[0] in COMMA_DECIMALS and locale != "es-MX" else (",", ".")
    if len(set(marks)) == 2:
        group, decimal = marks[0], marks[-1]
        if marks.count(decimal) > 1:
            return None
    elif len(marks) > 1:
        group, decimal = marks[0], None
    elif marks and marks[0] == group and not re.fullmatch(r"\d{1,3}[.,]\d{3}", text):
        group, decimal = None, marks[0]     # '12,5' cannot be thousands anywhere
    whole = text.split(decimal)[0] if decimal else text
    if group and group in whole and not re.fullmatch(rf"\d{{1,3}}({re.escape(group)}\d{{3}})+", whole):
        return None
    text = text.replace(group, "") if group else text
    out = float(text.replace(decimal, ".") if decimal else text)
    return int(out) if out.is_integer() else out


def money(value, currency, locale="en-US"):
    if blank(value):
        return None, None
    if isinstance(value, (int, float)):
        out = number(value)
        return (out or None, None) if out is not None and out >= 0 else (None, f"{value!r} is not an amount")
    text = clean(value)
    low = plain(text)
    if re.search(r"(/|\bper\b|\bp\.?)\s*(w|wk|week|d|day|night|y|yr|year|annum|a)\b|\b(pw|pppw|weekly|yearly|annual(ly)?|nightly)\b", low):
        return None, f"{text!r} is not a monthly amount"
    others = [s for c, s in SYMBOLS.items() if s in text and s != SYMBOLS.get(currency)]
    codes = [c for c in re.findall(r"\b[A-Z]{3}\b", text) if c in {*SYMBOLS, "CHF", "SEK", "NOK", "DKK", "PLN", "CZK", "MXN", "BRL"} and c != currency]
    if others or codes:
        return None, f"{text!r} is not in {currency}"
    bare = re.sub(r"(/|\bper\b)?\s*\b(monthly|month|mo|mth|pcm|pm)\b\.?", "", low)
    bare = bare.replace(currency.lower(), "").replace(plain(SYMBOLS.get(currency, "")) or "\0", "").strip()
    thousand = re.fullmatch(r"([\d.,]+)\s*k", bare)
    amount = number(thousand.group(1), "en-US") if thousand else number(bare, locale)
    if amount is None:
        return None, f"{text!r} is not one amount"
    amount = round(amount * 1000) if thousand else amount
    # Exports write 0 for "no price". A rent of zero is never a fact worth keeping.
    return (amount, None) if amount else (None, None)


def fees(value, currency, locale="en-US"):
    """Like money, but a stated zero counts: 'no required fees' is an answer."""
    if number(value) == 0 or plain(clean(value) or "") in ("none", "no fees", "$0"):
        return 0, None
    return money(value, currency, locale)


def bedrooms(value):
    if blank(value):
        return None, None
    text = plain(clean(value))
    if re.fullmatch(r"(alcove |junior )?studio", text):
        return 0, None
    found = re.fullmatch(r"(\d+)(\.0)?\s*(-?\s*(br|bd|bed|beds|bedroom|bedrooms))?", text)
    return (int(found.group(1)), None) if found else (None, f"{clean(value)!r} is not a bedroom count")


def count(value, words, what, whole=False, locale="en-US"):
    if blank(value):
        return None, None
    out = number(value if isinstance(value, float) else re.sub(rf"\s*({words})\.?$", "", plain(clean(value))), locale)
    if out is None or whole and not float(out).is_integer():
        return None, f"{clean(value)!r} is not {what}"
    return int(out) if whole else out, None


MAX_AREA = 100_000      # anything larger is a reference number or a timestamp in the wrong column
SQFT, SQM = r"((sq\.?|square)\s*-?\s*(ft|feet|foot)\.?2?|ft2|sqft|sf)", r"((sq\.?|square)\s*(m|met(er|re)s?)|m2|sqm|qm)"


def area(value, unit, locale="en-US"):
    if blank(value) or isinstance(value, (int, float)) and value == 0 and not isinstance(value, bool):
        return None, None       # exports write 0 for "not known"
    if isinstance(value, float):
        return (value, None) if number(value) and 0 < value <= MAX_AREA else (None, f"{value!r} is not a floor area")
    text = plain(clean(value)).replace("²", "2")
    said = "sqm" if re.search(rf"{SQM}\b", text) else "sqft" if re.search(r"ft|feet|foot|sf\b", text) else unit
    if said != unit:
        return None, f"{clean(value)!r} is not in {unit}"
    out = number(re.sub(rf"\s*({SQFT}|{SQM})\.?$", "", text), locale)
    if out == 0:
        return None, None
    return (out, None) if out and out <= MAX_AREA else (None, f"{clean(value)!r} is not a floor area")


def lease_months(value):
    if blank(value):
        return None, None
    found = None if isinstance(value, bool) else re.fullmatch(r"(\d+)(?:\.0+)?\s*-?\s*(months?|mos?|mths?|monate?|years?|yrs?|jahre?)?\.?(\s+(lease|term))?", plain(clean(value)))
    months = int(found[1]) * (12 if (found[2] or "")[:1] in ("y", "j") else 1) if found else 0
    return (months, None) if 0 < months <= 600 else (None, f"{clean(value)!r} is not a lease length")


LOOSE = (r"\d\s*(-|–|—|to|or|and|bis|/|&|\+)\s*\d|\d,\s+\d|\d[\w\s.]*\+|[~±<>≤≥]|\d\s*-?ish\b|\b(about|approx(imately)?|around|circa|ca|c|est|estimated|roughly|nearly|almost|up to|from|at least|at most|over|under"
         r"|minimum|maximum|min|max|or more|or less|or so|or longer|starting|etwa|rund|ungefahr|mind|mindestens|ab)\b")
LOOSE_LEASE = LOOSE + r"|\b(flexible|negotiable|month[- ]to[- ]month|short[- ]term|long[- ]term|varies|various|open[- ]ended|unlimited|unbefristet)\b"


def loose_words(value, lease=False):
    """The words themselves when they say something real without naming one number: a range, 'about', 'flexible'. Otherwise None."""
    text = clean(value) if isinstance(value, str) else None
    if not text or re.match(r"-\s*\d", text) or re.search(r"\d{4}-\d\d-\d\d|\d{1,2}[/.]\d{1,2}[/.]\d{2,4}", text):
        return None     # a negative number or a date is a mistake, not a range
    return text if re.search(LOOSE_LEASE if lease else LOOSE, plain(text)) else None


def day(value, locale="en-US"):
    """An ISO date. Slashes follow the city's locale; a date with no year is left as a question."""
    if isinstance(value, (date, datetime)):
        return value.isoformat()[:10], None
    if blank(value):
        return None, None
    text = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", clean(value))
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}\S*)?", text):
        formats, text = ("%Y-%m-%d",), text[:10]
    elif re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", text):
        formats = ("%m/%d/%Y",) if locale.endswith("US") else ("%d/%m/%Y",)
    elif re.fullmatch(r"\d{1,2}\.\d{1,2}\.\d{4}", text):
        formats = ("%d.%m.%Y",)
    else:
        formats = DATE_FORMATS
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt).date().isoformat(), None
        except ValueError:
            pass
    return None, f"{clean(value)!r} is not a full date"


def availability(value, locale="en-US"):
    if re.fullmatch(r"(available )?(now|immediately|immediate|today|vacant)", plain(clean(value) or "")):
        return "now", None
    return day(value, locale)


def moment(value, timezone, locale="en-US"):
    """A timestamp with an offset. Times without one are read in the city's timezone; a bare date means its start,
    so a listing is never made to look fresher than the export says."""
    if blank(value):
        return None, None
    text = clean(value)
    try:
        out = datetime.fromisoformat(text)
    except ValueError:
        iso, problem = day(text, locale)
        if problem:
            return None, problem
        out = datetime.fromisoformat(iso)
    out = out if out.tzinfo else out.replace(tzinfo=ZoneInfo(timezone))
    return out.isoformat(timespec="seconds"), None


def url(value):
    if blank(value):
        return None, None
    text = clean(value)
    return (text, None) if re.fullmatch(r"https://[^\s/]+\S*", text) else (None, f"{text!r} is not an https link")


YES, NO = {"yes", "y", "true", "1"}, {"no", "n", "false", "0", "none"}
SIGHTS = r"(skyline|river|water|city|park|harbou?r|sea|ocean|lake|bridge)"
# (pattern, meaning). A cell that matches two meanings, or a pattern whose meaning is None, is left as a question.
FEATURES = {
    "outdoor": ((r"\b(shared|common|communal|roof ?(deck|top)?|rooftop|courtyard)\b", "shared"), (r"\bprivate\b|\bbalcon|(?<!roof )(?<!shared )(?<!common )(?<!communal )\b(terrace|patio|loggia)\b", "private")),
    "laundry": ((r"hook ?-?ups?|connection", None), (r"\bin[ -_]?(the[ -])?(unit|home|apartment)\b|^w/?d$", "in_unit"),
                (r"\b(in|on)[ -]?(the[ -])?(building|site|premises)\b|\b(shared|communal|basement)\b|\blaundry room\b", "building")),
    "view": ((rf"^{SIGHTS}((,| and|/| &)? ?{SIGHTS})*( views?)?$", "yes"),),
    "elevator": (), "step_free": (), "dishwasher": (),
    "pets": ((r"\b(only|small|limit\w*|restrict\w*|case|approval|weight)\b", "limited"), (r"^(pets? )?(allowed|ok|okay|welcome|friendly)$|^pet[ -]friendly$", "allowed")),
    "furnished": ((r"^(part\w*|semi)[ -]?furnished$", "partly"), (r"^unfurnished$", "no"), (r"^(fully )?furnished$", "yes")),
    "cooling": ((r"heat|vacuum", None), (r"^central( air( conditioning)?| ac| a/c| cooling)?$", "central"),
                (r"\b(window|wall|split|mini-split)( unit| ac| a/c)?s?$|^ac units?$", "unit")),
    "parking": ((r"\bstreet\b|\bbikes?\b", None), (r"\b(included|free)\b", "included"), (r"\b(available|extra|fee|paid|garage|rent)\b", "available")),
}
UNSURE = r"\b(some|select|certain|or|optional|possible|possibly|may|varies|nearby|except|soon|planned|no|not|without|none|never)\b"
PLAIN_YES = {"view": "yes", "elevator": "yes", "step_free": "yes", "dishwasher": "yes", "furnished": "yes", "pets": "allowed"}
PLAIN_NO = {"view": "no", "elevator": "no", "step_free": "no", "dishwasher": "no", "furnished": "no", "pets": "not_allowed",
            "outdoor": "none", "laundry": "none", "cooling": "none", "parking": "none"}


def feature(name, value, allowed):
    """A bare 'yes' is only used where it has one meaning: 'laundry: yes' does not say where the laundry is."""
    if blank(value):
        return None, None
    text = plain(clean(value))
    if text.replace(" ", "_").replace("-", "_") in allowed:
        return text.replace(" ", "_").replace("-", "_"), None
    if text in NO or re.fullmatch(r"(no|not) (pets|pets allowed|allowed|outdoor space|laundry|parking|view|elevator|dishwasher|ac|cooling)", text):
        return PLAIN_NO[name], None
    if text in YES and name in PLAIN_YES:
        return PLAIN_YES[name], None
    if not re.search(UNSURE, text):     # 'no balcony' must not read as a balcony, nor 'some units' as this one
        meanings = {meaning for pattern, meaning in FEATURES[name] if re.search(pattern, text)}
        if len(meanings) == 1 and None not in meanings:
            return meanings.pop(), None
    return None, f"{clean(value)!r} does not settle {name.replace('_', ' ')}"


# ---- time ------------------------------------------------------------------------

def aware(now):
    if now.tzinfo is None:
        raise ValueError("now must carry a timezone")
    return now


def stamp(now, city):
    return aware(now).astimezone(ZoneInfo(city["timezone"])).isoformat(timespec="seconds")


def local_day(now, city):
    return aware(now).astimezone(ZoneInfo(city["timezone"])).date()


def city_date(iso, zone):
    """The calendar day of a timestamp where the home is, whatever offset it was written with."""
    return datetime.fromisoformat(iso).astimezone(ZoneInfo(zone)).date().isoformat()


def days_between(earlier, later):
    """Whole days, never negative. Both are timestamps or datetimes."""
    a, b = (datetime.fromisoformat(x) if isinstance(x, str) else x for x in (earlier, later))
    return max(0, (b - a) // timedelta(days=1))
