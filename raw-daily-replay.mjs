/**
 * Offline raw daily-candle replay for public stock_daily rows only.
 * Caller must obtain the exchange-confirmed latest completed session; the replay
 * does not infer holidays, presume historical availability, or emit trading results.
 */
function isDate(value) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const time = Date.parse(value + 'T00:00:00Z');
  return Number.isFinite(time) && new Date(time).toISOString().slice(0, 10) === value;
}

function price(value) {
  if (typeof value !== 'number' && (typeof value !== 'string' || !/^\d+(?:\.\d+)?$/.test(value))) return NaN;
  const v = Number(value);
  return Number.isFinite(v) && v > 0 ? v : NaN;
}

function rawVolume(value) {
  if (typeof value !== 'number' && (typeof value !== 'string' || !/^\d+$/.test(value))) return null;
  const v = Number(value);
  return Number.isSafeInteger(v) && v >= 0 ? v : null;
}

export function replayDailyBars(rows, { symbol, firstSession, asOfTaipeiDate, latestCompletedSession, step }) {
  if (!Array.isArray(rows) || typeof symbol !== 'string' || !/^[0-9][0-9A-Z]{3,7}$/.test(symbol)) {
    throw new TypeError('Invalid replay input');
  }
  if (![firstSession, asOfTaipeiDate, latestCompletedSession].every(isDate)
      || firstSession > latestCompletedSession || latestCompletedSession > asOfTaipeiDate
      || !Number.isSafeInteger(step) || step < 0) {
    throw new RangeError('Invalid replay bounds');
  }
  const eligible = new Map();
  const duplicates = new Set();
  for (const row of rows) {
    if (row?.symbol !== symbol || !isDate(row.trading_date)
        || row.trading_date < firstSession || row.trading_date > latestCompletedSession) continue;
    const {trading_date} = row;
    const [o, h, l, c] = [row.open, row.high, row.low, row.close].map(price);
    if (![o, h, l, c].every(Number.isFinite) || l > Math.min(o, c) || h < Math.max(o, c)) continue;
    if (eligible.has(trading_date)) duplicates.add(trading_date);
    eligible.set(trading_date, {
      trading_date, open: o, high: h, low: l, close: c, volume: rawVolume(row.volume),
    });
  }
  const bars = [...eligible.values()].sort((a, b) => a.trading_date.localeCompare(b.trading_date)).slice(0, step);
  if (bars.some(b => duplicates.has(b.trading_date))) throw new RangeError('Duplicate visible daily candle');
  return {
    symbol, price_basis: 'raw_unadjusted',
    interval: 'day',
    historical_availability_verified: false,
    displayed_step: bars.length,
    last_visible_session: bars.at(-1)?.trading_date ?? null,
    bars,
  };
}
