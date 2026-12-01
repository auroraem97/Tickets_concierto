from django.db.models import Sum
from .models import Carrito, ItemCarrito

def carrito_contador(request):
    cantidad = 0
    if request.user.is_authenticated:
        carrito = Carrito.objects.filter(usuario=request.user).first()
        if carrito:
            total = ItemCarrito.objects.filter(carrito=carrito).aggregate(total=Sum('cantidad'))['total']
            cantidad = total or 0
    return {'carrito_cantidad': cantidad}