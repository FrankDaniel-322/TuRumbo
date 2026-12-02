import Mascota from "../components/Mascota";

export default function Apoyo({ mensaje = "", onVolver }) {
  return (
    <section className="pantalla apoyo">
      <span className="etiqueta-alerta">Canal de apoyo y bienestar</span>
      <h2>Gracias por contarme. Lo que sientes es importante.</h2>
      <Mascota pose="neutro" size={160} mostrarBadges={false} />
      {mensaje && (
        <p className="mensaje-apoyo">{mensaje}</p>
      )}
      <p className="mensaje-apoyo">
        Te recomiendo hablar hoy con una persona adulta de confianza o con el
        psicólogo o tutor de tu colegio. También puedes comunicarte gratis con la{" "}
        <strong>Línea 113, opción 5</strong> (salud mental y orientación). Si
        estás en peligro inmediato, busca ayuda presencial ahora mismo.
      </p>
      <p className="aviso-privacidad">
        En esta pantalla no se solicitan ni guardan datos personales reales de menores.
      </p>
      {onVolver && (
        <div className="acciones-principales">
          <button type="button" className="btn btn-secundario" onClick={onVolver}>
            Volver cuando quieras seguir
          </button>
        </div>
      )}
    </section>
  );
}
