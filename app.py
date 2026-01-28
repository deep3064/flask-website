import os
import secrets
import random
from PIL import Image
from forms import LoginForm, RegistrationForm, ProductForm, AddressForm, UpdateAccountForm, ChangePasswordForm
from flask import Flask, render_template, url_for, flash, redirect, request, abort
from flask_mail import Mail, Message
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_login import LoginManager, UserMixin, login_user, current_user, logout_user, login_required
from forms import RegistrationForm, LoginForm, ProductForm, UpdateAccountForm
from forms import ChangePasswordForm
# Look for your forms import line and update it like this:
from forms import (RegistrationForm, LoginForm, UpdateAccountForm, 
                   AddressForm, RequestResetForm, ResetPasswordForm)

app = Flask(__name__)

# --- Configuration ---
app.config['SECRET_KEY'] = 'mysecretkey'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///site.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'thedproject2112@gmail.com' 
app.config['MAIL_PASSWORD'] = 'egfrbdohutwjiobr'

mail = Mail(app)

# --- save pictures ---
def save_picture(form_picture):
    random_hex = secrets.token_hex(8)
    _, f_ext = os.path.splitext(form_picture.filename)
    picture_fn = random_hex + f_ext
    # Ensure this path matches your folder structure
    picture_path = os.path.join(app.root_path, 'static/product_pics', picture_fn)

    output_size = (500, 500)
    i = Image.open(form_picture)
    i.thumbnail(output_size)
    i.save(picture_path)

    return picture_fn

# --- Initialize Extensions ---
db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'

# --- User Loader ---
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- Database Models ---
class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(20), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(60), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    is_verified = db.Column(db.Boolean, default=False)
    otp_code = db.Column(db.String(6), nullable=True)
    # Simplify this: remove backref here because we define it in Order
    orders = db.relationship('Order', backref='user', lazy=True)
    reset_token = db.Column(db.String(100), nullable=True)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    price = db.Column(db.Float, nullable=False)
    description = db.Column(db.Text, nullable=False)
    stock = db.Column(db.Integer, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    image_file = db.Column(db.String(20), nullable=False, default='default.jpg') # <--- NEW FIELD
    order_items = db.relationship('OrderItem', back_populates='product', cascade="all, delete-orphan")

class CartItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    
    user = db.relationship('User', backref=db.backref('cart_items', lazy=True))
    product = db.relationship('Product')

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date_ordered = db.Column(db.DateTime, nullable=False, default=db.func.current_timestamp())
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    total_price = db.Column(db.Float, nullable=False)
    full_name = db.Column(db.String(100), nullable=True)
    street_address = db.Column(db.String(200), nullable=True)
    city = db.Column(db.String(100), nullable=True)
    zip_code = db.Column(db.String(20), nullable=True)
    phone = db.Column(db.String(20), nullable=True)
    # 'user' relationship is automatically created by the backref in User
    items = db.relationship('OrderItem', backref='order', lazy=True)

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    price_at_purchase = db.Column(db.Float, nullable=False)
    
    product = db.relationship('Product', back_populates='order_items')


# --- Routes ---

@app.route("/")
def index():
    search_query = request.args.get('search')
    category_query = request.args.get('category') # <--- GET CATEGORY FROM URL
    
    if search_query:
        products = Product.query.filter(Product.name.icontains(search_query)).all()
    elif category_query:
        products = Product.query.filter_by(category=category_query).all() # <--- FILTER BY CATEGORY
    else:
        products = Product.query.all()
        
    return render_template("index.html", products=products)

@app.route("/product/<int:product_id>")
def product_detail(product_id):
    product = Product.query.get_or_404(product_id)
    return render_template('product_detail.html', product=product)


@app.route("/register", methods=['GET', 'POST'])
def register():
    form = RegistrationForm()
    if form.validate_on_submit():
        hashed_password = bcrypt.generate_password_hash(form.password.data).decode('utf-8')
        
        # Generate 6-digit OTP
        otp = str(random.randint(100000, 999999))
        
        user = User(username=form.username.data, 
                    email=form.email.data, 
                    password=hashed_password,
                    otp_code=otp,
                    is_verified=False)
        db.session.add(user)
        db.session.commit()

        # Send OTP Email
        msg = Message('Verify Your Email - FlaskShop',
                      sender='noreply@flaskshop.com',
                      recipients=[user.email])
        msg.body = f'Your 6-digit verification code is: {otp}'
        mail.send(msg)

        flash('A verification code has been sent to your email.', 'info')
        return redirect(url_for('verify_email', user_id=user.id))
        
    return render_template('register.html', form=form)

@app.route("/login", methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and bcrypt.check_password_hash(user.password, form.password.data):
            if not user.is_verified:
                flash('Please verify your email before logging in.', 'warning')
                return redirect(url_for('verify_email', user_id=user.id))
            
            login_user(user)
            return redirect(url_for('index'))
        else:
            flash('Login Unsuccessful. Please check email and password', 'danger')
    return render_template('login.html', form=form)

@app.route("/logout")
@login_required
def logout():
    # This just shows the confirmation page
    return render_template('logout_confirm.html')

@app.route("/logout_process")
@login_required
def logout_process():
    # This actually clears the session
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

@app.route("/cart")
@login_required
def cart():
    cart_items = CartItem.query.filter_by(user_id=current_user.id).all()
    total = sum(item.product.price * item.quantity for item in cart_items)
    return render_template('cart.html', cart_items=cart_items, cart_total=total)

@app.route("/add_to_cart/<int:product_id>", methods=['POST'])
@login_required
def add_to_cart(product_id):
    qty = request.form.get('quantity', 1, type=int)
    cart_item = CartItem.query.filter_by(user_id=current_user.id, product_id=product_id).first()
    if cart_item:
        cart_item.quantity += qty
    else:
        cart_item = CartItem(user_id=current_user.id, product_id=product_id, quantity=qty)
        db.session.add(cart_item)
    db.session.commit()
    flash('Added to cart!', 'success')
    return redirect(url_for('index'))



@app.route("/remove_from_cart/<int:item_id>", methods=['POST'])
@login_required
def remove_from_cart(item_id):
    item = CartItem.query.filter_by(id=item_id, user_id=current_user.id).first_or_404()
    db.session.delete(item)
    db.session.commit()
    return redirect(url_for('cart'))

@app.route("/clear_cart", methods=['POST'])
@login_required
def clear_cart():
    CartItem.query.filter_by(user_id=current_user.id).delete()
    db.session.commit()
    return redirect(url_for('cart'))

# --- Admin Routes ---
@app.route("/admin/add_product", methods=['GET', 'POST'])
@login_required
def add_product():
    # 1. SECURITY CHECK: If this fails, you won't see the page
    if not current_user.is_admin:
        flash("Access Denied: Admins only!", "danger")
        return redirect(url_for('index'))
        
    form = ProductForm()
    if form.validate_on_submit():
        # Handle Image
        pic_file = 'default.jpg'
        if form.image.data:
            pic_file = save_picture(form.image.data)
            
        # Create Product
        new_product = Product(
            name=form.name.data,
            price=form.price.data,
            description=form.description.data,
            stock=form.stock.data,
            category=form.category.data,
            image_file=pic_file
        )
        db.session.add(new_product)
        db.session.commit()
        flash('Product added successfully!', 'success')
        return redirect(url_for('index'))
        
    return render_template('add_product.html', title='Add Product', form=form)

@app.route("/checkout", methods=['POST'])
@login_required
def checkout():
    cart_items = CartItem.query.filter_by(user_id=current_user.id).all()
    if not cart_items:
        flash('Your cart is empty!', 'danger')
        return redirect(url_for('cart'))

    total = sum(item.product.price * item.quantity for item in cart_items)
    
    # 1. Create the main Order record
    new_order = Order(user_id=current_user.id, total_price=total)
    db.session.add(new_order)
    db.session.flush() # This generates the order ID before committing

    # 2. Move items from Cart to OrderItem
    for item in cart_items:
        order_item = OrderItem(
            order_id=new_order.id,
            product_id=item.product_id,
            quantity=item.quantity,
            price_at_purchase=item.product.price
        )
        db.session.add(order_item)
        # Optional: Reduce stock
        item.product.stock -= item.quantity
        db.session.delete(item) # Remove from cart

    db.session.commit()
    flash('Thank you! Your order has been placed.', 'success')
    return render_template('order_success.html', order=new_order)

@app.route("/my_orders")
@login_required
def my_orders():
    # Fetch all orders for the current user, newest first
    orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.date_ordered.desc()).all()
    return render_template('my_orders.html', orders=orders)

@app.route("/admin/dashboard")
@login_required
def admin_dashboard():
    if not current_user.is_admin:
        abort(403)
    
    users = User.query.all()
    # Fetch all orders in the system, newest first
    all_orders = Order.query.order_by(Order.date_ordered.desc()).all()
    
    return render_template('admin_dashboard.html', users=users, orders=all_orders)

@app.route("/admin/toggle_admin/<int:user_id>", methods=['POST'])
@login_required
def toggle_admin(user_id):
    if not current_user.is_admin:
        abort(403)
    
    user = User.query.get_or_404(user_id)
    # Prevent admin from demoting themselves (optional safety)
    if user.id == current_user.id:
        flash("You cannot demote yourself!", "danger")
        return redirect(url_for('admin_dashboard'))
        
    user.is_admin = not user.is_admin
    db.session.commit()
    flash(f"Status updated for {user.username}", "success")
    return redirect(url_for('admin_dashboard'))

@app.route("/profile", methods=['GET', 'POST'])
@login_required
def profile():
    form = UpdateAccountForm()
    
    if form.validate_on_submit():
        current_user.username = form.username.data
        current_user.email = form.email.data
        db.session.commit()
        flash('Your account has been updated!', 'success')
        return redirect(url_for('profile'))
    elif request.method == 'GET':
        # Pre-fill the form with current user data
        form.username.data = current_user.username
        form.email.data = current_user.email

    # Stats logic
    order_count = Order.query.filter_by(user_id=current_user.id).count()
    total_spent = db.session.query(db.func.sum(Order.total_price)).filter(Order.user_id == current_user.id).scalar() or 0
    
    return render_template('profile.html', order_count=order_count, 
                           total_spent=total_spent, form=form)

@app.route("/change_password", methods=['GET', 'POST'])
@login_required
def change_password():
    form = ChangePasswordForm()
    if form.validate_on_submit():
        # Check if the current password is correct
        if bcrypt.check_password_hash(current_user.password, form.current_password.data):
            # Hash the new password and save it
            hashed_password = bcrypt.generate_password_hash(form.new_password.data).decode('utf-8')
            current_user.password = hashed_password
            db.session.commit()
            flash('Your password has been updated!', 'success')
            return redirect(url_for('profile'))
        else:
            flash('Current password is incorrect.', 'danger')
            
    return render_template('change_password.html', form=form)

@app.route("/checkout/address", methods=['GET', 'POST'])
@login_required
def checkout_address():
    cart_items = CartItem.query.filter_by(user_id=current_user.id).all()
    if not cart_items:
        flash("Your cart is empty!", "info")
        return redirect(url_for('cart'))

    form = AddressForm()
    if form.validate_on_submit():
        total_price = sum(item.product.price * item.quantity for item in cart_items)
        
        # 1. Create the Order object FIRST
        order = Order(
            user_id=current_user.id,
            total_price=total_price,
            full_name=form.full_name.data,
            street_address=form.street_address.data,
            city=form.city.data,
            zip_code=form.zip_code.data,
            phone=form.phone.data
        )
        db.session.add(order)
        
        # 2. Move items from Cart to OrderItems
        for item in cart_items:
            order_item = OrderItem(order=order, product_id=item.product_id, 
                                   quantity=item.quantity, price_at_purchase=item.product.price)
            db.session.add(order_item)
            item.product.stock -= item.quantity # Reduce stock
            db.session.delete(item) # Clear cart
            
        db.session.commit() # Save to DB so 'order.id' is generated

        # 3. NOW send the email (order variable now exists!)
        try:
            msg = Message(f'Order Confirmed! FlaskShop #{order.id}',
                          sender=app.config['MAIL_USERNAME'],
                          recipients=[current_user.email])
            msg.html = render_template('email_receipt.html', order=order)
            mail.send(msg)
        except Exception as e:
            print(f"Email failed: {e}") # App won't crash if email fails

        return redirect(url_for('order_success', order_id=order.id))
        
    return render_template('checkout_address.html', form=form)

@app.route("/order_success/<int:order_id>")
@login_required
def order_success(order_id):
    # Fetch the order to make sure it exists and belongs to the current user
    order = Order.query.get_or_404(order_id)
    if order.user_id != current_user.id:
        abort(403)
    return render_template('order_success.html', order=order)

@app.route("/verify_email/<int:user_id>", methods=['GET', 'POST'])
def verify_email(user_id):
    user = User.query.get_or_404(user_id)
    if request.method == 'POST':
        user_otp = request.form.get('otp')
        if user.otp_code == user_otp:
            user.is_verified = True
            user.otp_code = None # Clear OTP after success
            db.session.commit()
            flash('Email verified! You can now log in.', 'success')
            return redirect(url_for('login'))
        else:
            flash('Invalid OTP code. Please try again.', 'danger')
            
    return render_template('verify_email.html', user=user)

@app.route("/reset_password", methods=['GET', 'POST'])
def reset_request():
    # if current_user.is_authenticated:
    #     return redirect(url_for('index'))
    form = RequestResetForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user:
            token = secrets.token_hex(16)
            user.reset_token = token
            db.session.commit()
            
            # Send Email
            msg = Message('Password Reset Request',
                          sender=app.config['MAIL_USERNAME'],
                          recipients=[user.email])
            # The URL includes the unique token
            reset_url = url_for('reset_token', token=token, _external=True)
            msg.body = f'''To reset your password, visit the following link:
{reset_url}

If you did not make this request, simply ignore this email.'''
            mail.send(msg)
            flash('An email has been sent with instructions to reset your password.', 'info')
            return redirect(url_for('login'))
        else:
            flash('No account found with that email.', 'warning')
    return render_template('reset_request.html', title='Reset Password', form=form)

@app.route("/reset_password/<token>", methods=['GET', 'POST'])
def reset_token(token):
    # if current_user.is_authenticated:
    #     return redirect(url_for('index'))
    user = User.query.filter_by(reset_token=token).first()
    if user is None:
        flash('That is an invalid or expired token', 'warning')
        return redirect(url_for('reset_request'))
    
    form = ResetPasswordForm()
    if form.validate_on_submit():
        hashed_password = bcrypt.generate_password_hash(form.password.data).decode('utf-8')
        user.password = hashed_password
        user.reset_token = None # Clear token after use
        db.session.commit()
        flash('Your password has been updated! You can now log in.', 'success')
        return redirect(url_for('login'))
    return render_template('reset_token.html', title='Reset Password', form=form)

@app.route("/admin/delete_user/<int:user_id>", methods=['POST'])
@login_required
def delete_user(user_id):
    # Security: Ensure only admins can do this
    if not current_user.is_admin:
        abort(403)
    
    user_to_delete = User.query.get_or_404(user_id)
    
    # Safety: Prevent Admin from deleting themselves
    if user_to_delete.id == current_user.id:
        flash("You cannot delete your own admin account!", "danger")
        return redirect(url_for('admin_users'))

    # Clean up associated data (Cart items)
    CartItem.query.filter_by(user_id=user_to_delete.id).delete()
    
    db.session.delete(user_to_delete)
    db.session.commit()
    
    flash(f"User account '{user_to_delete.username}' has been deleted.", "success")
    return redirect(url_for('admin_users'))

@app.route("/admin/users")
@login_required
def admin_users():
    if not current_user.is_admin:
        abort(403)
    users = User.query.all()
    return render_template('admin_users.html', users=users)

@app.route("/product/delete/<int:product_id>", methods=['POST'])
@login_required
def delete_product(product_id):
    if not current_user.is_admin:
        abort(403)
    
    product = Product.query.get_or_404(product_id)
    
    # Delete the product image from the folder
    if product.image_file != 'default.jpg':
        image_path = os.path.join(app.root_path, 'static/product_pics', product.image_file)
        if os.path.exists(image_path):
            os.remove(image_path)
    
    db.session.delete(product)
    db.session.commit()
    
    flash('Product has been deleted!', 'success')
    return redirect(url_for('index'))

@app.route("/product/edit/<int:product_id>", methods=['GET', 'POST'])
@login_required
def edit_product(product_id):
    if not current_user.is_admin:
        abort(403)
        
    product = Product.query.get_or_404(product_id)
    # Reuse your AddProductForm
    form = ProductForm() 
    
    if form.validate_on_submit():
        # Update text fields
        product.name = form.name.data
        product.description = form.description.data
        product.price = form.price.data
        product.category = form.category.data
        product.stock = form.stock.data
        
        # Update image if a new one was uploaded
        if form.image.data:
            # Code to save the new image (similar to your add_product logic)
            picture_file = save_picture(form.image.data)
            product.image_file = picture_file
            
        db.session.commit()
        flash('Product has been updated!', 'success')
        return redirect(url_for('index'))
        
    elif request.method == 'GET':
        # Pre-fill the form with current product data
        form.name.data = product.name
        form.description.data = product.description
        form.price.data = product.price
        form.category.data = product.category
        form.stock.data = product.stock
        
    return render_template('add_product.html', title='Edit Product', 
                           form=form, legend='Update Product')

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)