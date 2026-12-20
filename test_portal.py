import tempfile, unittest, sqlite3
from pathlib import Path
from datetime import date
import db

class PortalTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); db.DB=Path(self.temp.name)/'portal.db'; db.init()
        db.setup_admin('owner','AdminPassword123'); db.create_staff('staff','StaffPassword123')
        self.pid=db.add_product('Test container',2500,12,2,0,3)
        self.cid=db.save_customer('Existing buyer','123','Old address')
    def tearDown(self): self.temp.cleanup()
    def signup(self,user='buyer',address='New address'):
        return db.register_customer_account(user,'CustomerPass123','New buyer','456',address)
    def test_signup_and_separate_auth(self):
        cid=self.signup(); self.assertEqual(db.customer_profile('buyer')['id'],cid)
        self.assertEqual(db.authenticate_customer('BUYER','CustomerPass123'),'buyer')
        self.assertIsNone(db.authenticate('buyer','CustomerPass123'))
        self.assertIsNone(db.authenticate_customer('owner','AdminPassword123'))
        with self.assertRaises(ValueError): self.signup('BUYER')
        self.assertEqual(len(db.rows('SELECT * FROM customers')),2)
        with self.assertRaises(ValueError): db.delete_customer(cid)
    def test_order_isolation_and_status(self):
        self.signup(); self.signup('other'); day=str(date.today())+' 10:00'
        oid=db.place_customer_order('buyer',self.pid,2,2500,'Delivery',day)
        self.assertEqual(db.customer_orders('other'),[])
        r=db.customer_orders('buyer')[0]; self.assertEqual((r['id'],r['total'],r['payment'],r['delivery_status']),(oid,5000,'Unpaid','Pending'))
        self.assertEqual(db.rows('SELECT filled FROM inventory')[0]['filled'],10)
        db.update_delivery(oid,'Out for delivery',day,'Driver'); db.set_payment(oid,'Paid')
        self.assertEqual(db.customer_orders('buyer')[0]['delivery_status'],'Out for delivery')
        self.assertEqual(db.customer_orders('buyer')[0]['payment'],'Paid')
    def test_reject_bad_order_and_preserve_stock(self):
        self.signup(address='')
        for args in [(1,2500,'Delivery',str(date.today())+' 10:00'),(13,2500,'Pickup',None),(1,2000,'Pickup',None),(0,2500,'Pickup',None)]:
            with self.assertRaises(ValueError): db.place_customer_order('buyer',self.pid,*args)
        self.assertEqual(db.rows('SELECT filled FROM inventory')[0]['filled'],12)
        self.assertEqual(db.customer_orders('buyer'),[])
    def test_link_existing_customer(self):
        oid=db.save_order(self.cid,self.pid,1,2500,str(date.today()),'Unpaid','Pickup',None,'')
        db.link_customer_account(self.cid,'existing','ExistingPass123')
        self.assertEqual(db.customer_orders('existing')[0]['id'],oid)
        with self.assertRaises(ValueError): db.link_customer_account(self.cid,'other','ExistingPass123')
    def test_profile_and_password(self):
        self.signup(); oid=db.place_customer_order('buyer',self.pid,1,2500,'Delivery',str(date.today())+' 10:00')
        db.update_customer_profile('buyer','Changed name','999','Changed address')
        self.assertEqual(db.customer_profile('buyer')['address'],'Changed address')
        self.assertEqual(db.customer_orders('buyer')[0]['delivery_address'],'New address')
        self.assertEqual(db.orders()[0]['address'],'New address')
        with self.assertRaises(ValueError): db.change_customer_password('buyer','wrong','NewPassword123')
        db.change_customer_password('buyer','CustomerPass123','NewPassword123')
        self.assertIsNone(db.authenticate_customer('buyer','CustomerPass123'))
        self.assertEqual(db.authenticate_customer('buyer','NewPassword123'),'buyer')
    def test_legacy_database_migration(self):
        oid=db.save_order(self.cid,self.pid,2,2500,str(date.today()),'Paid','Delivery',str(date.today())+' 10:00','Driver')
        # Recreate the prior schema using the existing data, before applying the upgrade.
        with db.connect() as c:
            c.execute('DROP TABLE customer_accounts'); c.execute('ALTER TABLE orders DROP COLUMN delivery_address')
        before=db.rows('SELECT * FROM orders'); stock=db.rows('SELECT * FROM inventory'); users=db.rows('SELECT * FROM users'); customers=db.rows('SELECT * FROM customers')
        db.init(); db.init()
        after=db.rows('SELECT * FROM orders'); self.assertEqual(after[0].pop('delivery_address'),'Old address')
        self.assertEqual(before,after); self.assertEqual(stock,db.rows('SELECT * FROM inventory')); self.assertEqual(users,db.rows('SELECT * FROM users')); self.assertEqual(customers,db.rows('SELECT * FROM customers'))
        self.assertEqual(db.authenticate('owner','AdminPassword123'),'Administrator')
        db.link_customer_account(self.cid,'oldbuyer','ExistingPass123'); self.assertEqual(db.customer_orders('oldbuyer')[0]['id'],oid)

if __name__=='__main__': unittest.main()
