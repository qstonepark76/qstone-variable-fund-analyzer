import unittest
from datetime import date
from decimal import Decimal
from integration_preview import recover_missing,merge
from build_dataset import build,build_private_preview
class IntegrationTests(unittest.TestCase):
    def test_recovery(self):
        d=date(2024,1,29);known=date(2024,1,30)
        rows={known:Decimal("100")}
        def fake(first,last):
            return {d:Decimal("99"),known:Decimal("100")} if first<=d<=last else {}
        self.assertEqual(set(recover_missing(rows,{d,known},fake)),{d,known})
    def test_conflict(self):
        d=date(2024,1,2)
        with self.assertRaises(ValueError):merge({d:Decimal("100")},{d:Decimal("101")})
    def test_private_boundary(self):
        rows=[dict(series_id="KOSPI",name="KOSPI",kind="benchmark",currency="KRW",date="2024-01-02",value="100",source_url="https://example.com/source",public_use="pending")]
        self.assertEqual(build_private_preview(rows,date(2024,1,2))["status"],"private_preview_only")
        with self.assertRaises(ValueError):build(rows,date(2024,1,2))
if __name__=="__main__":unittest.main()
