from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timezone
# from app.extensions import db


db = SQLAlchemy()


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ----------------------------------------------------------------------
# 1. USER & AUTHENTICATION MODELS
# ----------------------------------------------------------------------


class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)

    # Auth
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)

    # Basic Profile
    first_name = db.Column(db.String(80), nullable=True)
    last_name = db.Column(db.String(80), nullable=True)
    phone = db.Column(db.String(20), nullable=True)

    # 👇 NEW FIELDS
    gender = db.Column(db.String(20), nullable=True)      # male / female / other / prefer_not_to_say
    dob = db.Column(db.Date, nullable=True)               # Date of Birth

    # Role & Status
    is_admin = db.Column(db.Boolean, default=False)
    is_active = db.Column(db.Boolean, default=True)

    # Timestamps
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(
        db.DateTime,
        default=utcnow,
        onupdate=utcnow
    )

    # Relationships
    addresses = db.relationship(
        'Address',
        back_populates='user',
        lazy=True,
        cascade="all, delete-orphan"
    )
    orders = db.relationship('Order', back_populates='user', lazy=True)
    cart_items = db.relationship(
        'CartItem',
        back_populates='user',
        lazy=True,
        cascade="all, delete-orphan"
    )
    wishlist_items = db.relationship(
        'Wishlist',
        back_populates='user',
        lazy=True,
        cascade="all, delete-orphan"
    )
    reviews = db.relationship('Review', back_populates='user', lazy=True)
    messages = db.relationship('Message', back_populates='user', lazy=True)

    def serialize(self):
        return {
            "id": self.id,
            "email": self.email,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "phone": self.phone,
            "gender": self.gender,
            "dob": self.dob.isoformat() if self.dob else None,
            "is_admin": self.is_admin,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None
        }



class Address(db.Model):
    __tablename__ = 'addresses'

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey('users.id', ondelete='CASCADE'),
        nullable=False
    )

    label = db.Column(db.String(50), nullable=True)          # Home / Office
    full_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)         # ✅ ADDED

    address_line1 = db.Column(db.String(200), nullable=False)
    address_line2 = db.Column(db.String(200), nullable=True)
    city = db.Column(db.String(100), nullable=False)
    state = db.Column(db.String(100), nullable=False)
    zip_code = db.Column(db.String(20), nullable=False)
    country = db.Column(db.String(100), nullable=False)

    is_default = db.Column(db.Boolean, default=False)

    user = db.relationship('User', back_populates='addresses')

    def serialize(self):
        return {
            "id": self.id,
            "label": self.label,
            "full_name": self.full_name,
            "phone": self.phone,                     # ✅ ADDED
            "address_line1": self.address_line1,
            "address_line2": self.address_line2,
            "city": self.city,
            "state": self.state,
            "zip_code": self.zip_code,
            "country": self.country,
            "is_default": self.is_default
        }


# ----------------------------------------------------------------------
# 2. PRODUCT CATALOG MODELS
# ----------------------------------------------------------------------

class Category(db.Model):
    __tablename__ = 'categories'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    slug = db.Column(db.String(100), nullable=False, unique=True)
    description = db.Column(db.Text, nullable=True)
    image_url = db.Column(db.String(255), nullable=True)
    
    parent_id = db.Column(db.Integer, db.ForeignKey('categories.id'), nullable=True)
    
    # Relationships
    children = db.relationship('Category', backref=db.backref('parent', remote_side=[id]), lazy=True)
    products = db.relationship('Product', back_populates='category', lazy=True)

    def serialize(self):
        return {
            "id": self.id,
            "name": self.name,
            "slug": self.slug,
            "description": self.description,
            "image_url": self.image_url,
            "parent_id": self.parent_id
        }

class Product(db.Model):
    __tablename__ = 'products'
    __table_args__ = (
        db.CheckConstraint('price >= 0', name='ck_product_price_nonnegative'),
        db.CheckConstraint('sale_price IS NULL OR (sale_price >= 0 AND sale_price <= price)', name='ck_product_sale_price_valid'),
        db.CheckConstraint('stock_quantity >= 0', name='ck_product_stock_nonnegative'),
    )

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id', ondelete='SET NULL'), nullable=True)
    
    name = db.Column(db.String(200), nullable=False)
    slug = db.Column(db.String(200), nullable=False, unique=True)
    sku = db.Column(db.String(50), unique=True, nullable=True)
    description = db.Column(db.Text, nullable=True)
    
    price = db.Column(db.Float, nullable=False)
    sale_price = db.Column(db.Float, nullable=True)
    stock_quantity = db.Column(db.Integer, default=0)
    
    is_featured = db.Column(db.Boolean, default=False)
    is_active = db.Column(db.Boolean, default=True)
    
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    # Relationships
    category = db.relationship('Category', back_populates='products')
    images = db.relationship('ProductImage', back_populates='product', lazy=True, cascade="all, delete-orphan")
    attributes = db.relationship('ProductAttribute', back_populates='product', lazy=True, cascade="all, delete-orphan")
    reviews = db.relationship('Review', back_populates='product', lazy=True)
    
    # Cart/Wishlist backlinks
    wishlist_entries = db.relationship('Wishlist', back_populates='product', cascade="all, delete-orphan")
    cart_entries = db.relationship('CartItem', back_populates='product', cascade="all, delete-orphan")
    # REMOVED: comparison_entries relationship

    def serialize(self):
        return {
            "id": self.id,
            "category_id": self.category_id,
            "category_name": self.category.name if self.category else None,
            "name": self.name,
            "slug": self.slug,
            "sku": self.sku,
            "description": self.description,
            "price": self.price,
            "sale_price": self.sale_price,
            "stock_quantity": self.stock_quantity,
            "is_featured": self.is_featured,
            "is_active": self.is_active,
            "images": [img.serialize() for img in self.images],
            "attributes": {attr.key: attr.value for attr in self.attributes},
            "created_at": self.created_at.isoformat()
        }

class ProductImage(db.Model):
    __tablename__ = 'product_images'

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id', ondelete='CASCADE'), nullable=False)
    image_url = db.Column(db.String(255), nullable=False)
    is_primary = db.Column(db.Boolean, default=False)
    display_order = db.Column(db.Integer, default=0)

    product = db.relationship('Product', back_populates='images')

    def serialize(self):
        return {
            "id": self.id,
            "image_url": self.image_url,
            "is_primary": self.is_primary,
            "display_order": self.display_order
        }

class ProductAttribute(db.Model):
    __tablename__ = 'product_attributes'

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id', ondelete='CASCADE'), nullable=False)
    
    key = db.Column(db.String(50), nullable=False)
    value = db.Column(db.String(100), nullable=False)

    product = db.relationship('Product', back_populates='attributes')

    def serialize(self):
        return {
            "id": self.id,
            "key": self.key,
            "value": self.value
        }

class Review(db.Model):
    __tablename__ = 'reviews'
    __table_args__ = (db.UniqueConstraint('product_id', 'user_id', name='uq_review_product_user'),)

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow)

    product = db.relationship('Product', back_populates='reviews')
    user = db.relationship('User', back_populates='reviews')

    def serialize(self):
        return {
            "id": self.id,
            "product_id": self.product_id,
            "user_name": f"{self.user.first_name} {self.user.last_name}" if self.user else "Anonymous",
            "rating": self.rating,
            "comment": self.comment,
            "created_at": self.created_at.isoformat()
        }

# ----------------------------------------------------------------------
# 3. SHOPPING & ENGAGEMENT MODELS
# ----------------------------------------------------------------------

class CartItem(db.Model):
    __tablename__ = 'cart_items'
    __table_args__ = (db.UniqueConstraint('user_id', 'product_id', name='uq_cart_user_product'),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id', ondelete='CASCADE'), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    added_at = db.Column(db.DateTime, default=utcnow)

    user = db.relationship('User', back_populates='cart_items')
    product = db.relationship('Product', back_populates='cart_entries')

    def serialize(self):
        return {
            "id": self.id,
            "product": self.product.serialize(),
            "quantity": self.quantity,
            "total_price": (
                self.product.sale_price
                if self.product.sale_price is not None
                else self.product.price
            ) * self.quantity
        }

class Wishlist(db.Model):
    __tablename__ = 'wishlists'
    __table_args__ = (db.UniqueConstraint('user_id', 'product_id', name='uq_wishlist_user_product'),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id', ondelete='CASCADE'), nullable=False)
    added_at = db.Column(db.DateTime, default=utcnow)

    user = db.relationship('User', back_populates='wishlist_items')
    product = db.relationship('Product', back_populates='wishlist_entries')

    def serialize(self):
        return {
            "id": self.id,
            "product": self.product.serialize(),
            "added_at": self.added_at.isoformat()
        }

# REMOVED: ComparisonItem class

# ----------------------------------------------------------------------
# 4. ORDER & CHECKOUT MODELS
# ----------------------------------------------------------------------

class Order(db.Model):
    __tablename__ = 'orders'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    
    order_number = db.Column(db.String(50), unique=True, nullable=False)
    total_amount = db.Column(db.Float, nullable=False)
    tax_amount = db.Column(db.Float, default=0.0)
    shipping_cost = db.Column(db.Float, default=0.0)
    
    status = db.Column(db.String(20), default='Pending')
    payment_status = db.Column(db.String(20), default='Unpaid')
    payment_method = db.Column(db.String(50), nullable=True)
    currency = db.Column(db.String(3), nullable=False, default='INR')
    razorpay_order_id = db.Column(db.String(64), unique=True, nullable=True)
    razorpay_payment_id = db.Column(db.String(64), unique=True, nullable=True)
    expires_at = db.Column(db.DateTime, nullable=True)

    shipping_full_name = db.Column(db.String(100), nullable=False)
    shipping_address = db.Column(db.Text, nullable=False)
    shipping_city = db.Column(db.String(100), nullable=False)
    shipping_state = db.Column(db.String(100), nullable=False, default='')
    shipping_zip = db.Column(db.String(20), nullable=False)
    shipping_country = db.Column(db.String(100), nullable=False)
    shipping_phone = db.Column(db.String(20), nullable=False, default='')

    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    # Relationships
    user = db.relationship('User', back_populates='orders')
    items = db.relationship('OrderItem', back_populates='order', lazy=True, cascade="all, delete-orphan")

    def serialize(self):
        return {
            "id": self.id,
            "order_number": self.order_number,
            "user_id": self.user_id,
            "total_amount": self.total_amount,
            "status": self.status,
            "payment_status": self.payment_status,
            "created_at": self.created_at.isoformat(),
            "items": [item.serialize() for item in self.items]
        }

class OrderItem(db.Model):
    __tablename__ = 'order_items'

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id', ondelete='CASCADE'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id', ondelete='SET NULL'), nullable=True)
    
    product_name = db.Column(db.String(200), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    price_at_purchase = db.Column(db.Float, nullable=False)
    image_url = db.Column(db.String(255), nullable=True)

    order = db.relationship('Order', back_populates='items')
    product = db.relationship('Product')

    def serialize(self):
        return {
            "id": self.id,
            "product_name": self.product_name,
            "product_id": self.product_id,
            "quantity": self.quantity,
            "price": self.price_at_purchase,
            "subtotal": self.quantity * self.price_at_purchase
        }

# ----------------------------------------------------------------------
# 5. SUPPORT & MESSAGES
# ----------------------------------------------------------------------

class Message(db.Model):
    __tablename__ = 'messages'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    subject = db.Column(db.String(200), nullable=True)
    message = db.Column(db.Text, nullable=False)  # <--- renamed from body
    
    status = db.Column(db.String(20), default="New")  # <--- added
    created_at = db.Column(db.DateTime, default=utcnow)

    user = db.relationship('User', back_populates='messages')

    def serialize(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "name": self.name,
            "email": self.email,
            "subject": self.subject,
            "message": self.message,     # updated
            "status": self.status,       # added
            "created_at": self.created_at.isoformat()
        }
