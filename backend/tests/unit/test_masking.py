"""伏せ字の規則（R-18-1, R-18-2、03-agent.md Part 2「伏せ字と修正の例」）。TC-163。"""

import pytest

from app.agent.masking import ExampleMasker, Masker


def test_tc163_customer_names_become_client_tokens_in_registration_order() -> None:
    masker = Masker(["EPC-P Engineering", "Nihon Plant"])

    masked = masker.mask(
        "宛先: nihon plant 様 / ＥＰＣ－Ｐ ＥＮＧＩＮＥＥＲＩＮＧ 御中 / epc-p engineering"
    )

    assert masked == "宛先: [CLIENT_B] 様 / [CLIENT_A] 御中 / [CLIENT_A]"


def test_tc163_currency_amounts_get_numbers_in_order_and_the_same_value_the_same_number() -> None:
    masker = Masker([])

    masked = masker.mask(
        "単価 ¥120,000、合計 3,500円、US$ 1,250.00 と €80、EUR 75.5、再掲 ¥120,000"
    )

    assert masked == (
        "単価 [PRICE_1]、合計 [PRICE_2]、[PRICE_3] と [PRICE_4]、[PRICE_5]、再掲 [PRICE_1]"
    )


@pytest.mark.parametrize(
    "text",
    ["数量 120", "外径 168.3 mm", "WT 7.11", "納期 2027-02-15", "Item 3", "SCH40"],
)
def test_tc163_numbers_without_a_currency_are_not_masked(text: str) -> None:
    assert Masker(["EPC-P Engineering"]).mask(text) == text


def test_tc163_restoring_gives_back_exactly_the_original() -> None:
    masker = Masker(["EPC-P Engineering", "Nihon Plant"])
    original = "EPC-P Engineering 向け、単価 US$ 1,250.00、Nihon Plant 経由、合計 ¥120,000"

    masked = masker.mask(original)

    assert "EPC-P" not in masked and "1,250" not in masked
    assert masker.restore(masked) == original


def test_tc163_tokens_not_in_the_table_are_left_as_they_are() -> None:
    masker = Masker(["EPC-P Engineering"])

    assert masker.restore("[CLIENT_A] と [CLIENT_C] と [PRICE_9]") == (
        "EPC-P Engineering と [CLIENT_C] と [PRICE_9]"
    )


def test_tc163_price_cells_of_xlsx_are_masked_by_their_header() -> None:
    masker = Masker([])
    cells = [
        {"sheet": "S", "address": "A1", "value": "Qty"},
        {"sheet": "S", "address": "B1", "value": "単価"},
        {"sheet": "S", "address": "C1", "value": "Unit Price (JPY)"},
        {"sheet": "S", "address": "A2", "value": "120"},
        {"sheet": "S", "address": "B2", "value": "980"},
        {"sheet": "S", "address": "C2", "value": "980"},
    ]
    columns = Masker.price_columns(cells)

    masked = [masker.mask_cell(cell, columns) for cell in cells]

    assert columns == {("S", "B"), ("S", "C")}
    assert [cell["value"] for cell in masked] == [
        "Qty",
        "単価",
        "Unit Price (JPY)",
        "120",
        "[PRICE_1]",
        "[PRICE_1]",
    ]
    assert masker.restore("[PRICE_1]") == "980"


def test_tc163_masking_json_masks_every_string_and_keeps_the_shape() -> None:
    masker = Masker(["EPC-P Engineering"])
    value = {"file_name": "RFQ_EPC-P Engineering.eml", "lines": [{"no": 1, "text": "¥5,000"}]}

    assert masker.mask_json(value) == {
        "file_name": "RFQ_[CLIENT_A].eml",
        "lines": [{"no": 1, "text": "[PRICE_1]"}],
    }


def test_tc163_raw_values_are_found_in_arguments_but_tokens_are_not() -> None:
    masker = Masker(["EPC-P Engineering"])

    assert masker.contains_raw('{"rem": "epc-p engineering 向け"}')
    assert masker.contains_raw('{"rem": "¥120,000"}')
    assert not masker.contains_raw('{"rem": "[CLIENT_A] 向け [PRICE_1]", "qty": "120"}')


def test_tc163_examples_use_example_tokens_without_numbers() -> None:
    examples = ExampleMasker(["Old Client Ltd"])

    assert examples.mask("Old Client Ltd 向け ¥3,000 と US$ 5") == (
        "[CLIENT_EXAMPLE] 向け [PRICE_EXAMPLE] と [PRICE_EXAMPLE]"
    )


def test_long_runs_of_digits_are_masked_in_linear_time() -> None:
    """価格の正規表現が、数字の長い並びで二乗の時間にならない（レビューの指摘 2）。"""
    import time

    masker = Masker([])
    started = time.perf_counter()

    masked = masker.mask("1" * 20000 + " と ¥1,250")

    assert time.perf_counter() - started < 0.5
    assert masked.endswith("と [PRICE_1]")


def test_short_customer_names_do_not_break_tokens_and_restore_exactly() -> None:
    """短い名前が、先に置いた伏せ字の中の文字を置き換えない（監査 L-1）。"""
    masker = Masker(["ACME", "A"])

    masked = masker.mask("ACME and A team")

    assert masked == "[CLIENT_A] [CLIENT_B]nd [CLIENT_B] te[CLIENT_B]m"
    assert "[CLIENT_[" not in masked


def test_only_the_header_row_decides_price_columns() -> None:
    """表の下の TOTAL の行で、品名の列が価格の列にならない（レビューの指摘 3）。"""
    cells = [
        {"sheet": "S", "address": "B4", "value": "Description"},
        {"sheet": "S", "address": "C4", "value": "Unit Price"},
        {"sheet": "S", "address": "B5", "value": 'SMLS PIPE 4" SCH40'},
        {"sheet": "S", "address": "C5", "value": "980"},
        {"sheet": "S", "address": "B20", "value": "TOTAL"},
        {"sheet": "S", "address": "C20", "value": "98000"},
    ]

    assert Masker.price_columns(cells) == {("S", "C")}
