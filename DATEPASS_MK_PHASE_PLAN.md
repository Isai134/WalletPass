# DatePass - Plan de MK e implementacion por fases

Fecha base: 2026-07-03  
Objetivo del documento: guiar cada siguiente chat por una fase concreta, con objetivos claros, entregables medibles y cambios incrementales que no rompan el MVP actual.

## Como usar este archivo con Codex

1. Abrir un nuevo chat y decir: `Continuemos con la Fase N del archivo DATEPASS_MK_PHASE_PLAN.md`.
2. Codex debe leer este archivo, revisar el estado actual del repo y tocar solo los archivos necesarios para esa fase.
3. Cada fase debe terminar con pruebas o verificacion manual clara, y con una nota de que queda listo para la siguiente fase.
4. Si una fase descubre un bloqueo, se documenta aqui y se divide en un paso menor. No se reescribe el flujo anterior.

## Estado actual del producto

DatePass ya tiene un MVP funcional, no es solo una idea.

- Backend en FastAPI desplegable como Lambda container con API Gateway.
- Creacion de DatePass desde `/create`.
- API de creacion en `POST /api/datepasses`.
- Link publico del invitado en `/d/{id}/{recipient_token}` sin cuenta.
- Respuesta del invitado: aceptar, rechazar o proponer cambio.
- Panel del creador en `/manage/{id}/{creator_token}`.
- Flujo de pago demo en `/checkout/demo/{id}/{creator_token}`.
- Flujo post-cita en `/complete/{id}/{recipient_token}`.
- DatePass Completed en `/completed/{id}/{recipient_token}`.
- Imagen compartible en `/completed/{id}/{recipient_token}/share.png`.
- Generacion de Apple Wallet pass y almacenamiento privado en S3.
- DatePass Memories privado en `/admin/memories/new`.
- Tests existentes para flujo, fotos, memories y estructura de paquete.

## Diagnostico MK/producto

Lo que ya comunica bien:

- La idea central ya existe: crear, enviar, responder, completar y conservar una cita.
- El link publico sin cuenta reduce friccion para la persona invitada.
- Wallet, fotos y share PNG dan una razon real para guardar el recuerdo.
- El estado de la invitacion ya esta modelado en backend.

Lo que falta para convertir mejor:

- Falta una landing en `/` que explique DatePass visualmente en segundos.
- El flujo de creacion aun se siente como formulario, no como disenar una invitacion.
- La experiencia del invitado necesita mas ceremonia emocional y menos lenguaje frio.
- El panel del creador todavia parece una pagina de estado, no una guia del proximo paso.
- Completed y Memories necesitan sentirse como coleccion, no como pantallas sueltas.
- Falta instrumentar el embudo de MK: visita, crear, compartir, abrir, responder, completar, compartir recuerdo.
- Falta definir oferta comercial: free, paid demo y version pagada real.

## Principios no negociables

- No reescribir backend si el contrato actual sirve.
- No eliminar endpoints existentes.
- No romper URLs compartidas.
- No cambiar tokens de recipient/creator sin migracion.
- No introducir autenticacion obligatoria para el invitado.
- No convertirlo en dashboard corporativo.
- Cada fase debe dejar el producto usable.
- Cada cambio visual debe respetar mobile-first.
- Cada fase debe tener criterios de aceptacion verificables.

## Norte de posicionamiento

Frase guia:

> Convierte una invitacion en un recuerdo.

Promesa:

DatePass ayuda a preparar una cita especial, enviarla como pase privado y conservarla como parte de una historia.

Audiencia inicial:

- Personas que quieren invitar a alguien de forma mas memorable que un mensaje.
- Parejas que quieren guardar citas importantes.
- Usuarios que comparten planes por WhatsApp, Instagram, iMessage o links directos.

Diferenciador:

- No es un calendario.
- No es una tarjeta generica.
- No es una landing romantica decorativa.
- Es un pase coleccionable que acompana el ciclo completo: invitacion, respuesta, cita y recuerdo.

## Fases

### Fase 0 - Baseline y proteccion del MVP

Estado: pendiente

Objetivo MK/producto:
Evitar que el redisenio rompa lo que ya convierte: crear, compartir, responder, completar y descargar Wallet.

Lo que ya tenemos:

- Tests de flujo en `tests/test_datepass_workflow.py`.
- Plantillas HTML concentradas en `app/templates.py`.
- Estados de DatePass en `app/models.py`.
- Rutas estables documentadas en `README.md`.

Entregables:

- Confirmar que los tests actuales pasan antes de tocar frontend.
- Crear un mapa rapido de pantallas y contratos.
- Definir rutas criticas que no se deben romper.
- Tomar capturas manuales o Playwright de mobile 320px y desktop si se va a redisenar.

Archivos probables:

- `README.md`, solo si hace falta actualizar documentacion.
- `DATEPASS_MK_PHASE_PLAN.md`, para marcar esta fase como completada.

Criterios de aceptacion:

- `python -m pytest -q` pasa.
- El flujo `/create -> /manage -> /d -> respond -> /complete -> /completed` sigue disponible.
- No hay cambios visuales todavia, solo baseline.

No romper:

- `POST /api/datepasses`.
- `POST /api/datepasses/{id}/respond`.
- `POST /api/datepasses/{id}/complete`.
- Form fields actuales esperados por tests.

### Fase 1 - Sistema visual y lenguaje base

Estado: pendiente

Objetivo MK/producto:
Hacer que DatePass se sienta premium, editorial y humano en todas las pantallas existentes antes de mandar trafico.

Lo que ya podemos implementar:

- Design tokens en CSS dentro de `app/templates.py`.
- Un helper o patron reutilizable para DatePass visual.
- Estados visuales: pendiente, aceptada, cambio propuesto, rechazada, completada.
- Copy base en espanol: mas emocional, breve y especifico.
- Mejoras sin cambiar rutas ni modelos.

Entregables:

- Tokens para color, tipografia, espacio, bordes, elevacion y motion.
- Estilo DatePassCard reutilizable en create/public/manage/completed.
- Sellos visuales tipo `PENDING`, `ACCEPTED`, `COMPLETED`.
- Labels pequenos tipo `DATE`, `TIME`, `PLACE`, `STATUS`.
- Microcopy consistente.
- Soporte `prefers-reduced-motion`.

Archivos probables:

- `app/templates.py`.
- `app/datepass_templates.py`, si se ajustan nombres, moods o paletas.
- Tests de templates si cambian textos esperados.

Criterios de aceptacion:

- Las paginas siguen cargando sin errores.
- Los formularios mantienen los mismos `name` requeridos.
- Mobile 320px no tiene overflow horizontal.
- La UI no depende solo del color para comunicar estado.
- El CTA principal de cada pantalla es evidente.

No romper:

- No separar frontend en framework nuevo en esta fase.
- No agregar dependencias pesadas.
- No cambiar payloads.

### Fase 2 - Landing conversion-focused

Estado: pendiente

Objetivo MK/producto:
Que una persona entienda en menos de 5 segundos que DatePass convierte una invitacion en un recuerdo y quiera crear uno.

Lo que ya tenemos:

- No existe landing dedicada en `/`.
- Si existe `/create`, que puede ser el CTA principal.
- Ya hay ejemplos de templates: first-date, coffee, dinner.

Lo que ya podemos implementar:

- `GET /` con una landing ligera, visual y mobile-first.
- Hero con DatePass grande como protagonista.
- CTA principal: `Crear un DatePass`.
- CTA secundario: `Ver una invitacion`.
- Recorrido visual: Invite, Accept, Experience, Remember.
- Ejemplos estaticos: primera cita, cena sorpresa, picnic, aniversario, viaje, noche de peliculas.

Entregables:

- Landing sin secciones genericas de SaaS.
- Copy concreto:
  - `Convierte una invitacion en un recuerdo.`
  - `Disena una cita especial, enviala como un pase y guardala como parte de su historia.`
  - `No mandes solo la hora y el lugar.`
- Ruta de ejemplo que no requiera datos reales, o un preview estatico dentro de la landing.
- Enlaces claros hacia `/create`.

Archivos probables:

- `app/main.py`, para agregar `@app.get("/")`.
- `app/templates.py`, para `landing_page()`.
- `tests/test_datepass_workflow.py` o nuevo test simple de landing.
- `README.md`, si se documenta la nueva ruta.

Criterios de aceptacion:

- `/` responde HTML.
- El primer viewport muestra marca, promesa, DatePass visual y CTA.
- El CTA principal abre `/create`.
- La landing no bloquea ni reemplaza `/create`.
- Performance simple: sin video, sin librerias grandes, imagenes optimizadas si se agregan.

No romper:

- No convertir `/create` en landing.
- No exigir login.
- No depender de datos en DynamoDB para renderizar la landing.

### Fase 3 - Creacion como diseno, no formulario

Estado: pendiente

Objetivo MK/producto:
Aumentar activacion: que el creador sienta que esta preparando algo especial, no llenando un formulario administrativo.

Lo que ya tenemos:

- `/create` con plantilla, detalles, plan y submit.
- `POST /api/datepasses` funcional.
- Campos suficientes: template, creador, invitado, contacto, fecha, lugar, mensaje, plan.

Lo que ya podemos implementar:

- Dividir UI en pasos cortos sin cambiar el endpoint.
- Vista previa en vivo del pase.
- En desktop: editar izquierda, preview sticky derecha.
- En mobile: tabs o switch `Editar` / `Vista previa`.
- Microcopy:
  - `Para quien es esta cita?`
  - `Cuando empieza?`
  - `Donde comienza?`
  - `Dejale un mensaje`
  - `Preparar invitacion`
- Estado final con links de manage/public/pass despues de crear, o mantener redirect a manage si es mas simple.

Entregables:

- Flujo por pasos dentro de la misma pagina.
- Preview DatePass que cambia con nombre, fecha, lugar, mensaje y tema.
- Theme picker mas visual.
- Mensajes de error humanos.
- Teclados moviles correctos: email/tel/datetime.

Archivos probables:

- `app/templates.py`.
- `app/datepass_templates.py`.
- Tests que validan `name="template_id"` y `name="plan"`.

Criterios de aceptacion:

- Crear DatePass free sigue redirigiendo a manage.
- Crear paid demo sigue quedando en pending payment.
- Los inputs conservan sus `name`.
- La vista previa no impide usar el formulario en mobile.
- La pantalla no usa modales innecesarios.

No romper:

- No partir el flujo en varias rutas hasta que exista necesidad real.
- No guardar borradores en backend en esta fase.
- No agregar cuenta de usuario.

### Fase 4 - Experiencia del invitado

Estado: pendiente

Objetivo MK/producto:
Elevar el momento clave de conversion: que la persona invitada sienta que alguien preparo algo para ella y responda sin friccion.

Lo que ya tenemos:

- `/d/{id}/{recipient_token}` publico.
- Botones para aceptar, rechazar y proponer cambio.
- Estado accepted/declined/change_requested.
- Wallet pass link.
- Dinamica desbloqueada el dia de la cita.

Lo que ya podemos implementar:

- Revelacion breve del pase al cargar.
- Botones:
  - `Acepto la cita`
  - `Necesito proponer otro momento`
  - `No puedo asistir`
- Evitar `Rechazar` como primera palabra fria.
- Sello `ACCEPTED` al aceptar.
- Cuenta regresiva discreta cuando este aceptada.
- Mejor bloque para propuesta de cambio.
- Mejor estado cuando ya esta completed.

Entregables:

- DatePass centrado y legible.
- Mensaje personal visible antes de acciones.
- Estado visual no solo texto.
- CTA Wallet despues de aceptar.
- Dynamic day-of-date mejor presentado.

Archivos probables:

- `app/templates.py`.
- Posible helper en templates para countdown JS.
- Tests si cambian textos criticos.

Criterios de aceptacion:

- Invitado puede responder sin cuenta.
- `POST /api/datepasses/{id}/respond` sigue recibiendo los mismos fields.
- Link previews o GET no mutan estado.
- Mobile 320px: botones tocables y sin overflow.
- `prefers-reduced-motion` respeta usuarios sensibles a movimiento.

No romper:

- No eliminar propuesta de cambio.
- No ocultar Wallet pass.
- No cambiar token publico.

### Fase 5 - Panel del creador y loop de compartir

Estado: pendiente

Objetivo MK/producto:
Ayudar al creador a saber que hacer despues: compartir, esperar respuesta, revisar propuesta, abrir cierre o ver recuerdo.

Lo que ya tenemos:

- `/manage/{id}/{creator_token}`.
- Link publico copiable.
- Wallet pass.
- Checkout demo si aplica.
- Link a completed si ya termino.
- Bloque de propuesta de cambio.

Lo que ya podemos implementar:

- Una accion principal por estado:
  - pending payment: activar pago demo.
  - pending response: compartir invitacion.
  - change requested: revisar propuesta.
  - accepted: preparar cierre con fotos.
  - completed: ver recuerdo.
- Vista previa del pase.
- Historial compacto de cambios usando campos existentes.
- SharePanel con copy para WhatsApp/iMessage.
- Empty states con intencion.

Entregables:

- Panel emocional y simple, no dashboard.
- Copy del link listo para compartir.
- Indicador de estado claro.
- Acciones secundarias separadas: Wallet, copiar, abrir invitacion.

Archivos probables:

- `app/templates.py`.
- `app/main.py` solo si hace falta pasar mas URLs ya existentes.
- Tests si se agregan rutas o campos.

Criterios de aceptacion:

- El creador puede copiar el link.
- El link publico abre correctamente.
- El estado coincide con backend.
- Cada estado tiene un siguiente paso obvio.

No romper:

- No cambiar la proteccion por creator token.
- No agregar metricas innecesarias al panel.
- No convertirlo en admin dashboard.

### Fase 6 - Completed, Memories e historial visual

Estado: pendiente

Objetivo MK/producto:
Convertir el cierre de la cita en el principal motor de retencion y referral: algo que la gente quiera guardar o compartir.

Lo que ya tenemos:

- Upload de 1 a 3 fotos.
- Validacion JPEG/PNG y limite de tamano.
- Completed pass con fotos.
- Preview completed.
- Share PNG.
- DatePass Memories privado.

Lo que ya podemos implementar sin cambiar data model:

- Redisenar `/complete` como cierre emocional con uploader mas claro.
- Redisenar `/completed` como objeto coleccionable.
- Mejorar CTA:
  - `Guardar en Wallet`
  - `Descargar imagen`
  - `Compartir recuerdo`
  - `Crear otra cita`
- Mejorar visual de galeria de 1 a 3 fotos.
- Copy para completed y share.

Lo que requiere fase posterior o decision:

- Historial real multi-cita por usuario.
- Album o pasaporte persistente.
- Mapa de lugares.
- Cuenta de usuario o mecanismo de coleccion por creator token.

Entregables:

- Completed visual premium.
- PhotoUploader con estados de carga/error.
- SharePanel robusto con fallback a clipboard.
- Primera version de `Crear otra cita` apuntando a `/create`.
- Documentar decision tecnica para historial real.

Archivos probables:

- `app/templates.py`.
- `app/photos.py`, si se mejora imagen generada.
- `tests/test_photos.py`.
- `tests/test_datepass_workflow.py`.

Criterios de aceptacion:

- Se pueden subir 1 a 3 fotos.
- Share PNG sigue respondiendo `image/png`.
- Wallet pass completed se sigue generando.
- Fallback de compartir copia link si `navigator.share` no existe.

No romper:

- No implementar historial real sin decidir identidad/autenticacion.
- No hacer publico el bucket de fotos.
- No guardar secretos ni API keys en frontend.

### Fase 7 - Monetizacion y oferta

Estado: pendiente

Objetivo MK/producto:
Definir como DatePass convierte valor emocional en pago sin bloquear el MVP free.

Lo que ya tenemos:

- `plan=free` y `plan=paid`.
- Paid demo con estado `pending_payment`.
- Checkout demo que marca como pagado.

Lo que ya podemos implementar:

- Copy de planes dentro de `/create`.
- Diferenciar `Gratis` vs `Premium demo` con beneficios claros.
- Pantalla checkout demo mas confiable.
- Landing con pricing ligero o seccion de oferta, sin parecer SaaS generico.
- Eventos internos de estados para medir interes en paid.

Opciones de oferta inicial:

- Free: crear link, respuesta, estado basico.
- Premium: Wallet pass, temas premium, completed con fotos, imagen compartible.
- Memories: pase conmemorativo de citas importantes.

Entregables:

- Mensajes de valor por plan.
- CTA de paid demo honesto.
- Lista de cosas que requiere checkout real.
- Decision pendiente: Stripe, Mercado Pago u otro proveedor.

Archivos probables:

- `app/templates.py`.
- `README.md`, para documentar limitaciones de paid demo.
- `infra/datepass_stack.py`, solo cuando se agregue proveedor real o secrets nuevos.

Criterios de aceptacion:

- Free sigue funcionando sin pago.
- Paid demo sigue bloqueando respuesta hasta activacion.
- El usuario entiende que es demo si aun no hay checkout real.

No romper:

- No conectar pagos reales sin estrategia de webhooks.
- No pedir tarjeta si el flujo no procesa pago real.
- No ocultar el plan free.

### Fase 8 - Medicion, accesibilidad, performance y launch

Estado: pendiente

Objetivo MK/producto:
Preparar DatePass para probar canales reales y aprender del embudo sin degradar privacidad ni velocidad.

Eventos de embudo a medir:

- Landing visit.
- Click en `Crear un DatePass`.
- Inicio de creacion.
- DatePass creado.
- Link publico abierto.
- Invitado acepta, propone cambio o no puede asistir.
- Creador copia/compartir link.
- DatePass completed creado.
- Share PNG abierto o compartido.
- Wallet pass descargado.

Lo que ya tenemos:

- EventBridge para eventos de DatePass.
- Logs de CloudWatch.
- Endpoints suficientes para medir flujo.

Lo que ya podemos implementar:

- Eventos backend adicionales donde ya hay acciones.
- UTM preservation en landing/create/manage si se decide.
- Tests de accesibilidad basicos si se agrega tooling.
- Revisar contraste, focus, labels y reduced motion.
- Optimizar CSS/JS inline para mobile.

Entregables:

- Checklist de accesibilidad.
- Checklist de performance.
- Eventos minimos de conversion.
- Smoke test pre-launch.
- Mensajes de error humanos.

Archivos probables:

- `app/main.py`.
- `app/templates.py`.
- `tests/`.
- `README.md`.
- Infra solo si se conectan destinos de EventBridge.

Criterios de aceptacion:

- No hay layout shift evidente en mobile.
- Navegacion por teclado funciona en formularios.
- Focus visible.
- Contraste suficiente en CTAs y estados.
- Tests pasan.
- Smoke test documentado.

No romper:

- No meter analytics invasivo antes de politica de privacidad.
- No usar librerias pesadas para medicion basica.
- No degradar el tiempo de carga del link publico.

## Backlog que NO debe mezclarse con las primeras fases

Estas ideas son valiosas, pero conviene separarlas para no romper el MVP:

- Autenticacion de creadores con cuentas.
- Historial real multi-cita con coleccion privada.
- Apple Wallet push updates nativos.
- Checkout real con webhooks.
- Notificaciones por email/SMS/WhatsApp.
- Mapa de lugares.
- Editor avanzado de temas.
- Panel de admin multiusuario.
- Internacionalizacion completa.

## Checklist de cierre por fase

Antes de dar una fase por terminada:

- El flujo principal sigue funcionando.
- Se corrieron tests relevantes.
- Se verifico mobile.
- No hay overflow horizontal.
- No se tocaron secretos/certificados.
- No se cambiaron rutas publicas compartibles.
- El CTA principal de la pantalla es claro.
- El copy suena humano y especifico.
- El siguiente paso queda documentado.

