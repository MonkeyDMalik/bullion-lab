"""Deterministic bid-bar research simulator; fractional ounces, no live execution."""
import copy
import json
from pathlib import Path
import math
import pandas as pd
from .data import eligible


def simulate(minutes, orders, market, window, scenario, contract=None):
    c = copy.deepcopy(contract) if contract is not None else json.loads((Path(__file__).with_name('risk_contract.json')).read_text())
    if window not in c['session']:
        raise ValueError('Unknown window')
    s = c['scenarios'][scenario]
    spread = s[market]['spread_usd_per_oz']; slip = s[market]['slippage_usd_per_oz_per_side']
    fee = s['commission_bps_per_side'] / 10000
    rate = s['annual_funding_rate'] / c['funding']['day_count']
    tz = c['daily_timezone']
    idx = minutes.index
    if not isinstance(idx, pd.DatetimeIndex) or idx.tz is None or idx.has_duplicates or not idx.is_monotonic_increasing or idx.hasnans:
        raise ValueError('Sorted unique aware minute index required')
    if not (idx == idx.floor('min')).all() or 'is_tradable' not in minutes:
        raise ValueError('Aligned minutes and explicit tradability required')
    bars = minutes.copy(); bars.index = idx.tz_convert('UTC')
    valid = eligible(bars) & bars.is_tradable.eq(True)
    queue = []
    for original in orders:
        o = dict(original)
        for key in ('release_at', 'expires_at'):
            t = pd.Timestamp(o[key])
            if t.tzinfo is None: raise ValueError('Aware order timestamps required')
            o[key] = t.tz_convert('UTC')
        if o['expires_at'] <= o['release_at'] or o['direction'] not in (-1, 1): raise ValueError('Invalid order')
        if not math.isfinite(float(o.get('target_r', 2))) or o.get('target_r', 2) <= 0 or not math.isfinite(float(o.get('max_hold_minutes', c['pilot_max_holding_minutes']))) or o.get('max_hold_minutes', c['pilot_max_holding_minutes']) <= 0:
            raise ValueError('Positive finite target and holding limit required')
        queue.append(o)
    if len({str(o['setup_id']) for o in queue}) != len(queue):
        raise ValueError('Unique setup_id required')
    queue.sort(key=lambda o: (o['release_at'], str(o['setup_id'])))
    cash = float(c['initial_equity_usd']); pos = None; trades = []; logs = []; curve = []
    day = None; day_start = cash; entries = losses = 0; blocked = False; last_bid = None; cursor = 0
    def exit_price(bid, direction): return bid - slip if direction == 1 else bid + spread + slip
    def liquidation(bid):
        if pos is None: return cash
        price = exit_price(bid, pos['direction'])
        return cash + pos['quantity'] * pos['direction'] * (price-pos['entry_price']) - abs(pos['quantity']*price)*fee
    def fund(t):
        nonlocal cash
        if pos is None: return
        while pos['_roll'] <= t:
            r = pos['_roll']; units = c['funding']['wednesday_multiplier'] if r.weekday() == 2 else c['funding']['other_days_multiplier']
            debit = pos['quantity'] * pos['entry_price'] * rate * units
            pos['funding'] += debit; cash -= debit
            pos['_roll'] += pd.Timedelta(days=1)
    def clock(t, bid):
        nonlocal day, day_start, entries, losses, blocked
        local = t.tz_convert(tz)
        if day is None:
            day = local.normalize(); day_start = liquidation(bid)
        while local.date() > day.date():
            boundary = day + pd.DateOffset(days=1)
            fund(boundary.tz_convert('UTC'))
            day_start = liquidation(bid if boundary.tz_convert('UTC') == t else (last_bid if last_bid is not None else bid))
            day = boundary; entries = losses = 0; blocked = False
        fund(t)
    def check_gate(bid):
        nonlocal blocked
        if liquidation(bid) <= day_start * (1-c['daily_loss_fraction']): blocked = True
    def close(t, bid, reason):
        nonlocal pos, cash, losses, blocked
        fund(t)
        price = exit_price(bid, pos['direction']); q = pos['quantity']
        commission = abs(q*price)*fee
        gross = q*pos['direction']*(price-pos['entry_price'])
        cash += gross-commission
        net = gross-commission-pos['entry_commission']-pos['funding']
        trade = {k:v for k,v in pos.items() if not k.startswith('_')}
        trade.update(exit_at=t.isoformat(), exit_price=price, exit_reason=reason, exit_commission=commission, gross_pnl=gross, net_pnl=net, equity_after=cash,
                     delayed_exit=reason in ('max_hold','session_end') and t > pos['_deadline'])
        trades.append(trade); losses += int(net < 0); pos = None
        if cash <= day_start*(1-c['daily_loss_fraction']): blocked = True
    for row in bars.loc[valid].itertuples():
        t = row.Index
        bid = float(row.open); clock(t, bid)
        if pos is not None:
            d = pos['direction']; stop = pos['stop']; target = pos['target']
            if d*(bid-stop) <= 0: close(t, bid, 'gap_stop')
            elif d*(bid-target) >= 0: close(t, target, 'target')
            elif liquidation(bid) <= 0: close(t, bid, 'nonpositive_equity')
            elif t >= pos['_deadline']: close(t, bid, pos['_deadline_reason'])
        check_gate(bid)
        while cursor < len(queue) and queue[cursor]['release_at'] <= t:
            o = queue[cursor]; cursor += 1
            reason = None
            if t >= o['expires_at']: reason = 'expired'
            elif pos is not None: reason = 'position_open'
            elif cash <= 0: reason = 'nonpositive_equity'
            elif blocked: reason = 'daily_loss_gate'
            elif losses >= c['max_losses_per_day']: reason = 'loss_limit'
            elif entries >= c['max_entries_per_day']: reason = 'entry_limit'
            elif window == 'berlin_08_18' and not ('08:00' <= t.tz_convert(tz).strftime('%H:%M') < '18:00'): reason = 'outside_session'
            d = o['direction']
            base_stop = float(o['base_stop'] if 'base_stop' in o else o['stop'])
            multiplier = float(o.get('stop_multiplier', 1.0))
            if not math.isfinite(multiplier) or multiplier <= 0:
                raise ValueError('Positive finite stop multiplier required')
            # Bid versus the frozen base stop. A wider variant must not heal a stop
            # that the entry bid has already crossed.
            distance = d*(bid-base_stop)
            if reason is None and (not math.isfinite(base_stop) or distance <= 0): reason = 'invalid_stop'
            if reason is not None:
                logs.append(dict(setup_id=o['setup_id'], at=t.isoformat(), status=reason)); continue
            entry = bid+spread+slip if d == 1 else bid-slip
            distance0 = d*(entry-base_stop)
            # m=1 must keep S0 bit-for-bit. entry-(entry-S0) is not always S0.
            stop = base_stop if multiplier == 1 else entry - d*multiplier*distance0
            if not math.isfinite(distance0) or distance0 <= 0 or not math.isfinite(stop) or d*(bid-stop) <= 0:
                logs.append(dict(setup_id=o['setup_id'], at=t.isoformat(), status='invalid_stop')); continue
            stopfill = exit_price(stop,d)
            reserve = entry*rate*c['funding']['sizing_reserve_daily_units'] if window == 'all_available' else 0
            unitrisk = d*(entry-stopfill)+fee*(abs(entry)+abs(stopfill))+reserve
            q = min(cash*c['risk_fraction']/unitrisk, cash*c['max_notional_to_equity']/entry)
            hold = t+pd.Timedelta(minutes=o.get('max_hold_minutes',c['pilot_max_holding_minutes']))
            deadline = hold; deadline_reason = 'max_hold'
            if window == 'berlin_08_18':
                end = pd.Timestamp(str(t.tz_convert(tz).date())+' 18:00', tz=tz)
                end = end.tz_convert('UTC')
                if end < deadline: deadline=end; deadline_reason='session_end'
            roll = t.normalize()+pd.Timedelta(hours=22)
            if roll <= t: roll += pd.Timedelta(days=1)
            commission = q*entry*fee
            target_r = o.get('target_r', 2)
            pos = dict(setup_id=o['setup_id'],strategy_id=o['strategy_id'],direction=d,market=market,window=window,scenario=scenario,
                       entry_at=t.isoformat(),entry_price=entry,entry_bid=bid,stop=stop,base_stop=base_stop,
                       stop_multiplier=multiplier,target_r=target_r,target=entry+d*abs(entry-stop)*target_r,quantity=q,
                       entry_commission=commission,funding=0.0,ambiguous_stop_target=False,planned_risk=q*unitrisk,
                       entry_equity=cash,risk_budget=cash*c['risk_fraction'],
                       release_at=o['release_at'].isoformat(),expires_at=o['expires_at'].isoformat(),
                       _roll=roll,_deadline=deadline,_deadline_reason=deadline_reason)
            cash -= commission; entries += 1
            logs.append(dict(setup_id=o['setup_id'],at=t.isoformat(),status='filled'))
        end = t+pd.Timedelta(minutes=1)
        # OHLC range is only known at minute END. Intrabar exits use that honest timestamp.
        if pos is not None:
            d=pos['direction']; stop=pos['stop']; target=pos['target']
            stop_hit = row.low <= stop if d == 1 else row.high >= stop
            target_hit = row.high >= target if d == 1 else row.low <= target
            # Mark the modeled fill at a coincident daily reset, never the later
            # bar close of a position that the stop/target already liquidated.
            modeled_mark = stop if stop_hit else target if target_hit else float(row.close)
            clock(end,modeled_mark)
            pos['ambiguous_stop_target'] = bool(stop_hit and target_hit)
            if stop_hit: close(end,stop,'stop')
            elif target_hit: close(end,target,'target')
            elif liquidation(float(row.close)) <= 0: close(end,float(row.close),'nonpositive_equity')
        else: clock(end,float(row.close))
        check_gate(float(row.close))
        last_bid=float(row.close)
        curve.append(dict(at=end.isoformat(),equity=liquidation(last_bid),cash=cash,daily_gate=bool(blocked)))
    if pos is not None:
        close(pd.Timestamp(curve[-1]['at']),last_bid,'end_of_data')
        curve[-1].update(equity=cash,cash=cash)
    for o in queue[cursor:]: logs.append(dict(setup_id=o['setup_id'],at=None,status='unobserved'))
    return dict(trades=trades,order_log=logs,equity=curve,ambiguous_stop_target_count=sum(tr['ambiguous_stop_target'] for tr in trades))
