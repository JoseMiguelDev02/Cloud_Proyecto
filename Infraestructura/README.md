# Infraestructura como código – PrestamosLabs

## Descripción

El archivo `infraestructura.yml` contiene una plantilla de AWS CloudFormation que permite reproducir la infraestructura de red y cómputo del proyecto PrestamosLabs.

## Recursos definidos

- VPC con CIDR 10.0.0.0/16.
- Subred pública con CIDR 10.0.1.0/24.
- Internet Gateway.
- Tabla de rutas pública y sus asociaciones.
- Security Group con acceso SSH restringido.
- Instancia EC2 t3.micro con Amazon Linux 2023.
- Volumen EBS gp3 de 8 GiB cifrado.

## Requisitos previos

- Cuenta de AWS.
- Región us-east-1 (N. Virginia).
- Par de claves EC2 existente.
- Dirección IP pública autorizada para SSH.

## Parámetros

| Parámetro | Descripción |
|---|---|
| AllowedSSHIp | Dirección IP autorizada en formato CIDR /32. |
| AmiId | Identificador de la imagen de Amazon Linux 2023. |
| KeyPairName | Nombre del par de claves existente. |

## Procedimiento de despliegue

1. Ingresar a AWS CloudFormation.
2. Seleccionar Create stack.
3. Cargar el archivo infraestructura.yml.
4. Asignar un nombre al stack.
5. Configurar los parámetros solicitados.
6. Revisar la configuración y crear el stack.
7. Esperar a que finalice el aprovisionamiento de los recursos.

## Estado de validación

La infraestructura original fue aprovisionada manualmente desde la consola de AWS y se verificó su conectividad mediante SSH y acceso a Internet.

Posteriormente, se elaboró esta plantilla como mecanismo de automatización y reproducibilidad. La plantilla superó la validación inicial de carga en CloudFormation, pero no se ejecutó para evitar duplicar los recursos existentes y generar costos adicionales.

La infraestructura serverless del backend se administra de manera independiente mediante Serverless Framework y su archivo serverless.yml.