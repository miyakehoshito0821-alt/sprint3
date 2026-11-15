"""TOOL-07 単位の換算（03-agent.md、R-05-2, R-05-3）。TC-024（TOOL-07 の部分）, TC-126。"""

import pytest

from app.agent.tools.units import convert_unit


def test_tc126_inch_outer_diameter_and_wall_thickness_become_mm() -> None:
    assert convert_unit("6.625", "inch", "od") == {"mm": "168.28", "original": '6.625"'}
    assert convert_unit("0.280", "inch", "wt") == {"mm": "7.11", "original": '0.280"'}


def test_tc126_metres_become_mm_with_two_decimals() -> None:
    assert convert_unit("6.0", "m", "len") == {"mm": "6000.00", "original": "6.0 m"}


def test_tc126_srl_is_a_symbol_and_rl_is_unparsed() -> None:
    assert convert_unit("SRL", "mm", "len") == {"mm": None, "original": "SRL", "symbol": True}
    assert convert_unit("R/L", "mm", "len") == {
        "mm": None,
        "original": "R/L",
        "symbol": False,
        "unparsed": True,
    }


def test_tc024_srl_drl_fixed_length_and_range() -> None:
    assert convert_unit("DRL", "mm", "len")["symbol"] is True
    assert convert_unit("drl", "mm", "len") == {"mm": None, "original": "drl", "symbol": True}
    assert convert_unit("12000", "mm", "len") == {"mm": "12000.00", "original": "12000 mm"}
    assert convert_unit("5-7m", "m", "len") == {
        "mm": None,
        "original": "5-7m",
        "symbol": False,
        "unparsed": True,
    }


def test_feet_become_mm() -> None:
    assert convert_unit("20", "ft", "len") == {"mm": "6096.00", "original": "20 ft"}


def test_value_that_already_carries_the_inch_mark_is_read() -> None:
    assert convert_unit('4.5"', "inch", "od") == {"mm": "114.30", "original": '4.5"'}


def test_rounding_is_half_up() -> None:
    assert convert_unit("0.0001969", "inch", "wt")["mm"] == "0.01"  # 0.005001 mm
    assert convert_unit("0.005", "mm", "wt")["mm"] == "0.01"


@pytest.mark.parametrize("value", ["", "abc", "-1", "0", "1e3"])
def test_non_numeric_or_non_positive_dimension_is_unparsed(value: str) -> None:
    result = convert_unit(value, "mm", "od")
    assert result["mm"] is None and result["unparsed"] is True and result["symbol"] is False


def test_unknown_unit_is_rejected() -> None:
    with pytest.raises(ValueError, match="unit"):
        convert_unit("1", "yard", "len")


def test_srl_is_only_a_symbol_for_length() -> None:
    assert convert_unit("SRL", "mm", "od")["unparsed"] is True
