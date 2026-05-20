import csv
import argparse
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
# 3. Business Logic Layer: Safe Filtering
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
    match = re.match(r'^([a-zA-Z0-9_]+)\s*(==|!=|>=|<=|>|<)\s*(.+)$', condition_str)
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

    # Attempt to convert values to floats for accurate mathematical comparisons
    try:
        cell_val_num = float(cell_val.replace(',', '.'))
        val_num = float(val.replace(',', '.'))
        cell_val, val = cell_val_num, val_num
    except ValueError:
        pass  # If conversion fails, keep as strings for text comparison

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
# 4. Presentation Layer: Command Line Interface (CLI)
# ==========================================
def parse_args():
    parser = argparse.ArgumentParser(
        description="A professional, fast, and memory-efficient CSV data extraction and filtering tool."
    )
    parser.add_argument("input", help="Path to the input CSV file")
    parser.add_argument("-c", "--columns", help="Comma-separated list of columns to extract (e.g., name,price)")
    parser.add_argument("-w", "--where", help="Filter condition (e.g., 'price>100' or 'status==active')")
    parser.add_argument("-o", "--output", help="Path to the output file (if omitted, data is printed to stdout)")
    parser.add_argument("-f", "--force", action="store_true", help="Overwrite existing output file without prompting")

    return parser.parse_args()


# ==========================================
# 5. Main Execution: Streaming Engine for O(1) Memory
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
    dialect, has_header = sniff_dialect(args.input, encoding)
    condition = parse_condition(args.where)

    selected_cols = [c.strip() for c in args.columns.split(',')] if args.columns else None

    # 4. Determine output destination (file or stdout)
    out_file = open(args.output, 'w', encoding='utf-8', newline='') if args.output else sys.stdout
    writer = None

    try:
        # 5. Stream read and write to maintain O(1) memory usage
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

                # Initialize the DictWriter on the first successful row
                if writer is None:
                    writer = csv.DictWriter(out_file, fieldnames=out_row.keys(), dialect=csv.excel)
                    writer.writeheader()

                writer.writerow(out_row)
                processed_count += 1

        logging.info(f"Success! Processed {processed_count} rows.")

    except Exception as e:
        logging.error(f"An unexpected error occurred during processing: {e}")
    finally:
        if args.output and out_file != sys.stdout:
            out_file.close()


if __name__ == "__main__":
    main()