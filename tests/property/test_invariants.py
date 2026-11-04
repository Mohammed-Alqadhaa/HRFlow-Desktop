"""Property-based tests for data-integrity invariants."""

import csv
import string
from decimal import Decimal

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from hrflow.cleaning.cleaner import CleaningConfig, clean
from hrflow.comparison.compare import CompareConfig, compare_datasets
from hrflow.demo import synthetic as S
from hrflow.importers import load
from hrflow.merging.merge import MergeConfig, merge_datasets
from hrflow.utils.sanitize import escape_formula, is_formula_like
from hrflow.validation.values import parse_decimal
from tests.conftest import make_ds

text = st.text(alphabet=string.ascii_letters + string.digits + " -_/.,'=+@أبتثجحخ٠١٢", max_size=12)
cell = st.one_of(st.none(), text)
SETTINGS = settings(
    max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)


@st.composite
def tables(draw, min_rows=0, max_rows=25):
    ncols = draw(st.integers(1, 5))
    cols = [f"C{i}" for i in range(ncols)]
    rows = draw(
        st.lists(st.lists(cell, min_size=ncols, max_size=ncols), min_size=min_rows, max_size=max_rows)
    )
    return cols, rows


@SETTINGS
@given(tables())
def test_cleaning_never_drops_non_empty_rows(tbl):
    cols, rows = tbl
    ds = make_ds(cols, rows)
    res = clean(ds, CleaningConfig(trim_whitespace=True, remove_empty_rows=True))
    non_empty = sum(1 for r in rows if any(v is not None and v.strip() for v in r))
    assert res.stats["output_records"] == non_empty
    removed = [c for c in res.changes if c.kind == "removed"]
    assert len(removed) == len(rows) - non_empty  # every removed row is listed


@SETTINGS
@given(tables(min_rows=1))
def test_compare_with_itself_has_no_changes(tbl):
    cols, rows = tbl
    rows = [[str(i), *r[1:]] for i, r in enumerate(rows)]  # unique key in first column
    ds = make_ds(cols, rows)
    res = compare_datasets(ds, ds, CompareConfig([cols[0]]))
    assert res.output("out.cell_changes").height == 0
    assert dict(res.extra_stats)["stat.unchanged"] == len(rows)


@SETTINGS
@given(st.lists(tables(), min_size=2, max_size=4))
def test_merge_keeps_every_record(tbls):
    datasets = [make_ds(c, r, label=f"f{i}.xlsx") for i, (c, r) in enumerate(tbls)]
    res = merge_datasets(datasets, MergeConfig())
    assert res.output("out.merged_data").height == sum(len(r) for _c, r in tbls)


@SETTINGS
@given(
    st.lists(
        st.lists(
            st.one_of(st.none(), st.text(alphabet=string.digits + "abc ", min_size=1, max_size=8)),
            min_size=2,
            max_size=2,
        ),
        min_size=1,
        max_size=30,
    )
)
def test_csv_import_round_trip_preserves_values(tmp_path_factory, rows):
    path = tmp_path_factory.mktemp("rt") / "rt.csv"
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["ID", "Value"])
        for r in rows:
            w.writerow(["" if v is None else v for v in r])
    ds = load(path)
    expected = [[None if (v is None or v == "") else v for v in r] for r in rows]
    while expected and all(v is None for v in expected[-1]):
        expected.pop()  # trailing empty rows are reported, not imported
    assert [list(t) for t in ds.df.select("ID", "Value").rows()] == expected


@SETTINGS
@given(st.decimals(allow_nan=False, allow_infinity=False, places=2, min_value=-(10**9), max_value=10**9))
def test_decimal_parse_round_trip(d):
    assert parse_decimal(format(d, "f")) == d
    assert parse_decimal(f"{d:,.2f}") == d.quantize(Decimal("0.01"))


@SETTINGS
@given(st.text(max_size=20))
def test_escaped_values_are_never_formula_like(s):
    out = escape_formula(s)
    assert out is not None
    assert not is_formula_like(out) or out == s
    if is_formula_like(s):
        assert out.startswith("'")


def test_leading_zero_ids_survive_excel_round_trip(tmp_path):
    t = S.Table(["ID"], [[f"{i:06d}"] for i in range(200)])
    p = S.write_xlsx(tmp_path / "ids.xlsx", {"S": t})
    assert load(p).df["ID"].to_list() == [f"{i:06d}" for i in range(200)]
