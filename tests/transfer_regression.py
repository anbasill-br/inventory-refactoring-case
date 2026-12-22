#!/usr/bin/env python3
"""HTTP integration tests. Run ONLY against the disposable Docker fixture in tests/README.md."""
import concurrent.futures,http.cookiejar,json,os,shlex,subprocess,threading,unittest,urllib.request,urllib.error
if os.environ.get('IMS_DISPOSABLE_TEST')!='1':raise SystemExit('Refusing: set IMS_DISPOSABLE_TEST=1 only for an isolated fixture')
BASE='http://127.0.0.1:18323'
def sql(query):
 p=subprocess.run(shlex.split(os.environ.get('IMS_DOCKER','docker'))+['exec','ims-refactor-qa-db-1','mariadb','-uroot','-ptest-only-password','ims_enterprise_db','--batch','--skip-column-names','-e',query],capture_output=True,text=True,check=True);return p.stdout.strip()
def qty(product,batch,location):return int(sql(f'SELECT COALESCE((SELECT quantity FROM inventory WHERE product_id={product} AND batch_id={batch} AND location_id={location}),0)'))
class TransferTest(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
  status,response=cls.request('/api/v1/auth/login.php',{'username':'manager','password':'manager123'});assert status==200,response;cls.token=response['csrf_token']
 @classmethod
 def request(cls,path,data,token=None):
  headers={'Content-Type':'application/json'}
  if token:headers['X-CSRF-Token']=token
  req=urllib.request.Request(BASE+path,json.dumps(data).encode(),headers=headers)
  try:
   with cls.opener.open(req,timeout=10) as r:return r.status,json.load(r)
  except urllib.error.HTTPError as e:return e.code,json.loads(e.read())
 def setUp(self):
  sql('UPDATE inventory SET quantity=30 WHERE product_id=1 AND batch_id=1 AND location_id=1; DELETE FROM inventory WHERE (product_id=1 AND batch_id=1 AND location_id=2) OR (product_id=2 AND batch_id=2 AND location_id IN (2,4))')
 def create(self,items,source=1,destination=2):return self.request('/api/v1/transfers/create.php',{'from_location_id':source,'to_location_id':destination,'items':items},self.token)
 def receive(self,transfer):return self.request('/api/v1/transfers/update.php',{'transfer_id':transfer,'status':'Received'},self.token)
 def item(self,quantity,product=1,batch=1):return {'product_id':product,'batch_id':batch,'quantity':quantity}
 def test_insufficient_stock_rolls_back(self):
  code,res=self.create([self.item(31)]);self.assertEqual(code,201,res);tid=res['transfer_id'];code,res=self.receive(tid)
  self.assertEqual(code,409,res);self.assertEqual((qty(1,1,1),qty(1,1,2)),(30,0));self.assertEqual(sql(f'SELECT status FROM stock_transfers WHERE transfer_id={tid}'),'Pending');self.assertEqual(sql(f"SELECT COUNT(*) FROM stock_logs WHERE reference_id='TRF-{tid}'"),'0')
 def test_missing_source_does_not_mint_stock(self):
  code,res=self.create([self.item(5,2,2)],source=4);self.assertEqual(code,201,res);tid=res['transfer_id'];code,res=self.receive(tid)
  self.assertEqual(code,409,res);self.assertEqual((qty(2,2,4),qty(2,2,2)),(0,0));self.assertEqual(sql(f'SELECT status FROM stock_transfers WHERE transfer_id={tid}'),'Pending')
 def test_duplicate_lines_cannot_overdraw(self):
  code,res=self.create([self.item(20),self.item(20)]);self.assertEqual(code,201,res);tid=res['transfer_id'];code,res=self.receive(tid)
  self.assertEqual(code,409,res);self.assertEqual((qty(1,1,1),qty(1,1,2)),(30,0));self.assertEqual(sql(f"SELECT COUNT(*) FROM stock_logs WHERE reference_id='TRF-{tid}'"),'0')
 def test_concurrent_receipts_do_not_overdraw(self):
  first=self.create([self.item(20)])[1]['transfer_id'];second=self.create([self.item(20)])[1]['transfer_id'];barrier=threading.Barrier(2)
  def worker(tid):
   opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
   request=urllib.request.Request(BASE+'/api/v1/auth/login.php',json.dumps({'username':'manager','password':'manager123'}).encode(),headers={'Content-Type':'application/json'})
   with opener.open(request,timeout=10) as r:token=json.load(r)['csrf_token']
   barrier.wait(timeout=10)
   request=urllib.request.Request(BASE+'/api/v1/transfers/update.php',json.dumps({'transfer_id':tid,'status':'Received'}).encode(),headers={'Content-Type':'application/json','X-CSRF-Token':token})
   try:
    with opener.open(request,timeout=10) as r:return r.status
   except urllib.error.HTTPError as e:return e.code
  with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:statuses=list(pool.map(worker,[first,second]))
  self.assertEqual(sorted(statuses),[200,409]);self.assertEqual((qty(1,1,1),qty(1,1,2)),(10,20))
 def test_valid_transfer_and_replay(self):
  code,res=self.create([self.item(5)]);self.assertEqual(code,201,res);tid=res['transfer_id'];code,res=self.receive(tid);self.assertEqual(code,200,res)
  self.assertEqual((qty(1,1,1),qty(1,1,2)),(25,5));self.assertEqual(sql(f"SELECT COUNT(*) FROM stock_logs WHERE reference_id='TRF-{tid}'"),'2');self.assertEqual(self.receive(tid)[0],400);self.assertEqual((qty(1,1,1),qty(1,1,2)),(25,5))
if __name__=='__main__':unittest.main(verbosity=2)
