import concurrent.futures,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import native_worker as pool
class PoolTests(unittest.TestCase):
 def test_serial_reuse_and_bounded_concurrency(self):
  pool.close();created=[];active=0;peak=0
  class Fake:
   def __init__(self,path):created.append(self)
   def decode(self,source,output):
    nonlocal active,peak
    with pool._guard:active+=1;peak=max(peak,active)
    time.sleep(.03)
    with pool._guard:active-=1
    return str(source)
   def close(self):pass
  with tempfile.TemporaryDirectory()as tmp,patch.object(pool,'Worker',Fake),patch.object(pool,'MAX_WORKERS',4):
   executable=Path(tmp)/'worker.exe';executable.write_bytes(b'fixture')
   self.assertEqual(pool.decode(executable,'one','out'),'one');pool.decode(executable,'two','out');self.assertEqual(len(created),1)
   with concurrent.futures.ThreadPoolExecutor(max_workers=12)as executor:results=list(executor.map(lambda i:pool.decode(executable,str(i),'out'),range(12)))
   self.assertEqual(results,[str(i)for i in range(12)]);self.assertEqual(len(created),4);self.assertEqual(peak,4)
  pool.close()
if __name__=='__main__':unittest.main()
