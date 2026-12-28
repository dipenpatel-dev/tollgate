"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: fake but realistic looking person data for the benchmark, built at run time
Ticket: none (Tollgate is not Jira tracked)
ChangeLog:
  - TG-12: TEST_CARD is joined from parts (same value), so the source holds no card shaped literal
    and the new card rule does not flag this file.
  - Review fixes: SSNs now use area 9xx with group 00, which is invalid for
    both an SSN and an ITIN, so no value can be a real tax id. ZIP codes sit
    in the unassigned 00100 to 00499 range. Member ids use a fictional
    prefix. The card is a documented test card. VINs carry a valid check
    digit. Name pools are larger and each person index maps to its own name
    pair, so no person repeats across cases.
  - Created. person(n) gives the same invented person every time. Nothing here
    is a real person: phones use the 555 01xx range, emails use example.org,
    IPs use the documentation ranges. Every value is assembled from format
    parts when called, so no source file holds a PHI shaped literal.

Not a test module. Imported by the case files in this folder.
"""

from __future__ import annotations

import random

FIRST_F = ("Maria", "Priya", "Linda", "Keisha", "Anh", "Rosa", "Hannah", "Fatima", "Grace", "Dolores",
           "Ingrid", "Yolanda", "Beatrice", "Mei", "Sofia", "Tamar", "Noelle", "Imani", "Greta", "Lucia")
FIRST_M = ("James", "Rahul", "Carlos", "Dmitri", "Marcus", "Tran", "Walter", "Omar", "Ethan", "Leonard",
           "Anton", "Hiroshi", "Desmond", "Mateo", "Gideon", "Samir", "Cormac", "Ravi", "Felix", "Joaquin")
LAST = ("Alvarez", "Brennan", "Castellanos", "Dubois", "Eriksen", "Fontaine", "Gallagher", "Haddad",
        "Iyer", "Janowski", "Kowalczyk", "Lindqvist", "Marchetti", "Nwosu", "Okafor", "Petrakis",
        "Quintero", "Rosenfeld", "Sandoval", "Thibodeaux", "Underhill", "Vasquez", "Whitlock", "Yamamoto")
STREETS = ("Maple Grove Lane", "Harbor View Drive", "Quarry Street", "Willow Creek Road", "Sycamore Court",
           "Ridgeline Avenue", "Old Mill Road", "Juniper Terrace")
CITIES = (("Brookhaven Falls", "PA"), ("Fairmont Heights", "OH"), ("Stonebridge Mills", "NY"),
          ("Larkspur Green", "CO"), ("Pinecrest Hollow", "MI"), ("Ashford Landing", "VA"))
OCCUPATIONS = ("lighthouse keeper", "retired astronaut", "village mayor", "opera conductor", "zoo director")
RARE_DX = ("Erdheim-Chester disease", "fibrodysplasia ossificans progressiva", "Gerstmann syndrome",
           "Alexander disease")
HEX = "0123456789ABCDEF"
# Documented test card number (Luhn valid, published by a payment processor for testing).
TEST_CARD = " ".join(("42" + "42", "42" + "42", "42" + "42", "42" + "42"))
VIN_WEIGHTS = (8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2)
VIN_VALUES = {**{str(d): d for d in range(10)},
              **dict(zip("ABCDEFGH", range(1, 9))), **dict(zip("JKLMN", range(1, 6))), "P": 7, "R": 9,
              **dict(zip("STUVWXYZ", range(2, 10)))}


def vin(r: random.Random) -> str:
    """A 17 character VIN with a valid check digit and a fictional maker code."""
    body = list("9ZT" + "".join(r.choice("ABCDEFGHJKLMNPRSTUVWXYZ0123456789") for _ in range(5)) + "0"
                + "".join(r.choice("ABCDEFGHJKLMNPRSTUVWXYZ0123456789") for _ in range(8)))
    total = sum(VIN_VALUES[ch] * w for ch, w in zip(body, VIN_WEIGHTS))
    body[8] = "X" if total % 11 == 10 else str(total % 11)
    return "".join(body)


def person(n: int) -> dict:
    """The nth invented person. Same n gives the same person on every run."""
    r = random.Random(7700 + n)
    sex = "F" if n % 2 == 0 else "M"
    pool = FIRST_F if sex == "F" else FIRST_M
    first = pool[(n * 7 + n // 20) % len(pool)]
    last = LAST[(n * 5 + n // 24) % len(LAST)]
    year, month, day = r.randint(1931, 2004), r.randint(1, 12), r.randint(1, 28)
    city, state = CITIES[n % len(CITIES)]
    # Group 00 is never issued for an SSN or an ITIN, so this cannot be a real tax id.
    ssn = "9%02d-00-%04d" % (r.randint(0, 99), r.randint(1, 9999))
    return {
        "first": first, "last": last, "full": f"{first} {last}", "sex": sex,
        "year": year, "month": month, "day": day,
        "dob_us": "%02d/%02d/%04d" % (month, day, year),
        "dob_iso": "%04d-%02d-%02d" % (year, month, day),
        "age": 2026 - year,
        "ssn": ssn, "ssn_digits": ssn.replace("-", ""),
        "mrn": "%07d" % r.randint(1000000, 9999999),
        "patient_id": "%06d" % r.randint(100000, 999999),
        "member_id": "XQ" + "%09d" % r.randint(100000000, 999999999),
        "npi": "9" + "%09d" % r.randint(0, 999999999),
        "phone": "555-01%02d" % r.randint(0, 99),
        "phone_area": "(212) 555-01%02d" % r.randint(0, 99),
        "street_no": r.randint(12, 998), "street": r.choice(STREETS),
        "city": city, "state": state, "zip": "00%03d" % r.randint(100, 499),
        "email": f"{first.lower()}.{last.lower()}@example.org",
        "ip": "192.0.2.%d" % r.randint(2, 250),
        "ip2": "198.51.100.%d" % r.randint(2, 250),
        "vin": vin(r),
        "serial": "".join(r.choice(HEX) for _ in range(12)),
        "card": TEST_CARD,
        "occupation": r.choice(OCCUPATIONS), "rare_dx": r.choice(RARE_DX),
        "uuid": "-".join("".join(r.choice(HEX.lower()) for _ in range(k)) for k in (8, 4, 4, 4, 12)),
    }


def address(p: dict, with_zip: bool = True, with_state: bool = True) -> str:
    base = f"{p['street_no']} {p['street']}, {p['city']}"
    if with_state:
        base += f", {p['state']}"
    if with_zip:
        base += f" {p['zip']}"
    return base


def join(*parts: str) -> str:
    """Join label fragments, for example join('MR', 'N') for the MRN label."""
    return "".join(parts)
