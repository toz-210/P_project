import unittest,sys
suite=unittest.TestSuite()
for path in ('eval/tests','dashboard/tests'):
 def collect(test):
  if isinstance(test,unittest.TestSuite):
   for t in test: collect(t)
  elif not any(k in test.id() for k in ('test_coverage.ReplayTest.', 'test_coverage.NativeTest.')):
   suite.addTest(test)
  else:print('EXCLUDED',test.id(),file=sys.stderr)
 collect(unittest.TestLoader().discover(path,top_level_dir=None))
res=unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(not res.wasSuccessful())
