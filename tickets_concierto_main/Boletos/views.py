from django.shortcuts import render, redirect, get_object_or_404
from django.core.paginator import Paginator
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q, Count
from django.db.models.functions import ExtractMonth
from .models import Concierto, Categoria, TipoBoleto, Compra, Carrito, ItemCarrito
from .forms import ConciertoForm, CategoriaForm, TipoBoletoForm
import uuid
from django.utils import timezone
from django.db import transaction
from django.db.models import Q, Count, Sum

# Verificador de rol Administrador (is_staff o superuser)
def es_admin(user):
    return user.is_authenticated and user.is_staff


def solo_admin(view_func):
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        if not request.user.is_staff:
            messages.error(request, "Acceso denegado: No tienes permisos de administrador.")
            return redirect('home')
        return view_func(request, *args, **kwargs)
    return wrapper


# --- AUTENTICACIÓN ---
def register_view(request):
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f"¡Bienvenido {user.username}! Tu cuenta ha sido creada.")
            return redirect('home')
    else:
        form = UserCreationForm()
    return render(request, 'Boletos/register.html', {'form': form})


def login_view(request):
    if request.method == 'POST':
        form = AuthenticationForm(data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            if user.is_staff:
                return redirect('dashboard')
            return redirect('home')
    else:
        form = AuthenticationForm()
    return render(request, 'Boletos/login.html', {'form': form})


def logout_view(request):
    logout(request)
    return redirect('login')


# --- CATÁLOGO PÚBLICO (USUARIOS Y ADMINS) ---
# --- CATÁLOGO PÚBLICO CON CARTELERA POR MES Y FECHA (USUARIOS Y ADMINS) ---
@login_required(login_url='login')
def home_view(request):
    conciertos = Concierto.objects.all().order_by('fecha')
    categorias = Categoria.objects.all()

    busqueda = request.GET.get('q', '').strip()
    categoria_id = request.GET.get('categoria', '')
    mes_seleccionado = request.GET.get('mes', '')
    fecha_especifica = request.GET.get('fecha', '')

    if busqueda:
        conciertos = conciertos.filter(
            Q(nombre__icontains=busqueda) |
            Q(artista__icontains=busqueda) |
            Q(ciudad__icontains=busqueda) |
            Q(lugar__icontains=busqueda)
        )
    if categoria_id:
        conciertos = conciertos.filter(categoria_id=categoria_id)
    if mes_seleccionado and mes_seleccionado.isdigit():
        conciertos = conciertos.filter(fecha__month=int(mes_seleccionado))
    if fecha_especifica:
        conciertos = conciertos.filter(fecha__date=fecha_especifica)

    conteo_por_mes = dict(
        Concierto.objects.annotate(mes=ExtractMonth('fecha'))
        .values('mes')
        .annotate(total=Count('id'))
        .values_list('mes', 'total')
    )

    nombres_meses = [
        (1, 'Ene'), (2, 'Feb'), (3, 'Mar'), (4, 'Abr'),
        (5, 'May'), (6, 'Jun'), (7, 'Jul'), (8, 'Ago'),
        (9, 'Sep'), (10, 'Oct'), (11, 'Nov'), (12, 'Dic')
    ]
    meses_info = [
        {'num': num, 'nombre': nombre, 'total': conteo_por_mes.get(num, 0)}
        for num, nombre in nombres_meses
    ]
    paginator = Paginator(conciertos, 6)
    page_obj= paginator.get_page(request.GET.get('page'))
    
    return render(request, 'Boletos/home.html', {
        'page_obj': page_obj,
        'categorias': categorias,
        'meses_info': meses_info,
        'mes_seleccionado': int(mes_seleccionado) if mes_seleccionado.isdigit() else None,
        'fecha_especifica': fecha_especifica,
        'busqueda': busqueda,
        'categoria_id': categoria_id,
    })


# --- DASHBOARD ADMINISTRATIVO (SOLO ADMINS) ---
Python

@solo_admin
def dashboard_view(request):
    ingresos_totales = Compra.objects.aggregate(total=Sum('total'))['total'] or 0
    boletos_vendidos = Compra.objects.aggregate(total=Sum('cantidad'))['total'] or 0
    stock_disponible = TipoBoleto.objects.aggregate(total=Sum('stock'))['total'] or 0
    boletos_bajo_stock = TipoBoleto.objects.select_related('concierto').filter(stock__lte=10).order_by('stock')[:5]
    ultimas_compras = Compra.objects.select_related('usuario', 'boleto', 'boleto__concierto').order_by('-fecha_compra')[:6]

    contexto = {
        'total_conciertos': Concierto.objects.count(),
        'total_categorias': Categoria.objects.count(),
        'total_boletos': TipoBoleto.objects.count(),
        'total_compras': Compra.objects.count(),
        'ingresos_totales': ingresos_totales,
        'boletos_vendidos': boletos_vendidos,
        'stock_disponible': stock_disponible,
        'boletos_bajo_stock': boletos_bajo_stock,
        'ultimas_compras': ultimas_compras,
        'ultimos_conciertos': Concierto.objects.all().order_by('-id')[:5],
    }
    return render(request, 'Boletos/dashboard.html', contexto)

# --- CRUD DE CONCIERTOS (WENDY) ---
@solo_admin
def conciertos_list(request):
    conciertos = Concierto.objects.all().order_by('-fecha')
    return render(request, 'Boletos/conciertos_list.html', {'conciertos': conciertos})


@solo_admin
def concierto_create(request):
    if request.method == 'POST':
        form = ConciertoForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "¡Concierto registrado exitosamente!")
            return redirect('conciertos_list')
    else:
        form = ConciertoForm()
    return render(request, 'Boletos/concierto_form.html', {'form': form, 'titulo': 'Registrar Nuevo Concierto'})


@solo_admin
def concierto_edit(request, pk):
    concierto = get_object_or_404(Concierto, pk=pk)
    if request.method == 'POST':
        form = ConciertoForm(request.POST, request.FILES, instance=concierto)
        if form.is_valid():
            form.save()
            messages.success(request, f"El concierto '{concierto.nombre}' fue actualizado.")
            return redirect('conciertos_list')
    else:
        form = ConciertoForm(instance=concierto)
    return render(request, 'Boletos/concierto_form.html', {'form': form, 'titulo': f'Editar Concierto: {concierto.nombre}'})


@solo_admin
def concierto_delete(request, pk):
    concierto = get_object_or_404(Concierto, pk=pk)
    if request.method == 'POST':
        nombre = concierto.nombre
        concierto.delete()
        messages.warning(request, f"Concierto '{nombre}' eliminado correctamente.")
        return redirect('conciertos_list')
    return render(request, 'Boletos/concierto_confirm_delete.html', {'concierto': concierto})



# --- CRUD DE CATEGORÍAS ---
@solo_admin
def categorias_list(request):
    categorias = Categoria.objects.all().order_by('nombre')
    return render(request, 'Boletos/categorias_list.html', {'categorias': categorias})


@solo_admin
def categoria_create(request):
    if request.method == 'POST':
        form = CategoriaForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "¡Categoría creada exitosamente!")
            return redirect('categorias_list')
    else:
        form = CategoriaForm()
    return render(request, 'Boletos/categoria_form.html', {'form': form, 'titulo': 'Nueva Categoría Musical'})


@solo_admin
def categoria_edit(request, pk):
    categoria = get_object_or_404(Categoria, pk=pk)
    if request.method == 'POST':
        form = CategoriaForm(request.POST, instance=categoria)
        if form.is_valid():
            form.save()
            messages.success(request, f"Categoría '{categoria.nombre}' actualizada.")
            return redirect('categorias_list')
    else:
        form = CategoriaForm(instance=categoria)
    return render(request, 'Boletos/categoria_form.html', {'form': form, 'titulo': f'Editar Categoría: {categoria.nombre}'})


@solo_admin
def categoria_delete(request, pk):
    categoria = get_object_or_404(Categoria, pk=pk)
    if request.method == 'POST':
        nombre = categoria.nombre
        categoria.delete()
        messages.warning(request, f"Categoría '{nombre}' eliminada.")
        return redirect('categorias_list')
    return render(request, 'Boletos/categoria_confirm_delete.html', {'categoria': categoria})


# --- CRUD DE TIPOS DE BOLETOS (MAIA) ---
@solo_admin
def boletos_list(request):
    boletos = TipoBoleto.objects.select_related('concierto').all().order_by('concierto__nombre', 'precio')
    return render(request, 'Boletos/boletos_list.html', {'boletos': boletos})


@solo_admin
def boleto_create(request):
    if request.method == 'POST':
        form = TipoBoletoForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "¡Tipo de boleto registrado exitosamente!")
            return redirect('boletos_list')
    else:
        form = TipoBoletoForm()
    return render(request, 'Boletos/boleto_form.html', {'form': form, 'titulo': 'Nuevo Tipo de Boleto'})


@solo_admin
def boleto_edit(request, pk):
    boleto = get_object_or_404(TipoBoleto, pk=pk)
    if request.method == 'POST':
        form = TipoBoletoForm(request.POST, instance=boleto)
        if form.is_valid():
            form.save()
            messages.success(request, f"Boleto '{boleto.nombre}' actualizado correctamente.")
            return redirect('boletos_list')
    else:
        form = TipoBoletoForm(instance=boleto)
    return render(request, 'Boletos/boleto_form.html', {'form': form, 'titulo': f'Editar Boleto: {boleto.nombre}'})


@solo_admin
def boleto_delete(request, pk):
    boleto = get_object_or_404(TipoBoleto, pk=pk)
    if request.method == 'POST':
        nombre = boleto.nombre
        boleto.delete()
        messages.warning(request, f"Tipo de boleto '{nombre}' eliminado.")
        return redirect('boletos_list')
    return render(request, 'Boletos/boleto_confirm_delete.html', {'boleto': boleto})

def detalle_concierto(request, concierto_id):
    concierto = get_object_or_404(Concierto, id=concierto_id)
    boletos = TipoBoleto.objects.filter(concierto=concierto)
    return render(request, 'Boletos/detalle_concierto.html', {
        'concierto': concierto,
        'boletos': boletos
    })


# --- CARRITO DE COMPRAS (SPRINT 4) ---
@login_required(login_url='login')
def ver_carrito(request):
    carrito, _ = Carrito.objects.get_or_create(usuario=request.user)
    items = carrito.items.select_related('boleto', 'boleto__concierto')
    total = sum(item.boleto.precio * item.cantidad for item in items)
    return render(request, 'Boletos/carrito.html', {
        'carrito': carrito,
        'items': items,
        'total': total
    })


@login_required(login_url='login')
def agregar_al_carrito(request, boleto_id):
    if request.method == 'POST':
        boleto = get_object_or_404(TipoBoleto, pk=boleto_id)
        if boleto.stock <= 0:
            messages.error(request, f"Los boletos '{boleto.nombre}' están agotados.")
            return redirect('home')

        carrito, _ = Carrito.objects.get_or_create(usuario=request.user)
        item, creado = ItemCarrito.objects.get_or_create(
            carrito=carrito,
            boleto=boleto,
            defaults={'cantidad': 1}
        )

        if not creado:
            if item.cantidad + 1 > boleto.stock:
                messages.warning(request, f"Solo hay {boleto.stock} boletos disponibles en '{boleto.nombre}'.")
                return redirect('ver_carrito')
            item.cantidad += 1
            item.save()

        messages.success(request, f"¡Boleto '{boleto.nombre}' ({boleto.concierto.nombre}) agregado al carrito!")
    return redirect('ver_carrito')


@login_required(login_url='login')
def actualizar_cantidad_carrito(request, item_id):
    if request.method == 'POST':
        item = get_object_or_404(ItemCarrito, pk=item_id, carrito__usuario=request.user)
        accion = request.POST.get('accion')

        if accion == 'sumar':
            if item.cantidad + 1 <= item.boleto.stock:
                item.cantidad += 1
                item.save()
                messages.success(request, "Cantidad actualizada.")
            else:
                messages.warning(request, f"Stock máximo alcanzado ({item.boleto.stock} disponibles).")
        elif accion == 'restar':
            if item.cantidad - 1 > 0:
                item.cantidad -= 1
                item.save()
                messages.success(request, "Cantidad actualizada.")
            else:
                item.delete()
                messages.info(request, "Boleto eliminado del carrito.")
    return redirect('ver_carrito')


@login_required
def eliminar_del_carrito(request, pk):
    if request.method == 'POST':
        item = get_object_or_404(ItemCarrito, pk=pk, carrito__usuario=request.user)
        item.delete()
        messages.warning(request, "Boleto eliminado de tu carrito.")
    return redirect('ver_carrito')


@login_required
def quitar_del_carrito(request, pk):
    item = get_object_or_404(ItemCarrito, pk=pk, carrito__usuario=request.user)
    item.delete()
@login_required(login_url='login')
def eliminar_del_carrito(request, item_id):
    if request.method == 'POST':
        item = get_object_or_404(ItemCarrito, pk=item_id, carrito__usuario=request.user)
        item.delete()
        messages.success(request, "Boleto eliminado de tu carrito.")
    return redirect('ver_carrito')

# --- CARRITO DE COMPRAS Y VALIDACIONES ESTRICTAS DE STOCK (SPRINT 5 - ANA AURORA) ---
@login_required(login_url='login')
def ver_carrito(request):
    carrito, _ = Carrito.objects.get_or_create(usuario=request.user)
    items = carrito.items.select_related('boleto', 'boleto__concierto')

    # Validación automática en tiempo real si el stock bajó o el evento ya pasó
    for item in list(items):
        if item.boleto.concierto.fecha < timezone.now():
            nombre_concierto = item.boleto.concierto.nombre
            item.delete()
            messages.warning(request, f"El concierto '{nombre_concierto}' ya finalizó y se retiró de tu carrito.")
        elif item.boleto.stock <= 0:
            nombre_boleto = item.boleto.nombre
            item.delete()
            messages.error(request, f"Los boletos '{nombre_boleto}' se agotaron y fueron retirados.")
        elif item.cantidad > item.boleto.stock:
            item.cantidad = item.boleto.stock
            item.save()
            messages.warning(
                request,
                f"La cantidad de '{item.boleto.nombre}' se ajustó al stock máximo disponible ({item.boleto.stock})."
            )

    items = carrito.items.select_related('boleto', 'boleto__concierto')
    total = sum(item.subtotal for item in items)
    return render(request, 'Boletos/carrito.html', {
        'carrito': carrito,
        'items': items,
        'total': total
    })


@login_required(login_url='login')
def agregar_al_carrito(request, boleto_id):
    if request.method == 'POST':
        boleto = get_object_or_404(TipoBoleto, pk=boleto_id)

        # 1. Validar que el concierto no haya pasado
        if boleto.concierto.fecha < timezone.now():
            messages.error(request, "No puedes comprar boletos para un concierto que ya pasó.")
            return redirect('detalle_concierto', concierto_id=boleto.concierto.id)

        # 2. Validar cantidad enviada en formulario (por defecto 1)
        try:
            cantidad_solicitada = int(request.POST.get('cantidad', 1))
        except ValueError:
            cantidad_solicitada = 1

        if cantidad_solicitada <= 0:
            messages.error(request, "La cantidad debe ser mayor a cero.")
            return redirect('detalle_concierto', concierto_id=boleto.concierto.id)

        # 3. Validar stock disponible
        if boleto.stock <= 0:
            messages.error(request, f"Los boletos '{boleto.nombre}' están agotados.")
            return redirect('detalle_concierto', concierto_id=boleto.concierto.id)

        carrito, _ = Carrito.objects.get_or_create(usuario=request.user)
        item, creado = ItemCarrito.objects.get_or_create(
            carrito=carrito,
            boleto=boleto,
            defaults={'cantidad': min(cantidad_solicitada, boleto.stock)}
        )

        if not creado:
            nueva_cantidad = item.cantidad + cantidad_solicitada
            if nueva_cantidad > boleto.stock:
                messages.warning(
                    request,
                    f"Stock insuficiente: solo hay {boleto.stock} boletos disponibles de '{boleto.nombre}'."
                )
                return redirect('ver_carrito')
            item.cantidad = nueva_cantidad
            item.save()
        elif cantidad_solicitada > boleto.stock:
            messages.warning(
                request,
                f"Solo se agregaron {boleto.stock} boletos por límite de disponibilidad."
            )

        messages.success(request, f"¡Boleto '{boleto.nombre}' ({boleto.concierto.nombre}) agregado al carrito!")
    return redirect('ver_carrito')


@login_required(login_url='login')
def actualizar_cantidad_carrito(request, pk):
    if request.method == 'POST':
        item = get_object_or_404(ItemCarrito, pk=pk, carrito__usuario=request.user)
        accion = request.POST.get('accion')

        if accion == 'sumar':
            if item.cantidad + 1 <= item.boleto.stock:
                item.cantidad += 1
                item.save()
                messages.success(request, "Cantidad actualizada.")
            else:
                messages.warning(request, f"Stock máximo alcanzado ({item.boleto.stock} disponibles).")
        elif accion == 'restar':
            if item.cantidad - 1 > 0:
                item.cantidad -= 1
                item.save()
                messages.success(request, "Cantidad actualizada.")
            else:
                item.delete()
                messages.info(request, "Boleto eliminado del carrito.")
    return redirect('ver_carrito')


@login_required(login_url='login')
def eliminar_del_carrito(request, pk):
    if request.method == 'POST':
        item = get_object_or_404(ItemCarrito, pk=pk, carrito__usuario=request.user)
        item.delete()
        messages.warning(request, "Boleto eliminado de tu carrito.")
    return redirect('ver_carrito')


@login_required(login_url='login')
def confirmar_compra(request):
    if request.method != 'POST':
        return redirect('ver_carrito')

    carrito = get_object_or_404(Carrito, usuario=request.user)
    items = list(carrito.items.select_related('boleto', 'boleto__concierto'))

    if not items:
        messages.error(request, "Tu carrito está vacío. Agrega boletos antes de confirmar.")
        return redirect('home')

    try:
        with transaction.atomic():
            for item in items:
                # Bloqueo a nivel de fila en BD para evitar sobreventa simultánea
                boleto = TipoBoleto.objects.select_for_update().get(pk=item.boleto.pk)

                if boleto.concierto.fecha < timezone.now():
                    raise ValueError(f"El evento '{boleto.concierto.nombre}' ya finalizó.")

                if item.cantidad <= 0:
                    raise ValueError("La cantidad de boletos debe ser válida.")

                if boleto.stock < item.cantidad:
                    raise ValueError(
                        f"Stock insuficiente para '{boleto.nombre}'. Disponibles: {boleto.stock}."
                    )

                # Descontar stock y registrar la compra con código único
                boleto.stock -= item.cantidad
                boleto.save()

                codigo_unico = f"TC-{uuid.uuid4().hex[:8].upper()}"
                Compra.objects.create(
                    usuario=request.user,
                    boleto=boleto,
                    cantidad=item.cantidad,
                    total=boleto.precio * item.cantidad,
                    codigo=codigo_unico
                )

            # Vaciar carrito al completarse con éxito
            carrito.items.all().delete()

        messages.success(request, "¡Compra confirmada con éxito! Tus boletos han sido generados.")
        return redirect('mis_compras')

    except ValueError as error_validacion:
        messages.error(request, f"No se pudo procesar la compra: {error_validacion}")
        return redirect('ver_carrito')


@login_required(login_url='login')
def mis_compras(request):
    compras = Compra.objects.filter(usuario=request.user).select_related(
        'boleto', 'boleto__concierto'
    ).order_by('-fecha_compra')
    return render(request, 'Boletos/mis_compras.html', {'compras': compras})