# PrestamosLabs API

API FastAPI desplegada en AWS Lambda mediante Serverless Framework y
almacenada en DynamoDB.

## Requisitos

- Python 3.13
- Node.js 18.17 o posterior
- AWS CLI con credenciales configuradas
- Cuenta de AWS
- Cuenta/licencia de Serverless Framework cuando la configuración lo requiera

## Despliegue

Instalar dependencias y desplegar:

```bash
npm install
python -m pip install -r requirements.txt
npx serverless deploy --stage dev
```

El despliegue usa `us-east-1` y crea la tabla
`PrestamosLabs-prestamos-<stage>`.

## Rutas

- `GET /`: estado del servicio
- `POST /prestamos`: crear préstamo
- `GET /prestamos`: listar préstamos
- `GET /prestamos/{id}`: obtener préstamo
- `PUT /prestamos/{id}`: actualizar préstamo
- `PUT /prestamos/{id}/devolucion`: registrar devolución
- `DELETE /prestamos/{id}`: eliminar préstamo
- `GET /resumen`: resumen de préstamos activos

La documentación interactiva de OpenAPI se publica en `/docs`.

## Desarrollo local

Configurar las variables de AWS y ejecutar la API con un servidor ASGI:

```bash
python -m pip install -r requirements.txt
python -m uvicorn app:app --reload
```

## Empaquetado

```bash
npx serverless package --stage dev
```
