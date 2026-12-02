import BotonWhatsApp from "../components/BotonWhatsApp";

export default function VistaFamilia({
  familia,
  noVerificado = false,
  esSimulacion = false,
}) {
  if (noVerificado) {
    return (
      <section className="vista-familia">
        <h2>Para conversar en casa</h2>
        <div className="aviso-verificacion" role="status">
          El resumen familiar no superó la verificación automática, por eso no se
          muestra ni se habilita su envío por WhatsApp. Pueden revisar juntos los
          datos oficiales de cada camino en la pestaña anterior o reintentar la
          orientación.
        </div>
      </section>
    );
  }

  if (!familia) {
    return (
      <div className="vista-familia">
        <p>El resumen familiar aún no está disponible.</p>
      </div>
    );
  }

  const familiaParaCompartir = esSimulacion
    ? {
        ...familia,
        ...(familia.titulo
          ? { titulo: `[Ejemplo simulado] ${familia.titulo}` }
          : {}),
      }
    : familia;

  return (
    <section className="vista-familia">
      {esSimulacion && (
        <p className="aviso-simulacion" role="status">
          Este resumen corresponde a una <strong>simulación de ejemplo</strong>, no a
          una evaluación conectada al servidor.
        </p>
      )}

      {familia.titulo && <h2>{familia.titulo}</h2>}

      {familia.por_que && (
        <p className="familia-parrafada">{familia.por_que}</p>
      )}

      {Array.isArray(familia.caminos) && familia.caminos.length > 0 && (
        <ul className="familia-caminos">
          {familia.caminos.map((texto, idx) => (
            <li key={idx}>
              <strong>Camino {idx + 1}:</strong> {texto}
            </li>
          ))}
        </ul>
      )}

      {familia.cierre && <p className="familia-cierre">{familia.cierre}</p>}

      <div className="familia-acciones">
        {(familia.titulo ||
          familia.por_que ||
          familia.cierre ||
          (Array.isArray(familia.caminos) && familia.caminos.length > 0)) && (
          <BotonWhatsApp familia={familiaParaCompartir} />
        )}
      </div>
    </section>
  );
}
