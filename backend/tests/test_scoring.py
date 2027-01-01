"""Evidence, independent harms and score boundaries with offline fixtures."""
import unittest

from offercheck.assessment import Employer, finding, indicators, report, sender_check
from offercheck.providers import Demo
from offercheck.workflow import Investigation


class Scoring(unittest.IsolatedAsyncioTestCase):
    async def assess(self, text, domain="", **kwargs):
        return await Investigation(Demo(), lambda _: None).run(
            "Microsoft", "Software Engineer", domain, text, **kwargs)

    async def test_independent_harms(self):
        for domain, message, base, floor in [
            ("micr0soft.example", "Pay a deposit to secure the job.", 70, 90),
            ("microsoft-careers.example", "Payment is mandatory to obtain employment.", 70, 90),
            ("micr0soft.example", "Training fee required to start work.", 70, 90),
            ("micr0soft.example", "Pay to secure your position.", 70, 90),
            ("micr0soft.example", "To secure employment, pay a training fee.", 70, 90),
            ("micr0soft.example", "Share your OTP.", 75, 90),
            ("micr0soft.example", "Provide your bank details.", 70, 85),
            ("", "Pay a fee. Send a passport scan.", 80, 85),
            ("", "Pay a fee. Share your password.", 85, 95),
            ("micr0soft.example", "Pay a deposit. Act now.", 80, 90),
        ]:
            with self.subTest(message=message):
                result = await self.assess(message, domain)
                self.assertEqual(result["heuristic_points"], floor)
                self.assertEqual(result["risk"], "Critical risk" if floor >= 90 else "Very high risk")
                pair = result["interaction"]
                self.assertEqual(pair["added"], floor-base)
                items = {i["id"]:i for i in result["evidence"] if i["points"]}
                self.assertEqual(sum(i["points"] for i in items.values()), base)
                self.assertEqual(len(set(pair["evidence"])), 2)
                self.assertTrue(set(pair["evidence"]) <= items.keys())
                for item in items.values():
                    if item["check"] == "message":
                        self.assertTrue(message[slice(*item["span"])])
                    else:
                        self.assertTrue(item["basis"])

    def test_fictional_brand_and_missing_evidence(self):
        employer = Employer("Holloway", "Holloway Ltd", "holloway.example", ())
        sender = sender_check("h0lloway.example",employer)
        fee = next(indicators("Pay an application fee to get hired."))
        result = report([sender,fee,dict(fee)],"synthetic")
        self.assertEqual(result["heuristic_points"],90)
        self.assertEqual(len(result["unresolved"]),4)
        self.assertEqual(result["evidence"][-1]["points"],0)
        fabricated = dict(finding("message","suspicious","No excerpt",100), rule="payment")
        self.assertEqual(report([fabricated],"synthetic")["heuristic_points"],0)
        self.assertEqual(report([dict(fee,points=99)],"synthetic")["heuristic_points"],40)
        self.assertEqual(sender_check("holloway.example",employer)["points"],0)

    async def test_repetition_overlap_and_cap(self):
        result = await self.assess("Pay a fee. Pay a deposit. Send your OTP. Share your password.",
                                   "micr0soft.example")
        self.assertEqual(result["heuristic_points"],100)
        self.assertEqual(result["interaction"]["floor"],95)
        self.assertEqual(result["interaction"]["added"],0)
        self.assertEqual(sum(i["points"]>0 for i in result["evidence"]),3)
        for message, points in [
            ("Tuition applies. Guaranteed job.",20),
            ("Pay a placement fee. Guaranteed placement.",40),
            ("Send your bank details for direct deposit.",40),
            ("Send your payment verification code.",45),
            ("Send a payment receipt.",0),
            ("Contact me on Telegram. Act now.",25),
        ]:
            with self.subTest(message=message):
                result = await self.assess(message)
                self.assertEqual(result["heuristic_points"], points)
                self.assertIsNone(result["interaction"])

    async def test_education_and_genuine_employment(self):
        for text in ("Pay the course fee to enroll. Tuition includes materials.",
                     "Training fee is required. No placement is guaranteed.",
                     "Pay the course fee for lessons, no job offer is included.",
                     "Optional workshop. Pay $80 for classes. No job guarantee.",
                     "Please review our offer. We will pay $800 per week.",
                     "Never pay a deposit to obtain employment."):
            with self.subTest(text=text):
                result = await self.assess(text, "microsoft.com")
                self.assertEqual(result["heuristic_points"],0)
                self.assertIsNone(result["interaction"])
        limited = await self.assess("Training fee required for the course.", "micr0soft.example")
        self.assertEqual(limited["heuristic_points"],30)
        self.assertIsNone(limited["interaction"])
