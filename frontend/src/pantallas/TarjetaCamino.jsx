function tieneContenido(valor) {
  if (Array.isArray(valor)) return valor.length > 0;
  if (typeof valor === "string") return valor.trim().length > 0;
  return valor != null;
}

function mostrarLista(valor) {
  return Array.isArray(valor) ? valor.join("; ") : valor;
}

function formatearPension(camino) {
  const { pension_min: min, pension_max: max } = camino;
  if (min != null && max != null) {
    return `S/ ${min} - S/ ${max} / mes (referencial)`;
  }
  if (min != null) return `Desde S/ ${min} / mes (referencial)`;
  if (max != null) return `Hasta S/ ${max} / mes (referencial)`;
  return null;
}

function formatearCostoTotal(camino) {
  const min = camino.costo_total_min;
  const max = camino.costo_total_max;
  if (min == null && max == null) return null;
  const formato = (valor) => `S/ ${Number(valor).toLocaleString("es-PE")}`;
  if (min != null && max != null) {
    return `${formato(min)} - ${formato(max)} (estimado)`;
  }
  return `${formato(min ?? max)} (estimado)`;
}

function formatearSueldo(sueldo) {
  if (!sueldo || typeof sueldo !== "object") return null;
  const { prom, min, max, nivel, fuente } = sueldo;
  if (prom == null && min == null && max == null) return null;
  const partes = [];
  if (prom != null) partes.push(`Prom. S/ ${prom}`);
  if (min != null && max != null) {
    partes.push(`Rango S/ ${min} - S/ ${max}`);
  } else if (min != null) {
    partes.push(`Desde S/ ${min}`);
  } else if (max != null) {
    partes.push(`Hasta S/ ${max}`);
  }
  if (nivel) partes.push(`Dato ${nivel}`);
  if (fuente) partes.push(`Fuente: ${fuente}`);
  return partes.join(" · ");
}

export default function TarjetaCamino({ camino, ocultarExplicacion = false }) {
  if (!camino) {
    return (
      <article className="tarjeta-camino">
        <p>No hay información disponible para este camino.</p>
      </article>
    );
  }

  const salidas = mostrarLista(camino.salidas);
  const requisitos = mostrarLista(camino.requisitos);
  const pension = formatearPension(camino);
  const costoTotal = formatearCostoTotal(camino);
  const sueldo = formatearSueldo(camino.sueldo);
  const explicacion = camino.por_que_tu;
  const noDisponibles = Array.isArray(camino.datos_no_disponibles)
    ? camino.datos_no_disponibles
    : [];
  const tieneDatosObjetivos = [
    requisitos,
    camino.duracion_anios,
    pension,
    costoTotal,
    salidas,
    sueldo,
    camino.asequibilidad,
  ].some(tieneContenido);

  return (
    <article className="tarjeta-camino">
      <div className="tarjeta-cabecera">
        <div>
          {(tieneContenido(camino.tipo) || camino.opcion_para_explorar === true) && (
            <div className="tarjeta-badges">
              {tieneContenido(camino.tipo) && (
                <span className="tipo-badge">{camino.tipo}</span>
              )}
              {camino.opcion_para_explorar === true && (
                <span className="explorar-badge">Opción para explorar</span>
              )}
            </div>
          )}
          {tieneContenido(camino.carrera) && <h2>{camino.carrera}</h2>}
          {tieneContenido(camino.area) && (
            <p className="camino-area">Área: {camino.area}</p>
          )}
        </div>
        {camino.ranking != null && (
          <span className="ranking-badge">Orden informado #{camino.ranking}</span>
        )}
      </div>

      {tieneContenido(explicacion) && (
        <div className="bloque-info">
          <h3>¿Por qué explorar esta opción?</h3>
          {ocultarExplicacion ? (
            <p className="texto-muted">
              La explicación no se muestra porque no superó la verificación automática.
            </p>
          ) : (
            <p>{explicacion}</p>
          )}
        </div>
      )}

      {tieneContenido(camino.siguiente_paso) && (
        <div className="bloque-info">
          <h3>Siguiente paso</h3>
          <p>{camino.siguiente_paso}</p>
        </div>
      )}

      {tieneDatosObjetivos && (
        <dl className="datos-grid">
          {tieneContenido(requisitos) && (
            <div>
              <dt>Requisitos de ingreso</dt>
              <dd>{requisitos}</dd>
            </div>
          )}
          {tieneContenido(camino.duracion_anios) && (
            <div>
              <dt>Duración</dt>
              <dd>
                {typeof camino.duracion_anios === "number"
                  ? `${camino.duracion_anios} ${camino.duracion_anios === 1 ? "año" : "años"}`
                  : camino.duracion_anios}
              </dd>
            </div>
          )}
          {pension && (
            <div>
              <dt>Pensión mensual referencial</dt>
              <dd>{pension}</dd>
            </div>
          )}
          {costoTotal && (
            <div>
              <dt>Costo total estimado</dt>
              <dd>{costoTotal}</dd>
            </div>
          )}
          {tieneContenido(salidas) && (
            <div>
              <dt>Salidas laborales</dt>
              <dd>{salidas}</dd>
            </div>
          )}
          {sueldo && (
            <div>
              <dt>Referencia salarial</dt>
              <dd>{sueldo}</dd>
            </div>
          )}
          {tieneContenido(camino.asequibilidad) && (
            <div>
              <dt>Asequibilidad</dt>
              <dd>{camino.asequibilidad}</dd>
            </div>
          )}
        </dl>
      )}

      {Array.isArray(camino.alertas) && camino.alertas.length > 0 && (
        <div className="alertas-lista">
          <strong>Puntos a tener en cuenta:</strong>
          <ul>
            {camino.alertas.map((alerta, idx) => (
              <li key={`${alerta}-${idx}`}>{alerta}</li>
            ))}
          </ul>
        </div>
      )}

      {noDisponibles.length > 0 && (
        <div className="aviso-verificacion">
          <strong>Datos no disponibles:</strong> {noDisponibles.join(" · ")}
        </div>
      )}
    </article>
  );
}
