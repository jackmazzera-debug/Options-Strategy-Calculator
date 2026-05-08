import time
import logging
import requests
from datetime import datetime, date, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

_cache = {}
CACHE_TTL = 300


def _cache_get(key):
    if key in _cache:
        val, ts = _cache[key]
        if time.time() - ts < CACHE_TTL:
            return val
    return None


def _cache_set(key, val):
    _cache[key] = (val, time.time())


_nyse_cal = None


def _get_nyse_cal():
    global _nyse_cal
    if _nyse_cal is None:
        import exchange_calendars as xcals
        _nyse_cal = xcals.get_calendar("XNYS")
    return _nyse_cal


def _is_market_closed() -> bool:
    import pandas as pd
    cal = _get_nyse_cal()
    et = ZoneInfo("America/New_York")
    now = datetime.now(et)
    today = pd.Timestamp(now.date())
    if not cal.is_session(today):
        return True
    open_time = cal.session_open(today)
    close_time = cal.session_close(today)
    now_ts = pd.Timestamp(now)
    if now_ts < open_time or now_ts >= close_time:
        return True
    return False


def get_quote(ticker: str) -> dict:
    import yfinance as yf
    key = f"quote:{ticker}"
    cached = _cache_get(key)
    if cached:
        return cached

    warnings = []
    try:
        t = yf.Ticker(ticker)
        info = t.info
        spot = info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose")
        if spot is None:
            hist = t.history(period="1d")
            if not hist.empty:
                spot = float(hist["Close"].iloc[-1])
        result = {
            "ticker": ticker.upper(),
            "spot": float(spot) if spot else None,
            "name": info.get("shortName", ticker.upper()),
            "exchange": info.get("exchange", ""),
            "currency": info.get("currency", "USD"),
            "timestamp": datetime.now().isoformat(),
            "source": "Yahoo Finance",
            "warnings": warnings,
        }
        if result["spot"] is None:
            warnings.append("Could not fetch spot price from Yahoo Finance")
        _cache_set(key, result)
        return result
    except Exception as e:
        logger.warning(f"Yahoo Finance quote failed for {ticker}: {e}")
        warnings.append(f"Yahoo Finance failed: {str(e)}")
        return {
            "ticker": ticker.upper(),
            "spot": None,
            "name": ticker.upper(),
            "exchange": "",
            "currency": "USD",
            "timestamp": datetime.now().isoformat(),
            "source": "manual",
            "warnings": warnings,
        }


def get_dividend_yield(ticker: str) -> dict:
    import yfinance as yf
    key = f"div:{ticker}"
    cached = _cache_get(key)
    if cached:
        return cached

    warnings = []
    try:
        t = yf.Ticker(ticker)
        info = t.info
        ttm_dividend = info.get("trailingAnnualDividendRate", 0)
        spot = info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose", 0)

        trailing_yield = info.get("trailingAnnualDividendYield")
        yf_yield = info.get("dividendYield")

        if trailing_yield and trailing_yield > 0:
            div_yield = trailing_yield
        elif yf_yield is not None and yf_yield > 0:
            if yf_yield > 1:
                div_yield = yf_yield / 100.0
            else:
                div_yield = yf_yield
        elif ttm_dividend and spot:
            div_yield = ttm_dividend / spot
        else:
            div_yield = 0.0

        result = {
            "ticker": ticker.upper(),
            "dividend_yield": float(div_yield) if div_yield else 0.0,
            "ttm_dividend": float(ttm_dividend) if ttm_dividend else 0.0,
            "source": "Yahoo Finance",
            "timestamp": datetime.now().isoformat(),
            "warnings": warnings,
        }
        _cache_set(key, result)
        return result
    except Exception as e:
        logger.warning(f"Dividend fetch failed for {ticker}: {e}")
        warnings.append(f"Dividend data failed: {str(e)}")
        return {
            "ticker": ticker.upper(),
            "dividend_yield": 0.0,
            "ttm_dividend": 0.0,
            "source": "manual",
            "timestamp": datetime.now().isoformat(),
            "warnings": warnings,
        }


def get_options_chain(ticker: str) -> dict:
    import yfinance as yf
    from server.services.pricing import implied_vol, year_fraction

    key = f"options:{ticker}"
    cached = _cache_get(key)
    if cached:
        return cached

    warnings = []
    try:
        t = yf.Ticker(ticker)
        info = t.info or {}
        spot = _safe_float(info.get("regularMarketPrice", 0)) or _safe_float(info.get("currentPrice", 0)) or _safe_float(info.get("previousClose", 0))
        div_yield = _safe_float(info.get("dividendYield", 0))
        rfr = 0.04

        market_closed = _is_market_closed()
        iv_source = "computed" if market_closed else "yahoo"

        all_expirations = list(t.options)
        chains = {}
        fetched_expirations = []
        today = date.today()
        for exp in all_expirations:
            try:
                chain = t.option_chain(exp)
                exp_date = datetime.strptime(exp, "%Y-%m-%d").date()
                T = year_fraction(today, exp_date)

                calls = []
                for _, row in chain.calls.iterrows():
                    bid_val = _safe_float(row.get("bid", 0))
                    ask_val = _safe_float(row.get("ask", 0))
                    last_val = _safe_float(row.get("lastPrice", 0))
                    strike = _safe_float(row.get("strike", 0))
                    yahoo_iv = _safe_float(row.get("impliedVolatility", 0))
                    display_bid = bid_val if bid_val > 0 else last_val
                    display_ask = ask_val if ask_val > 0 else last_val

                    if market_closed:
                        mid_price = (display_bid + display_ask) / 2 if display_bid > 0 and display_ask > 0 else last_val
                        computed_iv = None
                        if spot > 0 and strike > 0 and mid_price > 0 and T > 0:
                            computed_iv = implied_vol(spot, strike, rfr, div_yield, T, mid_price, "call")
                        final_iv = computed_iv if computed_iv is not None else (yahoo_iv if yahoo_iv > 0 else None)
                    else:
                        final_iv = yahoo_iv if yahoo_iv > 0 else None

                    calls.append({
                        "strike": strike,
                        "lastPrice": last_val,
                        "bid": display_bid,
                        "ask": display_ask,
                        "raw_bid": bid_val,
                        "raw_ask": ask_val,
                        "volume": _safe_int(row.get("volume", 0)),
                        "openInterest": _safe_int(row.get("openInterest", 0)),
                        "impliedVolatility": final_iv,
                    })
                puts = []
                for _, row in chain.puts.iterrows():
                    bid_val = _safe_float(row.get("bid", 0))
                    ask_val = _safe_float(row.get("ask", 0))
                    last_val = _safe_float(row.get("lastPrice", 0))
                    strike = _safe_float(row.get("strike", 0))
                    yahoo_iv = _safe_float(row.get("impliedVolatility", 0))
                    display_bid = bid_val if bid_val > 0 else last_val
                    display_ask = ask_val if ask_val > 0 else last_val

                    if market_closed:
                        mid_price = (display_bid + display_ask) / 2 if display_bid > 0 and display_ask > 0 else last_val
                        computed_iv = None
                        if spot > 0 and strike > 0 and mid_price > 0 and T > 0:
                            computed_iv = implied_vol(spot, strike, rfr, div_yield, T, mid_price, "put")
                        final_iv = computed_iv if computed_iv is not None else (yahoo_iv if yahoo_iv > 0 else None)
                    else:
                        final_iv = yahoo_iv if yahoo_iv > 0 else None

                    puts.append({
                        "strike": strike,
                        "lastPrice": last_val,
                        "bid": display_bid,
                        "ask": display_ask,
                        "raw_bid": bid_val,
                        "raw_ask": ask_val,
                        "volume": _safe_int(row.get("volume", 0)),
                        "openInterest": _safe_int(row.get("openInterest", 0)),
                        "impliedVolatility": final_iv,
                    })
                chains[exp] = {"calls": calls, "puts": puts}
                fetched_expirations.append(exp)
            except Exception as chain_err:
                logger.warning(f"Skipping expiration {exp} for {ticker}: {chain_err}")

        result = {
            "ticker": ticker.upper(),
            "expirations": fetched_expirations,
            "chains": chains,
            "source": "Yahoo Finance",
            "timestamp": datetime.now().isoformat(),
            "warnings": warnings,
            "market_closed": market_closed,
            "iv_source": iv_source,
        }
        _cache_set(key, result)
        return result
    except Exception as e:
        logger.warning(f"Options chain failed for {ticker}: {e}")
        warnings.append(f"Options chain failed: {str(e)}")
        return {
            "ticker": ticker.upper(),
            "expirations": [],
            "chains": {},
            "source": "manual",
            "timestamp": datetime.now().isoformat(),
            "warnings": warnings,
        }


def get_treasury_curve() -> dict:
    key = "treasury_curve"
    cached = _cache_get(key)
    if cached:
        return cached

    warnings = []
    rate_spec = [
        ("1 Mo",        1/12,   "1M"),
        ("2 Mo",        2/12,   "2M"),
        ("3 Mo",        3/12,   "3M"),
        ("4 Mo",        4/12,   "4M"),
        ("6 Mo",        6/12,   "6M"),
        ("1 Yr",        1,      "1Y"),
        ("2 Yr",        2,      "2Y"),
        ("3 Yr",        3,      "3Y"),
        ("5 Yr",        5,      "5Y"),
        ("7 Yr",        7,      "7Y"),
        ("10 Yr",       10,     "10Y"),
        ("20 Yr",       20,     "20Y"),
        ("30 Yr",       30,     "30Y"),
    ]

    try:
        now = datetime.now()
        year = now.year
        month_str = f"{year}{now.month:02d}"
        url = f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/all/{month_str}?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv"
        resp = requests.get(url, timeout=10)
        if resp.status_code != 200 or len(resp.text.strip().split("\n")) <= 1:
            prev_month = now.month - 1 if now.month > 1 else 12
            prev_year = year if now.month > 1 else year - 1
            month_str = f"{prev_year}{prev_month:02d}"
            url = f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/all/{month_str}?type=daily_treasury_yield_curve&field_tdr_date_value={prev_year}&page&_format=csv"
            resp = requests.get(url, timeout=10)
        if resp.status_code == 200:
            lines = resp.text.strip().split("\n")
            if len(lines) > 1:
                headers = [h.strip().strip('"') for h in lines[0].split(",")]
                last_row = [v.strip().strip('"') for v in lines[1].split(",")]
                valid = []
                for col_name, mat_yr, label in rate_spec:
                    try:
                        idx = headers.index(col_name)
                        rate_val = float(last_row[idx]) / 100.0
                        valid.append((mat_yr, rate_val, label))
                    except (ValueError, IndexError):
                        continue
                if valid:
                    result = {
                        "maturities": [v[0] for v in valid],
                        "rates": [v[1] for v in valid],
                        "labels": [v[2] for v in valid],
                        "date": last_row[0] if last_row else now.strftime("%m/%d/%Y"),
                        "source": "US Treasury",
                        "timestamp": now.isoformat(),
                        "warnings": warnings,
                    }
                    _cache_set(key, result)
                    return result
    except Exception as e:
        logger.warning(f"Treasury direct failed: {e}")
        warnings.append(f"Treasury direct failed: {str(e)}")

    fallback_maturities = [v[1] for v in rate_spec]
    fallback_labels = [v[2] for v in rate_spec]
    default_rates = [0.037, 0.037, 0.037, 0.037, 0.036, 0.035, 0.036, 0.036, 0.038, 0.040, 0.043, 0.048, 0.049]
    warnings.append("Using fallback Treasury rates")
    result = {
        "maturities": fallback_maturities,
        "rates": default_rates,
        "labels": fallback_labels,
        "date": datetime.now().strftime("%m/%d/%Y"),
        "source": "fallback",
        "timestamp": datetime.now().isoformat(),
        "warnings": warnings,
    }
    _cache_set(key, result)
    return result


def _is_nan(val):
    try:
        import math
        return math.isnan(float(val))
    except (TypeError, ValueError):
        return False


def _safe_float(val, default=0.0):
    import math
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return default
        return f
    except (TypeError, ValueError):
        return default


def _safe_int(val, default=0):
    import math
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return default
        return int(f)
    except (TypeError, ValueError):
        return default
