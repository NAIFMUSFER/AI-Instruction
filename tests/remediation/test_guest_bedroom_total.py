"""Regression cases for QA17 A, count the guest once across floors."""
import acs_brief_check as bc


def count(brief):
    reader = bc._Reader(brief)
    bc._totals(reader)
    return [row["expected"] for row in reader.rows if row.get("family") == "bedroom"]


def test_distinct_guest_floor():
    assert count("أرضي بمجلس ضيوف ومطبخ ومستودع وغرفة ضيف بحمام ودرج داخلي. الأول أربع غرف نوم منها جناح رئيسي بحمام.") == [5]
    assert count("الأرضي غرفة ضيف بحمام، والأول ثلاث غرف نوم") == [4]
    assert count("الأرضي مجلس ضيوف بحمام. الأول أربع غرف نوم") == [4]
    assert count("الأول أربع غرف نوم منها غرفة ضيف بحمام") == [4]
    assert count("الأرضي غرفة ضيف بحمام. المجموع أربع غرف نوم") == [4]


if __name__ == "__main__":
    test_distinct_guest_floor()
