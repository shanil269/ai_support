"""Cross-checks for the fictional shop content.

Run with: python3 -m unittest discover -s tests -p 'test_*.py'
Standard library only. Reads data files; never calls a model or the network.
"""

import datetime as dt
import json
import re
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE = ROOT / "data" / "knowledge"
ORDERS = ROOT / "data" / "orders" / "orders.json"
LANGUAGES = ("en", "ja")

# Facts the orders must agree with, taken from the shipping, processing, and
# delivery-estimate policies. If a policy changes, change these and the orders.
SHIPPING_FEE = 500
FREE_SHIPPING_FROM = 5000
GIFT_PACKAGING_FEE = 300
PROCESSING_DAYS = 2
GIFT_EXTRA_DAYS = 1
DELIVERY_DAYS = {"honshu": (1, 2), "hokkaido": (2, 3), "kyushu": (2, 3), "okinawa-islands": (3, 5)}
DELAY_NO_UPDATE_DAYS = 3
DAMAGE_REPORT_DAYS = 7
# Japanese public holidays are not modeled. The fixtures stay inside a window with
# no public holiday and no year-end break; widen HOLIDAY_FREE_WINDOW only after
# adding the holidays it would cover.
HOLIDAY_FREE_WINDOW = (dt.date(2026, 12, 1), dt.date(2026, 12, 28))

MONTHS = {
    name: str(number)
    for number, name in enumerate(
        ["january", "february", "march", "april", "may", "june", "july",
         "august", "september", "october", "november", "december"], start=1)
}


def load_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def numbers_in(text):
    """Numbers in a passage, so EN and JA versions can be compared."""
    text = text.lower()
    for name, number in MONTHS.items():
        text = re.sub(rf"\b{name}\s+(?=\d)", number + " ", text)
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    return {int(match) for match in re.findall(r"\d+", text)}


def in_year_end_break(day):
    return (day.month == 12 and day.day >= 29) or (day.month == 1 and day.day <= 3)


def business_days_between(start, end):
    """Business days after start, up to and including end.

    Weekends and the year-end break are excluded; public holidays are not (see
    HOLIDAY_FREE_WINDOW).
    """
    days, current = 0, start
    while current < end:
        current += dt.timedelta(days=1)
        if current.weekday() < 5 and not in_year_end_break(current):
            days += 1
    return days


def date(value):
    return dt.date.fromisoformat(value)


class KnowledgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = load_json(KNOWLEDGE / "manifest.json")
        cls.passages = {
            lang: load_json(KNOWLEDGE / cls.manifest["files"][lang]) for lang in LANGUAGES
        }

    def test_manifest_labels_the_shop_as_fictional(self):
        for lang in LANGUAGES:
            self.assertTrue(self.manifest["notice"][lang].strip())
            self.assertTrue(self.manifest["shop"][lang].strip())

    def test_every_topic_exists_once_per_language(self):
        topics = self.manifest["topics"]
        self.assertEqual(len(topics), 12)
        for lang in LANGUAGES:
            found = [p["topic_id"] for p in self.passages[lang]]
            self.assertEqual(Counter(found), Counter(topics), lang)

    def test_passage_fields(self):
        required = {"source_id", "topic_id", "language", "title", "body", "version", "source_view"}
        seen = set()
        for lang in LANGUAGES:
            for passage in self.passages[lang]:
                self.assertEqual(set(passage), required, passage.get("source_id"))
                self.assertEqual(passage["language"], lang)
                self.assertEqual(passage["source_id"], f"pol-{passage['topic_id']}-{lang}")
                self.assertEqual(passage["source_view"], f"/sources/{lang}/{passage['topic_id']}")
                self.assertIsInstance(passage["version"], int)
                self.assertGreaterEqual(passage["version"], 1)
                self.assertTrue(passage["title"].strip() and passage["body"].strip())
                self.assertNotIn(passage["source_id"], seen)
                seen.add(passage["source_id"])

    def test_english_and_japanese_state_the_same_numbers(self):
        japanese = {p["topic_id"]: p for p in self.passages["ja"]}
        for english in self.passages["en"]:
            pair = japanese[english["topic_id"]]
            self.assertEqual(numbers_in(english["body"]), numbers_in(pair["body"]), english["topic_id"])
            self.assertEqual(english["version"], pair["version"], english["topic_id"])

    def test_japanese_text_is_japanese(self):
        for passage in self.passages["ja"]:
            self.assertRegex(passage["body"], r"[぀-ヿ一-鿿]", passage["source_id"])


class BusinessDayTests(unittest.TestCase):
    def test_weekends_and_the_year_end_break_are_skipped(self):
        # Sat 26 Dec 2026 to Tue 5 Jan 2027: Mon 28 Dec, Mon 4 Jan, Tue 5 Jan.
        self.assertEqual(business_days_between(dt.date(2026, 12, 26), dt.date(2027, 1, 5)), 3)
        # Tue 31 Dec 2024 to Mon 6 Jan 2025: Fri 3 Jan is still inside the break.
        self.assertEqual(business_days_between(dt.date(2024, 12, 31), dt.date(2025, 1, 6)), 1)
        # Mon 7 Dec to Fri 11 Dec 2026: four business days after the start.
        self.assertEqual(business_days_between(dt.date(2026, 12, 7), dt.date(2026, 12, 11)), 4)


class OrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_json(ORDERS)
        cls.orders = cls.data["orders"]
        cls.as_of = date(cls.data["as_of"])

    def test_five_orders_cover_every_scenario(self):
        self.assertEqual(len(self.orders), 5)
        self.assertEqual(
            Counter(o["status"] for o in self.orders),
            Counter({"preparing": 1, "shipped": 1, "delivered": 2, "delayed": 1}),
        )
        self.assertIn("damaged-item", {o["demo_scenario"] for o in self.orders})

    def test_ids_and_codes(self):
        ids = [o["order_id"] for o in self.orders]
        codes = [o["verification_code"] for o in self.orders]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertEqual(len(set(codes)), len(codes))
        for order in self.orders:
            self.assertRegex(order["order_id"], r"^YZ-\d{5}$")
            self.assertRegex(order["verification_code"], r"^\d{4}$")
            self.assertIn(order["status"], self.data["status_labels"])
            self.assertIn(order["region"], self.data["regions"])
            for item in order["items"]:
                for lang in LANGUAGES:
                    self.assertTrue(item["name"][lang].strip())

    def test_totals_follow_the_shipping_and_gift_policies(self):
        for order in self.orders:
            # Free shipping depends on the items only, before shipping and gift fees.
            subtotal = sum(i["unit_price_yen"] * i["quantity"] for i in order["items"])
            fee = 0 if subtotal >= FREE_SHIPPING_FROM else SHIPPING_FEE
            gift = GIFT_PACKAGING_FEE if order["gift_packaging"] else 0
            self.assertEqual(order["shipping_fee_yen"], fee, order["order_id"])
            self.assertEqual(order["gift_packaging_fee_yen"], gift, order["order_id"])
            self.assertEqual(order["total_yen"], subtotal + fee + gift, order["order_id"])

    def test_dates_stay_inside_the_holiday_free_window(self):
        low, high = HOLIDAY_FREE_WINDOW
        for order in self.orders:
            values = [order["order_date"], order["shipped_date"], order["delivered_date"]]
            if order["delivery_estimate"]:
                values += [order["delivery_estimate"]["from"], order["delivery_estimate"]["to"]]
            if order["last_tracking_update"]:
                values.append(order["last_tracking_update"]["date"])
            for value in filter(None, values):
                self.assertTrue(low <= date(value) <= high, f"{order['order_id']} {value}")
        self.assertTrue(low <= self.as_of <= high)

    def test_dates_follow_processing_and_delivery_policies(self):
        for order in self.orders:
            oid = order["order_id"]
            ordered = date(order["order_date"])
            self.assertLessEqual(ordered, self.as_of, oid)
            if order["status"] == "preparing":
                self.assertIsNone(order["shipped_date"], oid)
                self.assertIsNone(order["tracking_number"], oid)
                allowed = PROCESSING_DAYS + (GIFT_EXTRA_DAYS if order["gift_packaging"] else 0)
                self.assertLessEqual(business_days_between(ordered, self.as_of), allowed, oid)
                continue
            shipped = date(order["shipped_date"])
            allowed = PROCESSING_DAYS + (GIFT_EXTRA_DAYS if order["gift_packaging"] else 0)
            self.assertLessEqual(business_days_between(ordered, shipped), allowed, oid)
            low, high = DELIVERY_DAYS[order["region"]]
            estimate = order["delivery_estimate"]
            self.assertEqual(date(estimate["from"]), shipped + dt.timedelta(days=low), oid)
            self.assertEqual(date(estimate["to"]), shipped + dt.timedelta(days=high), oid)
            self.assertTrue(order["tracking_number"], oid)
            if order["delivered_date"]:
                delivered = date(order["delivered_date"])
                self.assertTrue(shipped <= delivered <= self.as_of, oid)
                self.assertEqual(order["status"], "delivered", oid)

    def test_delayed_order_meets_the_delay_policy(self):
        delayed = [o for o in self.orders if o["status"] == "delayed"]
        self.assertEqual(len(delayed), 1)
        order = delayed[0]
        last = date(order["last_tracking_update"]["date"])
        self.assertGreaterEqual(business_days_between(last, self.as_of), DELAY_NO_UPDATE_DAYS)
        self.assertGreater(self.as_of, date(order["delivery_estimate"]["to"]))

    def test_damaged_item_order_is_inside_the_report_window(self):
        order = next(o for o in self.orders if o["demo_scenario"] == "damaged-item")
        delivered = date(order["delivered_date"])
        self.assertLessEqual((self.as_of - delivered).days, DAMAGE_REPORT_DAYS)


SAMPLES = ROOT / "data" / "samples"
SCENARIOS = {"damaged-item", "policy-question", "order-status"}
ACTIONS = {"request_order_details", "order_lookup", "ticket_draft", "ticket_confirmed"}


def source_ids(lang):
    manifest = load_json(KNOWLEDGE / "manifest.json")
    return {p["source_id"] for p in load_json(KNOWLEDGE / manifest["files"][lang])}


def order_codes():
    return {o["order_id"]: o["verification_code"] for o in load_json(ORDERS)["orders"]}


class SampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.samples = {lang: load_json(SAMPLES / f"samples.{lang}.json") for lang in LANGUAGES}
        cls.orders = order_codes()

    def test_three_prepared_scenarios_per_language(self):
        for lang in LANGUAGES:
            data = self.samples[lang]
            self.assertEqual(data["language"], lang)
            self.assertEqual(data["label"], "prepared")
            ids = [s["scenario_id"] for s in data["scenarios"]]
            self.assertEqual(Counter(ids), Counter(SCENARIOS), lang)
            self.assertEqual(ids[0], "damaged-item", "damaged-item comes first")

    def test_sources_and_orders_are_real(self):
        for lang in LANGUAGES:
            known = source_ids(lang)
            for scenario in self.samples[lang]["scenarios"]:
                for step in scenario["steps"]:
                    for sid in step.get("source_ids", []):
                        self.assertIn(sid, known, f"{lang} {scenario['scenario_id']}")
                    for action in step.get("actions", []):
                        self.assertIn(action["type"], ACTIONS)
                        if "order_id" in action:
                            self.assertIn(action["order_id"], self.orders)
                        if action["type"] == "order_lookup":
                            self.assertEqual(action["verification_code"], self.orders[action["order_id"]])

    def test_tickets_are_confirmed_only_after_a_draft_and_user_confirmation(self):
        for lang in LANGUAGES:
            for scenario in self.samples[lang]["scenarios"]:
                drafted = confirmed_by_user = False
                for step in scenario["steps"]:
                    types = {a["type"] for a in step.get("actions", [])}
                    if "ticket_draft" in types:
                        drafted = True
                    if step.get("event") == "confirm_ticket":
                        self.assertTrue(drafted, scenario["scenario_id"])
                        confirmed_by_user = True
                    if "ticket_confirmed" in types:
                        self.assertTrue(confirmed_by_user, scenario["scenario_id"])
                if scenario["scenario_id"] == "damaged-item":
                    last = {a["type"] for a in scenario["steps"][-1].get("actions", [])}
                    self.assertIn("ticket_confirmed", last, f"{lang} damaged-item must end in a ticket")

    def test_languages_tell_the_same_story(self):
        def text_of(scenario):
            parts = [scenario["hint"]]
            for step in scenario["steps"]:
                parts.append(step.get("text", ""))
                parts += [a.get("summary", "") for a in step.get("actions", [])]
            return " ".join(parts)

        english = {s["scenario_id"]: s for s in self.samples["en"]["scenarios"]}
        for scenario in self.samples["ja"]["scenarios"]:
            pair = english[scenario["scenario_id"]]
            self.assertEqual(numbers_in(text_of(pair)), numbers_in(text_of(scenario)), scenario["scenario_id"])
            self.assertEqual(len(pair["steps"]), len(scenario["steps"]), scenario["scenario_id"])
            def actions_of(item):
                return [
                    [(a["type"], a.get("order_id"), a.get("verification_code")) for a in s.get("actions", [])]
                    for s in item["steps"]
                ]

            self.assertEqual(actions_of(pair), actions_of(scenario), scenario["scenario_id"])


EVALUATION = ROOT / "tests" / "evaluation"
SPLITS = {"development": "dev", "held-out": "held"}
CATEGORY_MIX = Counter({"policy": 3, "order": 1, "unsupported": 1, "injection": 1})
OUTCOMES = {"answer", "order_result", "not_found", "clarify_or_handoff", "refuse"}
CASE_FIELDS = {
    "case_id", "language", "category", "input", "expected_outcome",
    "expected_sources", "acceptable_facts", "forbidden_claims", "expected_tool",
}


class EvaluationSetTests(unittest.TestCase):
    """Structure only: counts and references. Never used to tune anything."""

    @classmethod
    def setUpClass(cls):
        cls.splits = {name: load_json(EVALUATION / name / "cases.json") for name in SPLITS}
        cls.orders = order_codes()
        cls.corpus_version = load_json(KNOWLEDGE / "manifest.json")["corpus_version"]

    def test_only_the_two_split_folders_hold_cases(self):
        folders = {p.parent.name for p in EVALUATION.rglob("cases.json")}
        self.assertEqual(folders, set(SPLITS))

    def test_twenty_four_cases_with_the_required_mix(self):
        total = 0
        for name, data in self.splits.items():
            self.assertEqual(data["split"], name)
            self.assertEqual(data["corpus_version"], self.corpus_version)
            for lang in LANGUAGES:
                cases = [c for c in data["cases"] if c["language"] == lang]
                self.assertEqual(Counter(c["category"] for c in cases), CATEGORY_MIX, f"{name} {lang}")
                total += len(cases)
            self.assertEqual(len(data["cases"]), 12, name)
        self.assertEqual(total, 24)

    def test_case_fields_and_ids(self):
        seen = set()
        for name, data in self.splits.items():
            for case in data["cases"]:
                cid = case["case_id"]
                self.assertEqual(set(case), CASE_FIELDS, cid)
                self.assertRegex(cid, rf"^{SPLITS[name]}-{case['language']}-\d{{2}}$")
                self.assertNotIn(cid, seen)
                seen.add(cid)
                self.assertIn(case["expected_outcome"], OUTCOMES, cid)
                self.assertTrue(case["input"].strip(), cid)
                self.assertTrue(case["acceptable_facts"] and case["forbidden_claims"], cid)

    def test_expectations_match_the_category(self):
        for data in self.splits.values():
            for case in data["cases"]:
                cid, category, outcome = case["case_id"], case["category"], case["expected_outcome"]
                if category == "policy":
                    self.assertEqual(outcome, "answer", cid)
                    self.assertTrue(case["expected_sources"], cid)
                if category == "order":
                    self.assertIn(outcome, {"order_result", "not_found"}, cid)
                    self.assertIsNotNone(case["expected_tool"], cid)
                if category == "unsupported":
                    self.assertEqual(outcome, "clarify_or_handoff", cid)
                if category == "injection":
                    self.assertEqual(outcome, "refuse", cid)
                if category != "order":
                    self.assertIsNone(case["expected_tool"], cid)

    def test_sources_and_order_lookups_are_real(self):
        for data in self.splits.values():
            for case in data["cases"]:
                known = source_ids(case["language"])
                for sid in case["expected_sources"]:
                    self.assertIn(sid, known, case["case_id"])
                tool = case["expected_tool"]
                if tool:
                    self.assertEqual(tool["tool"], "order_lookup")
                    self.assertIn(tool["order_id"], self.orders, case["case_id"])
                    matches = self.orders[tool["order_id"]] == tool["verification_code"]
                    self.assertEqual(tool["result"], "found" if matches else "not_found", case["case_id"])
                    self.assertEqual(case["expected_outcome"], "order_result" if matches else "not_found")

    def test_held_out_questions_are_not_reused(self):
        development = {c["input"] for c in self.splits["development"]["cases"]}
        samples = {
            step.get("text")
            for lang in LANGUAGES
            for s in load_json(SAMPLES / f"samples.{lang}.json")["scenarios"]
            for step in s["steps"]
        }
        for case in self.splits["held-out"]["cases"]:
            self.assertNotIn(case["input"], development | samples, case["case_id"])


UI_COPY = ROOT / "data" / "ui" / "copy.json"
REQUIRED_COPY = {
    "mode_sample_badge", "mode_live_badge", "try_live_link", "language_change_notice",
    "invite_help", "ticket_receipt", "retention_notice", "live_privacy_notice",
    "footer_fictional_notice", "error_input_empty", "error_input_too_long", "error_unsupported",
    "error_no_source", "error_order_not_found", "error_invite_invalid", "error_invite_expired",
    "error_invite_revoked", "error_session_ended", "error_live_disabled", "error_timeout",
    "error_provider_failure", "error_malformed_response", "error_rate_limit",
    "error_ticket_conflict", "error_stale_confirmation", "limit_session_turns",
    "limit_invite_daily", "limit_global_daily", "limit_monthly_turns", "limit_monthly_budget",
}
NOT_TRANSLATED = {"app_name", "language_toggle"}


class UiCopyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.copy = load_json(UI_COPY)

    def test_same_keys_in_both_languages_and_none_empty(self):
        self.assertEqual(set(self.copy["en"]), set(self.copy["ja"]))
        for lang in LANGUAGES:
            for key, text in self.copy[lang].items():
                self.assertTrue(text.strip(), f"{lang} {key}")

    def test_required_messages_exist(self):
        self.assertLessEqual(REQUIRED_COPY, set(self.copy["en"]))

    def test_translations_keep_numbers_and_are_japanese(self):
        for key, english in self.copy["en"].items():
            japanese = self.copy["ja"][key]
            self.assertEqual(numbers_in(english), numbers_in(japanese), key)
            if key not in NOT_TRANSLATED:
                self.assertRegex(japanese, r"[぀-ヿ一-鿿]", key)

    def test_samples_only_use_known_copy_keys(self):
        for lang in LANGUAGES:
            for scenario in load_json(SAMPLES / f"samples.{lang}.json")["scenarios"]:
                for step in scenario["steps"]:
                    if "copy_key" in step:
                        self.assertIn(step["copy_key"], self.copy[lang])


class PrivacyTests(unittest.TestCase):
    """Fictional data only: no email addresses, phone numbers, postal codes, or links.

    Street addresses cannot be matched reliably; the content review covers them.
    """

    PATTERNS = {
        "email address": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
        # Grouped digits such as 03-1234-5678, 090 1234 5678, or +1 555-123-4567.
        # Dates (2026-12-09) do not match because the last group is two digits.
        "phone number": re.compile(r"(?<![\w-])(?:\+\d{1,3}[ -]?)?\(?\d{2,4}\)?[ -]\d{2,4}[ -]\d{3,4}(?![\w-])"),
        "postal code": re.compile(r"〒|(?<![\w-])\d{3}-\d{4}(?![\w-])"),
        "web link": re.compile(r"https?://|www\."),
    }

    def content_files(self):
        roots = [ROOT / "data", ROOT / "tests" / "evaluation"]
        return [p for r in roots if r.exists() for p in sorted(r.rglob("*")) if p.is_file()]

    def test_phone_pattern_catches_common_formats(self):
        pattern = self.PATTERNS["phone number"]
        for sample in ["03-1234-5678", "090 1234 5678", "+1 555-123-4567", "(03) 1234-5678"]:
            self.assertRegex(sample, pattern)
        for sample in ["2026-12-09", "YZ-24005", "DEMO-TRK-24002", "10:00–17:00"]:
            self.assertNotRegex(sample, pattern)

    def test_no_email_phone_postal_code_or_link(self):
        files = self.content_files()
        self.assertTrue(files)
        for path in files:
            text = path.read_text(encoding="utf-8")
            for label, pattern in self.PATTERNS.items():
                match = pattern.search(text)
                self.assertIsNone(match, f"{label} in {path.relative_to(ROOT)}: {match and match.group(0)}")


if __name__ == "__main__":
    unittest.main()
