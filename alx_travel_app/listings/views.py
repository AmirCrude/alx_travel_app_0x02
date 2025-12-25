from rest_framework import viewsets, permissions
from django.http import JsonResponse
from .models import Listing, Booking
from .serializers import ListingSerializer, BookingSerializer
import requests
import time
from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from .models import Payment, Booking
from .serializers import PaymentSerializer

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


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def initiate_payment(request, booking_id):
    """
    Initiate payment for a booking
    """
    try:
        # Get the booking
        booking = Booking.objects.get(id=booking_id, guest=request.user)
        
        # Check if booking already has a payment
        if hasattr(booking, 'payment') and booking.payment:
            return Response(
                {'error': 'Payment already initiated for this booking'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Generate unique transaction reference
        tx_ref = f"alx-travel-{booking.id}-{int(time.time())}"
        
        # Prepare data for Chapa API
        chapa_url = "https://api.chapa.co/v1/transaction/initialize"
        headers = {
            "Authorization": f"Bearer {settings.CHAPA_SECRET_KEY}",
            "Content-Type": "application/json",
        }
        
        # Get user details
        user = request.user
        data = {
            "amount": str(booking.total_price),
            "currency": "ETB",
            "email": user.email,
            "first_name": user.first_name or "Customer",
            "last_name": user.last_name or "User",
            "tx_ref": tx_ref,
            "callback_url": f"{request.build_absolute_uri('/')}api/payments/verify/",
            "return_url": f"{request.build_absolute_uri('/')}api/bookings/{booking.id}/payment-success/",
            "customization": {
                "title": "ALX Travel App",
                "description": f"Payment for booking #{booking.id}"
            }
        }
        
        # Make request to Chapa
        response = requests.post(chapa_url, json=data, headers=headers)
        
        if response.status_code == 200:
            response_data = response.json()
            
            # Create payment record
            payment = Payment.objects.create(
                booking=booking,
                tx_ref=tx_ref,
                amount=booking.total_price,
                chapa_transaction_id=response_data.get('data', {}).get('id'),
                status='pending',
                customer_email=user.email,
                customer_first_name=user.first_name or "Customer",
                customer_last_name=user.last_name or "User"
            )
            
            # Update booking payment status
            booking.is_paid = False  # Will be updated after verification
            booking.save()
            
            # Return checkout URL to frontend
            return Response({
                'success': True,
                'message': 'Payment initiated successfully',
                'checkout_url': response_data['data']['checkout_url'],
                'payment_id': payment.id,
                'tx_ref': tx_ref
            })
            
        else:
            # Log error for debugging
            print(f"Chapa API Error: {response.status_code} - {response.text}")
            return Response({
                'error': 'Failed to initiate payment with Chapa',
                'details': response.text if settings.DEBUG else 'Payment service unavailable'
            }, status=status.HTTP_400_BAD_REQUEST)
            
    except Booking.DoesNotExist:
        return Response(
            {'error': 'Booking not found or you do not have permission'},
            status=status.HTTP_404_NOT_FOUND
        )
    except Exception as e:
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@api_view(['GET', 'POST'])
def verify_payment(request):
    """
    Verify payment status (callback from Chapa)
    """
    # Get transaction reference from query params or request data
    tx_ref = request.GET.get('trx_ref') or request.data.get('trx_ref')
    
    if not tx_ref:
        return Response(
            {'error': 'Missing transaction reference'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        # Verify with Chapa API
        verify_url = f"https://api.chapa.co/v1/transaction/verify/{tx_ref}"
        headers = {
            "Authorization": f"Bearer {settings.CHAPA_SECRET_KEY}"
        }
        
        verify_response = requests.get(verify_url, headers=headers)
        
        if verify_response.status_code == 200:
            verify_data = verify_response.json()
            
            # Find and update the payment
            payment = Payment.objects.get(tx_ref=tx_ref)
            
            if verify_data['status'] == 'success':
                payment.status = 'success'
                payment.chapa_transaction_id = verify_data.get('data', {}).get('id')
                payment.payment_method = verify_data.get('data', {}).get('payment_method', 'unknown')
                
                # Update booking payment status
                if payment.booking:
                    payment.booking.is_paid = True
                    payment.booking.save()
                
                # TODO: Trigger email notification (Celery task)
                # send_booking_confirmation_email.delay(payment.booking.id)
                
            else:
                payment.status = 'failed'
            
            payment.save()
            
            # Return verification result
            return Response({
                'success': True,
                'status': payment.status,
                'message': f'Payment verification complete. Status: {payment.status}',
                'payment': PaymentSerializer(payment).data
            })
            
        else:
            return Response({
                'error': 'Failed to verify payment with Chapa',
                'details': verify_response.text if settings.DEBUG else 'Verification failed'
            }, status=status.HTTP_400_BAD_REQUEST)
            
    except Payment.DoesNotExist:
        return Response(
            {'error': 'Payment record not found'},
            status=status.HTTP_404_NOT_FOUND
        )
    except Exception as e:
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_payment_status(request, booking_id):
    """
    Get payment status for a booking
    """
    try:
        booking = Booking.objects.get(id=booking_id, guest=request.user)
        
        if hasattr(booking, 'payment'):
            payment = booking.payment
            return Response(PaymentSerializer(payment).data)
        else:
            return Response({
                'status': 'no_payment',
                'message': 'No payment initiated for this booking'
            })
            
    except Booking.DoesNotExist:
        return Response(
            {'error': 'Booking not found or you do not have permission'},
            status=status.HTTP_404_NOT_FOUND
        )
