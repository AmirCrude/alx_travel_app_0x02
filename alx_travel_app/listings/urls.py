from django.urls import path, include
from rest_framework import routers
from . import views

router = routers.DefaultRouter()
router.register(r'listings', views.ListingViewSet)
router.register(r'bookings', views.BookingViewSet)

urlpatterns = [
    path('', views.index, name='listings-index'),
    path('', include(router.urls)),
    
    # Payment URLs
    path('bookings/<int:booking_id>/pay/', views.initiate_payment, name='initiate-payment'),
    path('payments/verify/', views.verify_payment, name='verify-payment'),
    path('bookings/<int:booking_id>/payment-status/', views.get_payment_status, name='payment-status'),
]