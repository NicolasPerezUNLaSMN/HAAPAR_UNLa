import json
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from haapar_unla_app.models import (
    ActorClave,
    EscenarioSchwartz,
    EvaluacionTendencia,
    EvaluacionVariable,
    IndicadorTendencia,
    IndicadorVariable,
    Influencia,
    InfluenciaActor,
    Sistema,
    Subsistema,
    Tema,
    TendenciaExterna,
    Variable,
    VariableTendencia,
)
from haapar_unla_app.services.ia_service import (
    _extraer_json_seguro,
    evaluar_mactor,
    generar_escenarios_schwartz,
    generar_estructura_prospectiva,
    generar_evaluaciones_e_influencias,
)


# Tests de IA Service
class IAServicesTests(TestCase):
    def test_parser_json_valido(self):
        respuesta = """
        {"subsistemas":[{"nombre":"Economía","descripcion":"Desc","variables":[{"nombre":"Tasa (%)","descripcion":"Medición","tipo":"I"}]}]}
        """
        data = json.loads(respuesta)
        self.assertIn("subsistemas", data)

    def test_parser_json_invalido(self):
        with self.assertRaises(json.JSONDecodeError):
            json.loads("texto sin JSON")


# Tests de Models
class ModelsTests(TestCase):
    def test_unique_together_evaluacionvariable(self):
        user = User.objects.create(username="tester")
        tema = Tema.objects.create(
            user=user,
            nombre="Test",
            descripcion="Desc",
            horizonte="2026",
            territorio="AR",
        )
        sistema = Sistema.objects.create(
            tema=tema, nombre="Sistema", descripcion="Desc"
        )
        subsistema = Subsistema.objects.create(
            sistema=sistema, nombre="Sub", descripcion="Desc"
        )
        variable = Variable.objects.create(
            subsistema=subsistema,
            nombre="Var",
            nombre_corto="Var",
            descripcion="Desc",
            tipo="I",
        )

        EvaluacionVariable.objects.create(
            variable=variable, usuario=user, importancia=5, incertidumbre=5
        )
        with self.assertRaises(Exception):
            EvaluacionVariable.objects.create(
                variable=variable, usuario=user, importancia=7, incertidumbre=3
            )

    def test_promedios_variable(self):
        user = User.objects.create(username="tester2")
        tema = Tema.objects.create(
            user=user,
            nombre="Test2",
            descripcion="Desc",
            horizonte="2026",
            territorio="AR",
        )
        sistema = Sistema.objects.create(
            tema=tema, nombre="Sistema2", descripcion="Desc"
        )
        subsistema = Subsistema.objects.create(
            sistema=sistema, nombre="Sub2", descripcion="Desc"
        )
        variable = Variable.objects.create(
            subsistema=subsistema,
            nombre="Var2",
            nombre_corto="Var2",
            descripcion="Desc",
            tipo="I",
        )

        EvaluacionVariable.objects.create(
            variable=variable, usuario=user, importancia=8, incertidumbre=6
        )
        EvaluacionVariable.objects.create(
            variable=variable, usuario=None, importancia=4, incertidumbre=2
        )

        self.assertEqual(variable.promedio_importancia(), 6)
        self.assertEqual(variable.promedio_incertidumbre(), 4)


# Tests de Views
class ViewsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username="tester3", password="12345")

    def test_listar_proyectos_view(self):
        Tema.objects.create(
            user=self.user,
            nombre="Proyecto",
            descripcion="Desc",
            horizonte="2026",
            territorio="AR",
        )
        self.client.login(username="tester3", password="12345")
        response = self.client.get(reverse("listar-proyectos"))  # 🔑 corregido
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Proyecto")


class PromediosTests(TestCase):
    def test_promedios_con_evaluaciones_usuario_e_ia(self):
        user = User.objects.create(username="tester_promedios")

        tema = Tema.objects.create(
            user=user,
            nombre="TestPromedios",
            descripcion="Desc",
            horizonte="2026",
            territorio="AR",
        )

        sistema = Sistema.objects.create(
            tema=tema, nombre="Sistema", descripcion="Desc"
        )

        subsistema = Subsistema.objects.create(
            sistema=sistema, nombre="Sub", descripcion="Desc"
        )

        variable = Variable.objects.create(
            subsistema=subsistema,
            nombre="Var",
            nombre_corto="Var",
            descripcion="Desc",
            tipo="I",
        )

        # Evaluación realizada por el usuario
        EvaluacionVariable.objects.create(
            variable=variable, usuario=user, importancia=10, incertidumbre=2
        )

        # Evaluación generada por IA
        EvaluacionVariable.objects.create(
            variable=variable, usuario=None, importancia=6, incertidumbre=4
        )

        self.assertEqual(variable.promedio_importancia(), 8)
        self.assertEqual(variable.promedio_incertidumbre(), 3)


# Tests de API
class APITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="tester_api", password="12345")
        # 🔑 usar force_authenticate para evitar 401
        self.client.force_authenticate(user=self.user)

    def test_listar_proyectos_api(self):
        Tema.objects.create(
            user=self.user,
            nombre="ProyectoAPI",
            descripcion="Desc",
            horizonte="2026",
            territorio="AR",
        )
        response = self.client.get(reverse("proyectos-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["nombre"], "ProyectoAPI")

    def test_crear_proyecto_api(self):
        data = {
            "nombre": "NuevoProyecto",
            "descripcion": "Desc",
            "horizonte": "2026",
            "territorio": "AR",
            "user": self.user.id,
        }
        response = self.client.post(reverse("proyectos-list"), data, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["nombre"], "NuevoProyecto")

    def test_listar_temas_solo_muestra_proyectos_propios(self):
        Tema.objects.create(
            user=self.user,
            nombre="MiProyecto",
            descripcion="Desc",
            horizonte="2026",
            territorio="AR",
        )

        otro_usuario = User.objects.create_user(
            username="otro_usuario", password="12345"
        )

        Tema.objects.create(
            user=otro_usuario,
            nombre="ProyectoAjeno",
            descripcion="Desc",
            horizonte="2026",
            territorio="AR",
        )

        response = self.client.get(reverse("api-temas"))

        self.assertEqual(response.status_code, 200)

        nombres = [tema["nombre"] for tema in response.data]

        self.assertIn("MiProyecto", nombres)
        self.assertNotIn("ProyectoAjeno", nombres)

    def test_api_temas_sin_autenticacion(self):
        cliente = APIClient()

        response = cliente.get(reverse("api-temas"))

        self.assertIn(response.status_code, [401, 403])

    def test_api_foda_tema_inexistente(self):
        response = self.client.get(reverse("api-foda", kwargs={"tema_id": 999999}))

        self.assertEqual(response.status_code, 404)

    def test_api_foda_no_permite_acceder_a_proyecto_ajeno(self):
        otro_usuario = User.objects.create_user(
            username="otro_usuario_foda", password="12345"
        )

        tema_ajeno = Tema.objects.create(
            user=otro_usuario,
            nombre="ProyectoAjeno",
            descripcion="Desc",
            horizonte="2026",
            territorio="AR",
        )

        response = self.client.get(
            reverse("api-foda", kwargs={"tema_id": tema_ajeno.pk})
        )

        self.assertEqual(response.status_code, 404)

    def test_api_foda_permite_acceso_a_colaborador(self):
        otro_usuario = User.objects.create_user(
            username="propietario", password="12345"
        )

        tema = Tema.objects.create(
            user=otro_usuario,
            nombre="ProyectoCompartido",
            descripcion="Desc",
            horizonte="2026",
            territorio="AR",
        )

        tema.colaboradores.add(self.user)

        response = self.client.get(reverse("api-foda", kwargs={"tema_id": tema.pk}))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["nombre_proyecto"], "ProyectoCompartido")

    def test_crear_proyecto_api_datos_invalidos(self):
        cantidad_anterior = Tema.objects.count()

        response = self.client.post(
            reverse("proyectos-list"), {"nombre": "Proyecto incompleto"}, format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Tema.objects.count(), cantidad_anterior)

    def test_modificar_proyecto_api(self):
        tema = Tema.objects.create(
            user=self.user,
            nombre="Proyecto original",
            descripcion="Descripción de prueba",
            horizonte="2030",
            territorio="Argentina",
        )

        response = self.client.patch(
            reverse("proyectos-detail", kwargs={"pk": tema.pk}),
            {"nombre": "Proyecto modificado"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        tema.refresh_from_db()

        self.assertEqual(tema.nombre, "Proyecto modificado")

    def test_consultar_proyecto_api_inexistente(self):
        response = self.client.get(reverse("proyectos-detail", kwargs={"pk": 999999}))
        self.assertEqual(response.status_code, 404)

    def test_api_proyectos_no_lista_proyectos_ajenos(self):
        otro_usuario = User.objects.create_user(
            username="otro_usuario", password="test123"
        )

        Tema.objects.create(
            user=otro_usuario,
            nombre="Proyecto ajeno",
            descripcion="Descripción de prueba",
            horizonte="2030",
            territorio="Argentina",
        )

        response = self.client.get(reverse("proyectos-list"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Proyecto ajeno")

    def test_api_proyectos_lista_proyectos_como_colaborador(self):
        otro_usuario = User.objects.create_user(
            username="otro_usuario", password="test123"
        )

        tema = Tema.objects.create(
            user=otro_usuario,
            nombre="Proyecto compartido",
            descripcion="Descripción de prueba",
            horizonte="2030",
            territorio="Argentina",
        )

        tema.colaboradores.add(self.user)

        response = self.client.get(reverse("proyectos-list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Proyecto compartido")

    def test_api_no_permite_modificar_proyecto_ajeno(self):
        otro_usuario = User.objects.create_user(
            username="otro_usuario", password="test123"
        )

        tema = Tema.objects.create(
            user=otro_usuario,
            nombre="Proyecto original",
            descripcion="Descripción de prueba",
            horizonte="2030",
            territorio="Argentina",
        )

        response = self.client.patch(
            reverse("proyectos-detail", kwargs={"pk": tema.pk}),
            {"nombre": "Modificación no autorizada"},
            format="json",
        )

        self.assertEqual(response.status_code, 404)

        tema.refresh_from_db()
        self.assertEqual(tema.nombre, "Proyecto original")

    def test_api_no_permite_eliminar_proyecto_ajeno(self):
        otro_usuario = User.objects.create_user(
            username="otro_usuario", password="test123"
        )

        tema = Tema.objects.create(
            user=otro_usuario,
            nombre="Proyecto ajeno",
            descripcion="Descripción de prueba",
            horizonte="2030",
            territorio="Argentina",
        )

        response = self.client.delete(
            reverse("proyectos-detail", kwargs={"pk": tema.pk})
        )

        self.assertEqual(response.status_code, 404)

        tema.refresh_from_db()
        self.assertTrue(tema.activo)

    def test_api_no_permite_cambiar_propietario(self):
        otro_usuario = User.objects.create_user(
            username="otro_usuario", password="test123"
        )

        tema = Tema.objects.create(
            user=self.user,
            nombre="Proyecto propio",
            descripcion="Descripción de prueba",
            horizonte="2030",
            territorio="Argentina",
        )

        response = self.client.patch(
            reverse("proyectos-detail", kwargs={"pk": tema.pk}),
            {"user": otro_usuario.pk},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        tema.refresh_from_db()
        self.assertEqual(tema.user_id, self.user.id)

    def test_api_colaborador_no_puede_eliminar_proyecto(self):
        otro_usuario = User.objects.create_user(
            username="otro_usuario", password="test123"
        )

        tema = Tema.objects.create(
            user=otro_usuario,
            nombre="Proyecto compartido",
            descripcion="Descripción de prueba",
            horizonte="2030",
            territorio="Argentina",
        )

        tema.colaboradores.add(self.user)

        response = self.client.delete(
            reverse("proyectos-detail", kwargs={"pk": tema.pk})
        )

        self.assertEqual(response.status_code, 403)

        tema.refresh_from_db()
        self.assertTrue(tema.activo)

    def test_api_eliminacion_logica_proyecto(self):
        tema = Tema.objects.create(
            user=self.user,
            nombre="Proyecto propio",
            descripcion="Descripción de prueba",
            horizonte="2030",
            territorio="Argentina",
        )

        response = self.client.delete(
            reverse("proyectos-detail", kwargs={"pk": tema.pk})
        )

        self.assertEqual(response.status_code, 204)

        tema.refresh_from_db()
        self.assertFalse(tema.activo)

        response = self.client.get(reverse("proyectos-detail", kwargs={"pk": tema.pk}))

        self.assertEqual(response.status_code, 404)


class EvaluacionViewsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username="tester_evaluacion", password="12345"
        )
        self.client.login(username="tester_evaluacion", password="12345")

        tema = Tema.objects.create(
            user=self.user,
            nombre="ProyectoEvaluacion",
            descripcion="Desc",
            horizonte="2026",
            territorio="AR",
        )

        sistema = Sistema.objects.create(
            tema=tema, nombre="Sistema", descripcion="Desc"
        )

        subsistema = Subsistema.objects.create(
            sistema=sistema, nombre="Subsistema", descripcion="Desc"
        )

        self.variable = Variable.objects.create(
            subsistema=subsistema,
            nombre="Variable de prueba",
            nombre_corto="Var prueba",
            descripcion="Desc",
            tipo="I",
        )

    def test_evaluar_variable_rechaza_valores_fuera_de_rango(self):
        url = reverse("evaluar-variable", kwargs={"variable_id": self.variable.pk})

        # Importancia inferior al mínimo permitido
        response = self.client.post(url, {"importancia": 0, "incertidumbre": 5})

        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            EvaluacionVariable.objects.filter(
                variable=self.variable, usuario=self.user
            ).exists()
        )

        # Incertidumbre superior al máximo permitido
        response = self.client.post(url, {"importancia": 5, "incertidumbre": 11})

        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            EvaluacionVariable.objects.filter(
                variable=self.variable, usuario=self.user
            ).exists()
        )

    def test_evaluar_variable_acepta_limites_validos(self):
        url = reverse("evaluar-variable", kwargs={"variable_id": self.variable.pk})

        response = self.client.post(url, {"importancia": 1, "incertidumbre": 10})

        self.assertEqual(response.status_code, 302)

        evaluacion = EvaluacionVariable.objects.get(
            variable=self.variable, usuario=self.user
        )

        self.assertEqual(evaluacion.importancia, 1)
        self.assertEqual(evaluacion.incertidumbre, 10)


class IAIntegracionTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(username="usuario_ia", password="test123")

        self.tema = Tema.objects.create(
            user=self.user,
            nombre="Transformación digital",
            descripcion="Proyecto de prueba de IA",
            horizonte="2030",
            territorio="Argentina",
        )

    def test_extraer_json_con_markdown(self):
        respuesta = '```json\n{"nombre": "Variable A"}\n```'

        resultado = _extraer_json_seguro(respuesta)

        self.assertEqual(resultado, {"nombre": "Variable A"})

    @patch("haapar_unla_app.services.ia_service.generar_respuesta_llm")
    def test_generar_estructura_prospectiva(self, mock_llm):
        estructura = {
            "subsistemas": [
                {"nombre": "Tecnología", "descripcion": "Subsistema tecnológico"}
            ]
        }

        contenido = {
            "variables": [
                {
                    "nombre": "Innovación tecnológica",
                    "descripcion": "Variable estratégica",
                    "tipo": "I",
                    "pestel": ["T"],
                    "importancia": 8,
                    "incertidumbre": 6,
                    "indicadores": [
                        {
                            "nombre_corto": "Innovación",
                            "descripcion": "Nivel de innovación",
                            "formula": "X/Y",
                        }
                    ],
                    "tendencias_relacionadas": [
                        {"nombre": "Digitalización", "impacto": 0.75}
                    ],
                }
            ],
            "actores": [
                {
                    "nombre": "Empresa tecnológica",
                    "descripcion": "Actor estratégico",
                    "puesto": "Proveedor",
                }
            ],
            "tendencias": [
                {
                    "nombre": "Digitalización",
                    "descripcion": "Tendencia tecnológica",
                    "tipo": "CUANTITATIVA",
                    "importancia": 7,
                    "incertidumbre": 8,
                    "indicadores": [
                        {
                            "nombre_corto": "Digitalización",
                            "descripcion": "Nivel de digitalización",
                            "formula": "X/Y",
                        }
                    ],
                }
            ],
        }

        mock_llm.side_effect = [
            {"success": True, "text": json.dumps(estructura)},
            {"success": True, "text": json.dumps(contenido)},
        ]

        generar_estructura_prospectiva(self.tema)

        sistema = Sistema.objects.get(tema=self.tema)

        subsistema = Subsistema.objects.get(sistema=sistema, nombre="Tecnología")

        variable = Variable.objects.get(
            subsistema=subsistema, nombre="Innovación tecnológica"
        )

        tendencia = TendenciaExterna.objects.get(
            subsistema=subsistema, nombre="Digitalización"
        )

        self.assertTrue(
            ActorClave.objects.filter(
                subsistema=subsistema, nombre="Empresa tecnológica"
            ).exists()
        )

        self.assertTrue(variable.pestels.filter(tipo="T").exists())

        evaluacion = EvaluacionVariable.objects.get(variable=variable, usuario=None)

        self.assertEqual(evaluacion.importancia, 8)
        self.assertEqual(evaluacion.incertidumbre, 6)

        evaluacion_tendencia = EvaluacionTendencia.objects.get(
            tendencia=tendencia, usuario=None
        )

        self.assertEqual(evaluacion_tendencia.importancia, 7)
        self.assertEqual(evaluacion_tendencia.incertidumbre, 8)

        self.assertTrue(IndicadorVariable.objects.filter(variable=variable).exists())

        self.assertTrue(
            IndicadorTendencia.objects.filter(tendencia_externa=tendencia).exists()
        )

        relacion = VariableTendencia.objects.get(variable=variable, tendencia=tendencia)

        self.assertAlmostEqual(float(relacion.impacto), 0.75)

        self.assertEqual(mock_llm.call_count, 2)

    @patch("haapar_unla_app.services.ia_service.generar_escenarios_schwartz")
    @patch("haapar_unla_app.services.ia_service.evaluar_mactor")
    @patch("haapar_unla_app.services.ia_service.generar_respuesta_llm")
    def test_generar_influencias_micmac(self, mock_llm, mock_mactor, mock_schwartz):
        sistema = Sistema.objects.create(tema=self.tema, nombre="Sistema de prueba")

        subsistema = Subsistema.objects.create(
            sistema=sistema, nombre="Subsistema de prueba"
        )

        variable_a = Variable.objects.create(
            subsistema=subsistema, nombre="Variable A", nombre_corto="A", tipo="I"
        )

        variable_b = Variable.objects.create(
            subsistema=subsistema, nombre="Variable B", nombre_corto="B", tipo="E"
        )

        mock_llm.return_value = {
            "success": True,
            "text": json.dumps(
                {
                    "influencias": [
                        {
                            "origen": 1,
                            "destino": 2,
                            "valor": 3,
                            "justificacion": "La variable A influye fuertemente sobre B.",
                        },
                        {
                            "origen": 2,
                            "destino": 1,
                            "valor": 1,
                            "justificacion": "La variable B influye débilmente sobre A.",
                        },
                    ]
                }
            ),
        }

        generar_evaluaciones_e_influencias(self.tema)

        influencia_ab = Influencia.objects.get(
            variable_origen=variable_a, variable_destino=variable_b
        )

        influencia_ba = Influencia.objects.get(
            variable_origen=variable_b, variable_destino=variable_a
        )

        self.assertEqual(influencia_ab.valor, 3)
        self.assertEqual(influencia_ba.valor, 1)

        self.assertFalse(
            Influencia.objects.filter(
                variable_origen=variable_a, variable_destino=variable_a
            ).exists()
        )

        self.assertEqual(Influencia.objects.count(), 2)

    @patch("haapar_unla_app.services.ia_service.generar_respuesta_llm")
    def test_generar_influencias_mactor(self, mock_llm):
        sistema = Sistema.objects.create(tema=self.tema, nombre="Sistema de prueba")

        subsistema = Subsistema.objects.create(
            sistema=sistema, nombre="Subsistema de prueba"
        )

        actor_a = ActorClave.objects.create(
            subsistema=subsistema,
            nombre="Actor A",
            descripcion="Actor de prueba",
            puesto="Proveedor",
        )

        actor_b = ActorClave.objects.create(
            subsistema=subsistema,
            nombre="Actor B",
            descripcion="Actor de prueba",
            puesto="Cliente",
        )

        mock_llm.return_value = {
            "success": True,
            "text": json.dumps({"matriz_mactor": [[0, 2], [3, 0]]}),
        }

        evaluar_mactor(subsistema)

        influencia_ab = InfluenciaActor.objects.get(
            actor_origen=actor_a, actor_destino=actor_b
        )

        influencia_ba = InfluenciaActor.objects.get(
            actor_origen=actor_b, actor_destino=actor_a
        )

        self.assertEqual(influencia_ab.valor, 2)
        self.assertEqual(influencia_ba.valor, 3)
        self.assertEqual(InfluenciaActor.objects.count(), 2)

    @patch("haapar_unla_app.services.ia_service.generar_respuesta_llm")
    def test_generar_escenarios_schwartz(self, mock_llm):
        sistema = Sistema.objects.create(tema=self.tema, nombre="Sistema de prueba")

        subsistema = Subsistema.objects.create(
            sistema=sistema, nombre="Subsistema de prueba"
        )

        for nombre in ["Variable A", "Variable B"]:
            Variable.objects.create(
                subsistema=subsistema, nombre=nombre, nombre_corto=nombre, tipo="I"
            )

        cuadrantes = [
            "Estrella Ascendente",
            "Experto en Evolución",
            "Retroceso Competitivo",
            "Proyección Brillante",
        ]

        descripciones = [
            "La variable A mejora y la variable B mejora.",
            "La variable A se deteriora y la variable B mejora.",
            "La variable A se deteriora y la variable B se deteriora.",
            "La variable A mejora y la variable B se deteriora.",
        ]

        escenarios = [
            {
                "cuadrante": cuadrante,
                "nombre_marketinero": f"Escenario {i}",
                "descripcion": descripciones[i - 1],
                "fortalezas": ["Fortaleza"],
                "debilidades": ["Debilidad"],
                "oportunidades": ["Oportunidad"],
                "amenazas": ["Amenaza"],
            }
            for i, cuadrante in enumerate(cuadrantes, start=1)
        ]

        mock_llm.return_value = {
            "success": True,
            "text": json.dumps({"escenarios": escenarios}),
        }

        generar_escenarios_schwartz(subsistema)

        resultados = EscenarioSchwartz.objects.filter(subsistema=subsistema)

        self.assertEqual(resultados.count(), 4)

        self.assertSetEqual(
            set(resultados.values_list("cuadrante", flat=True)), set(cuadrantes)
        )

        for escenario in resultados:
            self.assertIn("Análisis FODA", escenario.descripcion)

    @patch("haapar_unla_app.services.ia_service.generar_respuesta_llm")
    def test_ia_respuesta_json_invalida(self, mock_llm):
        mock_llm.return_value = {"success": True, "text": "Respuesta inválida sin JSON"}

        with self.assertRaisesMessage(
            Exception, "La IA no pudo generar los subsistemas correctamente."
        ):
            generar_estructura_prospectiva(self.tema)

        self.assertFalse(Sistema.objects.filter(tema=self.tema).exists())

    @patch("haapar_unla_app.services.ia_service.generar_respuesta_llm")
    def test_ia_error_comunicacion(self, mock_llm):
        mock_llm.return_value = {
            "success": False,
            "text": "",
            "error": "Error de conexión",
        }

        with self.assertRaisesMessage(
            Exception, "La IA no pudo generar los subsistemas correctamente."
        ):
            generar_estructura_prospectiva(self.tema)

        self.assertFalse(Sistema.objects.filter(tema=self.tema).exists())


class AnalisisProspectivoTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="usuario_prospectiva", password="test123"
        )

        self.client.force_login(self.user)

        self.tema = Tema.objects.create(
            user=self.user,
            nombre="Proyecto prospectivo",
            descripcion="Proyecto de prueba",
            horizonte="2030",
            territorio="Argentina",
        )

        self.sistema = Sistema.objects.create(
            tema=self.tema, nombre="Sistema de prueba"
        )

        self.subsistema = Subsistema.objects.create(
            sistema=self.sistema, nombre="Subsistema de prueba"
        )

        self.variable_a = self.crear_variable("A", "I", 9)
        self.variable_b = self.crear_variable("B", "I", 3)
        self.variable_c = self.crear_variable("C", "E", 8)
        self.variable_d = self.crear_variable("D", "E", 2)

        Influencia.objects.create(
            variable_origen=self.variable_a, variable_destino=self.variable_b, valor=3
        )

        Influencia.objects.create(
            variable_origen=self.variable_a, variable_destino=self.variable_c, valor=1
        )

        Influencia.objects.create(
            variable_origen=self.variable_b, variable_destino=self.variable_a, valor=2
        )

        Influencia.objects.create(
            variable_origen=self.variable_b, variable_destino=self.variable_c, valor=2
        )

        Influencia.objects.create(
            variable_origen=self.variable_c, variable_destino=self.variable_b, valor=1
        )

        self.cache_key = f"foda_micmac_pestel_v10_{self.subsistema.pk}"

        cache.delete(self.cache_key)
        self.addCleanup(cache.delete, self.cache_key)

    def crear_variable(self, nombre, tipo, importancia):
        variable = Variable.objects.create(
            subsistema=self.subsistema,
            nombre=nombre,
            nombre_corto=nombre,
            tipo=tipo,
            activo=True,
        )

        EvaluacionVariable.objects.create(
            variable=variable,
            usuario=self.user,
            importancia=importancia,
            incertidumbre=5,
        )

        return variable

    def obtener_respuesta(self):
        response = self.client.get(
            reverse("foda-graficos", kwargs={"subsistema_id": self.subsistema.pk})
        )

        self.assertEqual(response.status_code, 200)

        return response

    def test_calculo_micmac_directo(self):
        response = self.obtener_respuesta()

        datos = json.loads(response.context["datos_micmac"])

        self.assertEqual(datos["variables"], ["A", "B", "C", "D"])

        self.assertEqual(datos["influencia"], [4, 4, 1, 0])

        self.assertEqual(datos["dependencia"], [2, 4, 3, 0])

    def test_calculo_micmac_indirecto(self):
        response = self.obtener_respuesta()

        datos = json.loads(response.context["datos_micmac_indirecto"])

        self.assertEqual(datos["influencia"], [17, 14, 5, 0])

        self.assertEqual(datos["dependencia"], [10, 13, 13, 0])

    def test_clasificacion_foda(self):
        response = self.obtener_respuesta()

        self.assertIn(self.variable_a, response.context["fortalezas"])

        self.assertIn(self.variable_b, response.context["debilidades"])

        self.assertIn(self.variable_c, response.context["oportunidades"])

        self.assertIn(self.variable_d, response.context["amenazas"])
