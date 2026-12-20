from datetime import date, datetime, time, timedelta
import pandas as pd
import plotly.express as px
import streamlit as st
import db

st.set_page_config(page_title='Water Refilling Management System', page_icon='💧', layout='wide')
db.init()
st.markdown('''<style>
/* Translucent blue adapts to the active Streamlit light or dark theme. */
[data-testid="stSidebar"]{border-right:1px solid rgba(75,145,204,.22);}
[data-testid="stMetric"]{
    background:rgba(35,125,200,.14);
    border:1px solid rgba(79,156,221,.35);
    border-radius:12px;
    padding:16px;
}
[data-testid="stMetricLabel"]{opacity:1;}
[data-testid="stMetricValue"]{font-weight:650;}
.block-container{padding-top:4.5rem;max-width:1400px;}
</style>''', unsafe_allow_html=True)

def money(cents): return f'₱{cents/100:,.2f}'
def flash(message): st.session_state['flash']=message; st.rerun()
def attempt(fn, *args):
    try: fn(*args)
    except (ValueError, db.sqlite3.Error) as exc: st.error(str(exc)); return False
    return True

def frame_orders():
    records=db.orders()
    columns=['id','customer_id','product_id','quantity','unit_price','order_date','payment','fulfillment','schedule','assigned','delivery_status','customer','contact','address','product','total']
    d = pd.DataFrame(records,columns=columns)
    for col in ['id','customer_id','product_id','quantity','unit_price','total']:
        d[col]=pd.to_numeric(d[col])
    return d

def date_filter(data,key,default_days=7):
    today=date.today()
    period=st.date_input('Date range', (today-timedelta(days=default_days-1),today),key=key)
    if not isinstance(period,(tuple,list)) or len(period)!=2:
        st.info('Select both the start and end dates.'); return data.iloc[0:0]
    start,end=map(str,period)
    return data[data.order_date.between(start,end)].copy()

def order_table(data):
    d=data.copy(); d['Order ID']=d.id.map(lambda x:f'ORD-{x:03}'); d['Amount (PHP)']=d.total/100
    return d[['Order ID','order_date','customer','product','quantity','Amount (PHP)','payment','fulfillment']].rename(columns={'order_date':'Date','customer':'Customer','product':'Product','quantity':'Quantity','payment':'Payment','fulfillment':'Fulfillment'})

def trend(data):
    daily=data.assign(sales=data.total.where(data.payment.eq('Paid'),0)/100).groupby('order_date',as_index=False).sales.sum()
    if daily.empty: st.info('No transactions for the selected period.')
    else:
        fig=px.line(daily,x='order_date',y='sales',markers=True,labels={'order_date':'Date','sales':'Paid sales (PHP)'},color_discrete_sequence=['#0D69B5'])
        fig.update_layout(height=320,margin=dict(l=15,r=15,t=15,b=15)); st.plotly_chart(fig,use_container_width=True)
    return daily.rename(columns={'order_date':'Date','sales':'Paid sales (PHP)'})

def inv_table(inv):
    d=pd.DataFrame(inv,columns=['id','product','price','filled','empty','damaged','threshold']); d['Unit price (PHP)']=d.price/100; d['Stock status']=['Low stock' if r['filled']<r['threshold'] else 'Available' for r in inv]
    return d[['product','filled','empty','damaged','threshold','Unit price (PHP)','Stock status']].rename(columns={'product':'Container type','filled':'Filled','empty':'Empty','damaged':'Damaged / held','threshold':'Low-stock threshold'})

def login():
    left,main,right=st.columns([1,2,1])
    with main:
        st.title('💧 Water Refilling Management System')
        st.caption('IS 108 · BSIS - 3C')
        mode=st.radio('Account access',['Administrator / Staff','Customer login','Customer registration'],horizontal=True)
        if mode=='Customer registration':
            st.subheader('Create your customer account')
            st.caption('Already have a customer record at the station? Ask an administrator to create your login so your existing orders remain linked to you.')
            with st.form('register_customer'):
                name=st.text_input('Full name')
                contact=st.text_input('Contact number')
                address=st.text_area('Delivery address (optional for pickup)')
                username=st.text_input('Choose a username')
                password=st.text_input('Password (at least 10 characters)',type='password')
                confirm=st.text_input('Confirm password',type='password')
                consent=st.checkbox('I agree to provide these details for order and delivery processing.')
                submitted=st.form_submit_button('Create customer account',type='primary',use_container_width=True)
            if submitted:
                if not consent: st.error('Please confirm that your details may be used for order processing.')
                elif password!=confirm: st.error('Passwords do not match.')
                elif attempt(db.register_customer_account,username,password,name,contact,address):
                    st.success('Account created! Select Customer login to sign in.')
            return
        st.subheader('Customer sign in' if mode=='Customer login' else 'Administrator / Staff sign in')
        with st.form('login_'+mode):
            username=st.text_input('Username'); password=st.text_input('Password',type='password')
            submitted=st.form_submit_button('Log in',type='primary',use_container_width=True)
        if submitted:
            if mode=='Customer login':
                canonical=db.authenticate_customer(username,password)
                role='Customer' if canonical else None
            else:
                role=db.authenticate(username,password); canonical=username.strip()
            if role:
                st.session_state.clear()
                st.session_state['user']=canonical; st.session_state['role']=role; st.rerun()
            else: st.error('Incorrect username or password.')


def customer_portal():
    username=st.session_state['user']
    try: profile=db.customer_profile(username)
    except ValueError:
        st.session_state.clear(); st.rerun(); return
    with st.sidebar:
        st.title('💧 Water Refilling')
        st.caption('Customer Portal')
        st.text(profile['name'])
        page=st.radio('NAVIGATION',['Place Order','My Orders','My Profile'],key='customer_nav')
        st.divider()
        if st.button('Sign out',use_container_width=True):
            st.session_state.clear(); st.rerun()
    if 'flash' in st.session_state: st.success(st.session_state.pop('flash'))
    st.caption('WATER REFILLING MANAGEMENT SYSTEM / CUSTOMER PORTAL')
    if page=='Place Order':
        st.title('Place an order')
        st.write('Select your water container, quantity and fulfillment method.')
        catalog=db.rows('SELECT id,product,price,filled FROM inventory ORDER BY product')
        available=[r for r in catalog if r['filled']>0]
        if not available:
            st.info('No products are currently available. Please check with the station.'); return
        products={r['id']:r for r in available}
        pid=st.selectbox('Water / container type',list(products),format_func=lambda i:f"{products[i]['product']} — {money(products[i]['price'])}")
        p=products[pid]
        st.caption(f"Available filled containers: {p['filled']}")
        qty=st.number_input('Quantity',min_value=1,max_value=p['filled'],value=1,step=1,key=f'portal_qty_{pid}_{p["filled"]}')
        fulfillment=st.radio('Fulfillment',['Pickup','Delivery'],horizontal=True)
        schedule=None
        if fulfillment=='Delivery':
            st.caption('Delivery address saved with this order:')
            st.text(profile['address'] or 'No delivery address saved. Add one under My Profile.')
            a,b=st.columns(2)
            day=a.date_input('Preferred delivery date',min_value=date.today())
            tm=b.time_input('Preferred delivery time',value=time(10))
            schedule=f'{day} {tm:%H:%M}'
            st.caption('The station will confirm or adjust your requested schedule.')
        a,b=st.columns(2); a.metric('Unit price',money(p['price'])); b.metric('Order total',money(p['price']*qty))
        st.info('Payment is recorded by the station. No online payment is collected here. No separate delivery fee is calculated by this system.')
        if st.button('Place order',type='primary',disabled=fulfillment=='Delivery' and not profile['address'].strip()):
            try:
                oid=db.place_customer_order(username,pid,int(qty),p['price'],fulfillment,schedule)
            except (ValueError,db.sqlite3.Error) as exc: st.error(str(exc))
            else: flash(f'Order ORD-{oid:03} placed successfully. View it under My Orders.')
    elif page=='My Orders':
        st.title('My orders')
        data=db.customer_orders(username)
        if not data: st.info('You have no orders yet. Go to Place Order to get started.'); return
        a,b,c=st.columns(3); a.metric('Total orders',len(data)); b.metric('Unpaid balance',money(sum(r['total'] for r in data if r['payment']=='Unpaid'))); c.metric('Pending deliveries',sum(r['delivery_status']=='Pending' for r in data))
        records=[]
        for r in data:
            records.append({'Order ID':f"ORD-{r['id']:03}",'Date':r['order_date'],'Product':r['product'],'Quantity':r['quantity'],'Total (PHP)':r['total']/100,'Payment':r['payment'],'Fulfillment':r['fulfillment'],'Delivery status':r['delivery_status'] or 'Not applicable','Schedule':r['schedule'] or '—'})
        st.dataframe(pd.DataFrame(records),hide_index=True,use_container_width=True)
        ids={r['id']:r for r in data}
        oid=st.selectbox('View order details',list(ids),format_func=lambda i:f'ORD-{i:03}')
        r=ids[oid]
        st.subheader(f'Order ORD-{oid:03}')
        st.text(f"{r['product']} × {r['quantity']} | {money(r['total'])}")
        st.write('Payment: '+r['payment'])
        if r['fulfillment']=='Delivery':
            status=r['delivery_status']; st.write('Delivery status: '+status)
            st.progress({'Pending':0.25,'Out for delivery':0.65,'Delivered':1.0}[status])
            st.text('Schedule: '+(r['schedule'] or 'To be scheduled'))
            st.text('Delivery address: '+(r['delivery_address'] or 'Not recorded'))
        else: st.info('Pickup order. Contact the station for pickup readiness.')
        st.caption('Contact the station to request order changes or cancellation.')
    else:
        st.title('My profile')
        st.text('Username: '+profile['username'])
        with st.form('portal_profile'):
            name=st.text_input('Full name',profile['name']); contact=st.text_input('Contact number',profile['contact']); address=st.text_area('Delivery address',profile['address'])
            st.caption('Address changes apply to future orders only.')
            if st.form_submit_button('Save profile',type='primary'):
                if attempt(db.update_customer_profile,username,name,contact,address): flash('Profile updated.')
        with st.form('portal_password'):
            st.subheader('Change password')
            current=st.text_input('Current password',type='password'); new=st.text_input('New password (at least 10 characters)',type='password'); confirm=st.text_input('Confirm new password',type='password')
            if st.form_submit_button('Change password'):
                if new!=confirm: st.error('Passwords do not match.')
                elif attempt(db.change_customer_password,username,current,new): flash('Password changed.')

if not db.has_users():
    st.title('💧 Initial system setup')
    st.info('Create your administrator account. The database starts empty; enter your station’s real records after signing in.')
    with st.form('first_admin'):
        username=st.text_input('Administrator username')
        password=st.text_input('Password (at least 10 characters)',type='password')
        confirm=st.text_input('Confirm password',type='password')
        if st.form_submit_button('Create administrator',type='primary'):
            if password!=confirm: st.error('Passwords do not match.')
            elif attempt(db.setup_admin,username,password): st.rerun()
    st.stop()

if 'user' not in st.session_state:
    login(); st.stop()
if st.session_state['role']=='Customer':
    customer_portal(); st.stop()
admin=st.session_state['role']=='Administrator'
with st.sidebar:
    st.title('💧 Water Refilling')
    st.caption('Management System')
    st.write(f"Signed in: **{st.session_state['user']}**")
    st.caption(st.session_state['role'])
    page=st.radio('NAVIGATION',['Dashboard','Customers & Orders','Inventory','Deliveries','Reports','Account Settings'])
    st.divider()
    if st.button('Sign out',use_container_width=True):
        st.session_state.clear(); st.rerun()
    st.caption('Agusan del Sur State University · IS 108 · BSIS - 3C')
if page!='Dashboard': st.caption('WATER REFILLING MANAGEMENT SYSTEM')
if 'flash' in st.session_state: st.success(st.session_state.pop('flash'))
orders=frame_orders(); inventory=db.rows('SELECT * FROM inventory ORDER BY id'); customers=db.rows('SELECT * FROM customers ORDER BY name')
product_map={r['id']:r for r in inventory}; customer_map={r['id']:r for r in customers}

def order_label(oid):
    r=orders.loc[orders.id.eq(oid)].iloc[0]; return f'ORD-{oid:03} — {r.customer}'

if page=='Dashboard':
    st.title('Overview Dashboard'); selected=date_filter(orders,'dashboard_range')
    paid=selected[selected.payment.eq('Paid')]
    a,b,c,d=st.columns(4)
    a.metric('Paid sales',money(paid.total.sum())); b.metric('Orders',len(selected)); c.metric('Available filled containers',sum(r['filled'] for r in inventory)); d.metric('Pending deliveries',int(orders.delivery_status.eq('Pending').sum()))
    st.caption('Sales and orders follow the date filter; stock and pending deliveries show current totals.')
    a,b=st.columns([1.2,1]);
    with a: st.subheader('Sales trend'); trend(selected)
    with b: st.subheader('Recent transactions'); st.dataframe(order_table(selected.head(8)),hide_index=True,use_container_width=True)
    alerts=[r['product'] for r in inventory if r['filled']<r['threshold']]
    if alerts: st.warning('Low stock: '+', '.join(alerts))

elif page=='Customers & Orders':
    st.title('Customer and Order Management')
    t1,t2,t3=st.tabs(['Customer records','New order','Order records'])
    with t1:
        search=st.text_input('Search customer',key='customer_search')
        df=pd.DataFrame(customers,columns=['id','name','contact','address'])
        if search: df=df[df.astype(str).apply(lambda x:x.str.contains(search,case=False,regex=False)).any(axis=1)]
        st.dataframe(df,hide_index=True,use_container_width=True)
        mode=st.radio('Customer action',['Add customer','Edit customer'],horizontal=True)
        cid=st.selectbox('Select customer',list(customer_map),format_func=lambda i:customer_map[i]['name'],key='edit_customer') if mode=='Edit customer' and customers else None
        r=customer_map.get(cid,{})
        with st.form('customer_form_'+str(cid)):
            name=st.text_input('Customer name',r.get('name','')); contact=st.text_input('Contact number',r.get('contact','')); address=st.text_area('Delivery address',r.get('address',''))
            if st.form_submit_button('Save customer',type='primary'):
                if attempt(db.save_customer,name,contact,address,cid): flash('Customer saved.')
        if admin and cid:
            confirm=st.checkbox('Confirm customer deletion',key='confirm_customer')
            if st.button('Delete selected customer',disabled=not confirm):
                if attempt(db.delete_customer,cid): flash('Customer deleted.')
    def order_editor(existing=None):
        if not customers: st.warning('Add a customer first.'); return
        if not inventory: st.warning('Ask an administrator to add a product in Inventory first.'); return
        old=existing or {}; oid=old.get('id'); prefix=f'order_{oid or "new"}'
        ids=list(customer_map); pids=list(product_map)
        a,b=st.columns(2)
        with a:
            cid=st.selectbox('Customer',ids,index=ids.index(old.get('customer_id',ids[0])),format_func=lambda i:customer_map[i]['name'],key=prefix+'c')
            st.caption('Contact: '+customer_map[cid]['contact']); st.caption('Address: '+(customer_map[cid]['address'] or 'Not provided'))
            pid=st.selectbox('Container / product',pids,index=pids.index(old.get('product_id',pids[0])),format_func=lambda i:product_map[i]['product'],key=prefix+'p')
            qty=st.number_input('Quantity',min_value=1,value=int(old.get('quantity',1)),step=1,key=prefix+'q')
            price=st.number_input('Unit price (PHP)',min_value=0.0,value=float((old['unit_price'] if oid and old['product_id']==pid else product_map[pid]['price'])/100),step=1.0,format='%.2f',key=prefix+'price'+str(pid))
            st.caption(f"Current filled stock: {product_map[pid]['filled']}")
        with b:
            fulfillment=st.selectbox('Fulfillment',['Pickup','Delivery'],index=['Pickup','Delivery'].index(old.get('fulfillment','Pickup')),key=prefix+'f')
            payment=st.selectbox('Payment status',db.PAYMENT,index=db.PAYMENT.index(old.get('payment','Unpaid')),key=prefix+'pay')
            day=st.date_input('Order date',date.fromisoformat(old['order_date']) if oid else date.today(),key=prefix+'date')
            schedule=None; assigned=''
            if fulfillment=='Delivery':
                dt=datetime.fromisoformat(old['schedule']) if old.get('schedule') else datetime.combine(date.today(),time(10))
                sd=st.date_input('Delivery date',dt.date(),key=prefix+'sd'); tm=st.time_input('Delivery time',dt.time(),key=prefix+'tm'); schedule=f'{sd} {tm:%H:%M}'
                assigned=st.text_input('Assigned personnel',old.get('assigned') or '',key=prefix+'assign')
            st.metric('Total amount',money(round(price*100)*qty))
        if st.button('Save order',type='primary',key=prefix+'save'):
            if attempt(db.save_order,cid,pid,int(qty),round(price*100),str(day),payment,fulfillment,schedule,assigned,oid): flash('Order saved. Inventory updated.')
    with t2: order_editor()
    with t3:
        search=st.text_input('Search by customer, product or order ID',key='order_search')
        display=order_table(orders)
        if search: display=display[display.astype(str).apply(lambda x:x.str.contains(search,case=False,regex=False)).any(axis=1)]
        st.dataframe(display,hide_index=True,use_container_width=True)
        if not orders.empty:
            oid=st.selectbox('Select order',orders.id.tolist(),format_func=order_label,key='manage_order')
            old=orders.loc[orders.id.eq(oid)].iloc[0].to_dict()
            payment=st.selectbox('Update payment',db.PAYMENT,index=db.PAYMENT.index(old['payment']),key=f'pay_{oid}')
            if st.button('Save payment'):
                if attempt(db.set_payment,oid,payment): flash('Payment status updated.')
            if old['delivery_status']!='Delivered':
                with st.expander('Edit order details'): order_editor(old)
            if admin:
                confirm=st.checkbox('Confirm deletion of eligible unpaid order',key=f'del_{oid}')
                if st.button('Delete order',disabled=not confirm):
                    if attempt(db.delete_order,oid): flash('Order removed and stock restored.')

elif page=='Inventory':
    st.title('Inventory Management')
    returned=db.rows('SELECT COALESCE(SUM(quantity),0) total FROM returns WHERE return_date=?',(str(date.today()),))[0]['total']
    a,b,c,d=st.columns(4); a.metric('Filled containers',sum(r['filled'] for r in inventory)); b.metric('Empty containers',sum(r['empty'] for r in inventory)); c.metric('Returned today',returned); d.metric('Damaged / held',sum(r['damaged'] for r in inventory))
    filter_type=st.selectbox('Filter container type',['All types']+[r['product'] for r in inventory]); shown=[r for r in inventory if filter_type=='All types' or r['product']==filter_type]
    st.dataframe(inv_table(shown),hide_index=True,use_container_width=True)
    if admin:
        with st.expander('Add a container type / product',expanded=not bool(inventory)):
            with st.form('add_product'):
                name=st.text_input('Product / container name')
                price=st.number_input('Unit price (PHP)',min_value=0.0,format='%.2f')
                a,b,c=st.columns(3)
                filled=a.number_input('Opening filled stock',min_value=0,step=1)
                empty=b.number_input('Opening empty stock',min_value=0,step=1)
                damaged=c.number_input('Opening damaged stock',min_value=0,step=1)
                threshold=st.number_input('Low-stock threshold',min_value=0,step=1)
                if st.form_submit_button('Add product',type='primary'):
                    if attempt(db.add_product,name,round(price*100),filled,empty,damaged,threshold): flash('Product added.')
    if not inventory:
        st.info('No inventory records yet. An administrator must add the actual products and opening stock.')
        st.stop()
    pid=st.selectbox('Select container type',list(product_map),format_func=lambda i:product_map[i]['product']); r=product_map[pid]
    a,b=st.columns(2)
    with a:
        with st.form('returns'):
            st.subheader('Record returned containers'); n=st.number_input('Returned quantity',1,step=1)
            if st.form_submit_button('Record return'):
                if attempt(db.record_return,pid,int(n)): flash('Return recorded. Empty stock updated.')
    with b:
        with st.form('refill'):
            st.subheader('Refill empty containers'); n=st.number_input('Refill quantity',1,step=1)
            if st.form_submit_button('Record refill'):
                if attempt(db.refill,pid,int(n)): flash('Refill recorded. Stock updated.')
    if admin:
        with st.expander('Administrator: adjust stock and price'):
            with st.form(f'stock_{pid}'):
                a,b,c=st.columns(3); filled=a.number_input('Filled',0,value=r['filled']); empty=b.number_input('Empty',0,value=r['empty']); damaged=c.number_input('Damaged / held',0,value=r['damaged'])
                price=st.number_input('Unit price (PHP)',0.0,value=r['price']/100,format='%.2f'); threshold=st.number_input('Low-stock threshold',0,value=r['threshold'])
                if st.form_submit_button('Update inventory',type='primary'):
                    if attempt(db.update_inventory,pid,round(price*100),filled,empty,damaged,threshold): flash('Inventory updated.')
    else: st.caption('Manual stock adjustments are restricted to administrators.')

elif page=='Deliveries':
    st.title('Delivery Management'); deliveries=orders[orders.fulfillment.eq('Delivery')].copy()
    a,b,c=st.columns(3); a.metric('Pending',int(deliveries.delivery_status.eq('Pending').sum())); b.metric('Out for delivery',int(deliveries.delivery_status.eq('Out for delivery').sum())); c.metric('Delivered (all dates)',int(deliveries.delivery_status.eq('Delivered').sum()))
    status=st.selectbox('Status filter',['All statuses']+list(db.STATUS)); shown=deliveries if status=='All statuses' else deliveries[deliveries.delivery_status.eq(status)]
    shown=shown.assign(Order=shown.id.map(lambda x:f'ORD-{x:03}'))
    st.dataframe(shown[['Order','customer','address','schedule','assigned','delivery_status']].rename(columns={'customer':'Customer','address':'Delivery address','schedule':'Schedule','assigned':'Assigned to','delivery_status':'Status'}),hide_index=True,use_container_width=True)
    if not shown.empty:
        oid=st.selectbox('Select delivery',shown.id.tolist(),format_func=order_label); r=deliveries.loc[deliveries.id.eq(oid)].iloc[0]
        with st.form(f'delivery_{oid}'):
            dt=datetime.fromisoformat(r.schedule) if r.schedule else datetime.combine(date.today(),time(10)); a,b=st.columns(2)
            sd=a.date_input('Delivery date',dt.date()); tm=b.time_input('Delivery time',dt.time()); assigned=st.text_input('Assigned personnel',r.assigned or '')
            statuses=db.STATUS[db.STATUS.index(r.delivery_status):]; status=st.selectbox('Delivery status',statuses)
            if st.form_submit_button('Update delivery',type='primary'):
                if attempt(db.update_delivery,oid,status,f'{sd} {tm:%H:%M}',assigned): flash('Delivery updated.')

elif page=='Reports':
    st.title('Reports and Analytics'); category=st.selectbox('Report category',['Sales & orders','Inventory snapshot','Deliveries'])
    if category=='Inventory snapshot':
        report=inv_table(inventory); st.caption('Current inventory snapshot; no historical stock snapshots are recorded.')
        if report.empty: st.info('No inventory records yet.')
        else:
            fig=px.bar(report,x='Container type',y=['Filled','Empty','Damaged / held'],barmode='group',color_discrete_sequence=['#0D69B5','#76B9E8','#E7A45B']); st.plotly_chart(fig,use_container_width=True)
    else:
        selected=date_filter(orders,'reports_range')
        if category=='Sales & orders':
            a,b,c=st.columns(3); a.metric('Paid sales',money(selected.loc[selected.payment.eq('Paid'),'total'].sum())); b.metric('Orders',len(selected)); c.metric('Unpaid amount',money(selected.loc[selected.payment.eq('Unpaid'),'total'].sum()))
            st.subheader('Daily paid sales'); daily=trend(selected); st.dataframe(daily,hide_index=True,use_container_width=True)
            st.download_button('Download daily sales CSV',daily.to_csv(index=False).encode('utf-8-sig'),'daily_sales.csv','text/csv')
            report=order_table(selected)
        else:
            selected=selected[selected.fulfillment.eq('Delivery')]; st.caption('Date filter refers to order date.')
            counts=selected.groupby('delivery_status').size().reset_index(name='Orders')
            if counts.empty: st.info('No deliveries in this period.')
            else: st.plotly_chart(px.bar(counts,x='delivery_status',y='Orders',labels={'delivery_status':'Delivery status'},color_discrete_sequence=['#0D69B5']),use_container_width=True)
            report=selected[['id','order_date','customer','address','schedule','assigned','delivery_status']].rename(columns={'id':'Order ID','order_date':'Order date','customer':'Customer','address':'Address','schedule':'Schedule','assigned':'Assigned to','delivery_status':'Status'})
    st.subheader('Report details'); st.dataframe(report,hide_index=True,use_container_width=True)
    st.download_button('Download report CSV',report.to_csv(index=False).encode('utf-8-sig'),f'{category.lower().replace(" ","_").replace("&","and")}.csv','text/csv',type='primary')


elif page=='Account Settings':
    st.title('Account Settings')
    with st.form('change_password'):
        st.subheader('Change your password')
        current=st.text_input('Current password',type='password')
        new=st.text_input('New password (at least 10 characters)',type='password')
        confirm=st.text_input('Confirm new password',type='password')
        if st.form_submit_button('Change password'):
            if new!=confirm: st.error('Passwords do not match.')
            elif attempt(db.change_password,st.session_state['user'],current,new): flash('Password changed.')
    if admin:
        st.subheader('User accounts')
        st.dataframe(pd.DataFrame(db.rows('SELECT username,role FROM users ORDER BY username')),hide_index=True)
        with st.form('create_staff'):
            username=st.text_input('New staff username')
            password=st.text_input('New staff password (at least 10 characters)',type='password')
            if st.form_submit_button('Create staff account'):
                if attempt(db.create_staff,username,password): flash('Staff account created.')

        st.subheader('Customer portal accounts')
        linked=db.rows('SELECT a.username,c.id,c.name FROM customer_accounts a JOIN customers c ON c.id=a.customer_id ORDER BY c.name')
        st.dataframe(pd.DataFrame(linked,columns=['username','id','name']),hide_index=True,use_container_width=True)
        existing=[r for r in customers if r['id'] not in {a['id'] for a in linked}]
        if existing:
            st.caption('Verify identity before creating a login for an existing customer. This links their previous orders without duplicating their record. Give the initial password privately and ask the customer to change it.')
            options={r['id']:r for r in existing}
            with st.form('link_customer_account'):
                cid=st.selectbox('Existing customer',list(options),format_func=lambda i:f"{options[i]['name']} (ID {i})")
                username=st.text_input('Customer username')
                password=st.text_input('Initial customer password (at least 10 characters)',type='password')
                verified=st.checkbox('I verified this customer’s identity and authorization.')
                if st.form_submit_button('Create linked customer login'):
                    if not verified: st.error('Verify the customer’s identity first.')
                    elif attempt(db.link_customer_account,cid,username,password): flash('Customer login created.')
        else: st.caption('No existing customer records without a login.')
