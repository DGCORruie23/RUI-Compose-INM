from django.shortcuts import render
from django.http import JsonResponse, HttpResponse
from django.db import connection
from django.db.models import Count, Q
from django.db.models.functions import Upper, Trim
from django.template.loader import get_template
from django.contrib.auth.decorators import login_required
from collections import Counter
from django.views.decorators.csrf import csrf_exempt

from usuarioL.models import usuarioL
from usuario.models import RescatePunto, EstadoFuerza, PuntosInternacion, Municipios, Paises, Usuario, Inadmitido

from openpyxl import Workbook
from openpyxl import load_workbook


from weasyprint import HTML
from datetime import *
import os

ors_str = [
    "AGUASCALIENTES",
    "BAJA CALIFORNIA",
    "BAJA CALIFORNIA SUR",
    "CAMPECHE",
    "COAHUILA",
    "COLIMA",
    "CHIHUAHUA",
    "CDMX",
    "DURANGO",
    "GUANAJUATO",
    "GUERRERO",
    "HIDALGO",
    "JALISCO",
    "EDOMEX",
    "MICHOACÁN",
    "MORELOS",
    "NAYARIT",
    "NUEVO LEÓN",
    "OAXACA",
    "PUEBLA",
    "QUERÉTARO",
    "QUINTANA ROO",
    "SAN LUIS POTOSÍ",
    "SINALOA",
    "SONORA",
    "TABASCO",
    "TAMAULIPAS",
    "TLAXCALA",
    "VERACRUZ",
    "YUCATÁN",
    "ZACATECAS",
        ]
# Create your views here.
@login_required
def estadistica(request):
    if request.method == 'GET':
        user_profile = getattr(request.user, 'usuarioL', None)
        userDataI = [user_profile] if user_profile else []
        hoy_iso = date.today().isoformat()
        contex = {
            'hoy': hoy_iso,
            'fecha_hoy': hoy_iso,
            'usuario': userDataI,
            'es_superuser': request.user.is_superuser,
        }
        return render(request, "estadistica/resumen.html", contex)
    
@login_required
def busqueda(request):
    if request.method == 'GET':
        contex = {
            'hoy': date.today().isoformat(),
        }
        return render(request, "estadistica/buscar.html", contex)
    
@login_required
def reincidencia(request):
    if request.method == 'GET':
        return render(request, "estadistica/reincidentes.html")
    
@login_required
def reincidentes_xdia_ajax(request):
    if request.method == 'GET' and request.META.get('HTTP_X_REQUESTED_WITH') == 'XMLHttpRequest':

        fecha = request.GET.get('fecha', '')

        # Convertir el formato de llegada a formato de hora
        try:
            fechaIN = datetime.strptime(f"{fecha}", "%Y-%m-%d")
        except ValueError:
            return JsonResponse({'error': 'Formato de fecha inválido'}, status=400)

        array_fechasDia = [(fechaIN + timedelta(days=d)).strftime("%d-%m-%y") for d in range((fechaIN - fechaIN).days + 1)]

        # Rescates por dia de las OR sin chiapas y tabasco (NOTA: tabasco no se excluye en original, solo chiapas)
        rescates_por_dia = RescatePunto.objects.filter(fecha__in= array_fechasDia).exclude(oficinaRepre__in=["CHIAPAS"]) \
            .values('nombre', 'apellidos', 'iso3', 'puntoEstra', 'oficinaRepre', 'fecha', 'sexo', 'fechaNacimiento') \
            .order_by('iso3')

        datosORs = list(rescates_por_dia)

        # Rescates por dia de la OR CHIS
        rescates_por_dia_CHIS = RescatePunto.objects.filter(fecha__in=array_fechasDia, oficinaRepre="CHIAPAS") \
            .values('nombre', 'apellidos', 'iso3', 'puntoEstra', 'oficinaRepre', 'fecha', 'sexo', 'fechaNacimiento') \
            .order_by('iso3')
        
        datosCHIS = list(rescates_por_dia_CHIS)
        total_dia = len(datosORs) + len(datosCHIS)

        # OPTIMIZACION: Extraer solo los nombres, apellidos e iso3 de las personas rescatadas HOY
        # para no tener que buscar duplicados sobre toda la base de datos completa.
        personas_hoy = set()
        for dato in datosORs + datosCHIS:
            # Utilizamos los campos exactos con los que haremos match
            personas_hoy.add((dato['nombre'], dato['apellidos'], dato['iso3']))

        valores_duplicados1year = {}
        
        if personas_hoy:
            # Crear predicados OR para filtrar sólo a este pequeño grupo de personas
            from django.db.models import Q
            query = Q()
            for nombre, apellidos, iso3 in personas_hoy:
                query |= Q(nombre=nombre, apellidos=apellidos, iso3=iso3)

            # Buscar coincidencias exactas y contar cuántas veces han sido rescatadas
            # sólo evaluamos a las personas del día actual
            valores_duplicados = RescatePunto.objects.filter(query) \
                .values('nombre', 'apellidos', 'iso3') \
                .annotate(veces=Count('idRescate')) \
                .filter(veces__gt=1)

            for valor in valores_duplicados:
                valores_duplicados1year[(valor['nombre'], valor['apellidos'], valor['iso3'])] = valor['veces']

        reincidentesOR = []
        rescatesNuevos = []
        
        # Procesamiento unificado de las ORs y Chiapas
        for dato in datosORs + datosCHIS:
            clave = (dato['nombre'], dato['apellidos'], dato['iso3'])
            # Las veces que el ORM encontró coincidencia histórica
            veces = valores_duplicados1year.get(clave, 0)
            
            if veces > 1:
                # Si tiene más de 1 rescate en el histórico, es reincidente
                reincidentesOR.append({**dato, 'veces': veces})
            else:
                # Es primera vez o los datos no empatan (0 o 1 rescate)
                rescatesNuevos.append({**dato, 'veces': 0})

        conteo = len(reincidentesOR)
        
        data = [
            {
                'fecha': fecha,
                'reincidentesOR': reincidentesOR,
                'total_r': total_dia,
                'conteo': conteo,
                'rescatesNuevos': rescatesNuevos,
            }
        ]
        return JsonResponse({'data': data}, safe=False)
    
    return JsonResponse({'error': 'Petición inválida'}, status=400)
    
@login_required
def reincidentes_xfechas_ajax(request):
    if request.method == 'GET' and request.META.get('HTTP_X_REQUESTED_WITH') == 'XMLHttpRequest':

        fecha1 = request.GET.get('fechaI', '')
        fecha2 = request.GET.get('fechaF', '')

        # Convertir el formato de llegada a formato de hora
        fechaIN = datetime.strptime(f"{fecha1}", "%Y-%m-%d")
        fechaFIN = datetime.strptime(f"{fecha2}", "%Y-%m-%d")

        fechas = f"{fecha1}--{fecha2}"

         # Descomentar para una fecha especifica
        array_fechasDia = [(fechaIN + timedelta(days=d)).strftime("%d-%m-%y") for d in range((fechaFIN - fechaIN).days + 1)]

        # Rescates por dia de las OR sin chiapas y tabasco
        rescates_por_dia = RescatePunto.objects.filter(fecha__in= array_fechasDia) \
            .values('nombre', 'apellidos', 'nacionalidad', 'puntoEstra', 'oficinaRepre', 'fecha', 'sexo', 'fechaNacimiento', 'numFamilia') \
            .order_by('nacionalidad')

        datosORs = list(rescates_por_dia)

        # # Rescates por dia de la OR CHIS
        # rescates_por_dia_CHIS = RescatePunto.objects.filter(fecha__in=array_fechasDia, oficinaRepre="CHIAPAS") \
        #     .values('nombre', 'apellidos', 'nacionalidad', 'puntoEstra', 'oficinaRepre', 'fecha', 'sexo', 'fechaNacimiento', 'numFamilia') \
        #     .order_by('nacionalidad')
        
        # total_dia = rescates_por_dia.count() + rescates_por_dia_CHIS.count()
        total_dia = rescates_por_dia.count()

        # datosCHIS = list(rescates_por_dia_CHIS)

    # Valores duplicados normalizados con UPPER(TRIM(...)) igual que mapa_mv_reincidencia_rescates
        valores_duplicados = RescatePunto.objects.annotate(
            nombre_norm=Upper(Trim('nombre')),
            apellidos_norm=Upper(Trim('apellidos')),
            nacionalidad_norm=Upper(Trim('nacionalidad')),
        ) \
            .values('nombre_norm', 'apellidos_norm', 'nacionalidad_norm') \
            .annotate(veces=Count('idRescate')) \
            .filter(veces__gt=1) \
            .order_by('-veces')
        
        # print(valores_duplicados.count())

        valores_duplicados1year = {
            (valor['nombre_norm'], valor['apellidos_norm'], valor['nacionalidad_norm']): valor['veces']
            for valor in valores_duplicados
        }

        # Comparar cada entrada de datos1 con valores_unicos y obtener el valor de veces si existe
        reincidentesOR = []
        rescatesNuevos = []
        for dato in datosORs:
            clave = (
                (dato['nombre'] or '').strip().upper(),
                (dato['apellidos'] or '').strip().upper(),
                (dato['nacionalidad'] or '').strip().upper(),
            )
            veces = valores_duplicados1year.get(clave)  # Buscar en el diccionario
            if veces is not None:
                # print(veces)
                reincidentesOR.append({**dato, 'veces': veces})
            else:
                rescatesNuevos.append({**dato, 'veces': 0})
            # else:
            #     reincidentesOR.append({**dato, 'veces': 1})  # Si no existe, agregar 'veces': 0 o lo que prefieras

        # # Comparar cada entrada de datos1 con valores_unicos y obtener el valor de veces si existe
        # for dato in datosCHIS:
        #     clave = (dato['nombre'], dato['apellidos'], dato['nacionalidad'])
        #     veces = valores_duplicados1year.get(clave)  # Buscar en el diccionario
        #     if veces is not None:
        #         # print(veces)
        #         reincidentesOR.append({**dato, 'veces': veces + 1})
        #     else:
        #         reincidentesOR.append({**dato, 'veces': 1})  # Si no existe, agregar 'veces': 0 o lo que prefieras

        conteo = len(reincidentesOR)
        # # Crear el archivo Excel
        # ruta_archivo_excel = os.path.join(os.getcwd(), f'reincidetes_{fechaIN.day:02}_{fechaIN.month:02}_Pais.xlsx')
        
        # print(conteo)

        data = [
            {
                'fecha': fechas,
                'reincidentesOR': reincidentesOR,
                'conteo': conteo,
                'total_r1': total_dia,
                'rescatesNuevos1': rescatesNuevos,
            }
        ]
        return JsonResponse({'data': data}, safe=False)
    
    return JsonResponse({'error': 'Petición inválida'}, status=400)
  

@login_required
def buscar_reincidente_ajax(request):
    if request.method == 'GET' and request.META.get('HTTP_X_REQUESTED_WITH') == 'XMLHttpRequest':
        nombre = request.GET.get('nombre', '')
        apellidos = request.GET.get('apellidos', '')
        nacionalidad = request.GET.get('nacionalidad', '')

        rescates = RescatePunto.objects.all()

        rescates = rescates.filter(nombre__icontains=nombre, apellidos__icontains=apellidos, nacionalidad__icontains=nacionalidad)

        # datetime.strptime(f"{rescate.fecha}", "%Y-%m-%d")

        data = [
            {
                'No': indice,
                'fecha': rescate.fecha,
                'oficina': rescate.oficinaRepre,
                'punto': rescate.puntoEstra,
                'nombre': rescate.nombre,
                'apellidos': rescate.apellidos,
                'nacionalidad': rescate.nacionalidad,
            }
            for indice , rescate in enumerate(rescates, start=1)
        ]
        return JsonResponse({'data': data}, safe=False)
    
    return JsonResponse({'error': 'Petición inválida'}, status=400)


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
    return render(request, 'estadistica/resumen.html', context)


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

    # Desglose de PRH por oficina y puntoEstra
    prh_q = (
        (Q(aeropuerto=True) | Q(carretero=True) | Q(centralAutobus=True) | Q(ferrocarril=True))
        & ~recibidos_q
        & Q(vehiculoAseg=False)
    )
    prh_detalle_por_oficina = {}
    for p_row in (
        qs.filter(prh_q)
        .values('oficinaRepre', 'puntoEstra')
        .annotate(total=Count('idRescate'))
        .order_by('oficinaRepre', '-total', 'puntoEstra')
    ):
        of_key = p_row['oficinaRepre']
        prh_detalle_por_oficina.setdefault(of_key, []).append({
            'punto': (p_row['puntoEstra'] or '').strip() or 'Sin especificar',
            'total': int(p_row['total'] or 0),
        })

    # Agrupación temporal automática para gráficas de línea según extensión del periodo
    MESES_ES = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
    if dias <= 45:
        granularidad_label = 'Por día'
    elif dias <= 180:
        granularidad_label = 'Por semana'
    else:
        granularidad_label = 'Por mes'

    bucket_keys = []
    bucket_labels = []
    fecha_str_to_bucket_idx = {}
    bucket_key_to_idx = {}

    for d in range(dias):
        dt = fecha_inicio + timedelta(days=d)
        f_str = dt.strftime('%d-%m-%y')
        if dias <= 45:
            b_key = dt.strftime('%Y-%m-%d')
            b_label = dt.strftime('%d/%m/%y')
        elif dias <= 180:
            lunes = dt - timedelta(days=dt.weekday())
            b_key = lunes.strftime('%Y-%m-%d')
            b_label = f"Sem {lunes.strftime('%d/%m/%y')}"
        else:
            b_key = dt.strftime('%Y-%m')
            b_label = f"{MESES_ES[dt.month - 1]} {dt.year}"

        if b_key not in bucket_key_to_idx:
            bucket_key_to_idx[b_key] = len(bucket_keys)
            bucket_keys.append(b_key)
            bucket_labels.append(b_label)
        fecha_str_to_bucket_idx[f_str] = bucket_key_to_idx[b_key]

    num_buckets = len(bucket_keys)

    # Top 10 PRH por oficina (para filtrar la serie temporal por PRH)
    top10_prh_por_oficina = {
        of_k: [item['punto'] for item in lista[:10]]
        for of_k, lista in prh_detalle_por_oficina.items()
    }

    # Serie temporal por PRH (Top 10 por oficina)
    serie_prh_map = {}
    for s_row in (
        qs.filter(prh_q)
        .values('oficinaRepre', 'puntoEstra', 'fecha')
        .annotate(total=Count('idRescate'))
    ):
        of_k = s_row['oficinaRepre']
        punto = (s_row['puntoEstra'] or '').strip() or 'Sin especificar'
        if punto not in top10_prh_por_oficina.get(of_k, []):
            continue
        b_idx = fecha_str_to_bucket_idx.get(s_row['fecha'])
        if b_idx is None:
            continue
        of_dict = serie_prh_map.setdefault(of_k, {})
        arr = of_dict.get(punto)
        if arr is None:
            arr = [0] * num_buckets
            of_dict[punto] = arr
        arr[b_idx] += int(s_row['total'] or 0)

    # Serie temporal por Tipo de PRH por oficina
    TIPOS_PRH_DEF = [
        ('aeropuerto', 'Aeropuerto'),
        ('carretero', 'Carretero'),
        ('central_autobus', 'Central de Autobús'),
        ('ferrocarril', 'Ferrocarril'),
    ]
    serie_tipo_map = {}
    for t_row in (
        qs.filter(prh_q)
        .values('oficinaRepre', 'fecha')
        .annotate(
            aeropuerto=Count('idRescate', filter=Q(aeropuerto=True)),
            carretero=Count('idRescate', filter=Q(carretero=True)),
            central_autobus=Count('idRescate', filter=Q(centralAutobus=True)),
            ferrocarril=Count('idRescate', filter=Q(ferrocarril=True)),
        )
    ):
        of_k = t_row['oficinaRepre']
        b_idx = fecha_str_to_bucket_idx.get(t_row['fecha'])
        if b_idx is None:
            continue
        of_tipos = serie_tipo_map.setdefault(
            of_k, {k: [0] * num_buckets for k, _ in TIPOS_PRH_DEF}
        )
        for k, _ in TIPOS_PRH_DEF:
            of_tipos[k][b_idx] += int(t_row[k] or 0)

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
                  ON UPPER(TRIM(r.nombre)) = v.nombre AND UPPER(TRIM(r.apellidos)) = v.apellidos AND UPPER(TRIM(r.nacionalidad)) = v.nacionalidad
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
                      ON UPPER(TRIM(r.nombre)) = v.nombre AND UPPER(TRIM(r.apellidos)) = v.apellidos AND UPPER(TRIM(r.nacionalidad)) = v.nacionalidad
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
            prh_real=Count('idRescate', filter=prh_q),
            puestos_disposicion=Count('idRescate', filter=Q(puestosADispo=True)),
            voluntarios=Count('idRescate', filter=Q(voluntarios=True)),
            recibidos=Count('idRescate', filter=recibidos_q),
            caravana=Count('idRescate', filter=Q(vehiculoAseg=True)),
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
        prh = row['prh_real'] or 0
        otros = max(0, total - (prh + puestos + voluntarios + recibidos + caravana))
        reincidentes = min(total, reincidentes_por_oficina.get(oficina_key, 0))
        primera_vez = max(0, total - reincidentes)

        of_prh_series = []
        of_prh_dict = serie_prh_map.get(oficina_key, {})
        for punto_nom in top10_prh_por_oficina.get(oficina_key, []):
            vals = of_prh_dict.get(punto_nom, [0] * num_buckets)
            of_prh_series.append({
                'label': punto_nom,
                'total': sum(vals),
                'values': vals,
            })

        of_tipo_series = []
        of_tipo_dict = serie_tipo_map.get(oficina_key, {})
        for k, label_t in TIPOS_PRH_DEF:
            vals = of_tipo_dict.get(k, [0] * num_buckets)
            tot_t = sum(vals)
            if tot_t > 0:
                of_tipo_series.append({
                    'label': label_t,
                    'total': tot_t,
                    'values': vals,
                })

        oficinas_res.append({
            'oficina': oficina_key or 'Sin Oficina',
            'oficina_raw': oficina_key or '',
            'prh': prh,
            'prh_detalle': prh_detalle_por_oficina.get(oficina_key, []),
            'serie_prh': of_prh_series,
            'serie_tipo_prh': of_tipo_series,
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
        prh_tipos_agg = qs.filter(prh_q).aggregate(
            c_aeropuerto=Count('idRescate', filter=Q(aeropuerto=True)),
            c_carretero=Count('idRescate', filter=Q(carretero=True, aeropuerto=False)),
            c_central_autobus=Count('idRescate', filter=Q(centralAutobus=True, aeropuerto=False, carretero=False)),
            c_ferrocarril=Count('idRescate', filter=Q(ferrocarril=True, aeropuerto=False, carretero=False, centralAutobus=False)),
        )
        prh_detalle_nacional = [
            {'punto': label, 'total': int(prh_tipos_agg.get(key) or 0)}
            for key, label in [
                ('c_aeropuerto', 'Aeropuerto'),
                ('c_carretero', 'Carretero'),
                ('c_central_autobus', 'Central de Autobús'),
                ('c_ferrocarril', 'Ferrocarril'),
            ]
            if (prh_tipos_agg.get(key) or 0) > 0
        ]
        prh_detalle_nacional.sort(key=lambda x: (-x['total'], x['punto']))

        # Serie temporal nacional por PRH (Top 10 nacional)
        top10_prh_nacional_rows = list(
            qs.filter(prh_q)
            .values('puntoEstra')
            .annotate(total=Count('idRescate'))
            .order_by('-total', 'puntoEstra')[:10]
        )
        top10_prh_nacional = [
            ((r['puntoEstra'] or '').strip() or 'Sin especificar')
            for r in top10_prh_nacional_rows
        ]
        serie_prh_nac_map = {p: [0] * num_buckets for p in top10_prh_nacional}
        for s_row in (
            qs.filter(prh_q)
            .values('puntoEstra', 'fecha')
            .annotate(total=Count('idRescate'))
        ):
            punto = (s_row['puntoEstra'] or '').strip() or 'Sin especificar'
            if punto not in serie_prh_nac_map:
                continue
            b_idx = fecha_str_to_bucket_idx.get(s_row['fecha'])
            if b_idx is not None:
                serie_prh_nac_map[punto][b_idx] += int(s_row['total'] or 0)

        serie_prh_nacional = [
            {
                'label': p,
                'total': sum(serie_prh_nac_map[p]),
                'values': serie_prh_nac_map[p],
            }
            for p in top10_prh_nacional
        ]

        # Serie temporal nacional por Tipo de PRH (suma de oficinas)
        serie_tipo_nac_map = {k: [0] * num_buckets for k, _ in TIPOS_PRH_DEF}
        for of_tipos in serie_tipo_map.values():
            for k, _ in TIPOS_PRH_DEF:
                vals = of_tipos.get(k)
                if vals:
                    for i in range(num_buckets):
                        serie_tipo_nac_map[k][i] += vals[i]

        serie_tipo_nacional = []
        for k, label_t in TIPOS_PRH_DEF:
            vals = serie_tipo_nac_map[k]
            tot_t = sum(vals)
            if tot_t > 0:
                serie_tipo_nacional.append({
                    'label': label_t,
                    'total': tot_t,
                    'values': vals,
                })

        totales = {
            'oficina': 'Total Nacional',
            'oficina_raw': 'TODAS',
            'prh': tot_prh,
            'prh_detalle': prh_detalle_nacional,
            'serie_prh': serie_prh_nacional,
            'serie_tipo_prh': serie_tipo_nacional,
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
        'serie_labels': bucket_labels,
        'granularidad_label': granularidad_label,
        'totales': totales,
        'oficinas': oficinas_res,
    })


@login_required
def exportar_rescates_reincidencia(request):
    """Devuelve JSON ligero por día con registros de Primera Vez o Reincidentes para generar el Excel en el cliente."""
    fecha_str = (request.GET.get('fecha') or '').strip()
    tipo = (request.GET.get('tipo') or 'primera_vez').strip().lower()
    oficina_param = (request.GET.get('oficina') or '').strip()

    if tipo not in ('primera_vez', 'reincidentes'):
        return JsonResponse({'error': 'Tipo de exportación inválido.'}, status=400)

    try:
        fecha_dt = datetime.strptime(fecha_str, '%Y-%m-%d').date()
    except ValueError:
        return JsonResponse({'error': 'Formato de fecha inválido. Usa YYYY-MM-DD.'}, status=400)

    fecha_db = fecha_dt.strftime('%d-%m-%y')

    oficina_filtro = None
    if not request.user.is_superuser:
        user_profile = getattr(request.user, 'usuarioL', None)
        oficina_filtro = user_profile.oficinaR if user_profile else ''
        if not oficina_filtro:
            return JsonResponse({'error': 'Tu usuario no tiene oficina asignada.'}, status=403)
    elif oficina_param and oficina_param != 'TODAS':
        oficina_filtro = oficina_param

    # Obtener IDs reincidentes del día desde mapa_mv_reincidencia_rescates
    reincidentes_ids = set()
    oficina_sql = ""
    sql_params = [fecha_db]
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
                  ON UPPER(TRIM(r.nombre)) = v.nombre AND UPPER(TRIM(r.apellidos)) = v.apellidos AND UPPER(TRIM(r.nacionalidad)) = v.nacionalidad
                WHERE r.fecha = %s{oficina_sql}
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
                      ON UPPER(TRIM(r.nombre)) = v.nombre AND UPPER(TRIM(r.apellidos)) = v.apellidos AND UPPER(TRIM(r.nacionalidad)) = v.nacionalidad
                    WHERE r.fecha = %s{oficina_sql}
                    """,
                    sql_params,
                )
                reincidentes_ids = {row[0] for row in cur.fetchall()}
        except Exception:
            reincidentes_ids = set()

    qs = RescatePunto.objects.filter(fecha=fecha_db)
    if oficina_filtro is not None:
        qs = qs.filter(oficinaRepre=oficina_filtro)

    if tipo == 'reincidentes':
        if not reincidentes_ids:
            return JsonResponse({'rows': []})
        qs = qs.filter(idRescate__in=reincidentes_ids)
    else:
        if reincidentes_ids:
            qs = qs.exclude(idRescate__in=reincidentes_ids)

    qs = qs.order_by('oficinaRepre', 'hora', 'idRescate')

    etiqueta_tipo = 'Reincidente' if tipo == 'reincidentes' else 'Primera vez'
    rows = [
        [
            r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10],
            r[11],
            r[12],
            'H' if r[13] else 'M',
            'Sí' if r[14] else 'No',
            'Sí' if r[15] else 'No',
            'Sí' if r[16] else 'No',
            'Sí' if r[17] else 'No',
            'Sí' if r[18] else 'No',
            'Sí' if r[19] else 'No',
            'Sí' if r[20] else 'No',
            'Sí' if r[21] else 'No',
            etiqueta_tipo,
        ]
        for r in qs.values_list(
            'idRescate', 'oficinaRepre', 'fecha', 'hora', 'puntoEstra',
            'municipio', 'nacionalidad', 'iso3', 'nombre', 'apellidos',
            'noIdentidad', 'parentesco', 'fechaNacimiento', 'sexo',
            'aeropuerto', 'carretero', 'centralAutobus',
            'ferrocarril', 'vehiculoAseg', 'puestosADispo', 'voluntarios', 'otro'
        )
    ]

    return JsonResponse({'rows': rows})