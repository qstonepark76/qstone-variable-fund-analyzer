import unittest
from test_daily_refresh import DailyRefreshTests
from refresh_guard import run_with_retry
class OperationalRehearsal(DailyRefreshTests):
    def test_retry_success_preserves_state_until_commit(self):
        attempts=[];sleeps=[]
        def runner(_):
            attempts.append(1)
            try:
                self.run_refresh(self.delta if len(attempts)==3 else self.delta[:-1])
                return 0
            except ValueError:
                self.assertEqual(self.state.read_bytes(),self.before)
                return 1
        result=run_with_retry(["fixture"],runner,sleeps.append)
        self.assertEqual(result,{"status":"success","attempts":3})
        self.assertEqual(sleeps,[1200,1200])
        self.assertNotEqual(self.state.read_bytes(),self.before)
    def test_final_failure_preserves_state(self):
        sleeps=[]
        def runner(_):
            try:self.run_refresh(self.delta[:-1])
            except ValueError:return 1
            return 0
        result=run_with_retry(["fixture"],runner,sleeps.append)
        self.assertEqual(result,{"status":"failed","attempts":3})
        self.assertEqual(sleeps,[1200,1200])
        self.assertEqual(self.state.read_bytes(),self.before)
if __name__=="__main__":unittest.main()
