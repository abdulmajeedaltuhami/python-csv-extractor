import pytest
import os
import sys

# Import functions from the main script
from extract_csv import parse_condition, apply_filter, main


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
# 3. Integration Test using Temporary Files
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