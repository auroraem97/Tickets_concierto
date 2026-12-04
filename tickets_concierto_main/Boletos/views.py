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
            Q(recinto__icontains=busqueda)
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
@solo_admin
def dashboard_view(request):
    contexto = {
        'total_conciertos': Concierto.objects.count(),
        'total_categorias': Categoria.objects.count(),
        'total_boletos': TipoBoleto.objects.count(),
        'total_compras': Compra.objects.count(),
        'ultimos_conciertos': Concierto.objects.all().order_by('-id')[:5],
    }
    return render(request, 'Boletos/dashboard.html', contexto)


# --- CRUD DE CONCIERTOS (WENDY) ---
# --- CRUD DE CONCIERTOS ---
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
# --- CRUD DE TIPOS DE BOLETOS ---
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

# --- CARRITO DE COMPRAS ---
@login_required
def ver_carrito(request):
    carrito, _ = Carrito.objects.get_or_create(usuario=request.user)
    items = ItemCarrito.objects.filter(carrito=carrito)
    total_general = sum(item.boleto.precio * item.cantidad for item in items)
    return render(request, 'Boletos/carrito.html', {
        'carrito': carrito,
        'items': items,
        'total_general': total_general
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


@login_required
def actualizar_cantidad_carrito(request, pk):
    if request.method == 'POST':
        item = get_object_or_404(ItemCarrito, pk=pk, carrito__usuario=request.user)
        accion = request.POST.get('accion')

        if accion == 'sumar':
            item.cantidad += 1
            item.save()
        elif accion == 'restar':
            if item.cantidad > 1:
                item.cantidad -= 1
                item.save()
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