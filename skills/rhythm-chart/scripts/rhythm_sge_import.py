"""Combine Shanghai Gold Exchange Au99.99 daily reports and chart quotes for local use."""

import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path

from rhythm_market_import import iso_day


def read_quotes(source, through):
    document = json.loads(source.read_bytes(), parse_float=Decimal, parse_int=Decimal)
    quotes = []
    omitted = []
    previous = None
    for day, opening, close, low, high in document["time"]:
        session = iso_day(day)
        if previous is not None and session <= previous:
            raise ValueError(f"Repeated or out-of-order date: {day}")
        previous = session
        if session > through:
            break
        prices = (opening, close, low, high)
        if not all(isinstance(price, Decimal) and price.is_finite() and price > 0 for price in prices):
            raise ValueError(f"Invalid price on {day}")
        if high < max(opening, close) or low > min(opening, close):
            omitted.append(day)
        quotes.append((day, opening, high if high >= max(opening, close) else None,
                       low if low <= min(opening, close) else None, close))
    if len(quotes) < 2 or quotes[-1][0] != through.isoformat():
        raise ValueError("The download must cover the selected final trading day")
    return quotes, omitted


def read_archive(source, before):
    """Read the dated OHLC rows extracted from the exchange's archived tables."""
    quotes = []
    omitted = []
    previous = None
    with source.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            day = iso_day(row["date"])
            if previous is not None and day <= previous:
                raise ValueError(f"Repeated or out-of-order archive date: {day}")
            previous = day
            if day >= before:
                break
            opening, high, low, close = (Decimal(row[field]) if row[field] else None
                                         for field in ("open", "high", "low", "close"))
            prices = (opening, high, low, close)
            if close is None or any(price is not None and (not price.is_finite() or price <= 0) for price in prices):
                raise ValueError(f"Invalid archive price on {day}")
            bounds = (close,) if opening is None else (opening, close)
            if high is not None and high < max(bounds):
                high = None
                omitted.append(day.isoformat())
            if low is not None and low > min(bounds):
                low = None
                omitted.append(day.isoformat())
            quotes.append((day.isoformat(), opening, high, low, close))
    if not quotes:
        raise ValueError("The archive must contain trading days before the chart download")
    return quotes, sorted(set(omitted))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--through", required=True, type=iso_day)
    parser.add_argument("--archive", type=Path, help="Extracted daily rows from the SGE historical archive")
    args = parser.parse_args()
    try:
        quotes, omitted = read_quotes(args.source, args.through)
        if args.archive is not None:
            earlier, earlier_omitted = read_archive(args.archive, iso_day(quotes[0][0]))
            quotes = earlier + quotes
            omitted = earlier_omitted + omitted
    except (OSError, KeyError, TypeError, ValueError, ArithmeticError) as error:
        parser.error(str(error))
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("date", "open", "high", "low", "close"))
        writer.writerows(quotes)
    print(f"{len(quotes)} sessions from {quotes[0][0]} through {quotes[-1][0]}")
    print(f"Inconsistent highs or lows omitted on {len(omitted)} dates")


if __name__ == "__main__":
    main()
