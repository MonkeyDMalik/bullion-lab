import pandas as pd
import pytest
from gold_silver_backtester.data import load_minutes, resample_closed


def fixture(tmp_path, n=65, start='2020-03-29 00:00:00+00:00'):
    df = pd.DataFrame({'Date': pd.date_range(start, periods=n, freq='min'), 'Open': 10., 'High': 11., 'Low': 9., 'Close': 10.5, 'Volume': 1.})
    path = tmp_path / 'minutes.csv'
    df.to_csv(path,index=False)
    return path, df


def test_partial_and_availability(tmp_path):
    path,_ = fixture(tmp_path)
    bars = resample_closed(load_minutes(path),60)
    assert len(bars) == 1
    assert bars.available_at.iloc[0] == pd.Timestamp('2020-03-29 01:00Z')
    assert bars.loc[bars.available_at <= pd.Timestamp('2020-03-29 00:35Z')].empty


def test_mixed_valid_iso8601_precision(tmp_path):
    path = tmp_path / 'mixed.csv'
    path.write_text('Date,Open,High,Low,Close,Volume\n'
                    '2024-01-01T10:00:00+00:00,100,100,100,100,1\n'
                    '2024-01-01T10:01:00.000+00:00,100,100,100,100,1\n')
    frame = load_minutes(path)
    assert len(frame) == 2
    assert frame.is_tradable.all()
    assert frame.index[1] == pd.Timestamp('2024-01-01T10:01:00Z')


def test_missing_and_placeholder(tmp_path):
    path,df = fixture(tmp_path,120)
    df.loc[0,'Volume'] = 0
    df = df.drop(65)
    df.to_csv(path,index=False)
    minutes = load_minutes(path)
    assert not minutes.is_tradable.iloc[0]
    assert resample_closed(minutes,60).empty


@pytest.mark.parametrize('start',['2020-03-29 00:00Z','2020-10-25 00:00Z'])
def test_dst_utc_alignment(tmp_path,start):
    path,_ = fixture(tmp_path,240,start)
    bars = resample_closed(load_minutes(path),60)
    assert len(bars) == 4
    assert (bars.available_at.diff().dropna() == pd.Timedelta('1h')).all()
    assert resample_closed(load_minutes(path),240).index[0].hour == 0


def test_reject_duplicates_unsorted_naive(tmp_path):
    path,df = fixture(tmp_path,3)
    for bad in [pd.concat([df,df.iloc[:1]]),df.iloc[::-1],df.assign(Date=df.Date.dt.tz_localize(None))]:
        bad.to_csv(path,index=False)
        with pytest.raises(ValueError): load_minutes(path)


def test_bad_prices_and_bounds(tmp_path):
    path,df = fixture(tmp_path,4)
    df.loc[0,'High'] = 1
    df.loc[1,'Volume'] = -1
    df.loc[2,'Close'] = float('inf')
    df.to_csv(path,index=False)
    m = load_minutes(path)
    assert m.is_tradable.tolist() == [False,False,False,True]
    assert len(load_minutes(path,start=m.index[1],end=m.index[3])) == 2


def test_chunk_boundary_and_outside_slice_validation(tmp_path):
    path, df = fixture(tmp_path, 100_002)
    selected = load_minutes(path, start=df.Date.iloc[99_999], end=df.Date.iloc[100_001])
    assert list(selected.index) == list(df.Date.iloc[99_999:100_001])
    df.loc[100_000, 'Date'] = df.Date.iloc[99_999]
    df.to_csv(path, index=False)
    # A requested early slice does not hide an invalid later chunk boundary.
    with pytest.raises(ValueError, match='unique and increasing'):
        load_minutes(path, end=df.Date.iloc[2])


def test_utc_anchor_and_flat_positive_volume(tmp_path):
    path, df = fixture(tmp_path, 300, '2020-01-01 01:00:00+01:00')
    df[['Open', 'High', 'Low', 'Close']] = 10.
    df.to_csv(path, index=False)
    bars = resample_closed(load_minutes(path), 240)
    assert len(bars) == 1
    assert bars.index[0] == pd.Timestamp('2020-01-01 00:00Z')
    assert bars.available_at.iloc[0] == pd.Timestamp('2020-01-01 04:00Z')
    assert bars.volume.iloc[0] == 240.
