import unittest
from refresh_guard import run_with_retry
class RetryTests(unittest.TestCase):
    def test_first_success(self):
        sleeps=[]
        self.assertEqual(run_with_retry(["test"],lambda c:0,sleeps.append),{"status":"success","attempts":1})
        self.assertEqual(sleeps,[])
    def test_retry_success(self):
        sleeps=[];results=iter([1,0])
        self.assertEqual(run_with_retry(["test"],lambda c:next(results),sleeps.append),{"status":"success","attempts":2})
        self.assertEqual(sleeps,[1200])
    def test_final_failure(self):
        sleeps=[]
        self.assertEqual(run_with_retry(["test"],lambda c:1,sleeps.append),{"status":"failed","attempts":3})
        self.assertEqual(sleeps,[1200,1200])
    def test_exception(self):
        def broken(c):raise OSError()
        self.assertEqual(run_with_retry(["test"],broken,lambda n:None)["status"],"failed")
if __name__=="__main__":unittest.main()
