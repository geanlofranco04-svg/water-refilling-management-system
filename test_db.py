import os, tempfile, unittest
from pathlib import Path
from datetime import date
import db

class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); db.DB=Path(self.tmp.name)/'test.db'; db.init(); db.setup_admin('owner','TestPassword123'); db.create_staff('staff','StaffPassword123'); db.add_product('Test product',2500,30,20,0,5); db.save_customer('Test buyer','123','Test address')
    def tearDown(self): self.tmp.cleanup()
    def stock(self): return db.rows('SELECT filled,empty FROM inventory WHERE id=1')[0]
    def test_auth_and_seed(self):
        self.assertEqual(db.authenticate('owner','TestPassword123'),'Administrator')
        self.assertEqual(db.authenticate('staff','StaffPassword123'),'Staff')
        self.assertIsNone(db.authenticate('owner','wrong'))
        db.init(); self.assertEqual(len(db.orders()),0)
    def test_blank_setup(self):
        db.DB=Path(self.tmp.name)/'blank.db'; db.init(); db.init()
        self.assertFalse(db.has_users()); self.assertEqual(db.orders(),[])
        self.assertEqual(db.rows('SELECT * FROM customers'),[]); self.assertEqual(db.rows('SELECT * FROM inventory'),[])
        db.setup_admin('newadmin','NewPassword123'); self.assertTrue(db.has_users())
        with self.assertRaises(ValueError): db.setup_admin('other','OtherPassword123')
        db.change_password('newadmin','NewPassword123','ChangedPassword123'); self.assertIsNone(db.authenticate('newadmin','NewPassword123')); self.assertEqual(db.authenticate('newadmin','ChangedPassword123'),'Administrator')
    def test_order_edit_delete(self):
        original=self.stock()['filled']; cid=db.save_customer('Test Customer','DEMO-999','Test area')
        oid=db.save_order(cid,1,3,2500,str(date.today()),'Unpaid','Pickup',None,'')
        self.assertEqual(self.stock()['filled'],original-3)
        db.save_order(cid,1,5,2500,str(date.today()),'Unpaid','Pickup',None,'',oid)
        self.assertEqual(self.stock()['filled'],original-5)
        with self.assertRaises(ValueError): db.save_order(cid,1,999,2500,str(date.today()),'Unpaid','Pickup',None,'',oid)
        self.assertEqual(self.stock()['filled'],original-5)
        db.delete_order(oid); self.assertEqual(self.stock()['filled'],original)
        db.delete_customer(cid)
    def test_inventory(self):
        initial=self.stock(); db.record_return(1,3); db.refill(1,2)
        self.assertEqual(self.stock(),{'filled':initial['filled']+2,'empty':initial['empty']+1})
        with self.assertRaises(ValueError): db.refill(1,9999)
    def test_delivery_and_payment(self):
        oid=db.save_order(1,1,1,2500,str(date.today()),'Unpaid','Delivery',str(date.today())+' 10:00','')
        with self.assertRaises(ValueError): db.update_delivery(oid,'Out for delivery',str(date.today())+' 10:00','')
        db.update_delivery(oid,'Out for delivery',str(date.today())+' 10:00','Staff A')
        db.update_delivery(oid,'Delivered',str(date.today())+' 10:00','Staff A')
        db.set_payment(oid,'Paid')
        row=db.rows('SELECT payment,delivery_status FROM orders WHERE id=?',(oid,))[0]
        self.assertEqual(row,{'payment':'Paid','delivery_status':'Delivered'})
        with self.assertRaises(ValueError): db.delete_order(oid)
        with self.assertRaises(ValueError): db.update_delivery(oid,'Pending',str(date.today())+' 10:00','Staff A')

if __name__=='__main__': unittest.main()
