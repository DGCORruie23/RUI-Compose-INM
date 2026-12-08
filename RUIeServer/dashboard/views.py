from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import JsonResponse, HttpResponse
from django.db.models import Count, Sum, Min, Max, Q
from django.db import connection, transaction
from usuarioL.models import usuarioL
from .forms import ExcelForm, RegistroForm, RegistroNewForm, puntosIForm, RegistroCreateForm, types_ORS
from usuario.models import RescatePunto, EstadoFuerza, PuntosInternacion, Municipios, Paises, Usuario, Inadmitido, RegistroMex, ConfigColumnaMex, encrypt_str_pass, decrypt_str_pass
import openpyxl as opxl
from openpyxl.utils import get_column_letter, column_index_from_string
import re
from django.contrib import messages
from datetime import *

from .forms import EstadoFuerzaForm, UsuarioForm
from usuario.forms import CargarArchivoForm
from django.shortcuts import render, get_object_or_404, redirect
from django.core.paginator import Paginator, EmptyPage
from django.contrib.auth.hashers import make_password
from django.views.decorators.http import require_POST

import json
from django.db import connection

def marcar_reincidentes(valores):
    """
    Identifica qué registros corresponden a personas con reincidencia
    registrada en la vista materializada mapa_mv_reincidencia_rescates
    comparando nombre, apellidos y nacionalidad.
    Asigna val.es_reincidente = True/False a cada objeto y retorna el conjunto de idRescate reincidentes.
    """
    if not valores:
        return set()

    registros = list(valores)
    ids = [r.idRescate for r in registros if getattr(r, 'idRescate', None)]
    if not ids:
        return set()

    reincidentes_ids = set()
    try:
        with connection.cursor() as cur:
            cur.execute("""
                SELECT DISTINCT r."idRescate"
                FROM usuario_rescatepunto r
                JOIN mapa_mv_reincidencia_rescates v
                  ON r.nombre = v.nombre AND r.apellidos = v.apellidos AND r.nacionalidad = v.nacionalidad
                WHERE r."idRescate" = ANY(%s) AND (v.clasificacion = 'Reincidente' OR v.veces >= 2)
            """, [ids])
            reincidentes_ids = {row[0] for row in cur.fetchall()}
    except Exception as e:
        try:
            with connection.cursor() as cur:
                cur.execute("""
                    SELECT DISTINCT r."idRescate"
                    FROM usuario_rescatepunto r
                    JOIN mapa_mv_reincidencia_rescates v
                      ON r.nombre = v.nombre AND r.apellidos = v.apellidos AND r.nacionalidad = v.nacionalidad
                    WHERE r."idRescate" = ANY(%s)
                """, [ids])
                reincidentes_ids = {row[0] for row in cur.fetchall()}
        except Exception as e2:
            print("Error al verificar reincidencia en mapa_mv_reincidencia_rescates:", e2)

    for r in registros:
        r.es_reincidente = (r.idRescate in reincidentes_ids)

    return reincidentes_ids

# Create your views here.

@login_required
def dashboard(request):
    user_profile = getattr(request.user, 'usuarioL', None)
    userDataI = [user_profile] if user_profile else []

    if request.method == 'GET':
        form = ExcelForm()
        formCargar1 = CargarArchivoForm()
        data = {
            'usuario' : userDataI,
            'form': form,
            'formCargar1': formCargar1
        }
        return render(request, "dashboard/dashboard.html", context=data)
    
    elif request.method == 'POST':
        form = ExcelForm(request.POST)
        valores = []
        if(form.is_valid()):
            dia = request.POST["fechaDescarga_day"]
            mes = request.POST["fechaDescarga_month"]
            year = request.POST["fechaDescarga_year"]

            fechaR = datetime.strptime(f"{dia}/{mes}/{year}", "%d/%m/%Y").strftime('%d-%m-%y')

            oficina = user_profile.oficinaR if user_profile else None
            valores = RescatePunto.objects.filter(fecha=fechaR, oficinaRepre=oficina)

        data = {
            'usuario' : userDataI,
            'form': form,
            'values' : valores,
        }
            
        return render(request, "dashboard/dashboard.html", context=data)

    else: 
        form = ExcelForm()
        data = {
            'usuario' : userDataI,
            'form': form,
        }
        return render(request, "dashboard/dashboard.html", context=data) 

@login_required
def datos_inadmitidos(request):
    if request.method == 'POST':
        fecha_str = request.POST.get('fechaDescarga') or request.POST.get('fechaInadmitidos')
        if fecha_str:
            try:
                fecha_obj = datetime.strptime(fecha_str, "%Y-%m-%d").date()
            except ValueError:
                fecha_obj = date.today()
        else:
            fecha_obj = date.today()

        user_profile = getattr(request.user, 'usuarioL', None)
        userDataI = [user_profile] if user_profile else []

        valores = Inadmitido.objects.filter(fecha_hora__date=fecha_obj)
        if not request.user.is_superuser and user_profile:
            valores = valores.filter(oficina=user_profile.oficinaR)

        context = {
            'usuario': userDataI,
            'values': valores,
            'fecha_seleccionada': fecha_obj.strftime("%Y-%m-%d"),
            'fecha_formateada': fecha_obj.strftime("%d/%m/%Y"),
        }
        return render(request, "dashboard/datos_inadmitidos.html", context=context)

    return redirect('/dashboard')

@login_required
def datos_fecha(request):
    if request.method == 'POST':
        form = ExcelForm(request.POST)
        if form.is_valid():
            # Obtiene la fecha seleccionada del formulario
            fecha_seleccionada = form.cleaned_data['fechaDescarga']

            print(fecha_seleccionada)
            # Redirige a la vista de la tabla de productos con la fecha seleccionada
            return redirect('tabla_registros_fecha', year=fecha_seleccionada.year, month=fecha_seleccionada.month, day=fecha_seleccionada.day)
    else:
        return redirect('/dashboard')
    
@login_required
def datos_fechas(request):
    if request.method == 'POST':
        form = ExcelForm(request.POST)
        if form.is_valid():
            user_profile = getattr(request.user, 'usuarioL', None)
            userDataI = [user_profile] if user_profile else []
            
            fechaI = request.POST["fechaInicio"]
            fechaF = request.POST["fechaFin"]

            fechaIN = datetime.strptime(f"{fechaI}", "%Y-%m-%d")
            fechaFN = datetime.strptime(f"{fechaF}", "%Y-%m-%d")
            
            array_fechas = [(fechaIN + timedelta(days=d)).strftime("%d-%m-%y") for d in range((fechaFN - fechaIN).days + 1)]
            form = ExcelForm()
            
            valores = RescatePunto.objects.filter(fecha__in=array_fechas)
                
            if request.user.is_superuser:
                template = "dashboard/datos_diaSU.html"
            else:
                oficina = user_profile.oficinaR if user_profile else None
                valores = valores.filter(oficinaRepre=oficina)
                template = "dashboard/datos_dia.html"

            registros = list(valores)
            reincidentes_ids = marcar_reincidentes(registros)

            data = {
                'usuario' : userDataI,
                'form': form,
                'values' : registros,
                'reincidentes_ids': reincidentes_ids,
                'fecha_P' : array_fechas,
                'fecha_inicio_api': fechaI,
                'fecha_fin_api': fechaF,
            }

            return render(request, template, context=data)
    
    return redirect('/dashboard')
    
@login_required
def eliminar_registros(request):
    if request.method == 'POST':
        # Obtén los IDs de los productos seleccionados
        registros_seleccionados = request.POST.getlist('registros_seleccionados')

        # Elimina los productos seleccionados
        registros_eliminar = RescatePunto.objects.filter(idRescate__in=registros_seleccionados)
        if not request.user.is_superuser:
            user_profile = getattr(request.user, 'usuarioL', None)
            user_ofi = user_profile.oficinaR if user_profile else None
            registros_eliminar = registros_eliminar.filter(oficinaRepre=user_ofi)

        if registros_eliminar.exists():
            fechaR = registros_eliminar[0].fecha
            registros_eliminar.delete()

            # Redirige a la página de la tabla de productos o a donde desees
            fecha_seleccionada = datetime.strptime(f"{fechaR}", "%d-%m-%y")
            return redirect('tabla_registros_fecha', year=fecha_seleccionada.year, month=fecha_seleccionada.month, day=fecha_seleccionada.day)

    # Obtén todos los productos para mostrar en la tabla
    return redirect("/dashboard")


@login_required
def corregir_registros_masivo(request):
    if request.method == 'POST':
        registros_seleccionados = request.POST.getlist('registros_seleccionados')
        nueva_oficina = request.POST.get('nueva_oficina')
        nuevo_tipo_punto = request.POST.get('nuevo_tipo_punto')
        nuevo_punto = request.POST.get('nuevo_punto')
        fecha_redirect = request.POST.get('fecha_redirect')

        user_profile = getattr(request.user, 'usuarioL', None)
        user_ofi = user_profile.oficinaR if user_profile else "CDMX"

        # Limit to user's assigned office if not superuser
        if not request.user.is_superuser:
            nueva_oficina = user_ofi

        if registros_seleccionados and nueva_oficina:
            db_aerop = False
            db_carre = False
            db_centralA = False
            db_casaS = False
            db_ferro = False
            db_hotel = False
            db_puestos = False
            db_volunt = False

            if nuevo_tipo_punto == 'aeropuerto':
                db_aerop = True
            elif nuevo_tipo_punto == 'carretero':
                db_carre = True
            elif nuevo_tipo_punto == 'central de autobus':
                db_centralA = True
            elif nuevo_tipo_punto == 'disuadidos':
                db_casaS = True
            elif nuevo_tipo_punto == 'ferrocarril':
                db_ferro = True
            elif nuevo_tipo_punto == 'visitas de verificación':
                db_hotel = True
            elif nuevo_tipo_punto == 'puestos a disposición':
                db_puestos = True
                nuevo_punto = ""
            else:
                db_volunt = True
                nuevo_punto = ""

            queryset_actualizar = RescatePunto.objects.filter(idRescate__in=registros_seleccionados)
            if not request.user.is_superuser:
                queryset_actualizar = queryset_actualizar.filter(oficinaRepre=user_ofi)

            queryset_actualizar.update(
                oficinaRepre=nueva_oficina,
                aeropuerto=db_aerop,
                carretero=db_carre,
                casaSeguridad=db_casaS,
                centralAutobus=db_centralA,
                ferrocarril=db_ferro,
                hotel=db_hotel,
                puestosADispo=db_puestos,
                voluntarios=db_volunt,
                puntoEstra=nuevo_punto.upper() if nuevo_punto else ""
            )
            messages.success(request, "Registros corregidos exitosamente.")
            
            if fecha_redirect:
                try:
                    fecha_sel = datetime.strptime(fecha_redirect, "%d-%m-%y")
                    return redirect('tabla_registros_fecha', year=fecha_sel.year, month=fecha_sel.month, day=fecha_sel.day)
                except ValueError:
                    pass
        else:
            messages.error(request, "Error en la corrección: Debe seleccionar registros y oficina.")

    return redirect('/dashboard')


@login_required
def tabla_registros(request, year=None, month=None, day=None):
    user_profile = getattr(request.user, 'usuarioL', None)
    userDataI = [user_profile] if user_profile else []

    fechaR = datetime.strptime(f"{day}/{month}/{year}", "%d/%m/%Y").strftime('%d-%m-%y')
    form = ExcelForm()
    
    valores = RescatePunto.objects.filter(fecha=fechaR)

    datos_puntos_estrategicos = {}
    datos_puntos_internacion = {}
    datos_municipios = {}
    
    punto_attr_map = {
        'aeropuerto': 'aeropuerto',
        'carretero': 'carretero',
        'central de autobus': 'centralAutobus',
        'disuadidos': 'casaSeguridad',
        'ferrocarril': 'ferrocarril',
        'visitas de verificación': 'hotel',
        'puestos a disposición': 'puestosADispo',
        'voluntarios': 'voluntarios',
    }
    tiposPNombre = list(punto_attr_map.keys())

    oficina_limite = None
    if not request.user.is_superuser:
        oficina_limite = user_profile.oficinaR if user_profile else None

    for ef in EstadoFuerza.objects.all():
        oficina = ef.oficinaR
        if oficina_limite and oficina != oficina_limite:
            continue
        tipo = ef.tipoP
        nombre = ef.nomPuntoRevision.strip()
        if oficina not in datos_puntos_estrategicos:
            datos_puntos_estrategicos[oficina] = {}
        if tipo not in datos_puntos_estrategicos[oficina]:
            datos_puntos_estrategicos[oficina][tipo] = []
            datos_puntos_estrategicos[oficina][tipo].append(nombre)

    for pi in PuntosInternacion.objects.all():
        est = pi.estadoPunto
        if oficina_limite and est != oficina_limite:
            continue
        tipo = pi.tipoPunto
        nom = pi.nombrePunto.strip()
        if est not in datos_puntos_internacion:
            datos_puntos_internacion[est] = {}
        if tipo not in datos_puntos_internacion[est]:
            datos_puntos_internacion[est][tipo] = []
        datos_puntos_internacion[est][tipo].append(nom)

    for mun in Municipios.objects.all():
        est = mun.estado
        if oficina_limite and est != oficina_limite:
            continue
        nom = mun.nomMunicipio.strip()
        if est not in datos_municipios:
            datos_municipios[est] = []
        datos_municipios[est].append(nom)

    if request.user.is_superuser:
        template = "dashboard/datos_diaSU.html"
    else:
        valores = valores.filter(oficinaRepre=oficina_limite)
        template = "dashboard/datos_dia.html"

    registros = list(valores)
    reincidentes_ids = marcar_reincidentes(registros)

    data = {
        'usuario' : userDataI,
        'form': form,
        'values' : registros,
        'reincidentes_ids': reincidentes_ids,
        'fecha_P' : fechaR,
        'fecha_inicio_api': f"{year}-{month:02d}-{day:02d}",
        'fecha_fin_api': f"{year}-{month:02d}-{day:02d}",
        'year_context': year,
        'month_context': month,
        'day_context': day,
        'puntosEstrategicos': datos_puntos_estrategicos,
        'puntosInternacion': datos_puntos_internacion,
        'municipios': datos_municipios,
        'tiposPNombre': tiposPNombre,
    }

    return render(request, template, context=data)
    
@login_required
def editarData(request, pk):
    rescate = get_object_or_404(RescatePunto, idRescate=pk)
    user_profile = getattr(request.user, 'usuarioL', None)
    user_ofi = user_profile.oficinaR if user_profile else None

    if not request.user.is_superuser and rescate.oficinaRepre != user_ofi:
        messages.error(request, "No tienes permiso para editar registros de otra oficina.")
        return redirect("/dashboard")
    
    if request.method == 'GET':
        ofiRep = str(rescate.oficinaRepre)
        
        # Mapeo de tipos de punto para simplificar la lógica
        punto_attr_map = {
            'aeropuerto': 'aeropuerto',
            'carretero': 'carretero',
            'central de autobus': 'centralAutobus',
            'disuadidos': 'casaSeguridad',
            'ferrocarril': 'ferrocarril',
            'visitas de verificación': 'hotel',
            'puestos a disposición': 'puestosADispo',
            'voluntarios': 'voluntarios',
        }
        
        tiposPNombre = list(punto_attr_map.keys())
        puntoR = next((name for name, attr in punto_attr_map.items() if getattr(rescate, attr)), '')

        # Preparar datos iniciales para el formulario
        try:
            fecha_naci_dt = datetime.strptime(rescate.fechaNacimiento, "%d/%m/%Y")
            fecha_naci_str = fecha_naci_dt.strftime('%Y-%m-%d')
        except (ValueError, TypeError):
            fecha_naci_str = ""

        datosR = {
            'idRescate': pk,
            'fecha': rescate.fecha,
            'hora': datetime.strptime(rescate.hora, "%H:%M").strftime("%H:%M") if rescate.hora else "",
            'tipo_punto': puntoR,
            'puntoEstra': rescate.puntoEstra,
            'nacionalidad': rescate.nacionalidad,
            'nombre': rescate.nombre,
            'apellidos': rescate.apellidos,
            'parentesco': rescate.parentesco,
            'fechaNacimiento': fecha_naci_str,
            'sexo': 'True' if (rescate.sexo is True or str(rescate.sexo).lower() == 'true') else 'False',
            'embarazo': 'True' if (rescate.embarazo is True or str(rescate.embarazo).lower() == 'true') else 'False',
            'numFamilia': rescate.numFamilia,
            'oficinaR': rescate.oficinaRepre
        }

        form = RegistroNewForm(initial=datosR)

        # Optimización: Consultas únicas y procesamiento en memoria
        # Estado Fuerza
        types_puntosAll = []
        types_PRescateC = []
        types_PRescateCA = []
        types_PRescateF = []
        datos_puntos_estrategicos = {}

        for ef in EstadoFuerza.objects.all():
            oficina = ef.oficinaR
            tipo = ef.tipoP
            nombre = ef.nomPuntoRevision.strip()
            nombre_upper = nombre

            types_puntosAll.append(oficina)
            
            # Agrupación para el diccionario de puntos estratégicos
            if oficina not in datos_puntos_estrategicos:
                datos_puntos_estrategicos[oficina] = {}
            if tipo not in datos_puntos_estrategicos[oficina]:
                datos_puntos_estrategicos[oficina][tipo] = []
            datos_puntos_estrategicos[oficina][tipo].append(nombre)

            # Filtros específicos para la oficina actual del rescate
            if oficina == ofiRep:
                if tipo == "Carretero":
                    types_PRescateC.append(nombre_upper)
                elif tipo == "Central de autobús":
                    types_PRescateCA.append(nombre_upper)
                elif tipo == "Ferroviario":
                    types_PRescateF.append(nombre_upper)

        # Puntos de Internación
        types_PRescateA = []
        datos_puntos_internacion = {}
        for pi in PuntosInternacion.objects.all():
            est = pi.estadoPunto
            tipo = pi.tipoPunto
            nom = pi.nombrePunto.strip()
            
            if est not in datos_puntos_internacion:
                datos_puntos_internacion[est] = {}
            if tipo not in datos_puntos_internacion[est]:
                datos_puntos_internacion[est][tipo] = []
            datos_puntos_internacion[est][tipo].append(nom)

            if est == ofiRep and tipo == "AEREOS":
                types_PRescateA.append(nom)

        # Municipios
        types_PRescateM = []
        datos_municipios = {}
        for mun in Municipios.objects.all():
            est = mun.estado
            nom = mun.nomMunicipio.strip()
            
            if est not in datos_municipios:
                datos_municipios[est] = []
            datos_municipios[est].append(nom)

            if est == ofiRep:
                types_PRescateM.append(nom)

        # Nacionalidades
        types_Naciona = [p.nombre_pais.strip() for p in Paises.objects.all()]

        context = {
            "form": form,
            "value": rescate,
            "datosR": datosR,
            "puntosEstrategicos": datos_puntos_estrategicos,
            "puntosInternacion": datos_puntos_internacion,
            "municipios": datos_municipios,
            "res_aero": types_PRescateA,
            "res_carre": types_PRescateC,
            "res_central": types_PRescateCA,
            "res_ferro": types_PRescateF,
            "municipio": types_PRescateM,
            "nacion": types_Naciona,
            'tiposPNombre': tiposPNombre,
        }
        
        return render(request, "dashboard/editarDato.html", context=context)
    
    elif request.method == 'POST':
        form = RegistroNewForm(request.POST)
        if form.is_valid():
            form.cleaned_data['idRescate'] = pk
            if not request.user.is_superuser:
                form.cleaned_data['oficinaR'] = user_ofi
            form.save()
            messages.success(request, "El registro ha sido modificado")
            fecha_form = form.cleaned_data['fecha']
            try:
                fecha_sel = datetime.strptime(f"{fecha_form}", "%d-%m-%y")
                return redirect('tabla_registros_fecha', year=fecha_sel.year, month=fecha_sel.month, day=fecha_sel.day)
            except ValueError:
                return redirect('/dashboard')
        else:
            # Si el formulario es inválido, reconstruimos el contexto completo para no perder la estructura del formulario
            ofiRep = request.POST.get('oficinaR', str(rescate.oficinaRepre))
            
            punto_attr_map = {
                'aeropuerto': 'aeropuerto',
                'carretero': 'carretero',
                'central de autobus': 'centralAutobus',
                'disuadidos': 'casaSeguridad',
                'ferrocarril': 'ferrocarril',
                'visitas de verificación': 'hotel',
                'puestos a disposición': 'puestosADispo',
                'voluntarios': 'voluntarios',
            }
            tiposPNombre = list(punto_attr_map.keys())
            
            # Recargar listas dinámicas
            datos_puntos_estrategicos = {}
            types_PRescateC = []
            types_PRescateCA = []
            types_PRescateF = []
            for ef in EstadoFuerza.objects.all():
                oficina = ef.oficinaR
                tipo = ef.tipoP
                nombre = ef.nomPuntoRevision.strip()
                if oficina not in datos_puntos_estrategicos:
                    datos_puntos_estrategicos[oficina] = {}
                if tipo not in datos_puntos_estrategicos[oficina]:
                    datos_puntos_estrategicos[oficina][tipo] = []
                datos_puntos_estrategicos[oficina][tipo].append(nombre)
                if oficina == ofiRep:
                    if tipo == "Carretero":
                        types_PRescateC.append(nombre)
                    elif tipo == "Central de autobús":
                        types_PRescateCA.append(nombre)
                    elif tipo == "Ferroviario":
                        types_PRescateF.append(nombre)

            types_PRescateA = []
            datos_puntos_internacion = {}
            for pi in PuntosInternacion.objects.all():
                est = pi.estadoPunto
                tipo = pi.tipoPunto
                nom = pi.nombrePunto.strip()
                if est not in datos_puntos_internacion:
                    datos_puntos_internacion[est] = {}
                if tipo not in datos_puntos_internacion[est]:
                    datos_puntos_internacion[est][tipo] = []
                datos_puntos_internacion[est][tipo].append(nom)
                if est == ofiRep and tipo == "AEREOS":
                    types_PRescateA.append(nom)

            types_PRescateM = []
            datos_municipios = {}
            for mun in Municipios.objects.all():
                est = mun.estado
                nom = mun.nomMunicipio.strip()
                if est not in datos_municipios:
                    datos_municipios[est] = []
                datos_municipios[est].append(nom)
                if est == ofiRep:
                    types_PRescateM.append(nom)

            types_Naciona = [p.nombre_pais.strip() for p in Paises.objects.all()]

            datosR = {
                'idRescate': pk,
                'fecha': request.POST.get('fecha', rescate.fecha),
                'hora': request.POST.get('hora', rescate.hora),
                'tipo_punto': request.POST.get('tipo_punto', ''),
                'puntoEstra': request.POST.get('puntoEstra', ''),
                'nacionalidad': request.POST.get('nacionalidad', ''),
                'nombre': request.POST.get('nombre', ''),
                'apellidos': request.POST.get('apellidos', ''),
                'parentesco': request.POST.get('parentesco', ''),
                'fechaNacimiento': request.POST.get('fechaNacimiento', ''),
                'sexo': request.POST.get('sexo', ''),
                'embarazo': request.POST.get('embarazo', ''),
                'numFamilia': request.POST.get('numFamilia', 0),
                'oficinaR': ofiRep
            }

            context = {
                "form": form,
                "value": rescate,
                "datosR": datosR,
                "puntosEstrategicos": datos_puntos_estrategicos,
                "puntosInternacion": datos_puntos_internacion,
                "municipios": datos_municipios,
                "res_aero": types_PRescateA,
                "res_carre": types_PRescateC,
                "res_central": types_PRescateCA,
                "res_ferro": types_PRescateF,
                "municipio": types_PRescateM,
                "nacion": types_Naciona,
                'tiposPNombre': tiposPNombre,
            }
            messages.error(request, "Datos erróneos. Por favor verifica los campos.")
            return render(request, "dashboard/editarDato.html", context=context)

    return redirect("/dashboard")

@login_required
def agregarData(request, year, month, day):
    try:
        fecha_sel = datetime(year, month, day)
        fecha_str = fecha_sel.strftime('%d-%m-%y')
    except ValueError:
        fecha_sel = datetime.today()
        fecha_str = fecha_sel.strftime('%d-%m-%y')

    user_profile = getattr(request.user, 'usuarioL', None)
    ofiRep = user_profile.oficinaR if user_profile else "CDMX"

    if request.method == 'GET':
        punto_attr_map = {
            'aeropuerto': 'aeropuerto',
            'carretero': 'carretero',
            'central de autobus': 'centralAutobus',
            'disuadidos': 'casaSeguridad',
            'ferrocarril': 'ferrocarril',
            'visitas de verificación': 'hotel',
            'puestos a disposición': 'puestosADispo',
            'voluntarios': 'voluntarios',
        }
        tiposPNombre = list(punto_attr_map.keys())

        datosR = {
            'idRescate': None,
            'fecha': fecha_str,
            'hora': datetime.now().strftime("%H:%M"),
            'tipo_punto': 'aeropuerto',
            'puntoEstra': 'Sin Información',
            'nacionalidad': 'GUATEMALA',
            'nombre': '',
            'apellidos': '',
            'parentesco': '',
            'fechaNacimiento': '',
            'sexo': 'True',
            'embarazo': 'False',
            'numFamilia': 0,
            'oficinaR': ofiRep,
            'nombreAgente': request.user.get_full_name() or request.user.username
        }

        form = RegistroCreateForm(initial=datosR)

        # Optimización: Consultas únicas y procesamiento en memoria
        datos_puntos_estrategicos = {}
        types_PRescateC = []
        types_PRescateCA = []
        types_PRescateF = []

        for ef in EstadoFuerza.objects.all():
            oficina = ef.oficinaR
            tipo = ef.tipoP
            nombre = ef.nomPuntoRevision.strip()
            nombre_upper = nombre

            if oficina not in datos_puntos_estrategicos:
                datos_puntos_estrategicos[oficina] = {}
            if tipo not in datos_puntos_estrategicos[oficina]:
                datos_puntos_estrategicos[oficina][tipo] = []
            datos_puntos_estrategicos[oficina][tipo].append(nombre)

            if oficina == ofiRep:
                if tipo == "Carretero":
                    types_PRescateC.append(nombre_upper)
                elif tipo == "Central de autobús":
                    types_PRescateCA.append(nombre_upper)
                elif tipo == "Ferroviario":
                    types_PRescateF.append(nombre_upper)

        # Puntos de Internación
        types_PRescateA = []
        datos_puntos_internacion = {}
        for pi in PuntosInternacion.objects.all():
            est = pi.estadoPunto
            tipo = pi.tipoPunto
            nom = pi.nombrePunto.strip()
            
            if est not in datos_puntos_internacion:
                datos_puntos_internacion[est] = {}
            if tipo not in datos_puntos_internacion[est]:
                datos_puntos_internacion[est][tipo] = []
            datos_puntos_internacion[est][tipo].append(nom)

            if est == ofiRep and tipo == "AEREOS":
                types_PRescateA.append(nom)

        # Municipios
        types_PRescateM = []
        datos_municipios = {}
        for mun in Municipios.objects.all():
            est = mun.estado
            nom = mun.nomMunicipio.strip()
            
            if est not in datos_municipios:
                datos_municipios[est] = []
            datos_municipios[est].append(nom)

            if est == ofiRep:
                types_PRescateM.append(nom)

        # Nacionalidades
        types_Naciona = [p.nombre_pais.strip() for p in Paises.objects.all()]

        context = {
            "form": form,
            "datosR": datosR,
            "puntosEstrategicos": datos_puntos_estrategicos,
            "puntosInternacion": datos_puntos_internacion,
            "municipios": datos_municipios,
            "res_aero": types_PRescateA,
            "res_carre": types_PRescateC,
            "res_central": types_PRescateCA,
            "res_ferro": types_PRescateF,
            "municipio": types_PRescateM,
            "nacion": types_Naciona,
            'tiposPNombre': tiposPNombre,
        }
        return render(request, "dashboard/agregarDato.html", context=context)

    elif request.method == 'POST':
        form = RegistroCreateForm(request.POST)
        if form.is_valid():
            if not request.user.is_superuser:
                form.cleaned_data['oficinaR'] = ofiRep
            nuevo_registro = form.save()
            messages.success(request, "El registro ha sido creado exitosamente.")
            fecha_form = form.cleaned_data['fecha']
            try:
                fecha_sel = datetime.strptime(f"{fecha_form}", "%d-%m-%y")
                return redirect('tabla_registros_fecha', year=fecha_sel.year, month=fecha_sel.month, day=fecha_sel.day)
            except ValueError:
                return redirect('/dashboard')
        else:
            ofiRep = request.POST.get('oficinaR', ofiRep)
            punto_attr_map = {
                'aeropuerto': 'aeropuerto',
                'carretero': 'carretero',
                'central de autobus': 'centralAutobus',
                'disuadidos': 'casaSeguridad',
                'ferrocarril': 'ferrocarril',
                'visitas de verificación': 'hotel',
                'puestos a disposición': 'puestosADispo',
                'voluntarios': 'voluntarios',
            }
            tiposPNombre = list(punto_attr_map.keys())

            # Recargar listas dinámicas
            datos_puntos_estrategicos = {}
            types_PRescateC = []
            types_PRescateCA = []
            types_PRescateF = []
            for ef in EstadoFuerza.objects.all():
                oficina = ef.oficinaR
                tipo = ef.tipoP
                nombre = ef.nomPuntoRevision.strip()
                if oficina not in datos_puntos_estrategicos:
                    datos_puntos_estrategicos[oficina] = {}
                if tipo not in datos_puntos_estrategicos[oficina]:
                    datos_puntos_estrategicos[oficina][tipo] = []
                datos_puntos_estrategicos[oficina][tipo].append(nombre)
                if oficina == ofiRep:
                    if tipo == "Carretero":
                        types_PRescateC.append(nombre)
                    elif tipo == "Central de autobús":
                        types_PRescateCA.append(nombre)
                    elif tipo == "Ferroviario":
                        types_PRescateF.append(nombre)

            types_PRescateA = []
            datos_puntos_internacion = {}
            for pi in PuntosInternacion.objects.all():
                est = pi.estadoPunto
                tipo = pi.tipoPunto
                nom = pi.nombrePunto.strip()
                if est not in datos_puntos_internacion:
                    datos_puntos_internacion[est] = {}
                if tipo not in datos_puntos_internacion[est]:
                    datos_puntos_internacion[est][tipo] = []
                datos_puntos_internacion[est][tipo].append(nom)
                if est == ofiRep and tipo == "AEREOS":
                    types_PRescateA.append(nom)

            types_PRescateM = []
            datos_municipios = {}
            for mun in Municipios.objects.all():
                est = mun.estado
                nom = mun.nomMunicipio.strip()
                if est not in datos_municipios:
                    datos_municipios[est] = []
                datos_municipios[est].append(nom)
                if est == ofiRep:
                    types_PRescateM.append(nom)

            types_Naciona = [p.nombre_pais.strip() for p in Paises.objects.all()]

            datosR = {
                'idRescate': None,
                'fecha': request.POST.get('fecha', fecha_str),
                'hora': request.POST.get('hora', ''),
                'tipo_punto': request.POST.get('tipo_punto', ''),
                'puntoEstra': request.POST.get('puntoEstra', ''),
                'nacionalidad': request.POST.get('nacionalidad', ''),
                'nombre': request.POST.get('nombre', ''),
                'apellidos': request.POST.get('apellidos', ''),
                'parentesco': request.POST.get('parentesco', ''),
                'fechaNacimiento': request.POST.get('fechaNacimiento', ''),
                'sexo': request.POST.get('sexo', ''),
                'embarazo': request.POST.get('embarazo', ''),
                'numFamilia': request.POST.get('numFamilia', 0),
                'oficinaR': ofiRep,
                'nombreAgente': request.POST.get('nombreAgente', '')
            }

            context = {
                "form": form,
                "datosR": datosR,
                "puntosEstrategicos": datos_puntos_estrategicos,
                "puntosInternacion": datos_puntos_internacion,
                "municipios": datos_municipios,
                "res_aero": types_PRescateA,
                "res_carre": types_PRescateC,
                "res_central": types_PRescateCA,
                "res_ferro": types_PRescateF,
                "municipio": types_PRescateM,
                "nacion": types_Naciona,
                'tiposPNombre': tiposPNombre,
            }
            messages.error(request, "Datos erróneos. Por favor verifica los campos.")
            return render(request, "dashboard/agregarDato.html", context=context)

    return redirect("/dashboard")

@login_required
def mostrarData(request):
    if request.user.is_authenticated:
        if request.method == 'POST':
            user_profile = getattr(request.user, 'usuarioL', None)
            userDataI = [user_profile] if user_profile else []
            
            form = ExcelForm(request.POST)
            form1 = RegistroNewForm(request.POST)
            
            if(form.is_valid()):
                dia = request.POST["fechaDescarga_day"]
                mes = request.POST["fechaDescarga_month"]
                year = request.POST["fechaDescarga_year"]

                fechaR = datetime.strptime(f"{dia}/{mes}/{year}", "%d/%m/%Y").strftime('%d-%m-%y')

                if request.user.is_superuser:
                    valores = RescatePunto.objects.filter(fecha=fechaR)
                    template = "dashboard/datos_diaSU.html"
                else:
                    oficina = userDataI[0].oficinaR if userDataI else None
                    valores = RescatePunto.objects.filter(fecha=fechaR, oficinaRepre=oficina)
                    template = "dashboard/datos_dia.html"

                registros = list(valores)
                reincidentes_ids = marcar_reincidentes(registros)

                data = {
                'usuario' : userDataI,
                'form': form,
                'values' : registros,
                'reincidentes_ids': reincidentes_ids,
                'fecha_P' : fechaR,
                'fecha_inicio_api': f"{year}-{int(mes):02d}-{int(dia):02d}",
                'fecha_fin_api': f"{year}-{int(mes):02d}-{int(dia):02d}",
                }

                return render(request, template, context=data)

            if form1.is_valid():
                idR = form1.cleaned_data.get('idRescate')
                rescate_obj = RescatePunto.objects.filter(idRescate=idR).first()
                oficina_usr = user_profile.oficinaR if user_profile else None
                if not rescate_obj or (not request.user.is_superuser and rescate_obj.oficinaRepre != oficina_usr):
                    messages.error(request, "No tienes permiso para modificar este registro.")
                    return redirect('/dashboard')
                if not request.user.is_superuser:
                    form1.cleaned_data['oficinaR'] = oficina_usr
                fechaR = request.POST["fecha"]
                form1.save()

                if request.user.is_superuser:
                    valores = RescatePunto.objects.filter(fecha=fechaR)
                else:
                    oficina = user_profile.oficinaR if user_profile else None
                    valores = RescatePunto.objects.filter(fecha=fechaR, oficinaRepre=oficina)

                registros = list(valores)
                reincidentes_ids = marcar_reincidentes(registros)

                data = {
                'usuario' : userDataI,
                'form': form,
                'values' : registros,
                'reincidentes_ids': reincidentes_ids,
                }
                messages.success(request, "El registro ha sido modificado")
                return render(request, "dashboard/datos_dia.html", context=data)
            else:
                print("datos erroneos en mostrarData")
                print(form1.errors)
                idR = request.POST.get("idRescate")
                # Redireccionamos a la vista editarData pasándole los errores en los mensajes de la sesión
                # para que la vista editarData se encargue de inyectar todo el contexto correctamente.
                for field, errors in form1.errors.items():
                    for error in errors:
                        messages.error(request, f"{field.capitalize()}: {error}")
                if idR:
                    return redirect('editarData', pk=idR)
                return redirect('/dashboard')


    else:
        messages.success(request, "Necesitas ingresar para poder modificar la informacion")
        return redirect('')

@login_required
@user_passes_test(lambda u: u.is_superuser)
def puntosI(request):
    data = PuntosInternacion.objects.all().order_by('estadoPunto',"nombrePunto")
    form = CargarArchivoForm()
    context = {"puntosI": data,
               "form": form,
               }
    return render(request, "dashboard/puntosInternacion.html", context)

@login_required
@user_passes_test(lambda u: u.is_superuser)
def agregar_puntoInternacion(request):
    ultimo = PuntosInternacion.objects.order_by('-idPuntoInter').first()
    idUltimo = ultimo.idPuntoInter if ultimo else 0
    # print(idUltimo)
    if request.method == 'POST':
        
        try:
            # oficinaR = request.POST.get('estadoPunto'),
            # print("El id de oficinaR = "),
            # print(oficinaR),
            PuntosInternacion.objects.create(
                idPuntoInter = idUltimo+1,
                estadoPunto = request.POST.get('estadoPunto'),
                nombrePunto = request.POST.get('nombrePunto'),
                tipoPunto = request.POST.get('tipoPunto'),

            )
            print('Agregado éxitosamente')
            return redirect('paginaPuntosI')
        except:
            print('No se ha podido agregar')
    return render(request, 'dashboard/anadirPuntoInternacion.html')


@login_required
@user_passes_test(lambda u: u.is_superuser)
def editar_puntoInternacion(request, id_puntoI):

    puntoI = get_object_or_404(PuntosInternacion, idPuntoInter=id_puntoI)

    data = {
        'form': puntoI
    }
    if request.method == 'POST':
        print("Entró al POST")
        formulario = puntosIForm(data = request.POST, instance=puntoI)

        if formulario.is_valid():
            print("Entró a la validación")
            formulario.save()
            data['message'] = "Datos Modificados correctamente"
            data['form'] = formulario
            return redirect('paginaPuntosI')
        else:
            print("Entró al ELSE")
            print(formulario.errors)

    return render(request, 'editarPuntosI.html', context= data)


@login_required
@user_passes_test(lambda u: u.is_superuser)
@require_POST
def eliminarPuntoI(request, id_puntoI):
    registro = get_object_or_404( PuntosInternacion, idPuntoInter=id_puntoI)
    registro.delete()
    return redirect('paginaPuntosI')


@login_required
@user_passes_test(lambda u: u.is_superuser)
def edoFuerza(request):
    data = EstadoFuerza.objects.all().order_by('oficinaR',"nomPuntoRevision")
    form = CargarArchivoForm()
    context = {"edoFuerza": data,
               "form": form,
               }
    return render(request, "dashboard/edoFuerza.html", context)

@login_required
@user_passes_test(lambda u: u.is_superuser)
def agregar_punto(request):
    ultimo = EstadoFuerza.objects.order_by('-idEdoFuerza').first()
    idUltimo = ultimo.idEdoFuerza if ultimo else 0
    print(idUltimo)
    if request.method == 'POST':
        
        try:
            oficinaR = request.POST.get('oficinaR'),
            print("El id de oficinaR = "),
            print(oficinaR),
            EstadoFuerza.objects.create(
                idEdoFuerza = idUltimo+1,
                oficinaR = request.POST.get('oficinaR'),
                numPunto = request.POST.get('numPunto'),
                nomPuntoRevision = request.POST.get('nomPuntoRevision'),
                tipoP = request.POST.get('tipoP'),
                ubicacion = request.POST.get('ubicacion'),
                coordenadasTexto = request.POST.get('coordenadasTexto'),
                latitud = request.POST.get('latitud'),
                longitud = request.POST.get('longitud'),
                personalINM = request.POST.get('personalINM'),
                personalSEDENA = request.POST.get('personalSEDENA'),
                personalMarina = request.POST.get('personalMarina'),
                personalGuardiaN = request.POST.get('personalGuardiaN'),
                personalOTROS = request.POST.get('personalOTROS'),
                vehiculos = request.POST.get('vehiculos'),
                seccion = request.POST.get('seccion'),
            )
            print('Agregado éxitosamente')
            return redirect('pagina_pruebas_edoFuerza')
        except:
            print('No se ha podido agregar')
    return render(request, 'dashboard/anadirPunto.html')


@login_required
@user_passes_test(lambda u: u.is_superuser)
def editar_estado_fuerza(request, id_edo_fuerza):
    estado_fuerza = get_object_or_404(EstadoFuerza, idEdoFuerza=id_edo_fuerza)

    data = {
        'form': estado_fuerza
    }
    if request.method == 'POST':
        print("Entró al POST")
        formulario = EstadoFuerzaForm(data = request.POST, instance=estado_fuerza)

        if formulario.is_valid():
            print("Entró a la validación")
            formulario.save()
            data['message'] = "Datos Modificados correctamente"
            data['form'] = formulario
            return redirect('pagina_pruebas_edoFuerza')
        else:
            print("Entró al ELSE")
            print(formulario.errors)



    return render(request, 'editarEdoFuerza.html', context= data)

@login_required
@user_passes_test(lambda u: u.is_superuser)
@require_POST
def eliminarEdoFuerza(request, id_edo_fuerza):
    registro = get_object_or_404( EstadoFuerza, idEdoFuerza=id_edo_fuerza )
    registro.delete()
    return redirect('pagina_pruebas_edoFuerza')

@login_required
@user_passes_test(lambda u: u.is_superuser)
def Usuarios(request):
    data = list(Usuario.objects.all().order_by("estado"))
    for item in data:
        item.str_pass = decrypt_str_pass(item.str_pass, user=request.user)
    form = CargarArchivoForm()
    context = {"usuario": data,
               "form": form,
               }
    return render(request, "dashboard/usuarios.html", context)


@login_required
@user_passes_test(lambda u: u.is_superuser)
def agregar_usuario(request):
    ultimo = Usuario.objects.order_by('-idUser').first()
    idUltimo = ultimo.idUser if ultimo else 0
    if request.method == 'POST':
        try:
            raw_password = request.POST.get('password') or ''
            raw_str_pass = request.POST.get('str_pass') or raw_password
            Usuario.objects.create(
                idUser = idUltimo + 1,
                nickname = request.POST.get('nickname'),
                nombre = request.POST.get('nombre'),
                apellido = request.POST.get('apellido'),
                password = raw_password,
                estado = request.POST.get('estado'),
                tipo = request.POST.get('tipo'),
                str_pass = encrypt_str_pass(raw_str_pass),
                tipo_disp = request.POST.get('tipo_disp'),
            )
            return redirect('pagina_pruebas_usuarios')
        except Exception:
            print('No se ha podido agregar')
    return render(request, 'dashboard/anadirUsuario.html')

@login_required
@user_passes_test(lambda u: u.is_superuser)
def editar_usuario(request, id_usuario):
    usuario = get_object_or_404(Usuario, idUser=id_usuario)

    if request.method == 'POST':
        # Caso 1: Formulario modal de cambio exclusivo de contraseña (solo envía idUser y password)
        if 'nickname' not in request.POST and request.POST.get('password'):
            nueva_password = request.POST.get('password')
            Usuario.objects.filter(idUser=usuario.idUser).update(
                password=make_password(nueva_password),
                str_pass=encrypt_str_pass(nueva_password),
            )
            return redirect('pagina_pruebas_usuarios')

        # Caso 2: Edición de datos generales del usuario
        formulario = UsuarioForm(data=request.POST, instance=usuario)
        if formulario.is_valid():
            update_fields = {
                'nickname': request.POST.get('nickname'),
                'nombre': request.POST.get('nombre'),
                'apellido': request.POST.get('apellido'),
                'estado': request.POST.get('estado'),
                'tipo': request.POST.get('tipo'),
                'tipo_disp': request.POST.get('tipo_disp'),
            }
            if request.user.is_superuser and 'str_pass' in request.POST:
                update_fields['str_pass'] = encrypt_str_pass(request.POST.get('str_pass', ''))
            Usuario.objects.filter(idUser=id_usuario).update(**update_fields)
            return redirect('pagina_pruebas_usuarios')

    # Descifrar en memoria únicamente si quien consulta es superusuario
    usuario.str_pass = decrypt_str_pass(usuario.str_pass, user=request.user)
    data = {
        'form': usuario
    }
    return render(request, 'editarUsuario.html', context=data)

@login_required
@user_passes_test(lambda u: u.is_superuser)
@require_POST
def eliminarUsuario(request, id_usuario):
    usuario = get_object_or_404(Usuario, idUser=id_usuario)
    usuario.delete()
    return redirect('pagina_pruebas_usuarios')

@user_passes_test(lambda u: u.is_superuser)
def correccion_puntos(request):
    oficina_filtro = request.GET.get('oficina', '')
    
    # Obtener todas las oficinas únicas y su conteo de registros para el módulo de unificación por oficina
    oficinas_con_conteo = RescatePunto.objects.values('oficinaRepre').annotate(total=Count('idRescate')).exclude(oficinaRepre='').order_by('oficinaRepre')
    oficinas = [item['oficinaRepre'] for item in oficinas_con_conteo]
    
    # Agrupar puntos por puntoEstra y contar registros
    puntos_query = RescatePunto.objects.values('puntoEstra').annotate(total=Count('idRescate'))
    if oficina_filtro:
        puntos_query = puntos_query.filter(oficinaRepre=oficina_filtro)
    
    # Excluir puntos vacíos y ordenar por volumen (mayor a menor)
    puntos_query = puntos_query.exclude(puntoEstra='').order_by('-total')
    
    context = {
        'puntos': puntos_query,
        'oficinas': oficinas,
        'oficinas_con_conteo': oficinas_con_conteo,
        'oficina_seleccionada': oficina_filtro,
    }
    return render(request, 'dashboard/correccion.html', context)


@user_passes_test(lambda u: u.is_superuser)
def ejecutar_correccion(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            valores_origen = data.get('valores_origen', [])
            valor_destino = data.get('valor_destino', '').strip()
            oficina = data.get('oficina', '')
            
            if not valores_origen or not valor_destino:
                return JsonResponse({'success': False, 'error': 'Faltan parámetros requeridos.'}, status=400)
                
            # Construir filtro base
            queryset = RescatePunto.objects.filter(puntoEstra__in=valores_origen)
            if oficina:
                queryset = queryset.filter(oficinaRepre=oficina)
                
            # Al hacer update directo en base de datos, PostgreSQL realiza el cambio en milisegundos 
            # sin importar si son 5 o miles de registros, sin sobrecargar la memoria de Python
            cantidad_actualizada = queryset.update(puntoEstra=valor_destino)
            
            return JsonResponse({
                'success': True,
                'afectados': cantidad_actualizada,
                'quedan_pendientes': False
            })
                
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)
            
    return JsonResponse({'success': False, 'error': 'Método no permitido.'}, status=405)


@user_passes_test(lambda u: u.is_superuser)
def ejecutar_unificacion_oficinas(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            puntos_origen = data.get('puntos_origen', [])
            oficinas_origen = data.get('oficinas_origen', [])
            oficina_destino = data.get('oficina_destino', '').strip()
            
            if not oficina_destino:
                return JsonResponse({'success': False, 'error': 'Falta indicar la oficina destino.'}, status=400)
                
            if puntos_origen:
                queryset = RescatePunto.objects.filter(puntoEstra__in=puntos_origen)
            elif oficinas_origen:
                queryset = RescatePunto.objects.filter(oficinaRepre__in=oficinas_origen)
            else:
                return JsonResponse({'success': False, 'error': 'Faltan elementos origen a modificar.'}, status=400)

            cantidad_actualizada = queryset.update(oficinaRepre=oficina_destino)
            
            return JsonResponse({
                'success': True,
                'afectados': cantidad_actualizada,
                'quedan_pendientes': False
            })
                
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)
            
    return JsonResponse({'success': False, 'error': 'Método no permitido.'}, status=405)



# def update_record(request, pk):
#     if request.user.is_authenticated:
#         registro = RescatePunto.objects.get(idRescate=pk)
#         form = addRegistro(request.POST or None, instance = registro)
#         if form.is_valid():
#             form.save()
#             messages.success(request, "El registro ha sido modificado")
#             redirect('dashboard')
#         return render(request, 'dashboard/editarDato.html', {'form' : form})
#     else: 
#         messages.success(request, "Necesitas ingresar para poder modificar la informacion")
#         return redirect('')

def _reordenar_bloques_mex():
    """Normaliza el campo orden (1, 2, 3...) de ConfigColumnaMex de forma consecutiva."""
    bloques = list(ConfigColumnaMex.objects.all().order_by("orden", "id"))
    for idx, bloque in enumerate(bloques, start=1):
        if bloque.orden != idx:
            ConfigColumnaMex.objects.filter(pk=bloque.pk).update(orden=idx)


def _parse_excel_date(val):
    """Convierte el valor de una celda de Excel en un objeto date, o retorna None si no es fecha."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if isinstance(val, (int, float)):
        # Serial de fecha de Excel (ej. 45566 -> 2024-10-01)
        if 30000 <= int(val) <= 70000:
            return (datetime(1899, 12, 30) + timedelta(days=int(val))).date()
        return None
    if isinstance(val, str):
        texto = val.strip()
        if not texto:
            return None
        if texto.isdigit() and 30000 <= int(texto) <= 70000:
            return (datetime(1899, 12, 30) + timedelta(days=int(texto))).date()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y"):
            try:
                return datetime.strptime(texto.split(" ")[0], fmt).date()
            except ValueError:
                continue
    return None


def _parse_int_cell(val):
    """Convierte el valor numérico de una celda en entero >= 0; celdas vacías o inválidas devuelven 0."""
    if val is None or isinstance(val, bool):
        return 0
    if isinstance(val, (int, float)):
        try:
            return max(0, int(round(val)))
        except (ValueError, TypeError):
            return 0
    texto = str(val).strip().replace(",", "")
    if not texto or texto.startswith("#"):
        return 0
    try:
        return max(0, int(round(float(texto))))
    except (ValueError, TypeError):
        return 0


def _obtener_pais_mexico():
    """Obtiene o crea el registro de MÉXICO en el catálogo Paises."""
    pais = (
        Paises.objects.filter(iso3__iexact="MEX").first()
        or Paises.objects.filter(nombre_pais__iexact="MÉXICO").first()
        or Paises.objects.filter(nombre_pais__iexact="MEXICO").first()
        or Paises.objects.filter(nombre_pais__icontains="MEXIC").first()
    )
    if not pais:
        ultimo = Paises.objects.order_by("-idPais").first()
        nuevo_id = (ultimo.idPais + 1) if ultimo else 1
        pais = Paises.objects.create(idPais=nuevo_id, nombre_pais="MÉXICO", iso3="MEX")
    return pais


@login_required
@user_passes_test(lambda u: u.is_superuser)
def mexicanos(request):
    user_profile = getattr(request.user, "usuarioL", None)
    userDataI = [user_profile] if user_profile else []

    _reordenar_bloques_mex()
    configs = list(
        ConfigColumnaMex.objects.select_related("puntoInternación").order_by("orden", "id")
    )

    # Calcular las letras de columnas de Excel para cada bloque de 4 (asumiendo inicio de fecha en B -> datos desde C=3)
    col_base = 3  # Columna C por defecto
    for idx, cfg in enumerate(configs):
        c_start = col_base + (idx * 4)
        cfg.col_h = get_column_letter(c_start)
        cfg.col_ninos = get_column_letter(c_start + 1)
        cfg.col_m = get_column_letter(c_start + 2)
        cfg.col_ninas = get_column_letter(c_start + 3)
        cfg.rango_cols = f"{cfg.col_h} - {cfg.col_ninas}"

    oficinas_choices = [o[0] for o in types_ORS]
    puntos_internacion = PuntosInternacion.objects.all().order_by("estadoPunto", "nombrePunto")

    # Resumen de la carga actual en RegistroMex
    totales_globales = RegistroMex.objects.aggregate(
        total_registros=Count("id"),
        fecha_min=Min("fecha"),
        fecha_max=Max("fecha"),
        sum_hombres=Sum("hombres"),
        sum_mujeres=Sum("mujeres"),
        sum_ninos=Sum("ninos"),
        sum_ninas=Sum("ninas"),
        sum_total=Sum("total"),
    )

    resumen_por_oficina = (
        RegistroMex.objects.values("oficina", "puntoInternación__nombrePunto")
        .annotate(
            registros=Count("id"),
            hombres=Sum("hombres"),
            ninos=Sum("ninos"),
            mujeres=Sum("mujeres"),
            ninas=Sum("ninas"),
            total=Sum("total"),
        )
        .order_by("oficina", "puntoInternación__nombrePunto")
    )

    ultimos_registros = (
        RegistroMex.objects.select_related("puntoInternación", "nacionalidad")
        .order_by("-fecha", "oficina")[:150]
    )

    data = {
        "usuario": userDataI,
        "configs": configs,
        "oficinas_choices": oficinas_choices,
        "puntos_internacion": puntos_internacion,
        "totales_globales": totales_globales,
        "resumen_por_oficina": resumen_por_oficina,
        "ultimos_registros": ultimos_registros,
    }
    return render(request, "dashboard/mexicanos.html", context=data)


@login_required
@user_passes_test(lambda u: u.is_superuser)
@require_POST
def mexicanos_config_agregar(request):
    oficina = (request.POST.get("oficina") or "").strip()
    punto_id = (request.POST.get("puntoInternacion") or "").strip()
    posicion = (request.POST.get("orden") or "").strip()

    if not oficina:
        messages.error(request, "Debes seleccionar una Oficina de Representación.")
        return redirect("mexicanos")

    punto_obj = None
    if punto_id and punto_id.isdigit():
        punto_obj = PuntosInternacion.objects.filter(pk=int(punto_id)).first()

    total_actual = ConfigColumnaMex.objects.count()
    if posicion and posicion.isdigit():
        orden_destino = max(1, min(int(posicion), total_actual + 1))
        # Desplazar los bloques siguientes
        for b in ConfigColumnaMex.objects.filter(orden__gte=orden_destino).order_by("-orden"):
            ConfigColumnaMex.objects.filter(pk=b.pk).update(orden=b.orden + 1)
    else:
        orden_destino = total_actual + 1

    ConfigColumnaMex.objects.create(
        orden=orden_destino,
        oficina=oficina,
        puntoInternación=punto_obj,
        activo=True,
    )
    _reordenar_bloques_mex()
    messages.success(request, f"Bloque #{orden_destino} ({oficina}) agregado correctamente.")
    return redirect("mexicanos")


@login_required
@user_passes_test(lambda u: u.is_superuser)
@require_POST
def mexicanos_config_editar(request, pk):
    bloque = get_object_or_404(ConfigColumnaMex, pk=pk)
    oficina = (request.POST.get("oficina") or "").strip()
    punto_id = (request.POST.get("puntoInternacion") or "").strip()

    if not oficina:
        messages.error(request, "La oficina no puede estar vacía.")
        return redirect("mexicanos")

    punto_obj = None
    if punto_id and punto_id.isdigit():
        punto_obj = PuntosInternacion.objects.filter(pk=int(punto_id)).first()

    bloque.oficina = oficina
    bloque.puntoInternación = punto_obj
    bloque.save()
    messages.success(request, f"Bloque #{bloque.orden} actualizado correctamente.")
    return redirect("mexicanos")


@login_required
@user_passes_test(lambda u: u.is_superuser)
@require_POST
def mexicanos_config_eliminar(request, pk):
    bloque = get_object_or_404(ConfigColumnaMex, pk=pk)
    nombre_ofi = bloque.oficina
    bloque.delete()
    _reordenar_bloques_mex()
    messages.success(request, f"Bloque '{nombre_ofi}' eliminado y columnas reordenadas.")
    return redirect("mexicanos")


@login_required
@user_passes_test(lambda u: u.is_superuser)
@require_POST
def mexicanos_config_mover(request, pk):
    bloque = get_object_or_404(ConfigColumnaMex, pk=pk)
    direccion = request.POST.get("direccion", "")
    _reordenar_bloques_mex()
    bloque.refresh_from_db()

    if direccion == "up" and bloque.orden > 1:
        anterior = ConfigColumnaMex.objects.filter(orden=bloque.orden - 1).first()
        if anterior:
            anterior.orden, bloque.orden = bloque.orden, anterior.orden
            anterior.save()
            bloque.save()
    elif direccion == "down":
        siguiente = ConfigColumnaMex.objects.filter(orden=bloque.orden + 1).first()
        if siguiente:
            siguiente.orden, bloque.orden = bloque.orden, siguiente.orden
            siguiente.save()
            bloque.save()

    _reordenar_bloques_mex()
    return redirect("mexicanos")


@login_required
@user_passes_test(lambda u: u.is_superuser)
@require_POST
def mexicanos_cargar_excel(request):
    excel_file = request.FILES.get("archivo")
    celda_inicio = (request.POST.get("celda_inicio") or "B10").strip().upper()

    if not excel_file:
        messages.error(request, "Por favor selecciona un archivo Excel (.xlsx).")
        return redirect("mexicanos")

    extension = excel_file.name.split(".")[-1].lower() if "." in excel_file.name else ""
    if extension not in ("xlsx", "xlsm"):
        messages.error(request, "Formato de archivo inválido. Solo se permiten archivos .xlsx o .xlsm.")
        return redirect("mexicanos")

    configs = list(
        ConfigColumnaMex.objects.filter(activo=True)
        .select_related("puntoInternación")
        .order_by("orden", "id")
    )
    if not configs:
        messages.error(
            request,
            "Antes de subir el archivo debes configurar al menos un bloque de Oficina / Punto de Internación en el panel.",
        )
        return redirect("mexicanos")

    # Parsear coordenada inicial (ej. B10 -> col='B', row=10)
    match_celda = re.match(r"^([A-Z]+)(\d+)$", celda_inicio)
    if not match_celda:
        messages.error(
            request,
            f"La celda inicial '{celda_inicio}' no tiene un formato válido (ejemplo válido: B10).",
        )
        return redirect("mexicanos")

    col_letra, fila_str = match_celda.groups()
    col_fecha_idx = column_index_from_string(col_letra)
    fila_inicio = int(fila_str)

    try:
        wb = opxl.load_workbook(excel_file, data_only=True)
        ws = wb.worksheets[0]
    except Exception as e:
        messages.error(request, f"No fue posible abrir el archivo Excel: {e}")
        return redirect("mexicanos")

    # Si la celda indicada no tiene una fecha válida, intentar detectar automáticamente
    # hacia abajo en la misma columna la primera celda con fecha válida
    fecha_inicial = _parse_excel_date(ws.cell(row=fila_inicio, column=col_fecha_idx).value)
    if not fecha_inicial:
        for r_scan in range(1, min(ws.max_row + 1, 60)):
            posible_fecha = _parse_excel_date(ws.cell(row=r_scan, column=col_fecha_idx).value)
            if posible_fecha:
                fila_inicio = r_scan
                fecha_inicial = posible_fecha
                break

    if not fecha_inicial:
        messages.error(
            request,
            f"No se encontró una fecha válida en la celda {celda_inicio} ni en la columna {col_letra}. Verifica la celda de inicio.",
        )
        return redirect("mexicanos")

    pais_mexico = _obtener_pais_mexico()
    col_datos_inicio = col_fecha_idx + 1  # Si fecha está en B (2), datos empiezan en C (3)

    # Detectar si existe una columna cuyo encabezado en fila 4 o 5 sea "Total general" para omitir las últimas 4 columnas de totales
    col_total_general = None
    for c_scan in range(col_datos_inicio, ws.max_column + 1):
        h4 = str(ws.cell(row=4, column=c_scan).value or "").strip().lower()
        h5 = str(ws.cell(row=5, column=c_scan).value or "").strip().lower()
        if "total general" in h4 or "total general" in h5:
            col_total_general = c_scan
            break

    nuevos_registros = []
    registros_omitidos_cero = 0
    filas_procesadas = 0
    fecha_vigente = fecha_inicial

    for row_idx in range(fila_inicio, ws.max_row + 1):
        raw_date_cell = ws.cell(row=row_idx, column=col_fecha_idx).value

        # Si la celda de fecha dice "Total", detener o saltar fila de totales
        if isinstance(raw_date_cell, str) and "total" in raw_date_cell.lower():
            continue

        parsed_date = _parse_excel_date(raw_date_cell)
        if parsed_date:
            fecha_vigente = parsed_date

        # Verificar si la fila tiene algún dato en los bloques configurados
        fila_tiene_valores = False
        registros_fila = []

        for idx, cfg in enumerate(configs):
            c_start = col_datos_inicio + (idx * 4)

            # Si llegamos al bloque de las últimas 4 columnas de "Total general", lo omitimos
            if col_total_general and c_start >= col_total_general:
                break
            if c_start + 3 > ws.max_column:
                break

            v_h = ws.cell(row=row_idx, column=c_start).value
            v_ninos = ws.cell(row=row_idx, column=c_start + 1).value
            v_m = ws.cell(row=row_idx, column=c_start + 2).value
            v_ninas = ws.cell(row=row_idx, column=c_start + 3).value

            if any(v is not None and str(v).strip() != "" for v in (v_h, v_ninos, v_m, v_ninas)):
                fila_tiene_valores = True

            hombres = _parse_int_cell(v_h)
            ninos = _parse_int_cell(v_ninos)
            mujeres = _parse_int_cell(v_m)
            ninas = _parse_int_cell(v_ninas)
            total = hombres + mujeres + ninos + ninas

            # Omitir registros donde las 4 columnas tengan 0 para no llenar la BD de ceros
            if total == 0:
                if fila_tiene_valores or parsed_date:
                    registros_omitidos_cero += 1
                continue

            registros_fila.append(
                RegistroMex(
                    fecha=fecha_vigente,
                    oficina=cfg.oficina,
                    puntoInternación=cfg.puntoInternación,
                    nacionalidad=pais_mexico,
                    hombres=hombres,
                    mujeres=mujeres,
                    ninos=ninos,
                    ninas=ninas,
                    total=total,
                )
            )

        if parsed_date or fila_tiene_valores:
            filas_procesadas += 1
            nuevos_registros.extend(registros_fila)

    if not nuevos_registros and filas_procesadas == 0:
        messages.warning(
            request,
            "No se encontraron filas con datos numéricos mayores a 0 a partir de la celda indicada.",
        )
        return redirect("mexicanos")

    # Punto 3: Borrar toda la información previa y guardar la nueva carga dentro de una transacción atómica
    with transaction.atomic():
        eliminados, _ = RegistroMex.objects.all().delete()
        RegistroMex.objects.bulk_create(nuevos_registros, batch_size=2000)

    messages.success(
        request,
        f"Carga completada: Se eliminaron {eliminados} registros anteriores y se guardaron {len(nuevos_registros)} nuevos registros "
        f"({filas_procesadas} fechas procesadas, {registros_omitidos_cero} bloques en cero omitidos).",
    )
    return redirect("mexicanos")


@login_required
def rescates_resumen(request):
    """Vista principal de Resumen y Gráficas de Rescates por Oficina."""
    user_profile = getattr(request.user, 'usuarioL', None)
    userDataI = [user_profile] if user_profile else []
    hoy_iso = date.today().strftime('%Y-%m-%d')
    context = {
        'usuario': userDataI,
        'fecha_hoy': hoy_iso,
        'es_superuser': request.user.is_superuser,
    }
    return render(request, 'dashboard/rescates_resumen.html', context)


@login_required
def api_rescates_resumen(request):
    """Endpoint JSON asíncrono con el desglose de RescatePunto por oficina (y total para superuser)."""
    fecha_inicio_str = (request.GET.get('fecha_inicio') or '').strip()
    fecha_fin_str = (request.GET.get('fecha_fin') or '').strip()

    if not fecha_inicio_str or not fecha_fin_str:
        return JsonResponse(
            {'error': 'Debes proporcionar fecha_inicio y fecha_fin.'},
            status=400,
        )

    try:
        fecha_inicio = datetime.strptime(fecha_inicio_str, '%Y-%m-%d').date()
        fecha_fin = datetime.strptime(fecha_fin_str, '%Y-%m-%d').date()
    except ValueError:
        return JsonResponse(
            {'error': 'Formato de fecha inválido. Usa YYYY-MM-DD.'},
            status=400,
        )

    if fecha_inicio > fecha_fin:
        return JsonResponse(
            {'error': 'La fecha de inicio no puede ser mayor a la fecha de fin.'},
            status=400,
        )

    dias = (fecha_fin - fecha_inicio).days + 1
    array_fechas = [
        (fecha_inicio + timedelta(days=d)).strftime('%d-%m-%y')
        for d in range(dias)
    ]

    qs = RescatePunto.objects.filter(fecha__in=array_fechas)

    if not request.user.is_superuser:
        user_profile = getattr(request.user, 'usuarioL', None)
        oficina_usuario = user_profile.oficinaR if user_profile else None
        if not oficina_usuario:
            return JsonResponse({
                'es_superuser': False,
                'fecha_inicio': fecha_inicio_str,
                'fecha_fin': fecha_fin_str,
                'totales': None,
                'oficinas': [],
            })
        qs = qs.filter(oficinaRepre=oficina_usuario)

    recibidos_q = Q(puntoEstra__icontains='/RECEPCIÓN') | Q(puntoEstra__icontains='/RECEPCION')

    # Conteo de reincidentes por oficina usando mapa_mv_reincidencia_rescates
    reincidentes_por_oficina = {}
    oficina_sql_filter = ""
    sql_params = [array_fechas]
    if not request.user.is_superuser:
        oficina_sql_filter = ' AND r."oficinaRepre" = %s'
        sql_params.append(oficina_usuario)

    try:
        with connection.cursor() as cur:
            cur.execute(
                f"""
                SELECT r."oficinaRepre", COUNT(DISTINCT r."idRescate")
                FROM usuario_rescatepunto r
                JOIN mapa_mv_reincidencia_rescates v
                  ON r.nombre = v.nombre AND r.apellidos = v.apellidos AND r.nacionalidad = v.nacionalidad
                WHERE r.fecha = ANY(%s){oficina_sql_filter}
                  AND (v.clasificacion = 'Reincidente' OR v.veces >= 2)
                GROUP BY r."oficinaRepre"
                """,
                sql_params,
            )
            reincidentes_por_oficina = {row[0]: int(row[1] or 0) for row in cur.fetchall()}
    except Exception:
        try:
            with connection.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT r."oficinaRepre", COUNT(DISTINCT r."idRescate")
                    FROM usuario_rescatepunto r
                    JOIN mapa_mv_reincidencia_rescates v
                      ON r.nombre = v.nombre AND r.apellidos = v.apellidos AND r.nacionalidad = v.nacionalidad
                    WHERE r.fecha = ANY(%s){oficina_sql_filter}
                    GROUP BY r."oficinaRepre"
                    """,
                    sql_params,
                )
                reincidentes_por_oficina = {row[0]: int(row[1] or 0) for row in cur.fetchall()}
        except Exception:
            reincidentes_por_oficina = {}

    agregados = (
        qs.values('oficinaRepre')
        .annotate(
            total=Count('idRescate'),
            puestos_disposicion=Count('idRescate', filter=Q(puestosADispo=True)),
            voluntarios=Count('idRescate', filter=Q(voluntarios=True)),
            recibidos=Count('idRescate', filter=recibidos_q),
            caravana=Count('idRescate', filter=Q(vehiculoAseg=True)),
            c_aeropuerto=Count('idRescate', filter=Q(aeropuerto=True)),
            c_carretero=Count('idRescate', filter=Q(carretero=True)),
            c_central=Count('idRescate', filter=Q(centralAutobus=True)),
            c_ferrocarril=Count('idRescate', filter=Q(ferrocarril=True)),
        )
        .order_by('oficinaRepre')
    )

    oficinas_res = []
    tot_prh = 0
    tot_puestos = 0
    tot_voluntarios = 0
    tot_recibidos = 0
    tot_caravana = 0
    tot_otros = 0
    tot_reincidentes = 0
    tot_primera_vez = 0
    tot_general = 0

    for row in agregados:
        oficina_key = row['oficinaRepre']
        total = row['total'] or 0
        puestos = row['puestos_disposicion'] or 0
        voluntarios = row['voluntarios'] or 0
        recibidos = row['recibidos'] or 0
        caravana = row['caravana'] or 0
        suma_prh_base = (
            (row['c_aeropuerto'] or 0)
            + (row['c_carretero'] or 0)
            + (row['c_central'] or 0)
            + (row['c_ferrocarril'] or 0)
        )
        prh = max(0, suma_prh_base - (recibidos + caravana))
        otros = max(0, total - (prh + puestos + voluntarios + recibidos + caravana))
        reincidentes = min(total, reincidentes_por_oficina.get(oficina_key, 0))
        primera_vez = max(0, total - reincidentes)

        oficinas_res.append({
            'oficina': oficina_key or 'Sin Oficina',
            'oficina_raw': oficina_key or '',
            'prh': prh,
            'puestos_disposicion': puestos,
            'voluntarios': voluntarios,
            'recibidos': recibidos,
            'caravana': caravana,
            'otros': otros,
            'reincidentes': reincidentes,
            'primera_vez': primera_vez,
            'total': total,
        })

        tot_prh += prh
        tot_puestos += puestos
        tot_voluntarios += voluntarios
        tot_recibidos += recibidos
        tot_caravana += caravana
        tot_otros += otros
        tot_reincidentes += reincidentes
        tot_primera_vez += primera_vez
        tot_general += total

    totales = None
    if request.user.is_superuser and oficinas_res:
        totales = {
            'oficina': 'Total Nacional',
            'oficina_raw': 'TODAS',
            'prh': tot_prh,
            'puestos_disposicion': tot_puestos,
            'voluntarios': tot_voluntarios,
            'recibidos': tot_recibidos,
            'caravana': tot_caravana,
            'otros': tot_otros,
            'reincidentes': tot_reincidentes,
            'primera_vez': tot_primera_vez,
            'total': tot_general,
        }

    return JsonResponse({
        'es_superuser': request.user.is_superuser,
        'fecha_inicio': fecha_inicio_str,
        'fecha_fin': fecha_fin_str,
        'totales': totales,
        'oficinas': oficinas_res,
    })


@login_required
def exportar_rescates_reincidencia(request):
    """Genera y descarga un Excel con registros de Primera Vez o Reincidentes en el periodo."""
    fecha_inicio_str = (request.GET.get('fecha_inicio') or '').strip()
    fecha_fin_str = (request.GET.get('fecha_fin') or '').strip()
    tipo = (request.GET.get('tipo') or 'primera_vez').strip().lower()
    oficina_param = (request.GET.get('oficina') or '').strip()

    if tipo not in ('primera_vez', 'reincidentes'):
        return HttpResponse('Tipo de exportación inválido.', status=400)

    try:
        fecha_inicio = datetime.strptime(fecha_inicio_str, '%Y-%m-%d').date()
        fecha_fin = datetime.strptime(fecha_fin_str, '%Y-%m-%d').date()
    except ValueError:
        return HttpResponse('Formato de fecha inválido.', status=400)

    if fecha_inicio > fecha_fin:
        return HttpResponse('La fecha de inicio no puede ser mayor a la fecha de fin.', status=400)

    dias = (fecha_fin - fecha_inicio).days + 1
    array_fechas = [
        (fecha_inicio + timedelta(days=d)).strftime('%d-%m-%y')
        for d in range(dias)
    ]

    oficina_filtro = None
    if not request.user.is_superuser:
        user_profile = getattr(request.user, 'usuarioL', None)
        oficina_filtro = user_profile.oficinaR if user_profile else ''
        if not oficina_filtro:
            return HttpResponse('Tu usuario no tiene oficina asignada.', status=403)
    elif oficina_param and oficina_param != 'TODAS':
        oficina_filtro = oficina_param

    # Obtener IDs reincidentes desde mapa_mv_reincidencia_rescates
    reincidentes_ids = set()
    oficina_sql = ""
    sql_params = [array_fechas]
    if oficina_filtro is not None:
        oficina_sql = ' AND r."oficinaRepre" = %s'
        sql_params.append(oficina_filtro)

    try:
        with connection.cursor() as cur:
            cur.execute(
                f"""
                SELECT DISTINCT r."idRescate"
                FROM usuario_rescatepunto r
                JOIN mapa_mv_reincidencia_rescates v
                  ON r.nombre = v.nombre AND r.apellidos = v.apellidos AND r.nacionalidad = v.nacionalidad
                WHERE r.fecha = ANY(%s){oficina_sql}
                  AND (v.clasificacion = 'Reincidente' OR v.veces >= 2)
                """,
                sql_params,
            )
            reincidentes_ids = {row[0] for row in cur.fetchall()}
    except Exception:
        try:
            with connection.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT DISTINCT r."idRescate"
                    FROM usuario_rescatepunto r
                    JOIN mapa_mv_reincidencia_rescates v
                      ON r.nombre = v.nombre AND r.apellidos = v.apellidos AND r.nacionalidad = v.nacionalidad
                    WHERE r.fecha = ANY(%s){oficina_sql}
                    """,
                    sql_params,
                )
                reincidentes_ids = {row[0] for row in cur.fetchall()}
        except Exception:
            reincidentes_ids = set()

    qs = RescatePunto.objects.filter(fecha__in=array_fechas)
    if oficina_filtro is not None:
        qs = qs.filter(oficinaRepre=oficina_filtro)

    if tipo == 'reincidentes':
        qs = qs.filter(idRescate__in=reincidentes_ids)
    else:
        qs = qs.exclude(idRescate__in=reincidentes_ids)

    qs = qs.order_by('oficinaRepre', 'fecha', 'hora', 'idRescate')

    wb = opxl.Workbook()
    ws = wb.active
    ws.title = 'Reincidentes' if tipo == 'reincidentes' else 'Primera Vez'

    headers = [
        'ID Rescate', 'Oficina', 'Fecha', 'Hora', 'Punto Estratégico',
        'Municipio', 'Nacionalidad', 'ISO3', 'Nombre', 'Apellidos',
        'No. Identidad', 'Aeropuerto', 'Carretero', 'Central Autobús',
        'Ferrocarril', 'Vehículo Asegurado', 'Puestos a Disposición',
        'Voluntarios', 'Otro', 'Clasificación'
    ]
    ws.append(headers)

    etiqueta_tipo = 'Reincidente' if tipo == 'reincidentes' else 'Primera vez'
    for r in qs.iterator(chunk_size=1000):
        ws.append([
            r.idRescate,
            r.oficinaRepre,
            r.fecha,
            r.hora,
            r.puntoEstra,
            r.municipio,
            r.nacionalidad,
            r.iso3,
            r.nombre,
            r.apellidos,
            r.noIdentidad,
            'Sí' if r.aeropuerto else 'No',
            'Sí' if r.carretero else 'No',
            'Sí' if r.centralAutobus else 'No',
            'Sí' if r.ferrocarril else 'No',
            'Sí' if r.vehiculoAseg else 'No',
            'Sí' if r.puestosADispo else 'No',
            'Sí' if r.voluntarios else 'No',
            'Sí' if r.otro else 'No',
            etiqueta_tipo,
        ])

    oficina_slug = re.sub(r'[^A-Za-z0-9_-]+', '_', oficina_filtro or 'NACIONAL')
    filename = f'rescates_{tipo}_{oficina_slug}_{fecha_inicio_str}_al_{fecha_fin_str}.xlsx'

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    wb.save(response)
    return response

