"""Tally the Idaho Commission of Pardons and Parole's monthly Notices of Action Taken.

Usage (from the repository root):
    python3 _tools/parse_parole_notices.py NOTICE.pdf [NOTICE.pdf ...]

Needs pdftotext (poppler). Reads each notice, keeps one row per decision, drops names
and IDOC numbers, and writes:
    idaho-parole-decisions-2026.csv          one de-identified row per decision
    idaho-parole-decisions-2026-summary.csv  the counts used in Brief No. 5
"""
import csv, collections, re, statistics as st, subprocess, sys
from datetime import date

GRANT = {"Grant Parole", "Grant Parole to Detainer Only"}
DENY = {"Deny Parole", "Deny Parole & Pass to Full Term Release Date"}
PAROLE = {"Regular", "Hearing Officer Report"}


def rows_from(pdf):
    text = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True, check=True).stdout
    for line in text.splitlines():
        m = re.match(r"\s*(\d\d/\d\d/\d{4})\s+(\d+)\s+(.*)$", line.rstrip())
        if not m:
            continue
        when, _idoc, rest = m.groups()
        parts = re.split(r"\s{2,}", rest.strip())
        tpd = nxt = ""
        while parts and re.fullmatch(r"\d\d/\d\d/\d{4}", parts[-1]):
            tpd = parts.pop()
        while parts and re.fullmatch(r"\d\d/\d{4}", parts[-1]):
            nxt = parts.pop()
        if len(parts) < 4:
            raise SystemExit(f"could not read: {line.strip()}")
        # parts[0] is the name, which is not kept
        yield dict(date=when, subtype=parts[1], meeting_type=parts[2], decision=" ".join(parts[3:]),
                   next_hearing=nxt, tentative_parole_date=tpd)


def d(s):
    m, dd, y = map(int, s.split("/"))
    return date(y, m, dd)


def months_to(when, nxt):
    m, _, y = map(int, when.split("/"))
    nm, ny = map(int, nxt.split("/"))
    return (ny - y) * 12 + (nm - m)


def main(pdfs):
    rows = [r for p in pdfs for r in rows_from(p)]
    rows.sort(key=lambda r: (d(r["date"]), r["subtype"], r["decision"]))
    with open("idaho-parole-decisions-2026.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    par = [r for r in rows if r["subtype"] in PAROLE]
    g = sum(r["decision"] in GRANT for r in par)
    n = sum(r["decision"] in DENY for r in par)
    ft = sum(r["decision"] == "Deny Parole & Pass to Full Term Release Date" for r in par)
    waits = [months_to(r["date"], r["next_hearing"]) for r in par
             if r["decision"] == "Deny Parole" and r["next_hearing"]]
    rev = [r for r in rows if r["subtype"] == "Parole Revocation"]
    regrant = [(d(r["tentative_parole_date"]) - d(r["date"])).days / 30.44 for r in rev
               if r["decision"].startswith("Revoke & Grant New Parole") and r["tentative_parole_date"]]
    revoked = [r for r in rev if r["decision"].startswith("Revoke")]
    med = [r for r in rows if r["subtype"] in ("Medical", "Medical Parole")]
    first, last = min(d(r["date"]) for r in rows), max(d(r["date"]) for r in rows)
    out = [
        ("Period", f"{first:%b %d, %Y} to {last:%b %d, %Y}"),
        ("All decisions listed", len(rows)),
        ("Parole decisions (Regular hearings + Hearing Officer Report reviews)", len(par)),
        ("  Granted (incl. to detainer only)", g),
        ("  Denied (incl. passed to full term)", n),
        ("    of which passed to full term release date", ft),
        ("  Continued", len(par) - g - n),
        ("Grant rate, of decided cases (%)", round(100 * g / (g + n), 1)),
        ("Grant rate, of all parole decisions (%)", round(100 * g / len(par), 1)),
        ("Plain denials with a next hearing date", len(waits)),
        ("  Months to next hearing, median", st.median(waits)),
        ("  Months to next hearing, mean", round(st.mean(waits), 1)),
        ("Parole revocation decisions", len(rev)),
        ("  Revoked", len(revoked)),
        ("  Revoked and given a new parole date", len(regrant)),
        ("    Months from hearing to new parole date, mean", round(st.mean(regrant), 1)),
        ("    Months from hearing to new parole date, median", round(st.median(regrant), 1)),
        ("Medical parole decisions", len(med)),
        ("  Granted", sum("Grant" in r["decision"] for r in med)),
    ]
    with open("idaho-parole-decisions-2026-summary.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["measure", "value"])
        w.writerows(out)
    for k, v in out:
        print(f"{k}: {v}")


if __name__ == "__main__":
    main(sys.argv[1:])
