# 📊 CSV Extractor, Filter & Standardizer CLI

A professional, lightweight, and fast Command Line Interface (CLI) tool for extracting, filtering and **standardizing** CSV data. Built entirely on the **Python Standard Library** with zero external dependencies, utilizing **Streaming I/O** to maintain an `O(1)` memory footprint.

## ✨ Key Features

- **Near-Zero Memory Consumption:** Processes gigabyte-sized files seamlessly without loading them entirely into RAM.
- **Smart Auto-Detection:** Automatically detects file encoding (UTF-8, CP1252, Latin-1, etc.) and delimiters (`,`, `;`, `\t`, `|`).
- **Safe Filtering:** Supports mathematical and text-based filtering conditions safely using Regex parsing, completely avoiding the dangerous `eval()` function. Formatted numbers such as `1,234.50`, `1.234,50` or `$150` are compared numerically.
- **Data Standardization:** Unifies numbers, dates, times, phone numbers, e-mails, booleans and Arabic/English text into one canonical form, with per-column auto-detection.
- **Data Protection:** Prevents accidental overwriting of existing output files unless explicitly forced via the `--force` flag.
- **Robust Error Handling:** Gracefully handles missing columns, corrupted rows, and type mismatches by logging warnings without halting the execution.

## 🛠️ Requirements

- **Python 3.7** or higher.
- **No external packages required** (No `pip install` needed).

## 🚀 Usage

### 1. Preview Data on Screen (e.g., first 10 rows)
```bash
python extract_csv.py data.csv | head -n 10
```

### 2. Extract Specific Columns
```bash
python extract_csv.py data.csv -c name,price -o clean.csv
```

### 3. Filter Rows
```bash
python extract_csv.py data.csv -w "price>100"
python extract_csv.py data.csv -w "status==active" -c name,status
```

### 4. Standardize Columns
```bash
# Explicit rules: column=type
python extract_csv.py data.csv \
  -n "joined=date,phone=phone,price=number,active=boolean" \
  --phone-country 966 -o clean.csv

# Let the tool detect every column type from the data
python extract_csv.py data.csv -n "*=auto" -o clean.csv

# A bare column name means auto-detect for that column only
python extract_csv.py data.csv -n "joined,phone" -o clean.csv
```

## 🧩 Standardization Reference

| Type | Canonical output | Examples |
|------|------------------|----------|
| `number` | Plain decimal, `.` separator, no currency/thousands | `1,234.50` → `1234.5`, `1.234,56` → `1234.56`, `$150` → `150`, `(1,234)` → `-1234` |
| `integer` | Whole number only, otherwise left unchanged | `1,500` → `1500`, `15.5` → *(unchanged)* |
| `date` | ISO `YYYY-MM-DD` | `05/03/2024` → `2024-03-05`, `5 مارس 2024` → `2024-03-05` |
| `time` | 24-hour `HH:MM:SS` | `2:30 PM` → `14:30:00`, `١٠:١٥` → `10:15:00` |
| `datetime` | ISO `YYYY-MM-DDTHH:MM:SS` | `05/03/2024 2:30 PM` → `2024-03-05T14:30:00` |
| `phone` | Digits only, or E.164 `+CC…` with `--phone-country` | `050 123 4567` → `+966501234567` |
| `email` | Lower-case, trimmed | `User@Example.COM` → `user@example.com` |
| `boolean` | `true` / `false` | `نعم` → `true`, `off` → `false` |
| `text` | Trimmed, single spaces | `  Ahmed   Ali ` → `Ahmed Ali` |
| `arabic` | Removes diacritics/tatweel, unifies alef and alef maqsura | `أحـمد عَلِيّ` → `احمد علي` |
| `lower` / `upper` / `title` | Case normalization | `ahmed ali` → `Ahmed Ali` |
| `auto` | Detected per column from a sample | `* = auto` |

Options that affect standardization:

- `--date-order dmy|mdy` — how to read ambiguous numeric dates such as `05/03/2024` (default `dmy`).
- `--phone-country 966` — country calling code used to complete national phone numbers into E.164.
- `--sample-rows 500` — how many rows are inspected when auto-detecting column types.

Values that cannot be converted are left untouched and reported as warnings; the process never stops because of a single bad cell.

## 🧪 Tests

```bash
python -m pytest test_extract_csv.py
```

## 🗺️ Roadmap

The phased plan for turning this tool into a complete data-processing engine is in [ROADMAP.md](ROADMAP.md).
