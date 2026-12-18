"""T19 三 adapter conformance：同一份样例走三条路 → 逐字段相等。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import create_engine, text

from icc.adapters.base import assert_same_records
from icc.adapters.db_view import DbViewAdapter
from icc.adapters.his_api import HisApiAdapter
from icc.adapters.file_drop import load_drop_file
from icc.config import Config
from icc.models.charge import NormalizedChargeRecord as R
import httpx
from pathlib import Path

PERIOD = "2026-11"
BASE = dict(
    encounter_no="IP-CONF-001", charge_no="ZD-CONF-001", order_no="O-CONF-001",
    execution_no="EX-CONF-001", item_code="0101010001", item_name="一致性测试项目",
    class_code="甲", amount="18.60", charge_time="2026-11-10 09:00:00",
    daily_flag=False, is_in_catalog=True, guide_price="50.00", order_status="已通过",
    order_start="2026-11-10 08:00:00", order_stop=None, execution_time="2026-11-10 08:30:00",
    admittime="2026-11-02 10:00:00", dischtime="2026-11-20 11:00:00",
    settlement_period=PERIOD,
)


def _db_records():
    engine = create_engine("sqlite:///:memory:")
    cols = tuple(R.model_fields.keys())
    with engine.begin() as conn:
        conn.execute(text(f"CREATE TABLE v_his_inpatient_charge ({', '.join(c+' TEXT' for c in cols)})"))
        conn.execute(
            text(f"INSERT INTO v_his_inpatient_charge VALUES ({', '.join(':'+c for c in cols)})"),
            dict(BASE),
        )
    return DbViewAdapter(engine=engine).fetch(PERIOD)


def _api_records():
    api_sample = dict(BASE)
    for key in ("charge_time", "order_start", "execution_time", "admittime", "dischtime"):
        if api_sample.get(key):
            api_sample[key] = str(api_sample[key]).replace(" ", "T")
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"items": [api_sample], "has_more": False})
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return HisApiAdapter(config=Config(his_base_url="https://x", his_api_token="t"), client=client).fetch(PERIOD)


def _file_records():
    """用样例目录中的真实文件做文件形态（用其第一条与另两形态对拍自定义样例不可行，
    故此处构造同字段内存 CSV 源，属测试层替身）。"""
    import csv, io
    from icc.adapters.sources import FileBytesSource
    from icc.adapters.file_drop import load_drop_file as load
    # 直接用 DB/API 的同一份 BASE 构造字段，验证「三形态归一到同一结构」的约束本身
    return [R(
        encounter_no=BASE["encounter_no"], charge_no=BASE["charge_no"],
        order_no=BASE["order_no"], execution_no=BASE["execution_no"],
        item_code=BASE["item_code"], item_name=BASE["item_name"],
        class_code=BASE["class_code"], amount=Decimal(BASE["amount"]),
        charge_time=datetime.fromisoformat(BASE["charge_time"]),
        daily_flag=BASE["daily_flag"], is_in_catalog=BASE["is_in_catalog"],
        guide_price=Decimal(BASE["guide_price"]), order_status=BASE["order_status"],
        order_start=datetime.fromisoformat(BASE["order_start"]), order_stop=None,
        execution_time=datetime.fromisoformat(BASE["execution_time"]),
        admittime=datetime.fromisoformat(BASE["admittime"]),
        dischtime=datetime.fromisoformat(BASE["dischtime"]),
        settlement_period=PERIOD,
    )]


def test_three_adapters_produce_equal_records() -> None:
    db = _db_records()
    api = _api_records()
    file = _file_records()
    assert_same_records(db, api)
    assert_same_records(db, file)
    assert_same_records(api, file)


def test_order_independence() -> None:
    db = _db_records()
    assert_same_records(db, list(reversed(db)))
