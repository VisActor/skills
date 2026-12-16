"""Convert an official FRED single-series daily CSV to workbench format."""

import argparse
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path


def iso_day(value):
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError(f"Expected YYYY-MM-DD: {value}")
    return day


def read_observations(source, series, start, end):
    if start > end:
        raise ValueError("Date range is reversed")

    observations = []
    previous = None
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, [])
        if header not in (["observation_date", series], ["DATE", series]):
            raise ValueError(f"Expected the single FRED series {series}, got {header}")
        for row in reader:
            if len(row) != 2:
                raise ValueError(f"Expected two columns at line {reader.line_num}")
            raw_day, value = row
            day = iso_day(raw_day)
            if previous is not None and day <= previous:
                raise ValueError(f"Repeated or out-of-order date: {raw_day}")
            previous = day
            if value in {"", "."}:
                continue
            try:
                number = Decimal(value)
            except InvalidOperation:
                raise ValueError(f"Invalid value for {raw_day}: {value}") from None
            if not number.is_finite():
                raise ValueError(f"Non-finite value for {raw_day}: {value}")
            if start <= day <= end:
                observations.append((raw_day, format(number, "f")))
    if len(observations) < 2:
        raise ValueError("The selected period must have at least two observations")
    return observations


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("series")
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--from", dest="start", required=True, type=iso_day)
    parser.add_argument("--through", dest="end", required=True, type=iso_day)
    args = parser.parse_args()
    try:
        observations = read_observations(args.source, args.series, args.start, args.end)
    except (ValueError, csv.Error) as error:
        parser.error(str(error))
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("date", "close"))
        writer.writerows(observations)
    print(f"{args.series}: {len(observations)} observations, {observations[0][0]} to {observations[-1][0]}")


if __name__ == "__main__":
    main()
