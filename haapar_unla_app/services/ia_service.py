import json
import logging
import random
import re

from django.db import transaction
from django.utils.html import escape

from ..models import (
    PESTEL,
    ActorClave,
    EscenarioSchwartz,
    EvaluacionTendencia,
    EvaluacionVariable,
    Historial,
    IndicadorTendencia,
    IndicadorVariable,
    Influencia,
    InfluenciaActor,
    Sistema,
    Subsistema,
    TendenciaExterna,
    Variable,
    VariableTendencia,
)
from .ai_client import generar_respuesta_llm

logger = logging.getLogger(__name__)


def _extraer_json_seguro(texto):
    """Función salvavidas: extrae el JSON evitando errores NoneType si la IA responde mal."""
    if not texto:
        return None
    texto = texto.replace("```json", "").replace("```", "").strip()
    match = re.search(r"\{.*\}", texto, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    return None


def _rellenar_subsistema_con_ia(subsistema, usuario=None):
    tema = subsistema.sistema.tema

    prompt = f"""
Sos un experto en prospectiva estratégica.
Proyecto: "{tema.nombre}". Subsistema: "{subsistema.nombre}" ({subsistema.descripcion})

Generá EXACTAMENTE:
- 4 variables estratégicas (Tipo "I" o "E", importancia 1-10, OBLIGATORIO asignar al menos 1 categoría PESTEL usando códigos exactos: "P", "EC", "S", "T", "EO", "L").
- 3 actores clave.
- 3 tendencias externas (con importancia/incertidumbre de 1 a 10).
- Impacto de cada tendencia sobre las variables (decimal 0.00 a 1.00).

Respondé ÚNICAMENTE con JSON válido:
{{
    "variables": [
        {{
            "nombre": "Variable 1", "descripcion": "Desc", "tipo": "I", "pestel": ["T"],
            "indicadores": [ {{"nombre_corto": "Ind1", "descripcion": "Desc", "formula": "X/Y"}} ],
            "importancia": 8, "incertidumbre": 6,
            "tendencias_relacionadas": [ {{"nombre": "Tendencia 1", "impacto": 0.75}} ]
        }}
    ],
    "actores": [ {{"nombre": "Actor 1", "descripcion": "Desc", "puesto": "Rol"}} ],
    "tendencias": [
        {{
            "nombre": "Tendencia 1", "descripcion": "Desc", "tipo": "CUANTITATIVA",
            "indicadores": [ {{"nombre_corto": "IndT1", "descripcion": "Desc", "formula": "Z"}} ],
            "importancia": 7, "incertidumbre": 8
        }}
    ]
}}
"""
    logger.info(f"Rellenando con IA el subsistema: {subsistema.nombre}")
    resultado = generar_respuesta_llm(
        prompt, temperature=0.7, max_tokens=4000, tema=tema, usuario=usuario
    )

    data = (
        _extraer_json_seguro(resultado.get("text", ""))
        if resultado and resultado.get("success")
        else None
    )
    if not data:
        logger.error(
            f"Fallo crítico al extraer JSON del subsistema {subsistema.nombre}."
        )
        return False

    # 1. CREAR ACTORES
    for a in data.get("actores", []):
        ActorClave.objects.create(
            subsistema=subsistema,
            nombre=a.get("nombre", "")[:100],
            descripcion=a.get("descripcion", ""),
            puesto=a.get("puesto", "")[:100],
            activo=True,
        )

    # 2. CREAR TENDENCIAS
    tendencias_creadas = {}
    for t in data.get("tendencias", []):
        tipo_t = (
            "CUANTITATIVA"
            if "CUAN" in str(t.get("tipo", "")).upper()
            else "CUALITATIVA"
        )
        nom_t = t.get("nombre", "").strip()
        tendencia = TendenciaExterna.objects.create(
            subsistema=subsistema,
            nombre=nom_t[:150],
            nombre_corto=nom_t[:40],
            tipo_dato=tipo_t,
            descripcion=t.get("descripcion", ""),
            activo=True,
        )

        for ind in t.get("indicadores", []):
            IndicadorTendencia.objects.create(
                tendencia_externa=tendencia,
                nombre_corto=ind.get("nombre_corto", "")[:50],
                descripcion=ind.get("descripcion", ""),
                formula=ind.get("formula", ""),
            )

        imp = max(1, min(10, int(t.get("importancia", 5))))
        inc = max(1, min(10, int(t.get("incertidumbre", 5))))
        EvaluacionTendencia.objects.update_or_create(
            tendencia=tendencia,
            usuario=None,
            defaults={"importancia": imp, "incertidumbre": inc},
        )

        tendencias_creadas[nom_t] = tendencia
        Historial.objects.create(tendencia=tendencia, accion="CREADO", usuario=None)

    # 3. CREAR VARIABLES Y MAPEO PESTEL SEGURO
    MAP_PESTEL = {
        "P": "P",
        "PO": "P",
        "POLITICO": "P",
        "POLÍTICO": "P",
        "EC": "EC",
        "ECO": "EC",
        "ECONOMICO": "EC",
        "ECONÓMICO": "EC",
        "S": "S",
        "SO": "S",
        "SOCIAL": "S",
        "T": "T",
        "TE": "T",
        "TECNOLOGICO": "T",
        "TECNOLÓGICO": "T",
        "EO": "EO",
        "ECOLOGICO": "EO",
        "ECOLÓGICO": "EO",
        "AMBIENTAL": "EO",
        "L": "L",
        "LE": "L",
        "LEGAL": "L",
    }

    for v in data.get("variables", []):
        tipo_v = "E" if str(v.get("tipo", "I")).upper().startswith("E") else "I"
        nom_v = v.get("nombre", "").strip()

        variable = Variable.objects.create(
            subsistema=subsistema,
            nombre=nom_v[:150],
            nombre_corto=nom_v[:40],
            descripcion=v.get("descripcion", ""),
            tipo=tipo_v,
            activo=True,
        )

        imp = max(1, min(10, int(v.get("importancia", 5))))
        inc = max(1, min(10, int(v.get("incertidumbre", 5))))
        EvaluacionVariable.objects.update_or_create(
            variable=variable,
            usuario=None,
            defaults={"importancia": imp, "incertidumbre": inc},
        )

        # ASIGNACIÓN PESTEL ROBUSTA
        pesteles = v.get("pestel", [])
        if isinstance(pesteles, str):
            pesteles = [pesteles]

        for p in pesteles:
            val = str(p).strip().upper()
            key = MAP_PESTEL.get(val) or MAP_PESTEL.get(val[:2])
            if key:
                pestel_obj, _ = PESTEL.objects.get_or_create(tipo=key)
                variable.pestels.add(pestel_obj)

        # FALLBACK: Si la IA falló por completo, asigna 'S' (Social) por defecto para que no quede pendiente.
        if not variable.pestels.exists():
            pestel_obj, _ = PESTEL.objects.get_or_create(tipo="S")
            variable.pestels.add(pestel_obj)

        indicadores = v.get("indicadores", [])
        if not indicadores:
            IndicadorVariable.objects.create(
                variable=variable,
                nombre_corto="default",
                descripcion="Auto",
                formula="1",
            )
        else:
            for ind in indicadores:
                IndicadorVariable.objects.create(
                    variable=variable,
                    nombre_corto=ind.get("nombre_corto", "")[:50],
                    descripcion=ind.get("descripcion", ""),
                    formula=ind.get("formula", "")[:100],
                )

        for tr in v.get("tendencias_relacionadas", []):
            nom_rel = str(tr.get("nombre", "")).strip()
            if nom_rel in tendencias_creadas:
                try:
                    impacto = max(0.0, min(1.0, float(tr.get("impacto", 0))))
                except Exception:
                    impacto = 0.0
                VariableTendencia.objects.create(
                    variable=variable,
                    tendencia=tendencias_creadas[nom_rel],
                    impacto=impacto,
                )

        Historial.objects.create(variable=variable, accion="CREADO", usuario=None)

    return True


def evaluar_mactor(subsistema, usuario=None):
    actores = list(
        ActorClave.objects.filter(subsistema=subsistema, activo=True).order_by("pk")
    )
    n = len(actores)
    if n < 2:
        return

    lista_actores = "\n".join([f"{i+1}. {a.nombre}" for i, a in enumerate(actores)])
    prompt = f"""
    Matriz de influencia MACTOR para {n} actores:
    {lista_actores}
    Generá una matriz de {n}x{n} con valores 0, 1, 2 o 3. Diagonal en 0.
    JSON: {{"matriz_mactor": [[0,1,2],[1,0,3],[0,1,0]]}}
    """
    res = generar_respuesta_llm(
        prompt,
        temperature=0.3,
        max_tokens=1500,
        tema=subsistema.sistema.tema,
        usuario=usuario,
    )
    data = (
        _extraer_json_seguro(res.get("text", ""))
        if res and res.get("success")
        else None
    )

    matriz = data.get("matriz_mactor", []) if data else []

    if not matriz or len(matriz) != n:
        matriz = [
            [0 if i == j else random.randint(0, 2) for j in range(n)] for i in range(n)
        ]

    InfluenciaActor.objects.filter(actor_origen__subsistema=subsistema).delete()

    for i in range(n):
        for j in range(n):
            if i != j:
                try:
                    val = max(0, min(3, int(matriz[i][j])))
                except Exception:
                    val = random.randint(0, 2)
                InfluenciaActor.objects.create(
                    actor_origen=actores[i], actor_destino=actores[j], valor=val
                )


def generar_escenarios_schwartz(subsistema, usuario=None):

    variables = list(
        Variable.objects.filter(subsistema=subsistema, activo=True).order_by("pk")
    )

    if len(variables) < 2:
        return

    # ==========================================
    # SELECCIÓN DE VARIABLES ESTRATÉGICAS
    # ==========================================

    puntajes = []

    for v in variables:

        imp = v.promedio_importancia()
        inc = v.promedio_incertidumbre()

        if imp is None or inc is None:
            logger.warning(f"Variable sin evaluación suficiente: {v.nombre}")
            continue

        inf = sum(
            Influencia.objects.filter(
                variable_origen=v,
                variable_destino__subsistema=subsistema,
                variable_destino__activo=True,
            ).values_list("valor", flat=True)
        )

        dep = sum(
            Influencia.objects.filter(
                variable_destino=v,
                variable_origen__subsistema=subsistema,
                variable_origen__activo=True,
            ).values_list("valor", flat=True)
        )

        score = float(imp) + float(inc) + float(inf) + float(dep)

        puntajes.append((score, v))

    if len(puntajes) < 2:
        logger.warning(
            f"No hay suficientes variables evaluadas "
            f"para generar escenarios en {subsistema.nombre}."
        )
        return

    puntajes.sort(key=lambda x: x[0], reverse=True)

    v1, v2 = puntajes[0][1], puntajes[1][1]

    tema = subsistema.sistema.tema

    logger.info(
        f"Ejes Schwartz para {subsistema.nombre}: " f"X={v1.nombre} | Y={v2.nombre}"
    )

    # ==========================================
    # CONSTRUCCIÓN DEL PROMPT
    # ==========================================

    prompt = f"""
    Actúa como especialista en prospectiva estratégica
    y construcción de escenarios mediante la metodología
    de Peter Schwartz.

    CONTEXTO DEL ESTUDIO:
    - Tema: {tema.nombre}
    - Descripción: {tema.descripcion}
    - Territorio: {tema.territorio}
    - Horizonte temporal: {tema.horizonte}
    - Subsistema: {subsistema.nombre}
    - Descripción del subsistema: {subsistema.descripcion}

    VARIABLES ESTRATÉGICAS:

    EJE X:
    - Variable: {v1.nombre}
    - Descripción: {v1.descripcion}

    EJE Y:
    - Variable: {v2.nombre}
    - Descripción: {v2.descripcion}

    OBJETIVO:
    Construir cuatro escenarios futuros diferenciados
    mediante el cruce de las posibles evoluciones
    de las dos variables estratégicas.

    INTERPRETACIÓN DE LOS EJES:
    - X positivo: evolución favorable de {v1.nombre}.
    - X negativo: evolución desfavorable de {v1.nombre}.
    - Y positivo: evolución favorable de {v2.nombre}.
    - Y negativo: evolución desfavorable de {v2.nombre}.

    COMBINACIONES OBLIGATORIAS:

    1. Estrella Ascendente (X+, Y+):
       Ambas variables evolucionan favorablemente.

    2. Experto en Evolución (X-, Y+):
       {v1.nombre} evoluciona desfavorablemente.
       {v2.nombre} evoluciona favorablemente.

    3. Retroceso Competitivo (X-, Y-):
       Ambas variables evolucionan desfavorablemente.

    4. Proyección Brillante (X+, Y-):
       {v1.nombre} evoluciona favorablemente.
       {v2.nombre} evoluciona desfavorablemente.

    CRITERIOS DE GENERACIÓN:
    - Respeta estrictamente la combinación de cada cuadrante.
    - Describe explícitamente la evolución de ambas variables.
    - Genera cuatro futuros claramente diferenciados.
    - Considera el tema, territorio y horizonte temporal.
    - Mantén la coherencia con el subsistema analizado.
    - No introduzcas sectores ajenos al estudio.
    - Crea nombres originales y contextualizados.
    - No repitas nombres ni descripciones.
    - No utilices los identificadores de los cuadrantes
      como nombres de los escenarios.
    - Describe futuros posibles, no predicciones garantizadas.
    
    CONTROL DE COHERENCIA DE LOS ESCENARIOS:
    - La descripción debe indicar explícitamente si cada
    una de las dos variables mejora o se deteriora.
    - No reemplaces la evolución de una variable estratégica
    por la evolución de otra variable diferente.
    - En los escenarios mixtos, explica cómo es posible
    que una variable mejore mientras la otra se deteriora.
    - El nombre del escenario debe representar la combinación
    de ambas variables, incluyendo sus aspectos negativos.
    - Antes de finalizar, comprueba que la descripción
    coincida con los signos X e Y del cuadrante asignado.
    - No generes dos escenarios con la misma combinación
    de evoluciones.

    ANÁLISIS FODA:

    Para cada escenario identifica:

    - Fortalezas: factores internos favorables.
    - Debilidades: factores internos desfavorables.
    - Oportunidades: factores externos favorables.
    - Amenazas: factores externos desfavorables.
    
    CONTROL DE COHERENCIA DEL FODA:
    - No incluyas fortalezas que contradigan la descripción
    del escenario.
    - No incluyas debilidades que contradigan la evolución
    de las variables estratégicas.
    - Diferencia los factores internos del subsistema
    de los factores externos a este.
    - Prioriza factores específicos de cada escenario.
    - Repite factores entre escenarios únicamente cuando
    sean relevantes en ambos contextos.
    - Si no identificas factores en una categoría,
    devuelve una lista vacía [] en lugar de ["Ninguna"].
    - No introduzcas elementos ajenos al estudio.
    
    Los factores deben ser coherentes con el escenario
    y con la evolución de las dos variables estratégicas.

    Incluye entre dos y tres elementos por categoría
    cuando puedan justificarse.

    No inventes factores únicamente para completar una lista.

    FORMATO DE RESPUESTA:

    Devuelve exclusivamente un objeto JSON válido
    con la siguiente estructura:

    {{
        "escenarios": [
            {{
                "cuadrante": "Estrella Ascendente",
                "nombre_marketinero": "",
                "descripcion": "",
                "fortalezas": [],
                "debilidades": [],
                "oportunidades": [],
                "amenazas": []
            }}
        ]
    }}

    El ejemplo anterior representa únicamente la estructura.

    REGLAS:
    - Genera exactamente cuatro escenarios.
    - Incluye los cuatro cuadrantes solicitados.
    - No repitas cuadrantes.
    - Completa los nombres y las descripciones.
    - Las categorías FODA deben ser listas de textos.
    - No incluyas explicaciones fuera del JSON.
    - No incluyas bloques de código Markdown.
    """

    # ==========================================
    # VALIDACIÓN DE LA RESPUESTA
    # ==========================================

    cuadrantes_esperados = {
        "Estrella Ascendente",
        "Experto en Evolución",
        "Retroceso Competitivo",
        "Proyección Brillante",
    }

    campos_foda = ("fortalezas", "debilidades", "oportunidades", "amenazas")

    escenarios_validos = False

    for intento in range(3):

        res = generar_respuesta_llm(
            prompt, temperature=0.5, max_tokens=3000, tema=tema, usuario=usuario
        )

        data = (
            _extraer_json_seguro(res.get("text", ""))
            if res and res.get("success")
            else None
        )

        escenarios = data.get("escenarios", []) if isinstance(data, dict) else []

        respuesta_valida = isinstance(escenarios, list) and len(escenarios) == 4

        cuadrantes_recibidos = set()
        nombres_recibidos = set()
        descripciones_recibidas = set()

        if respuesta_valida:

            for esc in escenarios:

                if not isinstance(esc, dict):
                    respuesta_valida = False
                    break

                cuadrante = esc.get("cuadrante")
                nombre = esc.get("nombre_marketinero")
                descripcion = esc.get("descripcion")

                # Validar cuadrante.
                if (
                    not isinstance(cuadrante, str)
                    or cuadrante not in cuadrantes_esperados
                    or cuadrante in cuadrantes_recibidos
                ):
                    respuesta_valida = False
                    break

                # Validar nombre.
                if (
                    not isinstance(nombre, str)
                    or not nombre.strip()
                    or nombre.strip().casefold() in nombres_recibidos
                    or nombre.strip().casefold()
                    in {c.casefold() for c in cuadrantes_esperados}
                ):
                    respuesta_valida = False
                    break

                # Validar descripción.
                if (
                    not isinstance(descripcion, str)
                    or not descripcion.strip()
                    or descripcion.strip().casefold() in descripciones_recibidas
                ):
                    respuesta_valida = False
                    break

                # Validar las cuatro categorías FODA.
                if not all(
                    isinstance(esc.get(campo), list)
                    and all(
                        isinstance(elemento, str) and elemento.strip()
                        for elemento in esc[campo]
                    )
                    for campo in campos_foda
                ):
                    respuesta_valida = False
                    break

                cuadrantes_recibidos.add(cuadrante)
                nombres_recibidos.add(nombre.strip().casefold())
                descripciones_recibidas.add(descripcion.strip().casefold())

        escenarios_validos = (
            respuesta_valida and cuadrantes_recibidos == cuadrantes_esperados
        )

        if escenarios_validos:
            break

        logger.warning(
            f"Escenarios Schwartz inválidos para "
            f"{subsistema.nombre}. "
            f"Intento {intento + 1}/3."
        )

    # ==========================================
    # MANEJO DE RESPUESTAS INVÁLIDAS
    # ==========================================

    if not escenarios_validos:

        logger.error(
            f"No se pudieron generar escenarios Schwartz "
            f"válidos para {subsistema.nombre}."
        )

        return

    # ==========================================
    # PERSISTENCIA DE LOS ESCENARIOS
    # ==========================================

    with transaction.atomic():

        EscenarioSchwartz.objects.filter(subsistema=subsistema).delete()

        for esc in escenarios:

            descripcion = escape(esc["descripcion"])

            fortalezas = (
                ", ".join(escape(elemento) for elemento in esc["fortalezas"])
                or "No identificadas."
            )

            debilidades = (
                ", ".join(escape(elemento) for elemento in esc["debilidades"])
                or "No identificadas."
            )

            oportunidades = (
                ", ".join(escape(elemento) for elemento in esc["oportunidades"])
                or "No identificadas."
            )

            amenazas = (
                ", ".join(escape(elemento) for elemento in esc["amenazas"])
                or "No identificadas."
            )

            foda_html = (
                f"<p>{descripcion}</p>"
                "<div class='mt-3'>"
                "<strong>Análisis FODA:</strong>"
                "<ul class='mb-0'>"
                f"<li><span class='text-success fw-bold'>"
                f"Fortalezas:</span> {fortalezas}</li>"
                f"<li><span class='text-danger fw-bold'>"
                f"Debilidades:</span> {debilidades}</li>"
                f"<li><span class='text-info fw-bold'>"
                f"Oportunidades:</span> {oportunidades}</li>"
                f"<li><span class='text-warning fw-bold'>"
                f"Amenazas:</span> {amenazas}</li>"
                "</ul></div>"
            )

            EscenarioSchwartz.objects.create(
                subsistema=subsistema,
                cuadrante=esc["cuadrante"],
                nombre_marketinero=esc["nombre_marketinero"].strip(),
                descripcion=foda_html,
            )

    logger.info(
        f"4 escenarios Schwartz generados correctamente " f"para {subsistema.nombre}."
    )


def generar_estructura_prospectiva(tema, usuario=None):
    prompt = f"""
    Tema: {tema.nombre}. Generá EXACTAMENTE 4 subsistemas clave.
    JSON: {{"subsistemas": [ {{"nombre": "Sub 1", "descripcion": "Desc"}} ]}}
    """
    resultado = generar_respuesta_llm(
        prompt, temperature=0.7, max_tokens=1500, tema=tema, usuario=usuario
    )
    data = (
        _extraer_json_seguro(resultado.get("text", ""))
        if resultado and resultado.get("success")
        else None
    )

    if not data or "subsistemas" not in data:
        raise Exception("La IA no pudo generar los subsistemas correctamente.")

    sistema = Sistema.objects.create(
        tema=tema, nombre=f"Sistema de {tema.nombre}", descripcion=tema.descripcion
    )

    for s in data.get("subsistemas", []):
        sub = Subsistema.objects.create(
            sistema=sistema,
            nombre=s.get("nombre", "")[:150],
            descripcion=s.get("descripcion", ""),
            activo=True,
        )
        _rellenar_subsistema_con_ia(sub, usuario=usuario)


def generar_datos_nuevo_subsistema(subsistema, usuario):
    exito = _rellenar_subsistema_con_ia(subsistema, usuario=usuario)
    if exito:
        generar_evaluaciones_e_influencias(subsistema.sistema.tema, usuario)
        return True
    return False


def calcular_impacto_variable_tendencia(variable, tendencia, usuario=None):
    prompt = f"""
    Variable: {variable.nombre}. Tendencia: {tendencia.nombre}.
    Evaluá impacto DIRECTO. Respondé solo decimal 0 a 1.
    """
    resultado = generar_respuesta_llm(
        prompt, temperature=0.2, tema=variable.subsistema.sistema.tema, usuario=usuario
    )
    try:
        valor = float(resultado.get("text", "0").strip())
        return max(0.0, min(1.0, valor))
    except Exception:
        return 0.0


def generar_evaluaciones_e_influencias(tema, usuario=None):
    subsistemas = Subsistema.objects.filter(sistema__tema=tema, activo=True)

    for sub in subsistemas:

        variables = list(
            Variable.objects.filter(subsistema=sub, activo=True).order_by("pk")
        )

        if not variables:
            continue

        amount = len(variables)

        lista_vars = "\n".join(
            [
                f"{i + 1}. {v.nombre} | " f"Descripción: {v.descripcion}"
                for i, v in enumerate(variables)
            ]
        )

        # Relaciones que deben evaluarse.
        # Se excluye la influencia de una variable sobre sí misma.
        pares_esperados = {
            (i + 1, j + 1) for i in range(amount) for j in range(amount) if i != j
        }

        lista_relaciones = "\n".join(
            [
                f"{i + 1} -> {j + 1}: "
                f"{variables[i].nombre} -> {variables[j].nombre}"
                for i in range(amount)
                for j in range(amount)
                if i != j
            ]
        )

        prompt_matriz = f"""
        Actúa como especialista en prospectiva estratégica
        y análisis estructural mediante la metodología MICMAC.

        CONTEXTO DEL ESTUDIO:
        - Tema: {tema.nombre}
        - Descripción: {tema.descripcion}
        - Territorio: {tema.territorio}
        - Horizonte temporal: {tema.horizonte}
        - Subsistema: {sub.nombre}
        - Descripción del subsistema: {sub.descripcion}

        OBJETIVO:
        Evaluar individualmente las relaciones de influencia
        directa entre las variables del subsistema.

        VARIABLES:
        {lista_vars}

        RELACIONES QUE DEBES EVALUAR:
        {lista_relaciones}

        ESCALA DE INFLUENCIA:
        0 = No existe influencia directa identificable.
        1 = Influencia directa débil.
        2 = Influencia directa moderada.
        3 = Influencia directa fuerte.

        CRITERIOS DE EVALUACIÓN:
        - Analiza cada relación de origen a destino por separado.
        - Considera el contexto y la descripción de las variables.
        - Identifica el mecanismo causal directo entre ambas.
        - Justifica brevemente cada valoración.
        - Si no existe una relación causal directa identificable,
          asigna 0.
        - No confundas correlación con influencia directa.
        - No confundas influencia directa con indirecta.
        - La influencia de A sobre B puede ser diferente
          de la influencia de B sobre A.
        - No presupongas que todas las variables se influyen.
        - No generes valores aleatorios.
        - No distribuyas obligatoriamente los valores 1, 2 y 3.
        - Los valores pueden repetirse cuando esté justificado.
        - No evalúes la influencia de una variable sobre sí misma.

        REGLAS:
        - Evalúa exactamente {len(pares_esperados)} relaciones.
        - Incluye todas las relaciones solicitadas.
        - No repitas relaciones.
        - Utiliza los identificadores numéricos de las variables.
        - El valor debe ser un número entero entre 0 y 3.
        - Cada relación debe incluir una justificación breve.
        - No construyas una matriz bidimensional.

        FORMATO DE RESPUESTA:
        Devuelve exclusivamente un objeto JSON válido
        con la siguiente estructura:

        {{
            "influencias": [
                {{
                    "origen": 1,
                    "destino": 2,
                    "valor": 0,
                    "justificacion": "Motivo de la valoración."
                }}
            ]
        }}

        El ejemplo anterior solo representa el formato.
        No copies su valor ni su justificación.

        Incluye todas las relaciones solicitadas.
        No incluyas explicaciones fuera del JSON
        ni bloques de código Markdown.
        """

        matriz_valida = False

        # Python inicializa la matriz.
        # La diagonal principal permanece en cero.
        matriz = [[0 for _ in range(amount)] for _ in range(amount)]

        # Si existe una sola variable, no hay relaciones
        # entre variables diferentes que evaluar.
        if not pares_esperados:
            matriz_valida = True

        else:

            for intento in range(3):

                res = generar_respuesta_llm(
                    prompt_matriz,
                    temperature=0.2,
                    max_tokens=3000,
                    tema=tema,
                    usuario=usuario,
                )

                data = (
                    _extraer_json_seguro(res.get("text", ""))
                    if res and res.get("success")
                    else None
                )

                relaciones = (
                    data.get("influencias", []) if isinstance(data, dict) else []
                )

                relaciones_validas = {}
                respuesta_valida = isinstance(relaciones, list)

                if respuesta_valida:

                    for relacion in relaciones:

                        if not isinstance(relacion, dict):
                            respuesta_valida = False
                            break

                        origen = relacion.get("origen")
                        destino = relacion.get("destino")
                        valor = relacion.get("valor")
                        justificacion = relacion.get("justificacion")

                        # Validar tipos de datos.
                        if (
                            not isinstance(origen, int)
                            or isinstance(origen, bool)
                            or not isinstance(destino, int)
                            or isinstance(destino, bool)
                            or not isinstance(valor, int)
                            or isinstance(valor, bool)
                        ):
                            respuesta_valida = False
                            break

                        par = (origen, destino)

                        # Validar relación, rango y justificación.
                        if (
                            par not in pares_esperados
                            or par in relaciones_validas
                            or not 0 <= valor <= 3
                            or not isinstance(justificacion, str)
                            or not justificacion.strip()
                        ):
                            respuesta_valida = False
                            break

                        relaciones_validas[par] = valor

                # Verificar que estén todas las relaciones.
                matriz_valida = (
                    respuesta_valida
                    and set(relaciones_validas.keys()) == pares_esperados
                )

                if matriz_valida:

                    # Construir la matriz con Python.
                    for (origen, destino), valor in relaciones_validas.items():
                        matriz[origen - 1][destino - 1] = valor

                    break

                logger.warning(
                    f"Relaciones MICMAC inválidas para {sub.nombre}. "
                    f"Intento {intento + 1}/3."
                )

        if matriz_valida:

            for i, var_origen in enumerate(variables):
                for j, var_destino in enumerate(variables):

                    if i != j:

                        Influencia.objects.update_or_create(
                            variable_origen=var_origen,
                            variable_destino=var_destino,
                            defaults={"valor": matriz[i][j]},
                        )

            logger.info(
                f"Matriz MICMAC {amount}x{amount} "
                f"generada correctamente para {sub.nombre}."
            )

            logger.info(f"Relaciones MICMAC validadas: " f"{len(pares_esperados)}.")

        else:

            logger.error(
                f"No se pudo generar una matriz MICMAC " f"válida para {sub.nombre}."
            )

        evaluar_mactor(sub, usuario=usuario)

        if matriz_valida and amount >= 2:
            generar_escenarios_schwartz(sub, usuario=usuario)
