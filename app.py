import os
from flask import (
    Flask, render_template, request, jsonify,
    session, redirect, url_for
)
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import qrcode
from io import BytesIO
import base64

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'change-this-in-production')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///billing.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)


STORE_NAME = "Your Store Name"
STORE_ADDRESS = "123 Business Street, City, State 12345"
STORE_CONTACT = "contact@yourstore.com | +1 234 567 8900"
STORE_GST = "GSTIN: 22AAAAA0000A1Z5"          

UPI_ID = os.environ.get('UPI_ID', 'yourstore@okhdfcbank')
PAYEE_NAME = STORE_NAME.replace(" ", "")     

@app.context_processor
def inject_store_info():
    return dict(
        store_name=STORE_NAME,
        store_address=STORE_ADDRESS,
        store_contact=STORE_CONTACT,
        store_gst=STORE_GST,
        upi_id=UPI_ID
    )


class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    barcode = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    price = db.Column(db.Float, nullable=False)

class Bill(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.DateTime, default=datetime.now)
    total = db.Column(db.Float, nullable=False)
    payment_method = db.Column(db.String(20), nullable=False)
    items = db.relationship('BillItem', backref='bill', lazy=True)

class BillItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    bill_id = db.Column(db.Integer, db.ForeignKey('bill.id'), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey('item.id'), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    price = db.Column(db.Float, nullable=False)   # price at purchase time
    item = db.relationship('Item')


with app.app_context():
    db.create_all()
    if Item.query.count() == 0:
        sample_items = [
            Item(barcode='123456', name='Apple', price=0.5),
            Item(barcode='789012', name='Bread', price=2.0),
            Item(barcode='345678', name='Milk', price=1.5),
            Item(barcode='901234', name='Eggs', price=2.5),
        ]
        db.session.add_all(sample_items)
        db.session.commit()
        print("✅ Sample items added to database.")


@app.route('/')
def index():
    cart = session.get('cart', [])
    total = sum(item['price'] * item['quantity'] for item in cart)
    return render_template('index.html', cart=cart, total=total)

@app.route('/add_item', methods=['POST'])
def add_item():
    barcode = request.json.get('barcode')
    item = Item.query.filter_by(barcode=barcode).first()
    if not item:
        return jsonify({'error': 'Item not found'}), 404

    cart = session.get('cart', [])
    for cart_item in cart:
        if cart_item['barcode'] == barcode:
            cart_item['quantity'] += 1
            break
    else:
        cart.append({
            'barcode': item.barcode,
            'name': item.name,
            'price': item.price,
            'quantity': 1
        })
    session['cart'] = cart
    return jsonify({'success': True, 'cart': cart})

@app.route('/remove_item', methods=['POST'])
def remove_item():
    barcode = request.json.get('barcode')
    cart = session.get('cart', [])
    cart = [item for item in cart if item['barcode'] != barcode]
    session['cart'] = cart
    return jsonify({'success': True, 'cart': cart})

@app.route('/checkout_cash', methods=['POST'])
def checkout_cash():
    cart = session.get('cart', [])
    if not cart:
        return redirect(url_for('index'))

    total = sum(item['price'] * item['quantity'] for item in cart)
    bill = Bill(total=total, payment_method='Cash')
    db.session.add(bill)
    db.session.flush()   

    for cart_item in cart:
        item = Item.query.filter_by(barcode=cart_item['barcode']).first()
        bill_item = BillItem(
            bill_id=bill.id,
            item_id=item.id,
            quantity=cart_item['quantity'],
            price=cart_item['price']
        )
        db.session.add(bill_item)

    db.session.commit()
    session.pop('cart', None)
    return redirect(url_for('view_bill', bill_id=bill.id))

@app.route('/checkout_qr', methods=['POST'])
def checkout_qr():
    cart = session.get('cart', [])
    if not cart:
        return redirect(url_for('index'))

    session['pending_cart'] = cart
    session['payment_method'] = 'QR'
    return redirect(url_for('qr_payment_page'))

@app.route('/qr_payment')
def qr_payment_page():
    cart = session.get('pending_cart', [])
    if not cart:
        return redirect(url_for('index'))

    total = sum(item['price'] * item['quantity'] for item in cart)

    
    upi_link = (
        f"upi://pay?"
        f"pa={UPI_ID}&"              
        f"pn={PAYEE_NAME}&"          
        f"am={total:.2f}&"            
        f"cu=INR"                  
    )


    qr = qrcode.QRCode(box_size=10, border=4)
    qr.add_data(upi_link)
    qr.make(fit=True)
    img = qr.make_image(fill='black', back_color='white')
    buffered = BytesIO()
    img.save(buffered, format="PNG")
    qr_base64 = base64.b64encode(buffered.getvalue()).decode()

    return render_template(
        'qr_payment.html',
        cart=cart,
        total=total,
        qr_code=qr_base64,
        upi_id=UPI_ID          
    )

@app.route('/confirm_payment', methods=['POST'])
def confirm_payment():
    cart = session.get('pending_cart', [])
    if not cart:
        return redirect(url_for('index'))

    total = sum(item['price'] * item['quantity'] for item in cart)
    bill = Bill(total=total, payment_method='QR')
    db.session.add(bill)
    db.session.flush()

    for cart_item in cart:
        item = Item.query.filter_by(barcode=cart_item['barcode']).first()
        bill_item = BillItem(
            bill_id=bill.id,
            item_id=item.id,
            quantity=cart_item['quantity'],
            price=cart_item['price']
        )
        db.session.add(bill_item)

    db.session.commit()
    session.pop('pending_cart', None)
    session.pop('cart', None)
    return redirect(url_for('view_bill', bill_id=bill.id))

@app.route('/bill/<int:bill_id>')
def view_bill(bill_id):
    bill = Bill.query.get_or_404(bill_id)
    items = db.session.query(BillItem, Item).join(
        Item, BillItem.item_id == Item.id
    ).filter(BillItem.bill_id == bill_id).all()
    return render_template('bill.html', bill=bill, items=items)

if __name__ == '__main__':
    app.run(debug=True)