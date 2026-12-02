# QA del cierre frontend y revisión del backend pendiente

## Alcance integrado

- Backend conservado: `9336cccf98c57040d48f38f4fcfa66004dd6e777`.
- Frontend incorporado: `370359fd6e051dd3e0d6bf5ae3d08f905181d5ba`.
- Integración funcional: `a1724197205799f2ebc446493f58540d55da3a4d`.
- Se preservan el arranque aislado, el aviso de catálogo sintético y el grafo existente.
- Se resolvió un conflicto en `Resultados.jsx` conservando la identificación de
  `LAB-*` tanto con banco demostrativo como sin ese indicador. El navegador mostró
  un único aviso de catálogo sintético.
- No se modificaron prompts, políticas conversacionales, proveedores ni backend.

## Evidencia de QA

| Comprobación | Resultado |
| --- | --- |
| API, integración, tutor y arranque con CSV locales | 55 aprobadas |
| Mismos módulos sin CSV privados | 40 aprobadas, 15 omitidas |
| Frontend | `npm ci`, build y lint aprobados |
| Tutor normal | API real: diez perfiles, tres opciones por perfil |
| Carga y recuperación | Indicador visible; error controlado y reintento recuperan el panel |
| Vacío | Mensaje sin perfiles, sin tarjetas inventadas |
| Tutor sintético | Indisponibilidad real del backend; ningún fallback a mocks |
| Responsive | Tutor a 390 px, una columna; a 1280 px, tres columnas; sin desbordamiento horizontal |
| Turno lento y doble clic | Controles bloqueados y un solo avance; ocho POST de respuesta en ocho preguntas |
| Resultados | Recorridos completos de 11 y ocho preguntas; tres caminos y vista familiar |
| Mascota | Animaciones de saludo y celebración observadas; estado de espera visible |
| Instancia de entrega | Frontend 5175 / API 8010; tutor cargado; consola sin errores observados |

El QA se hizo primero en una instancia separada. Los escenarios vacío, error y
latencia se indujeron en un adaptador local privado de pruebas; los casos normales
y la indisponibilidad sintética utilizaron los handlers FastAPI existentes.
El adaptador no forma parte del producto ni sustituye el Buscador. Se contaron
métodos y rutas para comprobar doble envío, sin registrar cuerpos de respuestas.
No hubo inferencia externa nueva: Manantial se procesó exclusivamente en local y
el segundo recorrido utilizó catálogo sintético con agentes deterministas.
El recorrido Groq real de la base aprobada sigue documentado como evidencia
histórica; no se presenta como una nueva ejecución de este cierre.

Para repetir las regresiones en un checkout con CSV autorizados locales:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/test_api.py backend/tests/test_api_integracion_completa.py backend/tests/test_tutor.py backend/tests/test_arranque_integracion.py -q
Push-Location frontend
npm run build
npm run lint
Pop-Location
```

## Revisión separada de `9d08b24`

Estos aportes no se fusionaron. Las líneas siguientes corresponden a ese commit,
no al backend de la integración. No se reproducen rankings, costos ni tablas
restringidas en este informe.

| Aporte y evidencia | Evaluación y acción mínima antes de incorporarlo |
| --- | --- |
| `backend/app/main.py:753` activa el laboratorio solo con `TURUMBO_LABORATORIO=true` | Correcto: desactivado por defecto. No habilitarlo en servidores públicos. |
| `backend/app/laboratorio.py:88`, `:92`, `:105`, `:111` exponen la página, sesiones e instantáneas sin autenticación ni restricción de interfaz | Al habilitarlo, ocultarlo de Swagger no protege el acceso. Restringir a desarrollo local y controlar acceso antes de cualquier despliegue. |
| `backend/app/laboratorio.py:80` incluye notas, presupuesto, preferencias, datos no reconocidos y ranking | Minimizar los campos; estos datos no son necesarios en el contrato público del frontend. |
| `backend/app/laboratorio.html:166`, `:172`, `:175`, `:212`, `:224` conservan instantáneas en localStorage y sondean cada segundo | El límite de 15 sesiones no es caducidad ni limita el historial de cada sesión. Preferir memoria temporal; si se conserva persistencia, consentimiento, TTL y límite de tamaño. Limpiar no debe volver a persistir automáticamente el mismo contenido. |
| `backend/app/laboratorio.py:99`, `:111`, `:113` ejecutan inspección síncrona y devuelven detalles de excepciones | Conservar el aislamiento de trabajo bloqueante del backend vigente y responder errores públicos controlados. |
| `docs/perfiles-validacion-calidad.md:44`, `:86`, `:127`, `:158` contienen resultados esperados derivados del catálogo y recomendaciones de los diez perfiles | Requieren revisión y autorización expresa de redistribución antes de formar parte de la entrega. Sustituir por fixtures independientes para documentación pública si no existe permiso. |
| `backend/tests/test_perfiles_calidad.py:40`, `:49` fija expectativas del catálogo y rankings de perfiles | La omisión sin CSV no elimina los datos derivados versionados. Aplicar la misma revisión de permisos o separar esas expectativas como validación exclusivamente local. |

El laboratorio revisado consulta rutas relativas y calcula localmente. Su
inspección usa `reinterpretar_texto=False`; no se encontró una llamada externa
introducida por esos módulos. Esto no autoriza enviar sus instantáneas a un LLM.
Los nuevos módulos de pruebas se ejecutaron aislados sin modificar el motor:
**41 pruebas de detección de riesgo** y **13 de perfiles de calidad** aprobadas.
Son validaciones de código aún no incorporado y no se suman al total del producto.

La rama de backend/datos avanzó durante la revisión a `61dab10` (incluye
`258f0a2`) y se observó `29d78a7` al cierre. La revisión detallada anterior está
acotada a `9d08b24`; los cambios posteriores
no se incorporan ni se declaran auditados. Los resultados derivados ya presentes
en otra rama requieren coordinación; no se reescribe el historial.

## Cierre pendiente

Sincronizar y validar el cierre conversacional del backend por separado; completar
la revisión educativa y de UX. Mantener el PR como borrador y no fusionar `main`
sin autorización. El laboratorio y los resultados restringidos revisados permanecen
fuera de esta integración.
