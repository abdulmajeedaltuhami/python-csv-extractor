# 📊 CSV Extractor & Filter CLI

A professional, lightweight, and fast Command Line Interface (CLI) tool for extracting and filtering CSV data. Built entirely on the **Python Standard Library** with zero external dependencies, utilizing **Streaming I/O** to maintain an `O(1)` memory footprint.

## ✨ Key Features

- **Near-Zero Memory Consumption:** Processes gigabyte-sized files seamlessly without loading them entirely into RAM.
- **Smart Auto-Detection:** Automatically detects file encoding (UTF-8, CP1252, Latin-1, etc.) and delimiters (`,`, `;`, `\t`, `|`).
- **Safe Filtering:** Supports mathematical and text-based filtering conditions safely using Regex parsing, completely avoiding the dangerous `eval()` function.
- **Data Protection:** Prevents accidental overwriting of existing output files unless explicitly forced via the `--force` flag.
- **Robust Error Handling:** Gracefully handles missing columns, corrupted rows, and type mismatches by logging warnings without halting the execution.

## 🛠️ Requirements

- **Python 3.7** or higher.
- **No external packages required** (No `pip install` needed).

## 🚀 Usage

### 1. Preview Data on Screen (e.g., first 10 rows)
```bash
python extract_csv.py data.csv | head -n 10