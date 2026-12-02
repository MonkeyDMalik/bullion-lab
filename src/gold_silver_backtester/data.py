"""UTC minute data. Eligibility is a conservative proxy, never proof of fills."""
from pathlib import Path
import numpy as np
import pandas as pd

OHLCV = ['open', 'high', 'low', 'close', 'volume']


def eligible(frame):
    p = frame[OHLCV]
    return (np.isfinite(p).all(axis=1) & (p[['open','high','low','close']] > 0).all(axis=1)
            & (p.volume > 0) & (p.high >= p[['open','close','low']].max(axis=1))
            & (p.low <= p[['open','close','high']].min(axis=1)))


def _utc(value):
    ts = pd.Timestamp(value)
    return ts.tz_localize('UTC') if ts.tzinfo is None else ts.tz_convert('UTC')


def load_minutes(path, start=None, end=None):
    """Read Date/OHLCV CSV, reject ambiguous timestamps/duplicates/order.

    Bounds are [start,end) in UTC (naive bounds explicitly interpreted UTC).
    Invalid price/volume rows remain visible but are never eligible. Source
    timestamps must carry a timezone; no silent assumption for source data.
    """
    pieces = []
    previous = None
    # Scan the entire file even for slices: invalid rows outside the selected
    # interval must retain the original fail-closed validation semantics.
    for frame in pd.read_csv(Path(path), chunksize=100_000):
        frame.columns = frame.columns.str.lower()
        timecol = 'date' if 'date' in frame else 'ts_start'
        if timecol not in frame or not set(OHLCV) <= set(frame):
            raise ValueError('Required Date/ts_start and OHLCV columns missing')
        raw = frame.pop(timecol).astype(str)
        if not raw.str.contains(r'(?:Z|[+-]\d{2}:?\d{2})$', regex=True).all():
            raise ValueError('Source timestamps must explicitly specify timezone')
        idx = pd.DatetimeIndex(pd.to_datetime(raw, utc=True, errors='raise', format='ISO8601'), name='ts_start')
        if idx.hasnans or idx.has_duplicates or not idx.is_monotonic_increasing or (len(idx) and previous is not None and idx[0] <= previous):
            raise ValueError('Timestamps must be valid, unique and increasing')
        if not (idx == idx.floor('min')).all():
            raise ValueError('Minute starts must align to UTC minute boundaries')
        if len(idx):
            previous = idx[-1]
        frame = frame[OHLCV].apply(pd.to_numeric, errors='raise').astype(float)
        frame.index = idx
        if start is not None:
            frame = frame.loc[frame.index >= _utc(start)]
        if end is not None:
            frame = frame.loc[frame.index < _utc(end)]
        frame['is_tradable'] = eligible(frame)
        pieces.append(frame)
    frame = pd.concat(pieces) if pieces else pd.DataFrame(columns=OHLCV + ['is_tradable'], index=pd.DatetimeIndex([], tz='UTC', name='ts_start'))
    frame.attrs['tradability'] = 'Conservative OHLCV eligibility proxy; execution unproven'
    return frame


def resample_closed(minutes, minutes_per_bar):
    """Aggregate complete eligible intervals, UTC-midnight aligned.

    No forward fill. Minute records represent closed minute bars. Caller must
    restrict available_at <= decision time; historical later bars are not
    automatically hidden. Pass only closed minute records in streaming use.
    """
    if isinstance(minutes_per_bar, bool) or not isinstance(minutes_per_bar, (int, np.integer)) or minutes_per_bar <= 0 or 1440 % minutes_per_bar:
        raise ValueError('Timeframe must be a positive integer divisor of 1440')
    idx = minutes.index
    if not isinstance(idx, pd.DatetimeIndex) or idx.tz is None or idx.hasnans or idx.has_duplicates or not idx.is_monotonic_increasing:
        raise ValueError('Unique, sorted timezone-aware minute index required')
    frame = minutes.copy()
    frame.index = idx.tz_convert('UTC')
    if not (frame.index == frame.index.floor('min')).all():
        raise ValueError('Minute alignment required')
    if 'is_tradable' not in frame:
        raise ValueError('Explicit is_tradable mask required')
    frame['_eligible'] = eligible(frame) & frame.is_tradable.eq(True)
    rule = f'{minutes_per_bar}min'
    groups = frame.resample(rule, origin='start_day', closed='left', label='left')
    out = groups.agg(open=('open','first'), high=('high','max'), low=('low','min'), close=('close','last'), volume=('volume','sum'), count=('close','size'), valid=('_eligible','sum'))
    out = out.loc[(out['count'] == minutes_per_bar) & (out.valid == minutes_per_bar), OHLCV].copy()
    out.index.name = 'ts_start'
    out['available_at'] = out.index + pd.Timedelta(minutes=int(minutes_per_bar))
    return out
