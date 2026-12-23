from django.contrib import admin
from .models import Category, Book, CartItem, Order, OrderItem, Review, Wishlist

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_active', 'created_at')
    search_fields = ('name',)

@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ('title', 'author', 'category', 'price', 'quantity', 'is_available')
    list_filter = ('category', 'is_available', 'language')
    search_fields = ('title', 'author', 'ISBN')

@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ('user', 'book', 'quantity', 'added_at')
    search_fields = ('user__username', 'book__title')

class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0

@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_id', 'user', 'total_amount', 'payment_method', 'payment_status', 'order_status', 'refund_status', 'created_at')
    list_filter = ('order_status', 'payment_method', 'payment_status', 'refund_status', 'created_at')
    search_fields = ('order_id', 'user__username', 'full_name', 'phone_number')
    readonly_fields = ('order_id', 'razorpay_order_id', 'razorpay_payment_id', 'razorpay_refund_id')
    inlines = [OrderItemInline]
    actions = ['mark_refund_processed']

    @admin.action(description='Mark selected cancelled orders refund as PROCESSED')
    def mark_refund_processed(self, request, queryset):
        updated = queryset.filter(payment_method='ONLINE', order_status='CANCELLED').update(refund_status='PROCESSED', payment_status='REFUNDED')
        self.message_user(request, f"{updated} orders marked as Refund Processed.")


    # NEW: Review Admin
@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('book', 'user', 'rating', 'created_at')
    list_filter = ('rating', 'created_at')
    search_fields = ('book__title', 'user__username', 'comment')


@admin.register(Wishlist)
class WishlistAdmin(admin.ModelAdmin):
    list_display = ('user', 'book', 'added_at')
    search_fields = ('user__username', 'book__title')