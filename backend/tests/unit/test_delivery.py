"""TOOL-08 納期の正規化（03-agent.md、R-05-5）。TC-025。"""

import pytest

from app.agent.tools.delivery import normalize_delivery


def test_tc025_weeks_after_order_and_date() -> None:
    assert normalize_delivery("受注後 12 週")["normalized"] == "ARO 12 weeks"
    assert normalize_delivery("Required delivery: 31 Mar 2027")["normalized"] == "2027-03-31"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("受注後12週間", "ARO 12 weeks"),
        ("納期は受注後 10 週でお願いします。", "ARO 10 weeks"),
        ("12 weeks ARO", "ARO 12 weeks"),
        ("ARO 8 weeks", "ARO 8 weeks"),
        ("A.R.O. 6 wks", "ARO 6 weeks"),
        ("14 weeks after receipt of order", "ARO 14 weeks"),
        ("1 week ARO", "ARO 1 weeks"),
    ],
)
def test_weeks_after_order_become_aro(text: str, expected: str) -> None:
    assert normalize_delivery(text)["normalized"] == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2027/02/15", "2027-02-15"),
        ("2027-2-1", "2027-02-01"),
        ("2027年3月5日", "2027-03-05"),
        ("20 Jan 2027", "2027-01-20"),
        ("20 January 2027", "2027-01-20"),
        ("Jan 20, 2027", "2027-01-20"),
        ("Sept 3, 2027", "2027-09-03"),
    ],
)
def test_dates_become_iso(text: str, expected: str) -> None:
    assert normalize_delivery(text)["normalized"] == expected


@pytest.mark.parametrize(
    "text", ["", "ASAP", "2027/02/30", "受注後 3 か月", "Q2 2027", "0 weeks ARO"]
)
def test_anything_else_is_null_with_a_reason(text: str) -> None:
    result = normalize_delivery(text)
    assert result["normalized"] is None
    assert result["reason"] == "納期の表記を日付か受注後の週数に読み替えられません"


def test_success_reason_names_the_kind() -> None:
    assert normalize_delivery("受注後 12 週")["reason"] == "受注後の期間の指定"
    assert normalize_delivery("2027/02/15")["reason"] == "日付の指定"
