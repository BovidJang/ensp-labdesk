<div align="center">

# ensp-labdesk

**Crea un laboratorio de eNSP a partir de un enunciado o un diagrama, comprueba la conectividad y obtén un informe sin conexión.**

[Inglés](README.md) · [Chino simplificado](README.zh-CN.md) · **Español** · [Japonés](README.ja.md) · [Alemán](README.de.md) · [Portugués (Brasil)](README.pt-BR.md)

![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![Platform](https://img.shields.io/badge/platform-Windows-0078D4)
![eNSP](https://img.shields.io/badge/eNSP-1.2-red)
![MCP](https://img.shields.io/badge/MCP-stdio-black)

[Inicio rápido](#inicio-rápido) · [Primer laboratorio](#primer-laboratorio) · [Flujo de trabajo](#flujo-de-trabajo) · [Cómo leer el informe](#cómo-leer-el-informe) · [Referencia de herramientas](#referencia-de-herramientas) · [Solución de problemas](#solución-de-problemas)

</div>

ensp-labdesk es un servidor MCP local para Windows. Envía al agente el enunciado o una captura de la topología. El agente preparará un borrador para que lo revises en el navegador. **Antes de crear o modificar el proyecto, el agente necesita que apruebes los equipos, los puertos y las direcciones.**

![Informe de ejemplo con las redes de la sede y la sucursal, las comprobaciones de la topología y dos pruebas de conectividad](docs/images/report-overview-es.png)

*Las dos imágenes muestran datos de ejemplo y una traducción al español de la interfaz china. En el informe, selecciona un equipo para ver los cambios o un enlace para consultar sus dos extremos.*

## Inicio rápido

### Requisitos

- Usa un escritorio interactivo de Windows con un navegador predeterminado. Necesitas Windows 8.1 o posterior, Python 3.10 o posterior y Git para los comandos de instalación.
- Instala eNSP y localiza `eNSP_Client.exe`. El proyecto se desarrolló y probó con **eNSP 1.2.00.510**.
- El ejemplo de dos routers, los dispositivos inalámbricos y algunos cortafuegos requieren una versión compatible de VirtualBox e imágenes de los dispositivos. Instálalos por separado y comprueba que puedes arrancar los equipos en eNSP.

### Instalación

Abre PowerShell en la carpeta donde quieras guardar el repositorio. En los ejemplos se usa `D:\agent`.

```powershell
git clone https://github.com/BovidJang/ensp-labdesk.git
Set-Location ensp-labdesk
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Configura `D:\agent` como directorio de trabajo del agente. Las carpetas `ensp-labdesk` y `labs` deben estar al mismo nivel. Ninguna puede contener a la otra.

### Conexión del agente

Si tu cliente utiliza `mcpServers`, integra esta entrada en la configuración existente. Adapta `command`, `ENSP_HOME` y `ENSP_WORKSPACE` a tu equipo. En otros clientes stdio, introduce el mismo ejecutable, los argumentos y las variables de entorno.

```json
{
  "mcpServers": {
    "ensp-labdesk": {
      "command": "D:\\agent\\ensp-labdesk\\.venv\\Scripts\\python.exe",
      "args": ["-B", "-m", "ensp_labdesk"],
      "env": {
        "ENSP_HOME": "D:\\eNSP",
        "ENSP_WORKSPACE": "D:\\agent\\labs"
      }
    }
  }
}
```

Recarga el servidor MCP en el cliente y pide al agente que compruebe la conexión sin iniciar un laboratorio.

> Ejecuta ensp_status y list_models. Dime si encontraste eNSP, dónde se guardarán los laboratorios y si está disponible el modelo AR2220.

Comprueba que `installed=true`, que `workspace` apunta a la carpeta `labs` prevista y que la lista incluye `AR2220`. Puedes continuar con `running=false` si eNSP está cerrado.

<details>
<summary>Variables de entorno y prueba de arranque manual</summary>

| Variable | Configuración |
| --- | --- |
| `ENSP_HOME` | Carpeta que contiene `eNSP_Client.exe`. Es necesaria para localizar y ejecutar el simulador. |
| `ENSP_WORKSPACE` | Se recomienda una ruta absoluta. Por defecto se usa `labs` dentro del directorio de inicio o junto al repositorio si se arranca desde él. Si el directorio ya se llama `labs`, se usa directamente. |
| `VBOX_MANAGE` | Ruta completa opcional a `VBoxManage.exe`. También se comprueban el registro de VirtualBox y la ubicación predeterminada en `Program Files`. |
| `ENSP_START_XY` | Coordenadas opcionales `x,y` del botón de arranque respecto a la esquina superior izquierda del marco exterior. Omite la variable para usar la detección automática. |

Ejecuta `.\.venv\Scripts\python.exe -B -m ensp_labdesk` en la raíz del repositorio. El servidor stdio espera la entrada del cliente y puede quedarse en silencio. Pulsa `Ctrl+C` para detener la prueba y comprueba la conexión en el cliente.

</details>

## Primer laboratorio

Copia esta petición y envíasela al agente.

> Crea en eNSP un laboratorio llamado two-routers. Conecta dos routers AR2220, AR1 y AR2, por sus interfaces GE0/0/0.
> Asigna 10.0.0.1/30 a AR1 y 10.0.0.2/30 a AR2.
> Muéstrame el borrador, el plan y los supuestos. Abre la página de revisión y espera mi aprobación. Antes de recargar eNSP, recuérdame que guarde el trabajo y pídeme permiso para cerrar la ventana.
> Haz ping de AR1 a AR2 y de AR2 a AR1. Compara la topología real con el plan y entrégame un informe HTML sin conexión con ambos resultados.

![Vista previa de solo lectura con los puertos GE0/0/0, las direcciones previstas y las dos pruebas de ping](docs/images/topology-preview-es.png)

*Los puntos rojos indican puertos previstos. El enlace del chat abre una vista de solo lectura. Envía tu decisión en la página de revisión que abre el agente en el navegador.*

1. **Revisa el borrador.** Comprueba los puertos y las IP de ambos extremos. Para pedir cambios, usa el botón izquierdo al pie de la página y descríbelos en el chat. Para aprobar, marca la casilla, pulsa el botón azul de la derecha y avisa al agente.
2. **Guarda el trabajo actual.** Al recargar, eNSP se cierra a la fuerza y se pierden los cambios sin guardar. Guarda antes de autorizar la recarga. Si el título no muestra el proyecto, comprueba también el diagrama.
3. **Abre el informe.** Revisa la validación estática, la comparación con el plan y ambos pings. La ruta del ejemplo es `D:\agent\labs\two-routers\two-routers.report.html`. `reportLink` apunta a un archivo local. Para compartirlo con otro equipo, copia el HTML.

## Flujo de trabajo

```mermaid
flowchart LR
  A[Petición] --> B[Borrador] --> C{Revisión}
  C -->|Corregir| B
  C -->|Aprobar| D[Crear y validar] --> E[Iniciar y configurar] --> F[Verificar e informar]
```

### Cómo ejecuta el agente un laboratorio

1. **Preparar el plan.** Llama a `plan_reference` con `<nombre>.topo`, la petición completa sin datos sensibles, el resumen y los supuestos. Solo se generan el plan y la vista previa. En las llamadas siguientes usa `topo` como `topo_path` y `taskId` como `task_id`.
2. **Esperar la revisión.** Muestra todo el contenido de `previewMarkdown` en el chat, llama a `plan_review` y espera la respuesta. Nunca pulses botones en nombre del usuario, simules la aprobación ni consultes el estado en bucle. La creación del proyecto, las modificaciones, el arranque, la configuración, las pruebas y el informe requieren aprobación previa.
3. **Confirmar la versión.** Tras la respuesta, comprueba con `task_status` que `reviewStatus=approved`. Para un plan nuevo de esta sesión usa `plan_confirm(accepted=true)`. Si se rechaza, pregunta qué cambiar y vuelve a presentar el borrador corregido.
4. **Construir la topología.** Usa `topo_create` para un proyecto nuevo o edita el existente. Conserva las coordenadas y los puertos aprobados. Ejecuta `topo_validate` y compara con `topo_diff`. Editar el archivo invalida la asociación con la ventana y las pruebas anteriores.
5. **Arrancar y configurar.** Con permiso para cerrar la ventana anterior, llama a `ensp_reload_topo(confirm_close=true)`. Si `requiresProjectConfirmation=true`, pide al usuario que compruebe el diagrama antes de pasar `confirm_project=true` a `ensp_start_devices`. Verifica las consolas antes de usar `device_push_config`.
6. **Verificar y entregar.** Para planes estructurados usa `lab_verify`. Comprueba por separado `ok`, `errorCode` y `verification.passed`. Corrige los fallos y repite las pruebas. Si pasan, llama a `write_task_report` y envía `reportLink`.

**Para retomar un plan guardado**, llama a `task_status(refresh_preview=true)`, muestra la vista previa completa y vuelve a abrir la página de revisión. Espera la respuesta y comprueba `reviewStatus=approved` con `task_status`. Tras reiniciar el servidor, usa `task_resume(accepted=true)`, conserva el nuevo `taskId`, recarga el proyecto existente y vuelve a verificarlo. Sigue `allowedActions` y `recommendedAction`.

## Funciones y límites

| Área | Qué hacen el agente y el servidor | Qué debes hacer |
| --- | --- | --- |
| Diagrama de referencia | El agente interpreta el enunciado o la captura. El servidor dibuja el borrador, edita el proyecto y comprueba puertos y direcciones. | Revisa en el navegador los modelos, las interfaces y las subredes propuestas. |
| Routers y switches | Arrancan en segundo plano sin mover el ratón. La consola permite configurar, guardar y leer respuestas. | Mantén la ventana de eNSP sin minimizar y cierra los cuadros de diálogo que bloqueen la operación. |
| Terminales y redes inalámbricas | PC, Server, Client y STA admiten dirección, máscara y puerta de enlace. STA solo admite conexión inalámbrica. | En laboratorios sin consola, verifica la conectividad manualmente. |
| Cloud y Server | Añaden equipos y ajustan las propiedades compatibles. | Asocia Cloud a un adaptador físico y configura los servicios DNS, HTTP y FTP de Server en eNSP. |

Consulta `list_models` para conocer los modelos, los rangos de interfaces y la disponibilidad de consola.

## Directorio del laboratorio

Para un laboratorio nuevo, `two-routers.topo` selecciona `labs\two-routers\two-routers.topo`. Se respetan las subcarpetas explícitas y los proyectos antiguos sin subcarpeta. Usa `workspace` de `ensp_status` como raíz y las rutas absolutas `taskDir` y `topo` de `plan_reference` para la tarea.

| Archivo | Contenido |
| --- | --- |
| `<name>.preview.html` | Borrador sin conexión de solo lectura con zoom, desplazamiento e impresión |
| `<name>.plan.json` | Requisitos, plan, supuestos y confirmación. Al reiniciar se requiere otra revisión |
| `<name>.topo` | Proyecto editable de eNSP creado tras la aprobación |
| `<name>.journal.jsonl` | Cambios de topología, arranque, configuración, comandos y pruebas |
| `<name>.report.html` | Informe autónomo con iconos, estilos, scripts y datos integrados |
| `ui-buttons.json` | Posición del botón de arranque y tamaño de la ventana para el modo de mensajes de Windows |

**Guarda todos los archivos del laboratorio en su `taskDir`.** Antes de la primera llamada, procesa las imágenes en `labs\<nombre>\`. Incluye capturas, recortes, scripts, configuraciones, puentes, registros, dependencias temporales y cachés. Ejecuta las utilidades desde la carpeta de la tarea con `python -B`. Mantén estos archivos fuera del repositorio MCP, `.tmp` y `.venv`. No instales dependencias del laboratorio en el entorno MCP. El servidor rechaza escrituras fuera de la raíz o mediante enlaces que redirigen archivos. El agente debe aplicar las mismas reglas a comandos externos.

### Cómo leer el informe

- **Resumen.** Muestra pruebas superadas y pendientes, conectividad reciente, problemas y petición original. Selecciona un resultado enlazado para ver las pruebas del equipo.
- **Mapa.** Alterna entre anotaciones y coordenadas originales de eNSP. Verde indica que los estados físico y de protocolo están activos, rojo que alguno está inactivo y gris que se desconoce el estado. Selecciona un enlace para consultar interfaces, direcciones, VLAN y fuentes de ambos extremos.
- **Equipos.** Busca por nombre, IP, VLAN o protocolo. Selecciona un equipo para ver los cambios, comandos, guardados, configuración actual y pruebas. Las insignias azules cuentan también los intentos fallidos.

La exportación usa `collect_live=true` por defecto y consulta solo el proyecto vinculado. Las direcciones se toman primero del resumen de interfaces, luego de la configuración en ejecución y finalmente de comandos correctos. Los terminales usan los valores del proyecto. Las anotaciones y los registros previos a una edición sirven de contexto histórico. Si el proyecto entregado sigue intacto, la sesión autorizada puede recuperar el enlace con `task_status`.

## Referencia de herramientas

Despliega cada grupo para consultar las 35 herramientas. Respeta `allowedActions`, `mustStop` y `requiresUserConfirmation`. El cliente muestra todos los argumentos de cada herramienta.

<details>
<summary>Entorno, revisión y recuperación (10 herramientas)</summary>

| Herramienta | Función |
| --- | --- |
| `ensp_status` | Muestra la raíz, la ruta del cliente, el proceso, las ventanas y los puertos de consola abiertos entre 2000 y 2099. |
| `list_models` | Enumera modelos, rangos de interfaces y compatibilidad con la consola. |
| `plan_reference` | Registra el plan y devuelve `taskId`, `topo`, `taskDir`, `previewHtml` y `previewMarkdown`. |
| `plan_review` | Abre o reutiliza la página local temporal de revisión en el navegador predeterminado. |
| `plan_confirm` | Registra la aprobación del usuario para esta versión. `accepted=false` revoca la autorización. |
| `task_status` | Consulta el estado sin escribir. `refresh_preview=true` regenera solo la vista previa y conserva el plan, el proyecto y la autorización. |
| `task_resume` | Tras reiniciar y repetir la revisión, asigna un ID nuevo y descarta la asociación con la ventana y la verificación anteriores. |
| `task_checkpoint` | Guarda la topología en disco y sus anotaciones con un `title` opcional. Devuelve `checkpointId`. |
| `task_rollback` | Con permiso, usa `confirm=true` y `checkpoint_id` para crear una copia de seguridad y restaurar el punto elegido. |
| `task_reset` | Con permiso y `confirm=true`, guarda una copia y crea una topología vacía. Conserva los requisitos y los puntos de control. |

Los puntos de control cubren solo archivos en disco. La restauración y el reinicio de la topología dejan intactas la memoria de las máquinas virtuales y la configuración en ejecución. Recarga el proyecto después. Las ediciones y los cambios de nombre conservan el historial. Restaurar, restablecer o sustituir el proyecto externamente inicia otro historial.

</details>

<details>
<summary>Creación, edición y validación de topologías (13 herramientas)</summary>

| Herramienta | Función |
| --- | --- |
| `topo_create` | Crea un proyecto vacío. Si ya existe, continúa editándolo. |
| `topo_add_devices` | Añade equipos con `name`, `model` y coordenadas centrales opcionales `x` e `y`. |
| `topo_connect` | Conecta `left` y `right`. Indica `leftPort` y `rightPort` como `GE0/0/0`, `GigabitEthernet0/0/0` o `G0/0/0`, u omítelos para elegir puertos libres. No admite conectar un puerto serie a Ethernet. |
| `topo_set_terminal` | Actualiza un terminal. Acepta máscaras como `24` o `255.255.255.0`. |
| `topo_set_terminals` | Valida todo el lote `terminals` antes de escribirlo de una sola vez. |
| `topo_update_device` | Localiza el equipo por `name` y modifica `new_name`, las coordenadas o `terminal` conservando el ID y los enlaces. |
| `topo_disconnect` | Desconecta un enlace identificado de forma única. Distingue los enlaces paralelos con `left_port` y `right_port`. |
| `topo_remove_device` | Tras la confirmación, elimina el equipo y sus enlaces con `name` y `confirm=true`. |
| `topo_inspect` | Lee equipos, consolas, interfaces libres, parámetros de terminales y enlaces del archivo. |
| `topo_validate` | Comprueba equipos, consolas, ocupación de puertos, enlaces, direcciones y puertas de enlace. |
| `topo_diff` | Compara el proyecto con `expected`, el plan estructurado guardado o un diagrama Mermaid sencillo. |
| `topo_auto_layout` | Distribuye por capas con `columns=4` por defecto. |
| `topo_add_label` | Añade una anotación nativa `txttip` con `text`, `x` e `y`. Para exportar un SVG aparte, usa `export_svg=true`. |

PC, Server, Client y STA admiten `ip`, `mask` y `gateway`. Los tres primeros admiten `dns1`. Solo PC admite `dns2` y `dhcp`. Se conservan los campos omitidos. Una cadena vacía borra una dirección y `dhcp=false` desactiva la asignación automática. Configura interfaces de routers y switches con `device_push_config`.

</details>

<details>
<summary>Arranque, consulta y configuración de equipos (6 herramientas)</summary>

| Herramienta | Función |
| --- | --- |
| `ensp_reload_topo` | Con permiso, fuerza el cierre del cliente anterior y abre el proyecto. Requiere `confirm_close=true`. |
| `ensp_start_devices` | Arranca en segundo plano con una espera predeterminada de 120 segundos. Consulta `ready`, `allReady`, `failures` y `restarts`. |
| `device_status_batch` | Consulta consolas del proyecto actual. `targets` limita la selección. Lee hasta cuatro consolas a la vez y serializa las operaciones por puerto. |
| `device_exec` | En el proyecto confirmado y arrancado, indica el nombre o puerto de consola en `target`. Solo acepta `display`, `dis` o `return`, un comando por línea. |
| `device_push_config` | Entra en la vista del sistema, manda los comandos en orden y guarda por defecto. Omite `system-view`, `return` y `save`. Se detiene ante un error. Los comandos anteriores pueden haber surtido efecto. |
| `device_save_config` | Guarda la configuración actual sin repetir comandos. |

Con `start_x=-1` y `start_y=-1`, Windows PowerShell prueba primero `InvokePattern` de UI Automation. Si la barra de herramientas no ofrece un botón invocable, envía mensajes directos a la ventana de eNSP. Reutiliza o recalcula la posición según el tamaño del área cliente. Indica ambas coordenadas o `ENSP_START_XY` para usar mensajes directamente. Si UIA agota el tiempo o devuelve un resultado incierto, se detiene para evitar duplicados.

`startMethod` indica `uia` o `win32`. `mouse=false` confirma que no se movió el ratón. Mantén una única ventana de eNSP sin minimizar, aunque esté cubierta. Solo se gestionan clones con nombre reconocido y UUID del dispositivo correspondiente. Se excluyen plantillas como `AR_Base`. Si un router queda bloqueado al cargar, se puede reintentar una vez con su propio clon.

</details>

<details>
<summary>Pruebas, verificación y entrega (6 herramientas)</summary>

| Herramienta | Función |
| --- | --- |
| `device_probe` | Hace ping a una IPv4 del laboratorio o consulta `interface`, `route`, `vlan`, `arp` o `config` mediante `checks`. |
| `device_verify` | Verifica un equipo con `ping` o `expect`. Busca el texto literal en la salida con datos sensibles ocultos. |
| `lab_verify` | Integra validación estática, comparación con el plan, pruebas previstas y adicionales y `manual_results`. |
| `lab_snapshot` | Guarda el estado en JSON y un SVG anotado. Con permiso, usa `screenshot=true` y `confirm_capture=true` para capturar solo la ventana asociada. |
| `report_preview` | Devuelve HTML sin escribir archivos ni cambiar de etapa. Usa `collect_live=false` por defecto. |
| `write_task_report` | Devuelve la ruta absoluta `report` y el enlace local `reportLink`. Añade notas con `problems`. |

- El destino del ping debe figurar en los terminales actuales, las interfaces configuradas correctamente, `expected.devices[].ip` o `expected.checks[].ping` del plan aprobado. Una pérdida parcial provoca un reintento. La respuesta final debe ser válida y mostrar pérdida cero, por ejemplo `0.00%`. Consultar el estado por sí solo no completa la verificación.
- `lab_verify(snapshot=true)` guarda JSON y SVG. Añade `confirm_capture=true` solo con autorización. El informe enumera los archivos de las instantáneas. **Las capturas y copias originales del proyecto conservan los datos sensibles.** Revisa su contenido y evita credenciales de producción, pues el filtrado de texto es limitado.
- Repite las pruebas tras cambiar la configuración. Solo con permiso explícito puedes usar `accept_incomplete=true` para exportar un informe marcado como incompleto. La tarea queda abierta.

</details>

### Ejemplos de argumentos

<details>
<summary>Argumentos completos de plan_reference para dos routers</summary>

```json
{
  "topo_path": "two-routers.topo",
  "mermaid": "",
  "task_requirements": "Crea en eNSP un laboratorio llamado two-routers. Conecta dos routers AR2220, AR1 y AR2, por sus interfaces GE0/0/0. Asigna 10.0.0.1/30 a AR1 y 10.0.0.2/30 a AR2. Muéstrame el borrador, el plan y los supuestos. Abre la página de revisión y espera mi aprobación. Antes de recargar eNSP, recuérdame que guarde el trabajo y pídeme permiso para cerrar la ventana. Haz ping de AR1 a AR2 y de AR2 a AR1. Compara la topología real con el plan y entrégame un informe HTML sin conexión con ambos resultados.",
  "summary": "Conecta GE0/0/0 de AR1 (10.0.0.1/30) con GE0/0/0 de AR2 (10.0.0.2/30).",
  "assumptions": [],
  "expected": {
    "devices": [
      {"name": "AR1", "model": "AR2220", "x": 180, "y": 160},
      {"name": "AR2", "model": "AR2220", "x": 600, "y": 160}
    ],
    "links": [
      {"left": "AR1", "leftPort": "GE0/0/0", "right": "AR2", "rightPort": "GE0/0/0"}
    ],
    "checks": [
      {"target": "AR1", "ping": "10.0.0.2"},
      {"target": "AR2", "ping": "10.0.0.1"}
    ]
  },
  "drawing": {
    "title": "Dos routers · Ejemplo",
    "notes": {"AR1": "Sede central", "AR2": "Sucursal"},
    "zones": [{"name": "Tránsito", "members": ["AR1", "AR2"], "subnet": "10.0.0.0/30"}],
    "linkLabels": [
      {"caption": "Punto a punto", "leftAddress": "10.0.0.1/30", "rightAddress": "10.0.0.2/30"}
    ]
  }
}
```

- Adapta los datos al enunciado. Usa preferentemente `mermaid=""` con `expected.devices` y `expected.links`. Indica los centros `x` e `y` de la imagen o déjalos para la distribución automática. En Mermaid sencillo, pasa el diagrama sin delimitadores de código y mantén la coherencia de identificadores, enlaces y etiquetas.
- `drawing` solo define anotaciones. `linkLabels` debe respetar el orden y la longitud de `expected.links`. Usa `{}` para enlaces sin etiqueta. `leftAddress` y `rightAddress` corresponden a los extremos declarados. Configura las interfaces reales después y declara ambos sentidos en `checks`.

</details>

<details>
<summary>Topología prevista y comprobación manual de un router y un PC</summary>

```json
{
  "devices": [
    {"name": "R1", "model": "AR2220"},
    {"name": "PC1", "model": "PC", "ip": "192.0.2.2", "mask": 24}
  ],
  "links": [{"left": "R1", "right": "PC1", "leftPort": "GE0/0/0"}],
  "checks": [
    {"target": "R1", "ping": "192.0.2.2", "expect": {"interface": "192.0.2.1/24"}}
  ],
  "manual": ["Comprobar la pantalla del terminal"]
}
```

Los nombres deben coincidir exactamente. Solo se comparan las propiedades indicadas. Omite `links` para saltar la comparación o usa `links=[]` para exigir que no haya enlaces. Después de revisar la pantalla, pasa `manual_results={"Comprobar la pantalla del terminal":true}` a `lab_verify` con el valor booleano real.

Si faltan tanto pruebas de dispositivos como elementos manuales, comprueba la conectividad en un laboratorio de terminales o los requisitos del laboratorio si hay consolas. Copia las claves de `manualRequired` a `manual_results` sin traducirlas. Con solo terminales se omite la consulta de consolas y se devuelve `allReady=false`. Verifica la conectividad manualmente.

</details>

## Solución de problemas

| Síntoma o error | Qué hacer |
| --- | --- |
| No se encuentra eNSP o la carpeta es incorrecta | Comprueba que `command` apunta al `python.exe` del entorno virtual, que `ENSP_HOME` contiene `eNSP_Client.exe` y que el repositorio y los laboratorios están separados. Recarga MCP y llama a `ensp_status`. |
| `REVIEW_UNAVAILABLE` / `REVIEW_EXPIRED` | Revisa el escritorio interactivo y el navegador predeterminado. La página caduca en diez minutos. Si caduca o se cierra sin aprobar, muestra de nuevo la vista previa y solicita otra revisión. |
| `PLAN_REQUIRED` / `PLAN_NOT_CONFIRMED` | Revisa la ruta. Si falta el plan, empieza con `plan_reference`. Si existe, consulta la versión y la revisión con `task_status`. |
| `TASK_EXPIRED` / `TASK_BUSY` | Si el ID caducó, consulta el estado sin el antiguo `task_id` y sigue el procedimiento de recuperación si se reinició el servicio. Si está ocupado, espera a que termine la operación. |
| `CONFIRMATION_REQUIRED` / `INVALID_STAGE` | Consulta `allowedActions` y `requiresUserConfirmation`. Identifica la operación que necesita permiso y continúa según la etapa. |
| `TOPO_ALREADY_EXISTS` / `INVALID_TOPOLOGY` | Inspecciona el proyecto con `topo_inspect` y corrige los errores de `topo_validate` sin volver a crearlo. |
| `WINDOW_NOT_READY` / `DEVICE_TIMEOUT` | Mantén una sola ventana de eNSP sin minimizar y cierra los diálogos. Revisa `failures` y el estado de los equipos antes de reintentar. |
| Error 40 de eNSP o switch sin consola | Revisa las entradas nuevas del registro. `Raw-mode is unavailable` apunta a un conflicto con Hyper-V. En switches, comprueba los controladores WinPcap y Npcap. |
| `CONFIG_FAILED` / `RESULT_UNKNOWN` | Comprueba con `device_exec` qué comandos se aplicaron. Evita repetir el lote automáticamente. |
| `SAVE_FAILED` / `SAVE_UNCONFIRMED` | `applied=true` junto con `saved=false` indica que se enviaron los cambios y falta confirmar el guardado. Revisa el equipo y usa `device_save_config` si procede. |
| `VERIFY_FAILED` | Consulta `results` y `manualRequired`, corrige los fallos, aporta los resultados manuales y repite la verificación. |
| Registro dañado al exportar | El registro separa tareas y etapas de edición. Se puede recuperar una última línea truncada. Una línea intermedia dañada bloquea la exportación. Conserva el original y compara la línea indicada con una copia. |

## Desarrollo

Ejecuta las pruebas desde el directorio del repositorio.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Las pruebas usan directorios temporales que se eliminan automáticamente. Cubren la recuperación entre procesos stdio, la aprobación, la numeración de interfaces, las direcciones del informe, los reintentos de ping, la paginación y el diagnóstico de arranque. Los equipos, las máquinas virtuales y el escritorio se simulan. Verifica la compatibilidad en tu instalación de eNSP.

## Licencia y aviso

Copyright © 2026 BovidJang. Distribuido bajo la [licencia MIT](LICENSE).

ensp-labdesk es un proyecto comunitario independiente, sin afiliación ni autorización de Huawei o del equipo oficial de eNSP. Los nombres de productos pertenecen a sus respectivos titulares. Obtén eNSP, VirtualBox y las imágenes de los dispositivos por separado de fuentes legítimas y respeta sus licencias.
