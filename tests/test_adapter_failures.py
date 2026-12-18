"""T20 取数失败路径与七类错误码：EMPTY_BATCH 不得当作「无差异」。"""

from __future__ import annotations

import pytest

from icc.adapters.errors import ChargeAdapterError, ErrorCode, ERROR_HINTS
from icc.adapters.failures import DeferredItem, FetchOutcome, empty_batch_detail


def test_all_seven_error_codes_have_readable_hints() -> None:
    codes = [
        ErrorCode.COLUMN_MISSING, ErrorCode.PERMISSION_DENIED, ErrorCode.ENCODING_UNDETECTED,
        ErrorCode.EMPTY_BATCH, ErrorCode.TIMEOUT, ErrorCode.PARTIAL_SUCCESS, ErrorCode.UNAUTHORIZED,
    ]
    assert len(codes) == 7
    for code in codes:
        err = ChargeAdapterError(code=code, source="测试来源")
        assert err.headline, code
        assert err.remedy, code
        assert "来源" in str(err)
        assert code in ERROR_HINTS


def test_empty_batch_not_treated_as_no_difference() -> None:
    err = empty_batch_detail("2026-11")
    assert err.code == ErrorCode.EMPTY_BATCH
    assert "无差异" in str(err)  # 文案显式否认「无差异」结论
    assert "未出账" in str(err) or "已出账" in str(err)


def test_single_row_failure_does_not_interrupt_batch() -> None:
    outcome = FetchOutcome(records=["row1", "row2"])
    outcome.deferred.append(DeferredItem("ZD-BAD", "金额不可解析", ErrorCode.COLUMN_MISSING))
    outcome.assert_not_silent()
    assert len(outcome.records) == 2  # 其余条目照常产出
    assert "待补 1 条" in outcome.summary


def test_silent_empty_is_rejected() -> None:
    outcome = FetchOutcome()
    with pytest.raises(ChargeAdapterError) as excinfo:
        outcome.assert_not_silent()
    assert excinfo.value.code == ErrorCode.EMPTY_BATCH
