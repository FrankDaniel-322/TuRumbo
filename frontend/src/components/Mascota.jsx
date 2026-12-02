import accesorios from "../data/accesorios.json";
import { resolverSpriteMascota } from "../utils/mascota";

function topAccesorios(conteo = {}, n = 3) {
  return Object.entries(accesorios)
    .map(([id, tags]) => [
      id,
      tags.reduce((suma, tag) => suma + (conteo[tag] || 0), 0),
    ])
    .filter(([, puntos]) => puntos > 0)
    .sort((a, b) => b[1] - a[1])
    .slice(0, n)
    .map(([id]) => id);
}

export default function Mascota({
  atuendo = null,
  pose = "neutro",
  area = null,
  conteo = {},
  size = 220,
  mostrarBadges = true,
  alt = null,
}) {
  const sprite = resolverSpriteMascota({ atuendo, pose, area });
  const activos = mostrarBadges && !atuendo ? topAccesorios(conteo, 3) : [];
  const posesAnimadas = ["saluda", "piensa", "celebra", "senala"];
  const clasePose = posesAnimadas.includes(pose) ? ` mascota-pose-${pose}` : "";

  return (
    <div className={`mascota-wrapper${clasePose}`}>
      <div
        className="mascota"
        style={{ "--mascota-size": `${size}px` }}
      >
        <img
          key={sprite}
          src={sprite}
          width={size}
          height={size}
          alt={alt || "Rumbo, mascota de orientación"}
          className="mascota-sprite"
        />
      </div>
      <div className="mascota-sombra" aria-hidden="true" />

      {mostrarBadges && !atuendo && activos.length > 0 && (
        <div className="mascota-badges">
          {activos.map((acc) => (
            <span key={acc} className="badge-accesorio">
              {acc}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
