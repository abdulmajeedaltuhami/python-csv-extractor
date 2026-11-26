import pytest
import os
import sys

# Import functions from the main script
from extract_csv import (
    parse_condition, apply_filter, main,
    normalize_number, normalize_date, normalize_time, normalize_datetime,
    normalize_phone, normalize_email, normalize_boolean, normalize_text,
    normalize_arabic, parse_normalize_spec, infer_type, resolve_normalization,
)


# ==========================================
# 1. Test Condition Parsing
# ==========================================
def test_parse_condition_valid():
    """Test valid condition formats."""
    assert parse_condition("price>100") == ("price", ">", "100")
    assert parse_condition("status==active") == ("status", "==", "active")
    assert parse_condition("age <= 18") == ("age", "<=", "18")  # With spaces


def test_parse_condition_invalid():
    """Test invalid condition formats (should exit the program)."""
    with pytest.raises(SystemExit):
        parse_condition("price 100")  # Missing operator
    with pytest.raises(SystemExit):
        parse_condition("price>>100")  # Unsupported operator


# ==========================================
# 2. Test Filter Application
# ==========================================
def test_apply_filter_numeric():
    """Test numeric filtering."""
    row = {"price": "150.5", "name": "Item A"}
    condition = ("price", ">", "100")
    assert apply_filter(row, condition) is True

    condition2 = ("price", "<", "100")
    assert apply_filter(row, condition2) is False


def test_apply_filter_formatted_numbers():
    """Formatted numbers should still filter numerically."""
    assert apply_filter({"price": "1,234.50"}, ("price", ">", "1000")) is True
    assert apply_filter({"price": "1.234,50"}, ("price", ">", "1000")) is True
    assert apply_filter({"price": "$150"}, ("price", "==", "150")) is True


def test_apply_filter_string():
    """Test string-based filtering."""
    row = {"status": "active", "name": "User 1"}
    condition = ("status", "==", "active")
    assert apply_filter(row, condition) is True


def test_apply_filter_missing_column():
    """Test behavior when a requested column is missing (should bypass and return True)."""
    row = {"name": "Item A"}
    condition = ("price", ">", "100")
    assert apply_filter(row, condition) is True


def test_apply_filter_no_condition():
    """Test behavior when no condition is provided."""
    row = {"name": "Item A"}
    assert apply_filter(row, None) is True


# ==========================================
# 3. Test Number Standardization
# ==========================================
def test_normalize_number():
    assert normalize_number("1,234.50") == "1234.5"
    assert normalize_number("1.234,56") == "1234.56"
    assert normalize_number("1,234") == "1234"
    assert normalize_number("12,5") == "12.5"
    assert normalize_number("$1,200") == "1200"
    assert normalize_number("150 SAR") == "150"
    assert normalize_number("(1,234)") == "-1234"
    assert normalize_number("12.5%") == "12.5"
    assert normalize_number("١٢٣٤") == "1234"
    assert normalize_number("0012") == "12"
    assert normalize_number("-0") == "0"
    assert normalize_number("abc") is None
    assert normalize_number("1.2.3") is None


def test_normalize_number_integer_only():
    assert normalize_number("1,500", integer_only=True) == "1500"
    assert normalize_number("15.5", integer_only=True) is None


# ==========================================
# 4. Test Date and Time Standardization
# ==========================================
def test_normalize_date():
    assert normalize_date("2024-3-5") == "2024-03-05"
    assert normalize_date("05/03/2024") == "2024-03-05"
    assert normalize_date("05/03/2024", date_order="mdy") == "2024-05-03"
    assert normalize_date("5 March 2024") == "2024-03-05"
    assert normalize_date("March 5, 2024") == "2024-03-05"
    assert normalize_date("٥ مارس ٢٠٢٤") == "2024-03-05"
    assert normalize_date("31/02/2024") is None
    assert normalize_date("not a date") is None


def test_normalize_time():
    assert normalize_time("14:30") == "14:30:00"
    assert normalize_time("2:30 PM") == "14:30:00"
    assert normalize_time("2:30 ص") == "02:30:00"
    assert normalize_time("12:00 AM") == "00:00:00"
    assert normalize_time("12:00 م") == "12:00:00"
    assert normalize_time("١٠:١٥") == "10:15:00"
    assert normalize_time("1430") == "14:30:00"
    assert normalize_time("25:00") is None
    assert normalize_time("hello") is None


def test_normalize_datetime():
    assert normalize_datetime("05/03/2024 2:30 PM") == "2024-03-05T14:30:00"
    assert normalize_datetime("2024-03-05T10:00") == "2024-03-05T10:00:00"
    assert normalize_datetime("5 مارس 2024 14:30") == "2024-03-05T14:30:00"
    assert normalize_datetime("2024-03-05") == "2024-03-05T00:00:00"
    assert normalize_datetime("05/03/2024 25:00") is None


# ==========================================
# 5. Test Phone, Email, Boolean and Text Standardization
# ==========================================
def test_normalize_phone():
    assert normalize_phone("050 123 4567") == "0501234567"
    assert normalize_phone("050 123 4567", "966") == "+966501234567"
    assert normalize_phone("00966 50 123 4567") == "+966501234567"
    assert normalize_phone("+44 20 7946 0958") == "+442079460958"
    assert normalize_phone("٠٥٠١٢٣٤٥٦٧", "966") == "+966501234567"
    assert normalize_phone("123") is None


def test_normalize_email():
    assert normalize_email("  User@Example.COM ") == "user@example.com"
    assert normalize_email("not-an-email") is None


def test_normalize_boolean():
    assert normalize_boolean("نعم") == "true"
    assert normalize_boolean("Yes") == "true"
    assert normalize_boolean("1") == "true"
    assert normalize_boolean("لا") == "false"
    assert normalize_boolean("off") == "false"
    assert normalize_boolean("maybe") is None


def test_normalize_text():
    assert normalize_text("  Ahmed   Ali  ") == "Ahmed Ali"
    assert normalize_text("   ") is None


def test_normalize_arabic():
    assert normalize_arabic("أحـمد  عَلِيّ") == "احمد علي"


# ==========================================
# 6. Test Rule Parsing and Auto-Detection
# ==========================================
def test_parse_normalize_spec():
    assert parse_normalize_spec("") == {}
    assert parse_normalize_spec("date=date, phone=phone") == {"date": "date", "phone": "phone"}
    assert parse_normalize_spec("signup,price=number") == {"signup": "auto", "price": "number"}
    assert parse_normalize_spec("*=auto") == {"*": "auto"}
    with pytest.raises(SystemExit):
        parse_normalize_spec("price=money")


def test_infer_type():
    assert infer_type(["05/03/2024", "2024-03-07"]) == "date"
    assert infer_type(["05/03/2024 10:00", "2024-03-07T11:00:00"]) == "datetime"
    assert infer_type(["10:00", "2:30 PM"]) == "time"
    assert infer_type(["0501234567", "+966501234567"]) == "phone"
    assert infer_type(["1,234.50", "$150"]) == "number"
    assert infer_type(["نعم", "لا"]) == "boolean"
    assert infer_type(["Item A", "Item B"]) == "text"
    assert infer_type(["2024", "2025"]) == "number"


def test_resolve_normalization_expands_auto():
    sample = [{"name": "Ahmed", "joined": "05/03/2024"}, {"name": "Sara", "joined": "2024-03-07"}]
    resolved = resolve_normalization({"*": "auto"}, sample, None, "dmy", "")
    assert resolved == {"name": "text", "joined": "date"}


# ==========================================
# 7. Integration Test using Temporary Files
# ==========================================
def test_end_to_end_execution(tmp_path, monkeypatch):
    """Test the full execution flow from input to output."""
    # 1. Create a temporary input CSV file
    input_csv = tmp_path / "input.csv"
    input_csv.write_text("name,price,status\nItemA,150,active\nItemB,50,inactive\nItemC,200,active\n", encoding="utf-8")

    # 2. Define the output file path
    output_csv = tmp_path / "output.csv"

    # 3. Mock command-line arguments (sys.argv)
    test_args = [
        "extract_csv.py",
        str(input_csv),
        "-c", "name,price",
        "-w", "price>100",
        "-o", str(output_csv)
    ]
    monkeypatch.setattr(sys, "argv", test_args)

    # 4. Run the main function
    main()

    # 5. Verify the results
    assert output_csv.exists()
    result_content = output_csv.read_text(encoding="utf-8").strip().split("\n")

    # Should contain the header + exactly 2 rows (ItemA and ItemC)
    assert len(result_content) == 3
    assert "name,price" in result_content[0]
    assert "ItemA,150" in result_content[1]
    assert "ItemC,200" in result_content[2]
    assert "ItemB" not in "".join(result_content)  # ItemB should be excluded


def test_end_to_end_normalization(tmp_path, monkeypatch):
    """Explicit rules should standardize values in the written output."""
    input_csv = tmp_path / "input.csv"
    input_csv.write_text(
        'name,joined,phone,price,active\n'
        'Ahmed,05/03/2024,050 123 4567,"1,234.50",نعم\n'
        'Sara,2024-03-07,+44 20 7946 0958,75,no\n',
        encoding="utf-8",
    )
    output_csv = tmp_path / "output.csv"

    monkeypatch.setattr(sys, "argv", [
        "extract_csv.py", str(input_csv),
        "-n", "joined=date,phone=phone,price=number,active=boolean",
        "--phone-country", "966",
        "-o", str(output_csv),
    ])
    main()

    lines = output_csv.read_text(encoding="utf-8").strip().split("\n")
    assert lines[0] == "name,joined,phone,price,active"
    assert lines[1] == "Ahmed,2024-03-05,+966501234567,1234.5,true"
    assert lines[2] == "Sara,2024-03-07,+442079460958,75,false"


def test_end_to_end_auto_normalization(tmp_path, monkeypatch):
    """'*=auto' should detect and standardize each column on its own."""
    input_csv = tmp_path / "input.csv"
    input_csv.write_text(
        'name,joined,amount\nAhmed,05/03/2024,"1.500,25"\nSara,2024-03-07,900\n',
        encoding="utf-8",
    )
    output_csv = tmp_path / "output.csv"

    monkeypatch.setattr(sys, "argv", [
        "extract_csv.py", str(input_csv), "-n", "*=auto", "-o", str(output_csv),
    ])
    main()

    lines = output_csv.read_text(encoding="utf-8").strip().split("\n")
    assert lines[0] == "name,joined,amount"
    assert lines[1] == "Ahmed,2024-03-05,1500.25"
    assert lines[2] == "Sara,2024-03-07,900"


def test_named_columns_detect_text_header(tmp_path, monkeypatch):
    """A text-only header can fool the sniffer; named columns must still work."""
    input_csv = tmp_path / "input.csv"
    input_csv.write_text(
        'name,joined,phone,amount,active\n'
        'Ahmed,05/03/2024,050 123 4567,"1,234.50",نعم\n'
        'Sara,2024-03-07,+44 20 7946 0958,"2.500,75",no\n'
        'Omar,٧ مارس ٢٠٢٤,٠٥٠٩٨٧٦٥٤٣,"12,5%",yes\n',
        encoding="utf-8",
    )
    output_csv = tmp_path / "output.csv"

    monkeypatch.setattr(sys, "argv", [
        "extract_csv.py", str(input_csv),
        "-n", "joined=date,phone=phone,amount=number,active=boolean",
        "--phone-country", "966", "-o", str(output_csv),
    ])
    main()

    lines = output_csv.read_text(encoding="utf-8").strip().split("\n")
    assert lines[0] == "name,joined,phone,amount,active"
    assert lines[1] == "Ahmed,2024-03-05,+966501234567,1234.5,true"
    assert lines[2] == "Sara,2024-03-07,+442079460958,2500.75,false"
    assert lines[3] == "Omar,2024-03-07,+966509876543,12.5,true"


def test_auto_normalization_with_text_header(tmp_path, monkeypatch):
    """'*=auto' must work even when the sniffer misreads a text header as data."""
    input_csv = tmp_path / "input.csv"
    input_csv.write_text(
        'name,joined,phone,amount,active\n'
        'Ahmed,05/03/2024,050 123 4567,"1,234.50",نعم\n'
        'Sara,2024-03-07,+44 20 7946 0958,"2.500,75",no\n'
        'Omar,٧ مارس ٢٠٢٤,٠٥٠٩٨٧٦٥٤٣,"12,5%",yes\n',
        encoding="utf-8",
    )
    output_csv = tmp_path / "output.csv"

    monkeypatch.setattr(sys, "argv", [
        "extract_csv.py", str(input_csv), "-n", "*=auto",
        "--phone-country", "966", "-o", str(output_csv),
    ])
    main()

    lines = output_csv.read_text(encoding="utf-8").strip().split("\n")
    assert lines[0] == "name,joined,phone,amount,active"
    assert lines[1] == "Ahmed,2024-03-05,+966501234567,1234.5,true"
    assert lines[2] == "Sara,2024-03-07,+442079460958,2500.75,false"
    assert lines[3] == "Omar,2024-03-07,+966509876543,12.5,true"


def test_no_header_flag_keeps_first_row(tmp_path, monkeypatch):
    """--no-header must keep a header-looking first row as data."""
    input_csv = tmp_path / "input.csv"
    input_csv.write_text("name,price\nAhmed,10\n", encoding="utf-8")
    output_csv = tmp_path / "output.csv"

    monkeypatch.setattr(sys, "argv", [
        "extract_csv.py", str(input_csv), "--no-header", "-o", str(output_csv),
    ])
    main()

    content = output_csv.read_text(encoding="utf-8")
    assert content.splitlines()[0] == "0,1"
    assert "name,price" in content
    assert "Ahmed,10" in content
