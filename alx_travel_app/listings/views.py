from rest_framework import viewsets, permissions
from django.http import JsonResponse
from .models import Listing, Booking
from .serializers import ListingSerializer, BookingSerializer

def index(request):
    return JsonResponse({"message": "Welcome to alx_travel_app API"})

class ListingViewSet(viewsets.ModelViewSet):
    queryset = Listing.objects.all().order_by('-created_at')
    serializer_class = ListingSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

class BookingViewSet(viewsets.ModelViewSet):
    queryset = Booking.objects.all().order_by('-created_at')
    serializer_class = BookingSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]