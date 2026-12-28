import hashlib
import hmac
import json
import os
import unittest
from unittest.mock import patch

os.environ["APP_ENV"] = "development"
os.environ["DATABASE_URL"] = "sqlite:///development.db"

from flask_jwt_extended import create_access_token

from app.app import app
from app.models.models import CartItem, Category, Order, Product, User, db


class FakeRazorpayClient:
    def __init__(self):
        self.created_order = None
        self.payment_amount = 2100
        self.order = self
        self.payment = self
        self.utility = self

    def create(self, data):
        self.created_order = data
        return {"id": "gateway_order_123"}

    def verify_payment_signature(self, _data):
        return None

    def fetch(self, _payment_id):
        return {
            "order_id": "gateway_order_123",
            "amount": self.payment_amount,
            "currency": "INR",
            "status": "captured",
        }


class CheckoutSecurityTests(unittest.TestCase):
    def setUp(self):
        app.config.update(
            TESTING=True,
            SQLALCHEMY_DATABASE_URI="sqlite://",
            JWT_SECRET_KEY="test-secret-key-that-is-long-enough",
            RAZORPAY_KEY_ID="rzp_test_id",
            RAZORPAY_KEY_SECRET="test-secret",
            RAZORPAY_WEBHOOK_SECRET="webhook-secret",
        )
        with app.app_context():
            db.drop_all()
            db.create_all()
            self.user = User(
                email="buyer@example.com",
                password_hash="not-used",
                is_active=True,
                is_admin=False,
            )
            category = Category(name="Clothing", slug="clothing")
            db.session.add_all([self.user, category])
            db.session.flush()
            self.product = Product(
                name="Shirt",
                slug="shirt",
                price=15.0,
                sale_price=10.5,
                stock_quantity=5,
                category_id=category.id,
                is_active=True,
            )
            db.session.add(self.product)
            db.session.flush()
            db.session.add(CartItem(
                user_id=self.user.id,
                product_id=self.product.id,
                quantity=2,
            ))
            db.session.commit()
            self.user_email = self.user.email
            self.product_id = self.product.id
            self.token = create_access_token(identity=self.user.email)

        self.client = app.test_client()
        self.headers = {"Authorization": f"Bearer {self.token}"}
        self.shipping = {
            "delivery_method": "standard",
            "shipping_full_name": "Test Buyer",
            "shipping_phone": "9876543210",
            "shipping_address": "10 Test Street",
            "shipping_city": "Mumbai",
            "shipping_state": "Maharashtra",
            "shipping_zip": "400001",
            "shipping_country": "India",
        }
        self.gateway = FakeRazorpayClient()

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()

    def test_checkout_uses_server_price_and_is_idempotent_for_pending_cart(self):
        with patch(
            "app.resources.productlisting.user_operations._razorpay_client",
            return_value=self.gateway,
        ):
            first = self.client.post(
                "/api/user/orders", json=self.shipping, headers=self.headers
            )
            second = self.client.post(
                "/api/user/orders", json=self.shipping, headers=self.headers
            )

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json["order_id"], second.json["order_id"])
        self.assertEqual(self.gateway.created_order["amount"], 2100)
        self.assertEqual(self.gateway.created_order["currency"], "INR")

        with app.app_context():
            product = db.session.get(Product, self.product_id)
            self.assertEqual(product.stock_quantity, 3)
            self.assertEqual(Order.query.count(), 1)
            self.assertEqual(CartItem.query.count(), 1)

    def test_payment_must_be_captured_for_the_expected_amount_to_confirm_order(self):
        with patch(
            "app.resources.productlisting.user_operations._razorpay_client",
            return_value=self.gateway,
        ):
            created = self.client.post(
                "/api/user/orders", json=self.shipping, headers=self.headers
            )
            self.gateway.payment_amount = 2000
            rejected = self.client.post(
                f"/api/user/orders/{created.json['order_id']}/payment/verify",
                json={
                    "razorpay_payment_id": "payment_123",
                    "razorpay_signature": "signature",
                },
                headers=self.headers,
            )

        self.assertEqual(rejected.status_code, 409)
        with app.app_context():
            order = Order.query.one()
            self.assertEqual(order.payment_status, "Pending")
            self.assertEqual(order.status, "Pending Payment")

    def test_webhook_requires_signature_and_processes_capture_idempotently(self):
        with patch(
            "app.resources.productlisting.user_operations._razorpay_client",
            return_value=self.gateway,
        ):
            created = self.client.post(
                "/api/user/orders", json=self.shipping, headers=self.headers
            )

        payload = json.dumps({
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "payment_123",
                        "order_id": "gateway_order_123",
                        "amount": 2100,
                        "currency": "INR",
                    }
                }
            },
        }).encode()
        invalid = self.client.post(
            "/api/payments/razorpay/webhook",
            data=payload,
            headers={"X-Razorpay-Signature": "invalid"},
        )
        signature = hmac.new(
            b"webhook-secret", payload, hashlib.sha256
        ).hexdigest()

        with self.client:
            captured = self.client.post(
                "/api/payments/razorpay/webhook",
                data=payload,
                headers={"X-Razorpay-Signature": signature},
            )
            duplicate = self.client.post(
                "/api/payments/razorpay/webhook",
                data=payload,
                headers={"X-Razorpay-Signature": signature},
            )

        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(captured.status_code, 200)
        self.assertEqual(duplicate.status_code, 200)
        with app.app_context():
            order = db.session.get(Order, created.json["order_id"])
            self.assertEqual(order.payment_status, "Paid")
            self.assertEqual(order.status, "Processing")
            self.assertEqual(CartItem.query.count(), 0)

    def test_new_arrivals_endpoint_serializes_products(self):
        response = self.client.get("/api/products/new-arrivals")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["data"][0]["id"], self.product_id)


if __name__ == "__main__":
    unittest.main()
