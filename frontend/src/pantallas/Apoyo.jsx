export default function Apoyo({ onVolver }) {
  return (
    <section className="pantalla apoyo">
      <span className="etiqueta-alerta">Canal de apoyo y bienestar</span>
      <h2>Orientación y escucha confidencial</h2>
      <p className="mensaje-apoyo">
        Si estás pasando por un momento difícil o necesitas hablar con alguien,
        comunícate con la <strong>Línea 113, opción 5</strong> (salud mental y orientación).
      </p>
      <p className="aviso-privacidad">
        En esta pantalla no se solicitan ni guardan datos personales reales de menores.
      </p>
      {onVolver && (
        <div className="acciones-principales">
          <button type="button" className="btn btn-secundario" onClick={onVolver}>
            Volver
          </button>
        </div>
      )}
    </section>
  );
}