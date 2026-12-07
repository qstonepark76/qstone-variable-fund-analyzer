import unittest
from datetime import date
from decimal import Decimal
from fund_range import parse
START=date(2024,1,1)
END=date(2024,1,3)
def html(*rows):
    return "<table><tr><th>기준일</th><th>순자산액(억원)</th><th>기준가(원)</th><th>기준가 등락률(%)</th></tr>"+"".join("<tr>"+"".join("<td>"+v+"</td>" for v in r)+"</tr>" for r in rows)+"</table>"
class Tests(unittest.TestCase):
    def test_valid(self):
        rows,n=parse(html(("2024-01-01","1","1,001.23","0")),START,END)
        self.assertEqual(rows,{START:Decimal("1001.23")});self.assertEqual(n,0)
    def test_invalid(self):
        rows,n=parse(html(("2024-01-01","1","-","0"),("2024-01-02","1","0","0")),START,END)
        self.assertEqual(rows,{});self.assertEqual(n,2)
    def test_duplicate(self):
        r=("2024-01-01","1","100","0")
        with self.assertRaises(ValueError):parse(html(r,r),START,END)
    def test_outside(self):
        with self.assertRaises(ValueError):parse(html(("2023-12-31","1","100","0")),START,END)
    def test_bad_header(self):
        with self.assertRaises(ValueError):parse("<html>error</html>",START,END)
if __name__=="__main__":unittest.main()
