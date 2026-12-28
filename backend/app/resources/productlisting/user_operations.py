import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta
from decimal import Decimal

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required, verify_jwt_in_request
from sqlalchemy import or_
from razorpay.errors import SignatureVerificationError

from app.extensions import cache


from app.resources.productlisting.admin_operations import product_to_admin_vue
from app.utils.serializers import wishlist_to_vue
from app.utils.serializers import cart_item_to_vue
from app.utils.serializers import product_to_user_vue
from app.utils.serializers import product_card_to_vue
from app.utils.serializers import product_card_dto
from app.utils.serializers import shop_product_card_dto




# Import extensions and models (Assuming app structure)
# Update 'app' import if you define cache elsewhere
from app.models.models import db, User, Product, Category, CartItem, Review , Order, OrderItem, Message, ProductImage, ProductAttribute,Wishlist, Address, utcnow

user_bp = Blueprint('user', __name__)


@user_bp.before_request
def require_active_user_for_private_routes():
    if not request.path.startswith("/api/user/") or request.method == "OPTIONS":
        return None

    verify_jwt_in_request()
    user = User.query.filter_by(email=get_jwt_identity()).first()
    if not user or not user.is_active:
        return jsonify({"msg": "Account is unavailable"}), 403


# ----------------------------------------------------------------------
# HELPER: Get Current User
# ----------------------------------------------------------------------
def get_current_user():
    """Helper to fetch user based on JWT identity (email)."""
    current_user_email = get_jwt_identity()
    return User.query.filter_by(email=current_user_email, is_active=True).first()


def _razorpay_client():
    key_id = current_app.config.get("RAZORPAY_KEY_ID")
    key_secret = current_app.config.get("RAZORPAY_KEY_SECRET")
    if not key_id or not key_secret:
        return None

    import razorpay

    return razorpay.Client(auth=(key_id, key_secret))


def _payment_order_response(order):
    return {
        "msg": "Payment order created",
        "order_id": order.id,
        "order_number": order.order_number,
        "razorpay_order_id": order.razorpay_order_id,
        "amount": int(Decimal(str(order.total_amount)) * 100),
        "currency": order.currency,
        "key_id": current_app.config["RAZORPAY_KEY_ID"],
    }


def _clear_order_cart(order):
    if order.user_id is None:
        return
    for item in order.items:
        CartItem.query.filter_by(
            user_id=order.user_id,
            product_id=item.product_id,
            quantity=item.quantity,
        ).delete(synchronize_session=False)

# ----------------------------------------------------------------------
# 👤 USER PROFILE  |  ProfileView.vue page api changed   | API TESTING DONE
# ----------------------------------------------------------------------

@user_bp.route('/user/profile', methods=['GET'], endpoint='user_profile_get')
@jwt_required()
def get_user_profile():
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    return jsonify({
        "msg": "Profile fetched",
        "data": {
            "name": f"{user.first_name} {user.last_name}".strip(),
            "email": user.email,
            "phone": user.phone,
            "gender": user.gender,
            "dob": user.dob.isoformat() if user.dob else None
        }
    }), 200



@user_bp.route('/user/profile', methods=['PATCH'], endpoint='user_profile_update')
@jwt_required()
def update_user_profile():
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    data = request.get_json()

    # Handle name → first + last
    if 'name' in data:
        parts = data['name'].strip().split(' ', 1)
        user.first_name = parts[0]
        user.last_name = parts[1] if len(parts) > 1 else ""

    if 'phone' in data:
        user.phone = data['phone']

    if 'gender' in data:
        user.gender = data['gender']

    if 'dob' in data:
        try:
            user.dob = datetime.strptime(data['dob'], "%Y-%m-%d")
        except ValueError:
            return jsonify({"msg": "Invalid date format"}), 400

    db.session.commit()

    return jsonify({
        "msg": "Profile updated successfully",
        "data": {
            "name": f"{user.first_name} {user.last_name}".strip(),
            "email": user.email,
            "phone": user.phone,
            "gender": user.gender,
            "dob": user.dob.isoformat() if user.dob else None
        }
    }), 200

# ----------------------------------------------------------------------
# 🏠 ADDRESSES   |  AddressesView.vue page api changed |  TESTING DONE 
# ----------------------------------------------------------------------

## TESTING DONE
@user_bp.route('/user/addresses', methods=['GET'])
@jwt_required()
def list_addresses():
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    return jsonify({
        "msg": "Addresses fetched",
        "data": [
            {
                "id": a.id,
                "name": a.full_name,
                "phone": a.phone,
                "line1": a.address_line1,
                "line2": a.address_line2,
                "city": a.city,
                "state": a.state,
                "zip": a.zip_code,
                "country": a.country,
                "label": a.label,
                "isDefault": a.is_default
            }
            for a in user.addresses
        ]
    }), 200


## TESTING DONE
@user_bp.route('/user/addresses', methods=['POST'])
@jwt_required()
def add_address():
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    data = request.get_json()

    required = ['name', 'phone', 'line1', 'city', 'state', 'zip', 'country']
    if not all(k in data for k in required):
        return jsonify({"msg": "Missing required fields"}), 400

    new_addr = Address(
        user_id=user.id,
        full_name=data['name'],
        phone=data['phone'],
        address_line1=data['line1'],
        address_line2=data.get('line2'),
        city=data['city'],
        state=data['state'],
        zip_code=data['zip'],
        country=data['country'],
        label=data.get('label', 'Home'),
        is_default=data.get('isDefault', False)
    )

    if new_addr.is_default:
        Address.query.filter_by(user_id=user.id).update({"is_default": False})

    db.session.add(new_addr)
    db.session.commit()

    return jsonify({"msg": "Address added"}), 201



## TESTING DONE :--
@user_bp.route('/user/addresses/<int:id>', methods=['PUT'])
@jwt_required()
def update_address(id):
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    addr = Address.query.get(id)
    if not addr or addr.user_id != user.id:
        return jsonify({"msg": "Address not found"}), 404

    data = request.get_json()

    addr.full_name = data.get('name', addr.full_name)
    addr.phone = data.get('phone', addr.phone)
    addr.address_line1 = data.get('line1', addr.address_line1)
    addr.address_line2 = data.get('line2', addr.address_line2)
    addr.city = data.get('city', addr.city)
    addr.state = data.get('state', addr.state)
    addr.zip_code = data.get('zip', addr.zip_code)
    addr.country = data.get('country', addr.country)
    addr.label = data.get('label', addr.label)

    db.session.commit()
    return jsonify({"msg": "Address updated"}), 200



## TESTING DONE :--
@user_bp.route('/user/addresses/<int:id>', methods=['DELETE'])
@jwt_required()
def delete_address(id):
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404
    
    addr = Address.query.get(id)
    if not addr or addr.user_id != user.id:
        return jsonify({"msg": "Address not found"}), 404
        
    db.session.delete(addr)
    db.session.commit()
    return jsonify({"msg": "Address deleted"})



## TESTING DONE :--
@user_bp.route('/user/addresses/<int:id>/default', methods=['PUT'])
@jwt_required()
def set_default_address(id):
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    addr = Address.query.get(id)
    if not addr or addr.user_id != user.id:
        return jsonify({"msg": "Address not found"}), 404

    # Unset all
    Address.query.filter_by(user_id=user.id).update({"is_default": False})

    addr.is_default = True
    db.session.commit()

    return jsonify({"msg": "Default address set"}), 200


# ----------------------------------------------------------------------
# 🛍 PRODUCTS (Read Only - Cached)  #  | ProductDetails.vue page api changed  |  API TESTING DONE 
# ----------------------------------------------------------------------

def product_to_details_view(product):
    primary_image = None
    gallery = []

    # 1. Image Logic
    for img in product.images:
        gallery.append(img.image_url)
        if img.is_primary:
            primary_image = img.image_url

    if not primary_image and gallery:
        primary_image = gallery[0]
    elif not gallery:
        primary_image = "https://via.placeholder.com/600" # Fallback
        gallery = [primary_image]

    # 2. Attribute Logic (Assuming ProductAttribute model has key/value)
    # We filter out 'care' and 'color' to put them in specific fields
    specs_dict = {}
    care_instruction = "Clean with a dry cloth." # Default
    colors_list = []

    for attr in product.attributes:
        k = attr.key.lower()
        v = attr.value
        
        if k == 'care':
            care_instruction = v
        elif k == 'color':
            # Try to map common names to hex, or just pass the name
            # You can expand this mapping or store hex in DB
            color_map = {"black": "#000", "white": "#fff", "red": "#f00", "blue": "#00f"}
            hex_code = color_map.get(v.lower(), "#ccc") 
            colors_list.append({"name": v, "hex": hex_code})
        else:
            specs_dict[attr.key] = v

    return {
        "id": product.id,
        "name": product.name,
        "tagline": product.description[:50] + "..." if product.description else "Premium Quality",
        "sku": product.sku,
        "price": product.price,
        "originalPrice": product.sale_price if product.sale_price is not None else None,
        "inStock": product.stock_quantity > 0,
        "description": product.description,
        "badge": "Best Seller" if product.is_featured else None,
        "images": gallery,
        "specs": specs_dict,
        "care": care_instruction,
        "colors": colors_list,
        "rating": 4.5, # Static for now if reviews table empty
        "reviewCount": 0
    }




## TESTING DONE :--
@user_bp.route('/products/<int:id>', methods=['GET'])
@cache.cached(timeout=60)
def get_product(id):
    product = Product.query.get(id)

    if not product or not product.is_active:
        return jsonify({"msg": "Product not found"}), 404

    return jsonify({
        "msg": "Product details loaded",
        "data": product_to_details_view(product)
    }), 200


## TESTING DONE :--
@user_bp.route('/products/<int:id>/related', methods=['GET'])
@cache.cached(timeout=60)
def related_products(id):
    product = Product.query.get(id)
    if not product:
        return jsonify({"data": []})

    related = Product.query.filter(
        Product.category_id == product.category_id,
        Product.id != id,
        Product.is_active == True
    ).limit(6).all()

    return jsonify({
        "data": [
            {
                "id": p.id,
                "name": p.name,
                "price": p.price,
                "image": p.images[0].image_url if p.images else None
            } for p in related
        ]
    }), 200



# ----------------------------------------------------------------------
# ❤️ WISHLIST  |  WishlistView.vue page api changed
# ----------------------------------------------------------------------


# Insert this function at the top of user_operations.py or api.py

def wishlist_to_vue(wishlist_item):
    product = wishlist_item.product
    
    # Logic to get the Primary Image
    image_url = "https://via.placeholder.com/300x400" # Default fallback
    if product.images:
        # Find the image marked is_primary, or default to the first one
        primary = next((img for img in product.images if img.is_primary), product.images[0])
        image_url = primary.image_url

    return {
        # We return the Product ID as the main ID for easier frontend logic
        "id": product.id, 
        "product": {
            "id": product.id,
            "name": product.name,
            "price": product.price,
            "category_name": product.category.name if product.category else "General",
            "stock_quantity": product.stock_quantity,
            "image": image_url
        },
        "added_at": wishlist_item.added_at.isoformat()
    }



## TESTING DONE :--
@user_bp.route('/user/wishlist', methods=['GET'])
@jwt_required()
def get_wishlist():
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    return jsonify({
        "msg": "Wishlist fetched",
        "data": [wishlist_to_vue(w) for w in user.wishlist_items]
    }), 200


## TESTING DONE :--
@user_bp.route('/user/wishlist/<int:product_id>', methods=['POST'])
@jwt_required()
def add_to_wishlist(product_id):
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    exists = Wishlist.query.filter_by(
        user_id=user.id,
        product_id=product_id
    ).first()

    if exists:
        return jsonify({"msg": "Product already in wishlist"}), 400

    new_item = Wishlist(user_id=user.id, product_id=product_id)
    db.session.add(new_item)
    db.session.commit()

    return jsonify({
        "msg": "Added to wishlist",
        "data": wishlist_to_vue(new_item)
    }), 201


## TESTING DONE :--
@user_bp.route('/user/wishlist/<int:product_id>', methods=['DELETE'])
@jwt_required()
def removes_from_wishlist(product_id):
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    item = Wishlist.query.filter_by(
        user_id=user.id,
        product_id=product_id
    ).first()

    if not item:
        return jsonify({"msg": "Item not in wishlist"}), 404

    db.session.delete(item)
    db.session.commit()

    return jsonify({"msg": "Removed from wishlist"}), 200


## TESTING DONE
@user_bp.route('/user/wishlist', methods=['DELETE'])
@jwt_required()
def clear_from_wishlist():
    user = get_current_user()
    Wishlist.query.filter_by(user_id=user.id).delete()
    db.session.commit()

    return jsonify({"msg": "Wishlist cleared"}), 200



## TESTING DONE 

@user_bp.route('/user/wishlist/move-to-cart', methods=['POST'])
@jwt_required()
def move_wishlist_to_cart():
    user = get_current_user()
    data = request.get_json(silent=True) or {}

    product_id = data.get("product_id")
    quantity = data.get("quantity", 1)

    if not product_id:
        return jsonify({"msg": "product_id is required"}), 400

    wishlist_item = Wishlist.query.filter_by(
        user_id=user.id,
        product_id=product_id
    ).first()

    if not wishlist_item:
        return jsonify({"msg": "Item not found in wishlist"}), 404

    product = Product.query.filter_by(id=product_id, is_active=True).first()
    if not product or product.stock_quantity < 1:
        return jsonify({"msg": "Product is out of stock"}), 409
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1 or quantity > product.stock_quantity:
        return jsonify({"msg": "Requested quantity is unavailable"}), 400

    # Add / merge cart item
    cart_item = CartItem.query.filter_by(
        user_id=user.id,
        product_id=product_id
    ).first()

    if cart_item:
        if cart_item.quantity + quantity > product.stock_quantity:
            return jsonify({"msg": "Requested quantity exceeds available stock"}), 409
        cart_item.quantity += quantity
    else:
        cart_item = CartItem(
            user_id=user.id,
            product_id=product_id,
            quantity=quantity
        )
        db.session.add(cart_item)

    # Remove from wishlist
    db.session.delete(wishlist_item)
    db.session.commit()

    return jsonify({"msg": "Moved to cart"}), 200




# ----------------------------------------------------------------------
# 🛒 CART  |  CartView.vue page api changed  |  API TESTING DONE
# ----------------------------------------------------------------------


##  TESTING DONE
@user_bp.route('/user/cart', methods=['GET'])
@jwt_required()
def get_cart():
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    cart_items = []
    subtotal = 0
    total_qty = 0

    for item in user.cart_items:
        ui_item = cart_item_to_vue(item)
        subtotal += ui_item["price"] * ui_item["quantity"]
        total_qty += ui_item["quantity"]
        cart_items.append(ui_item)

    return jsonify({
        "data": cart_items,
        "cart_count": total_qty,
        "subtotal": round(subtotal, 2),
        "msg": "Cart fetched"
    }), 200



##  TESTING DONE
@user_bp.route('/user/cart/<int:product_id>', methods=['POST'])
@jwt_required()
def add_to_cart(product_id):
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    product = Product.query.get(product_id)
    if not product or not product.is_active:
        return jsonify({"msg": "Product unavailable"}), 404

    cart_item = CartItem.query.filter_by(
        user_id=user.id,
        product_id=product_id
    ).first()

    requested_quantity = (cart_item.quantity if cart_item else 0) + 1
    if product.stock_quantity < requested_quantity:
        return jsonify({"msg": "Requested quantity exceeds available stock"}), 409

    if cart_item:
        cart_item.quantity += 1
    else:
        cart_item = CartItem(
            user_id=user.id,
            product_id=product_id,
            quantity=1
        )
        db.session.add(cart_item)

    db.session.commit()

    return jsonify({
        "msg": "Added to cart",
        "data": cart_item_to_vue(cart_item)
    }), 200


##  TESTING DONE
@user_bp.route('/user/cart/<int:product_id>', methods=['PUT'])
@jwt_required()
def update_cart_quantity(product_id):
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    qty = data.get("quantity")

    if isinstance(qty, bool) or not isinstance(qty, int) or qty < 1:
        return jsonify({"msg": "Invalid quantity"}), 400

    cart_item = CartItem.query.filter_by(
        user_id=user.id,
        product_id=product_id
    ).first()

    if not cart_item:
        return jsonify({"msg": "Item not in cart"}), 404

    if not cart_item.product.is_active or qty > cart_item.product.stock_quantity:
        return jsonify({"msg": "Requested quantity exceeds available stock"}), 409

    cart_item.quantity = qty
    db.session.commit()

    return jsonify({
        "msg": "Quantity updated",
        "data": cart_item_to_vue(cart_item)
    }), 200


##  TESTING DONE
@user_bp.route('/user/cart/<int:product_id>', methods=['DELETE'])
@jwt_required()
def remove_from_cart(product_id):
    user = get_current_user()
    cart_item = CartItem.query.filter_by(
        user_id=user.id,
        product_id=product_id
    ).first()

    if not cart_item:
        return jsonify({"msg": "Item not in cart"}), 404

    db.session.delete(cart_item)
    db.session.commit()

    return jsonify({"msg": "Removed from cart"}), 200


# ----------------------------------------------------------------------
# 💳 CHECKOUT + ORDERS   |  CheckoutView.vue page api changed  |  API TESTING DONE
# ----------------------------------------------------------------------

##  TESTING DONE
@user_bp.route('/user/checkout/summary', methods=['GET'])
@jwt_required()
def checkout_summary():
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    items = []
    subtotal = Decimal("0.00")

    for item in user.cart_items:
        if not item.product or not item.product.is_active:
            return jsonify({"msg": "A cart product is no longer available"}), 409
        price = Decimal(str(
            item.product.sale_price
            if item.product.sale_price is not None
            else item.product.price
        ))
        line_total = (price * item.quantity).quantize(Decimal("0.01"))
        subtotal += line_total

        items.append({
            "product_id": item.product_id,
            "name": item.product.name,
            "quantity": item.quantity,
            "price": float(price),
            "line_total": float(line_total),
            "image": item.product.images[0].image_url if item.product.images else None
        })

    subtotal = subtotal.quantize(Decimal("0.01"))
    return jsonify({
        "items": items,
        "subtotal": float(subtotal),
        "shipping": 0,           # standard delivery default
        "tax": 0,
        "total": float(subtotal),
        "msg": "Checkout summary loaded"
    }), 200



##  TESTING DONE
@user_bp.route('/user/orders', methods=['POST'])
@jwt_required()
def place_order():
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    release_expired_orders()
    cart_items = CartItem.query.filter_by(user_id=user.id).order_by(CartItem.product_id).all()
    if not cart_items:
        return jsonify({"msg": "Cart is empty"}), 400

    pending_order = Order.query.filter(
        Order.user_id == user.id,
        Order.status == "Pending Payment",
        Order.expires_at > utcnow(),
    ).order_by(Order.created_at.desc()).first()
    if pending_order:
        expected_cart = sorted(
            (item.product_id, item.quantity) for item in pending_order.items
        )
        current_cart = sorted(
            (item.product_id, item.quantity) for item in cart_items
        )
        if expected_cart != current_cart:
            return jsonify({"msg": "A payment for a different cart is still active. Wait for it to expire before changing checkout."}), 409
        return jsonify(_payment_order_response(pending_order)), 200

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"msg": "A JSON request body is required"}), 400
    if data.get("delivery_method", "standard") != "standard":
        return jsonify({"msg": "Only standard delivery is currently available"}), 400

    required = (
        "shipping_full_name",
        "shipping_phone",
        "shipping_address",
        "shipping_city",
        "shipping_state",
        "shipping_zip",
        "shipping_country",
    )
    if any(not isinstance(data.get(field), str) or not data[field].strip() for field in required):
        return jsonify({"msg": "Complete all required shipping address fields"}), 400
    if data["shipping_country"].strip().lower() not in ("india", "in"):
        return jsonify({"msg": "We currently ship to India only"}), 400
    if len(data["shipping_full_name"]) > 100 or len(data["shipping_phone"]) > 20:
        return jsonify({"msg": "Shipping name or phone number is too long"}), 400
    if any(len(data[field]) > limit for field, limit in (
        ("shipping_address", 500),
        ("shipping_city", 100),
        ("shipping_state", 100),
        ("shipping_zip", 20),
    )):
        return jsonify({"msg": "A shipping address field is too long"}), 400

    client = _razorpay_client()
    if client is None:
        return jsonify({"msg": "Online payment is not configured"}), 503

    product_ids = [item.product_id for item in cart_items]
    products = Product.query.filter(
        Product.id.in_(product_ids)
    ).order_by(Product.id).with_for_update().all()
    products_by_id = {product.id: product for product in products}

    subtotal = Decimal("0.00")
    order_items = []
    for item in cart_items:
        product = products_by_id.get(item.product_id)
        if not product or not product.is_active:
            return jsonify({"msg": "A cart product is no longer available"}), 409
        if isinstance(item.quantity, bool) or not isinstance(item.quantity, int) or item.quantity < 1 or item.quantity > product.stock_quantity:
            return jsonify({"msg": f"Insufficient stock for {product.name}"}), 409

        unit_price = Decimal(str(
            product.sale_price
            if product.sale_price is not None
            else product.price
        )).quantize(Decimal("0.01"))
        subtotal += unit_price * item.quantity
        primary_image = next(
            (image.image_url for image in product.images if image.is_primary),
            product.images[0].image_url if product.images else None,
        )
        order_items.append((item, product, unit_price, primary_image))

    total = subtotal.quantize(Decimal("0.01"))
    amount_paise = int(total * 100)
    if amount_paise < 100:
        return jsonify({"msg": "The order total must be at least ₹1"}), 400

    order_number = f"ORD-{uuid.uuid4().hex[:12].upper()}"
    try:
        gateway_order = client.order.create(data={
            "amount": amount_paise,
            "currency": "INR",
            "receipt": order_number,
            "notes": {"customer_id": str(user.id)},
        })

        order = Order(
            user_id=user.id,
            order_number=order_number,
            total_amount=float(total),
            tax_amount=0,
            shipping_cost=0,
            status="Pending Payment",
            payment_status="Pending",
            payment_method="Razorpay",
            currency="INR",
            razorpay_order_id=gateway_order["id"],
            expires_at=utcnow() + timedelta(minutes=30),
            shipping_full_name=data["shipping_full_name"].strip(),
            shipping_address=data["shipping_address"].strip(),
            shipping_city=data["shipping_city"].strip(),
            shipping_state=data["shipping_state"].strip(),
            shipping_zip=data["shipping_zip"].strip(),
            shipping_country="India",
            shipping_phone=data["shipping_phone"].strip(),
        )
        db.session.add(order)
        db.session.flush()

        for item, product, unit_price, image_url in order_items:
            product.stock_quantity -= item.quantity
            db.session.add(OrderItem(
                order_id=order.id,
                product_id=product.id,
                product_name=product.name,
                quantity=item.quantity,
                price_at_purchase=float(unit_price),
                image_url=image_url,
            ))

        db.session.commit()
        return jsonify(_payment_order_response(order)), 201
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Could not create checkout order")
        return jsonify({"msg": "Could not start checkout. Please try again."}), 502


def release_expired_orders():
    now = utcnow()
    expired_orders = Order.query.filter(
        Order.status == "Pending Payment",
        Order.expires_at <= now,
    ).with_for_update().all()
    for order in expired_orders:
        for item in order.items:
            product = Product.query.filter_by(id=item.product_id).with_for_update().first()
            if product:
                product.stock_quantity += item.quantity
        order.status = "Cancelled"
        order.payment_status = "Expired"
    db.session.commit()
    return len(expired_orders)


@user_bp.route('/user/orders/<int:order_id>/payment', methods=['GET'])
@jwt_required()
def get_order_payment(order_id):
    user = get_current_user()
    if not user:
        return jsonify({"msg": "Account is unavailable"}), 403

    release_expired_orders()
    order = Order.query.filter_by(id=order_id, user_id=user.id).first()
    if not order:
        return jsonify({"msg": "Order not found"}), 404
    if order.status != "Pending Payment" or not order.razorpay_order_id:
        return jsonify({"msg": "This order is not awaiting payment"}), 409
    return jsonify(_payment_order_response(order)), 200


@user_bp.route('/user/orders/<int:order_id>/payment/verify', methods=['POST'])
@jwt_required()
def verify_order_payment(order_id):
    user = get_current_user()
    if not user:
        return jsonify({"msg": "Account is unavailable"}), 403

    release_expired_orders()
    order = Order.query.filter_by(id=order_id, user_id=user.id).with_for_update().first()
    if not order:
        return jsonify({"msg": "Order not found"}), 404
    if order.payment_status == "Paid":
        return jsonify({"msg": "Payment already confirmed", "order_id": order.id}), 200
    if order.status != "Pending Payment" or not order.razorpay_order_id:
        return jsonify({"msg": "This order is not awaiting payment"}), 409

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"msg": "Payment details are required"}), 400
    payment_id = data.get("razorpay_payment_id")
    signature = data.get("razorpay_signature")
    if not isinstance(payment_id, str) or not isinstance(signature, str):
        return jsonify({"msg": "Payment verification details are incomplete"}), 400

    client = _razorpay_client()
    if client is None:
        return jsonify({"msg": "Online payment is not configured"}), 503
    try:
        client.utility.verify_payment_signature({
            "razorpay_order_id": order.razorpay_order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": signature,
        })
        payment = client.payment.fetch(payment_id)
    except SignatureVerificationError:
        return jsonify({"msg": "Invalid payment signature"}), 400
    except Exception:
        current_app.logger.exception("Razorpay payment verification failed")
        return jsonify({"msg": "Payment could not be verified"}), 502

    if (
        payment.get("order_id") != order.razorpay_order_id
        or payment.get("amount") != int(Decimal(str(order.total_amount)) * 100)
        or payment.get("currency") != "INR"
        or payment.get("status") != "captured"
    ):
        return jsonify({"msg": "Payment is not captured for the expected amount"}), 409

    order.razorpay_payment_id = payment_id
    order.payment_status = "Paid"
    order.status = "Processing"
    _clear_order_cart(order)
    db.session.commit()
    return jsonify({"msg": "Payment verified", "order_id": order.id}), 200


@user_bp.route('/payments/razorpay/webhook', methods=['POST'])
def razorpay_webhook():
    secret = current_app.config.get("RAZORPAY_WEBHOOK_SECRET")
    signature = request.headers.get("X-Razorpay-Signature", "")
    raw_body = request.get_data()
    if not secret or not signature:
        return jsonify({"msg": "Webhook is not configured"}), 503

    expected_signature = hmac.new(
        secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected_signature, signature):
        return jsonify({"msg": "Invalid webhook signature"}), 400

    try:
        payload = json.loads(raw_body)
        event = payload.get("event")
        payment = payload["payload"]["payment"]["entity"]
    except (ValueError, KeyError, TypeError):
        return jsonify({"msg": "Invalid webhook payload"}), 400

    if event != "payment.captured":
        return jsonify({"msg": "Event ignored"}), 200

    order = Order.query.filter_by(
        razorpay_order_id=payment.get("order_id")
    ).with_for_update().first()
    if not order:
        current_app.logger.error("Captured Razorpay payment has no matching local order")
        return jsonify({"msg": "Order not found"}), 404

    expected_amount = int(Decimal(str(order.total_amount)) * 100)
    if payment.get("amount") != expected_amount or payment.get("currency") != order.currency:
        current_app.logger.error("Captured Razorpay payment amount does not match local order %s", order.id)
        return jsonify({"msg": "Payment amount mismatch"}), 400

    if order.status == "Cancelled":
        order.status = "Payment Review"
        order.payment_status = "Refund Required"
        order.razorpay_payment_id = payment.get("id")
        current_app.logger.error("Payment captured after order expiry; refund review required for order %s", order.id)
    elif order.payment_status != "Paid":
        order.razorpay_payment_id = payment.get("id")
        order.payment_status = "Paid"
        order.status = "Processing"
        _clear_order_cart(order)

    db.session.commit()
    return jsonify({"msg": "Webhook processed"}), 200



##  TESTING DONE
@user_bp.route('/user/orders/<int:id>', methods=['GET'])
@jwt_required()
def get_order_details(id):
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404
        
    order = Order.query.get(id)
    if not order or order.user_id != user.id:
        return jsonify({"msg": "Order not found"}), 404
        
    return jsonify({"data": order.serialize(), "msg": "Order details"})


# ----------------------------------------------------------------------
# 📬 MESSAGES  |  API TESTING DONE
# ----------------------------------------------------------------------

##  TESTING DONE

@user_bp.route('/user/messages', methods=['POST'])
@jwt_required()
def send_message():
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404
        
    data = request.get_json()

    if not data.get('subject') or not data.get('message'):
        return jsonify({"msg": "Subject and message required"}), 400
        
    new_msg = Message(
        user_id=user.id,
        name=f"{user.first_name} {user.last_name}",
        email=user.email,
        subject=data.get('subject'),
        message=data['message'],   # ✅ FIXED
        status="New"
    )
    
    db.session.add(new_msg)
    db.session.commit()

    return jsonify({
        "msg": "Message sent",
        "data": new_msg.serialize()
    }), 201


##  TESTING DONE
@user_bp.route('/user/messages', methods=['GET'])
@jwt_required()
def get_my_messages():
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404
        
    msgs = Message.query.filter_by(user_id=user.id).order_by(Message.created_at.desc()).all()
    return jsonify({"data": [m.serialize() for m in msgs], "msg": "Messages fetched"})



# ----------------------------------------------------------------------
# 🌟 REVIEWS
# ----------------------------------------------------------------------


##  TESTING DONE

@user_bp.route('/products/<int:id>/review', methods=['POST'])
@jwt_required()
def add_review(id):
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404
        
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"msg": "A JSON request body is required"}), 400
    rating = data.get("rating")
    comment = data.get("comment", "")
    if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
        return jsonify({"msg": "Rating must be an integer from 1 to 5"}), 400
    if not isinstance(comment, str) or len(comment) > 2000:
        return jsonify({"msg": "Review comment must be 2000 characters or fewer"}), 400
    if not Product.query.filter_by(id=id, is_active=True).first():
        return jsonify({"msg": "Product not found"}), 404
    purchased = db.session.query(OrderItem.id).join(Order).filter(
        Order.user_id == user.id,
        OrderItem.product_id == id,
        Order.payment_status == "Paid",
        Order.status == "Delivered",
    ).first()
    if not purchased:
        return jsonify({"msg": "Only customers with a delivered order can review this product"}), 403
    if Review.query.filter_by(user_id=user.id, product_id=id).first():
        return jsonify({"msg": "You have already reviewed this product"}), 409

    review = Review(
        product_id=id,
        user_id=user.id,
        rating=rating,
        comment=comment.strip()
    )
    
    db.session.add(review)
    db.session.commit()
    return jsonify({"msg": "Review added", "data": review.serialize()}), 201


##  TESTING DONE

@user_bp.route('/products/<int:id>/reviews', methods=['GET'])
@cache.cached(timeout=60, query_string=True)
def get_product_reviews(id):
    # Public endpoint, no login needed
    reviews = Review.query.filter_by(product_id=id).order_by(Review.created_at.desc()).all()
    return jsonify({"data": [r.serialize() for r in reviews], "msg": "Reviews fetched"})



#  CategoryView.vue page apis :--


@user_bp.route('/products/category/<string:slug>', methods=['GET'])
def get_products_by_category(slug):
    # 1. Grab all Query Params
    sort = request.args.get('sort', 'relevance')
    page = request.args.get('page', 1, type=int)
    limit = request.args.get('limit', 12, type=int)
    price_min = request.args.get('price_min', type=float)
    price_max = request.args.get('price_max', type=float)
    in_stock = request.args.get('in_stock') # 'true'/'false' string
    on_sale = request.args.get('on_sale')   # 'true'/'false' string

    # 2. Base Query
    query = Product.query.filter(Product.is_active == True)

    # 3. Handle Category Filter
    if slug.lower() != "all":
        category = Category.query.filter_by(slug=slug).first()
        if not category:
            return jsonify({"msg": "Category not found", "data": []}), 404
        query = query.filter(Product.category_id == category.id)

    # 4. --- APPLY MISSING FILTERS ---
    if price_min is not None:
        query = query.filter(Product.price >= price_min)
    
    if price_max is not None:
        query = query.filter(Product.price <= price_max)

    if in_stock == 'true':
        query = query.filter(Product.stock_quantity > 0)

    if on_sale == 'true':
        # Assuming 'sale_price' is not Null when on sale
        query = query.filter(Product.sale_price.isnot(None))

    # 5. Sorting
    if sort == "price_low":
        query = query.order_by(Product.price.asc())
    elif sort == "price_high":
        query = query.order_by(Product.price.desc())
    elif sort == "newest":
        query = query.order_by(Product.created_at.desc())

    # 6. Pagination
    pagination = query.paginate(page=page, per_page=limit, error_out=False)

    return jsonify({
        "msg": "Products fetched",
        "total": pagination.total,
        "page": page,
        "pages": pagination.pages,
        "data": [product_to_user_vue(p) for p in pagination.items]
    }), 200



##  TESTING DONE  

@user_bp.route('/categories/<string:slug>', methods=['GET'])
def get_category(slug):
    category = Category.query.filter_by(slug=slug).first()
    if not category:
        return jsonify({"msg": "Category not found"}), 404

    return jsonify({
        "data": category.serialize(),
        "msg": "Category fetched"
    }), 200



@user_bp.route('/categories', methods=['GET'])
def list_navbar_categories():
    # Fetch all categories, sorted alphabetically
    categories = Category.query.order_by(Category.name.asc()).all()
    
    # Return list using your model's serialize() method
    return jsonify({
        "msg": "Categories fetched successfully",
        "data": [c.serialize() for c in categories] 
    }), 200



# ContactView.vue Page apis :--


##  TESTING DONE

@user_bp.route('/contact', methods=['POST'])
def submit_contact_message():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"msg": "A JSON request body is required"}), 400

    name = data.get("name")
    email = data.get("email")
    subject = data.get("subject")
    message = data.get("message")

    if (
        not isinstance(name, str)
        or not name.strip()
        or not isinstance(email, str)
        or not email.strip()
        or not isinstance(message, str)
        or not message.strip()
        or len(name) > 100
        or len(email) > 120
        or len(message) > 5000
        or (subject is not None and (not isinstance(subject, str) or len(subject) > 200))
    ):
        return jsonify({"msg": "Name, email and message are required"}), 400

    new_msg = Message(
        name=name.strip(),
        email=email.strip().lower(),
        subject=subject.strip() if subject else None,
        message=message.strip()
    )

    db.session.add(new_msg)
    db.session.commit()

    return jsonify({
        "msg": "Message received successfully"
    }), 201




# NewArrivalsView.vue page :--

##  TESTING DONE

@user_bp.route('/products/new-arrivals', methods=['GET'])
def new_arrivals():
    sort = request.args.get('sort', 'newest')
    page = int(request.args.get('page', 1))
    limit = int(request.args.get('limit', 8))

    query = Product.query.filter(Product.is_active == True)

    # Sorting
    if sort == 'price_low':
        query = query.order_by(Product.price.asc())
    elif sort == 'price_high':
        query = query.order_by(Product.price.desc())
    else:
        # newest first
        query = query.order_by(Product.created_at.desc())

    pagination = query.paginate(page=page, per_page=limit, error_out=False)

    return jsonify({
        "msg": "New arrivals fetched",
        "total": pagination.total,
        "page": page,
        "pages": pagination.pages,
        "data": [product_card_dto(p) for p in pagination.items]
    }), 200




# OrderSuccessView.vue Page apis :--

##  TESTING DONE

@user_bp.route('/user/orders/<int:order_id>/success', methods=['GET'])
@jwt_required()
def get_order_success(order_id):
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    order = Order.query.get(order_id)
    if not order or order.user_id != user.id:
        return jsonify({"msg": "Order not found"}), 404

    items = []

    for item in order.items:
        image = item.image_url
        product = Product.query.get(item.product_id) if not image else None
        if product:
            image = next(
                (img.image_url for img in product.images if img.is_primary),
                product.images[0].image_url if product.images else None,
            )

        items.append({
            "id": item.id,
            "name": item.product_name,
            "variant": "",                     # UI-only, safe default
            "price": item.price_at_purchase,
            "quantity": item.quantity,
            "image": image
        })

    return jsonify({
        "msg": "Order success details loaded",
        "data": {
            "id": order.id,
            "orderNumber": order.order_number,
            "orderDate": order.created_at.strftime("%b %d, %Y"),
            "customerName": order.shipping_full_name,
            "estimatedDelivery": "5–7 Business Days",  # computed, not DB
            "total": float(order.total_amount),
            "paymentMethod": order.payment_method,
            "paymentStatus": order.payment_status,
            "status": order.status,
            "shippingAddress": {
                "street": order.shipping_address,
                "city": order.shipping_city,
                "state": order.shipping_state,
                "zip": order.shipping_zip,
                "country": order.shipping_country
            },
            "items": items
        }
    }), 200




# OrdersView.vue Page apis :--

## TESTING DONE :--

@user_bp.route('/user/orders', methods=['GET'])
@jwt_required()
def get_user_orders():
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    status = request.args.get("status")
    query = Order.query.filter_by(user_id=user.id)

    if status and status != "All":
        query = query.filter(Order.status == status)

    # Sort by newest first
    orders = query.order_by(Order.created_at.desc()).all()

    result = []
    for order in orders:
        items_preview = []
        for item in order.items:
            # --- FIX: ROBUST IMAGE LOGIC ---
            # Default placeholder
            image_url = "https://via.placeholder.com/150?text=No+Image"
            
            # Try to get real product image
            if item.product and item.product.images:
                # Find primary image, or fallback to the first one available
                primary = next((img for img in item.product.images if img.is_primary), None)
                if primary:
                    image_url = primary.image_url
                elif len(item.product.images) > 0:
                    image_url = item.product.images[0].image_url
            elif item.image_url:
                image_url = item.image_url

            items_preview.append({
                # Fallback to "Unknown Product" if name is missing in DB
                "name": item.product_name or "Unknown Product", 
                "qty": item.quantity,
                "price": item.price_at_purchase,
                "image": image_url
            })

        result.append({
            "id": order.id,                 # INT: Primary Key (For Invoice Button)
            "order_number": order.order_number, # STRING: For Display (ORD-123)
            "date": order.created_at.strftime("%b %d, %Y"),
            "total": float(order.total_amount),
            "status": order.status,
            "payment_status": order.payment_status,
            # Handle missing delivery message gracefully
            "deliveryMsg": f"Status: {order.status}", 
            "items": items_preview
        })

    return jsonify({
        "data": result,
        "total": len(result),
        "msg": "Orders fetched successfully"
    }), 200




##  TESTING DONE

@user_bp.route('/user/orders/<int:order_id>/invoice', methods=['GET'])
@jwt_required()
def download_invoice(order_id):
    user = get_current_user()
    if not user:
        return jsonify({"msg": "User not found"}), 404

    order = Order.query.get(order_id)
    if not order or order.user_id != user.id:
        return jsonify({"msg": "Order not found"}), 404

    # Later: generate PDF
    return jsonify({
        "msg": "Invoice generation triggered",
        "order_id": order.order_number
    }), 200




# SearchResultsView.vue page :--

##  TESTING DONE

@user_bp.route('/products/search', methods=['GET'])
def search_products():
    q = request.args.get('q', '').strip()
    category = request.args.get('category')
    sort = request.args.get('sort', 'relevance')
    page = int(request.args.get('page', 1))
    limit = int(request.args.get('limit', 12))

    if not q:
        return jsonify({"msg": "Search query required"}), 400

    query = Product.query.filter(Product.is_active == True)

    # 🔍 Keyword search (name + description)
    query = query.filter(
        Product.name.ilike(f"%{q}%") |
        Product.description.ilike(f"%{q}%")
    )

    # 🗂️ Category filter
    if category and category != "All":
        query = query.join(Category).filter(Category.name == category)

    # ↕️ Sorting
    if sort == "price_low":
        query = query.order_by(Product.price.asc())
    elif sort == "price_high":
        query = query.order_by(Product.price.desc())
    elif sort == "newest":
        query = query.order_by(Product.created_at.desc())
    else:
        # relevance fallback
        query = query.order_by(Product.created_at.desc())

    pagination = query.paginate(page=page, per_page=limit, error_out=False)

    return jsonify({
        "query": q,
        "total": pagination.total,
        "page": page,
        "pages": pagination.pages,
        "data": [product_card_dto(p) for p in pagination.items]
    }), 200





# ShopView.vue page :--

##  TESTING DONE

@user_bp.route('/products', methods=['GET'])
def list_shop_products():
    category_id = request.args.get('category_id')
    price_min = request.args.get('price_min', type=float)
    price_max = request.args.get('price_max', type=float)
    in_stock = request.args.get('in_stock')
    on_sale = request.args.get('on_sale')
    sort = request.args.get('sort', 'newest')
    page = request.args.get('page', 1, type=int)
    limit = request.args.get('limit', 12, type=int)

    query = Product.query.filter(Product.is_active == True)

    # 🗂️ Category
    if category_id:
        query = query.filter(Product.category_id == category_id)

    # 💰 Price range
    if price_min is not None:
        query = query.filter(Product.price >= price_min)
    if price_max is not None:
        query = query.filter(Product.price <= price_max)

    # 🟢 In stock
    if in_stock == "true":
        query = query.filter(Product.stock_quantity > 0)

    # 🔖 On sale
    if on_sale == "true":
        query = query.filter(Product.sale_price.isnot(None))

    # ↕️ Sorting
    if sort == "price_low":
        query = query.order_by(Product.price.asc())
    elif sort == "price_high":
        query = query.order_by(Product.price.desc())
    else:  # newest
        query = query.order_by(Product.created_at.desc())

    pagination = query.paginate(page=page, per_page=limit, error_out=False)

    return jsonify({
        "total": pagination.total,
        "page": page,
        "pages": pagination.pages,
        "data": [shop_product_card_dto(p) for p in pagination.items]
    }), 200




