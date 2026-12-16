# HAAPAR_UNLa

Aplicación web de asistencia al análisis prospectivo, desarrollada con Django e integrada con inteligencia artificial generativa.

## Descripción

HAAPAR_UNLa fue desarrollada como Trabajo Final Integrador de la Licenciatura en Sistemas de la Universidad Nacional de Lanús (UNLa), destinada al Posgrado de Prospectiva Estratégica de la Universidad de Ciencias Empresariales y Sociales (UCES).

Su objetivo es asistir determinadas etapas del proceso de prospectiva estratégica mediante la centralización de la información, la integración de técnicas de análisis y la generación de propuestas iniciales con inteligencia artificial. El usuario conserva la responsabilidad de revisar y validar la información obtenida.

## Funcionalidades

- Registro, autenticación y gestión de usuarios.
- Creación y gestión de proyectos propios y compartidos con colaboradores.
- Organización de los estudios en sistemas y subsistemas.
- Gestión de variables, actores clave, tendencias externas e indicadores.
- Evaluación de importancia e incertidumbre y edición manual de relaciones de influencia.
- Análisis PESTEL, MICMAC, relaciones de influencia entre actores (MACTOR), FODA y propuestas de escenarios mediante los ejes de Peter Schwartz.
- Visualización interactiva de matrices y gráficos por subsistema.
- Historial de operaciones y registro de interacciones con el servicio de IA.

## Tecnologías

| Componente | Tecnologías |
| --- | --- |
| Backend | Python 3.12, Django 5.1.6 |
| Frontend | Django Templates, HTML5, CSS, JavaScript, Bootstrap 5.3 |
| Visualizaciones | Chart.js, Highcharts |
| Base de datos | PostgreSQL |
| Inteligencia artificial | OpenRouter, Llama 3.1 8B Instruct |
| API REST | Django REST Framework |
| Herramientas | Git, GitHub, Docker, Docker Compose |

## Arquitectura e integración con IA

La aplicación separa la presentación, la lógica de aplicación, la persistencia y la comunicación con servicios externos mediante los modelos, las vistas, las plantillas y los módulos de servicios de Django.

El backend construye prompts a partir de la información del estudio y se comunica con el modelo de lenguaje mediante la API de OpenRouter. La IA asiste en la generación de subsistemas, variables, actores, tendencias, evaluaciones, relaciones de influencia y propuestas de escenarios.

Las respuestas estructuradas se solicitan en formato JSON y se procesan antes de incorporar la información al sistema. Se aplican controles de estructura y valores, mecanismos de reintento y registro de interacciones mediante el modelo `IAInteraction`.

Los cálculos y las visualizaciones se organizan por subsistema. Las propuestas de IA y los valores de respaldo utilizados en determinados procesos requieren revisión por parte del usuario.

## Instalación y ejecución local

### Requisitos

- Python 3.12
- PostgreSQL
- Git
- Una clave de acceso a OpenRouter
- Conexión a Internet para el servicio de IA y los recursos frontend externos

### 1. Clonar el repositorio

```bash
git clone https://github.com/NicolasPerezUNLaSMN/HAAPAR_UNLa.git
cd HAAPAR_UNLa
```

### 2. Crear y activar el entorno virtual

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Windows (CMD):**

```bat
python -m venv .venv
.venv\Scripts\activate.bat
```

**Linux o macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Instalar las dependencias

```bash
python -m pip install -r requirements.txt
```

### 4. Configurar las variables de entorno

Crear un archivo `.env` en la raíz del proyecto, junto a `manage.py`:

```env
SECRET_KEY=reemplazar_por_una_clave_secreta
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1

DB_NAME=haapar_unla
DB_USER=haapar
DB_PASSWORD=reemplazar_por_una_contrasena
DB_HOST=localhost
DB_PORT=5432

AI_PROVIDER=openrouter
API_KEY_OPENROUTER=reemplazar_por_tu_clave
```

Generar una clave secreta de Django mediante:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Obtener la clave de IA en [OpenRouter](https://openrouter.ai/). El modelo predeterminado se define en `haapar_unla_app/services/ai_client.py`.

**No incluir credenciales reales ni subir el archivo `.env` al repositorio.**

### 5. Configurar la base de datos

Iniciar PostgreSQL y crear la base de datos y el usuario indicados en el archivo `.env`, mediante pgAdmin o una consola SQL con permisos de administración. Si todavía no existen, se pueden crear con:

```sql
CREATE USER haapar WITH PASSWORD 'reemplazar_por_una_contrasena';
CREATE DATABASE haapar_unla OWNER haapar;
```

Ejecutar las migraciones:

```bash
python manage.py migrate
```

Opcionalmente, crear un usuario administrador:

```bash
python manage.py createsuperuser
```

### 6. Iniciar la aplicación

```bash
python manage.py runserver
```

Acceder a [http://127.0.0.1:8000/](http://127.0.0.1:8000/).

En desarrollo, los correos de recuperación de contraseña se muestran en la consola de Django.

## Ejecución con Docker

El proyecto incluye un `Dockerfile` y un archivo `docker-compose.yml`, que permiten ejecutar la aplicación y PostgreSQL 15 en contenedores.

1. Configurar el archivo `.env` según el ejemplo anterior, utilizando `DB_HOST=db`.
2. Antes de construir la imagen, crear un archivo `.dockerignore` que excluya `.env`, `.git`, `.venv`, `venv` y `__pycache__`.
3. Ejecutar:

```bash
docker compose up --build
```

La aplicación estará disponible en [http://localhost:8000/](http://localhost:8000/). Las migraciones se ejecutan al iniciar el servicio web. Si PostgreSQL aún no está disponible en el primer inicio, esperar su inicialización y ejecutar `docker compose restart web`.

Crear un administrador, si se requiere:

```bash
docker compose exec web python manage.py createsuperuser
```

Detener los servicios conservando los datos:

```bash
docker compose down
```

## Estructura del proyecto

```text
HAAPAR_UNLa/
├── manage.py
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── README.md
├── haapar_unla/
│   ├── settings.py
│   └── urls.py
└── haapar_unla_app/
    ├── models/          # Modelos y relaciones de datos
    ├── views/           # Vistas por contexto funcional
    ├── services/        # Integración con IA y reintentos
    ├── templates/       # Plantillas HTML
    ├── static/          # Recursos estáticos
    ├── migrations/      # Migraciones de la base de datos
    ├── api.py
    ├── serializers.py
    ├── forms.py
    ├── admin.py
    └── tests.py         # Pruebas automatizadas
```

## API REST

Como funcionalidad complementaria, Django REST Framework permite acceder a determinados recursos mediante solicitudes HTTP y respuestas JSON. Las rutas utilizan autenticación mediante token.

| Endpoint | Descripción |
| --- | --- |
| `/api/proyectos/` | Consulta de proyectos propios y compartidos; creación y gestión de proyectos propios. |
| `/api/temas/` | Consulta de temas propios activos. |
| `/api/variables/` | Acceso a variables activas. |
| `/api/foda/<tema_id>/` | Consulta de información del tema y sus variables. |

El endpoint de FODA devuelve información de base, no la clasificación FODA calculada. La API no interviene en la comunicación con OpenRouter. Antes de exponerla públicamente se deben revisar los permisos, en particular el acceso a variables de proyectos ajenos.

## Pruebas

Las pruebas automatizadas se encuentran en `haapar_unla_app/tests.py` y abarcan modelos, integridad de datos, vistas, API REST, procesamiento de respuestas de IA y cálculos prospectivos. Se utilizan respuestas simuladas mediante `unittest.mock` para las pruebas de integración de IA.

Ejecutar las pruebas:

```bash
python manage.py test haapar_unla_app --verbosity=2
```

Django crea una base de datos independiente para las pruebas; el usuario de PostgreSQL debe contar con los permisos necesarios para crearla.

En Docker:

```bash
docker compose exec web python manage.py test haapar_unla_app --verbosity=2
```

## Consideraciones de seguridad

La configuración incluida está orientada al desarrollo local. Para un despliegue en producción deben revisarse las autorizaciones, las variables de entorno, HTTPS, la configuración de correo y archivos estáticos, y desactivarse `DEBUG`. Utilizar un servidor adecuado para producción en lugar de `runserver`.

La información enviada al servicio externo de IA debe respetar las condiciones de tratamiento de datos correspondientes.

## Documentación

La documentación técnica y metodológica del sistema se complementa con el Trabajo Final Integrador, el código fuente y las pruebas automatizadas del proyecto.
