from django.db.models.aggregates import Avg
import razorpay
from django.conf import settings
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.views.decorators.csrf import csrf_exempt
from .models import Book, CartItem, Order, OrderItem, Review
from .models import Wishlist

# Initialize Razorpay Client
client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))

# 1. Login View
def login_view(request):
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f"Welcome back, {user.username}!")
            return redirect('dashboard')
        else:
            messages.error(request, "Invalid username or password.")
    else:
        form = AuthenticationForm()
    return render(request, 'login.html', {'form': form})

# 2. Register View
def register_view(request):
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Account created successfully!")
            return redirect('dashboard')
        else:
            messages.error(request, "Registration failed. Please check the form.")
    else:
        form = UserCreationForm()
    return render(request, 'register.html', {'form': form})

# 3. Logout View
def logout_view(request):
    logout(request)
    messages.info(request, "You have logged out successfully.")
    return redirect('login')

# 4. Dashboard View
@login_required(login_url='login')
def dashboard_view(request):
    books = Book.objects.filter(is_available=True)
    return render(request, 'dashboard.html', {'books': books})

# 5. Cart View
@login_required(login_url='login')
def cart_view(request):
    cart_items = CartItem.objects.filter(user=request.user)
    total_amount = sum(item.subtotal() for item in cart_items)
    return render(request, 'cart.html', {
        'cart_items': cart_items,
        'total_amount': total_amount
    })

# 6. Add to Cart
@login_required(login_url='login')
def add_to_cart(request, book_id):
    book = get_object_or_404(Book, id=book_id)
    cart_item, created = CartItem.objects.get_or_create(user=request.user, book=book)
    if not created:
        cart_item.quantity += 1
        cart_item.save()
    messages.success(request, f"'{book.title}' added to cart.")
    return redirect('cart_view')

# 7. Update Cart Quantity
@login_required(login_url='login')
def update_cart_quantity(request, item_id, action):
    cart_item = get_object_or_404(CartItem, id=item_id, user=request.user)
    if action == 'increase':
        cart_item.quantity += 1
        cart_item.save()
    elif action == 'decrease':
        if cart_item.quantity > 1:
            cart_item.quantity -= 1
            cart_item.save()
        else:
            cart_item.delete()
    return redirect('cart_view')

# 8. Remove from Cart
@login_required(login_url='login')
def remove_from_cart(request, item_id):
    cart_item = get_object_or_404(CartItem, id=item_id, user=request.user)
    cart_item.delete()
    messages.success(request, "Item removed from cart.")
    return redirect('cart_view')

# 9. Checkout View (COD & Razorpay)
@login_required(login_url='login')
def checkout_view(request):
    cart_items = CartItem.objects.filter(user=request.user)
    if not cart_items.exists():
        messages.warning(request, "Your cart is empty!")
        return redirect('dashboard')

    total_amount = sum(item.subtotal() for item in cart_items)

    if request.method == 'POST':
        full_name = request.POST.get('full_name')
        phone_number = request.POST.get('phone_number')
        address = request.POST.get('address')
        city = request.POST.get('city')
        pincode = request.POST.get('pincode')
        payment_method = request.POST.get('payment_method')

        if payment_method == 'COD':
            order = Order.objects.create(
                user=request.user,
                full_name=full_name,
                phone_number=phone_number,
                address=address,
                city=city,
                pincode=pincode,
                total_amount=total_amount,
                payment_method='COD',
                payment_status='PENDING',
                order_status='PLACED'
            )
            for item in cart_items:
                OrderItem.objects.create(
                    order=order,
                    book=item.book,
                    price=item.book.price,
                    quantity=item.quantity
                )
            cart_items.delete()
            messages.success(request, f"Order placed successfully! Order ID: {order.order_id}")
            return redirect('order_success', order_id=order.order_id)

        elif payment_method == 'ONLINE':
            razorpay_order = client.order.create({
                "amount": int(total_amount * 100),
                "currency": "INR",
                "payment_capture": "1"
            })
            
            order = Order.objects.create(
                user=request.user,
                full_name=full_name,
                phone_number=phone_number,
                address=address,
                city=city,
                pincode=pincode,
                total_amount=total_amount,
                payment_method='ONLINE',
                payment_status='PENDING',
                order_status='PLACED',
                razorpay_order_id=razorpay_order['id']
            )
            for item in cart_items:
                OrderItem.objects.create(
                    order=order,
                    book=item.book,
                    price=item.book.price,
                    quantity=item.quantity
                )

            context = {
                'order': order,
                'razorpay_order_id': razorpay_order['id'],
                'razorpay_key_id': settings.RAZORPAY_KEY_ID,
                'amount_in_paise': int(total_amount * 100),
            }
            return render(request, 'payment.html', context)

    return render(request, 'checkout.html', {
        'cart_items': cart_items,
        'total_amount': total_amount
    })

# 10. Razorpay Verification View
@csrf_exempt
def payment_verify(request):
    if request.method == "POST":
        razorpay_order_id = request.POST.get('razorpay_order_id')
        razorpay_payment_id = request.POST.get('razorpay_payment_id')
        razorpay_signature = request.POST.get('razorpay_signature')

        order = get_object_or_404(Order, razorpay_order_id=razorpay_order_id)

        params_dict = {
            'razorpay_order_id': razorpay_order_id,
            'razorpay_payment_id': razorpay_payment_id,
            'razorpay_signature': razorpay_signature
        }

        try:
            client.utility.verify_payment_signature(params_dict)
            order.payment_status = 'PAID'
            order.razorpay_payment_id = razorpay_payment_id
            order.save()

            CartItem.objects.filter(user=order.user).delete()
            messages.success(request, "Payment successful! Your order has been placed.")
            return redirect('order_success', order_id=order.order_id)

        except razorpay.errors.SignatureVerificationError:
            order.payment_status = 'FAILED'
            order.save()
            messages.error(request, "Payment verification failed. Please try again.")
            return redirect('checkout')

# 11. Order Success View (Fixed for Payment Redirects)
@login_required(login_url='login')
def order_success_view(request, order_id):
    # Direct fetch by order_id without strict user filter to prevent redirect 404
    order = get_object_or_404(Order, order_id=order_id)
    return render(request, 'order_success.html', {'order': order})

# 12. Order History View
@login_required(login_url='login')
def my_orders_view(request):
    orders = Order.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'my_orders.html', {'orders': orders})

# 13. Cancel Order View
@login_required(login_url='login')
def cancel_order_view(request, order_id):
    order = get_object_or_404(Order, order_id=order_id, user=request.user)

    if not order.is_cancellable:
        messages.error(request, "This order cannot be cancelled as it is already processed or delivered.")
        return redirect('my_orders')

    if request.method == 'POST':
        reason = request.POST.get('reason', 'User requested cancellation')
        order.cancellation_reason = reason
        order.order_status = 'CANCELLED'

        if order.payment_method == 'COD':
            order.save()
            messages.success(request, f"Order {order.order_id} cancelled successfully.")

        elif order.payment_method == 'ONLINE':
            if order.payment_status == 'PAID' and order.razorpay_payment_id:
                try:
                    refund = client.payment.refund(order.razorpay_payment_id, {
                        "amount": int(order.total_amount * 100),
                        "speed": "normal"
                    })
                    order.razorpay_refund_id = refund.get('id')
                    order.refund_status = 'PROCESSED'
                    order.payment_status = 'REFUNDED'
                    messages.success(request, f"Order cancelled and refund processed (Refund ID: {refund.get('id')}).")
                except Exception:
                    order.refund_status = 'PENDING'
                    messages.warning(request, "Order cancelled. Refund status set to Pending.")
            else:
                order.refund_status = 'NA'
                messages.info(request, "Order cancelled. No payment was captured.")

            order.save()

        return redirect('my_orders')

    return render(request, 'cancel_order_confirm.html', {'order': order})


# 14. Book Detail View (Reviews & Average Rating ke sath)
@login_required(login_url='login')
def book_detail_view(request, book_id):
    book = get_object_or_404(Book, id=book_id)
    reviews = book.reviews.all().order_by('-created_at')
    
    # Check if user has purchased this book
    has_purchased = OrderItem.objects.filter(
        order__user=request.user, 
        book=book, 
        order__payment_status='PAID'
    ).exists()
    
    user_review = reviews.filter(user=request.user).first()
    avg_rating = reviews.aggregate(Avg('rating'))['rating__avg'] or 0

    context = {
        'book': book,
        'reviews': reviews,
        'has_purchased': has_purchased,
        'user_review': user_review,
        'avg_rating': round(avg_rating, 1),
    }
    return render(request, 'book_detail.html', context)

# 15. Add / Update Review
@login_required(login_url='login')
def add_review(request, book_id):
    book = get_object_or_404(Book, id=book_id)
    
    has_purchased = OrderItem.objects.filter(
        order__user=request.user, 
        book=book, 
        order__payment_status='PAID'
    ).exists()
    
    if not has_purchased:
        messages.error(request, "You can only review books you have purchased and paid for.")
        return redirect('book_detail', book_id=book.id)
        
    if request.method == 'POST':
        rating = request.POST.get('rating')
        comment = request.POST.get('comment')
        if rating and comment:
            Review.objects.update_or_create(
                book=book,
                user=request.user,
                defaults={'rating': int(rating), 'comment': comment}
            )
            messages.success(request, "Your review has been submitted successfully.")
    return redirect('book_detail', book_id=book.id)

# 16. Edit Review View
@login_required(login_url='login')
def edit_review(request, review_id):
    review = get_object_or_404(Review, id=review_id, user=request.user)
    if request.method == 'POST':
        rating = request.POST.get('rating')
        comment = request.POST.get('comment')
        if rating and comment:
            review.rating = int(rating)
            review.comment = comment
            review.save()
            messages.success(request, "Review updated successfully.")
            return redirect('book_detail', book_id=review.book.id)
    return render(request, 'edit_review.html', {'review': review})

# 17. Delete Review View
@login_required(login_url='login')
def delete_review(request, review_id):
    review = get_object_or_404(Review, id=review_id, user=request.user)
    book_id = review.book.id
    review.delete()
    messages.success(request, "Review deleted successfully.")
    return redirect('book_detail', book_id=book_id)

# 18. Wishlist View
@login_required(login_url='login')
def wishlist_view(request):
    wishlist_items = Wishlist.objects.filter(user=request.user)
    return render(request, 'wishlist.html', {'wishlist_items': wishlist_items})

# 19. Add / Toggle Wishlist Item
@login_required(login_url='login')
def toggle_wishlist(request, book_id):
    book = get_object_or_404(Book, id=book_id)
    wishlist_item, created = Wishlist.objects.get_or_create(user=request.user, book=book)
    
    if not created:
        wishlist_item.delete()
        messages.info(request, f"'{book.title}' removed from your Wishlist.")
    else:
        messages.success(request, f"'{book.title}' added to your Wishlist ❤️")
        
    return redirect(request.META.get('HTTP_REFERER', 'dashboard'))

# 20. Remove from Wishlist
@login_required(login_url='login')
def remove_from_wishlist(request, wishlist_id):
    wishlist_item = get_object_or_404(Wishlist, id=wishlist_id, user=request.user)
    book_title = wishlist_item.book.title
    wishlist_item.delete()
    messages.success(request, f"'{book_title}' removed from your Wishlist.")
    return redirect('wishlist_view')

# 21. Move Wishlist Item to Cart
@login_required(login_url='login')
def move_to_cart(request, wishlist_id):
    wishlist_item = get_object_or_404(Wishlist, id=wishlist_id, user=request.user)
    book = wishlist_item.book
    
    # Cart mein add karein ya quantity update karein
    cart_item, created = CartItem.objects.get_or_create(user=request.user, book=book)
    if not created:
        cart_item.quantity += 1
        cart_item.save()
        
    # Wishlist se delete karein
    wishlist_item.delete()
    
    messages.success(request, f"'{book.title}' moved to your Cart 🛒")
    return redirect('cart_view')