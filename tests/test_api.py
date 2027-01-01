import pytest

from nhsrx.api import ApiError, parse_reply, table_name


def reply(**result):
    return {"success": True, "result": result}


def test_rows_are_returned():
    assert parse_reply(reply(records=[{"ITEMS": 1}])) == [{"ITEMS": 1}]


def test_rows_nested_one_level_down_are_returned():
    assert parse_reply(reply(result={"records": [{"ITEMS": 2}]})) == [{"ITEMS": 2}]


def test_over_limit_reply_is_not_read_as_no_prescribing():
    with pytest.raises(ApiError, match="row limit"):
        parse_reply(reply(records=[], records_truncated="true"), allow_empty=True)


def test_empty_reply_raises_unless_allowed():
    with pytest.raises(ApiError, match="no rows"):
        parse_reply(reply(records=[]))
    assert parse_reply(reply(records=[]), allow_empty=True) == []


def test_failure_raises():
    with pytest.raises(ApiError, match="failure"):
        parse_reply({"success": False, "error": {"message": "bad column"}})


def test_table_names_switch_in_november_2020():
    assert table_name(2020, 10) == "EPD_202010"
    assert table_name(2020, 11) == "EPD_SNOMED_202011"
