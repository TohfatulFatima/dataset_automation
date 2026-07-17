import pandas as pd

from dataset_automation.excel_io import read_table, write_xlsx


def test_read_csv(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("x,y\n1,a\n2,b\n")
    df = read_table(path)
    assert list(df.columns) == ["x", "y"]
    assert len(df) == 2


def test_write_then_read_xlsx_roundtrip(tmp_path):
    df = pd.DataFrame({"x": [1, 2], "y": ["a", "b"]})
    path = write_xlsx(df, tmp_path / "out" / "a.xlsx")
    assert path.exists()
    roundtripped = read_table(path)
    assert list(roundtripped["x"]) == [1, 2]


def test_read_unsupported_extension_raises(tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("hello")
    try:
        read_table(path)
        assert False, "expected ValueError"
    except ValueError:
        pass
