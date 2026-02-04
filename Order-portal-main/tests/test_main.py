import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from main import app, get_db, hash_password, verify_password, user_authentication
from db import Base, User, Products, Order, Payment ,Transactions
import os
import shutil
from io import BytesIO

# pytest test_main.py -v --html=report.html --self-contained-html

# Test database setup - Using separate database to avoid affecting main test.db
SQLALCHEMY_DATABASE_URL = "sqlite:///./test_suite.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)

# Setup and teardown
@pytest.fixture(autouse=True)
def setup_and_teardown():
    # Create fresh database and uploads directory for testing
    Base.metadata.create_all(bind=engine)
    os.makedirs("test_uploads", exist_ok=True)
    
    yield
    
    # Clean up after tests
    Base.metadata.drop_all(bind=engine)
    if os.path.exists("test_uploads"):
        shutil.rmtree("test_uploads")
    
    # Remove test database file after all tests
    if os.path.exists("test_suite.db"):
        try:
            os.remove("test_suite.db")
        except:
            pass  # File might be locked, will be cleaned up later

@pytest.fixture
def test_user():
    db = TestingSessionLocal()
    user = User(email="test@example.com", password=hash_password("password123"))
    db.add(user)
    db.commit()
    db.refresh(user)
    db.close()
    return user

@pytest.fixture
def test_product():
    db = TestingSessionLocal()
    product = Products(
        title="Test Product",
        description="Test Description",
        price=100.0,
        discount=20.0,
        image="uploads/test.jpg",
        category="Electronics"
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    db.close()
    return product

@pytest.fixture
def authenticated_client(test_user):
    with client as c:
        c.cookies.set("session", "test_session")
        response = c.post("/login", data={"email": "test@example.com", "password": "password123"})
        return c


# ==================== Authentication Tests ====================

class TestAuthentication:
    """Test cases for user authentication functionality"""
    
    def test_login_page_loads(self):
        """SUCCESS: Login page should load successfully"""
        response = client.get("/login")
        assert response.status_code == 200
        assert b"login" in response.content.lower() or b"email" in response.content.lower()

    def test_login_success(self, test_user):
        """SUCCESS: Valid credentials should log in user"""
        response = client.post("/login", data={
            "email": "test@example.com",
            "password": "password123"
        }, follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"] == "/products"

    def test_login_invalid_email_format(self):
        """FAIL: Invalid email format should be rejected"""
        response = client.post("/login", data={
            "email": "invalid-email",
            "password": "password123"
        })
        assert response.status_code == 200
        assert b"Invalid email" in response.content or b"error" in response.content.lower()

    def test_login_nonexistent_user(self):
        """FAIL: Non-existent user should redirect to register"""
        response = client.post("/login", data={
            "email": "nonexistent@example.com",
            "password": "password123"
        })
        assert response.status_code == 200
        assert b"register" in response.content.lower() or b"not found" in response.content.lower()

    def test_login_wrong_password(self, test_user):
        """FAIL: Wrong password should show error"""
        response = client.post("/login", data={
            "email": "test@example.com",
            "password": "wrongpassword"
        })
        assert response.status_code == 200
        assert b"not match" in response.content.lower() or b"error" in response.content.lower()

    def test_login_empty_fields(self):
        """EDGE: Empty fields should be handled"""
        response = client.post("/login", data={
            "email": "",
            "password": ""
        })
        assert response.status_code in [200, 422]


# ==================== Registration Tests ====================

class TestRegistration:
    """Test cases for user registration functionality"""
    
    def test_register_page_loads(self):
        """SUCCESS: Registration page should load"""
        response = client.get("/register")
        assert response.status_code == 200

    def test_register_success(self):
        """SUCCESS: New user should register successfully"""
        response = client.post("/register", data={
            "email": "newuser@example.com",
            "password": "password123"
        }, follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"] == "/products"

    def test_register_invalid_email(self):
        """FAIL: Invalid email should be rejected"""
        response = client.post("/register", data={
            "email": "invalid-email",
            "password": "password123"
        })
        assert response.status_code == 200
        assert b"Invalid email" in response.content or b"error" in response.content.lower()

    def test_register_existing_user(self, test_user):
        """FAIL: Existing email should redirect to login"""
        response = client.post("/register", data={
            "email": "test@example.com",
            "password": "password123"
        })
        assert response.status_code == 200
        assert b"exists" in response.content.lower() or b"login" in response.content.lower()

    def test_register_short_password(self):
        """FAIL: Password less than 5 characters should fail"""
        response = client.post("/register", data={
            "email": "test2@example.com",
            "password": "1234"
        })
        assert response.status_code == 200
        assert b"length" in response.content.lower() or b"greater than 5" in response.content.lower()

    def test_register_long_password(self):
        """EDGE: Very long password should be handled"""
        long_password = "a" * 80
        response = client.post("/register", data={
            "email": "test3@example.com",
            "password": long_password
        })
        assert response.status_code in [200, 400, 422]


# ==================== Password Reset Tests ====================

class TestPasswordReset:
    """Test cases for password reset functionality"""
    
    def test_forget_password_page_loads(self):
        """SUCCESS: Forget password page loads"""
        response = client.get("/forget-password")
        assert response.status_code == 200

    def test_password_update_success(self, test_user):
        """SUCCESS: Password should update successfully"""
        response = client.post("/password", data={
            "email": "test@example.com",
            "password": "newpassword123"
        }, follow_redirects=False)
        assert response.status_code == 303

    def test_password_update_nonexistent_email(self):
        """FAIL: Non-existent email should show error"""
        response = client.post("/password", data={
            "email": "nonexistent@example.com",
            "password": "newpassword123"
        })
        assert response.status_code == 200
        assert b"not found" in response.content.lower()

    def test_password_update_same_password(self, test_user):
        """FAIL: Same password should be rejected"""
        response = client.post("/password", data={
            "email": "test@example.com",
            "password": "password123"
        })
        assert response.status_code == 200
        assert b"same" in response.content.lower() or b"different" in response.content.lower()

    def test_password_update_short_password(self, test_user):
        """EDGE: Short password should be rejected"""
        response = client.post("/password", data={
            "email": "test@example.com",
            "password": "123"
        })
        assert response.status_code == 200
        assert b"length" in response.content.lower() or b"greater" in response.content.lower()


# ==================== Product Tests ====================

class TestProducts:
    """Test cases for product management"""
    
    def test_products_home_page(self):
        """SUCCESS: Home page with products loads"""
        response = client.get("/")
        assert response.status_code == 200

    def test_add_product_page_authenticated(self, test_user):
        """SUCCESS: Authenticated user can access add product page"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.get("/addproduct")
            assert response.status_code == 200

    def test_add_product_page_unauthenticated(self):
        """FAIL: Unauthenticated user redirected"""
        response = client.get("/addproduct", follow_redirects=False)
        assert response.status_code == 303

    def test_add_product_success(self, test_user):
        """SUCCESS: Product added successfully"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            
            test_image = BytesIO(b"fake image content")
            response = c.post("/add-product", data={
                "title": "New Product",
                "description": "Product Description",
                "price": "150.0",
                "discount": "25.0",
                "category": "Electronics"
            }, files={
                "image": ("test.jpg", test_image, "image/jpeg")
            })
            assert response.status_code == 200

    def test_add_product_missing_fields(self, test_user):
        """FAIL: Missing fields should show error"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.post("/add-product", data={
                "title": "Incomplete Product",
                "price": "100.0"
            })
            assert response.status_code == 200
            assert b"required" in response.content.lower() or b"fields" in response.content.lower()

    def test_add_product_invalid_discount(self, test_user):
        """FAIL: Invalid discount range should be rejected"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            
            test_image = BytesIO(b"fake image content")
            response = c.post("/add-product", data={
                "title": "Invalid Discount Product",
                "description": "Description",
                "price": "100.0",
                "discount": "95.0",
                "category": "Electronics"
            }, files={
                "image": ("test.jpg", test_image, "image/jpeg")
            })
            assert response.status_code == 200
            assert b"valid" in response.content.lower() or b"range" in response.content.lower()

    def test_add_duplicate_product(self, test_user, test_product):
        """FAIL: Duplicate product name should be rejected"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            
            test_image = BytesIO(b"fake image content")
            response = c.post("/add-product", data={
                "title": "Test Product",
                "description": "Description",
                "price": "100.0",
                "discount": "20.0",
                "category": "Electronics"
            }, files={
                "image": ("test.jpg", test_image, "image/jpeg")
            })
            assert response.status_code == 200
            assert b"exist" in response.content.lower()


# ==================== Order Tests ====================

class TestOrders:
    """Test cases for order functionality"""
    
    def test_create_order_success(self, test_user, test_product):
        """SUCCESS: Order created successfully"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.post("/order", data={
                "product_id": test_product.p_id,
                "quantity": 2
            }, follow_redirects=False)
            assert response.status_code == 303

    def test_create_order_invalid_product(self, test_user):
        """FAIL: Invalid product ID should redirect"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.post("/order", data={
                "product_id": 9999,
                "quantity": 1
            }, follow_redirects=False)
            assert response.status_code == 303

    def test_create_order_zero_quantity(self, test_user, test_product):
        """EDGE: Zero quantity should be rejected"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.post("/order", data={
                "product_id": test_product.p_id,
                "quantity": 0
            }, follow_redirects=False)
            assert response.status_code == 303

    def test_create_order_negative_quantity(self, test_user, test_product):
        """EDGE: Negative quantity should be rejected"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.post("/order", data={
                "product_id": test_product.p_id,
                "quantity": -1
            }, follow_redirects=False)
            assert response.status_code == 303

    def test_duplicate_order(self, test_user, test_product):
        """FAIL: Duplicate order for same product should show error"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            c.post("/order", data={"product_id": test_product.p_id, "quantity": 1})
            response = c.post("/order", data={"product_id": test_product.p_id, "quantity": 1})
            # Should redirect but session should have error message
            assert response.status_code == 303

    def test_view_orders(self, test_user):
        """SUCCESS: User can view their orders"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.get(f"/products/get-orders/{test_user.id}")
            assert response.status_code == 200

    def test_view_orders_unauthorized(self, test_user):
        """FAIL: User cannot view other user's orders"""
        db = TestingSessionLocal()
        other_user = User(email="other@example.com", password=hash_password("password123"))
        db.add(other_user)
        db.commit()
        db.refresh(other_user)
        db.close()
        
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.get(f"/products/get-orders/{other_user.id}", follow_redirects=False)
            assert response.status_code == 303


# ==================== Payment Tests ====================

class TestPayment:
    """Test cases for payment functionality"""
    
    def test_payment_page_without_checkout(self, test_user):
        """FAIL: Payment page without checkout should redirect"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.get("/payment", follow_redirects=False)
            assert response.status_code == 303

    def test_start_checkout_success(self, test_user, test_product):
        """SUCCESS: Checkout process starts successfully"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            c.post("/order", data={"product_id": test_product.p_id, "quantity": 1})
            response = c.post("/checkout/start", follow_redirects=False)
            assert response.status_code == 303

    def test_payment_cod_success(self, test_user, test_product):
        """SUCCESS: COD payment completes successfully"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            c.post("/order", data={"product_id": test_product.p_id, "quantity": 1})
            c.post("/checkout/start")
            response = c.post("/payment", data={"method": "COD"}, follow_redirects=False)
            assert response.status_code == 303

    def test_payment_online_success(self, test_user, test_product):
        """SUCCESS: Online payment completes successfully"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            c.post("/order", data={"product_id": test_product.p_id, "quantity": 1})
            c.post("/checkout/start")
            response = c.post("/payment", data={"method": "Credit Card"}, follow_redirects=False)
            assert response.status_code == 303

    def test_payment_without_orders(self, test_user):
        """FAIL: Payment without orders should redirect"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.post("/payment", data={"method": "COD"}, follow_redirects=False)
            assert response.status_code == 303


# ==================== Order Cancellation Tests ====================

class TestOrderCancellation:
    """Test cases for order cancellation"""
    
    def test_cancel_order_success(self, test_user, test_product):
        """SUCCESS: Pending order cancelled successfully"""
        db = TestingSessionLocal()
        order = Order(
            c_id=test_user.id,
            p_id=test_product.p_id,
            total_price=100.0,
            payment_status="pending",
            is_delivered=False,
            quantity=1
        )
        db.add(order)
        db.commit()
        db.refresh(order)
        order_id = order.o_id
        db.close()
        
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.post(f"/orders/cancel/{order_id}", follow_redirects=False)
            assert response.status_code == 303

    def test_cancel_paid_order(self, test_user, test_product):
        """FAIL: Cannot cancel paid order"""
        db = TestingSessionLocal()
        order = Order(
            c_id=test_user.id,
            p_id=test_product.p_id,
            total_price=100.0,
            payment_status="PAID",
            is_delivered=False,
            quantity=1
        )
        db.add(order)
        db.commit()
        db.refresh(order)
        order_id = order.o_id
        db.close()
        
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.post(f"/orders/cancel/{order_id}", follow_redirects=False)
            assert response.status_code == 303

    def test_cancel_nonexistent_order(self, test_user):
        """FAIL: Cannot cancel non-existent order"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.post("/orders/cancel/9999", follow_redirects=False)
            assert response.status_code == 303


# ==================== Delivery Update Tests ====================

class TestDeliveryUpdate:
    """Test cases for delivery status updates"""
    
    def test_update_delivery_success(self, test_user, test_product):
        """SUCCESS: Delivery status updated successfully"""
        db = TestingSessionLocal()
        order = Order(
            c_id=test_user.id,
            p_id=test_product.p_id,
            total_price=100.0,
            payment_status="COD",
            is_delivered=False,
            quantity=1
        )
        db.add(order)
        db.commit()
        db.close()
        
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.put(f"/updatedeliver/{test_product.p_id}", follow_redirects=False)
            assert response.status_code == 303

    def test_update_delivery_already_delivered(self, test_user, test_product):
        """FAIL: Cannot update already delivered order"""
        db = TestingSessionLocal()
        order = Order(
            c_id=test_user.id,
            p_id=test_product.p_id,
            total_price=100.0,
            payment_status="COD",
            is_delivered=True,
            quantity=1
        )
        db.add(order)
        db.commit()
        db.close()
        
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.put(f"/updatedeliver/{test_product.p_id}")
            assert response.status_code == 400

    def test_update_delivery_unpaid_order(self, test_user, test_product):
        """FAIL: Cannot update delivery for unpaid order"""
        db = TestingSessionLocal()
        order = Order(
            c_id=test_user.id,
            p_id=test_product.p_id,
            total_price=100.0,
            payment_status="pending",
            is_delivered=False,
            quantity=1
        )
        db.add(order)
        db.commit()
        db.close()
        
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.put(f"/updatedeliver/{test_product.p_id}")
            assert response.status_code == 404


# ==================== Discount Update Tests ====================

class TestDiscountUpdate:
    """Test cases for discount updates"""
    
    def test_update_discount_page_loads(self, test_user):
        """SUCCESS: Update discount page loads"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.get("/updatediscount")
            assert response.status_code == 200

    def test_update_discount_success(self, test_user, test_product):
        """SUCCESS: Discount updated successfully"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.post("/updatediscount", data={
                "product_id": test_product.p_id,
                "discount": 30
            }, follow_redirects=False)
            assert response.status_code == 303

    def test_update_discount_invalid_product(self, test_user):
        """FAIL: Invalid product ID should show error"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.post("/updatediscount", data={
                "product_id": 9999,
                "discount": 30
            })
            assert response.status_code == 200
            assert b"not found" in response.content.lower()

    def test_update_discount_invalid_range(self, test_user, test_product):
        """FAIL: Invalid discount range should be rejected"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.post("/updatediscount", data={
                "product_id": test_product.p_id,
                "discount": 85
            })
            assert response.status_code == 200
            assert b"invalid" in response.content.lower() or b"range" in response.content.lower()

    def test_update_discount_boundary_low(self, test_user, test_product):
        """EDGE: Discount at 10 should succeed"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.post("/updatediscount", data={
                "product_id": test_product.p_id,
                "discount": 10
            }, follow_redirects=False)
            assert response.status_code == 303

    def test_update_discount_boundary_high(self, test_user, test_product):
        """EDGE: Discount at 79 should succeed"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.post("/updatediscount", data={
                "product_id": test_product.p_id,
                "discount": 79
            }, follow_redirects=False)
            assert response.status_code == 303


# ==================== Logout Tests ====================

class TestLogout:
    """Test cases for logout functionality"""
    
    def test_logout_success(self, test_user):
        """SUCCESS: User logged out successfully"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.get("/logout", follow_redirects=False)
            assert response.status_code == 303
            assert response.headers["location"] == "/"


# ==================== Category and Manager Tests ====================

class TestProductManager:
    """Test cases for product manager functionality"""
    
    def test_product_manager_page(self, test_user):
        """SUCCESS: Product manager page loads"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.get(f"/products/get-orders/{test_user.id}/productmanager")
            assert response.status_code == 200

    def test_product_manager_unauthorized(self, test_user):
        """FAIL: Cannot access other user's product manager"""
        db = TestingSessionLocal()
        other_user = User(email="other2@example.com", password=hash_password("password123"))
        db.add(other_user)
        db.commit()
        db.refresh(other_user)
        db.close()
        
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.get(f"/products/get-orders/{other_user.id}/productmanager", follow_redirects=False)
            assert response.status_code == 303


class TestCategory:
    """Test cases for category functionality"""
    
    def test_category_page(self, test_user):
        """SUCCESS: Category page loads"""
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.get(f"/products/get-orders/{test_user.id}/category")
            assert response.status_code == 200

    def test_category_unauthorized(self, test_user):
        """FAIL: Cannot access other user's categories"""
        db = TestingSessionLocal()
        other_user = User(email="other3@example.com", password=hash_password("password123"))
        db.add(other_user)
        db.commit()
        db.refresh(other_user)
        db.close()
        
        with client as c:
            c.post("/login", data={"email": "test@example.com", "password": "password123"})
            response = c.get(f"/products/get-orders/{other_user.id}/category", follow_redirects=False)
            assert response.status_code == 303


# ==================== Utility Function Tests ====================

class TestUtilityFunctions:
    """Test cases for utility functions"""
    
    def test_hash_password(self):
        """SUCCESS: Password hashing works"""
        password = "testpassword"
        hashed = hash_password(password)
        assert hashed != password
        assert len(hashed) > 0

    def test_verify_password_correct(self):
        """SUCCESS: Correct password verification"""
        password = "testpassword"
        hashed = hash_password(password)
        assert verify_password(password, hashed) == True

    def test_verify_password_incorrect(self):
        """FAIL: Incorrect password verification"""
        password = "testpassword"
        hashed = hash_password(password)
        assert verify_password("wrongpassword", hashed) == False

    def test_hash_password_too_long(self):
        """EDGE: Very long password should raise exception"""
        long_password = "a" * 100
        with pytest.raises(Exception):
            hash_password(long_password)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--html=test_report.html", "--self-contained-html"])