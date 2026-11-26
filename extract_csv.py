import csv
import argparse
import datetime
import os
import sys
import logging
import re

# ==========================================
# 1. Configure Logging to avoid silent failures and route messages to stderr
# ==========================================
logging.basicConfig(
    level=logging.INFO,
    format='%(levelname)s: %(message)s',
    handlers=[logging.StreamHandler(sys.stderr)]
)


# ==========================================
# 2. Data Access Layer: Encoding and Dialect Detection
# ==========================================
def get_file_encoding(file_path):
    """Attempt to read the file with different encodings to avoid UnicodeDecodeError."""
    encodings = ['utf-8', 'utf-8-sig', 'cp1252', 'latin-1']
    for enc in encodings:
        try:
            with open(file_path, 'r', encoding=enc) as f:
                f.read(1024)  # Read a small sample to verify encoding
            return enc
        except UnicodeDecodeError:
            continue
    logging.error("Failed to determine file encoding. Please check the input file.")
    sys.exit(1)


def sniff_dialect(file_path, encoding):
    """Use csv.Sniffer to detect the delimiter used (comma, semicolon, tab, etc.)."""
    with open(file_path, 'r', encoding=encoding) as f:
        sample = f.read(2048)

    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=',;\t|')
        has_header = csv.Sniffer().has_header(sample)
        return dialect, has_header
    except csv.Error:
        logging.warning("Could not auto-detect delimiter. Falling back to comma ',' as default.")
        return csv.excel, True  # Default fallback


# ==========================================
# 3. Standardization Layer: Unify dates, times, numbers, phones and text
# ==========================================
# Every normalizer returns the canonical string, or None when the value does
# not match the requested format (the original value is then left untouched).
NORMALIZE_TYPES = (
    'auto', 'number', 'integer', 'date', 'time', 'datetime',
    'phone', 'email', 'boolean', 'text', 'arabic', 'lower', 'upper', 'title',
)

# Arabic-Indic and Eastern Arabic-Indic digits, plus the Arabic decimal and
# thousands separators, all mapped to their ASCII equivalents.
DIGIT_TRANSLATION = str.maketrans(
    '٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬',
    '01234567890123456789.,',
)

# Zero-width characters and the Arabic tatweel carry no meaning in data values.
ZERO_WIDTH_TRANSLATION = str.maketrans(
    '', '', '\u200b\u200c\u200d\u200e\u200f\u2060\ufeff\u0640',
)

ARABIC_DIACRITICS = re.compile('[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed]')

CURRENCY_SYMBOLS = '$€£¥₪₹₽₺₴₦₱﷼'
CURRENCY_WORDS = (
    'usd', 'eur', 'gbp', 'sar', 'aed', 'egp', 'kwd', 'qar', 'omr', 'bhd',
    'jod', 'dzd', 'mad', 'tnd', 'lyd', 'iqd', 'try', 'inr',
    'ريال', 'دولار', 'درهم', 'جنيه', 'دينار', 'يورو', 'ليرة', 'شيكل', 'ر.س',
)

MONTH_NAMES = {
    'jan': 1, 'january': 1, 'يناير': 1, 'كانون الثاني': 1,
    'feb': 2, 'february': 2, 'فبراير': 2, 'شباط': 2,
    'mar': 3, 'march': 3, 'مارس': 3, 'آذار': 3,
    'apr': 4, 'april': 4, 'أبريل': 4, 'ابريل': 4, 'نيسان': 4,
    'may': 5, 'مايو': 5, 'أيار': 5, 'ايار': 5,
    'jun': 6, 'june': 6, 'يونيو': 6, 'حزيران': 6,
    'jul': 7, 'july': 7, 'يوليو': 7, 'تموز': 7,
    'aug': 8, 'august': 8, 'أغسطس': 8, 'اغسطس': 8, 'آب': 8,
    'sep': 9, 'sept': 9, 'september': 9, 'سبتمبر': 9, 'أيلول': 9, 'ايلول': 9,
    'oct': 10, 'october': 10, 'أكتوبر': 10, 'اكتوبر': 10, 'تشرين الأول': 10, 'تشرين الاول': 10,
    'nov': 11, 'november': 11, 'نوفمبر': 11, 'تشرين الثاني': 11,
    'dec': 12, 'december': 12, 'ديسمبر': 12, 'كانون الأول': 12, 'كانون الاول': 12,
}

TRUE_VALUES = {'1', 'true', 't', 'yes', 'y', 'on', 'نعم', 'صح', 'صحيح', 'أجل', 'اجل', 'فعال', 'نشط', 'مفعل'}
FALSE_VALUES = {'0', 'false', 'f', 'no', 'n', 'off', 'لا', 'خطأ', 'خطا', 'غير صحيح', 'معطل', 'غير فعال', 'غير مفعل', 'غير نشط'}

EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def _clean_text(value):
    """Remove invisible characters, collapse whitespace and trim."""
    text = value.translate(ZERO_WIDTH_TRANSLATION)
    return re.sub(r'\s+', ' ', text).strip()


def normalize_number(value, integer_only=False):
    """Canonical decimal number: no currency, no thousands separators, '.' decimal mark."""
    text = value.translate(DIGIT_TRANSLATION).translate(ZERO_WIDTH_TRANSLATION).strip()
    if not text:
        return None
    text = text.replace('\u00a0', ' ').replace('\u202f', ' ')

    negative = False
    if text.startswith('(') and text.endswith(')'):
        negative = True
        text = text[1:-1].strip()

    text = text.replace('%', '').replace('٪', '')
    for word in CURRENCY_WORDS:
        text = re.sub(re.escape(word), '', text, flags=re.IGNORECASE)
    text = ''.join(ch for ch in text if ch not in CURRENCY_SYMBOLS)
    text = text.replace(' ', '')

    if text.startswith('-'):
        negative = not negative
        text = text[1:]
    elif text.startswith('+'):
        text = text[1:]
    if not text:
        return None

    if ',' in text and '.' in text:
        if text.rfind(',') > text.rfind('.'):
            text = text.replace('.', '').replace(',', '.')
        else:
            text = text.replace(',', '')
    elif ',' in text:
        parts = text.split(',')
        if len(parts) == 2 and len(parts[1]) != 3:
            text = text.replace(',', '.')
        else:
            text = text.replace(',', '')

    if text.count('.') > 1:
        groups = text.split('.')
        if all(len(group) == 3 for group in groups[1:]):
            text = ''.join(groups)
        else:
            return None

    if not re.match(r'^\d+(?:\.\d+)?$', text):
        return None

    integer_part, _, fraction = text.partition('.')
    integer_part = integer_part.lstrip('0') or '0'
    fraction = fraction.rstrip('0')

    if integer_only:
        if fraction:
            return None
        result = integer_part
    else:
        result = integer_part + ('.' + fraction if fraction else '')

    if negative and result != '0':
        result = '-' + result
    return result


def _expand_year(year):
    """Expand a 2-digit year the way strptime does (00-68 => 2000s)."""
    if year >= 100:
        return year
    return 2000 + year if year <= 68 else 1900 + year


def _normalize_month_token(text):
    text = text.translate(ZERO_WIDTH_TRANSLATION)
    text = ARABIC_DIACRITICS.sub('', text)
    text = text.replace('.', ' ').strip().lower()
    return re.sub(r'\s+', ' ', text)


def _parse_month_date(text):
    """Parse '5 March 2024', 'March 5, 2024' or '5 مارس 2024'. Returns (y, m, d)."""
    lowered = _normalize_month_token(text)
    month = None
    for name in sorted(MONTH_NAMES, key=len, reverse=True):
        pattern = r'(?<![a-z\u0600-\u06ff])' + re.escape(name) + r'(?![a-z\u0600-\u06ff])'
        if re.search(pattern, lowered):
            month = MONTH_NAMES[name]
            lowered = re.sub(pattern, ' ', lowered)
            break
    if month is None:
        return None

    numbers = re.findall(r'\d+', lowered)
    if len(numbers) != 2:
        return None
    if len(numbers[0]) == 4:
        year, day = int(numbers[0]), int(numbers[1])
    elif len(numbers[0]) <= 2:
        day, year = int(numbers[0]), int(numbers[1])
    else:
        return None
    return _expand_year(year), month, day


def parse_date(text, date_order='dmy'):
    """Parse a date and return a datetime.date, or None when it does not match."""
    cleaned = text.translate(DIGIT_TRANSLATION).translate(ZERO_WIDTH_TRANSLATION).strip()
    cleaned = re.sub(r'\s+', ' ', cleaned)
    if not cleaned:
        return None

    match = re.match(r'^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$', cleaned)
    if match:
        year, month, day = (int(part) for part in match.groups())
    else:
        match = re.match(r'^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})$', cleaned)
        if match:
            first, second, year = (int(part) for part in match.groups())
            if date_order == 'mdy':
                month, day = first, second
            else:
                day, month = first, second
        else:
            parsed = _parse_month_date(cleaned)
            if parsed is None:
                return None
            year, month, day = parsed

    try:
        return datetime.date(year, month, day)
    except ValueError:
        return None


def normalize_date(value, date_order='dmy'):
    """Canonical ISO date: YYYY-MM-DD."""
    parsed = parse_date(value, date_order)
    return parsed.isoformat() if parsed else None


def _looks_like_time(text):
    """Guard used for auto-detection so plain 3-4 digit numbers stay numbers."""
    cleaned = text.translate(DIGIT_TRANSLATION).strip()
    if re.search(r'\d\s*[:.]\s*\d', cleaned):
        return True
    return bool(re.search(r'\d\s*(?:am|pm|a\.m\.|p\.m\.|ص|م)\s*$', cleaned, re.IGNORECASE))


def parse_time(text):
    """Parse a time of day and return canonical 'HH:MM:SS', or None."""
    cleaned = text.translate(DIGIT_TRANSLATION).translate(ZERO_WIDTH_TRANSLATION).strip().lower()
    cleaned = re.sub(r'\s+', ' ', cleaned)
    if not cleaned:
        return None

    meridiem = None
    pm_match = re.search(r'(?:^|[\s\d])(مساءً|مساء|م|pm|p\.m\.)$', cleaned)
    am_match = re.search(r'(?:^|[\s\d])(صباحاً|صباحا|صباح|ص|am|a\.m\.)$', cleaned)
    if pm_match:
        meridiem = 'pm'
        cleaned = cleaned[:pm_match.start(1)].strip()
    elif am_match:
        meridiem = 'am'
        cleaned = cleaned[:am_match.start(1)].strip()

    match = re.match(r'^(\d{1,2}):(\d{1,2})(?::(\d{1,2})(?:\.\d+)?)?$', cleaned)
    if match:
        hour, minute = int(match.group(1)), int(match.group(2))
        second = int(match.group(3) or 0)
    else:
        match = re.match(r'^(\d{1,2})\.(\d{2})$', cleaned)
        if match:
            hour, minute, second = int(match.group(1)), int(match.group(2)), 0
        else:
            # Compact form such as "1430" is only accepted for an explicit time column.
            match = re.match(r'^(\d{3,4})$', cleaned)
            if not match:
                return None
            digits = match.group(1)
            hour, minute, second = int(digits[:-2]), int(digits[-2:]), 0

    if meridiem:
        if not 1 <= hour <= 12:
            return None
        if meridiem == 'pm' and hour != 12:
            hour += 12
        elif meridiem == 'am' and hour == 12:
            hour = 0

    if not (0 <= hour <= 23 and 0 <= minute <= 59 and 0 <= second <= 59):
        return None
    return '%02d:%02d:%02d' % (hour, minute, second)


def normalize_time(value):
    return parse_time(value)


def normalize_datetime(value, date_order='dmy'):
    """Canonical ISO date-time: YYYY-MM-DDTHH:MM:SS."""
    cleaned = value.translate(DIGIT_TRANSLATION).translate(ZERO_WIDTH_TRANSLATION).strip()
    cleaned = re.sub(r'\s+', ' ', cleaned)
    if not cleaned:
        return None

    date_only = parse_date(cleaned, date_order)
    if date_only is not None:
        return date_only.isoformat() + 'T00:00:00'

    for index in range(len(cleaned) - 1, 0, -1):
        if cleaned[index] in ' T':
            parsed_date = parse_date(cleaned[:index], date_order)
            if parsed_date is None:
                continue
            parsed_time = parse_time(cleaned[index + 1:])
            if parsed_time is not None:
                return parsed_date.isoformat() + 'T' + parsed_time
    return None


def normalize_phone(value, country_code=''):
    """Canonical phone: digits only, or E.164 (+CC...) when a country code is known."""
    cleaned = value.translate(DIGIT_TRANSLATION).translate(ZERO_WIDTH_TRANSLATION).strip()
    if not cleaned:
        return None
    cleaned = re.split(r'(?i)\s*(?:ext\.?|x|تحويلة|داخلي|فرعي)\s*[:.]?\s*\d+\s*$', cleaned)[0]

    has_plus = cleaned.lstrip().startswith('+')
    digits = re.sub(r'\D', '', cleaned)
    if not digits:
        return None

    international = has_plus or digits.startswith('00')
    if digits.startswith('00'):
        digits = digits[2:]

    country = re.sub(r'\D', '', country_code or '')
    if country and not international:
        if digits.startswith(country) and len(digits) >= len(country) + 6:
            pass
        elif digits.startswith('0'):
            digits = country + digits[1:]
        else:
            digits = country + digits

    if not 7 <= len(digits) <= 15:
        return None
    if international or country:
        return '+' + digits
    return digits


def normalize_email(value):
    text = value.translate(ZERO_WIDTH_TRANSLATION).strip().lower()
    return text if EMAIL_RE.match(text) else None


def normalize_boolean(value):
    text = value.translate(DIGIT_TRANSLATION).translate(ZERO_WIDTH_TRANSLATION).strip().lower()
    text = re.sub(r'\s+', ' ', text)
    if text in TRUE_VALUES:
        return 'true'
    if text in FALSE_VALUES:
        return 'false'
    return None


def normalize_text(value):
    return _clean_text(value) or None


def normalize_arabic(value):
    """Arabic text cleanup: drop diacritics and tatweel, unify alef and alef maqsura."""
    text = _clean_text(value)
    if not text:
        return None
    text = ARABIC_DIACRITICS.sub('', text)
    text = re.sub(r'[أإآٱ]', 'ا', text)
    return text.replace('ى', 'ي')


def normalize_case(value, mode):
    text = _clean_text(value)
    if not text:
        return None
    if mode == 'lower':
        return text.lower()
    if mode == 'upper':
        return text.upper()
    return text.title()


def normalize_value(value, kind, date_order='dmy', phone_country=''):
    """Apply one normalization rule to a single value; None means 'leave unchanged'."""
    if value is None:
        return None
    text = value if isinstance(value, str) else str(value)
    if kind == 'number':
        return normalize_number(text)
    if kind == 'integer':
        return normalize_number(text, integer_only=True)
    if kind == 'date':
        return normalize_date(text, date_order)
    if kind == 'time':
        return normalize_time(text)
    if kind == 'datetime':
        return normalize_datetime(text, date_order)
    if kind == 'phone':
        return normalize_phone(text, phone_country)
    if kind == 'email':
        return normalize_email(text)
    if kind == 'boolean':
        return normalize_boolean(text)
    if kind == 'text':
        return normalize_text(text)
    if kind == 'arabic':
        return normalize_arabic(text)
    if kind in ('lower', 'upper', 'title'):
        return normalize_case(text, kind)
    return None


def _looks_like_phone(text):
    translated = text.translate(DIGIT_TRANSLATION).strip()
    digits = re.sub(r'\D', '', translated)
    if not 9 <= len(digits) <= 15:
        return False
    return (
        translated.startswith('+')
        or translated.startswith('0')
        or bool(re.search(r'[()\-\s.]', translated))
    )


def infer_type(values, date_order='dmy', phone_country=''):
    """Guess the best normalization type for a column from sample values."""
    sample = [value for value in values if isinstance(value, str) and value.strip()]
    if not sample:
        return 'text'

    checks = (
        ('date', lambda value: parse_date(value, date_order) is not None),
        ('datetime', lambda value: normalize_datetime(value, date_order) is not None),
        ('time', lambda value: _looks_like_time(value) and parse_time(value) is not None),
        ('email', lambda value: normalize_email(value) is not None),
        ('phone', lambda value: _looks_like_phone(value) and normalize_phone(value, phone_country) is not None),
        ('number', lambda value: normalize_number(value) is not None),
        ('boolean', lambda value: normalize_boolean(value) is not None),
    )
    for kind, check in checks:
        if all(check(value) for value in sample):
            return kind
    return 'text'


def parse_normalize_spec(spec):
    """Parse '-n' rules: 'col=type', bare 'col' (auto), or '*=auto'."""
    if not spec:
        return {}
    rules = {}
    for item in spec.split(','):
        item = item.strip()
        if not item:
            continue
        column, separator, kind = item.partition('=')
        column = column.strip()
        kind = kind.strip().lower() if separator else 'auto'
        if not column:
            logging.error("Invalid normalization rule '%s': missing column name." % item)
            sys.exit(2)
        if kind not in NORMALIZE_TYPES:
            logging.error(
                "Unknown normalization type '%s' in rule '%s'. Valid types: %s"
                % (kind, item, ', '.join(NORMALIZE_TYPES))
            )
            sys.exit(2)
        rules[column] = kind
    return rules


def read_raw_rows(input_path, encoding, dialect, limit):
    """Read a few raw rows (no header assumptions) for header detection."""
    rows = []
    with open(input_path, 'r', encoding=encoding, newline='') as handle:
        reader = csv.reader(handle, dialect=dialect)
        for index, row in enumerate(reader):
            if index >= limit:
                break
            rows.append(row)
    return rows


def _value_kind(value):
    """Coarse value type used only to tell a header row from data."""
    text = value.strip()
    if not text:
        return 'empty'
    if normalize_number(text) is not None:
        return 'number'
    if parse_date(text) is not None:
        return 'date'
    if _looks_like_time(text) and parse_time(text) is not None:
        return 'time'
    if normalize_boolean(text) is not None:
        return 'boolean'
    return 'text'


def looks_like_header(rows):
    """Fallback for text headers the csv sniffer reports as data."""
    if len(rows) < 2:
        return False
    first = [cell.strip() for cell in rows[0]]
    if not first or any(not cell for cell in first):
        return False
    if len({cell.lower() for cell in first}) != len(first):
        return False
    for cell in first:
        if not re.search(r'[A-Za-z\u0600-\u06FF]', cell):
            return False
        if _value_kind(cell) != 'text':
            return False

    data = rows[1:]
    for index, cell in enumerate(first):
        values = [row[index].strip() for row in data if index < len(row) and row[index].strip()]
        if not values:
            continue
        kinds = {_value_kind(value) for value in values}
        if kinds and 'text' not in kinds:
            return True
        if not re.search(r'\d', cell) and any(re.search(r'\d', value) for value in values):
            return True
    return False


def read_header_row(input_path, encoding, dialect):
    """Read the first physical row so named columns can confirm a header row."""
    with open(input_path, 'r', encoding=encoding, newline='') as handle:
        for row in csv.reader(handle, dialect=dialect):
            return [cell.strip() for cell in row]
    return []


def read_sample_rows(input_path, encoding, dialect, has_header, limit):
    """Read up to `limit` rows so column types can be detected before streaming."""
    rows = []
    if limit <= 0:
        return rows
    with open(input_path, 'r', encoding=encoding, newline='') as handle:
        reader = csv.DictReader(handle, dialect=dialect) if has_header else csv.reader(handle, dialect=dialect)
        for index, row in enumerate(reader):
            if index >= limit:
                break
            if not has_header:
                row = {str(position): value for position, value in enumerate(row)}
            rows.append(row)
    return rows


def resolve_normalization(rules, sample_rows, selected_columns, date_order, phone_country):
    """Turn rules into a concrete {column: type} map, resolving '*' and 'auto'."""
    if not rules:
        return {}
    if not sample_rows:
        logging.warning("No data rows found; nothing to normalize.")
        return {}

    columns = list(sample_rows[0].keys())
    resolved = {}
    for column, kind in rules.items():
        if column != '*' and column not in columns:
            logging.warning("Normalization column '%s' not found; ignoring it." % column)
            continue
        targets = columns if column == '*' else [column]
        for target in targets:
            if selected_columns and target not in selected_columns:
                continue
            if kind == 'auto':
                values = [row.get(target, '') for row in sample_rows]
                resolved[target] = infer_type(values, date_order, phone_country)
                logging.info("Auto-detected column '%s' as %s." % (target, resolved[target]))
            else:
                resolved[target] = kind
    return resolved


def apply_normalization(row, column_types, date_order, phone_country, stats):
    """Normalize the selected cells of one row and record what changed."""
    for column, kind in column_types.items():
        if column not in row:
            continue
        original = row[column]
        normalized = normalize_value(original, kind, date_order, phone_country)
        counters = stats.setdefault(column, [0, 0])
        if normalized is None:
            if original.strip():
                counters[1] += 1
                if counters[1] <= 3:
                    logging.warning(
                        "Could not normalize '%s' value '%s' as %s; left unchanged."
                        % (column, original, kind)
                    )
            continue
        if normalized != original:
            counters[0] += 1
        row[column] = normalized
    return row


def log_normalization_stats(stats):
    if not stats:
        return
    changed = sum(counter[0] for counter in stats.values())
    invalid = sum(counter[1] for counter in stats.values())
    logging.info("Normalization: %d value(s) standardized, %d left unchanged." % (changed, invalid))
    for column, (column_changed, column_invalid) in stats.items():
        logging.info("  %s: %d standardized, %d unchanged" % (column, column_changed, column_invalid))


# ==========================================
# 4. Business Logic Layer: Safe Filtering
# ==========================================
def parse_condition(condition_str):
    """
    Safely parse the filter condition (avoiding the dangerous eval() function).
    Supports operators: ==, !=, >, <, >=, <=
    Example: "price>100" or "status==active"
    """
    if not condition_str:
        return None

    # Use Regex to extract: column name, operator, and value
    match = re.match(r'^([a-zA-Z0-9_]+)\s*(==|!=|>=|<=|>|<)\s*(?![=<>!])(.+)$', condition_str)
    if not match:
        logging.error(f"Invalid condition format: '{condition_str}'. Please use a format like: column>100")
        sys.exit(1)

    col, operator, val = match.groups()
    return col, operator, val


def apply_filter(row, condition):
    """Apply the filter condition to the row, handling silent errors gracefully."""
    if not condition:
        return True

    col, operator, val = condition

    if col not in row:
        logging.warning(f"Column '{col}' not found in the file. Ignoring this condition.")
        return True

    cell_val = row[col].strip()

    # Compare as numbers whenever both sides are numeric, so formatted values
    # such as "1,234.50", "1.234,50" or "$150" filter correctly.
    cell_number = normalize_number(cell_val)
    condition_number = normalize_number(val)
    if cell_number is not None and condition_number is not None:
        cell_val, val = float(cell_number), float(condition_number)

    # Apply the mathematical or logical operator
    try:
        if operator == '==': return cell_val == val
        if operator == '!=': return cell_val != val
        if operator == '>':  return cell_val > val
        if operator == '<':  return cell_val < val
        if operator == '>=': return cell_val >= val
        if operator == '<=': return cell_val <= val
    except TypeError:
        logging.warning(f"Cannot compare '{cell_val}' with '{val}'. Skipping this row.")
        return False

    return True


# ==========================================
# 5. Presentation Layer: Command Line Interface (CLI)
# ==========================================
def parse_args():
    parser = argparse.ArgumentParser(
        description="A professional, fast, and memory-efficient CSV data extraction, filtering and standardization tool."
    )
    parser.add_argument("input", help="Path to the input CSV file")
    parser.add_argument("-c", "--columns", help="Comma-separated list of columns to extract (e.g., name,price)")
    parser.add_argument("-w", "--where", help="Filter condition (e.g., 'price>100' or 'status==active')")
    parser.add_argument("-o", "--output", help="Path to the output file (if omitted, data is printed to stdout)")
    parser.add_argument("-f", "--force", action="store_true", help="Overwrite existing output file without prompting")
    parser.add_argument(
        "-n", "--normalize", metavar="SPEC",
        help="Standardize columns, e.g. 'date=date,phone=phone,price=number' or '*=auto'. "
             "Bare column names auto-detect the type. Types: " + ', '.join(NORMALIZE_TYPES)
    )
    parser.add_argument(
        "--date-order", choices=("dmy", "mdy"), default="dmy",
        help="Order of numeric dates such as 05/03/2024 (default: dmy)"
    )
    parser.add_argument(
        "--phone-country", metavar="CC", default="",
        help="Country calling code used to complete national phone numbers (e.g. 966)"
    )
    parser.add_argument(
        "--sample-rows", metavar="N", type=int, default=500,
        help="Rows inspected to auto-detect column types (default: 500)"
    )
    header_group = parser.add_mutually_exclusive_group()
    header_group.add_argument(
        "--header", dest="header", action="store_true", default=None,
        help="Treat the first row as a header (default: auto-detect)"
    )
    header_group.add_argument(
        "--no-header", dest="header", action="store_false",
        help="Treat the first row as data"
    )

    return parser.parse_args()


# ==========================================
# 6. Main Execution: Streaming Engine for O(1) Memory
# ==========================================
def main():
    args = parse_args()

    # 1. Verify input file exists
    if not os.path.exists(args.input):
        logging.error(f"Input file not found: {args.input}")
        sys.exit(1)

    # 2. Check output file to prevent accidental data overwriting
    if args.output and os.path.exists(args.output) and not args.force:
        logging.error(f"File '{args.output}' already exists. Use --force to overwrite.")
        sys.exit(1)

    # 3. Setup environment and detect file properties
    encoding = get_file_encoding(args.input)
    dialect, sniffed_header = sniff_dialect(args.input, encoding)
    if args.header is None:
        has_header = sniffed_header
        if not has_header and looks_like_header(read_raw_rows(args.input, encoding, dialect, 20)):
            has_header = True
            logging.info("Detected a header row from the column contents.")
    else:
        has_header = args.header
    condition = parse_condition(args.where)

    selected_cols = [c.strip() for c in args.columns.split(',')] if args.columns else None

    # 4. Resolve normalization rules (auto-detection reads a small sample first)
    rules = parse_normalize_spec(args.normalize)
    column_types = {}
    if rules:
        # The delimiter sniffer cannot always tell a text header from text data.
        # When the user names columns that exist in the first row, that row is
        # the header, so named normalization rules keep working on such files.
        named_columns = [column for column in rules if column != '*']
        if args.header is None and not has_header and named_columns:
            header_row = read_header_row(args.input, encoding, dialect)
            if header_row and all(column in header_row for column in named_columns):
                has_header = True
                logging.info("Detected a header row from the named normalization columns.")
        sample_rows = read_sample_rows(args.input, encoding, dialect, has_header, args.sample_rows)
        column_types = resolve_normalization(
            rules, sample_rows, selected_cols, args.date_order, args.phone_country
        )
    normalization_stats = {}

    # 5. Determine output destination (file or stdout)
    out_file = open(args.output, 'w', encoding='utf-8', newline='') if args.output else sys.stdout
    writer = None

    try:
        # 6. Stream read and write to maintain O(1) memory usage
        with open(args.input, 'r', encoding=encoding, newline='') as f:
            reader = csv.DictReader(f, dialect=dialect) if has_header else csv.reader(f, dialect=dialect)

            if not has_header:
                logging.warning("File has no header. Using column indices as keys.")
                # Convert rows to dictionaries with numeric string keys
                reader = ({str(i): val for i, val in enumerate(row)} for row in reader)

            processed_count = 0

            for row in reader:
                # Apply filtering
                if not apply_filter(row, condition):
                    continue

                # Extract specific columns
                if selected_cols:
                    missing = [c for c in selected_cols if c not in row]
                    if missing and processed_count == 0:
                        logging.warning(f"The following columns are missing and will be ignored: {missing}")

                    out_row = {k: row.get(k, '') for k in selected_cols if k in row}
                else:
                    out_row = row

                # Standardize the requested columns before writing
                if column_types:
                    out_row = dict(out_row)
                    apply_normalization(
                        out_row, column_types, args.date_order, args.phone_country, normalization_stats
                    )

                # Initialize the DictWriter on the first successful row
                if writer is None:
                    writer = csv.DictWriter(out_file, fieldnames=out_row.keys(), dialect=csv.excel)
                    writer.writeheader()

                writer.writerow(out_row)
                processed_count += 1

        log_normalization_stats(normalization_stats)
        logging.info(f"Success! Processed {processed_count} rows.")

    except Exception as e:
        logging.error(f"An unexpected error occurred during processing: {e}")
    finally:
        if args.output and out_file != sys.stdout:
            out_file.close()


if __name__ == "__main__":
    main()
