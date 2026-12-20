"""SQLite data layer for the water refilling management system. Money is stored in centavos."""
import sqlite3, hashlib, hmac, secrets, os
from pathlib import Path
from datetime import date, timedelta, datetime
from contextlib import contextmanager
DB = Path(os.environ.get('WATER_DB', Path(__file__).with_name('water_refilling.db')))
STATUS = ('Pending', 'Out for delivery', 'Delivered')
PAYMENT = ('Unpaid', 'Paid')

def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ':' + hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 200000).hex()

@contextmanager
def connect():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    try:
        with c: yield c
    finally: c.close()

def rows(sql, params=()):
    with connect() as c: return [dict(r) for r in c.execute(sql, params)]

def init():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY, password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('Administrator','Staff')));
        CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, contact TEXT NOT NULL, address TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS inventory(id INTEGER PRIMARY KEY, product TEXT UNIQUE NOT NULL, price INTEGER NOT NULL CHECK(price>=0), filled INTEGER NOT NULL CHECK(filled>=0), empty INTEGER NOT NULL CHECK(empty>=0), damaged INTEGER NOT NULL CHECK(damaged>=0), threshold INTEGER NOT NULL CHECK(threshold>=0));
        CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER NOT NULL REFERENCES customers(id), product_id INTEGER NOT NULL REFERENCES inventory(id), quantity INTEGER NOT NULL CHECK(quantity>0), unit_price INTEGER NOT NULL CHECK(unit_price>=0), order_date TEXT NOT NULL, payment TEXT NOT NULL CHECK(payment IN ('Paid','Unpaid')), fulfillment TEXT NOT NULL CHECK(fulfillment IN ('Pickup','Delivery')), schedule TEXT, assigned TEXT, delivery_status TEXT CHECK(delivery_status IN ('Pending','Out for delivery','Delivered')));
        CREATE TABLE IF NOT EXISTS returns(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES inventory(id), quantity INTEGER NOT NULL CHECK(quantity>0), return_date TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS customer_accounts(username TEXT PRIMARY KEY COLLATE NOCASE, password TEXT NOT NULL, customer_id INTEGER NOT NULL UNIQUE REFERENCES customers(id) ON DELETE RESTRICT);
        ''')
        # Additive migration: preserve all original tables and records.
        c.execute('BEGIN IMMEDIATE')
        if 'delivery_address' not in {r['name'] for r in c.execute('PRAGMA table_info(orders)')}:
            c.execute('ALTER TABLE orders ADD COLUMN delivery_address TEXT')
            c.execute('''UPDATE orders SET delivery_address=(SELECT address FROM customers WHERE customers.id=orders.customer_id) WHERE fulfillment='Delivery' ''')


def has_users():
    return bool(rows('SELECT 1 FROM users LIMIT 1'))

def validate_account(username,password):
    username=username.strip()
    if not username or len(username)>64: raise ValueError('Enter a username (1–64 characters).')
    if len(password)<10: raise ValueError('Use a password with at least 10 characters.')
    return username

def setup_admin(username,password):
    username=validate_account(username,password)
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT 1 FROM users LIMIT 1').fetchone(): raise ValueError('Initial setup is already complete.')
        c.execute('INSERT INTO users VALUES(?,?,?)',(username,password_hash(password),'Administrator'))

def create_staff(username,password):
    username=validate_account(username,password)
    with connect() as c:
        c.execute('INSERT INTO users VALUES(?,?,?)',(username,password_hash(password),'Staff'))

def change_password(username,current,new):
    if not authenticate(username,current): raise ValueError('Current password is incorrect.')
    validate_account(username,new)
    with connect() as c:
        c.execute('UPDATE users SET password=? WHERE username=?',(password_hash(new),username))

def add_product(product,price,filled,empty,damaged,threshold):
    if not product.strip(): raise ValueError('Product name is required.')
    with connect() as c:
        return c.execute('INSERT INTO inventory(product,price,filled,empty,damaged,threshold) VALUES(?,?,?,?,?,?)',(product.strip(),price,filled,empty,damaged,threshold)).lastrowid

def authenticate(username,password):
    data=rows('SELECT * FROM users WHERE username=?',(username.strip(),))
    if not data: return None
    u=data[0]; salt=u['password'].split(':')[0]
    return u['role'] if hmac.compare_digest(u['password'],password_hash(password,salt)) else None

def save_customer(name,contact,address,cid=None):
    if not name.strip() or not contact.strip(): raise ValueError('Name and contact number are required.')
    with connect() as c:
        if cid: c.execute('UPDATE customers SET name=?,contact=?,address=? WHERE id=?',(name.strip(),contact.strip(),address.strip(),cid)); return cid
        return c.execute('INSERT INTO customers(name,contact,address) VALUES(?,?,?)',(name.strip(),contact.strip(),address.strip())).lastrowid

def delete_customer(cid):
    with connect() as c:
        if c.execute('SELECT 1 FROM orders WHERE customer_id=?',(cid,)).fetchone(): raise ValueError('Customer has existing orders and cannot be deleted.')
        if c.execute('SELECT 1 FROM customer_accounts WHERE customer_id=?',(cid,)).fetchone(): raise ValueError('Customer has a portal account and cannot be deleted.')
        c.execute('DELETE FROM customers WHERE id=?',(cid,))

def save_order(cid,pid,quantity,price,day,payment,fulfillment,schedule,assigned,oid=None):
    if quantity<=0 or price<0: raise ValueError('Quantity must be positive and price nonnegative.')
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        customer=c.execute('SELECT * FROM customers WHERE id=?',(cid,)).fetchone()
        if not customer: raise ValueError('Customer not found.')
        if fulfillment=='Delivery' and not customer['address'].strip(): raise ValueError('Delivery requires a customer address.')
        old=c.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone() if oid else None
        if oid and not old: raise ValueError('Order not found.')
        if old and old['delivery_status']=='Delivered': raise ValueError('Delivered orders cannot be edited.')
        if old and old['delivery_status']=='Out for delivery' and (pid!=old['product_id'] or quantity!=old['quantity'] or cid!=old['customer_id'] or fulfillment!=old['fulfillment']): raise ValueError('An order in transit cannot change customer, product, quantity or fulfillment.')
        if old:
            c.execute('UPDATE inventory SET filled=filled+? WHERE id=?',(old['quantity'],old['product_id']))
        product=c.execute('SELECT filled FROM inventory WHERE id=?',(pid,)).fetchone()
        if not product or product['filled']<quantity: raise ValueError('Insufficient filled containers.')
        c.execute('UPDATE inventory SET filled=filled-? WHERE id=?',(quantity,pid))
        status=(old['delivery_status'] if old and old['fulfillment']=='Delivery' else 'Pending') if fulfillment=='Delivery' else None
        delivery_address=(old['delivery_address'] if old and old['fulfillment']=='Delivery' and old['customer_id']==cid else customer['address']) if status else None
        values=(cid,pid,quantity,price,day,payment,fulfillment,schedule if status else None,assigned.strip() if status else None,status,delivery_address)
        if oid:
            c.execute('UPDATE orders SET customer_id=?,product_id=?,quantity=?,unit_price=?,order_date=?,payment=?,fulfillment=?,schedule=?,assigned=?,delivery_status=?,delivery_address=? WHERE id=?',(*values,oid)); return oid
        return c.execute('INSERT INTO orders(customer_id,product_id,quantity,unit_price,order_date,payment,fulfillment,schedule,assigned,delivery_status,delivery_address) VALUES(?,?,?,?,?,?,?,?,?,?,?)',values).lastrowid

def delete_order(oid):
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        old=c.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone()
        if not old: raise ValueError('Order not found.')
        if old['payment']=='Paid' or old['delivery_status'] in ('Delivered','Out for delivery'): raise ValueError('Only unpaid orders not dispatched can be removed.')
        c.execute('UPDATE inventory SET filled=filled+? WHERE id=?',(old['quantity'],old['product_id']))
        c.execute('DELETE FROM orders WHERE id=?',(oid,))

def set_payment(oid,payment):
    with connect() as c: c.execute('UPDATE orders SET payment=? WHERE id=?',(payment,oid))

def update_inventory(pid,price,filled,empty,damaged,threshold):
    with connect() as c: c.execute('UPDATE inventory SET price=?,filled=?,empty=?,damaged=?,threshold=? WHERE id=?',(price,filled,empty,damaged,threshold,pid))

def record_return(pid,quantity):
    if quantity<=0: raise ValueError('Enter a positive quantity.')
    with connect() as c:
        c.execute('UPDATE inventory SET empty=empty+? WHERE id=?',(quantity,pid))
        c.execute('INSERT INTO returns(product_id,quantity,return_date) VALUES(?,?,?)',(pid,quantity,date.today().isoformat()))

def refill(pid,quantity):
    if quantity<=0: raise ValueError('Enter a positive quantity.')
    with connect() as c:
        r=c.execute('UPDATE inventory SET empty=empty-?,filled=filled+? WHERE id=? AND empty>=?',(quantity,quantity,pid,quantity))
        if not r.rowcount: raise ValueError('Not enough empty containers.')

def update_delivery(oid,status,schedule,assigned):
    with connect() as c:
        old=c.execute('SELECT delivery_status FROM orders WHERE id=? AND fulfillment="Delivery"',(oid,)).fetchone()
        if not old: raise ValueError('Delivery not found.')
        if STATUS.index(status)<STATUS.index(old['delivery_status']): raise ValueError('Delivery status cannot move backward.')
        if status!='Pending' and not assigned.strip(): raise ValueError('Assign delivery personnel first.')
        c.execute('UPDATE orders SET delivery_status=?,schedule=?,assigned=? WHERE id=?',(status,schedule,assigned.strip(),oid))

def orders():
    return rows('''SELECT o.*, c.name customer, c.contact, COALESCE(o.delivery_address,c.address) address, i.product, o.quantity*o.unit_price total FROM orders o JOIN customers c ON c.id=o.customer_id JOIN inventory i ON i.id=o.product_id ORDER BY o.order_date DESC,o.id DESC''')

# Customer credentials are isolated from the existing administrator/staff accounts.
def register_customer_account(username,password,name,contact,address):
    username=validate_account(username,password)
    if not name.strip() or not contact.strip(): raise ValueError('Name and contact number are required.')
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM users LIMIT 1').fetchone(): raise ValueError('Administrator setup is required first.')
        if c.execute('SELECT 1 FROM customer_accounts WHERE username=?',(username,)).fetchone(): raise ValueError('This customer username is already taken.')
        cid=c.execute('INSERT INTO customers(name,contact,address) VALUES(?,?,?)',(name.strip(),contact.strip(),address.strip())).lastrowid
        c.execute('INSERT INTO customer_accounts VALUES(?,?,?)',(username,password_hash(password),cid))
        return cid

def link_customer_account(cid,username,password):
    """Called only from the administrator UI, after verifying the customer's identity."""
    username=validate_account(username,password)
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM customers WHERE id=?',(cid,)).fetchone(): raise ValueError('Customer record not found.')
        if c.execute('SELECT 1 FROM customer_accounts WHERE customer_id=?',(cid,)).fetchone(): raise ValueError('This customer already has a portal account.')
        if c.execute('SELECT 1 FROM customer_accounts WHERE username=?',(username,)).fetchone(): raise ValueError('This customer username is already taken.')
        c.execute('INSERT INTO customer_accounts VALUES(?,?,?)',(username,password_hash(password),cid))

def authenticate_customer(username,password):
    data=rows('SELECT username,password FROM customer_accounts WHERE username=?',(username.strip(),))
    if not data: return None
    u=data[0]
    return u['username'] if hmac.compare_digest(u['password'],password_hash(password,u['password'].split(':')[0])) else None

def customer_profile(username):
    data=rows('''SELECT c.id,c.name,c.contact,c.address,a.username FROM customer_accounts a JOIN customers c ON c.id=a.customer_id WHERE a.username=?''',(username,))
    if not data: raise ValueError('Customer account not found.')
    return data[0]

def update_customer_profile(username,name,contact,address):
    if not name.strip() or not contact.strip(): raise ValueError('Name and contact number are required.')
    with connect() as c:
        r=c.execute('UPDATE customers SET name=?,contact=?,address=? WHERE id=(SELECT customer_id FROM customer_accounts WHERE username=?)',(name.strip(),contact.strip(),address.strip(),username))
        if not r.rowcount: raise ValueError('Customer account not found.')

def change_customer_password(username,current,new):
    validate_account(username,new)
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        a=c.execute('SELECT password FROM customer_accounts WHERE username=?',(username,)).fetchone()
        if not a or not hmac.compare_digest(a['password'],password_hash(current,a['password'].split(':')[0])): raise ValueError('Current password is incorrect.')
        c.execute('UPDATE customer_accounts SET password=? WHERE username=?',(password_hash(new),username))

def customer_orders(username):
    # Customer ID comes from the signed-in account, never an editable UI field.
    return rows('''SELECT o.id,o.order_date,i.product,o.quantity,o.unit_price,o.quantity*o.unit_price AS total,o.payment,o.fulfillment,o.schedule,o.delivery_status,o.delivery_address FROM orders o JOIN inventory i ON i.id=o.product_id JOIN customer_accounts a ON a.customer_id=o.customer_id WHERE a.username=? ORDER BY o.order_date DESC,o.id DESC''',(username,))

def place_customer_order(username,pid,quantity,expected_price,fulfillment,schedule=None):
    if not isinstance(quantity,int) or quantity<1: raise ValueError('Enter a positive whole quantity.')
    if fulfillment not in ('Pickup','Delivery'): raise ValueError('Select pickup or delivery.')
    if fulfillment=='Delivery':
        if not schedule: raise ValueError('Select your preferred delivery date and time.')
        try: requested=datetime.fromisoformat(schedule)
        except ValueError: raise ValueError('Invalid delivery schedule.')
        if requested.date()<date.today(): raise ValueError('Delivery date cannot be in the past.')
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        customer=c.execute('SELECT c.* FROM customers c JOIN customer_accounts a ON a.customer_id=c.id WHERE a.username=?',(username,)).fetchone()
        if not customer: raise ValueError('Customer account not found.')
        if fulfillment=='Delivery' and not customer['address'].strip(): raise ValueError('Add your delivery address under My Profile first.')
        product=c.execute('SELECT * FROM inventory WHERE id=?',(pid,)).fetchone()
        if not product or product['filled']<quantity: raise ValueError('Insufficient filled containers. Refresh and choose an available quantity.')
        if product['price']!=expected_price: raise ValueError('The price changed. Refresh and review the new total before ordering.')
        delivery=fulfillment=='Delivery'
        c.execute('UPDATE inventory SET filled=filled-? WHERE id=?',(quantity,pid))
        return c.execute('''INSERT INTO orders(customer_id,product_id,quantity,unit_price,order_date,payment,fulfillment,schedule,assigned,delivery_status,delivery_address) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',(customer['id'],pid,quantity,product['price'],date.today().isoformat(),'Unpaid',fulfillment,schedule if delivery else None,'' if delivery else None,'Pending' if delivery else None,customer['address'] if delivery else None)).lastrowid
