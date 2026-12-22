#!/usr/bin/env python3
"""Adversarial follow-up integration checks; requires the disposable fixture."""
import os,unittest,uuid
if os.environ.get('IMS_DISPOSABLE_TEST')!='1':raise SystemExit('Refusing outside the disposable fixture')
import transfer_regression as fixture
class IndependentReview(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.TransferTest.setUpClass()
 def setUp(self):self.client=fixture.TransferTest();self.client.setUp()
 def test_negative_quantity_is_rejected_at_creation(self):
  code,response=self.client.create([self.client.item(-5)]);self.assertEqual(code,400,response);self.assertEqual((fixture.qty(1,1,1),fixture.qty(1,1,2)),(30,0))
 def test_zero_quantity_is_rejected_at_creation(self):
  code,response=self.client.create([self.client.item(0)]);self.assertEqual(code,400,response)
 def test_mismatched_product_and_batch_are_rejected_at_creation(self):
  code,response=self.client.create([self.client.item(3,product=1,batch=2)]);self.assertEqual(code,400,response)
 def test_fractional_boolean_and_missing_quantities_are_rejected(self):
  for value in (1.5,True,None):
   with self.subTest(value=value):
    code,response=self.client.create([self.client.item(value)]);self.assertEqual(code,400,response)
 def test_legacy_negative_line_cannot_move_stock(self):
  code='REVIEW-'+uuid.uuid4().hex[:12]
  tid=int(fixture.sql("INSERT INTO stock_transfers(transfer_code,from_location_id,to_location_id,initiated_by) VALUES('"+code+"',1,2,2); SELECT LAST_INSERT_ID()"))
  fixture.sql(f'INSERT INTO stock_transfer_items(transfer_id,product_id,batch_id,quantity) VALUES({tid},1,1,5),({tid},1,1,-5)')
  status,response=self.client.receive(tid);self.assertEqual(status,409,response);self.assertEqual((fixture.qty(1,1,1),fixture.qty(1,1,2)),(30,0));self.assertEqual(fixture.sql(f'SELECT status FROM stock_transfers WHERE transfer_id={tid}'),'Pending')
if __name__=='__main__':unittest.main(verbosity=2)
