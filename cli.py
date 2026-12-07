"""Командная строка, чтобы пользоваться модулем без API.

Примеры:
  python cli.py make-code
  python cli.py stamp samples/room.jpg A1B2C3D4 samples/room_qr.jpg
  python cli.py verify samples/room_qr.jpg A1B2C3D4 "2026-12-07 10:00" "2026-12-07 18:00"
  python cli.py defects samples/table.jpg --out samples/table_boxes.jpg
"""
import argparse
import json
from datetime import datetime

from verify.code_check import draw_qr, make_code
from verify.defects import detect_defects, draw_defects
from verify.verdict import protocol_text, verify_photo


def dt(s: str) -> datetime:
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(f"не понимаю дату: {s}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("make-code")

    s = sub.add_parser("stamp"); s.add_argument("photo"); s.add_argument("code"); s.add_argument("out")

    v = sub.add_parser("verify")
    v.add_argument("photo"); v.add_argument("code"); v.add_argument("start", type=dt); v.add_argument("end", type=dt)
    v.add_argument("--sha256"); v.add_argument("--defects", action="store_true"); v.add_argument("--json", action="store_true")

    d = sub.add_parser("defects"); d.add_argument("photo"); d.add_argument("--out")

    a = ap.parse_args()
    if a.cmd == "make-code":
        print(make_code())
    elif a.cmd == "stamp":
        draw_qr(a.photo, a.code, a.out); print("сохранено:", a.out)
    elif a.cmd == "verify":
        r = verify_photo(a.photo, a.code, a.start, a.end, expected_sha256=a.sha256, with_defects=a.defects)
        print(json.dumps(r, ensure_ascii=False, indent=2) if a.json else protocol_text(r))
    elif a.cmd == "defects":
        r = detect_defects(a.photo)
        print(json.dumps(r, ensure_ascii=False, indent=2))
        if a.out:
            draw_defects(a.photo, r["defects"], a.out); print("картинка с рамками:", a.out)


if __name__ == "__main__":
    main()
